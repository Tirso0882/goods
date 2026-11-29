"""What one turn's tool calls need to know about the turn."""

from dataclasses import dataclass
from uuid import UUID


@dataclass
class TurnContext:
    case_id: UUID
    correlation_id: UUID
    # Tool calls in this turn whose arguments failed their schema.
    schema_failures: int = 0
