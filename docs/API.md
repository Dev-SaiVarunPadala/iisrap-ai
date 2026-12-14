# IISRAP AI local API

IISRAP AI exposes a JSON API for fictional IT incidents. Use it on loopback with synthetic data. There is no authentication or role-based access control. Anyone with access to the API can supply a demo approver name. Remediation is limited to predefined simulations for the CPU, disk and service scenarios.

**Addresses.** With the manual startup configuration, the direct API origin is `http://127.0.0.1:8001`. Vite forwards `/api` from the frontend origin, normally `http://127.0.0.1:5173`, to that API. The separate local runner starts its backend on `8000`. Read the machine-readable schema at `GET /openapi.json` on the backend origin. See the [README](../README.md) for startup and the [architecture guide](ARCHITECTURE.md) for data flow.

## Conventions

- Paths below are complete. Replace `{incident_id}` with the integer returned by the API and `{proposal_id}` with the proposal’s returned string ID. The latter is generated as a UUID but accepted as a string path parameter. Scoped lookups require an existing incident with `0 < incident_id < 2^63`. A missing incident returns 404; a non-integer path value fails validation with 422.
- Send request bodies as JSON objects. The four input models (create, triage, decision and execute) reject extra fields. Routes without a documented body or query parameter require none. All GET routes below are read-only and create no audit event.
- Times are UTC strings. Severity values are `low`, `medium`, `high` and `critical`. Incident states are `open`, `investigating` and `resolved`. Examples illustrate the source contract using fictional data.

## Health and dashboard

| Method and path | Success | Response and conditions |
|---|---|---|
| `GET /api/health` | 200 | Returns `{"service":"iisrap-api","status":"ok"}` when the application is ready. The service identifier changed intentionally. Clients checking that value must expect `iisrap-api`. The handler returns 503 if called before initialization is complete. |
| `GET /api/dashboard` | 200 | Returns one SQLite read snapshot of all incidents, their outcomes, recent activity and recorded host samples. |

Both responses use `Cache-Control: no-store`. Health checks the application’s readiness flag. It does not probe infrastructure or query SQLite on each call.

The dashboard has integer fields `total`, `open` (all unresolved), `critical` (all critical regardless of state) and `resolved`, a `severity` object with counts for all four levels, and `simulated: true`. Its other fields are:

- `success_percent` is 100 × recovered verifications divided by recovered plus not-recovered verifications. Insufficient evidence is excluded. `mttr_minutes` averages creation-to-latest-resolution time for currently resolved cases with a resolution event. Both are numbers or null when undefined.
- `activity` contains up to ten incident-history events, newest first, with `incident_id`, `title`, `asset`, `severity`, `kind`, `status` and `at`. `assets` contains objects with a host `name` and an array of metric `samples` for CPU, memory, disk or service availability.

## Incidents and evidence

| Method and path | Success and response | Write, audit and route-specific behavior |
|---|---|---|
| `GET /api/incidents` | 200 · array of summaries | Newest creation time first, then descending ID. An empty match returns `[]`. |
| `POST /api/incidents` | 201 · detail | Creates an open incident, creation history and `incident_created` audit event. Repeating the request creates another incident. |
| `GET /api/incidents/{incident_id}` | 200 · detail | Includes history in event-ID order. |
| `PATCH /api/incidents/{incident_id}` | 200 · detail | A change adds history and `incident_updated`. Repeating the current values is a no-op. Trying to mark a resolved incident investigating returns 409. Triage never generates an investigation. |
| `GET /api/incidents/{incident_id}/evidence` | 200 · evidence object | Returns the incident’s stored metrics and logs, each ordered by time and ID. A new manual incident starts with two empty arrays. |

**List parameters.** Optional `severity` and `status` filters combine. Integer `limit` defaults to 50 (1–100); integer `offset` defaults to 0 (0–2147483647). For example, `GET /api/incidents?severity=critical&status=open&limit=10`.

**Write bodies.** Creation requires `title` (string, 1–160 characters), `asset` (string, 1–128) and `severity`. Optional `description` defaults to the empty string and allows up to 2000 characters. Creation trims surrounding whitespace. Triage accepts `severity`, `status`, or both. Its only writable status is `investigating`. An empty object or an explicitly null field returns 422.

Example creation body:

```json
{"title":"Review gateway disk usage","asset":"logs-01","severity":"high"}
```

