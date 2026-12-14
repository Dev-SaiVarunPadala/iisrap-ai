# IISRAP AI

**Intelligent Incident Simulation, Review and Approval Platform**

IISRAP AI is a local-first platform for investigating fictional IT incidents, reviewing remediation proposals, recording approval decisions and independently verifying recovery.

It helps an operator answer two separate questions:

- What action does the available evidence justify?
- Did the proposed action actually restore service?

The platform brings timestamped metrics, logs, investigation findings, decisions and recovery evidence into a single incident record. Investigations use deterministic rules. Remediation operates exclusively on synthetic records stored in a local SQLite database. No action changes real infrastructure.

## Follow an incident

Start at the dashboard to review incident counts, host measurements and verified recovery outcomes. Open **Incidents** and select a seeded case.

A fresh database contains three demonstration scenarios:

| Incident | Evidence to inspect | Predefined simulation | Required recovery signals |
|---|---|---|---|
| INC-001 · High CPU on `worker-01` | Host CPU reaches 96%, the orders worker consumes 87% of host CPU, and logs show retries and a batch timeout. | `RESTART_PROCESS` simulates restarting the orders worker. | Host CPU below 80% and worker CPU below 50% of host capacity. |
| INC-002 · Critical disk space on `logs-01` | The volume reaches 98% usage as the gateway debug log grows to 33 GiB after a rotation error. | `CLEANUP_LOGS` simulates removing the oversized debug log. | Disk usage below 85%. |
| INC-003 · Service unavailable on `api-01` | The catalog process count drops to zero, the probe fails, and a log records the process exit. | `RESTART_SERVICE` simulates restarting the catalog service. | A successful availability probe and at least one catalog process. |

### Incident workflow

1. **Inspect and investigate.** Compare metrics and logs at the same observation time. Generate an investigation to review the probable cause, cited evidence IDs, limitations and recommended action. A newly created incident starts without telemetry. The investigator abstains when the available evidence is insufficient.

2. **Review and decide.** Create a proposal from an eligible recommendation. Review its target, action, risk and expected impact. Approve or reject the proposal using a fictional operator name. The name provides demonstration attribution only and does not represent an authenticated identity.

3. **Execute and verify.** Execution requires a separate request and consumes an eligible approval once. Rejection prevents execution. A successful simulation records its outcome and linked measurements, but the incident remains unresolved until recovery is independently verified. Missing or contradictory recovery evidence prevents confirmation.

4. **Inspect the record.** Review the chronological audit timeline and export the incident report as JSON. The report separates investigation, decision, execution and verification records and preserves their source references. Only a successful recovery verification can resolve an incident.

## Architecture

The React and TypeScript frontend uses Vite to forward same-origin `/api` requests to a Python FastAPI service. SQLAlchemy manages persistence in SQLite.

The default workflow runs locally without an API key, external telemetry connection or paid inference service.

| Backend module | Responsibility |
|---|---|
| `incidents.py`, `scenarios.py`, `dashboard.py` | Store incident history, seed fictional observations and calculate dashboard measures from stored records. |
| `investigation/` | Evaluate incident-scoped evidence, validate citations and save repeatable investigation snapshots. |
| `remediation.py` | Bind proposals to incidents and investigations, record decisions, execute allowlisted simulations and independently verify outcomes. |
| `audit.py`, `database.py` | Link audit events to source records in the same write transaction and assemble reports from a consistent database read. |

Module paths are relative to `backend/app/`.

The platform is intended for fictional data on a private, loopback-only installation. It has no login or enforced user identity. Audit history is protected against ordinary application edits, but it is not tamper-proof against a database administrator.

For more details, see the [Architecture](docs/ARCHITECTURE.md), [API Reference](docs/API.md) and [Security Review](docs/SECURITY_REVIEW.md).

## Run a fresh local demo

Use a fresh project directory with no existing installation data.

