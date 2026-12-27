# Compose stack runbook

How to run the whole store in Docker Compose, from a fresh clone to a seeded store with a Stripe test checkout. Everything runs from the production images in [containers.md](../architecture/containers.md). For day-to-day coding with hot reload, use `pnpm dev` and the [local store runbook](local-store.md) instead.

Synthetic data and Stripe test mode only. Never point this stack at a shared or production database.

| Service | What it is | Reach it at |
| --- | --- | --- |
| `medusa-server` | Store API and Admin (`MEDUSA_WORKER_MODE=server`) | http://localhost:9000/app, http://localhost:9000/ready |
| `medusa-worker` | Subscribers, scheduled jobs, workflows (`worker`, no Admin) | internal only |
| `storefront` | Next.js storefront | http://localhost:8000/pl |
| `postgres` | PostgreSQL 17 with pgvector, database `medusa-goods` | `docker compose exec postgres psql -U postgres -d medusa-goods` |
| `redis` | Redis with append-only persistence | `docker compose exec redis redis-cli` |
| `agent` | Support agent service (FastAPI), [checks below](#agent-service) | internal only: `docker compose exec agent python /opt/healthcheck.py` |
| `litellm` | LiteLLM model proxy, the only path to a model, [checks below](#model-proxy) | internal only: `docker compose logs litellm` |
| `ollama` | Ollama on CPU | `docker compose exec ollama ollama list` |
| `medusa-migrate` | One-off: `medusa db:migrate`, runs on every `up` | logs only |
| `publishable-key` | One-off: copies the publishable key into a volume for the storefront | logs only |
| `agent-db-setup` | One-off: creates the `agent` and `litellm` databases and roles, runs on every `up` | logs only |
| `agent-migrate` | One-off: creates or updates the agent database's tables, runs on every `up` | logs only |
| `litellm-setup` | One-off: creates the agent's virtual key on the proxy with its budget, runs on every `up` | logs only |
| `medusa-seed`, `medusa-admin-user`, `ollama-pull` | One-offs in the `setup` profile, run by hand | logs only |

The ports above are the defaults from `MEDUSA_PORT` and `STOREFRONT_PORT`, bound to `127.0.0.1`. Postgres, Redis, the agent, the model proxy and Ollama publish no host ports, so the stack can run next to the `goods-postgres` and `goods-redis` containers. Its project name is `goods-stack`, so its containers and volumes (`goods-stack_pgdata` and so on) never touch the `pnpm dev` ones.

## First run

Needs Docker Desktop (or Docker Engine with Compose v2) with at least 8 GB of memory for Docker. Run from the repo root.

1. Create the env file and fill in the secrets:

   ```bash
   cp .env.example .env
   openssl rand -hex 16   # POSTGRES_PASSWORD
   openssl rand -hex 32   # JWT_SECRET, run again for COOKIE_SECRET
   openssl rand -hex 16   # AGENT_DB_PASSWORD, run again for LITELLM_DB_PASSWORD
   openssl rand -hex 32   # AGENT_STOREFRONT_SECRET, run again for CHAT_COOKIE_SECRET and AGENT_SUPPORT_SECRET
   echo "sk-$(openssl rand -hex 32)"   # LITELLM_MASTER_KEY, run again for LITELLM_SALT_KEY and AGENT_PROXY_KEY
   ```

   Before going on, copy `LITELLM_SALT_KEY` into your password manager: it is recovery material ([Model proxy keys](#keys)).

   Also set `ADMIN_PASSWORD`. For Stripe, set `STRIPE_API_KEY` (`sk_test_...`), `PUBLIC_STRIPE_KEY` (`pk_test_...`) and `STRIPE_WEBHOOK_SECRET` (see [Stripe test checkout](#stripe-test-checkout)). If `pnpm dev` is using 9000 and 8000, change `MEDUSA_PORT` and `STOREFRONT_PORT`.

2. Build the images and start the stack. The first build takes a few minutes.

   ```bash
   docker compose up -d --build --wait
   ```

   This starts Postgres and Redis, runs the migrations (which create the starter data and a publishable key), starts the server and worker, copies the key for the storefront, and starts the storefront. It also creates the agent's and the model proxy's databases, starts the proxy, creates the agent's key on it, and starts the agent. `--wait` returns once every service is healthy.

3. Seed the jewelry store and create the admin user:

   ```bash
   docker compose run --rm medusa-seed
   docker compose run --rm medusa-admin-user
   ```

   The seed adds the Poland region (PLN, 23% VAT), shipping, the 16-product catalog with stock, 10 synthetic customers and 12 orders. It enables Stripe in the region when `STRIPE_API_KEY` is set. It is safe to re-run.

4. Pull the Ollama model (`OLLAMA_MODEL`, default `nemotron-3-nano:4b`, the roadmap model, 2.8 GB) into the `ollama` volume:

   ```bash
   docker compose run --rm ollama-pull
   docker compose exec ollama ollama run nemotron-3-nano:4b "Say hello in Polish"
   ```

   On a slow machine, or with little memory for Docker, set `OLLAMA_MODEL=qwen3:0.6b` (about 520 MB) in `.env` first and use that name in the `ollama run` line. The proxy's `local` route follows `OLLAMA_MODEL`, so run `docker compose up -d --wait` after changing it.

   The chat's replies come from this model. Until it is pulled, every turn fails: the shopper gets an apology and the case is handed off as `agent_failure`.

Check it worked:

```bash
curl -s localhost:9000/ready           # OK, Postgres answers
curl -s localhost:8000/api/health      # OK
docker compose exec postgres psql -U postgres -d medusa-goods -c \
  "select (select count(*) from product where deleted_at is null) as products,
          (select count(*) from customer where deleted_at is null) as customers,
          (select count(*) from \"order\" where deleted_at is null) as orders"
```

A freshly seeded store shows 16 products, 10 customers and 12 orders. Then open http://localhost:8000/pl and http://localhost:9000/app (log in with `ADMIN_EMAIL` and `ADMIN_PASSWORD`).

## Agent service

The agent publishes no host port: it is reachable on the Compose network only. `agent-db-setup` runs before it on every `up`. On a volume made before the agent existed it creates the `agent` and `litellm` databases, each owned by a role of the same name with the password from `.env`; when they exist it changes nothing. Each role can connect only to its own database, never to `medusa-goods` or the other's.

Start or rebuild only the agent (Postgres and the setup come with it):

```bash
docker compose up -d --build --wait agent
```

Check it worked:

```bash
docker compose ps agent                                    # Up ... (healthy)
docker compose logs agent-db-setup                         # Databases ready: agent, litellm
docker compose logs agent-migrate                          # Applied 1 migration(s): ... (none on a rerun)
docker compose exec agent python -c "import urllib.request as u; print(u.urlopen('http://127.0.0.1:8080/health/ready').read().decode())"
# {"status":"ok","checks":{"database":"ok","proxy":"ok"}}
docker compose port agent 8080                             # no output: no host port
```

Check that the agent's role can't reach the store's database (`infra/postgres/test.sh` checks this and the other cases in CI):

```bash
docker compose exec -e PGPASSWORD="$(grep ^AGENT_DB_PASSWORD= .env | cut -d= -f2)" postgres \
  psql -h 127.0.0.1 -U agent -d medusa-goods -c "select 1"
# FATAL:  permission denied for database "medusa-goods"
```

### Support chat

The storefront's `/api/chat` route is the chat's only public door. It calls the agent on this network with `AGENT_STOREFRONT_SECRET` and keeps the support case's ID in the `goods_support_case` cookie, signed with `CHAT_COOKIE_SECRET` (ADR 0020). The agent answers with the local model through the [model proxy](#model-proxy). With `AGENT_MODEL=scripted` on the agent instead, every reply is the same scripted text (`AGENT_SCRIPTED_REPLY` overrides it) and no proxy is needed.

Check one turn and the history, with a cookie jar in place of a browser. The first message of a case needs a Turnstile token ([below](#turnstile-and-the-rate-limit)); Cloudflare's test keys pass the dummy token:

```bash
curl -s -c /tmp/chat -b /tmp/chat -H 'content-type: application/json' \
  -d '{"message":"Where is my order?","turnstile_token":"XXXX.DUMMY.TOKEN.XXXX"}' \
  http://localhost:8000/api/chat                                        # {"reply":{...},"correlation_id":"..."}
curl -s -b /tmp/chat http://localhost:8000/api/chat                     # {"messages":[shopper, agent]}
docker compose exec postgres psql -U postgres -d agent \
  -c "select role, correlation_id, left(content, 30) from messages order by seq"
```

In the browser, the chat button sits at the bottom right of every page but checkout. Result on 15 November 2026, with the scripted model: the scripted reply came back, both messages were stored with the turn's correlation ID, a reload showed the same conversation, a cookie with a changed signature got an empty history, and the agent answered 401 without the secret.

#### Waiting, retry and error states

Check each by hand in the browser, with the chat open:

1. **Waiting:** send a message. "The assistant is working on a reply…" shows from the send until the reply.
2. **Error:** stop the agent with `docker compose stop agent` and send a message. The chat shows an apology, an offer to talk to a person, a "Reference" (the turn's correlation ID, also in the response's `X-Correlation-ID` header and in `docker compose logs storefront`) and a "Try again" button.
3. **Retry:** start the agent with `docker compose up -d --wait agent` and press "Try again". The reply arrives, and the message is stored once:

   ```bash
   docker compose exec postgres psql -U postgres -d agent \
     -c "select role, left(content, 30) from messages order by seq"
   ```

4. **Continue:** stop the agent again, send a message, start it, and send a new message instead of retrying. The conversation goes on.

A retry is for a message whose reply never reached the browser. If the message reached the agent but its turn was cut short, a retry answers it without storing it again, and a retry of a message that was answered after all returns the stored reply. A turn that fails inside the agent, because the model or a tool failed after its retries, is not retried: it ends with a fixed apology, and the case goes to `failed`, then at once to `handed_off` as `agent_failure`.

`required variable AGENT_STOREFRONT_SECRET is missing a value` (or `CHAT_COOKIE_SECRET`) means `.env` predates the chat: add both as in First run.

#### Order status

The agent answers "where is my order?" (J1) through the commerce port: Medusa's support routes at `http://backend:9000/support`, with `AGENT_SUPPORT_SECRET`, which the backend checks and the agent sends. Without it the routes refuse every call, and the agent ends the turn with an apology and hands the case off as `agent_failure`. The agent has three tools: `verify_shopper` and `get_order`, which read, and `hand_off_to_human`, which writes only to the agent database. No tool can change the store.

To check it, open a seeded order in the Admin and note its number, its email and its shipping postcode. Ask the chat where that order is, in English and then in Polish, and give the three when asked. The reply names the order's status, items, shipping method and tracking, and says so when a return, exchange or replacement is under way. A wrong postcode gets the same reply as an unknown order number. After 5 failed attempts in a case, or for an email address within 24 hours, the next attempt says verification is locked and a person will reply by email, even with the right details, and code hands the case off as `verification_locked` at P1.

Every tool call and every verification attempt is in the agent database, with the turn's correlation ID. Emails and postcodes are recorded as `[redacted]`, and the grant only in `verifications."grant"`:

```bash
docker compose exec postgres psql -U postgres -d agent \
  -c "select tool, status, attempts, arguments, correlation_id from tool_executions order by seq" \
  -c "select scope, outcome, expires_at, correlation_id from verifications order by created_at"
```

When the store doesn't answer, a read is retried 3 times, then the shopper is told the order can't be checked right now and the case stays open. To see it, `docker compose stop backend` and ask about a verified order.

#### Handoff

A **handoff** passes the support case to a person. It moves the case to `handed_off` and shows a fixed reply: a person will reply by email within 1 business day. Until the Support page exists it reaches nobody, so the operator reads the cases from the agent database, as below.

Each handoff has a reason from a closed list, and code sets its priority from the reason (`docs/design.md#handoff-priorities`):

| Reason | Set by | Priority |
| --- | --- | --- |
| `complaint` | The model, with `hand_off_to_human`. Also sets the case's `complaint` flag | P2 |
| `order_problem` | The model | P3 |
| `wants_human` | The model, or the chat's "Talk to a person" button, with no model call | P3 |
| `policy_question`, `out_of_scope` | The model | P4 |
| `verification_locked` | Code, when the store locks verification | P1 |
| `budget_exceeded`, `agent_failure` | Code, when a budget stops a turn or the turn fails | P3 |

A request unrelated to the store gets a polite refusal and no handoff. `handed_off` and `resolved` are terminal: the next message opens a new case, and passes the Turnstile check again like any first message, while the old conversation stays on screen. An open case with no activity for 24 hours is resolved when its next message arrives, and that message opens a new case. There is no background job.

List the handed-off cases, the most urgent first:

```bash
docker compose exec agent python -m agent_service handoffs
# priority  reason       complaint  handed_off_at                     case_id
# P2        complaint    yes        2026-11-29T10:12:03.511201+00:00  6d1f3c2a-...
```

Or with SQL, which also shows the conversation:

```bash
docker compose exec postgres psql -U postgres -d agent \
  -c "select id, handoff_priority, handoff_reason, complaint, closed_at from support_cases
      where status = 'handed_off' order by handoff_priority, closed_at" \
  -c "select role, content from messages where case_id = '<case id>' order by seq"
```

To check the button: open the chat, send a message, then press "Talk to a person". The reply says a person will reply by email within 1 business day, the button turns off, and the next message asks for the Turnstile check first.

#### Budgets, failures and the case lock

Every turn ends, whatever the model does. A turn has 8 model calls, 6 tool calls and 60 seconds; a support case has 30 turns and 150,000 tokens. Hitting one stops the turn with an apology and hands the case off as `budget_exceeded` at P3. A model call that still fails after the proxy's 3 retries, a second malformed tool call or an empty reply ends the turn with a fixed apology and a handoff as `agent_failure`.

A turn runs inside the request, under a lock on the case in the agent database. A second message for the same case while it runs, from a second tab say, is refused and not stored, and the chat says the assistant is still answering. There is no queue. The lock goes with its database connection, so a turn whose agent process dies leaves the case free for the next message.

Each turn leaves a usage record: its model calls (the proxy's retries of one count as that one), tool calls, input and output tokens, latency, errors by kind and how it ended. The case's token budget is summed from them, and so are the eval report's numbers:

```bash
docker compose exec postgres psql -U postgres -d agent \
  -c "select correlation_id, status, model_calls, tool_calls, input_tokens, output_tokens,
      latency_ms, errors from turn_usage where case_id = '<case id>' order by seq"
```

#### Traces

With `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in `.env`, the keys of a Langfuse Cloud EU project, every turn is sent to Langfuse as one trace. Without them, tracing is off: turns run the same, nothing is sent and nothing is logged about it. Set both or neither; one alone stops the agent at startup.

A trace holds the turn's model calls and tool calls. Its trace ID is the turn's correlation ID without the dashes, the same ID as on the turn's rows in the agent database, and its session is the support case. To find a turn's trace, take a correlation ID from `tool_executions` or `messages` and open `https://cloud.langfuse.com/project/<project>/traces/<correlation ID without dashes>`.

Everything is masked before it leaves the stack: emails, names, street addresses, postcodes and phone numbers become `[email]`, `[name]`, `[address]`, `[postcode]` and `[phone]`, and secrets and grants `[secret]`. Order numbers, tracking numbers, case IDs and tool names stay. The masking errs towards masking, so a five-digit or nine-digit number in a message can show as a postcode or a phone number.

To check it, ask the chat about a seeded order as in Order status, with the email, the order number and the postcode, a name and a phone number in the message. In Langfuse, open the trace and check that the shopper's message, the tool arguments, the tool results and the reply hold none of them.

The eval report's numbers come from the agent's own records, never from Langfuse.

#### Turnstile and the rate limit

The chat route refuses a message before it calls the agent when:

| Refusal | Status and `error` | When |
| --- | --- | --- |
| Turnstile | 403 `turnstile_required` or `turnstile_failed` | The message would open a support case, and it has no Turnstile token or one Cloudflare rejects. Checked once per case, on its first message: later messages in the case need no token. A message after a handoff opens a new case, so it needs one again. |
| Rate limit | 429 `rate_limited` | The IP has sent `CHAT_MESSAGE_LIMIT` messages (20) in the last `CHAT_MESSAGE_WINDOW_SECONDS` (300), or opened `CHAT_NEW_CASE_LIMIT` cases (5) in the last `CHAT_NEW_CASE_WINDOW_SECONDS` (3600). Every message counts, refused ones too, and so does a press of "Talk to a person". |
| No check possible | 503 `chat_unavailable` | Redis or Cloudflare can't be reached, or a setting is wrong (`docker compose logs storefront` says which). |

The widget shows the check above the message box until the case is open, and for each refusal a message that says what to do, with "Try again".

- **Keys:** the stack runs on Cloudflare's test keys, which always pass, unless `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY` are set in `.env`. Never commit a real key.
- **Client IP:** the route trusts only `X-Forwarded-For`, read from the right. The storefront's server appends the address its own socket saw to every request (`apps/storefront/client-ip.cjs`), so whatever a client writes there is ignored. In this stack every request from the host comes from the same Docker address, so the limits count all of them as one IP. Behind a proxy of ours, set `CHAT_TRUSTED_PROXIES` to how many there are.
- **Counters:** in this stack's Redis, under `goods:chat:rate:`. To let yourself back in after a lockout:

  ```bash
  docker compose exec redis sh -c "redis-cli --scan --pattern 'goods:chat:rate:*' | xargs -r redis-cli del"
  ```

#### Smoke test

`scripts/smoke-test.sh --compose` checks the store and the chat route from outside the stack. Run it from the repo root once the stack is up and seeded:

```bash
scripts/smoke-test.sh --compose http://localhost:8000    # use your STOREFRONT_PORT
```

Besides the store checks in the [deploy runbook](deploy-and-rollback.md#smoke-test), it checks that a first message without a Turnstile token is refused (403), that one message gets a reply and a second one in the same case needs no token, that both are still there when the history is loaded again, as after a reload, that "Talk to a person" hands the case off and the next message needs a token again, and that message 21 from one IP is refused (429). It clears the chat's rate-limit counters before and after, so a second run straight after passes too. If `.env` sets `CHAT_MESSAGE_LIMIT`, pass the same value as `SMOKE_CHAT_MESSAGE_LIMIT`. Ends with `The store works`, or `::error::` lines for each failed check.

### Health

With Postgres stopped, `/health/ready` returns 503 (`{"status":"unavailable","checks":{"database":"unavailable","proxy":"unavailable"}}`: the proxy's own readiness needs its database too) and the reason goes to `docker compose logs agent`; the container turns unhealthy after three failed checks. Result on 14 November 2026, before the proxy check: all as expected, on a volume that already held store data.

With only the proxy stopped (`docker compose stop litellm`), `/health/ready` returns 503 with `"proxy":"unavailable"` and `"database":"ok"`. `docker compose up -d --wait litellm` brings it back.

## Model proxy

LiteLLM is the only path to a model (ADR 0009). Its config is `infra/litellm/config.yaml`: one route, `local`, to `ollama_chat/$OLLAMA_MODEL` on the stack's Ollama (the Nemotron by default), explicit timeouts (45 s a call), 3 retries of model calls and nothing else, and no fallback model. Its virtual keys, budgets and spend are in the `litellm` database, which `agent-db-setup` creates.

The agent holds only `AGENT_PROXY_KEY`, its virtual key. The proxy holds the master key and any provider credentials; the hosted model's arrive in a later step. The agent sends no sampling parameters (`temperature`, `top_p`, `top_k`): the hosted models reject them, and `test_the_model_request_carries_no_sampling_parameters` in `apps/agent/tests` checks the request.

### Keys

| Key | Made with | Kept in | Who sees it |
| --- | --- | --- | --- |
| `LITELLM_MASTER_KEY` | `echo "sk-$(openssl rand -hex 32)"` | `.env` | `litellm` and `litellm-setup` only |
| `LITELLM_SALT_KEY` | `echo "sk-$(openssl rand -hex 32)"`, once | `.env`, and a copy in the operator's password manager as recovery material | `litellm` only |
| `AGENT_PROXY_KEY` | `echo "sk-$(openssl rand -hex 32)"` | `.env` | the agent, and `litellm-setup`, which registers it |

The master key is the proxy's admin key: it creates keys and changes budgets. To rotate it, put a new value in `.env` and run `docker compose up -d --wait`. Nothing stored depends on it.

The salt key encrypts the credentials the proxy stores in its database. **Never rotate it casually.** With a new salt key, everything stored under the old one can't be decrypted: the stored provider credentials become unreadable and must be entered again. Keep the copy in the password manager, and restore the same value with the `litellm` database. Rotating it is a planned migration, never a routine secret change.

`litellm-setup` registers the agent's key on every `up` with a 20 USD budget that resets every month (`1mo`), for the `local` route only. A second run changes nothing; a budget changed by hand is set back, and the month's spend stays. The `local` route costs 0 USD a call, so the budget bites only once the hosted model is added. A key deleted on the proxy is created again.

To rotate `AGENT_PROXY_KEY`, delete the old key first: LiteLLM keeps key aliases unique, so otherwise `litellm-setup` fails with `POST /key/generate: HTTP 400`. The month's spend goes with the old key.

```bash
master=$(grep ^LITELLM_MASTER_KEY= .env | cut -d= -f2)
docker run --rm --network goods-stack_default curlimages/curl -s http://litellm:4000/key/delete \
  -H "authorization: Bearer $master" -H 'content-type: application/json' \
  -d '{"key_aliases":["agent"]}'                 # {"deleted_keys":["agent"]}
# then put the new value in .env and run: docker compose up -d --wait
```

### Check it

```bash
docker compose ps litellm                     # Up ... (healthy)
docker compose logs litellm-setup             # Agent key created: ... (unchanged on a rerun)
docker compose run --rm litellm-setup         # Agent key unchanged: ...
docker compose exec agent env | grep -E '^(AGENT_PROXY|LITELLM|AWS)'
# AGENT_PROXY_URL=http://litellm:4000 and AGENT_PROXY_KEY=sk-... only: no master key, no provider credentials
```

Send a chat message as in [Support chat](#support-chat); the reply is the local model's. Within about 10 seconds the proxy writes the call's tokens against the agent's key (the key is stored as its SHA-256):

```bash
key_hash=$(grep ^AGENT_PROXY_KEY= .env | cut -d= -f2 | tr -d '\n' | sha256sum | cut -d' ' -f1)
docker compose exec postgres psql -U postgres -d litellm -c \
  "select \"startTime\", model_group, prompt_tokens, completion_tokens, spend
   from \"LiteLLM_SpendLogs\" where api_key = '$key_hash' order by \"startTime\" desc limit 5"
docker compose exec postgres psql -U postgres -d litellm -c \
  "select key_alias, max_budget, budget_duration, models, spend
   from \"LiteLLM_VerificationToken\" where token = '$key_hash'"
# agent | 20 | 1mo | {local} | 0
```

A key over its budget is refused. Show it with a throwaway key whose budget is 0 USD, which its first call has already reached (the `local` route is free, so any positive budget would never run out). The proxy has no host port, so curl runs in a container on the stack's network:

```bash
master=$(grep ^LITELLM_MASTER_KEY= .env | cut -d= -f2)
curl_net() { docker run --rm --network goods-stack_default curlimages/curl -s "$@"; }
curl_net http://litellm:4000/key/generate -H "authorization: Bearer $master" \
  -H 'content-type: application/json' \
  -d '{"key_alias":"budget-check","max_budget":0,"models":["local"]}'          # note the "key"
curl_net http://litellm:4000/v1/chat/completions -H "authorization: Bearer sk-..." \
  -H 'content-type: application/json' \
  -d '{"model":"local","messages":[{"role":"user","content":"Hi"}]}'
# {"error":{"message":"Budget has been exceeded! Key=budget-check ... Max budget: 0.0", ...}}
curl_net http://litellm:4000/key/delete -H "authorization: Bearer $master" \
  -H 'content-type: application/json' -d '{"key_aliases":["budget-check"]}'
```

## Crawlers

The stack runs with `ALLOW_INDEXING` empty, so crawlers are kept out (ADR 0007). Check it:

```bash
curl -s localhost:8000/robots.txt                          # User-Agent: *, Disallow: /
curl -sI localhost:8000/pl | grep -iE "^HTTP|x-robots"     # 200, x-robots-tag: noindex, nofollow
curl -sI localhost:8000/pl/store | grep -iE "^HTTP|x-robots"
```

To see what the real production store will send, restart only the storefront with indexing on, then switch it back:

```bash
ALLOW_INDEXING=true docker compose up -d --wait storefront
curl -s localhost:8000/robots.txt                          # Allow: /
curl -sI localhost:8000/pl | grep -iE "^HTTP|x-robots"     # 200, no x-robots-tag
docker compose up -d --wait storefront
```

The header comes from the middleware, so `/api/*` and static files don't carry it; `Disallow: /` covers them. Result on 23 October 2026: all as expected.

## Publishable key

Nothing to copy. Every fresh database gets a new key from the migration. On each `up`, the `publishable-key` service reads it from Postgres and writes it to the `publishable-key` volume, and the storefront reads it from there when it starts. Check which key, backend URL and Stripe key the storefront hands to the browser with `curl -s localhost:8000/api/store-config`.

To force a specific key instead, set `MEDUSA_PUBLISHABLE_KEY` in `.env` and run `docker compose up -d --wait`.

## Stripe test checkout

1. Set the three Stripe values in `.env` (test mode only), then run `docker compose up -d --wait` so the server, worker and storefront read them. No rebuild: the storefront reads `PUBLIC_STRIPE_KEY` at start.
2. Forward webhooks to the Compose server (use your `MEDUSA_PORT`):

   ```bash
   stripe listen --forward-to localhost:9000/hooks/payment/stripe_stripe \
     --events payment_intent.created,payment_intent.processing,payment_intent.canceled,payment_intent.payment_failed,payment_intent.requires_action,payment_intent.amount_capturable_updated,payment_intent.partially_funded,payment_intent.succeeded
   ```

   Its `whsec_...` goes into `STRIPE_WEBHOOK_SECRET`. It is the same secret `pnpm dev` uses on this machine. After changing it, run `docker compose up -d --wait` so the server and worker pick it up. The worker processes the webhook (`payment.webhook_received`).

3. If the seed ran before the Stripe key was set, run `docker compose run --rm medusa-seed` again.
4. Check out at http://localhost:8000/pl in Chrome with `4242 4242 4242 4242`, any future date, any CVC. The order shows in Admin as Captured and Not fulfilled. The other test cards are in the [local store runbook](local-store.md#purchase).

## Stop and start

```bash
docker compose stop            # keeps containers and data
docker compose up -d --wait    # start again; migrations re-run and do nothing new
```

## Recreate containers, keep data

```bash
docker compose down
docker compose up -d --wait
```

Products, customers, orders, the admin user, the publishable key and Admin sessions all survive, because they live in the named volumes.

## Update after a code change

```bash
docker compose up -d --build --wait
```

The migrate service runs before the new server and worker start. Changing only `.env` values, such as `MEDUSA_PORT`, `STOREFRONT_PORT` or `PUBLIC_STRIPE_KEY`, needs no rebuild: `docker compose up -d --wait` recreates the containers that use them.

## Reset to a fresh store

Deletes every volume of this stack, including the Ollama model, then rebuilds the same store:

```bash
docker compose --profile setup down -v
docker compose up -d --wait
docker compose run --rm medusa-seed
docker compose run --rm medusa-admin-user
docker compose run --rm ollama-pull
```

To keep the downloaded model, remove only the store volumes instead of using `-v`:

```bash
docker compose --profile setup down
docker volume rm goods-stack_pgdata goods-stack_redisdata goods-stack_publishable-key goods-stack_medusa-static
```

`--profile setup` also removes any stopped one-off containers. `down -v` only removes this project's volumes; it never touches `goods-pgdata` or `goods-redisdata`.

## When Postgres or Redis goes away

The server and worker have `restart: unless-stopped` and do not need it for short outages:

- Redis stopped for 20 seconds: both kept running and healthy, logged reconnect attempts, and served the Store API from Postgres meanwhile. After Redis came back, new carts were created and the worker processed their events.
- Postgres stopped for 20 seconds: both kept running. Store API requests hang until Postgres returns, then everything answers again within about 5 seconds.
- Postgres stopped for longer: `curl -s localhost:9000/ready` returned 503 (`postgres: no answer within 3000 ms`) from the first second, and `docker compose ps` showed the server and worker `unhealthy` after about 40 seconds. Both turned `healthy` again 6 seconds after `docker compose start postgres`, with no restart.
- Server started while Postgres was down: it kept retrying the connection for over a minute and became healthy about 10 seconds after Postgres started.

Throughout, `/health` stays `OK`: it only reports that Medusa booted. Use `/ready` to see whether the backend can reach Postgres.

## GPU

The default is CPU. The development laptop's RTX 4070 can run Ollama: on Windows with Docker Desktop and WSL 2, or Linux with the NVIDIA Container Toolkit, first check that containers can see the GPU with Docker's documented test ([Docker Desktop GPU](https://docs.docker.com/desktop/features/gpu), setup notes in [roadmap-platform-verification-notes.md](../research/roadmap-platform-verification-notes.md)), then add the override:

```bash
docker compose -f compose.yaml -f compose.gpu.yaml up -d --wait
```

To avoid repeating `-f`, set `COMPOSE_FILE=compose.yaml:compose.gpu.yaml` in `.env` (use `;` as the separator on Windows).

## Behind a TLS-inspecting proxy

If `ollama-pull` fails with `x509: certificate signed by unknown authority`, a proxy such as Zscaler is re-signing HTTPS. Give Ollama a PEM bundle with the public roots plus the proxy's root CA. Docker Desktop can only mount paths it shares (by default `/Users`, not `/opt/homebrew`), so copy the bundle somewhere under your home folder first:

```bash
CA_BUNDLE=$HOME/.config/goods/ca-bundle.pem \
  docker compose -f compose.yaml -f compose.proxy-ca.yaml up -d --wait
```

If the pull then returns an HTML page instead of a TLS error, the proxy blocks the Ollama registry by policy. Ask for access; the rest of the stack works without a model.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `required variable POSTGRES_PASSWORD is missing a value` (or `JWT_SECRET`, `COOKIE_SECRET`) | `.env` is missing or incomplete. See First run. |
| `port is already allocated` on start | `pnpm dev` or another stack uses the port. Change `MEDUSA_PORT` or `STOREFRONT_PORT` in `.env` and run `docker compose up -d --wait`. |
| `medusa-migrate` exits non-zero | Read `docker compose logs medusa-migrate`. A password with symbols breaks the database URL; use letters and digits only. |
| Storefront unhealthy, `/api/health` says `MEDUSA_PUBLISHABLE_KEY is not set` | The `publishable-key` service failed. `docker compose logs publishable-key`, then `docker compose up -d --wait`. |
| Store API returns `400 not_allowed` after the database was reset some other way | The storefront still has the old key. `docker compose up -d --wait` copies the new one, then `docker compose restart storefront` reads it. |
| `/pl` or `/pl/store` says Page not found, or the site sends you to `/dk`, right after seeding | The storefront still has the region list from before the seed and refreshes it every 60 seconds. Wait a minute and reload twice: the first reload fetches the new list, the second uses it. |
| Store listing is empty but product pages work | The listing calls the backend from the browser at the `backendUrl` that `curl -s localhost:$STOREFRONT_PORT/api/store-config` shows. If it is wrong, fix `MEDUSA_PORT` in `.env` and run `docker compose up -d --wait`. |
| Credit card isn't offered at checkout | `STRIPE_API_KEY` was empty when the seed ran, or `PUBLIC_STRIPE_KEY` is empty. Set them, run `docker compose up -d --wait`, and re-run the seed. |
| Admin login fails over plain HTTP on a server you built yourself | Production session cookies are `Secure`. The Compose stack sets `INSECURE_LOCAL_COOKIES=true`, which the backend only honors with a localhost `MEDUSA_BACKEND_URL`; a deployed server needs HTTPS instead. |
| `required variable LITELLM_MASTER_KEY is missing a value` (or `LITELLM_SALT_KEY`, `AGENT_PROXY_KEY`) | `.env` predates the model proxy. Generate the three as in First run, keep the salt key's copy, then `docker compose up -d --wait`. |
| `litellm-setup` exits with `AGENT_PROXY_KEY must start with sk-` | LiteLLM only takes virtual keys that start with `sk-`. Make one with `echo "sk-$(openssl rand -hex 32)"`. |
| `litellm-setup` exits with `POST /key/generate: HTTP 400` | `AGENT_PROXY_KEY` changed, and the old key still holds the alias `agent`. Delete it as in [Model proxy keys](#keys), then `docker compose up -d --wait`. |
| Every chat turn fails, `docker compose logs litellm` says the model is not found | The model isn't pulled yet. `docker compose run --rm ollama-pull`. |
| `required variable AGENT_DB_PASSWORD is missing a value` (or `LITELLM_DB_PASSWORD`) | `.env` predates the agent. Add both, as in First run, then `docker compose up -d --wait`. |
| `agent` unhealthy, logs say `password authentication failed for user "agent"` | `AGENT_DB_PASSWORD` changed in `.env` but the role still has the old one. `docker compose up -d --wait` reruns `agent-db-setup`, which sets the current password. |
| `medusa-admin-user` fails with `User with email: ... already exists` | The user is already in this database. Log in, or reset. |
