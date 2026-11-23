"""Diagnostic dependencies must survive every lossy log-compression step."""
import pytest

from promptsieve import optimize
from promptsieve.counters import HeuristicCounter
from promptsieve.strategies.logs import LogCompressor

def workload(*entries):
    lines = [f"2026-11-23T10:00:00Z INFO processing item {i}" for i in range(500)]
    for index, value in entries:
        lines[index] = value
    return "\n".join(lines) + "\n"


def test_distant_correlation_binding_survives_while_unrelated_output_is_omitted():
    binding = "INFO operation op-682 belongs to account indigo"
    error = "ERROR: operation op-682 exceeded its deadline"
    source = workload((70, binding), (71, "INFO operation op-6820 belongs to account orange"), (400, error))
    compressor = LogCompressor(context=0)
    output = compressor.apply(source)
    assert binding in output.splitlines() and error in output.splitlines()
    assert "op-6820" not in output
    assert "processing item 250" not in output
    assert len(output) < len(source)
    assert compressor.verify(source, output) == []
    assert compressor.altered(source, output) == []
    # The optimizer's verification rejects an independently damaged candidate.
    assert binding in compressor.verify(source, output.replace(binding + "\n", ""))


def test_context_links_are_transitive_and_keep_all_reassignments_in_order():
    entries = [
        (50, "INFO account acct-77 has region west"),
        (80, "INFO operation op-682 belongs to account acct-77"),
        (120, "INFO account acct-77 has region east"),
        (400, "ERROR: operation op-682 exceeded its deadline"),
    ]
    source = workload(*entries)
    output = LogCompressor(context=0).apply(source)
    kept = [line for line in output.splitlines() if line in {value for _, value in entries}]
    assert kept == [value for _, value in entries]
    assert "processing item 250" not in output


def test_context_discovery_precedes_noise_removal_and_deduplication():
    # Even a dependency-install line can carry the only binding for a failed ID.
    binding = "Collecting req-791 for pool-blue"
    error = "ERROR: req-791 has no available endpoints"
    source = workload((50, binding), (51, binding), (400, error))
    output = LogCompressor(context=0).apply(source)
    assert output.splitlines().count(binding) == 2
    assert "processing item 250" not in output
    assert LogCompressor.verify(source, output) == []


def test_frame_limit_cannot_remove_identifier_linked_context():
    frames = [f"\tat org.example.Worker.dispatch(Worker.java:{i})" for i in range(10)]
    source = "ERROR: org.example.Worker.dispatch terminated\n" + "\n".join(frames) + "\n"
    output = LogCompressor(max_frames=2).apply(source)
    assert all(frame in output.splitlines() for frame in frames)
    assert LogCompressor.verify(source, output) == []


@pytest.mark.parametrize("prefix", ["", "2026-11-23T10:00:00Z ", "worker-4  | "])
def test_correlations_work_with_ci_and_container_prefixes(prefix):
    binding = prefix + "INFO task task-846 belongs to team green"
    source = workload((70, binding), (400, prefix + "ERROR: task-846 terminated"))
    output = LogCompressor(context=0).apply(source)
    assert binding in output.splitlines()
    assert LogCompressor.verify(source, output) == []


def test_optimizer_rejects_removed_context_even_if_apply_is_faulty(monkeypatch):
    binding = "INFO job job-662 belongs to namespace silver"
    source = workload((70, binding), (400, "ERROR: job-662 terminated"))
    real = LogCompressor.apply
    def damaged(self, text):
        return real(self, text).replace(binding + "\n", "")
    monkeypatch.setattr(LogCompressor, "apply", damaged)
    result = optimize(source, counter=HeuristicCounter(), cache=False)
    assert result.best.name == "original" and result.best.text == source
    rejected = next(c for c in result.candidates if c.name == "logs")
    assert not rejected.passed and any("dropped" in reason for reason in rejected.reasons)
