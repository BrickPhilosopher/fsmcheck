"""fsmcheck: a tiny explicit-state model checker for everyday workflows."""
from .engine import Finding, Graph, Result, check, explore
from .model import Action, Goal, Model, Rule, update

__version__ = "0.1.0"
__all__ = ["Action", "Goal", "Model", "Rule", "update", "check", "explore", "Result", "Finding", "Graph"]