**Response shapes.** A summary contains integer `id` and string `title`, `asset`, `description`, `severity`, `status` and `created_at`, plus nullable string `scenario`. Detail adds `history`, an array of objects with integer `id` and string `at`, `kind`, `status` and `severity`. Evidence contains integer `id`, string `asset`, `simulated: true`, `metrics` and `logs`. Each observation has a string `id` and `at`. Metrics add `name`, numeric `value` and `unit`; logs add `level` and `message`. Sharing an asset name with a seeded incident does not attach its evidence to a new case.

One metric from the fresh disk scenario’s evidence response:

```json
{"id":"disk-metric-disk-2","at":"2026-12-08T08:10:00Z","name":"disk","value":98,"unit":"%"}
```

## Investigation snapshots

| Method and path | Success and response | Write, audit and route-specific behavior |
|---|---|---|
| `POST /api/incidents/{incident_id}/investigations` | 200 · investigation report | Reads persisted evidence. Saves a new snapshot with `investigation_generated`, or returns the existing snapshot for identical evidence, provider and ruleset version. No request body. A findings-validation failure can return 500. |
| `GET /api/incidents/{incident_id}/investigations/latest` | 200 · investigation report | Latest saved snapshot by creation time, then ID. Returns 404 when none exists. |

A report contains string `investigation_id`, integer `incident_id`, `asset`, `simulated: true`, `provider`, `ruleset_version`, `created_at`, `findings` and nullable `trace`. The shipped API uses the deterministic provider without an LLM request.

- `findings` contains `summary`, `facts` (copies of stored observations), `hypotheses`, `assessment` and nullable `recommended_action`. Each hypothesis carries `explanation`, `evidence_ids`, qualitative `confidence` (`medium`), `rationale`, `limitation`, `alternative` and `suggested_action`.
- No supported hypothesis yields `insufficient_evidence` and a null recommendation. One or more matches yield `supported_hypothesis`; only a single match supplies an overall recommended action. An investigation does not approve or execute it.
- When present, `trace` gives `source`, `requests`, `latency_ms`, and nullable `attempted_model`, `prompt_version`, `fallback_reason`, `input_tokens` and `output_tokens`. New reports on the default path have source `deterministic` and zero model requests.

## Proposal, decision and execution

| Method and path | Success and response | Write, audit and route-specific behavior |
|---|---|---|
| `POST /api/incidents/{incident_id}/remediations` | 201 · new proposal, or 200 · matching proposal | No body. Uses the latest saved investigation. A new record starts pending and adds `proposal_created`. While eligible, a later call for the same incident, snapshot and incident version returns the existing proposal, including an already decided one. Missing investigation or ineligible recommendation, state or target returns 409. |
| `GET /api/incidents/{incident_id}/remediations/latest` | 200 · proposal | Latest by creation time, then ID. Returns 404 if absent. A pending proposal is rechecked for version, target and snapshot ownership; a failed check returns 409. |
| `POST /api/incidents/{incident_id}/remediations/{proposal_id}/decision` | 200 · decision with updated proposal | Records one decision and an `approved` or `rejected` audit event. An absent or foreign proposal returns 404. A prior decision, inactive incident, stale binding or unavailable bound investigation returns 409. |
| `POST /api/incidents/{incident_id}/remediations/{proposal_id}/execute` | 200 · execution | Consumes approval once and records `execution_succeeded` or `execution_failed`. An absent or foreign proposal returns 404. Pending, rejected, stale or consumed approval, or a missing approved decision record, returns 409. |
| `GET /api/incidents/{incident_id}/remediations/{proposal_id}/execution` | 200 · execution | Returns the saved outcome. An absent or foreign proposal, or no saved execution, returns 404. Use this read after an uncertain execution response. |

**Proposal.** The backend chooses the target and action from the incident and saved report. The incident must be open or investigating, and the report must match its ID and asset. The action allowlist contains `RESTART_PROCESS` (orders worker, medium risk), `CLEANUP_LOGS` (gateway debug log, low risk) and `RESTART_SERVICE` (catalog service, medium risk). The response contains string `id`, `investigation_id`, `action`, `target`, `risk`, `expected_impact`, `status` and `created_at`, plus integer `incident_id` and `incident_version`. Status is `pending`, `approved` or `rejected`.

**Decision body.** Both fields are required. Supply a trimmed `actor` string of 1–120 characters and `decision` equal to `approved` or `rejected`. The response contains `proposal`, `actor`, `decision` and `decided_at`. The name is demo attribution only. Approval records a decision; execution requires a separate request.

```json
{"actor":"fictional demo operator","decision":"approved"}
```

