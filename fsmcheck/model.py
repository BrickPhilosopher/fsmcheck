"""The vocabulary of a model: states, actions, rules, goals."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple, Union

State = Dict[str, Any]
Move = Tuple[str, State]


def update(state: State, **changes: Any) -> State:
    """Return a copy of ``state`` with ``changes`` applied. Never mutate the state you were given."""
    new = dict(state)
    new.update(changes)
    return new


@dataclass(frozen=True)
class Action:
    """A named thing that can happen.

    ``step(state)`` yields ``(label, next_state)`` pairs, one per possible outcome. Yield nothing when the
    action is not enabled in ``state``. Yielding several pairs models nondeterminism (a network call that may
    succeed, time out, or lose its reply).
    """

    name: str
    step: Callable[[State], Iterable[Move]]


@dataclass(frozen=True)
class Rule:
    """A safety rule: ``holds(state)`` must be True in every reachable state."""

    name: str
    text: str
    holds: Callable[[State], bool]


@dataclass(frozen=True)
class Goal:
    """A recoverability rule: from every reachable state where ``applies`` is True, some path must still
    lead to a state where ``reached`` is True. It catches states from which success is no longer possible."""

    name: str
    text: str
    applies: Callable[[State], bool]
    reached: Callable[[State], bool]


@dataclass
class Model:
    title: str
    init: Union[State, Sequence[State]]
    actions: Sequence[Action]
    rules: Sequence[Rule]
    goals: Sequence[Goal] = field(default_factory=tuple)
    # If given, a reachable state with no way forward that is not ``final`` is reported as a deadlock.
    final: Optional[Callable[[State], bool]] = None
    # Short node text for the Mermaid chart. Defaults to "key=value, ...".
    label: Optional[Callable[[State], str]] = None

    def initial_states(self) -> List[State]:
        return [dict(self.init)] if isinstance(self.init, dict) else [dict(s) for s in self.init]
