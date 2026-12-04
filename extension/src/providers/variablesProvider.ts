import * as path from "path";
import * as vscode from "vscode";
import { CapturedVariable, LoadedSession } from "../types";

class VarItem extends vscode.TreeItem {
  constructor(v: CapturedVariable) {
    super(String(v.name), vscode.TreeItemCollapsibleState.None);
    const value = v.redacted ? "********" : JSON.stringify(v.value);
    this.description = value.length > 60 ? value.slice(0, 57) + "..." : value;
    const where = [
      v.function ? `${v.function}()` : undefined,
      v.file ? `${path.basename(v.file)}:${v.line ?? "?"}` : undefined,
    ]
      .filter(Boolean)
      .join(" · ");
    this.tooltip = `${v.name} = ${value}\n${where}`;
    this.iconPath = new vscode.ThemeIcon(v.redacted ? "lock" : "symbol-variable");
    if (v.file && v.line != null) {
      this.command = {
        command: "ghosttrace.openPath",
        title: "Open variable location",
        arguments: [v.file, v.line],
      };
    }
  }
}

export class VariablesProvider implements vscode.TreeDataProvider<VarItem> {
  private readonly _onDidChange = new vscode.EventEmitter<void>();
  readonly onDidChangeTreeData = this._onDidChange.event;
  private session?: LoadedSession;

  setSession(session: LoadedSession | undefined): void {
    this.session = session;
    this._onDidChange.fire();
  }

  getTreeItem(element: VarItem): vscode.TreeItem {
    return element;
  }

  getChildren(): VarItem[] {
    if (!this.session) {
      return [];
    }
    const fromReport = this.session.report?.variables ?? [];
    if (fromReport.length) {
      // Deduplicate by name+function, keep last.
      const map = new Map<string, CapturedVariable>();
      for (const v of fromReport) {
        map.set(`${v.function ?? ""}::${v.name}`, v);
      }
      return [...map.values()]
        .filter((v) => !v.skipped)
        .map((v) => new VarItem(v));
    }
    // Fallback: flatten snapshots.
    const items: CapturedVariable[] = [];
    for (const snap of this.session.snapshots) {
      for (const v of snap.variables) {
        if (v.skipped) {
          continue;
        }
        items.push({
          name: v.name,
          value: v.value,
          redacted: v.redacted,
          truncated: v.truncated,
          function: snap.function,
          file: snap.file,
          line: snap.line,
        });
      }
    }
    return items.map((v) => new VarItem(v));
  }
}
