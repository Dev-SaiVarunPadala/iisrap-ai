import asyncio
import pytest
from app.investigation.reliability import Reply, run
from app.investigation.provider import DeterministicProvider
from app.incidents import Evidence
from app.scenarios import scenarios


@pytest.mark.parametrize("case,reason", [("success",None), ("malformed","invalid_output"),
    ("foreign","invalid_output"), ("timeout","timeout"), ("unavailable","provider_error")])
def test_provider_boundary(case, reason):
    item = scenarios()[0]
    item.id = 1
    evidence = Evidence.model_validate(item)
    expected = DeterministicProvider().investigate(evidence)

    class Fake:
        mode = "mock"
        model = "test-double"

        async def complete(self, **request):
            assert request["schema"] and "untrusted" in request["instructions"]
            if case == "timeout":
                await asyncio.sleep(1)
            if case == "unavailable":
                raise RuntimeError("private upstream error")
            value = expected.model_copy(deep=True)
            if case == "foreign":
                value.hypotheses[0].evidence_ids.append("foreign")
            return Reply(output="bad" if case == "malformed" else value.model_dump_json(),
                         input_tokens=20, output_tokens=10)

    result, trace = asyncio.run(run(evidence, Fake(), timeout=.03))
    assert result == expected and trace.requests == 1 and trace.latency_ms >= 0
    assert trace.fallback_reason == reason
    assert trace.source == ("deterministic" if reason else "mock")
    if not reason:
        assert trace.input_tokens == 20 and trace.prompt_version == "investigation-v1"
