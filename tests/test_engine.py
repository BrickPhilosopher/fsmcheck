from fsmcheck import Action, Goal, Model, Rule, check, update
from fsmcheck.mermaid import render


def counter(limit, cap=None):
    def inc(s):
        if s["n"] < limit:
            yield "inc", update(s, n=s["n"] + 1)
    return Model("counter", {"n": 0}, [Action("inc", inc)],
                 [Rule("small", "n stays below 3", lambda s: s["n"] < 3)],
                 final=lambda s: s["n"] == limit)


def test_shortest_path_is_returned():
    # Two ways to reach n=3: +1,+1,+1 or +3. BFS must return the 1-step path.
    def jump(s):
        yield "+1", update(s, n=s["n"] + 1)
        yield "+3", update(s, n=s["n"] + 3)
    m = Model("jump", {"n": 0}, [Action("jump", jump)], [Rule("small", "n < 3", lambda s: s["n"] < 3)])
    r = check(m, max_states=50)
    assert [len(f.trace) for f in r.findings] == [1]


def test_passing_model_and_state_count():
    r = check(counter(2))
    assert r.ok and len(r.graph.states) == 3


def test_violation_in_initial_state_has_empty_trace():
    m = Model("bad start", {"n": 5}, [], [Rule("small", "n < 3", lambda s: s["n"] < 3)])
    f = check(m).findings[0]
    assert not f.ok and f.trace == []


def test_deadlock_is_found_when_a_dead_end_is_not_final():
    m = counter(2)
    m.final = lambda s: False
    r = check(m)
    assert [f.name for f in r.findings if not f.ok] == ["no_deadlock"]


def test_goal_catches_a_trap_state():
    def step(s):
        if s["at"] == "start":
            yield "to goal", update(s, at="goal")
            yield "to trap", update(s, at="trap")
        if s["at"] == "trap":
            yield "spin", update(s, spin=not s["spin"])
    m = Model("trap", {"at": "start", "spin": False}, [Action("step", step)], [],
              goals=[Goal("reach_goal", "goal stays reachable", lambda s: True, lambda s: s["at"] == "goal")])
    f = check(m).findings[0]
    assert not f.ok and len(f.trace) == 1


def test_truncated_exploration_is_flagged_not_trusted():
    r = check(counter(1000), max_states=10)
    assert not r.complete


def test_mermaid_marks_bad_states_and_stays_valid_looking():
    text = render(check(counter(5)))
    assert text.startswith("stateDiagram-v2")
    assert "class s3 bad" in text and "[*] --> s0" in text


def test_large_graphs_are_cut_to_the_counterexample():
    full = render(check(counter(20)), full_limit=100)
    cut = render(check(counter(20)), full_limit=5)
    assert full.count("state \"") == 21 and cut.count("state \"") == 4


def test_truncated_search_is_inconclusive_not_a_false_deadlock():
    m = Model("long counter", {"n": 0}, [Action("inc", lambda s: [("inc", update(s, n=s["n"] + 1))] if s["n"] < 20 else [])],
              [Rule("bounded", "n <= 20", lambda s: s["n"] <= 20)],
              goals=[Goal("finish", "can reach n=20", lambda s: True, lambda s: s["n"] == 20)],
              final=lambda s: s["n"] == 20)
    assert check(m, max_states=100).ok
    r = check(m, max_states=5)
    assert not r.complete and r.ok, [f.name for f in r.findings if not f.ok]


def test_truncated_search_still_reports_real_rule_violations():
    r = check(counter(20), max_states=5)
    assert not r.complete and [f.name for f in r.findings if not f.ok] == ["small"]


def test_cli_exit_code_for_truncated_valid_model_is_2(tmp_path):
    from fsmcheck.cli import main
    f = tmp_path / "m.py"
    f.write_text("from fsmcheck import *\n"
                 "MODEL = Model('c', {'n': 0}, [Action('inc', lambda s: [('inc', update(s, n=s['n']+1))] if s['n'] < 20 else [])],"
                 " [Rule('ok', 'always', lambda s: True)], final=lambda s: s['n'] == 20)\n")
    assert main(["check", str(f), "--max-states", "5", "--no-chart"]) == 2
    assert main(["check", str(f), "--no-chart"]) == 0


def test_duplicate_initial_states_render():
    m = Model("dup", [{"n": 0}, {"n": 0}], [], [])
    assert "[*] --> s0" in render(check(m))


def test_diff_handles_added_key():
    from fsmcheck.report import diff
    assert "b: (unset) -> 2" in diff({"a": 1}, {"a": 1, "b": 2})


def test_bool_and_int_states_are_distinct():
    m = Model("types", [{"x": False}, {"x": 0}], [], [])
    assert len(check(m).graph.states) == 2
