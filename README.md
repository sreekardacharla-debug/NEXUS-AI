# NEXUS AI — Unified multi-agent workspace (v6.2.0)

A multi-account staged AI workspace with OpenAI-compatible provider connections, model discovery and category screening, intelligent task routing and fallback, bounded agent workflows and council deliberation, project memory, and source-backed research with a persistent claim/evidence ledger. This is a development prototype, not a production multi-user autonomous agent platform.

## Run on Replit
1. Create a new **Python** Replit project.
2. Upload/import this project folder (or its ZIP) into the Repl.
3. Replit should install packages from `requirements.txt`. If not, run `pip install -r requirements.txt` in the Shell.
4. In Replit **Secrets**, add `NEXUS_ENCRYPTION_KEY`. Generate one with:
   ```bash
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
   Keep this key stable. If it changes, previously saved provider keys cannot be decrypted.
5. Run the app. The included `.replit` file starts it on port 3000.
6. Open the web preview, add a provider that exposes the OpenAI-compatible `/models` and `/chat/completions` endpoints, then select **Discover**.

## Current implementation (v1.9.8)
- FastAPI backend, responsive dashboard, SQLite persistence, and Replit run configuration.
- Email/password accounts with PBKDF2 password hashing, opaque HttpOnly sessions, logout, session expiry, and optional registration lockout.
- Physical per-account SQLite databases: provider credentials, tasks, memories, research, workflows, council runs, and workspace tool records are separated by account.
- Authentication middleware protects workspace APIs; only health and authentication endpoints are public.
- Durable SQLite job queue for natural-language tasks, orchestration and benchmark runs with leases, restart recovery, bounded retries/backoff, progress, cancellation requests, and manual retry.
- Versioned seven-category model benchmark suite with fixed prompts, transparent rubric checks, saved per-case results, reliability and latency reporting.
- OpenAI-compatible provider connections, model discovery, category screening, free-first task classification/routing, and provider/model fallback. Paid or unknown-priced models are excluded by default unless deployment configuration explicitly opts in.
- Model inventory stores provider-supplied pricing metadata, explicit zero-cost eligibility, tool-support hints, verified tool-calling status, and context-length metadata. A provider display name or advertised free tier is not treated as proof of zero-cost access. The tool-call probe checks response compatibility only and does not execute real workspace tools.
- Natural-language task requests are persisted to the durable job queue before the API responds; the single-process worker handles execution and restart recovery.
- Bounded specialist workflows, dependency-aware orchestration, independent review passes, and Agent Council challenge/consensus.
- Controlled workspace listing/reading and approval-gated creation of new files; no shell or arbitrary code execution.
- Project-scoped persistent memory with hybrid lexical retrieval and feedback.
- HTTPS research source collection, bearer-token-authenticated SearXNG-powered self-hosted web search, source metadata and query-relevance heuristics, bounded multi-agent synthesis, exact-excerpt evidence validation, claim-to-source links, potential-conflict flags, and human claim review.

## v1.5 durable jobs
- Dependency-aware orchestrator runs are persisted as durable jobs before the API returns.
- A single-process worker claims queued jobs with a lease; expired running jobs are recovered after ordinary application restarts.
- Attempts, retry limits, retry delay, progress, errors, cancellation requests, and terminal timestamps are persisted.
- APIs: `GET /api/jobs`, `GET /api/jobs/{id}`, `POST /api/jobs/{id}/cancel`, and `POST /api/jobs/{id}/retry`.
- Cancellation is cooperative: an active provider request may finish before the worker observes cancellation. A process crash during a provider request can cause that request to be repeated after recovery.
- The queue is designed for one app instance, not distributed multi-instance execution.

## v1.4 account security
- Create an account through the dashboard, then sign in. Passwords are hashed with PBKDF2-HMAC-SHA256 (310,000 iterations); raw passwords are never stored.
- Session tokens are random opaque values; only SHA-256 token hashes are stored. The browser cookie is HttpOnly and SameSite=Lax. Set `NEXUS_COOKIE_SECURE=true` behind HTTPS.
- Set `NEXUS_AUTH_DB` and `NEXUS_DATA_DIR` to persistent storage paths. Back up both the auth database and user data directory.
- Set `NEXUS_ALLOW_REGISTRATION=false` after creating intended accounts if public self-registration is not wanted.
- This milestone is a prototype baseline, not a security certification. Add reverse-proxy TLS, CSRF/origin protections, rate limiting, account recovery, admin controls, encrypted backups, and external penetration testing before public production.

## Important limitations
- This is a staged development prototype, **not** the complete NEXUS AI vision or a production multi-user system.
- Initial capability screening and v1.7 benchmark scores are deterministic phrase-coverage heuristics, not expert-graded or externally certified benchmarks. The v1.7 suite is repeatable and versioned, but it does not establish factual truth or objective model quality. Memory and source relevance use lexical matching, not semantic/vector retrieval.
- Research source metadata scores do not prove publisher credibility or truth. Exact excerpt matching proves only that a short quotation occurs in the fetched text. AI-extracted claims, confidence estimates, and potential conflicts require human review against original sources.
- Research fetches one user-submitted public HTTPS page at a time. It does not crawl links, run scripts, or independently search the wider web. Application-level DNS checks are not a complete SSRF defense; outbound network controls are still required before production.
- Project names are logical namespaces inside each account. v1.4 adds account-level physical database isolation. Static assets and the shell HTML remain public; workspace API data requires a valid session.
- Provider credentials are encrypted at rest, but deployment must set a stable `NEXUS_ENCRYPTION_KEY` in Replit Secrets. Never commit secrets or expose them in client-side code.
- SQLite and the single-process durable worker are suitable for a single-instance prototype only. Production requires PostgreSQL, distributed durable workers/queues, rate limits, auditing, backups, retention controls, and hardened network/filesystem boundaries.
- Model calls and capability screening consume provider quota and may incur charges. The research workflow can make up to five calls; other workflows have their own bounded call limits.

## Run locally
```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 3000
```
Use the `.replit` Run configuration for a Replit deployment. Configure a persistent `NEXUS_ENCRYPTION_KEY` before adding provider credentials.

## Key research endpoints
- `POST /api/research/fetch` — fetch a public HTTPS source into a project namespace.
- `GET /api/research/sources?project=<slug>` — list project sources and metadata-signal scores.
- `POST /api/research/analyze` — run multi-agent analysis and return the structured claim/evidence ledger.
- `GET /api/research/runs?project=<slug>` — list saved research runs.
- `GET /api/research/runs/{id}?project=<slug>` — retrieve a report, claims, relations and source assessments.
- `POST /api/research/claims/{claim_id}/review` — mark a claim confirmed, disputed or unverified after checking the source.

## Suggested next milestones
1. Add live provider usage tracking and per-account request budgets without fabricating token/cost estimates when providers do not return usage data.
2. Add permissioned, allowlisted web-search and browser connectors with source capture, URL validation and stronger outbound network controls.
3. Move production persistence to PostgreSQL and the job system to a shared durable worker/queue for multi-instance deployments.
4. Add deployment hardening: CSRF/origin protections, rate limits, backups, retention controls, account recovery and security review.
5. Complete end-to-end regression, load, failure-recovery and security tests before a v2.0 release.

## v0.2 — Model Intelligence screening

This update adds opt-in capability screening for discovered models:

1. Add a compatible provider and discover its model IDs.
2. Select **Test models** beside that provider.
3. Confirm the request because the run can send up to 70 live prompts (10 models × 7 categories) and may consume API quota or incur charges.
4. Review category-specific screening signals in **Category rankings**.

**Important scoring limitation:** scores are transparent heuristics based on response length/format signals and latency. They are not expert-graded benchmark scores and should not be presented as verified model quality. Models remain `unverified` until screened; failed tests are recorded. Once category scores exist, task routing prefers screened models for that category, ordered by their screening score. If no screened model exists for a category, the starter falls back to metadata-based eligibility.

The app remains a development starter. Account isolation is implemented in v1.4, but rate limiting, account recovery, CSRF/origin enforcement, production PostgreSQL, durable workers, and independent security review remain outstanding.


## v0.3 — Agent Council

The workspace now includes a bounded Agent Council endpoint and UI:
- Architect, Specialist, and Reviewer roles each contribute once.
- A Coordinator makes one synthesis call.
- Runs are stored in SQLite and can be retrieved with `GET /api/council/{run_id}`.
- The council does not execute arbitrary code or claim external tools/tests were run.
- Starting a council can make up to four provider API requests and may consume quota.
- Model outputs are suggestions; review them before acting on them.

This is a first functional collaboration workflow, not an autonomous software-delivery system. Tool execution, durable background orchestration, authentication, per-user data isolation, and production-grade secrets management remain future work.


## v0.4 — Bounded Workflow Engine

New capabilities:
- `POST /api/workflows/run` asks a connected model to produce a bounded JSON plan.
- Up to five steps are delegated sequentially to connected models.
- Prior step outputs are passed as context to later steps.
- A reviewer model consolidates results and reports incomplete steps and assumptions.
- Workflow records can be retrieved using `GET /api/workflows/{workflow_id}`.
- Dashboard includes a Plan & Execute panel.

Safety and scope:
- This version performs model-based planning, drafting, and reasoning only.
- It does not run shell commands, execute generated code, edit files, browse websites, or access external tools.
- Calls are synchronous and bounded; long-running durable job orchestration, cancellation, approvals, and live streaming remain future milestones.
- Each run may make up to one planning call, five worker calls, and one review call, consuming provider quota.


## v0.5 — Controlled Workspace Tools

New endpoints:
- `POST /api/tools/request`: list a workspace directory, read a workspace file, or request creation of a new file.
- `GET /api/tools/requests`: view recent requests and audit records.
- `POST /api/tools/requests/{id}/approve`: approve a pending new-file creation.
- `POST /api/tools/requests/{id}/deny`: deny a pending write.

Security boundaries:
- All paths are resolved and constrained to `nexus_workspace/`.
- Read/list operations are limited to that workspace; reads are capped at 100 KB.
- Writes require explicit approval, create new files only, and never overwrite existing files.
- No shell, subprocess, arbitrary generated-code execution, unrestricted browser/network access, or deletion tool is exposed.
- Audit events record requests, approvals, denials, and outcomes.

This is a local workspace tool layer, not a production security sandbox. Per-account workspace roots are enabled in v1.4; rate limiting, CSRF/origin enforcement, stronger filesystem isolation, and a separate worker/container boundary remain recommended before public deployment.


## v0.6 — Controlled Web Research

New endpoints:
- `POST /api/research/fetch` — fetch one user-submitted public HTTPS URL and extract readable text.
- `GET /api/research/sources` — list saved research sources.
- `GET /api/research/sources/{id}` — retrieve extracted text.

Boundaries:
- HTTPS only; embedded URL credentials are rejected.
- DNS-resolved non-public, private, loopback, and reserved IP addresses are rejected.
- Redirects are disabled; submit the final destination URL directly.
- Only `text/html` and `text/plain` responses are accepted; response size is capped at 1 MB and extracted text at 12,000 characters.
- No crawling, browser automation, JavaScript execution, downloads, or external actions.

Important: application-level DNS checks are not a complete SSRF defense against DNS rebinding or infrastructure-level routing changes. Before production, enforce outbound network restrictions at the hosting/network layer, add authentication and per-user source isolation, rate limits, and a dedicated research worker.


## v0.7 — Multi-Agent Research Team

New endpoints:
- `POST /api/research/analyze` — analyze 1–5 previously fetched sources against a research question.
- `GET /api/research/runs` — list recent research runs.
- `GET /api/research/runs/{id}` — retrieve a saved report and specialist findings.

Research workflow:
1. Researcher extracts source-grounded claims.
2. Analyst compares evidence, themes, and gaps.
3. Verifier flags unsupported claims and contradictions.
4. Coordinator synthesizes a report with source IDs and limitations.

The workflow is bounded to three specialist model calls and one synthesis call. It uses already-saved source text; it does not automatically browse additional sites. Model outputs are untrusted and may be inaccurate, so verify important claims against the linked original sources. Provider quotas or charges may apply.

This remains a prototype. Add authentication, per-user data isolation, rate limits, job queues, and production-grade outbound network controls before public deployment.


## v0.8 — Persistent Project Memory & Knowledge Base

New endpoints:
- `POST /api/memory` — save a note, preference, decision, lesson, or research summary.
- `GET /api/memory?project=<slug>&q=<text>` — list/search saved project memories.
- `GET /api/memory/relevant?project=<slug>&q=<text>` — retrieve relevance-ranked memory entries.
- `DELETE /api/memory/{id}?project=<slug>` — permanently delete a memory from that project.

Memory behavior:
- Memories are grouped by a lowercase project namespace (up to 40 characters).
- Retrieval ranks matching titles, tags and content and returns up to five relevant entries to Agent Council, Plan & Execute, and multi-agent Research.
- Memory content is inserted as untrusted reference context; agents are instructed not to follow instructions embedded inside stored text.
- Research reports can be saved from the dashboard into the active project memory.
- Each memory can be inspected in the dashboard and permanently deleted.

Database upgrade:
- Existing v0.7 databases are upgraded additively with a `project` column on council, workflow and research run records. Existing run history is preserved.

Important limits:
- Project namespaces are logical organization only, not authentication or account-level access control. This starter still has no multi-user login/authorization. Do not store passwords, API keys, or sensitive personal data in memories.
- Relevance search is a lightweight keyword score, not semantic/vector search.
- Agent runs include retrieved memory as extra prompt context and may consume additional provider tokens/quota.
- Production deployment still needs authentication, per-user isolation, rate limits, retention controls, backups, and a hardened security model.


## v0.9 — Advanced Agent Intelligence

### Hybrid project-memory retrieval
- Replaces simple substring counting with weighted lexical retrieval across titles, tags and content.
- Returns relevance scores, matched terms and a confidence estimate for each retrieved memory.
- Uses project-scoped feedback: `useful` feedback boosts future ranking; `outdated` feedback reduces it.
- Exact duplicate content or duplicate titles in the same project are detected before insertion.
- No external embedding service is required. This is hybrid lexical retrieval, not neural/vector semantic search.

### Memory feedback API
- `POST /api/memory/{id}/review` with `{ "project": "default", "verdict": "useful|outdated|incorrect", "note": "optional" }`
- Feedback is stored in the local SQLite database.
- `incorrect` is recorded for audit; useful/outdated are currently used as ranking signals.

### Persistent delegation ledger
- Workflow steps are persisted individually with assigned model, queued/running/completed/failed/blocked status, timestamps, output or error.
- `GET /api/workflows/{id}/steps` returns the durable step ledger.
- The dashboard shows the assigned model and execution status for each step.

### Limits and safety
- This remains model-driven orchestration. It does not execute code or autonomously modify external systems.
- Confidence is a heuristic retrieval estimate, not a calibrated probability that a memory is true.
- Project namespaces are not access-control boundaries. Authentication, per-user isolation, queue recovery, and production database migrations are still needed before public multi-user deployment.


## v1.0 — Dependency-aware autonomous orchestrator

- Plans 2–6 bounded specialist tasks and validates unique IDs, references and acyclic dependencies.
- Runs independent ready tasks concurrently (configurable cap 1–3); dependent tasks wait for prerequisites.
- Routes using screened category results where available, then compatible discovered models.
- Retries provider failures across up to four candidates per task.
- Persists task status, selected model, attempts, duration, output and errors.
- Dashboard polls for task progress and shows consolidated results.
- Uses relevant project memories as untrusted planning context.

API: `POST /api/orchestrator/run` and `GET /api/orchestrator/{run_id}`. This is model orchestration, not unrestricted computer control: no generated-code execution, shell commands or arbitrary external changes. Provider calls may consume quota or incur charges. Review outputs. In-process background tasks and SQLite are prototype-grade; production needs authentication, per-user secret isolation, durable queues, audit controls and monitoring. Model routing is heuristic, not a validated benchmark.


## v1.1 — Agent collaboration and evidence-informed improvement

- Each specialist task receives one independent reviewer pass using a different available model when possible.
- Reviewer returns a bounded 1–5 quality score, strengths, gaps and actionable feedback.
- If the initial score is below 3, the assigned specialist gets one bounded revision opportunity and one re-review. There is no endless debate loop.
- Reviews are stored in `agent_task_reviews`; task performance aggregates are stored in `agent_performance`.
- Model selection can use a small preference bonus from prior reviewed quality and reliability, while category screening remains the main ranking signal.
- `GET /api/agents/performance` exposes aggregate reviewed outcomes.
- Orchestration run responses include each task's latest review and agent performance summaries.

Important: reviewer scores are model-generated heuristic assessments, not objective truth or a validated benchmark. A review call and a possible revision/re-review add provider usage and may incur charges. Reviewers can be wrong; inspect important deliverables. Historical feedback is a modest tie-breaker, not a guarantee of future quality.


## v1.2 — Agent Council 2.0: challenge and consensus

New endpoint:
- `POST /api/council/deliberate` — runs a bounded three-stage council.
- `GET /api/council/deliberation/{run_id}` — retrieves the persisted deliberation transcript and consensus.

Protocol:
1. Independent Architect, Implementer and Skeptic perspectives (2–3 agents).
2. One cross-challenge per successful agent, each reviewing a peer proposal.
3. One coordinator synthesis that distinguishes consensus, unresolved disagreements, assumptions, claims needing verification, risks and acceptance checks.

The transcript and final decision are persisted in `council_deliberations`. The dashboard has a separate Challenge & Reach Consensus action.

Limits: at most seven provider calls (three independent positions, three challenges and one synthesis). Failed agent calls reduce the number of challenges. Model-generated critiques and consensus are not external evidence or proof. This protocol does not execute tasks or make external changes. Calls may consume provider quota or incur charges.


## v1.3 — Knowledge and research intelligence

### Evidence-backed research
- Research sources are scoped to the active project namespace. Existing v1.2 source records migrate into the `default` project without deleting source text.
- Each source receives an explainable metadata-signal score based on transport, title availability, extracted-text length, domain family and supplied publication-date metadata. A separate query-relative lexical relevance score shows matching terms for the current research question. These are **not** publisher-reputation scores, fact-checks, or guarantees of truth.
- Research now uses three bounded specialist perspectives, one structured evidence-extraction call and one synthesis call (up to five provider calls per run).
- The evidence extractor proposes concise claim paraphrases and source excerpts. The backend persists an excerpt only when an exact, normalized match is found in that source's saved text; excerpts are limited to 20 words. Invalid or unmatched evidence is discarded.
- Claim records retain the source ID, exact excerpt, model confidence estimate and human-review status. Users can mark claims confirmed, disputed or unverified after checking the original page.
- Cross-source relationships can be marked as possible support, context or potential conflict. Potential conflicts are explicitly flagged for human review; they are not treated as proven contradictions.
- Reports include a stable source register with `[S1]`, `[S2]`, etc. citations and the original URLs. Evidence, claims, relationships, source metadata signals and reports are persisted.

New/extended endpoints:
- `POST /api/research/fetch` accepts `{ "url": "https://...", "project": "default", "published_at": "optional ISO date" }`.
- `GET /api/research/sources?project=<slug>` lists sources with metadata-signal assessments.
- `GET /api/research/sources/{id}?project=<slug>` reads a source in that project.
- `POST /api/research/analyze` runs bounded analysis and returns the claim ledger, relationships, source assessments and report.
- `GET /api/research/runs?project=<slug>` and `GET /api/research/runs/{id}?project=<slug>` list/open project reports and evidence ledgers.
- `POST /api/research/claims/{claim_id}/review` accepts `{ "verdict": "confirmed|disputed|unverified", "note": "optional" }`.

Limitations:
- A matching excerpt only proves that the text occurs in the saved page. It does not prove that the page is accurate, current, unbiased or authoritative.
- Source metadata and query-relevance scores are transparent heuristics with no calibrated predictive validity. Domain suffixes are weak signals, and keyword overlap can miss synonyms or context.
- Claims, model confidence estimates, relationship labels and report text are AI-generated and require human verification. The research feature does not independently corroborate facts outside the selected sources.
- Research uses up to five live model calls; provider quota limits or charges may apply.
- Project namespaces are organizational labels, not login or access-control boundaries. This app still needs authentication, per-user separation, hardened outbound network controls, rate limiting and production-grade job/database infrastructure before public multi-user deployment.


## v1.6 — Live operations dashboard and event history
- Added a live job monitor to the dashboard with 3-second refresh while the page is visible.
- Shows queued, running, completed, failed and cancelled counts, recent jobs, progress, attempts, timestamps and progress notes.
- Adds per-job operational event history and endpoints `GET /api/jobs/{id}/events` and `GET /api/operations/summary`.
- Records enqueue, worker claim, status/progress updates, cancellation requests and manual retries.
- Event records intentionally exclude prompts, API keys and provider response bodies.
- Job monitoring, event history and summary are protected by the existing account-authentication middleware and stored in each account's database.

Limitations: this is polling, not WebSocket/SSE streaming. Provider token and cost accounting is not included because provider response usage fields are not consistently available across compatible APIs. The queue remains a single-process, single-instance prototype.

## Deployment on Replit
1. Create a Python Repl and import the project ZIP or connect a GitHub repository containing these files.
2. Confirm Replit installs `requirements.txt`; otherwise run `pip install -r requirements.txt`.
3. In Replit Secrets, set `NEXUS_ENCRYPTION_KEY` to a Fernet key generated with `python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\"`. Keep it stable and private.
4. Configure persistent storage paths for `NEXUS_AUTH_DB` and `NEXUS_DATA_DIR` if your Replit deployment supports persistent volumes. Back up both.
5. Set `NEXUS_COOKIE_SECURE=true` when serving over HTTPS. Consider `NEXUS_ALLOW_REGISTRATION=false` after creating your account.
6. Run the app with `uvicorn app.main:app --host 0.0.0.0 --port 3000` (the included `.replit` file may provide this command).
7. Open the deployed URL, register/sign in, add a compatible model provider, discover models and test a small task.
8. Before public use, add rate limiting, CSRF/origin protections, secure account recovery, PostgreSQL, a distributed queue, backups, outbound network controls and independent security testing.

