-- The agent's own audit record: every verification attempt with its outcome,
-- and every tool call. Every table carries the shared columns of
-- docs/design.md, "Data model".

CREATE TABLE verifications (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    -- The turn the attempt was made in.
    correlation_id uuid NOT NULL,
    actor text NOT NULL CHECK (actor IN ('shopper', 'agent', 'operator', 'system')),
    -- An attempt, once recorded, is never edited.
    status text NOT NULL DEFAULT 'recorded' CHECK (status IN ('recorded')),
    retention_class text NOT NULL DEFAULT 'audit'
        CHECK (retention_class IN ('transcript', 'audit', 'operational')),
    case_id uuid NOT NULL REFERENCES support_cases (id),
    method text NOT NULL CHECK (method IN ('guest_order')),
    -- What the attempt claimed, or what the grant covers: {"type": "order", "order_number": ...}.
    scope jsonb NOT NULL,
    -- `unavailable`: no answer after the retries. `error`: an answer outside the contract.
    outcome text NOT NULL
        CHECK (outcome IN ('verified', 'failed', 'locked', 'unavailable', 'error')),
    -- Set when verified only.
    tier text CHECK (tier IN ('read')),
    expires_at timestamptz,
    -- The grant itself, injected into order calls by the tool wrapper. Never
    -- shown to the model, never traced.
    "grant" text,
    CHECK ((outcome = 'verified') = ("grant" IS NOT NULL))
);

CREATE INDEX verifications_case_id ON verifications (case_id, created_at);

CREATE TABLE tool_executions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    -- The turn the call was made in.
    correlation_id uuid NOT NULL,
    actor text NOT NULL CHECK (actor IN ('shopper', 'agent', 'operator', 'system')),
    status text NOT NULL CHECK (status IN ('pending', 'succeeded', 'failed', 'unknown', 'denied')),
    retention_class text NOT NULL DEFAULT 'audit'
        CHECK (retention_class IN ('transcript', 'audit', 'operational')),
    case_id uuid NOT NULL REFERENCES support_cases (id),
    tool text NOT NULL,
    -- Unique, for writes only. Step 2 has no write tool.
    operation_key text UNIQUE,
    -- Sanitized: no email or postcode.
    arguments jsonb NOT NULL,
    external_ref text,
    -- What the model was given, never a grant.
    result jsonb,
    attempts integer NOT NULL CHECK (attempts >= 0),
    -- Orders a case's calls: two calls of one turn can share a timestamp.
    seq bigint GENERATED ALWAYS AS IDENTITY UNIQUE
);

CREATE INDEX tool_executions_case_id_seq ON tool_executions (case_id, seq);
