# IISRAP AI submission evidence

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