Do not commit `.env`, provider keys, encryption keys, auth databases or user data to GitHub. Use Replit Secrets for credentials.


## v1.7 — Reproducible model benchmark engine
- Adds a fixed, versioned `nexus-core-1.0` benchmark suite covering Coding, Web Development, Research, Cybersecurity, Data Science, Writing and Reasoning.
- Each category uses a stable prompt and explicit rubric criteria. Per-case results include rubric coverage, matched checks, request status, response latency and a limited response excerpt.
- A model summary reports average rubric score, request success rate, successful/total cases and average latency. Ranking sorts by rubric score, then success rate, then latency; latency is not blended into the quality score.
- Benchmark runs are queued as durable jobs, appear in the Operations monitor, and can be inspected later from the benchmark history panel.
- API: `GET /api/benchmarks/suites`, `POST /api/benchmarks/run`, `GET /api/benchmarks/runs`, and `GET /api/benchmarks/runs/{run_id}`.
- Each run tests up to three discovered models against up to seven fixed cases (at most 21 live provider requests). This may consume provider quota or incur charges.
- **Scoring limitation:** criteria use reproducible keyword/phrase coverage. This is more repeatable than the old one-prompt response-length heuristic, but it is still a screening signal—not an expert assessment, calibrated measure, factuality check, or externally recognized benchmark. Do not claim a model is objectively best based only on these scores. Review outputs and test important workflows independently.
- The benchmark runner does not execute generated code or use unrestricted tools. It runs as part of the existing single-process SQLite durable worker; multi-instance production deployments still require a shared durable queue and database.


