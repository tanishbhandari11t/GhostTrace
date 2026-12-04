import * as path from "path";
import * as vscode from "vscode";
import { LoadedSession, TraceEvent } from "../types";

class EventItem extends vscode.TreeItem {
  constructor(event: TraceEvent) {
    const label = `${event.event_type}  ${event.function ?? "-"}()`;
    super(label, vscode.TreeItemCollapsibleState.None);
    const loc =
      event.file && event.line != null
        ? `${path.basename(event.file)}:${event.line}`
        : event.file ?? "";
    this.description = `#${event.event_id} ${loc}`;
    this.iconPath = new vscode.ThemeIcon(iconFor(event.event_type));
    if (event.file && event.line != null) {
      this.command = {
        command: "ghosttrace.openPath",
        title: "Open event location",
        arguments: [event.file, event.line],
      };
    }
  }
}

function iconFor(type: string): string {
  switch (type) {
    case "exception":
      return "error";
    case "function_call":
      return "arrow-right";
    case "function_return":
      return "arrow-left";
    case "snapshot":
      return "database";
    default:
      return "circle-outline";
  }
}

export class TimelineProvider implements vscode.TreeDataProvider<EventItem> {
  private readonly _onDidChange = new vscode.EventEmitter<void>();
  readonly onDidChangeTreeData = this._onDidChange.event;
  private session?: LoadedSession;

  setSession(session: LoadedSession | undefined): void {
    this.session = session;
    this._onDidChange.fire();
  }

  getTreeItem(element: EventItem): vscode.TreeItem {
    return element;
  }

  getChildren(): EventItem[] {
    if (!this.session) {
      return [];
    }
    // Prefer report recent_events window; else last 40 interesting events.
    const recent = this.session.report?.recent_events;
    if (recent?.length) {
      return recent.map((raw) => {
        const event: TraceEvent = {
          event_id: Number(raw.event_id ?? 0),
          session_id: this.session!.meta.session_id,
          event_type: String(raw.type ?? raw.event_type ?? "event"),
          function: (raw.function as string) ?? null,
          file: (raw.file as string) ?? null,
          line: (raw.line as number) ?? null,
          payload: raw as Record<string, unknown>,
        };
        // recent_events store basename only — try resolve against events list.
        if (event.file && !path.isAbsolute(event.file)) {
          const match = this.session!.events.find((e) => e.event_id === event.event_id);
          if (match?.file) {
            event.file = match.file;
          }
        }
        return new EventItem(event);
      });
    }
    const interesting = this.session.events.filter((e) =>
      ["function_call", "function_return", "exception", "snapshot"].includes(e.event_type)
    );
    return interesting.slice(-40).map((e) => new EventItem(e));
  }
}
