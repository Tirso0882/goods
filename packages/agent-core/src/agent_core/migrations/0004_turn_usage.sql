-- One usage record per turn: what the eval report needs from the agent's own
-- data, never from the tracing provider. The case's token budget is summed
-- from these rows (docs/design.md, "Budgets"). No personal data: counts, and
-- errors by kind only.

CREATE TABLE turn_usage (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    -- The turn the record is for.
    correlation_id uuid NOT NULL,
    actor text NOT NULL CHECK (actor IN ('shopper', 'agent', 'operator', 'system')),
    -- How the turn ended. `ended`: a fixed reply from the tool wrapper, the
    -- case still open. `abandoned`: cut short, such as by a cancelled request.
    status text NOT NULL CHECK (
        status IN (
            'answered', 'ended', 'handed_off', 'budget_exceeded', 'agent_failure', 'abandoned'
        )
    ),
    retention_class text NOT NULL DEFAULT 'operational'
        CHECK (retention_class IN ('transcript', 'audit', 'operational')),
    case_id uuid NOT NULL REFERENCES support_cases (id),
    -- Every attempt the agent made, failed ones included. The proxy's own
    -- retries (ADR 0009) are not seen here.
    model_calls integer NOT NULL CHECK (model_calls >= 0),
    tool_calls integer NOT NULL CHECK (tool_calls >= 0),
    input_tokens integer NOT NULL CHECK (input_tokens >= 0),
    output_tokens integer NOT NULL CHECK (output_tokens >= 0),
    latency_ms integer NOT NULL CHECK (latency_ms >= 0),
    -- What went wrong, by kind, such as "budget_exceeded:tool_calls".
    errors jsonb NOT NULL DEFAULT '[]',
    -- Orders a case's turns: two can share a timestamp.
    seq bigint GENERATED ALWAYS AS IDENTITY UNIQUE
);

CREATE INDEX turn_usage_case_id_seq ON turn_usage (case_id, seq);