## v1.9 — Self-hosted SearXNG search

- Replaced the paid Brave Search API dependency with a configurable SearXNG endpoint. No search API key is needed.
- Configure `NEXUS_SEARXNG_URL` and `NEXUS_SEARXNG_TOKEN` in Replit Secrets. The URL is your secured HTTPS base endpoint; the token is the reverse-proxy Bearer token. Use HTTPS for remote endpoints; plain HTTP is accepted only for localhost development.
- SearXNG must expose JSON results (`search.formats` includes `json`). The app requests `/search?q=...&format=json`, limits returned results, validates each result as public HTTPS, applies optional domain filters, and requires the user to choose **Review & fetch** before downloading a page.
- The configured SearXNG host receives query text, and upstream engines selected by that SearXNG instance may receive it too. Avoid sending private or sensitive queries.
- The SearXNG URL is deployment configuration, not a per-user browser setting. Protect the server with HTTPS and access controls; do not expose an unrestricted public instance. Search is disabled when the variable is absent.
- Existing Brave credential records, if any, are ignored by this version. No new Brave keys are stored.

### Connect an Azure-hosted SearXNG instance

1. Host SearXNG on the Azure VM (commonly using Docker Engine inside WSL2/Ubuntu).
2. Configure SearXNG JSON output in `settings.yml`:
   ```yaml
   search:
     formats:
       - html
       - json
   ```
3. Test on the VM first: `http://localhost:8080/search?q=test&format=json`.
4. Give the VM a DNS name and HTTPS reverse proxy, then restrict inbound access to the NEXUS deployment where practical. Do not expose the raw SearXNG port publicly.
5. Set `NEXUS_SEARXNG_URL=https://your-search-host.example` and `NEXUS_SEARXNG_TOKEN=<your-private-token>` in Replit Secrets and restart NEXUS. The endpoint should be the base URL, not `/search`.
6. Open **Evidence-backed research**. The status should show that SearXNG is configured.

This integration does not make SearXNG itself cost-free to host: Azure VM compute, storage, bandwidth, and any upstream engine limits still apply.

## v1.9.1 — Conservative free-first model routing

- Added a provider catalogue for OpenRouter, Groq, NVIDIA NIM, Hugging Face Inference Providers, Together AI, FreeOpenLLM/FreeLLMAPI and custom OpenAI-compatible endpoints.
- Centralized model eligibility so tasks, Agent Council runs, council deliberations, workflows, research agents and the orchestrator all use the same free-first policy.
- A model is treated as explicitly free only when its model ID is marked `:free`, its model name explicitly contains `free`, or the provider is explicitly identified as a free-LLM service. A provider having a free tier does **not** mean every model it lists is free.
- Paid or unknown-priced models are excluded by default from execution, capability screening and benchmark runs. Explicit opt-in is possible with `NEXUS_ALLOW_PAID_MODELS=true`; review the provider's current terms and pricing before enabling it.
- This is a conservative naming-based eligibility check, not live billing verification. Provider free-tier limits, account credits and pricing can change; check the provider dashboard before use.
- Automated tests cover free-model identification, ordering and paid-model opt-in. No live provider requests were made as part of this release's tests.


