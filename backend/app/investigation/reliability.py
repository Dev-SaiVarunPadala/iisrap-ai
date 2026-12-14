"""Transport boundary for a future approved provider. Production defaults to offline."""
import asyncio
from pathlib import Path
from time import perf_counter
from typing import Literal, Protocol

from pydantic import Field

from ..incidents import Evidence
from .provider import Contract, DeterministicProvider, Findings, validate_grounding

PROMPT_VERSION = "investigation-v1"


class Reply(Contract):
    output: str
    input_tokens: int | None = Field(None, ge=0)
    output_tokens: int | None = Field(None, ge=0)


class Transport(Protocol):
    mode: Literal["mock", "llm"]
    model: str

    async def complete(self, *, instructions: str, evidence: str, schema: dict,
                       candidates: str) -> Reply: ...


class Trace(Contract):
    source: Literal["deterministic", "mock", "llm"] = "deterministic"
    attempted_model: str | None = None
    prompt_version: str | None = None
    requests: int = 0
    fallback_reason: str | None = None
    latency_ms: float = 0
    input_tokens: int | None = None
    output_tokens: int | None = None


async def run(evidence: Evidence, transport: Transport | None = None,
              timeout: float = 5) -> tuple[Findings, Trace]:
    start = perf_counter()
    baseline = DeterministicProvider().investigate(evidence)
    validate_grounding(baseline, evidence)
    trace = Trace()
    result = baseline
    if transport is not None:
        trace.attempted_model = transport.model
        trace.prompt_version = PROMPT_VERSION
        trace.requests = 1
        try:
            prompt = Path(__file__).with_name("prompt_v1.txt").read_text()
            reply = await asyncio.wait_for(transport.complete(
                instructions=prompt, evidence=evidence.model_dump_json(),
                schema=Findings.model_json_schema(), candidates=baseline.model_dump_json()), timeout)
            trace.input_tokens, trace.output_tokens = reply.input_tokens, reply.output_tokens
            candidate = Findings.model_validate_json(reply.output)
            validate_grounding(candidate, evidence)
            if any(h not in baseline.hypotheses for h in candidate.hypotheses):
                raise ValueError("unsupported hypothesis")
            # Use reviewed summary text. An adapter cannot add an unsupported free-text claim.
            candidate.summary = (baseline.summary if candidate.hypotheses else
                                 "Insufficient corroborating evidence for a supported cause.")
            result, trace.source = candidate, transport.mode
        except TimeoutError:
            trace.fallback_reason = "timeout"
        except ValueError:
            trace.fallback_reason = "invalid_output"
        except Exception:
            trace.fallback_reason = "provider_error"
    trace.latency_ms = round((perf_counter() - start) * 1000, 3)
    return result, trace
