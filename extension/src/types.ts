/** Shared GhostTrace session / report types (mirrors Python report JSON). */

export interface SessionMeta {
  session_id: string;
  project_path: string;
  target: string;
  started_at: string;
  ended_at?: string | null;
  exit_code?: number | null;
  status: string;
  mode?: string;
  snapshot_count?: number;
}

export interface CapturedVariable {
  name: string;
  value: unknown;
  redacted?: boolean;
  truncated?: boolean;
  skipped?: boolean;
  reason?: string | null;
  function?: string | null;
  file?: string | null;
  line?: number | null;
  snapshot_id?: number;
}

export interface FrameSnapshot {
  snapshot_id: number;
  event_id?: number | null;
  function?: string | null;
  file?: string | null;
  line?: number | null;
  truncated?: boolean;
  total_bytes?: number;
  variables: Array<{
    name: string;
    value: unknown;
    truncated?: boolean;
    redacted?: boolean;
    skipped?: boolean;
    reason?: string | null;
  }>;
}

export interface TraceEvent {
  event_id: number;
  session_id: string;
  event_type: string;
  timestamp_ns?: number;
  function?: string | null;
  file?: string | null;
  line?: number | null;
  parent_event_id?: number | null;
  payload?: Record<string, unknown>;
}

export interface FailureInfo {
  kind: string;
  exception_type?: string | null;
  message?: string;
  file?: string | null;
  line?: number | null;
  function?: string | null;
  location?: string;
  event_id?: number | null;
  uncaught?: boolean;
  call_chain?: string[];
}

export interface SuspiciousValue {
  name: string;
  value: unknown;
  reason: string;
  confidence: string;
  function?: string | null;
  file?: string | null;
  line?: number | null;
}

export interface InvestigationReport {
  session_id: string;
  status: string;
  exit_code?: number | null;
  target: string;
  event_count: number;
  snapshot_count: number;
  failure: FailureInfo;
  call_chain: string[];
  call_tree_text?: string;
  variables: CapturedVariable[];
  suspicious: SuspiciousValue[];
  recent_events: Array<Record<string, unknown>>;
  session_path: string;
  notes: string[];
}

export interface LoadedSession {
  meta: SessionMeta;
  events: TraceEvent[];
  snapshots: FrameSnapshot[];
  report?: InvestigationReport;
  dir: string;
}
