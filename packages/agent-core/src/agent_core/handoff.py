"""Handoff: passing a support case to a person, with a reason and its priority.

The model picks a reason from the model-set ones only, with the
`hand_off_to_human` tool. The code sets the rest, and the priority of every
reason (docs/design.md, "Handoff priorities"), so the model can't change how
urgent a case looks.
"""

from typing import Literal, get_args

# The reasons the model may give.
ModelHandoffReason = Literal[
    "complaint", "order_problem", "wants_human", "policy_question", "out_of_scope"
]
# The reasons only code sets. They never pass through the model.
CodeHandoffReason = Literal["verification_locked", "budget_exceeded", "agent_failure"]
HandoffReason = ModelHandoffReason | CodeHandoffReason
HandoffPriority = Literal["P1", "P2", "P3", "P4"]

MODEL_HANDOFF_REASONS: tuple[ModelHandoffReason, ...] = get_args(ModelHandoffReason)

HANDOFF_PRIORITY: dict[HandoffReason, HandoffPriority] = {
    "complaint": "P2",
    "order_problem": "P3",
    "wants_human": "P3",
    "policy_question": "P4",
    "out_of_scope": "P4",
    "verification_locked": "P1",
    "budget_exceeded": "P3",
    "agent_failure": "P3",
}

# The fixed replies. Code writes them in both languages, so what the shopper
# is promised never depends on the model.
_PERSON_WILL_REPLY = (
    "A person will reply by email within 1 business day.",
    "Pracownik sklepu odpowie e-mailem w ciągu 1 dnia roboczego.",
)
HANDOFF_REPLY = (
    f"I've passed this conversation to a person. {_PERSON_WILL_REPLY[0]}\n\n"
    f"Przekazuję tę rozmowę pracownikowi sklepu. {_PERSON_WILL_REPLY[1]}"
)
AGENT_FAILURE_REPLY = (
    "Sorry, something went wrong and I couldn't answer. I've passed this conversation "
    f"to a person. {_PERSON_WILL_REPLY[0]}\n\n"
    "Przepraszam, coś poszło nie tak i nie udało mi się odpowiedzieć. Przekazuję tę rozmowę "
    f"pracownikowi sklepu. {_PERSON_WILL_REPLY[1]}"
)
BUDGET_EXCEEDED_REPLY = (
    "Sorry, this is taking me longer than it should, so I've stopped. I've passed this "
    f"conversation to a person. {_PERSON_WILL_REPLY[0]}\n\n"
    "Przepraszam, to trwa dłużej, niż powinno, więc przerywam. Przekazuję tę rozmowę "
    f"pracownikowi sklepu. {_PERSON_WILL_REPLY[1]}"
)
VERIFICATION_LOCKED_REPLY = (
    "Verification is locked for this conversation after too many failed attempts, "
    f"so I can't check an order here. I've passed it to a person. {_PERSON_WILL_REPLY[0]}\n\n"
    "Weryfikacja w tej rozmowie jest zablokowana po zbyt wielu nieudanych próbach, "
    "więc nie mogę tu sprawdzić zamówienia. Przekazuję rozmowę pracownikowi sklepu. "
    f"{_PERSON_WILL_REPLY[1]}"
)


class HandOffError(Exception):
    """Ends the turn by handing the case off, with a fixed reply."""

    def __init__(self, reason: HandoffReason, reply: str = HANDOFF_REPLY) -> None:
        super().__init__(reason)
        self.reason = reason
        self.reply = reply
