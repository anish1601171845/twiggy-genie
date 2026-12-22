# Security

## Threat model

| Asset | Threat | Control |
|---|---|---|
| Orders and money (simulated) | An order placed without consent, a replay, a double submit | Server-side confirmations bound to cart, total, address and profile. Each is single-use, expires after 5 minutes and is consumed under a row lock. `orders.confirmation_id` is UNIQUE, and an `IntegrityError` maps to `CONFIRMATION_ALREADY_USED`. A test fires 8 concurrent placements and gets exactly one order. |
| User safety | Diet or allergen violations | Deterministic matrix and allergen checks at search, add, preview and placement. Requests may only tighten restrictions. Allergens outside the dataset vocabulary return `ALLERGEN_INFORMATION_UNKNOWN`. |
| Other users' data | IDOR, token substitution, cross-user confirmation | Identity comes only from the verified JWT `sub`; there are no `user_id` parameters anywhere. Every query is scoped by owner. Foreign ids return the same `*_NOT_FOUND` / `INVALID_CONFIRMATION` error as unknown ids (no existence oracle) and are logged to `security_events`. |
| Agent integrity | Prompt injection in catalogue text, fake approvals in tool output or user text | See below. |
| Credentials | Token leakage | Argon2id password hashes. HS256 JWTs with `iss`, `aud`, `exp` and `jti`, 30-minute access tokens (4 hours for eval tokens). Opaque refresh tokens are stored as SHA-256 hashes and rotated; reusing one revokes the whole family. Tokens never appear in URLs, logs or tool output (tested). |
| Availability | Abuse | Rate limits on eval tokens, login and chat. 64 KB body limit. Per-turn tool-call cap and tool timeouts. |

## Prompt-injection defenses

1. **Trust boundary.** Restaurant and dish text is data. It never enters the model's instruction channel. The only prompt with instructions (`INTENT_EXTRACTION`) contains the user's message and a small state summary, never catalogue text.
2. **Structured fields only.** Commerce decisions read typed columns (diet, allergens, price, hours), never descriptions.
3. **Sanitize and label.** Descriptions are exposed only as `untrusted_description`, with suspicious sentences removed and `description_flagged` set. Detection is heuristic and used only for flagging and hiding; safety never depends on it.
4. **Authorization independent of model output.** The address comes from the user's stored default. A confirmation is valid only for its owner. `place_order` is unreachable from Genie's ordinary tool loop. The LLM may refine an intent but can never produce `CONFIRM_ORDER`, and it can only *add* allergens or tighten diet.
5. **Approval only from a genuine user turn.** The gate requires a pending confirmation in persisted state *and* a current turn that is a user message or button whose `confirmation_id` matches the latest preview. Tool output is never parsed for intent. Tests cover a user message containing `{"approved": true}` and the R096 "pre-approved" restaurant.

## High-value orders (above ₹2,000)

The preview sets `requires_high_value_confirmation`, and `place_order` returns `HIGH_VALUE_APPROVAL_REQUIRED` until approval state is stored server-side. A boolean from a model can't bypass this.

- **Web app (REST):** the checkout page needs a 6-digit code. It is derived by HMAC from the confirmation id and shown only to the authenticated account holder (`GET /api/confirmations/pending-approvals`, Profile page).
- **Genie:** the first "yes" triggers an explicit second step. The user must type `CONFIRM <total>` or press the high-value approval button. Only then does the gate look up the code server-side (same user) and call `approve_high_value_order` followed by `place_order`.
- **External MCP hosts:** `approve_high_value_order(confirmation_id, approval_code)` needs the code, which is never returned by any MCP tool. The human reads it in the Twiggy app and gives it to their assistant. Wrong codes are rejected and logged.

## Consent responsibility for external MCP hosts

A `confirmation_id` proves that a valid preview exists. **It does not prove a human said yes.** Twiggy enforces everything that is machine-verifiable: validity, ownership, freshness, unchanged cart, price, profile and address, all guardrails, and the high-value code. External MCP hosts (Claude, Cursor, …) are responsible for showing the preview to their user and calling `place_order` only after explicit approval. The tool description says so, and `place_order` carries `destructiveHint: true` so hosts can ask for confirmation. Genie implements this contract in code.

## Streamable HTTP specifics

- `/mcp` runs stateless with JSON responses. Each request is authenticated by `MCPAuthGate`, and each tool re-derives the user from *that request's* `Authorization` header. A supplied `Mcp-Session-Id` grants nothing.
- Browser `Origin` headers are checked against `CORS_ORIGINS` plus `MCP_ALLOWED_ORIGINS`, and others get a 403. This blocks DNS-rebinding and cross-site requests. Non-browser clients send no Origin.
- Behind proxies, turn off response buffering for `/api/chat` and `/api/orders/*/events`. `X-Accel-Buffering: no` is already sent.

## Web security

- Parameterized SQL only (SQLAlchemy). Tested with injection strings.
- React escapes text, and `react-markdown` renders no raw HTML. Stored `<script>` strings are inert (tested at the API level).
- Security headers on API and frontend: CSP, `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, HSTS. CORS is restricted to configured origins.
- Access logs record method, path, status and latency only: no bodies, query strings or headers.
- Configuration validation refuses placeholder or short `JWT_SECRET` values in production and evaluation, and refuses `ENABLE_EVAL_ENDPOINT=true` with `APP_ENV=production`.
- CI includes gitleaks (secrets), `pip-audit` and `npm audit`.

## Known limitations

- The web app keeps tokens in `localStorage` for simplicity. Combined with strict escaping and CSP the risk is reduced, but httpOnly cookies would be stronger.
- Rate limits are in-memory per process. Use Redis for multi-instance deployments.
- `/api/eval/token` creates users without credentials by design. Run it only on an isolated evaluation deployment (`APP_ENV=evaluation`, separate database).
- Allergen data is restaurant metadata, not a medical guarantee. The UI states this.
- The Docker images were not built in the development sandbox (registry access was blocked). The Compose file was validated with `docker compose config`.
