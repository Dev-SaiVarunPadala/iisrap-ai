# IISRAP AI architecture

IISRAP AI is a local, operator-facing simulation of IT incident response. It is designed for a controlled demonstration using fictional incident data. The application does not enforce user identity or single-user access. An operator can trace a finding back to the metrics and logs that support it, review the proposed action, and see which measurements justified resolving the incident. Three separate records answer three different questions: who approved the simulation, what it did, and whether recovery was confirmed. All telemetry and remediation effects are synthetic.

## Components and request flow

```mermaid
flowchart LR
  UI["React and TypeScript in the browser"] -->|"Same-origin /api requests"| V["Vite proxy"]
  V --> A["FastAPI routers"]
  A --> I["Incident and investigation handlers"]
  A --> R["Decision, execution and verification handlers"]
  A --> Q["Dashboard, audit and report queries"]
  I --> S["SQLAlchemy session"]
  R --> S
  Q --> S
  S --> D[("Local SQLite database")]
```

- **Browser and proxy.** `Dashboard` in `frontend/src/main.tsx` reads health and dashboard data and uses the URL hash to select the incident workspace. In the documented manual configuration, Vite serves the UI on loopback port `5173` and forwards `/api` to `127.0.0.1:8001`. Changing the frontend port leaves the proxy target unchanged. The separate local runner starts its API on `8000` and probes the API and UI directly. Its readiness message cannot establish that the browser reached the intended API. A static build also needs same-origin API routing. See the [README](../README.md) for setup.
- **Incident workspace.** `IncidentWorkspace` loads the selected incident and its evidence in parallel. The client checks the incident ID, asset and simulation flag before `Explorer` displays observations by time and type. `Investigation`, `Remediation` and `AuditReport` make separate API requests. Verification triggers a reload of the case and report.
- **Backend.** `backend/app/main.py` registers the feature routers and owns the SQLite engine for the FastAPI application lifespan. Data handlers receive a SQLAlchemy session through `incidents.get_session`. For example, creating a case validates the input, inserts an open incident and creation history, adds the audit reference and commits them together. Triage can change severity or mark a case investigating. Generating findings requires a separate request.

## Persistence

SQLAlchemy maps eleven tables in `backend/iisrap.sqlite3`. Each connection enables SQLite foreign keys. The model definitions live with their features, under `backend/app/`.

| Module | Models | Relationship |
|---|---|---|
| `database.py` | `Incident`, `Event`, `Metric`, `Log` | Each history event, metric and log belongs to one incident. The incident version detects overlapping updates. |
| `investigation/api.py` | `Snapshot` | Stores the structured investigation report and its incident ID. |
| `remediation.py` | `Proposal`, `DecisionRecord`, `Execution`, `ExecutionObservation`, `Verification` | A proposal references a snapshot. A proposal can have one decision and one execution. Observation links identify the metrics produced by an execution. Each execution can have one verification. |
| `audit.py` | `AuditEvent` | Each lifecycle entry identifies its incident and references the business record that produced it. |

On fresh startup, `scenarios.initialize` seeds the CPU, disk and service incidents and indexes their creation history. On an existing installation, startup checks the database marker and schema before creating missing tables for a recognized layout. It preserves existing incidents without reseeding. Filename migration is a separate operator-invoked utility in `migrate.py`. Follow the backup and cutover safeguards in the [README](../README.md) before using existing data.

## From evidence to resolution

```mermaid
flowchart TD
  I["Select incident and inspect evidence"] --> F["Generate or reuse investigation snapshot"]
  F -->|"No single supported action"| H["Review findings only"]
  F -->|"Eligible recommendation"| P["Create proposal for this target and incident version"]
  P --> D{"Demo decision"}
  D -->|"Reject"| B["Execution blocked"]
  D -->|"Approve"| X["Separate request consumes approval and records execution"]
  X --> V{"Verify execution-linked measurements"}
  V -->|"Recovered"| Z["Resolve incident"]
  V -->|"Failed or insufficient evidence"| O["Keep active or reopen"]
```

**Investigation.** `POST /api/incidents/{incident_id}/investigations` reads the incident’s stored evidence. `DeterministicProvider` evaluates metrics at the latest sampling time and corroborating logs from the preceding five minutes. The disk rule also compares the latest log size with the prior sample. Findings separate copied observations from hypotheses, cite evidence IDs, and give a qualitative confidence label, an alternative and a limitation. Grounding validation checks fact copies and citation membership. Zero matching rules yields `insufficient_evidence`. Multiple matches retain the hypotheses but suppress the overall action recommendation.

