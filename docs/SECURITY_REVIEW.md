# Security Review

## Security Scope

IISRAP AI is a local operator-facing incident simulation platform. It is designed to run on loopback interfaces (`127.0.0.1`) for local demonstration and evaluation.

The application does not implement login, authentication, authorization or enforced single-user access. Approver names are user-supplied demo attribution and are not verified identities. The application is not suitable for shared-machine use or public deployment in its current configuration.

Keep the backend, frontend and SQLite database accessible only within the trusted local environment. Do not expose the application to other users or networks.

## Application Controls

The backend accepts only three predefined simulated remediation actions. Each proposal binds the selected action to an investigation, target and incident version.

Approval is consumed once during execution. Repeated execution cannot reuse the same approval. Recovery requires linked post-execution observations and a separate verification operation. Failed or missing recovery signals do not resolve an incident.

Direct triage from resolved to investigating is rejected. This preserves the verification-controlled reopening path.

Audit references are written in the same transaction as their corresponding source records. ORM-level guards reject ordinary application updates and deletes to audit records. These controls do not make the audit history tamper-proof. A database administrator with direct database access can still alter stored records.

## Investigation and Data Handling

The default investigation API uses deterministic local rules and does not invoke the optional LLM transport. The optional model adapter is tested using an injected mock transport. This does not establish the security of an external model-provider integration.

The core workflow uses local assets and relative API routes. It does not require API credentials or external telemetry.

SQLite foreign-key enforcement is enabled for each database connection. API request models apply bounded input validation, and investigation evidence identifiers are checked against the relevant incident.

The current React interface renders stored text as text rather than injecting it as HTML. This review found no HTML injection path in the inspected UI.

## Testing and Accessibility

Integration tests cover the workflows for all three seeded scenarios, including successful remediation and recovery, proposal rejection, approval bypass, replay attempts, simulated execution failure, independent recovery verification, report consistency, and SQLite integrity and foreign-key checks.

Test results and their scope are documented in `docs/MVP_ACCEPTANCE.md` and `evidence/README.md`. Historical test results should not be interpreted as a fresh security certification.

The frontend source includes native form labels, buttons, status messages and responsive layout. Keyboard navigation was confirmed during a later isolated walkthrough. Screen-reader testing has not been performed.

Dependency vulnerability metadata was checked during initial setup. This review did not perform a fresh external dependency vulnerability scan.

## Local Runner Limits

Before reporting readiness, the local runner checks ownership of its child processes and waits for HTTP 200 responses from the API health route and frontend.

The runner does not validate the health response JSON. The frontend independently checks that the health response contains `service` equal to `iisrap-api` and `status` equal to `ok`.

Perform only one start or stop operation at a time. Source inspection identified that concurrent startup attempts are not serialized. This concurrency issue was not reproduced during testing.

## Residual Risks and Production Gaps

The current application does not implement:

- Authentication or verified user identity.
- Role-based authorization or approval permissions.
- CSRF protection.
- Database schema migration versioning.
- Request rate limiting.
- Security response headers.
- Centralized security logging or log-retention controls.
- Independent security testing.
- Screen-reader accessibility validation.

These limitations are acceptable only within the intended local simulation scope. They must not be treated as controls suitable for a production incident-management system.

**Deployment recommendation:** Keep IISRAP AI local and loopback-only. Public or shared deployment requires appropriate identity, access control, request protection, database safeguards and independent security testing before it can be considered.