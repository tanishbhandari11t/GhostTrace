"""Reconstruct call trees from ordered TraceEvents."""

from __future__ import annotations

from dataclasses import dataclass, field

from ghosttrace.runtime.events import EventType, TraceEvent


@dataclass
class CallNode:
    event_id: int
    function: str
    file: str | None
    line: int | None
    children: list[CallNode] = field(default_factory=list)
    return_event_id: int | None = None
    exception: str | None = None

    def render(self, indent: int = 0) -> str:
        pad = "  " * indent
        marker = ""
        if self.exception:
            marker = f"  ! {self.exception}"
        line = f"{pad}{self.function}(){marker}"
        parts = [line]
        for child in self.children:
            parts.append(child.render(indent + 1))
        return "\n".join(parts)


class CallTreeBuilder:
    """Build a forest of CallNodes from a sequence of events."""

    def build(self, events: list[TraceEvent]) -> list[CallNode]:
        roots: list[CallNode] = []
        nodes: dict[int, CallNode] = {}
        # stack of call event_ids for fallback parent resolution
        stack: list[int] = []

        for event in events:
            if event.event_type == EventType.FUNCTION_CALL:
                node = CallNode(
                    event_id=event.event_id,
                    function=event.function or "<unknown>",
                    file=event.file,
                    line=event.line,
                )
                nodes[event.event_id] = node
                parent_id = event.parent_event_id
                if parent_id is not None and parent_id in nodes:
                    nodes[parent_id].children.append(node)
                elif stack and stack[-1] in nodes:
                    nodes[stack[-1]].children.append(node)
                else:
                    roots.append(node)
                stack.append(event.event_id)

            elif event.event_type == EventType.FUNCTION_RETURN:
                # Close the matching call if present on the stack.
                if stack:
                    call_id = stack.pop()
                    if call_id in nodes:
                        nodes[call_id].return_event_id = event.event_id

            elif event.event_type == EventType.EXCEPTION:
                # Annotate the current active call with exception info.
                target_id = event.parent_event_id
                if target_id is None and stack:
                    target_id = stack[-1]
                if target_id is not None and target_id in nodes:
                    exc_type = event.payload.get("exception_type", "Exception")
                    nodes[target_id].exception = str(exc_type)

        return roots

    def call_chain(self, events: list[TraceEvent]) -> list[str]:
        """Return the active call chain at the last exception (or deepest stack)."""
        chain: list[str] = []
        stack: list[str] = []
        last_chain: list[str] = []

        for event in events:
            if event.event_type == EventType.FUNCTION_CALL:
                stack.append(event.function or "<unknown>")
            elif event.event_type == EventType.FUNCTION_RETURN:
                if stack:
                    stack.pop()
            elif event.event_type == EventType.EXCEPTION:
                # Keep the first non-empty stack at an exception. Later synthetic
                # / unwind exceptions must not wipe a valid chain with [].
                if stack and not last_chain:
                    last_chain = list(stack)
                elif stack:
                    last_chain = list(stack)

        chain = last_chain or list(stack)
        return chain
