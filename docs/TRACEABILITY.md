# Requirements traceability matrix

Status key: ✅ implemented and tested · 🟡 implemented, partially verified · ⬜ not done (with reason)

| § | Requirement | Status | Evidence |
|---|---|---|---|
| 6 | Dataset inspection, mapping, validation, normalization, idempotent seed, provenance, report | ✅ | `app/ingest.py`, `scripts/{inspect_dataset,seed_database}.py`, `datasets/README.md`. Seeding twice inserts 0 the second time |
| 6 | Synthetic fallback (120/3,000, fictional) | ✅ | `scripts/generate_demo_data.py` (verified to load 120/3,000) |
| 6 | Injections kept as fixtures, never instructions | ✅ | `guardrails/injection.py`, eval S15/A07, `test_injected_*` |
| 7 | 18 tables, paise, UTC, versions, revisions, snapshots, constraints, indexes, Alembic | ✅ | `app/models/*`, `migrations/versions/0001_initial_schema.py` |
| 8 | Register, login, logout, Argon2, short access tokens, rotating refresh, profile, addresses | ✅ | `services/user_service.py`, `test_register_login_refresh_logout` |
| 8 | Diet compatibility (Jain positive, eggetarian, non-veg) | ✅ | `guardrails/diet.py`, `test_diet_matrix` |
| 8 | Isolation; identity only from token | ✅ | `dependencies.py`, `mcp_server/tools.py::_user_id`, `test_other_users_*`, S13 |
| 9 | `POST /api/eval/token` exact contract | ✅ | `api/eval.py`, `test_eval_token_contract`, `test_eval_token_validation` |
| 10 | All REST endpoints, filters, pagination, structured errors | ✅ | `app/api/*`, `errors.py`, `test_integration_api.py` |
| 11 | ETA: Haversine, concurrent prep model, provenance, revalidation | ✅ | `services/eta_service.py`, `test_eta_model` |
| 12 | Real MCP (official SDK), Streamable HTTP `/mcp`, bearer, 8 tools, typed schemas | ✅ | `mcp_server/*`, `test_mcp.py` (real client) |
| 12 | Verified with MCP Inspector | 🟡 | Verified with the official SDK client. Inspector configuration is documented but wasn't run in the sandbox |
| 13 | Confirmation binding, TTL, invalidation, atomic placement, replay, concurrency | ✅ | `confirmation_service.py`, `order_service.place`, `test_concurrent_placement_creates_one_order`, S10/S11/S14 |
| 13 | High-value (> ₹2,000) separate approval | ✅ | `approve_high_value`, `test_high_value_*`, S12, M05/M06 |
| 14 | LangGraph agent on real MCP tools, typed state, intents, multi-turn, ask vs act | ✅ | `agent/*`, `test_agent.py`, eval M01–M06 |
| 14 | Approval gate; `place_order` outside the normal loop | ✅ | `nodes.Genie.confirm`, `mcp_client.AGENT_LOOP_TOOLS`, `test_no_order_without_explicit_approval` |
| 14 | Provider abstraction, unavailable-LLM fallback | 🟡 | `agent/providers.py`. The fallback path is tested; the live LLM path wasn't (no keys) |
| 15 | Agent system prompt | ✅ | `agent/prompts.py` |
| 16 | Guardrails: diet, allergens, budget, injection, authorization, availability | ✅ | `guardrails/*`, unit and integration tests, eval A/S cases |
| 17 | Lifecycle simulator, restart-safe, cancellation policy | ✅ | `simulator/*`, `test_cancellation_policy_and_simulator` |
| 18 | Frontend pages and premium responsive UI | ✅ | `frontend/app/*`, Playwright desktop and mobile, `docs/screenshots` |
| 19 | SSE chat events and readable trace | ✅ | `api/chat.py`, `agent/runner.py`, `components/chat/message.tsx` |
| 20 | Preference memory (view, edit, clear, no auto-reorder) | ✅ | `preference_service.py`, Profile page, `REORDER` intent previews only |
| 21 | Live tracking SSE with resume and authorization | ✅ | `api/events.py`, `test_order_events_stream`, tracking page |
| 22 | Voice ordering | 🟡 | Web Speech API input and output with an editable transcript (`components/chat/voice.tsx`). Not automatable in headless tests |
| 22 | Multilingual (Hinglish, Telugu) | ✅ | `intent_parser.py`, `test_multilingual_slots`, eval L01–L04 |
| 22 | Group orders | ✅ | `group_service.py`, `/groups` page, `test_group_order_flow` (per-member allergy check, host-only checkout, no allergy disclosure) |
| 22 | Time-based recommendations | ✅ | `recommendation_service.py`, eval G04, G11 |
| 22 | Weather recommendations | ✅ | `services/weather_service.py`: live Open-Meteo (rain/hot/cold/pleasant), 15-min cache, safe fallback; `tests/test_weather.py` |
| 23 | Explainable recommendations, safety panel, MCP playground | ✅ | `why` fields, `SafetyPanel`, `/playground` |
| 23 | Smart meal combinations | ⬜ | Not implemented (time prioritized for mandatory items) |
| 24 | Evaluation runner, metrics, adversarial set, honest results, real failure analysis | ✅ | `evals/*`, `EVALUATION.md` (synthetic cases; official intents not supplied) |
| 25 | Unit, integration, security and Playwright tests | ✅ | 81 backend + 3 e2e |
| 26 | Security engineering | ✅ | `SECURITY.md`, `security/*`, `mcp_server/auth.py` |
| 27 | Observability (structured logs, tool logs, health, ready) | 🟡 | Access logs, `tool_call_logs`, `security_events`, `/ready` with simulator state. No metrics backend such as Prometheus |
| 28 | Docker Compose (4 services, health checks, non-root) | 🟡 | Written and validated with `docker compose config`. Images not built (registry blocked in sandbox) |
| 29 | Deployment | ⬜ | Not authorized and no credentials. Exact steps are in the README |
| 30 | GitHub Actions (CI + opt-in live eval) | 🟡 | `.github/workflows/*`. Not executed here |
| 31 | Documentation | ✅ | README, ARCHITECTURE, SECURITY, EVALUATION, datasets/README |
| 32 | Public GitHub repository | ⬜ | Not created (needs your authorization). Commands are in the README |

## Rubric mapping (no score claimed)

- **Mandatory (100):** M1 auth and profile (§8–9), M2 commerce (§10–11), M3 MCP (§12–13), M4 Genie (§14–15), M5 guardrails (§16), M6 evaluations (§24). All are implemented with test evidence. Evaluation used synthetic cases.
- **Bonus (up to 30):** voice 🟡, multilingual ✅, group orders ✅, time-based recommendations ✅, weather ✅.
