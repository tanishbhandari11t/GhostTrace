import * as fs from "fs";
import * as path from "path";
import { spawn } from "child_process";
import * as vscode from "vscode";
import {
  FrameSnapshot,
  InvestigationReport,
  LoadedSession,
  SessionMeta,
  TraceEvent,
} from "./types";

function sessionsRoot(workspaceFolder: string): string {
  return path.join(workspaceFolder, ".ghosttrace", "sessions");
}

function readJsonl<T>(filePath: string): T[] {
  if (!fs.existsSync(filePath)) {
    return [];
  }
  const text = fs.readFileSync(filePath, "utf8");
  const out: T[] = [];
  for (const line of text.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed) {
      continue;
    }
    try {
      out.push(JSON.parse(trimmed) as T);
    } catch {
      // skip corrupt lines
    }
  }
  return out;
}

export class TraceClient {
  constructor(private readonly getCliPath: () => string) {}

  getWorkspaceRoot(): string | undefined {
    return vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
  }

  listSessions(workspaceRoot?: string): SessionMeta[] {
    const root = workspaceRoot ?? this.getWorkspaceRoot();
    if (!root) {
      return [];
    }
    const base = sessionsRoot(root);
    if (!fs.existsSync(base)) {
      return [];
    }
    const metas: SessionMeta[] = [];
    for (const name of fs.readdirSync(base)) {
      const metaPath = path.join(base, name, "metadata.json");
      if (!fs.existsSync(metaPath)) {
        continue;
      }
      try {
        metas.push(JSON.parse(fs.readFileSync(metaPath, "utf8")) as SessionMeta);
      } catch {
        // skip
      }
    }
    return metas.sort((a, b) => (a.started_at < b.started_at ? 1 : -1));
  }

  loadSession(sessionId: string, workspaceRoot?: string): LoadedSession | undefined {
    const root = workspaceRoot ?? this.getWorkspaceRoot();
    if (!root) {
      return undefined;
    }
    const dir = path.join(sessionsRoot(root), sessionId);
    const metaPath = path.join(dir, "metadata.json");
    if (!fs.existsSync(metaPath)) {
      return undefined;
    }
    const meta = JSON.parse(fs.readFileSync(metaPath, "utf8")) as SessionMeta;
    const events = readJsonl<TraceEvent>(path.join(dir, "events.jsonl"));
    const snapshots = readJsonl<FrameSnapshot>(path.join(dir, "snapshots.jsonl"));
    return { meta, events, snapshots, dir };
  }

  latestSession(workspaceRoot?: string): LoadedSession | undefined {
    const sessions = this.listSessions(workspaceRoot);
    if (!sessions.length) {
      return undefined;
    }
    return this.loadSession(sessions[0].session_id, workspaceRoot);
  }

  async fetchReport(sessionId: string, cwd: string): Promise<InvestigationReport | undefined> {
    const cli = this.getCliPath();
    return new Promise((resolve) => {
      const child = spawn(cli, ["report", sessionId, "--json"], {
        cwd,
        shell: true,
        windowsHide: true,
      });
      let stdout = "";
      let stderr = "";
      child.stdout.on("data", (chunk: Buffer) => {
        stdout += chunk.toString("utf8");
      });
      child.stderr.on("data", (chunk: Buffer) => {
        stderr += chunk.toString("utf8");
      });
      child.on("close", (code) => {
        if (code !== 0) {
          console.warn("ghosttrace report failed", code, stderr);
          resolve(undefined);
          return;
        }
        try {
          // Rich may wrap JSON; find the first { ... } block.
          const start = stdout.indexOf("{");
          const end = stdout.lastIndexOf("}");
          if (start < 0 || end < start) {
            resolve(undefined);
            return;
          }
          resolve(JSON.parse(stdout.slice(start, end + 1)) as InvestigationReport);
        } catch {
          resolve(undefined);
        }
      });
      child.on("error", () => resolve(undefined));
    });
  }

  async runScript(scriptPath: string, cwd: string): Promise<number> {
    const cli = this.getCliPath();
    return new Promise((resolve) => {
      const terminal = vscode.window.createTerminal({
        name: "GhostTrace",
        cwd,
      });
      terminal.show();
      // Quote paths for PowerShell/cmd safety.
      const quotedCli = /\s/.test(cli) ? `"${cli}"` : cli;
      const quotedScript = `"${scriptPath}"`;
      terminal.sendText(`${quotedCli} run ${quotedScript}`);
      // Terminal exit codes are not reliably bridged; caller should refresh.
      resolve(0);
    });
  }
}
