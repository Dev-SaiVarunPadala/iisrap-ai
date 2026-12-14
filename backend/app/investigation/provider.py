"""Offline provider contract and rules for the three synthetic incident patterns."""
from datetime import datetime, timedelta
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from ..incidents import Entry, Evidence, Reading

Action = Literal["RESTART_PROCESS", "CLEANUP_LOGS", "RESTART_SERVICE"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Hypothesis(Contract):
    explanation: str
    evidence_ids: list[str] = Field(min_length=1)
    confidence: Literal["medium"]
    rationale: str
    limitation: str
    alternative: str
    suggested_action: Action


class Findings(Contract):
    summary: str
    facts: list[Reading | Entry]
    hypotheses: list[Hypothesis]
    assessment: Literal["supported_hypothesis", "insufficient_evidence"]
    recommended_action: Action | None


class InvestigationProvider(Protocol):
    name: str
    version: str

    def investigate(self, evidence: Evidence) -> Findings: ...


class DeterministicProvider:
    name = "deterministic"
    version = "1.0"

    def investigate(self, evidence: Evidence) -> Findings:
        # Only combine current measurements from the same sampling instant.
        at = max((m.at for m in evidence.metrics), default="")
        current = {m.name: m for m in evidence.metrics if m.at == at}
        end = datetime.fromisoformat(at) if at else None
        logs = [log for log in evidence.logs if end and
                end - timedelta(minutes=5) <= datetime.fromisoformat(log.at) <= end]
        facts: dict[str, Reading | Entry] = {}
        hypotheses: list[Hypothesis] = []

        def add(explanation: str, rationale: str, limitation: str, alternative: str,
                action: Action, *sources: Reading | Entry) -> None:
            facts.update((s.id, s) for s in sources)
            hypotheses.append(Hypothesis(
                explanation=explanation, evidence_ids=[s.id for s in sources],
                confidence="medium", rationale=rationale, limitation=limitation,
                alternative=alternative, suggested_action=action,
            ))

        cpu, worker = current.get("cpu"), current.get("orders_worker_cpu")
        retry = next((l for l in logs if l.level == "WARN" and
                      l.message.startswith("orders-worker[") and "] retry rate rose to " in l.message), None)
        if (cpu and worker and retry and cpu.unit == "%" and worker.unit == "% of host"
                and 90 <= cpu.value <= 100 and cpu.value / 2 < worker.value <= cpu.value):
            add("Retry activity in the orders worker may be driving host CPU saturation.",
                "The worker accounts for most host CPU and reported increasing retries.",
                "The observations do not establish what triggered the retries.",
                "Increased incoming workload could also raise CPU demand.",
                "RESTART_PROCESS", cpu, worker, retry)

        disk, size = current.get("disk"), current.get("gateway_debug_log")
        earlier = [m for m in evidence.metrics if m.name == "gateway_debug_log"
                   and m.unit == "GiB" and m.at < at]
        prior = max(earlier, key=lambda m: m.at, default=None)
        rotation = next((l for l in logs if l.level == "ERROR" and
                         l.message.startswith("rotation failed for /var/log/gateway/debug.log:")), None)
        if (disk and size and prior and rotation and disk.unit == "%" and size.unit == "GiB"
                and 90 <= disk.value <= 100 and size.value > prior.value >= 0):
            add("Failed log rotation may be contributing to disk pressure.",
                "The debug log grew while its rotation reported an error and utilization is elevated.",
                "The samples do not account for every file on the volume.",
                "Other growing files may also contribute.", "CLEANUP_LOGS",
                disk, prior, size, rotation)

        up, processes = current.get("service_up"), current.get("catalog_api_processes")
        exit_log = next((l for l in logs if l.level == "ERROR" and
                         l.message.startswith("catalog-api exited with status 1 after ")), None)
        if (up and processes and exit_log and up.unit == "boolean" and processes.unit == "count"
                and up.value == 0 and processes.value == 0):
            add("The catalog service is probably unavailable because its process exited.",
                "A failed availability check and zero processes corroborate the exit message.",
                "The underlying reason for the exit needs further evidence.",
                "A dependency failure may have contributed to the exit.",
                "RESTART_SERVICE", up, processes, exit_log)

        if not hypotheses:
            return Findings(summary="Insufficient corroborating evidence for a supported cause.",
                            assessment="insufficient_evidence", facts=list(current.values()),
                            hypotheses=[], recommended_action=None)
        return Findings(summary="Review the cited observations and probable causes.",
                        assessment="supported_hypothesis", facts=list(facts.values()),
                        hypotheses=hypotheses, recommended_action=(
                            hypotheses[0].suggested_action if len(hypotheses) == 1 else None))


def validate_grounding(findings: Findings, evidence: Evidence) -> None:
    """Require faithful copies of observations and locally supported references."""
    source = {s.id: s for s in [*evidence.metrics, *evidence.logs]}
    if len(source) != len(evidence.metrics) + len(evidence.logs):
        raise ValueError("Ambiguous evidence IDs")
    cited = {f.id for f in findings.facts}
    if any(source.get(f.id) != f for f in findings.facts):
        raise ValueError("Unverified fact")
    if any(not set(h.evidence_ids) <= cited for h in findings.hypotheses):
        raise ValueError("Unverified hypothesis citation")
    if bool(findings.hypotheses) != (findings.assessment == "supported_hypothesis"):
        raise ValueError("Inconsistent assessment")
    if findings.recommended_action and (len(findings.hypotheses) != 1 or
            findings.recommended_action != findings.hypotheses[0].suggested_action):
        raise ValueError("Unsupported recommendation")
