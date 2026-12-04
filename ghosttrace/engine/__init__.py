"""Analysis engines: call trees, exception investigation, reports, trace diff."""

from ghosttrace.engine.call_tree import CallNode, CallTreeBuilder
from ghosttrace.engine.exception_analyzer import ExceptionAnalyzer, FailureContext, FailureKind
from ghosttrace.engine.report import InvestigationReport, ReportBuilder, find_suspicious_values
from ghosttrace.engine.trace_aligner import TraceAligner
from ghosttrace.engine.trace_diff import TraceDiffEngine, TraceDiffReport

__all__ = [
    "CallNode",
    "CallTreeBuilder",
    "ExceptionAnalyzer",
    "FailureContext",
    "FailureKind",
    "InvestigationReport",
    "ReportBuilder",
    "find_suspicious_values",
    "TraceAligner",
    "TraceDiffEngine",
    "TraceDiffReport",
]