For an existing installation, read [Protect an existing database](#protect-an-existing-database) before starting the API. A copy in a different directory cannot discover a database stored elsewhere.

### Prerequisites

- Python 3.11 or later, with wheels available for the pinned requirements
- `uv`
- Node.js and npm

### Install prerequisite tools

- Install [Python 3.11 or later](https://www.python.org/downloads/).
- Install [`uv`](https://docs.astral.sh/uv/getting-started/installation/).
- Install [Node.js](https://nodejs.org/en/download/); npm is included with the standard Node.js installation.

The frontend package declares no project-wide Node.js version. To satisfy the engine ranges of the locked build and test tools, including the optional WebAssembly binding, use:

- Node.js 20.19+ within 20.x
- Node.js 22.13+ within 22.x
- Node.js 24+

Initial setup requires the packages to be available locally or through the public package registries.

### Install dependencies

Run these commands from the project root:

```sh
python3 -m venv --without-pip backend/.venv
uv pip sync --only-binary :all: --python backend/.venv/bin/python backend/requirements.txt
(cd frontend && npm ci --ignore-scripts --no-audit --no-fund)
```

### Start the API

**Terminal A:** Start from the project root.

On fresh startup, the API creates `backend/iisrap.sqlite3` and seeds the three demonstration incidents.

```sh
cd backend
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

### Start the frontend

**Terminal B:** Open a second terminal and start from the project root.

```sh
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

### Open the application

Open:

`http://127.0.0.1:5173/`

Select **Refresh** to load the dashboard.

To check the full frontend proxy path, open:

`http://127.0.0.1:5173/api/health`

Expected response:

```json
{"service":"iisrap-api","status":"ok"}
```

The API schema is available at:

`http://127.0.0.1:8001/openapi.json`

When finished, press `Ctrl+C` only in the terminals where you launched the demo services.

### If port 5173 is occupied

The `--strictPort` option makes Vite exit instead of silently choosing another port. It leaves the existing listener running.

In Terminal B, from `frontend/`, choose an unused frontend port. For example:

```sh
npm run dev -- --host 127.0.0.1 --port 5174 --strictPort
```

If Vite starts on port `5174`, open:

`http://127.0.0.1:5174/`

Check the API proxy using:

`http://127.0.0.1:5174/api/health`

If that port is also occupied, choose another unused frontend port and use it in both URLs. The API remains on port `8001`.

If Terminal A cannot bind to port `8001`, pause the demo and leave the existing listener running.

### Port compatibility

The checked-in Vite development and preview proxy targets port `8001`.

The separate `start-local.sh` runner launches its API on port `8000` and checks the API and frontend directly. Its readiness message does not establish connectivity through the Vite proxy.

Use the two-terminal commands above for the checked-in Vite configuration. A static frontend build also requires a same-origin API route.

## Protect an existing database

**Before startup:** Back up any existing installation and obtain separate approval for migration and cutover.

Starting the application in a fresh directory can create a new database and make earlier data appear missing.

Startup refuses conflicting installation filenames, orphaned sidecars and incomplete initialization. It preserves recognized installations without reseeding.

Startup can add missing tables to the specifically supported populated, unmarked eight-table layout. The explicit filename migration accepts only the recognized eleven-table schema and can refuse custom schemas.

### Approved filename-migration rehearsal

1. Retain an independently verified private backup. Stop database writers and prevent restarts and concurrent file changes throughout the operation. Preserve all sidecars. Committed WAL content requires matching readable WAL and shared-memory files. A rollback journal or incomplete sidecar set requires operator review. Never force a checkpoint or remove files to bypass a refusal.

2. Select a private local filesystem supporting hard links, with room for two additional databases. Set `SOURCE_DB` to the absolute path of the existing regular, non-symlink source file and `DESTINATION_DB` to an unused absolute path. The destination and its sidecars must be absent. A destination ending in `-wal`, `-shm` or `-journal` is reserved.

3. From the project root, invoke the utility explicitly:

   ```sh
   (cd backend && .venv/bin/python -m app.migrate "$SOURCE_DB" "$DESTINATION_DB")
   ```

### Validate the copy

The utility opens a read-only source transaction and uses SQLite's backup API.

It compares schema, indexes, row counts and row digests, checks database integrity and foreign keys, and creates the destination without overwriting an existing file.

Expected validation includes:

- Exit status zero
- Integrity result `ok`
- Zero foreign-key violations
- Row counts reported per table

Compare incident reports on a disposable backup of the destination. Retain both the source and the independent backup. A validated copy does not include subsequent source writes.

### Before cutover

A successful copy does not authorize switching installations or removing the source.

After an interruption, preserve incomplete files for review. Never use a partial file as the default database.

If both installation filenames exist, keep the application stopped until a separately approved cutover is completed.

## Tests and evaluation

Run the backend test suite from the project root:

```sh
(cd backend && .venv/bin/python -m pytest -q)
```

Run frontend tests and the production build:

```sh
(cd frontend && npm test && npm run build)
```

The backend tests cover incident ownership, scenario investigations, approval bypass and replay, failed simulation, independent recovery, audit consistency and SQLite migration safeguards.

Frontend tests cover application contracts and presentation logic. The production build runs TypeScript checking before Vite bundles the UI.

### Offline investigation evaluation

The offline evaluation uses nine synthetic regression cases:

- Three cases check expected action suggestions for the seeded incidents.
- Six cases check abstention when evidence is missing, unrelated, contradictory or contains embedded instructions.
- All nine cases check source copies and incident-local evidence references.

These results describe the defined synthetic regression set only. They do not establish general AI accuracy, human expert agreement, live-model performance or measured business savings.

See the [Offline Evaluation](docs/evaluation/offline.md) for methodology and results.

## Scope and limitations

- All incidents, observations, actions and recovery outcomes are simulated.
- No real infrastructure, production telemetry or external IT systems are modified or contacted by the default workflow.
- The default investigation uses deterministic rules. The default API workflow does not perform live LLM inference.
- The application has no authentication or role-based access control. Operator names are demonstration attribution, not verified identities.
- The application is intended for local, loopback-only use and should not be exposed to a public network.
- Audit protections guard against ordinary application-level edits but do not provide tamper-proof storage.
- Offline evaluation is limited to a small synthetic regression set and is not a measure of production incident-investigation accuracy.

For technical details, consult the [Architecture](docs/ARCHITECTURE.md), [API Reference](docs/API.md), [Security Review](docs/SECURITY_REVIEW.md), [MVP Acceptance Criteria](docs/MVP_ACCEPTANCE.md) and [Offline Evaluation](docs/evaluation/offline.md).