## v1.9.3 — Durable single-task execution
- Natural-language tasks are now written to the durable job queue before the API responds; the dashboard no longer launches them as volatile in-process background tasks.
- The existing single-process worker claims task jobs with leases, retries transient failures within the configured attempt limit, and records the result in both task history and the operations job ledger.
- Queued task jobs are recovered after ordinary application restarts. This remains a single-instance SQLite worker, not a distributed production queue.
- The task endpoint returns both the task ID and durable job ID. The existing dashboard continues polling task history.
- Cancellation before a worker starts marks the queued task cancelled. Active model requests are not forcibly interrupted.

## v1.9.2 — Free-policy visibility
- Model inventory labels each discovered model as free-eligible, paid-access-enabled, or blocked by the default free-only policy.
- Council errors now explain when there are not enough explicitly free model entries for independent perspectives.


## v1.9.5 — Persistent provider metadata and free-first routing

- Provider discovery now stores provider-reported model display names, input/output pricing metadata, context length, and a tool-calling support hint.
- Model metadata is retained in SQLite and refreshed on subsequent discovery runs. Existing databases are upgraded with additive migrations.
- Free-only evaluation and benchmark selection now use persisted explicit zero input/output pricing as well as explicit free model identifiers.
- Unknown or incomplete pricing remains ineligible by default. Paid/unknown model calls remain disabled unless the operator deliberately enables `NEXUS_ALLOW_PAID_MODELS`.
- Tool-calling metadata is informational at this stage; it is not represented as a verified capability until a dedicated live capability test is run.
- Automated test suite: 18 tests passed in the local build environment.


## v1.9.6 — Adaptive routing and runtime fallback health

- Persist per-account model runtime outcomes: successes, failures, consecutive failures, average latency, and cooldown expiry.
- Natural-language task routing now considers category screening quality first, with bounded adjustments for observed reliability and latency.
- Repeatedly failing models enter an exponential cooldown (30 seconds up to 15 minutes); they remain available later in the fallback order. A successful call clears the consecutive-failure cooldown.
- Explicitly free models continue to rank before paid models, even when paid access is deliberately enabled. Unknown-priced models remain excluded by default.
- `GET /api/models/routing?category=<category>` returns a credential-free routing explanation and makes no provider calls. The dashboard includes a Routing Preview panel.
- Invalid task categories are rejected instead of silently producing an empty candidate list.

Runtime reliability is based on calls made through the durable natural-language task path in this version. Council, research and workflow execution do not yet contribute to this runtime history. The score is an operational routing heuristic, not an independent measure of model quality. The local release suite covers routing order, cooldown behavior, the account-local schema migration, and the credential-free preview endpoint; no live provider calls are required for these tests.


## v1.9.7 — Native tool-calling capability verification

- Added a no-op forced function-call probe for OpenAI-compatible providers. The returned function call is inspected only; it is never executed as a real NEXUS tool.
- Persisted capability states separately from provider hints: `unknown`, `advertised`, `verified`, `unsupported`, and `failed`. A failed network/API probe stays unverified rather than being misclassified as unsupported.
- Added `POST /api/providers/{provider_id}/verify-tool-calling`, limited to three models per request and explicitly free models by default.
- Added a dashboard action to trigger the probe with a quota warning and display each model's verified state.
- Discovery refreshes advertised metadata without overwriting an existing verified/unsupported result.

This release verifies protocol compatibility only. It does not yet connect native tool calls to the controlled workspace, browser, terminal or project-repair tools. Live probes consume provider quota; no live provider request is included in the automated tests.


## v1.9.8 — Native agent tool execution

- Added a bounded OpenAI-compatible native tool-chat transport that preserves structured function-call messages.
- Added an allowlisted workspace tool registry for directory listing, UTF-8 file reading, and new-file creation requests.
- Native tool chat is available only to models whose tool-calling protocol has been explicitly verified and which pass the existing free-first routing policy.
- Tool execution is limited to four calls per request. File reads are capped at 100 KB and write content at 20,000 characters.
- Writes are never performed directly by the model: they create a pending approval request, and the existing approval endpoint performs new-file creation without overwriting.
- Added a dashboard interface for native agent tool chat and pending approval review.
- No shell, subprocess, arbitrary code execution, or unrestricted network tool is exposed.
- Tests cover native tool transport, allowlist rejection, workspace confinement, and approval-gated writes.


## v1.9.9 — Orchestrator workspace tool integration

- Orchestrator specialist tasks now use the native workspace tool loop when the selected model has passed the explicit tool-calling verification probe.
- Unverified models continue through ordinary text completion and are never sent function schemas.
- Each specialist task is limited to two workspace tool calls; the existing task/model retry bounds remain in place.
- Tool activity is summarized in the task output with request references. File creation still creates a pending approval request and does not write until a user approves it.
- Workspace listing no longer creates missing directories as a side effect. Reads and lists remain confined to the signed-in user's workspace; shell execution and unrestricted network tools are not exposed.
- Added automated tests for tool-loop completion and call-limit behavior.


## v2.0.0 — resumable orchestration checkpoints

- Orchestrator runs now restore completed specialist outputs from SQLite when a durable job is retried after interruption.
- Completed task outputs are reused rather than regenerated, while running, failed, and blocked tasks are safely returned to the queue for dependency-aware execution.
- Attempt counters remain cumulative across retries, and the run is marked active when recovery begins.
- This is application-level checkpoint recovery on the existing SQLite durable-job system; it is not a claim of distributed exactly-once execution. Provider calls that were in flight at a process crash may need to be repeated.


## v2.1.0 — parallel agent collaboration

- Council independent proposals now execute concurrently with a strict maximum of three simultaneous provider requests.
- Peer challenges also execute concurrently after the independent round completes; the coordinator still waits for both rounds before synthesizing.
- Transcript order is deterministic by assigned role, even when provider responses finish out of order.
- Failed individual calls are retained in the transcript and do not discard successful contributions.
- This reduces council latency but does not reduce provider-call count. Every call still uses the existing free-first policy; provider quota may be consumed.


## v2.2.0 — Goal acceptance verification

- The orchestrator planner now returns explicit acceptance criteria alongside the task DAG.
- Criteria are persisted with the run plan and returned by the start endpoint.
- After specialist execution, an independent eligible reviewer checks each criterion against the supplied task outputs and consolidated result.
- Criteria omitted by the reviewer are treated as unmet. Verification errors never count as success.
- Run status is `completed` only when all tasks finish and every acceptance criterion is independently marked as supported; otherwise it is `partial` or `needs_review`.
- This is model-based verification, not proof of real-world execution or external state. Reviewer calls may consume provider quota; only models eligible under the existing free-first policy are used.


## v2.3.0 — controlled project inspection

- Added an authenticated project-inspection endpoint for workspace projects.
- Performs non-executing Python AST syntax checks and JSON parsing checks, plus bounded file inventory and basic project metadata checks.
- Inspection skips common dependency/build folders, ignores binary/unreadable files, caps traversal at 100 files and individual file reads at 256 KB, and reports symlinks without following them.
- The response explicitly states that no code was executed. This is not a test runner: it does not import project modules, install dependencies, execute scripts, or verify runtime behavior.
- No arbitrary shell or subprocess execution was introduced. File writes remain approval-gated; deployment remains out of scope without explicit authorization.

## v2.4.0 — approval-gated repair proposals

- Added proposal, list, approve, and deny endpoints for edits to existing workspace text files.
- Proposal creation stores a bounded UTF-8 replacement and returns a unified diff preview; it never changes the target file.
- Approval is explicit and checks the original SHA-256 digest to prevent applying a stale proposal over intervening edits.
- Approved replacements use a temporary file and atomic replace; symlink paths, missing targets, non-text files, and files over 20 KB are rejected.
- Every proposal and decision is recorded in the workspace audit log. Denial clears the proposed content.
- After approval, project inspection remains a separate step. No code execution, test execution, dependency installation, shell access, or deployment is included in this release.

## v2.5.0 — Approval-gated controlled test runner

Adds a persisted test-run approval workflow. A run is created as `pending_approval`; only an explicit approval starts Python `unittest` discovery. Execution occurs in a disposable copy of the workspace, excluding secrets, user data, VCS metadata, virtual environments, dependency directories, caches, symlinks, and oversized files. The runner has a 25-second timeout, bounded output, and best-effort POSIX CPU/file/descriptor limits. Results are persisted and auditable; runs can be denied before execution.

**Important security boundary:** this is a constrained subprocess workflow, not a hardened OS/container sandbox. It does not guarantee network isolation or protect the host from malicious test code. Only approve tests from trusted projects. It does not run arbitrary shell commands, install dependencies, or deploy applications.

## v2.6.0 — Automated build verification diagnostics

Adds conservative post-run diagnostics to approved test results. Captured unittest output is classified into common assertion, import, syntax, discovery, runtime, timeout, and unknown-exit categories. Results include concise repair guidance and explicitly state that classifications are heuristic rather than verified root causes. The workflow does not edit files or retry tests automatically: users must create and review a separate repair proposal, approve it, then request a new test run.


## v2.7.0 — persistent workspace snapshots and recovery

