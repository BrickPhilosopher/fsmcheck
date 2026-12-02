"""Command line: ``fsmcheck check MODEL.py``."""
from __future__ import annotations

import argparse
import importlib.util
import os
import sys
from typing import Dict, List, Optional

from . import __version__
from .engine import check
from .mermaid import fenced
from .model import Model
from .report import render


class ModelError(Exception):
    pass


def load_models(path: str) -> Dict[str, Model]:
    """Import a model file. It defines ``MODELS = {"name": Model(...)}`` or a single ``MODEL``."""
    if not os.path.isfile(path):
        raise ModelError("no such file: %s" % path)
    spec = importlib.util.spec_from_file_location("fsmcheck_model_" + os.path.basename(path)[:-3], path)
    if spec is None or spec.loader is None:
        raise ModelError("cannot import %s" % path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if hasattr(module, "MODELS"):
        models = dict(module.MODELS)
    elif hasattr(module, "MODEL"):
        models = {os.path.splitext(os.path.basename(path))[0]: module.MODEL}
    else:
        raise ModelError("%s defines neither MODELS nor MODEL" % path)
    for name, m in models.items():
        if not isinstance(m, Model):
            raise ModelError("%s[%r] is not an fsmcheck.Model" % (path, name))
    return models


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fsmcheck", description="Explore every state of a workflow model and check its rules.")
    p.add_argument("--version", action="version", version="fsmcheck " + __version__)
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check", help="check a model file")
    c.add_argument("model", help="path to a Python file defining MODELS or MODEL")
    c.add_argument("--variant", action="append", help="only check this variant (repeatable)")
    c.add_argument("--mermaid", metavar="OUT.md", help="also write the Mermaid charts to this Markdown file")
    c.add_argument("--no-chart", action="store_true", help="do not print the Mermaid chart to the terminal")
    c.add_argument("--max-states", type=int, default=200_000, help="stop exploring after this many states")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        models = load_models(args.model)
        wanted = args.variant or list(models)
        unknown = [w for w in wanted if w not in models]
        if unknown:
            raise ModelError("unknown variant %s; the file has: %s" % (", ".join(unknown), ", ".join(models)))
        failed = incomplete = False
        doc: List[str] = []
        for name in wanted:
            result = check(models[name], args.max_states)
            print(render(result, name))
            failed |= not result.ok
            incomplete |= not result.complete
            chart = fenced(result)
            if not args.no_chart:
                print("\n" + chart)
            print()
            doc.append("## %s: %s\n\n%s" % (name, models[name].title, chart))
        if args.mermaid:
            with open(args.mermaid, "w") as fh:
                fh.write("\n".join(doc))
    except ModelError as e:
        print("fsmcheck: %s" % e, file=sys.stderr)
        return 2
    except Exception as e:  # a model that crashes must never read as a pass
        print("fsmcheck: model error: %s: %s" % (type(e).__name__, e), file=sys.stderr)
        return 2
    if failed:
        return 1
    return 2 if incomplete else 0


if __name__ == "__main__":
    sys.exit(main())
