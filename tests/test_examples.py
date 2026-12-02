import os
import subprocess
import sys

import pytest

from fsmcheck import check
from fsmcheck.cli import load_models

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(ROOT, "examples")

# Per model: the checks that must fail on the broken variant, with the length of the shortest bad path.
BROKEN = {
    "email_retry.py": {"at_most_once_delivery": 2},
    "job_queue.py": {"job_accounted_for": 2, "job_can_still_finish": 2, "no_deadlock": 3},
    "approval_gate.py": {"no_send_without_approval": 4},
}


def run(name, variant):
    return check(load_models(os.path.join(EX, name))[variant])


@pytest.mark.parametrize("name", sorted(BROKEN))
def test_broken_variant_fails_with_expected_shortest_trace(name):
    result = run(name, "broken")
    failed = {f.name: len(f.trace) for f in result.findings if not f.ok}
    assert failed == BROKEN[name]


@pytest.mark.parametrize("name", sorted(BROKEN))
def test_fixed_variant_passes_every_check(name):
    result = run(name, "fixed")
    assert result.complete
    assert [f.name for f in result.findings if not f.ok] == []


def test_counterexample_replays_to_the_bad_state():
    result = run("approval_gate.py", "broken")
    f = next(f for f in result.findings if not f.ok)
    states = result.graph.states
    assert states[f.trace[0][0]] == result.model.initial_states()[0]
    for (a, _x, _y, b), (c, _p, _q, _d) in zip(f.trace, f.trace[1:]):
        assert b == c
    assert f.trace[-1][3] == f.bad
    assert not result.model.rules[0].holds(states[f.bad])


def cli(*args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, "-m", "fsmcheck", *args], cwd=ROOT, env=env,
                          capture_output=True, text=True)


def test_cli_reports_failure_trace_and_chart(tmp_path):
    out = tmp_path / "chart.md"
    p = cli("check", "examples/email_retry.py", "--mermaid", str(out))
    assert p.returncode == 1
    assert "FAIL  at_most_once_delivery" in p.stdout
    assert "shortest counterexample (2 steps)" in p.stdout
    assert "```mermaid" in p.stdout
    text = out.read_text()
    assert text.count("stateDiagram-v2") == 2 and "## broken" in text and "## fixed" in text


def test_cli_fixed_variant_exits_zero():
    p = cli("check", "examples/job_queue.py", "--variant", "fixed", "--no-chart")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "result: PASS" in p.stdout and "```" not in p.stdout


@pytest.mark.parametrize("args", [["check", "examples/nope.py"], ["check", "examples/email_retry.py", "--variant", "x"]])
def test_cli_usage_errors_exit_two(args):
    assert cli(*args).returncode == 2
