import * as vscode from "vscode";
import { LoadedSession } from "../types";

class FailItem extends vscode.TreeItem {
  constructor(label: string, description?: string, command?: vscode.Command) {
    super(label, vscode.TreeItemCollapsibleState.None);
    this.description = description;
    this.command = command;
  }
}

export class FailureProvider implements vscode.TreeDataProvider<FailItem> {
  private readonly _onDidChange = new vscode.EventEmitter<void>();
  readonly onDidChangeTreeData = this._onDidChange.event;
  private session?: LoadedSession;

  setSession(session: LoadedSession | undefined): void {
    this.session = session;
    this._onDidChange.fire();
  }

  getTreeItem(element: FailItem): vscode.TreeItem {
    return element;
  }

  getChildren(): FailItem[] {
    const report = this.session?.report;
    if (!this.session) {
      return [new FailItem("No session loaded")];
    }
    if (!report || report.failure.kind === "none") {
      return [
        new FailItem("No failure", this.session.meta.status === "ok" ? "session ok" : "unknown"),
      ];
    }
    const f = report.failure;
    const items: FailItem[] = [
      new FailItem("Kind", f.kind),
      new FailItem("Exception", `${f.exception_type ?? ""}: ${f.message ?? ""}`),
      new FailItem("Location", f.location ?? "?", {
        command: "ghosttrace.openFailureLocation",
        title: "Open failure location",
      }),
      new FailItem("Function", f.function ? `${f.function}()` : "-"),
    ];
    if (f.uncaught) {
      items.push(new FailItem("Uncaught", "yes"));
    }
    for (const name of report.call_chain ?? []) {
      items.push(new FailItem("↳ call", `${name}()`));
    }
    for (const note of report.notes ?? []) {
      items.push(new FailItem("Note", note));
    }
    for (const s of report.suspicious ?? []) {
      items.push(
        new FailItem(
          `⚠ ${s.name}`,
          `${JSON.stringify(s.value)} — ${s.reason} [${s.confidence}]`
        )
      );
    }
    return items;
  }
}
