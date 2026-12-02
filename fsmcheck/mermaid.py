"""Render an explored model as a Mermaid stateDiagram-v2."""
from __future__ import annotations

import re
from typing import Dict, List, Set, Tuple

from .engine import Result
from .report import describe

FULL_GRAPH_LIMIT = 60


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r'[:;"#<>{}()]', " ", text)).strip()


def render(result: Result, full_limit: int = FULL_GRAPH_LIMIT) -> str:
    """States where a check first breaks are red, states on a shortest counterexample get a blue outline.
    Small graphs are drawn whole; large ones are cut down to the counterexample paths."""
    g, model = result.graph, result.model
    label = model.label or describe
    bad: Set[int] = {i for f in result.findings for i in f.entries}
    on_path: Set[int] = set()
    path_edges: Set[Tuple[int, int]] = set()
    for f in result.findings:
        for src, _a, _l, dst in f.trace:
            on_path.update((src, dst))
            path_edges.add((src, dst))
    if len(g.states) <= full_limit:
        keep = set(range(len(g.states)))
    else:
        keep = on_path | set(range(len(model.initial_states())))

    names: Dict[int, str] = {i: "s%d" % n for n, i in enumerate(sorted(keep))}
    out: List[str] = ["stateDiagram-v2", "    direction LR"]
    for i in sorted(keep):
        out.append('    state "%s" as %s' % (_clean(label(g.states[i])), names[i]))
    for i in range(len(model.initial_states())):
        out.append("    [*] --> %s" % names[i])
    arrows: Dict[Tuple[int, int], List[str]] = {}
    for src, action, outcome, dst in g.edges:
        if src == dst or src not in keep or dst not in keep:
            continue
        text = _clean("%s - %s" % (action, outcome))
        if text not in arrows.setdefault((src, dst), []):
            arrows[(src, dst)].append(text)
    for (src, dst), texts in sorted(arrows.items()):
        out.append("    %s --> %s: %s" % (names[src], names[dst], " / ".join(texts)))
    out += ["    classDef bad fill:#ffe5e5,stroke:#d32f2f,stroke-width:3px,color:#7f1d1d",
            "    classDef trail stroke:#1976d2,stroke-width:3px"]
    if bad & keep:
        out.append("    class %s bad" % ",".join(names[i] for i in sorted(bad & keep)))
    trail = (on_path & keep) - bad
    if trail:
        out.append("    class %s trail" % ",".join(names[i] for i in sorted(trail)))
    return "\n".join(out) + "\n"


def fenced(result: Result, full_limit: int = FULL_GRAPH_LIMIT) -> str:
    return "```mermaid\n%s```\n" % render(result, full_limit)
