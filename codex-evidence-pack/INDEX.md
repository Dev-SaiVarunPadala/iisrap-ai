# Evidence index

Paths are relative to the submission root. See the [pack guide](README.md) for status definitions and verified demo, test and build results.

| ID | Title | Description | Actual path | Purpose | Status |
|---|---|---|---|---|---|
| OV-01 | 1. Project overview | “Follow an incident” walks through CPU, disk and service scenarios. | `README.md` | Select a synthetic case and identify its recovery thresholds. | AVAILABLE |
| OV-02 | Recorded demonstration | QuickTime Player opened the 1:26 MOV showing the dashboard and INC-002 incident. | `codex-evidence-pack/recordings/OV-02-demo.mov` | Show one incident from selection to resolution in a single recording. | AVAILABLE |
| UI-01 | 2. Application interface | Section 1 specifies dashboard counts, hosts, refresh and simulation label. | `docs/MVP_ACCEPTANCE.md` | Check what the dashboard should display. | AVAILABLE |
| UI-02 | Dashboard screenshots | Initial and post-verification dashboard screenshots show the simulation label and incident counts. | `codex-evidence-pack/screenshots/UI-02-dashboard.png`; `codex-evidence-pack/screenshots/UI-02-dashboard-resolved.png` | Show the operator's starting view and the final resolved count. | AVAILABLE |
| IN-01 | 3. Incident investigation | Section 3 describes cited findings, limitations and abstention. | `docs/MVP_ACCEPTANCE.md` | Assess when a recommendation is justified. | AVAILABLE |
| IN-02 | Investigation screenshot | Findings show cited disk and log evidence, confidence, limitations and the suggested action. | `codex-evidence-pack/screenshots/IN-02-investigation.png` | Trace the suggested action to its sources. | AVAILABLE |
| EV-01 | 4. Evidence review | Section 2 lists expected metrics and logs for each seeded case. | `docs/MVP_ACCEPTANCE.md` | Compare signals at the selected observation time. | AVAILABLE |
| EV-02 | Evidence explorer screenshot | The 08:10 UTC view aligns the 98% disk reading with the 33 GiB gateway debug log. | `codex-evidence-pack/screenshots/EV-02-evidence-explorer.png` | Show the observations behind a finding. | AVAILABLE |
| RM-01 | 5. Remediation approval and simulation | Sections 4–5 separate proposal review, decision and single-use execution. | `docs/MVP_ACCEPTANCE.md` | Check approval requirements and rejection behavior. | AVAILABLE |
| RM-02 | Decision and execution captures | Captures show the pending proposal, approved decision and separate successful simulated execution before verification. | `codex-evidence-pack/screenshots/RM-02-proposal-review.png`; `codex-evidence-pack/screenshots/RM-02-approved-decision.png`; `codex-evidence-pack/screenshots/RM-02-simulated-execution.png` | Demonstrate that approval precedes execution. | AVAILABLE |
| RV-01 | 6. Recovery verification | Independent recovery verification defines three outcomes and linked measurement checks. | `docs/API.md` | Distinguish completed execution from confirmed recovery. | AVAILABLE |
| RV-02 | Verification screenshot | The recovered result cites the post-execution disk measurement and keeps verification separate from execution. | `codex-evidence-pack/screenshots/RV-02-recovery-verification.png` | Show why the incident resolved or stayed open. | AVAILABLE |
| AU-01 | 7. Audit trail and reporting | Section 7 specifies chronological events, references and JSON contents. | `docs/MVP_ACCEPTANCE.md` | Check report completeness against the incident timeline. | AVAILABLE |
| AU-02 | Timeline screenshot | The full seven-event lifecycle shows investigation, proposal, approval, execution, recovery and resolution. | `codex-evidence-pack/screenshots/AU-02-lifecycle-timeline.png` | Show the order of decisions and outcomes. | AVAILABLE |
| AU-03 | Exported incident report | Resolved INC-002 JSON export and formatted browser capture are included. | `codex-evidence-pack/screenshots/AU-03-incident-2.json`; `codex-evidence-pack/screenshots/AU-03-json-report.png` | Reconcile references with the displayed timeline. | AVAILABLE |
| AT-01 | 8. Automated testing | Backend tests cover three scenarios, rejection and failed execution. | `backend/tests/test_end_to_end.py` | Inspect approval and resolution assertions. | AVAILABLE |
| AT-02 | Frontend report tests | Tests accept a scoped report and reject mismatched or untraceable events. | `frontend/src/AuditReport.test.ts` | Review report validation coverage. | AVAILABLE |
| AT-03 | Saved test results | Actual backend and frontend test outputs; 87 backend and 29 frontend tests passed. | `codex-evidence-pack/AT-03-test-results.txt` | Independently check the automated test runs. | AVAILABLE |
| AT-04 | Saved build output | Actual TypeScript check and Vite production build output; both passed. | `codex-evidence-pack/AT-04-build-output.txt` | Verify the production build result. | AVAILABLE |
| OE-01 | 9. Offline evaluation | Ruleset 1.0 on 12 December 2026 passed 3/3 suggestions, 6/6 abstentions and reference checks across the same 9/9 cases. | `docs/evaluation/offline.md` | Assess synthetic regression results within the shared development fixtures. | AVAILABLE |
| OE-02 | Evaluation test source | Labelled cases compare recommendations and hypothesis presence with expectations. | `backend/tests/test_evaluation.py` | Inspect how the expected behavior is checked. | AVAILABLE |
| AS-01 | 10. Architecture and security | Two Mermaid diagrams cover component requests and the evidence-to-resolution workflow. | `docs/ARCHITECTURE.md` | Trace local data flow and decision branches. | AVAILABLE |
| AS-02 | Security review | Documents loopback scope, unverified approver identities and absent access controls. | `docs/SECURITY_REVIEW.md` | Explain why the demo requires a trusted local environment. | AVAILABLE |