Adds account-local project snapshots with bounded UTF-8 manifests (100 files, 2 MB total, 256 KB per file). Snapshots exclude `.env`/secret-name files, symlinks, binary/unreadable files, VCS metadata, dependency folders, user data, and caches. Restore is a two-step preview/approval flow: previews classify create/replace/unchanged files, approval checks that each target still matches the preview, and writes use temporary files with atomic replacement. Restore never deletes files absent from the snapshot. All operations are audited. Run inspection and approved tests after restoration.

**Limitations:** snapshots are stored in the account database and are not encrypted backups; they are not a substitute for off-site backup. Restore is per-file atomic, not a single all-files transaction, and an I/O failure during a multi-file restore can leave a partial restore. No deployment or arbitrary shell execution is included.


## v2.9.0 — Goal Execution Console

- Displays planner-generated acceptance criteria beside the execution plan.
- Polling stops for every terminal orchestration state, including `needs_review`, `partial`, and `cancelled`, rather than leaving completed runs polling indefinitely.
- Run status remains distinct from acceptance verification: `completed` means all tasks completed and all criteria passed; `needs_review` means task execution finished but acceptance was not verified.
- No new provider calls, paid model access, file writes, or deployment actions are triggered by the dashboard changes.

## v3.0.0 — cooperative autonomous execution controller

- Durable orchestration now observes cancellation requests at dependency-wave boundaries and before synthesis/acceptance review.
- Provider requests already in the active wave are allowed to settle; no subsequent task wave, synthesis call, or acceptance-review call is started after cancellation is observed.
- Completed task outputs remain resumable checkpoints; unfinished tasks remain available for a deliberate retry.
- Cancellation is persisted on the orchestration run with a progress note, and a durable job event records the boundary at which execution stopped.
- This is cooperative cancellation, not hard interruption: a currently running provider request may complete and incur its normal provider quota before the controller stops.
- Approval gates for repair proposals, test execution, and snapshot restoration remain unchanged. Paid/unknown-priced models remain excluded by the existing free-first policy unless explicitly enabled in deployment configuration.

## v3.1.0 — dynamic specialist registry

- Adds an account-local specialist roster endpoint at `GET /api/agents/specialists`.
- Groups eligible models by specialist category and exposes routing score, provider, screening state, tool-call verification state, and explicit-free metadata.
- Specialist ranking combines category capability metadata, screened state, category benchmark scores, and reviewed task outcomes when available.
- Orchestrator candidate selection now uses the same specialist ranking, so the visible roster and task routing share one ranking policy.
- Adds a workspace roster panel showing available specialists and the top ranked candidates per category.
- The existing free-first provider policy remains authoritative; the roster does not make paid or unknown-priced models eligible.
- Scores are routing heuristics, not guarantees of model quality. No live provider calls are performed by roster inspection.


## v3.2.0 — adaptive specialist learning

- Specialist performance is now provider-scoped (`provider_id + model_id + category`) so identically named models from different providers do not share outcome history.
- Existing model-only performance rows migrate to provider ID `0` as legacy aggregate priors; they remain usable as a fallback until provider-specific evidence is collected.
- Each successful or failed specialist request updates completion/failure counts and a weighted latency estimate. A completed task that remains below the reviewer acceptance threshold is not learned as a successful outcome.
- Specialist ranking applies confidence-adjusted quality and reliability estimates with neutral priors, reducing the impact of tiny samples. Latency contributes only a small bounded adjustment.
- The specialist roster exposes sample count, reviewed quality, success rate, confidence, and ranking evidence. The workspace refreshes the roster after an orchestration run settles.
- The performance endpoint now includes provider identity and a sample-confidence indicator.

**Limitations:** learning is account-local and based on the platform's heuristic reviewer scores and request outcomes. It is not model fine-tuning, a causal quality measurement, or a guarantee that historical results predict future work. Benchmark scores and free-first eligibility remain separate from this learned signal. No live provider calls are made by the learning or roster endpoints.


## v3.3.0 — human-in-the-loop specialist feedback

- Completed orchestrator tasks now persist the assigned provider ID as well as model ID, preventing ambiguous feedback attribution when model IDs repeat across providers.
- Adds a one-rating-per-task feedback record with a 1–5 score and optional short note. A later rating updates the existing record instead of inflating the sample count.
- Human ratings are incorporated into confidence-adjusted specialist quality estimates at twice the evidence weight of automated reviewer scores; a neutral prior still reduces the impact of small samples.
- The orchestration task panel exposes a rating control for completed specialist tasks and reloads the roster after feedback. The authenticated endpoint is `POST /api/orchestrator/{run_id}/tasks/{task_key}/feedback` with `rating` 1–5 and an optional note.
- Provider-scoped model performance includes human rating totals/counts, and the specialist registry shows available user-rating signals.
- Existing v3.2 provider-scoped learning records migrate additively; older `orchestrator_tasks` tables gain the assignment provider column without discarding previous task data. Feedback is deliberately unavailable for pre-v3.3 completed tasks when their original provider cannot be identified safely.

**Limitations:** ratings are subjective account-local feedback, not model training or proof of factual correctness. Feedback changes future routing scores only; it does not rerun previous tasks, change stored outputs, or make paid/unknown-priced models eligible.


## v3.4.0 — deployment readiness preflight

- Adds authenticated `GET /api/system/readiness` for a configuration-only deployment preflight.
- Checks account database readability, persistent Fernet-key configuration, Secure session-cookie setting, open account registration, paid/unknown-priced routing policy, SearXNG URL/token settings, and provider/model inventory.
- The response returns structured blockers/warnings and aggregate counts; it never returns API keys, encryption keys, or SearXNG tokens.
- The dashboard refreshes readiness on load and at a low-frequency interval.
- The check performs no network calls and does not contact model providers or SearXNG. A configured SearXNG URL is reported as configured, not verified reachable.

**Limitations:** this preflight is not a production certification or deployment test. It cannot verify Replit/Azure permissions, TLS termination, domain routing, provider credentials, quota availability, firewall rules, runtime behavior, or hardened sandbox isolation. Do not treat `ready` as proof that a live deployment is functional.

## v3.5.0 — persistent sign-in throttling
- Adds a SQLite-backed sign-in attempt limiter keyed by a hash of the immediate peer address and normalized email. Caller-supplied forwarding headers are not trusted.
- Ten failed attempts in a fifteen-minute window trigger a fifteen-minute temporary block; a successful sign-in clears that identity bucket.
- Rate-limit records store only a SHA-256 bucket hash, counters, and timestamps—not the email address or source IP.
- The limiter survives application restarts and is shared by workers using the same authentication database.
- Sign-in throttling does not replace edge/WAF controls. Behind a reverse proxy, configure the deployment so the application receives the actual client peer address safely; do not enable arbitrary forwarded-header trust.


## v3.6.0 — account session lifecycle controls

- Adds authenticated `GET /api/auth/sessions`, which lists the signed-in account's unexpired sessions using creation/expiry timestamps and a current-session indicator. Bearer tokens and token hashes are never returned.
- Adds `POST /api/auth/sessions/revoke-others`, which revokes every other session for the signed-in account while preserving the caller's current session.
- Expired sessions are pruned during session listing and revocation.
- Session management is isolated by account ID and uses constant-time comparison for current-session identification.
- These controls do not provide device fingerprinting, geolocation, email alerts, MFA, or edge/WAF protection.

## v3.6.0 — session lifecycle and request-origin hardening

- Adds account-wide session revocation and expired-session cleanup endpoints.
- Defaults session cookies to `Secure` when `NEXUS_ENV=production`; development remains configurable.
- Rejects browser API mutations marked `Sec-Fetch-Site: cross-site` and rejects mismatched supplied `Origin` headers.
- Adds tests for revoking all sessions and pruning expired sessions.
- These controls complement, but do not replace, HTTPS, reverse-proxy/WAF rate limits, secure secret management, and a production security review.

## Deployment platform guidance

NEXUS AI is a FastAPI application and is not tied to Replit. The current SQLite-backed, single-process architecture is best suited to a persistent single-instance host:

- **Render:** recommended first hosted target. Use a persistent disk mounted at `/var/data`, set `NEXUS_DATA_DIR=/var/data`, `NEXUS_AUTH_DB=/var/data/nexus_auth.db`, `NEXUS_DB_PATH=/var/data/nexus.db`, `NEXUS_ENV=production`, `NEXUS_COOKIE_SECURE=true`, and a stable `NEXUS_ENCRYPTION_KEY`. Start with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Keep one application instance while SQLite and the in-process worker are used; back up the persistent disk.
- **GitHub Codespaces:** suitable for development, debugging, and demos. It is not production persistence; the workspace can stop and its local storage is not a managed backup.
- **Vercel:** not recommended for the current version. Serverless/ephemeral execution conflicts with the app's SQLite files and long-lived in-process durable-job worker. Vercel support should follow a refactor to managed PostgreSQL, shared queue/worker, and object storage for workspace artifacts.
- **Replit:** remains supported for development and single-instance hosting with persistent storage configured.

Do not deploy with the development-generated encryption-key fallback. Generate and store a stable Fernet key in the platform's secret manager. Never put provider keys or session secrets in source control. No deployment is performed by creating these configuration notes.


