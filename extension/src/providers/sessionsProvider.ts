import * as vscode from "vscode";
import { TraceClient } from "../traceClient";
import { SessionMeta } from "../types";

export class SessionItem extends vscode.TreeItem {
  constructor(public readonly meta: SessionMeta) {
    const failed = meta.status !== "ok";
    super(meta.session_id, vscode.TreeItemCollapsibleState.None);
    this.description = `${meta.status} · exit ${meta.exit_code ?? "-"}`;
    this.tooltip = `${meta.target}\n${meta.started_at}`;
    this.iconPath = new vscode.ThemeIcon(
      failed ? "error" : "pass",
      failed ? new vscode.ThemeColor("errorForeground") : undefined
    );
    this.contextValue = "ghosttraceSession";
    this.command = {
      command: "ghosttrace.selectSession",
      title: "Select Session",
      arguments: [meta.session_id],
    };
  }
}

export class SessionsProvider implements vscode.TreeDataProvider<SessionItem> {
  private readonly _onDidChange = new vscode.EventEmitter<void>();
  readonly onDidChangeTreeData = this._onDidChange.event;
  private sessions: SessionMeta[] = [];

  constructor(private readonly client: TraceClient) {}

  refresh(): void {
    this.sessions = this.client.listSessions();
    this._onDidChange.fire();
  }

  getTreeItem(element: SessionItem): vscode.TreeItem {
    return element;
  }

  getChildren(): SessionItem[] {
    if (!this.sessions.length) {
      this.sessions = this.client.listSessions();
    }
    return this.sessions.map((s) => new SessionItem(s));
  }
}
