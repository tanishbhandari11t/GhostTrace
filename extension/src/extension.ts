import * as path from "path";
import * as vscode from "vscode";
import { InlineValuesController } from "./decorations/inlineValues";
import { FailureProvider } from "./providers/failureProvider";
import { SessionsProvider } from "./providers/sessionsProvider";
import { TimelineProvider } from "./providers/timelineProvider";
import { VariablesProvider } from "./providers/variablesProvider";
import { TraceClient } from "./traceClient";
import { LoadedSession } from "./types";

let current: LoadedSession | undefined;

export async function activate(context: vscode.ExtensionContext): Promise<void> {
  const config = () => vscode.workspace.getConfiguration("ghosttrace");
  const client = new TraceClient(() => config().get<string>("cliPath", "ghosttrace"));
  const inline = new InlineValuesController();

  const sessionsProvider = new SessionsProvider(client);
  const failureProvider = new FailureProvider();
  const variablesProvider = new VariablesProvider();
  const timelineProvider = new TimelineProvider();

  context.subscriptions.push(
    inline,
    vscode.window.registerTreeDataProvider("ghosttrace.sessions", sessionsProvider),
    vscode.window.registerTreeDataProvider("ghosttrace.failure", failureProvider),
    vscode.window.registerTreeDataProvider("ghosttrace.variables", variablesProvider),
    vscode.window.registerTreeDataProvider("ghosttrace.timeline", timelineProvider)
  );

  const applySession = async (session: LoadedSession | undefined) => {
    current = session;
    if (session) {
      const root = client.getWorkspaceRoot();
      if (root) {
        session.report = await client.fetchReport(session.meta.session_id, root);
      }
    }
    failureProvider.setSession(session);
    variablesProvider.setSession(session);
    timelineProvider.setSession(session);
    if (config().get<boolean>("autoDecorate", true)) {
      inline.setSession(session);
    }
    if (session) {
      const status =
        session.meta.status === "ok"
          ? `GhostTrace ${session.meta.session_id} ok`
          : `GhostTrace ${session.meta.session_id} failed`;
      vscode.window.setStatusBarMessage(status, 5000);
    }
  };

  const refreshLatest = async () => {
    sessionsProvider.refresh();
    const latest = client.latestSession();
    await applySession(latest);
    if (!latest) {
      vscode.window.showInformationMessage(
        "GhostTrace: no sessions in .ghosttrace/sessions/. Run a script first."
      );
    }
  };

  context.subscriptions.push(
    vscode.commands.registerCommand("ghosttrace.refresh", refreshLatest),
    vscode.commands.registerCommand("ghosttrace.selectSession", async (sessionId: string) => {
      const session = client.loadSession(sessionId);
      if (!session) {
        vscode.window.showErrorMessage(`GhostTrace: session not found: ${sessionId}`);
        return;
      }
      await applySession(session);
    }),
    vscode.commands.registerCommand("ghosttrace.clearDecorations", () => inline.clear()),
    vscode.commands.registerCommand("ghosttrace.openPath", async (file: string, line: number) => {
      const uri = vscode.Uri.file(file);
      const doc = await vscode.workspace.openTextDocument(uri);
      const editor = await vscode.window.showTextDocument(doc);
      const pos = new vscode.Position(Math.max(0, line - 1), 0);
      editor.selection = new vscode.Selection(pos, pos);
      editor.revealRange(new vscode.Range(pos, pos), vscode.TextEditorRevealType.InCenter);
    }),
    vscode.commands.registerCommand("ghosttrace.openFailureLocation", async () => {
      const f = current?.report?.failure;
      if (!f?.file || f.line == null) {
        vscode.window.showWarningMessage("GhostTrace: no failure location in current session.");
        return;
      }
      await vscode.commands.executeCommand("ghosttrace.openPath", f.file, f.line);
    }),
    vscode.commands.registerCommand("ghosttrace.showReport", async () => {
      if (!current) {
        await refreshLatest();
      }
      if (!current?.report) {
        vscode.window.showWarningMessage("GhostTrace: no investigation report available.");
        return;
      }
      const doc = await vscode.workspace.openTextDocument({
        content: JSON.stringify(current.report, null, 2),
        language: "json",
      });
      await vscode.window.showTextDocument(doc, { preview: true });
    }),
    vscode.commands.registerCommand("ghosttrace.runCurrentFile", async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor || editor.document.languageId !== "python") {
        vscode.window.showWarningMessage("GhostTrace: open a Python file first.");
        return;
      }
      if (editor.document.isDirty) {
        await editor.document.save();
      }
      const root = client.getWorkspaceRoot() ?? path.dirname(editor.document.uri.fsPath);
      await client.runScript(editor.document.uri.fsPath, root);
      vscode.window.showInformationMessage(
        "GhostTrace: run started in terminal. Click Refresh when it finishes."
      );
    }),
    vscode.window.onDidChangeActiveTextEditor((editor) => {
      if (editor && config().get<boolean>("autoDecorate", true)) {
        inline.applyToEditor(editor);
      }
    }),
    vscode.window.onDidChangeVisibleTextEditors(() => {
      if (config().get<boolean>("autoDecorate", true)) {
        inline.refreshVisibleEditors();
      }
    })
  );

  // Auto-load latest session on activate when traces exist.
  if (client.listSessions().length) {
    await refreshLatest();
  }
}

export function deactivate(): void {
  current = undefined;
}