The snapshot key hashes the provider name, ruleset version and serialized incident evidence. Repeating a request with the same inputs reuses the saved report. The shipped investigation API uses deterministic evaluation and does not invoke an LLM. The optional transport interface is separate and is not part of the default investigation request path. When explicitly supplied to `reliability.run`, a transport makes one bounded attempt with validation and deterministic fallback.

**Proposal and decision.** `POST /api/incidents/{incident_id}/remediations` reads the latest snapshot and checks the active incident, target and action against `POLICY`. The proposal binds the action, risk and expected impact to that snapshot and incident version. Under this route, `/{proposal_id}/decision` accepts one approval or rejection for a current pending proposal. The actor name is user-supplied demo attribution. A caller with access to this local API can supply that name.

**Execution and verification.** A separate POST to `/{proposal_id}/execute` checks the stored approval, target and incident version, then conditionally claims the unused approval. It commits the execution outcome and audit event together. Success writes predefined measurements timestamped one microsecond after simulated completion and links them to the execution and incident. A controlled failure records a failed execution without those measurements. Neither outcome resolves the incident by itself.

A POST to `/{proposal_id}/verify` evaluates the stored execution. Eligible readings must belong to that execution and incident, have the expected unit, and satisfy `completed_at < observation_time <= checked_at`. There is no additional maximum age. Every required signal needs an eligible reading, and all eligible readings for that signal must pass.

| Simulated action | Recovery conditions |
|---|---|
| `RESTART_PROCESS` on the orders worker | Host CPU from 0% to below 80%, and worker CPU from 0% to below 50% of host capacity. |
| `CLEANUP_LOGS` on the gateway debug log | Disk utilization from 0% to below 85%. |
| `RESTART_SERVICE` on the catalog API | Availability equals 1 and process count is at least 1. |

A failed execution or a failed eligible reading yields `not_recovered`. Otherwise, missing required signals yield `insufficient_evidence`. Only `recovered` resolves the case. An unsuccessful new verification preserves an active case or reopens a resolved one. The verification and any status change commit together. Repeating verification for the same execution returns the saved result.

## Audit timeline and JSON report

Incident history records status and severity snapshots. The audit timeline also covers investigations, proposals, decisions, executions and verifications. `audit.add_audit` checks the source record’s incident ownership and writes a reference and bounded metadata in the business transaction. A unique event key combines event kind and source ID. Startup backfill can index existing source rows using their original timestamps and skip keys already present.

`GET /api/incidents/{incident_id}/audit` pages events by timestamp, then ID. The UI reads `GET /api/incidents/{incident_id}/report` for both its timeline and JSON download. That handler starts one read transaction for the incident, ordered timeline, saved investigations and proposal details. An absent decision, execution or verification is represented by null. Application-level ORM hooks reject ordinary updates and deletes of audit records. These controls do not provide tamper-proof storage or prevent direct database modifications.

## Dashboard calculations

`GET /api/dashboard` reads the full demo dataset in one SQLite read transaction. The calculations use different populations:

| Display | Calculation |
|---|---|
| Counts and severity | Open equals total minus resolved, so it includes investigating cases. Critical counts every critical-severity incident regardless of status. Severity shares use all incidents. |
| Remediation success | 100 × recovered verifications / (recovered + not-recovered verifications). Insufficient-evidence results are excluded. |
| Mean time to resolution | Average minutes from incident creation to its latest resolution event, among currently resolved cases with such an event. |
| Recent activity | The latest ten incident history events in reverse chronological order. The full audit timeline is available in the incident report. |
| Host health | The backend groups readings by asset. The frontend uses each metric’s latest value. A down service takes priority, followed by any CPU, memory or disk value at least 90% (critical) or 80% (warning). Otherwise incomplete readings yield unknown. A service-up reading and complete values below the thresholds yield healthy. |

The API returns null for a success rate or resolution time with no qualifying records. The dashboard displays a dash. The read path loads incident, event, verification and host measurement histories into memory for this local dataset.

## Operating boundaries

Use fictional data in a private, loopback-only environment. The backend accepts predefined simulations and never executes instructions from logs or investigation output. Approval checks enforce workflow state. The application provides no login, identity verification or role-based access control. Recovery is an independent decision over persisted synthetic evidence within the same application. External monitoring, real infrastructure changes and high-availability operation are outside this design. See the [security review](SECURITY_REVIEW.md) and [API reference](API.md).
