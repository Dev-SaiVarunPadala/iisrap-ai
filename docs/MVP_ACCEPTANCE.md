# MVP Acceptance Guide

## Purpose

This guide defines the expected behaviour of the IISRAP AI minimum viable product (MVP).

Use the local application with a fresh or backed-up demonstration database. The application is a simulation. Do not enter secrets, personal information or production incident data.

Acceptance checks describe expected application behaviour. They do not imply that every check has been independently executed or passed.

## Acceptance Criteria

### 1. Dashboard

- The dashboard displays the three fictional demonstration hosts.
- Incident counts reflect the current SQLite data.
- Severity and status counts are calculated from stored incident records.
- The dashboard displays a clear Simulation label.
- Refresh updates the displayed dashboard information and time.

### 2. Incident Evidence

The application provides three seeded incidents:

| Incident | Host | Expected evidence |
|---|---|---|
| INC-001 | `worker-01` | High CPU measurements, worker utilization, retry logs and batch timeout evidence. |
| INC-002 | `logs-01` | Critical disk utilization, oversized gateway debug log and rotation error evidence. |
| INC-003 | `api-01` | Unavailable service probe, zero catalog processes and process exit evidence. |

Evidence records include timestamps and identifiers. The log explorer should display readings relevant to the selected observation time.

### 3. Investigation

- An investigation evaluates available incident-specific evidence.
- Findings include a probable cause, cited evidence IDs and relevant limitations.
- Recommendations are restricted to predefined, allowlisted actions.
- Investigation results use deterministic rules in the default workflow.
- Evidence from unrelated incidents must not be used to justify a recommendation.
- An incident without sufficient evidence must abstain rather than invent a probable cause or recommended action.

### 4. Remediation Proposal and Decision

- A proposal is created from an eligible investigation recommendation.
- The proposal identifies the incident, target, action, risk and expected impact.
- Approval and rejection are recorded as separate decisions.
- Rejecting a proposal prevents its execution.
- Decisions apply to the specific proposal and its associated incident context.

Approver names are demonstration attribution only. They do not represent authenticated identities or enforce access control.

### 5. Approval and Simulated Execution

- Execution requires an eligible approval.
- Approval and execution are separate operations.
- Only predefined allowlisted simulation actions can execute.
- An approval can be consumed only once.
- Repeated execution requests must be rejected.
- A successful simulation records its outcome and associated measurements.
- Execution alone must not resolve the incident.

### 6. Independent Recovery Verification

- Recovery verification evaluates post-execution evidence independently.
- Each seeded success scenario must meet its predefined recovery conditions before being marked recovered.
- Missing or contradictory recovery evidence must not produce a successful recovery result.
- Failed simulations must not be treated as successful recovery.
- An incident remains open when recovery cannot be established.
- Only a successful recovery verification can resolve an incident.

### 7. Audit Timeline and JSON Report

- The incident timeline records the investigation, proposal, decision, execution, verification and resolution events.
- Related events retain their source references.
- The incident report separates the different workflow stages.
- JSON export contains the incident status, relevant source references and simulated-data identification.
- The exported report should be consistent with the persisted incident record.

### 8. Application States and Error Handling

- Loading states provide feedback while data is being retrieved.
- Empty states explain when an incident has no recorded evidence.
- Invalid incident IDs produce useful error feedback.
- API connection failures, including a stopped backend, produce understandable feedback.
- Keyboard navigation should allow users to access the main application workflow.

## Validation Scope and Limitations

The project includes automated backend tests, frontend tests, TypeScript checks, a production build and a synthetic offline investigation evaluation.

These validation activities cover different aspects of the application. Passing automated tests does not establish that every manual acceptance criterion has been independently verified.

The offline evaluation uses nine synthetic regression cases:

- Three cases evaluate expected action suggestions for the seeded incidents.
- Six cases evaluate abstention when evidence is missing, unrelated, contradictory or contains embedded instructions.
- All nine cases check source copies and incident-local evidence references.

The evaluation results apply only to this defined test set. They do not establish general AI accuracy, human expert agreement, live-model performance or measured business savings.

The following limitations apply:

- No real infrastructure remediation is performed.
- No production telemetry or external IT systems are connected by the default workflow.
- The default investigation uses deterministic rules rather than live LLM inference.
- Operator identity is not authenticated.
- Screen-reader accessibility has not been established.
- Production readiness and deployment security are not established by MVP acceptance checks.

## Acceptance Boundary

IISRAP AI is accepted as a local-first incident investigation and remediation simulation platform when its defined workflow behaves according to these criteria.

Acceptance does not imply production readiness, authenticated approvals, real infrastructure remediation, tamper-proof audit storage or validated live AI inference.