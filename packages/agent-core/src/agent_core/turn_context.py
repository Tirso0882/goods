"""What one turn's middleware and tool calls need to know about the turn.

It also gathers the turn's usage as the turn runs, for its usage record.
"""

from dataclasses import dataclass, field
from uuid import UUID


@dataclass
class TurnContext:
    case_id: UUID
    correlation_id: UUID
    # The case's tokens before this turn, from its usage records.
    case_tokens: int = 0
    # Tool calls in this turn whose arguments failed their schema.
    schema_failures: int = 0
    # Every model call attempt, a failed one and a retry included.
    model_calls: int = 0
    # Every tool call the wrapper ran.
    tool_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    # What went wrong, by kind only: an error's message could hold anything.
    errors: list[str] = field(default_factory=list)

    @property
    def tokens(self) -> int:
        """The turn's tokens so far, in and out."""
        return self.input_tokens + self.output_tokens


def turn_context(value: object) -> TurnContext:
    """The runtime's context as the turn's. LangGraph types it loosely."""
    if not isinstance(value, TurnContext):
        raise TypeError("a turn runs with a TurnContext")
    return value
