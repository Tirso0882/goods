-- Handoffs: the reason a case was passed to a person, and its priority. The
-- priority is set in code from the reason, never by the model
-- (docs/design.md, "Handoff priorities").

ALTER TABLE support_cases
    ADD COLUMN handoff_reason text CHECK (
        handoff_reason IN (
            'complaint', 'order_problem', 'wants_human', 'policy_question', 'out_of_scope',
            'verification_locked', 'budget_exceeded', 'agent_failure'
        )
    ),
    ADD COLUMN handoff_priority text CHECK (handoff_priority IN ('P1', 'P2', 'P3', 'P4')),
    ADD CONSTRAINT support_cases_handoff_reason_and_priority
        CHECK ((handoff_reason IS NULL) = (handoff_priority IS NULL)),
    ADD CONSTRAINT support_cases_handed_off_has_a_reason
        CHECK (status <> 'handed_off' OR handoff_reason IS NOT NULL);

-- How the operator finds handed-off cases until the Support page exists.
CREATE INDEX support_cases_handed_off ON support_cases (handoff_priority, closed_at)
    WHERE status = 'handed_off';
