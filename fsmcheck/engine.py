"""Breadth-first exploration of a model and evaluation of its rules."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from .model import Model, State

Edge = Tuple[int, str, str, int]  # source index, action name, outcome label, target index


def freeze(state: State) -> tuple:
    return tuple((k, type(v).__name__, v) for k, v in sorted(state.items()))


@dataclass
class Graph:
    states: List[State] = field(default_factory=list)
    parent: Dict[int, Optional[Tuple[int, str, str]]] = field(default_factory=dict)
    edges: List[Edge] = field(default_factory=list)
    complete: bool = True
    initial: List[int] = field(default_factory=list)
    # States with at least one successor that was not explored because --max-states was hit.
    frontier: Set[int] = field(default_factory=set)

    def path_to(self, index: int) -> List[Edge]:
        """The shortest path from an initial state to ``index`` (BFS guarantees it is shortest)."""
        out: List[Edge] = []
        while self.parent[index] is not None:
            src, action, label = self.parent[index]
            out.append((src, action, label, index))
            index = src
        out.reverse()
        return out


def explore(model: Model, max_states: int = 200_000) -> Graph:
    g = Graph()
    seen: Dict[tuple, int] = {}
    queue: deque = deque()
    for s in model.initial_states():
        key = freeze(s)
        if key not in seen:
            seen[key] = len(g.states)
            g.states.append(s)
            g.parent[seen[key]] = None
            queue.append(seen[key])
        if seen[key] not in g.initial:
            g.initial.append(seen[key])
    while queue:
        i = queue.popleft()
        for action in model.actions:
            for label, nxt in action.step(dict(g.states[i])) or ():
                key = freeze(nxt)
                j = seen.get(key)
                if j is None:
                    if len(g.states) >= max_states:
                        g.complete = False
                        g.frontier.add(i)
                        continue
                    j = seen[key] = len(g.states)
                    g.states.append(dict(nxt))
                    g.parent[j] = (i, action.name, label)
                    queue.append(j)
                g.edges.append((i, action.name, label, j))
    return g


@dataclass
class Finding:
    """The outcome of one check. ``bad`` is the index of the first (shortest-path) offending state."""

    name: str
    kind: str  # "rule", "goal" or "deadlock"
    text: str
    bad: Optional[int]
    trace: List[Edge]
    # Every state where the check is violated, and the subset entered from a state where it still held.
    violating: List[int] = field(default_factory=list)
    entries: List[int] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.bad is None


@dataclass
class Result:
    model: Model
    graph: Graph
    findings: List[Finding]

    @property
    def ok(self) -> bool:
        return all(f.ok for f in self.findings)

    @property
    def complete(self) -> bool:
        return self.graph.complete


def _can_reach(edges: List[Edge], targets: Set[int]) -> Set[int]:
    back: Dict[int, List[int]] = {}
    for src, _a, _l, dst in edges:
        back.setdefault(dst, []).append(src)
    seen = set(targets)
    queue = deque(targets)
    while queue:
        for src in back.get(queue.popleft(), ()):
            if src not in seen:
                seen.add(src)
                queue.append(src)
    return seen


def check(model: Model, max_states: int = 200_000) -> Result:
    g = explore(model, max_states)
    findings: List[Finding] = []

    initial = set(g.initial)

    def add(name: str, kind: str, text: str, violating: List[int]) -> None:
        bad = violating[0] if violating else None  # BFS numbering: the lowest index is the closest to the start
        bad_set = set(violating)
        entries = [i for i in violating if i in initial
                   or any(dst == i and src not in bad_set for src, _a, _l, dst in g.edges)]
        findings.append(Finding(name, kind, text, bad, g.path_to(bad) if bad is not None else [],
                                violating, entries))

    for rule in model.rules:
        add(rule.name, "rule", rule.text, [i for i, s in enumerate(g.states) if not rule.holds(s)])
    for goal in model.goals:
        good = _can_reach(g.edges, {i for i, s in enumerate(g.states) if goal.reached(s)})
        # On a truncated graph a state that can reach the frontier may still reach the goal beyond it.
        unknown = _can_reach(g.edges, g.frontier) if g.frontier else set()
        add(goal.name, "goal", goal.text,
            [i for i, s in enumerate(g.states) if goal.applies(s) and i not in good and i not in unknown])
    if model.final is not None:
        has_move = {src for src, _a, _l, dst in g.edges if src != dst}
        add("no_deadlock", "deadlock", "every state with no way forward is an intended end state",
            [i for i, s in enumerate(g.states) if i not in has_move and i not in g.frontier and not model.final(s)])
    return Result(model, g, findings)
