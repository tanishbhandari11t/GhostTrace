import * as path from "path";
import * as vscode from "vscode";
import { CapturedVariable, FrameSnapshot, LoadedSession } from "../types";

function formatValue(value: unknown): string {
  if (typeof value === "string") {
    const s = JSON.stringify(value);
    return s.length > 48 ? s.slice(0, 45) + '..."' : s;
  }
  try {
    const s = JSON.stringify(value);
    if (s === undefined) {
      return String(value);
    }
    return s.length > 48 ? s.slice(0, 45) + "..." : s;
  } catch {
    return String(value);
  }
}

function normalizePath(p: string): string {
  return path.normalize(p).toLowerCase();
}

/**
 * Collect variable annotations keyed by absolute file path → line (1-based) → labels.
 */
export function buildLineAnnotations(
  session: LoadedSession
): Map<string, Map<number, string[]>> {
  const byFile = new Map<string, Map<number, string[]>>();

  const add = (file: string | null | undefined, line: number | null | undefined, label: string) => {
    if (!file || line == null || line < 1) {
      return;
    }
    const key = normalizePath(file);
    let lines = byFile.get(key);
    if (!lines) {
      lines = new Map();
      byFile.set(key, lines);
    }
    const existing = lines.get(line) ?? [];
    if (!existing.includes(label)) {
      existing.push(label);
    }
    lines.set(line, existing);
  };

  const considerVar = (
    file: string | null | undefined,
    line: number | null | undefined,
    name: string,
    value: unknown,
    redacted?: boolean
  ) => {
    const shown = redacted ? "********" : formatValue(value);
    add(file, line, `${name} = ${shown}`);
  };

  for (const snap of session.snapshots) {
    for (const v of snap.variables ?? []) {
      if (v.skipped) {
        continue;
      }
      considerVar(snap.file, snap.line, v.name, v.value, v.redacted);
    }
  }

  // Also use flattened report variables if present (may include provenance).
  const reportVars = session.report?.variables ?? [];
  for (const v of reportVars as CapturedVariable[]) {
    if (v.skipped) {
      continue;
    }
    considerVar(v.file, v.line, String(v.name), v.value, v.redacted);
  }

  return byFile;
}

export class InlineValuesController {
  private readonly valueDecoration: vscode.TextEditorDecorationType;
  private readonly failureDecoration: vscode.TextEditorDecorationType;
  private annotations = new Map<string, Map<number, string[]>>();
  private failure?: { file: string; line: number };

  constructor() {
    this.valueDecoration = vscode.window.createTextEditorDecorationType({
      after: {
        margin: "0 0 0 1.5rem",
        color: new vscode.ThemeColor("ghosttrace.inlineValue"),
        fontStyle: "italic",
      },
      rangeBehavior: vscode.DecorationRangeBehavior.ClosedOpen,
    });
    this.failureDecoration = vscode.window.createTextEditorDecorationType({
      backgroundColor: new vscode.ThemeColor("ghosttrace.failureLine"),
      isWholeLine: true,
    });
  }

  dispose(): void {
    this.valueDecoration.dispose();
    this.failureDecoration.dispose();
  }

  setSession(session: LoadedSession | undefined): void {
    if (!session) {
      this.annotations.clear();
      this.failure = undefined;
      this.refreshVisibleEditors();
      return;
    }
    this.annotations = buildLineAnnotations(session);
    const f = session.report?.failure;
    if (f?.file && f.line != null) {
      this.failure = { file: f.file, line: f.line };
    } else {
      // Fallback: first exception event with a line.
      const exc = session.events.find(
        (e) => e.event_type === "exception" && e.file && e.line != null
      );
      this.failure =
        exc?.file && exc.line != null ? { file: exc.file, line: exc.line } : undefined;
    }
    this.refreshVisibleEditors();
  }

  refreshVisibleEditors(): void {
    for (const editor of vscode.window.visibleTextEditors) {
      this.applyToEditor(editor);
    }
  }

  applyToEditor(editor: vscode.TextEditor): void {
    const fileKey = normalizePath(editor.document.uri.fsPath);
    const lines = this.annotations.get(fileKey);
    const valueDecos: vscode.DecorationOptions[] = [];
    if (lines) {
      for (const [line, labels] of lines) {
        if (line < 1 || line > editor.document.lineCount) {
          continue;
        }
        const range = editor.document.lineAt(line - 1).range;
        valueDecos.push({
          range,
          renderOptions: {
            after: {
              contentText: `// ${labels.join("  |  ")}`,
            },
          },
        });
      }
    }
    editor.setDecorations(this.valueDecoration, valueDecos);

    const failDecos: vscode.DecorationOptions[] = [];
    if (this.failure && normalizePath(this.failure.file) === fileKey) {
      const line = this.failure.line;
      if (line >= 1 && line <= editor.document.lineCount) {
        failDecos.push({
          range: editor.document.lineAt(line - 1).range,
          hoverMessage: "GhostTrace: failure location",
        });
      }
    }
    editor.setDecorations(this.failureDecoration, failDecos);
  }

  clear(): void {
    this.annotations.clear();
    this.failure = undefined;
    for (const editor of vscode.window.visibleTextEditors) {
      editor.setDecorations(this.valueDecoration, []);
      editor.setDecorations(this.failureDecoration, []);
    }
  }
}