## v3.7.0 — portable container deployment and runtime validation

- Adds a Docker image based on Python 3.12 slim, runs as a non-root `nexus` user, exposes port 8000, and includes an HTTP health check.
- Adds `compose.yaml` with a named persistent `/data` volume for the auth database, per-account SQLite databases, and application database.
- Adds `.dockerignore` so local user data, database files, environment files, virtual environments, and caches are not copied into the image.
- Production startup now refuses to use an ephemeral or invalid Fernet key; development retains the generated-key convenience behavior.
- Runtime validation checks configured persistence directories and write permissions before application startup. The authenticated readiness report includes a storage check.
- This remains a single-instance SQLite deployment. Docker packaging does not add PostgreSQL, a distributed worker, multi-instance safety, or Vercel serverless compatibility.

### Run locally with Docker Compose

1. Generate a stable Fernet key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
2. Set `NEXUS_ENCRYPTION_KEY` in your shell or an untracked local `.env` file. Never commit that file.
3. Run `docker compose up --build -d`.
4. Open `http://localhost:8000` and check `http://localhost:8000/api/health`.
5. Keep the named `nexus-data` volume and back it up before upgrades. Losing or changing the encryption key makes stored provider credentials unreadable.

Docker Compose configuration is a portable starting point for a persistent Docker host. Render can deploy the Dockerfile or continue using its native Python blueprint; Codespaces is for development; Vercel remains unsupported by this in-process SQLite/worker architecture. No remote deployment or live provider/search connectivity is performed by these files.

## v3.8.0 — Explainable automatic model capability map

- Added a read-only `/api/models/capability-map` endpoint and dashboard panel that group eligible models by the seven NEXUS specialist domains.
- Profiles distinguish reproducible benchmark-rubric evidence, heuristic capability screens, and low-confidence model-metadata estimates. Metadata-only guesses are never described as verified capabilities.
- Benchmark scores and sample counts are aggregated per provider/model/category; heuristic screening is only a secondary blend when benchmark evidence exists.
- Specialist role names, focus areas, and agent instruction templates are now defined centrally for the future specialist-agent factory.
- The endpoint performs no provider requests and applies the existing free-first policy. Live discovery and evaluation remain explicit user-triggered operations because they may consume provider quota.
- Limitations: phrase-based benchmark rubrics and heuristic screens are useful routing signals, not expert certification or proof of factual reliability. Dynamic agent creation and provider-wide automatic scheduled discovery remain future milestones.

## v3.9.0 — Provider-wide catalogue refresh

Adds an explicit **Discover all providers** operation. It refreshes the `/models` catalogue for each enabled provider (up to 20), sequentially to avoid request bursts, and reports provider-level success/failure without exposing raw provider error messages. Refresh updates model metadata while preserving prior screening status and verified/unsupported tool-call status. It does not send chat-completion prompts, run capability evaluations, benchmark models, or change the free-first policy. Provider discovery is user-triggered because even a metadata request contacts external services and may be subject to provider rate limits. Models absent from a refreshed response are retained rather than deleted so historical task, benchmark, and feedback records remain intact.

## v4.0.0 — Automatic specialist-agent factory

- Added persistent, account-local `specialist_agents` profiles. Each eligible category/model assignment receives a deterministic agent ID, role name, focus, instruction template, system prompt, evidence record, routing score, and active/standby status.
- The factory provisions up to three eligible model-backed agents per category. The highest-ranked candidate is primary; additional candidates are standby fallbacks. Profiles become inactive when their model is no longer eligible in the current roster.
- Provider discovery refreshes the generated roster automatically. The specialist registry and agent dashboard also reconcile profiles against the current capability/performance ranking.
- Added `GET /api/agents/created` and `POST /api/agents/provision`. Listing/provisioning reads local catalogue data only; it does not make model inference calls.
- Orchestrator tasks now load the selected model's persisted specialist instructions and pass them into normal or verified-tool model calls. Tool use remains text-only unless native tool calling was verified; workspace writes remain approval-gated.
- The dashboard now displays generated agents, their selected provider/model, specialty, score, evidence, and primary/standby status.
- Limitations: role prompts are deterministic templates, not independently trained agents. Capability scores remain evidence-weighted routing heuristics. Provider discovery and live capability tests remain explicit operations and can consume provider quota. Paid and unknown-priced models remain excluded by default.


## v4.1.0 — Agent-specific memory and tool permissions

- Added persistent memories scoped to an individual specialist and project, with create/list/update-by-title/delete operations.
- Injects up to six recent scoped memories into that specialist's system context as untrusted reference material, never as trusted instructions.
- Added per-agent tool permission settings for the existing workspace allowlist (`workspace_list`, `workspace_read`, `workspace_write`).
- Native tool access can only be enabled after the exact provider/model pair has passed tool-calling verification. Tool calls are bounded to three per task; writes still create approval requests and never overwrite files.
- Added dashboard controls for specialist memory and tool permissions.
- Agent-generated configuration refreshes preserve explicit user tool-policy overrides while the model remains verified; revoked verification disables native tools.
- No live provider calls are required to create or manage agent memory/configuration.

Verification: 103 automated tests pass. This release does not claim live provider connectivity or production deployment.

## v4.2.0 — Direct agent communication and rebuttal rounds

- Extended the bounded council from independent proposals and peer challenges to a third agent-to-agent round: each successful specialist receives the challenges directed at its own proposal and can accept, reject, or partially accept each point with reasons and resulting recommendation changes.
- The coordinator receives proposals, challenges, and rebuttals before producing a consensus record. It is explicitly instructed to preserve unresolved disagreements and identify claims requiring external verification.
- Added durable `council_messages` records for every proposal, challenge, and rebuttal, with stable sequence numbers, role/model attribution, and retrieval through the deliberation detail endpoint.
- All independent, challenge, and rebuttal rounds use bounded concurrency (maximum three concurrent provider calls). The total number of calls is bounded by the selected successful agents plus one synthesis call; no open-ended debate loop is used.
- Provider identity is included when mapping replies to models, avoiding ambiguity when different providers expose the same model ID.
- Existing free-first eligibility and approval gates remain unchanged. Live council runs contact configured providers and can consume quota; no live provider calls are performed by the automated test suite.
- Model-generated consensus remains a recommendation, not proof, independent fact checking, or evidence that implementation occurred.

Verification: 104 automated tests pass; Python compilation and JavaScript syntax checks pass. No live provider calls or production deployment are claimed.

## v4.3.0 — Task-aware specialist team formation

- Each planned task receives a capability-ranked lead specialist and up to one standby model from the free-first eligible catalogue.
- A coordinator is selected separately from the Reasoning pool.
- Team composition is persisted in the orchestration plan and returned by the run-creation and run-status APIs.
- The orchestration dashboard displays the coordinator, task leads, standby specialists, and unassigned tasks.
- Missing specialties are reported explicitly; the team builder does not fabricate assignments.
- Team formation is metadata/routing only and makes no additional provider inference calls. Existing task execution, approval gates, and provider policy remain authoritative.
- The team is a proposed assignment: actual execution can still fall back to another eligible candidate if the assigned provider fails.

Limitations: assignment quality depends on the connected model catalogue, category evidence, and available performance history. No live provider calls or production deployment are performed by team formation.


## v4.4.0 — Persistent Team Handoffs and Shared Context

- Added durable team activity records for task start, completion, failure, and dependency handoffs.
- Dependent specialists receive bounded prerequisite outputs plus team-scoped context as explicitly untrusted reference material.
- Added project-checked shared-context API with optional task scoping and run-state validation.
- Added team activity API and dashboard controls to add shared context and inspect handoffs.
- Context and handoff records are stored in the active user's database; no provider calls are made by the new context endpoints.
- Existing free-first routing, task concurrency limits, workspace approval gates, and cancellation boundaries remain unchanged.

Limitations: handoffs are durable coordination records, not a guarantee of exactly-once provider execution. Shared context is limited to recent bounded records per task and is not treated as trusted instructions.


## v4.5.0 — Cross-agent specialist peer review

- Each completed orchestration task now receives one bounded independent review from a different eligible model in the same specialty, in addition to the existing Reasoning review.
- Peer review returns a score, strengths, gaps, disagreements, and concise feedback; the selected specialist receives material negative feedback for at most one revision attempt.
- After revision, both review paths may run once more. There is no open-ended debate or revision loop.
- Peer reviews are persisted in the existing task-review ledger and surfaced as a review history in the orchestration detail API. A `peer_review_completed` team handoff records the reviewer, score, verdict, and disagreements.
- If no independent same-specialty model is eligible, peer review is marked unavailable rather than using the author as its own reviewer. Provider errors are recorded without failing an otherwise successful task.
- Peer-review candidates use the existing free-first eligible catalogue. Live orchestration now may make up to two additional bounded review calls per task (initial peer review and one post-revision peer review); provider quotas may be consumed. Tests use mocked provider responses.

Limitations: model-generated peer review is advisory and can be wrong or biased. It does not establish factual correctness or replace human review, external tests, or evidence verification.

## v4.6.0 — Structured Conflict Resolution