**Execution body.** Omit the body or send `{}` for the normal simulation. The only input field is the optional boolean `simulate_failure`, default false. Sending `{"simulate_failure":true}` consumes the approval and returns HTTP 200 with a recorded `failed` outcome. A successful simulation adds execution-linked synthetic measurements and a log. Execution rechecks incident version and target and conditionally claims the unconsumed proposal. Neither outcome resolves the incident.

The execution object contains string `id`, `proposal_id`, `action`, `outcome` (`succeeded` or `failed`), `started_at`, `completed_at` and `detail`, plus integer `incident_id`.

## Independent recovery verification

| Method and path | Success and response | Write, audit and route-specific behavior |
|---|---|---|
| `POST /api/incidents/{incident_id}/remediations/{proposal_id}/verify` | 200 · verification | No body. A new check records `recovery_recovered`, `recovery_not_recovered` or `recovery_insufficient_evidence`. A later request for that execution returns the saved result. An absent or foreign proposal returns 404. No execution for the incident/proposal returns 409. |
| `GET /api/incidents/{incident_id}/remediations/{proposal_id}/verification` | 200 · verification | Looks up the result by incident and proposal. Returns 404 when no matching verification exists. |

The result contains string `id`, `execution_id`, `proposal_id`, `status`, `checked_at` and `summary`, integer `incident_id`, and a string array `evidence_ids`. Verification checks linked metrics with matching incident, execution, signal and unit, measured strictly after completion and no later than verification.

- `recovered` requires successful execution and every required signal to pass. CPU requires host usage below 80% and worker share below 50%, both nonnegative. Disk requires nonnegative usage below 85%. Service recovery requires availability equal to 1 and at least one catalog process. Only this result resolves an incident.
- `not_recovered` follows failed execution or any failing eligible reading, including conflicting readings. Otherwise, a missing required signal yields `insufficient_evidence`. Both outcomes preserve an active case or reopen a resolved case.
- A resulting transition adds a separate `resolved` or `reopened` history and audit event in the verification transaction. Reading or reusing a saved verification does not repeat that transition.

## Audit and JSON export

| Method and path | Success and response | Parameters and behavior |
|---|---|---|
| `GET /api/incidents/{incident_id}/audit` | 200 · array of audit events | Integer `limit` defaults to 50 (1–100). Integer `offset` defaults to 0 and must be nonnegative. Ordered by event time, then numeric audit ID, ascending. |
| `GET /api/incidents/{incident_id}/report` | 200 · incident report | No pagination. The UI’s JSON export uses this same route. The handler assembles the report from persisted source records in one read transaction. |

Audit events have integer `id` and `incident_id`, string `at`, `kind` and `source_id`, an `actor_type` of `system` or `demo_attribution`, and string-to-string `metadata`. Nullable string references are `investigation_id`, `proposal_id`, `decision_id`, `execution_id` and `verification_id`. Audit writes check incident ownership and share a transaction with the operation they describe.

The report contains `simulated: true`, `incident` (detail including final status and history), `timeline` (audit events), `investigations` (saved reports) and `proposals`. Each report proposal includes `id`, `investigation_id`, `action`, `target`, `risk`, `expected_impact`, `status`, `created_at` and three independently nullable records:

| Record | Fields when present |
|---|---|
| `decision` | `id`, `actor`, `actor_type` (`demo_attribution`), `decision`, `decided_at` |
| `execution` | `id`, `outcome`, `completed_at` |
| `verification` | `id`, `status`, `summary`, `evidence_ids` |

For example, these selected fields from an approved proposal describe a decision with no recorded execution or recovery check:

```json
{"status":"approved","execution":null,"verification":null}
```

## Errors and retries

| HTTP status | Client interpretation |
|---|---|
| 404 | The requested incident, scoped resource or saved result is absent. A proposal owned by another incident cannot be used through this incident’s route. |
| 409 | A workflow precondition failed, approval was consumed, or an incident update encountered a stale version. Read the latest state before deciding what to do next. |
| 422 | A path, query or body failed validation. Framework validation errors typically have a `detail` array. The explicit empty/null triage check returns a `detail` string. |
| 500 | The investigation handler could not validate generated findings. |
| 503 | The health handler saw incomplete initialization, or a database operation raised a handled SQLAlchemy error. |

Example error body for executing a rejected proposal:

```json
{"detail":"Only approved proposals can be executed"}
```

Retry descriptions above apply to successive calls against committed state. There is no client-supplied idempotency key or general guarantee that overlapping POST requests receive the same response. After an uncertain write, inspect the incident, proposal, execution, verification or report before issuing another write.
