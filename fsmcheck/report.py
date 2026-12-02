"""Plain-text report for a Result."""
from __future__ import annotations

from typing import List

from .engine import Result
from .model import State


def describe(state: State) -> str:
    return " ".join("%s=%s" % (k, state[k]) for k in sorted(state))


def diff(before: State, after: State) -> str:
    changed = ["%s: %s -> %s" % (k, before.get(k, "(unset)"), after.get(k, "(unset)"))
               for k in sorted(set(before) | set(after)) if before.get(k) != after.get(k)]
    return ", ".join(changed) if changed else "(no visible change)"


def render(result: Result, name: str) -> str:
    g = result.graph
    lines: List[str] = []
    lines.append("== %s: %s ==" % (name, result.model.title))
    lines.append("explored %d states, %d transitions%s" % (
        len(g.states), len(g.edges),
        "" if g.complete else "  (INCOMPLETE: hit --max-states, a PASS below only covers what was explored)"))
    for f in result.findings:
        lines.append("  %s  %-26s %s" % ("PASS" if f.ok else "FAIL", f.name, f.text))
        if f.ok:
            continue
        lines.append("        shortest counterexample (%d step%s):" % (len(f.trace), "" if len(f.trace) == 1 else "s"))
        start = f.trace[0][0] if f.trace else f.bad
        lines.append("          start  %s" % describe(g.states[start]))
        for n, (src, action, label, dst) in enumerate(f.trace, 1):
            lines.append("          %d. %s - %s" % (n, action, label))
            lines.append("               %s" % diff(g.states[src], g.states[dst]))
    verdict = "PASS" if result.ok else "FAIL (%d of %d checks)" % (
        sum(not f.ok for f in result.findings), len(result.findings))
    lines.append("result: %s" % verdict)
    return "\n".join(lines)