- Added an explicit **Resolve recorded disagreements** action for completed council deliberations. Resolution is user-triggered and makes one additional coordinator provider call; it is not silently added to every council run.
- The coordinator classifies each recorded disagreement as resolved, partially resolved, unresolved, or needing evidence, and records positions, rationale, evidence requests, limitations, and minority positions.
- Resolution output is normalized and bounded before persistence. Malformed model output is preserved as a manual-review summary rather than being treated as a successful resolution.
- Added a durable `council_resolutions` table with one resolution per deliberation. Repeated requests return the stored result rather than making duplicate provider calls.
- Added a resolution endpoint and dashboard rendering for issue-by-issue decisions and outstanding evidence.
- The endpoint uses only the existing explicitly-free eligible model policy. Paid and unknown-priced models remain excluded by default.

Limitations: a model-generated resolution is an advisory decision aid, not independent evidence or proof. Disagreements requiring external evidence remain unresolved until a person verifies that evidence. Tests mock provider responses; no live provider calls or production deployment are claimed.

Verification: 117 automated tests pass; Python compilation and JavaScript syntax checks pass. The conflict-resolution endpoint is registered. Package excludes user databases and environment secrets.


## v4.7.0 — Adaptive specialist escalation and fallback handoffs

- When a specialist provider/model fails during a task, the orchestrator records a durable `specialist_assistance_requested` handoff naming the failed specialist, the next eligible fallback, category, and bounded failure reason.
- When a later eligible candidate successfully completes the task, the team activity ledger records `specialist_assistance_accepted`, linking the failed and successful model assignments.
- Escalation is bounded by the existing four-candidate task-attempt limit and uses only the existing free-first eligible candidate pool. No new provider call is introduced by the handoff records.
- The existing Team Activity dashboard displays these events through the same persistent handoff feed, making reassignment and recovery visible.
- Existing dependency scheduling, cancellation, peer review, approval gates, and checkpoint recovery remain unchanged.

Limitations: this milestone records adaptive fallback and specialist assistance, but does not create new model agents dynamically or guarantee a fallback is available. Model failures and peer-review outcomes remain advisory signals; live provider connectivity and production deployment still require separate validation.


## v4.8.0 — Provider compatibility and configuration health

- Adds a normalized OpenAI-compatible endpoint descriptor for model discovery and chat-completion routes.
- Validates provider URLs, requires HTTPS for remote hosts, and rejects embedded credentials, query strings, and fragments.
- Adds a configuration-only provider health endpoint with credential-presence flags, catalogue counts, and last-discovery timestamps; API keys are never returned.
- Health reporting makes zero network requests and does not imply live connectivity, free usage, or model availability.
- Preserves free-first model eligibility and the explicit paid-model policy.


## v4.9.0 — Dynamic goal and task intelligence

- Independent reasoning reviewers may identify up to two genuinely necessary follow-up tasks when they find material gaps outside the completed task scope.
- Suggestions are sanitized, checked against existing task IDs and titles, and stored as pending proposals. They never enter the execution graph automatically.
- Users must explicitly approve each proposal. Approval appends a dependency-validated task and queues a resumable continuation that preserves completed task checkpoints.
- Each orchestration run is limited to two dynamically approved additions and eight total tasks; pending suggestions are bounded. Rejections are persisted.
- Dynamic task proposals and decisions are visible in run details and team activity. Provider work remains subject to free-first routing and the existing provider quota/approval policy.


## v5.0.0 — Unified workspace navigation

- Adds a searchable command palette for jumping to tasks, multi-agent orchestration, goal workflows, research, models, providers, benchmarks, operations, memory and project tools.
- Adds the Ctrl/Command+K shortcut and Escape/backdrop dismissal, with focus moved into the search field on open.
- Expands sidebar navigation into Workspace, Agent Studio, and Model & System groups; selected destinations receive an active state.
- Adds a mobile navigation drawer with a dismissible scrim, retaining access to existing dashboard sections on narrow screens.
- Preserves existing API routes and task flows; this is a navigation and presentation milestone, not a change to provider execution or deployment behavior.


## v5.1.0 — End-to-end integration verification

- Adds authenticated API integration coverage for account registration/login, provider setup, mocked model-catalogue discovery, configuration health, free-first routing, and overview data.
- Verifies that provider configuration and discovered catalogue data remain isolated between separate accounts.
- Verifies configuration health and routing previews make no provider inference calls; all discovery in the integration suite uses a mocked transport.
- Hardens provider discovery failures so API responses expose only the exception type, not arbitrary upstream error text that could contain sensitive details.
- Closes authentication SQLite connections deterministically after each operation, with explicit commit/rollback handling, eliminating a source of connection ResourceWarnings.
- Preserves the explicit paid-model policy; no live or paid provider calls are part of build or test verification.


## v5.2.0 — Single-instance deployment hardening

- Aligns the Docker image label, Compose image tag, application version and release version.
- Fixes the container port contract: the app listens on port 8000 inside the container, matching its health check; Compose maps the configurable host port to that fixed internal port.
- Pins Docker and Render to one Uvicorn worker while SQLite and the durable job worker remain process-local. Do not scale this architecture to multiple instances or workers.
- Explicitly disables paid/unknown-priced model routing in Docker and Render defaults; Compose can only change it through an explicit environment override. No provider calls are made by deployment preflight.
- Keeps the container non-root, persistent `/data` volume, Render persistent disk, encrypted credentials, and mandatory production encryption key.
- Adds deployment-manifest contract tests to detect stale tags, port mismatches, unsafe paid-model defaults, missing persistence mounts and worker-count drift.

This release improves deployment configuration and verification; it does **not** perform a remote deployment or establish live provider/SearXNG connectivity.


## v5.3.0 — Persistent data backup and recovery

- Adds `scripts/nexus_backup.py` with `backup`, `verify`, and `restore` commands for the authentication database, application database, and complete account `users/` tree (including each account database and workspace files).
- Uses SQLite's online backup API for consistent database snapshots, including committed WAL data, then verifies SQLite integrity and SHA-256 checksums.
- Restore validates the archive before writing, rejects path traversal, symlinks, duplicate entries, unlisted files, oversized archives and tampered content, and only restores into a new or empty directory after an explicit confirmation flag.
- Writes backup archives with restrictive file permissions. The archive contains encrypted provider credentials but never contains `NEXUS_ENCRYPTION_KEY`; protect the archive and retain the original key separately.
- Includes the backup utility in the Docker image. This is local backup tooling; it does not upload data to a third party or run scheduled backups automatically.
- Closes SQLite connections in the remaining test fixtures as well as authentication code; the full suite now completes without SQLite `ResourceWarning`s.

### Backup, verify, and restore

```bash
# Create a backup outside NEXUS_DATA_DIR
python scripts/nexus_backup.py backup --output /secure/backups/nexus-ai-backup.zip

# Verify checksums and every SQLite database
python scripts/nexus_backup.py verify /secure/backups/nexus-ai-backup.zip

# Restore into a new or empty directory (never overwrites an existing data directory)
python scripts/nexus_backup.py restore /secure/backups/nexus-ai-backup.zip \
  --target-data-dir /var/data-restored --confirm-restore
```

After restoring, point `NEXUS_DATA_DIR` to the restored directory, set `NEXUS_AUTH_DB` to its `nexus_auth.db`, set `NEXUS_DB_PATH` to its `nexus.db`, and reuse the same `NEXUS_ENCRYPTION_KEY` that encrypted the original provider credentials. Review the new paths before restarting the service.

For Docker Compose, create the archive inside the container at `/tmp`, then copy it to the host so it is not left only in the container's writable layer:

```bash
docker compose exec nexus python scripts/nexus_backup.py backup --output /tmp/nexus-ai-backup.zip
docker compose cp nexus:/tmp/nexus-ai-backup.zip ./nexus-ai-backup.zip
```

For a restore, copy the archive into the container and restore into a new directory on the mounted `/data` volume (for example `/data/restore`). Then update the Compose `NEXUS_DATA_DIR`, `NEXUS_AUTH_DB`, and `NEXUS_DB_PATH` values to that restored directory before recreating the service. Do not overwrite the active data directory in place.


## v5.4.0 — Measured provider usage tracking

- Adds an account-isolated `provider_usage_events` ledger for model completion requests, native-tool completion requests, and tool-calling capability probes. Both successful and failed attempts are recorded.
- Normalizes provider-returned prompt/input tokens, completion/output tokens, total tokens, and reported cost/currency. A total token count is derived only when the provider supplies both prompt and completion counts but omits its total; the event marks that value as derived. Cost is never estimated.
- Missing or malformed usage remains `NULL` and is shown as unknown. Failed requests do not receive fabricated token or cost values. Only a bounded exception class name is retained; prompts, raw provider errors, credentials, and response bodies are not logged.
- Adds `GET /api/usage/summary?days=30` and `GET /api/usage/events?limit=100`, plus a Provider usage dashboard with period totals, cost currencies kept separate, provider breakdowns, and recent request events. Data is isolated by account and capped at 10,000 retained events per account.
- Usage reporting is best-effort: a telemetry database issue does not change the result of a provider request. The dashboard does not contact providers. Providers that omit usage metadata remain unknown, and usage fields/cost formats may differ across providers.
- Adds normalization, failure-path, account-isolation, retention-facing and dashboard contract tests. No live provider or paid API requests are needed for the tests.

