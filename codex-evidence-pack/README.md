# IISRAP AI submission evidence

## OpenAI Build with Codex: One-Month Challenge lifecycle

### Understand

The project addresses IT incident investigation and safe remediation simulation. It helps an operator relate timestamped synthetic metrics and logs to an investigation, review a proposed response, and determine through independent checks whether recovery signals support resolution.

### Plan

The planned scope is a local-first workflow over synthetic incidents, with deterministic evidence-based investigation, an approval gate before remediation, independent recovery verification, and an auditable incident report. The technical approach is a React and TypeScript frontend served by Vite, a Python FastAPI backend, and SQLite persistence managed through SQLAlchemy. Acceptance criteria are documented in `docs/MVP_ACCEPTANCE.md`; architecture and API details are in `docs/ARCHITECTURE.md` and `docs/API.md`.

### Build

The implemented application uses React, TypeScript, and Vite in `frontend/`, with a Python and FastAPI service, SQLAlchemy persistence, and SQLite in `backend/`. Capabilities include synthetic incident scenarios; timestamped metrics and logs; cited findings and abstention when evidence is insufficient; remediation proposal review; explicit approval or rejection; predefined simulated actions; independent recovery checks; chronological audit records; and JSON incident export. Execution and recovery verification are separate stages, and only successful independent verification resolves an incident.

### Test

The saved test results record 87 passing backend tests and 29 passing frontend tests, 116 automated tests total. The saved production build output records successful TypeScript validation and Vite production build. These results are documented in `AT-03-test-results.txt` and `AT-04-build-output.txt`; they were not rerun during this documentation update. The offline evaluation covers nine synthetic cases and is separate from the 116-test total.

### Review

Review materials cover evidence-based investigation, the nine-case offline evaluation, the security review, explicit approval checks, and independent recovery verification. The project documentation describes the limits of the synthetic evaluation and the local-only security scope. Demonstration captures and the audit report show the incident lifecycle and evidence references.

### Document

The project documentation includes the root `README.md`, `docs/API.md`, `docs/ARCHITECTURE.md`, `docs/SECURITY_REVIEW.md`, and `docs/MVP_ACCEPTANCE.md`. The Codex evidence pack includes this guide, `INDEX.md`, screenshots, the OV-02 recording, an incident JSON export, and saved test and build output.

### Ship

The public source repository is [Dev-SaiVarunPadala/iisrap-ai](https://github.com/Dev-SaiVarunPadala/iisrap-ai). Its existing Git commit history is preserved. The published [v1.0.0 release](https://github.com/Dev-SaiVarunPadala/iisrap-ai/releases/tag/v1.0.0) includes the verified [runnable submission ZIP](https://github.com/Dev-SaiVarunPadala/iisrap-ai/releases/download/v1.0.0/iisrap-ai-submission-clean.zip). The root `README.md` provides prerequisite installation, dependency setup, backend and frontend startup, and the local application URL.

### Automate

Codex Desktop assisted with capturing application screenshots, organizing and preparing the evidence pack, running the backend and frontend test suites, running documentation and repository validation checks, and preparing Git commits. With explicit user approval, Codex also published the GitHub repository and created the v1.0.0 release with the verified ZIP attached. These are development and delivery activities. They are distinct from the application's simulated incident remediation. This project does not claim scheduled tasks, GitHub Actions, reusable skills, or autonomous deployment.

## Development and runtime models

Codex Desktop was used as a development tool. The following models assisted with project development through Codex Desktop: GPT-6 .1 Sol Medium; GPT-6 Luna Light; GPT-6.2 Astra medium; GPT-6.3 Astra light. These model names are retained as provided; no individual tasks or usage dates are attributed to them.

The investigation engine uses deterministic, rule-based logic. Live LLM inference is not implemented, and no AI model is used at application runtime. Remediation consists of predefined simulated actions. Recovery is independently verified against synthetic incident data. The development models listed above are not integrated into the running application.

[Open the evidence index](INDEX.md) for the ten review categories. Paths start at the submission root. Each ID counts once, even when several items cite different sections of one document. Pending includes missing statuses.

- **AVAILABLE** means the cited file contains the described material. Criteria describe expected behavior. Test code shows what is checked.
- **NEEDS CAPTURE** identifies a missing screenshot, recording or export.
- **NOT AVAILABLE** identifies a missing saved validation record. A dash means there is no file to reference.

## Verified demo capture

On 14 December 2026, the documented two-terminal demo was run from the isolated `iisrap-ai-demo-temp` copy using a fresh local SQLite database seeded with the three synthetic incidents. INC-002, critical disk space on `logs-01`, was investigated; `CLEANUP_LOGS` was proposed and approved under the fictional `Demo Approver` attribution, executed as a simulation, and independently verified as recovered. The post-simulation disk reading was 64%, below the scenario's 85% recovery threshold. The original submission application and database were not used, and no real infrastructure was contacted or changed.

The evidence pack contains ten verified PNG screenshots and the exported incident JSON in `codex-evidence-pack/screenshots/`. OV-02 is available at `codex-evidence-pack/recordings/OV-02-demo.mov`. The MOV was opened in QuickTime Player and displayed the recorded dashboard and INC-002 incident; its duration is 1:26.

## Verified automated tests and production build

On 14 December 2026 at 20:58 IST, the documented commands ran in the temporary demo copy. Backend tests passed (87 tests), frontend tests passed (29 tests), and the frontend TypeScript check and Vite production build passed. The raw command output is saved in `codex-evidence-pack/AT-03-test-results.txt` and `codex-evidence-pack/AT-04-build-output.txt`. These results are from the temporary copy; the original submission application and database were not used.

The combined automated test total is 116. The offline evaluation covers nine synthetic cases and is not part of that total.

## Suggested review

Start with the scenario walkthrough in OV-01. Follow INC-002 from timestamped evidence through approval, simulated execution and independent recovery verification. Compare the event sequence with the audit criteria, and review the OV-02 recording for the end-to-end demonstration.