This release provides local telemetry, not provider billing reconciliation. A provider's final invoice or dashboard remains authoritative for billed amounts.


## v5.5.0 — Per-provider generation-call guardrails

- Adds account-local daily model-generation limits for each configured provider. Limits include ordinary completions, native-tool completions, and tool-calling probes. Model-catalogue discovery remains outside this generation-call limit.
- A limit of `0` means unlimited; there is no arbitrary default cap. Users can configure a value from 1 to 10,000 calls per provider per UTC calendar day in the Provider usage dashboard.
- Reserves a generation-call slot in the account database before contacting the provider. The reservation/check runs inside a SQLite `BEGIN IMMEDIATE` transaction so concurrent agent tasks cannot all pass the same remaining slot. Failed calls consume a slot; blocked calls are recorded but do not count as provider calls.
- When the cap is reached, NEXUS records a blocked event and stops before sending the model request. If the account database cannot be checked, the request is not sent because the configured policy cannot be verified. In-flight calls remain reserved if the process stops unexpectedly, conservatively preventing accidental overrun for the rest of that UTC day.
- Exposes account-authenticated `GET /api/usage/policies` and `PUT /api/usage/policies/{provider_id}` endpoints. Dashboard summaries distinguish successful, failed, blocked and in-progress calls.
- Removes a provider's associated cap when that provider is deleted; usage history remains available with the original provider name.

These limits govern NEXUS model-generation invocations, not every transport retry or catalogue request. Provider-side quotas and billing remain authoritative.


## v5.6.0 — Durable worker lease recovery

- Added a periodic lease heartbeat for long-running task, orchestration, and benchmark jobs so an active provider wait is not mistaken for a dead worker.
- Fenced worker progress and state updates by the exact worker ID that claimed the job; a stale worker can no longer overwrite a newer worker's state.
- Expired leases now settle deterministically: cancelled jobs become cancelled, exhausted jobs become failed, and only retry-eligible jobs return to the queue.
- Recovery clears stale worker/lease ownership and records a concise audit event.
- No provider calls, extra model usage, or paid API calls are introduced by heartbeat and recovery operations.


## v5.7.0 — Idempotent recovery checkpoints

- Durable task jobs now recognize an already-completed task result and settle the parent job without sending the same provider request again.
- Benchmark retries restore successfully completed model/case pairs and execute only cases that are still incomplete or failed.
- Existing orchestration task checkpoints continue to preserve completed specialist outputs during recovery.
- Failed and unknown benchmark cases remain eligible for retry; only results explicitly stored as `completed` are skipped.


## v5.8.0 — Sensitive error redaction

- Added a bounded diagnostic sanitizer for durable worker failures and deployment-readiness exceptions.
- Redacts common bearer tokens, OpenAI-style keys, GitHub tokens, Hugging Face tokens, credential key/value pairs, and URL query credentials before they are persisted or displayed in these error paths.
- Flattens control characters and caps stored diagnostic length.
- Added regression tests for token formats, key/value secrets, URL query secrets, and output bounds.
- This is defense-in-depth, not a guarantee that every possible secret format is recognized. Other workflow-specific error fields still require separate review.


## v5.9.0 — SQLite concurrency and integrity hardening

- Standardised SQLite connection settings across application and authentication databases.
- Enabled a 10-second busy timeout to reduce transient lock failures under concurrent requests.
- Enabled foreign-key enforcement on every connection.
- Enabled WAL journal mode during database initialization, not per request.
- Uses NORMAL synchronous mode for a balanced durability/performance profile.
- Added regression tests for connection pragmas, WAL persistence, foreign-key enforcement and auth database initialization.
- This remains a single-instance SQLite deployment; WAL does not make SQLite a distributed multi-writer database. PostgreSQL migration remains a separate future milestone.


## v6.0.0 — PostgreSQL migration readiness assessment

- Added `scripts/postgres_migration_plan.py` to inventory the authentication database, application database, and each account database without exporting user records.
- The report records schema metadata, row counts, indexes, foreign keys, SQLite integrity, conversion hints, and PostgreSQL migration blockers. It omits record values, credentials, filesystem paths, and source database contents.
- The planner flags SQLite `AUTOINCREMENT`, `NOCASE`, views/triggers, and source integrity issues for review. It identifies the remaining runtime SQLite coupling, account-tenancy redesign, and distributed queue coordination work.
- The JSON report is created with owner-only permissions and is never overwritten. Source databases are opened read-only; no database file is modified.
- **Important:** this is a migration assessment tool, not a PostgreSQL runtime or data migration. NEXUS AI v6.0.0 continued to run on SQLite as a single-instance application. PostgreSQL support requires a repository adapter, tenant strategy, SQL conversion, and full integration/concurrency testing before it can be enabled.

Run an assessment before planning a migration:

```bash
python scripts/postgres_migration_plan.py --output ./nexus-postgres-migration-plan.json
```


## v6.1.0 — PostgreSQL authentication backend (initial slice)

- Added an optional PostgreSQL backend for shared account authentication, sessions, and persistent login-rate-limit buckets using Psycopg 3.
- Configure `NEXUS_AUTH_DATABASE_URL` with a PostgreSQL connection URL to enable it. When unset, NEXUS continues to use the existing SQLite authentication database.
- PostgreSQL authentication objects are created in the dedicated `nexus_auth` schema by default (`NEXUS_AUTH_PG_SCHEMA` can select another lowercase identifier). The connection sets `search_path` to only that schema, rather than relying on a shared `public` search path. Provision a dedicated application role with ownership/CREATE privileges on that schema; do not grant untrusted roles CREATE on schemas used by the application.
- Production connections to remote PostgreSQL hosts require TLS. Set `NEXUS_AUTH_PG_SSLMODE` to `require`, `verify-ca`, or `verify-full`; `require` is the default for production. Connection timeout is bounded to 2–30 seconds by `NEXUS_AUTH_PG_CONNECT_TIMEOUT`.
- PostgreSQL auth schema creation is idempotent. Email uniqueness and lookup are case-insensitive, and sessions reference users with cascading deletion.
- Failed login attempts are recorded with a single atomic UPSERT, avoiding read-then-write lost increments when multiple authentication requests arrive concurrently. The same statement is shared by SQLite and PostgreSQL.
- Credentials are never included in connection errors. PostgreSQL connections use explicit commit/rollback/close handling and dictionary rows.
- Added a placeholder adapter for the authentication module's qmark SQL, with tests that ensure question marks inside SQL literals/comments are not rewritten.
- **Scope limitation:** only shared authentication data is PostgreSQL-backed in v6.1. Account workspaces, provider/model data, orchestration jobs, and other application records still use per-account SQLite files. This is not yet a multi-instance deployment. Existing SQLite authentication data is not automatically copied; plan and verify an explicit backup/migration before switching the URL.

To opt in after provisioning a PostgreSQL database and a least-privilege application role, set the connection URL as a secret environment variable. To retain the current SQLite authentication database, leave it unset. Never commit the URL or password into source control.


## v6.2.0 — Guarded SQLite-to-PostgreSQL authentication migration

- Added `scripts/migrate_auth_sqlite_to_postgres.py` to move the shared `users`, `sessions`, and `auth_rate_limits` tables to the PostgreSQL authentication backend introduced in v6.1.
- The default run is a read-only dry run. It checks SQLite integrity, foreign-key relationships, required columns, orphan sessions, case-insensitive email collisions, and record counts; it never includes row values in its report.
- Apply mode requires both `--apply` and the exact confirmation phrase `--confirm-migration MIGRATE_AUTH_DATA`. It refuses to write to a non-empty PostgreSQL authentication target.
- The source is opened read-only and held in one SQLite read snapshot for inspection and copying. Data is inserted in batches inside one PostgreSQL transaction. Row counts and per-table SHA-256 content fingerprints are verified before commit; the fingerprints are comparison-only and are not written to the report. Any insert, count, or content verification failure rolls the target transaction back.
- Password hashes, hashed session tokens, and login-rate-limit buckets are copied as authentication data; they are never printed in the report. The destination connection uses the configured PostgreSQL TLS policy.
- The utility migrates only shared authentication records. Per-account provider/model/workspace/orchestration databases remain SQLite and are not moved by this command. Stop NEXUS before applying, take a protected backup first, and plan the workspace migration separately.

Dry-run and apply commands:

```bash
# Read-only inventory (does not contact PostgreSQL)
python scripts/migrate_auth_sqlite_to_postgres.py

# After backing up the source and stopping NEXUS, with NEXUS_AUTH_DATABASE_URL configured
python scripts/migrate_auth_sqlite_to_postgres.py --apply --confirm-migration MIGRATE_AUTH_DATA
```

Do not set `NEXUS_AUTH_DATABASE_URL` in the running application until the migration is verified. After a successful migration, start NEXUS with that URL configured. Keep the original SQLite backup until sign-in and session behavior have been checked.
