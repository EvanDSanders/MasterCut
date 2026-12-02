"""Report and gate function and module coverage from a ``coverage json`` file.

Usage: ``python Tests/tools/function_coverage.py coverage.json --min-functions 35 --min-modules 20``

A function counts as covered when at least one of its lines ran. A module counts as solid when at
least ``--solid`` (default 70) percent of its functions are covered. Needs coverage >= 7.6.
"""

import argparse
import json
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("report")
    parser.add_argument("--min-functions", type=float, default=0.0, help="minimum percent of functions covered")
    parser.add_argument("--min-modules", type=float, default=0.0, help="minimum percent of solid modules")
    parser.add_argument("--solid", type=float, default=70.0, help="percent of functions that makes a module solid")
    parser.add_argument("--list", action="store_true", help="print every module")
    args = parser.parse_args()
    with open(args.report, encoding="utf-8") as handle:
        files: dict = json.load(handle)["files"]
    total = covered = modules = solid = 0
    for path, data in sorted(files.items()):
        functions = [fn for name, fn in data.get("functions", {}).items() if name]
        if not functions:
            continue
        executed: int = sum(fn["summary"]["covered_lines"] > 0 for fn in functions)
        total, covered, modules = total + len(functions), covered + executed, modules + 1
        solid += 100 * executed / len(functions) >= args.solid
        if args.list:
            print(f"{path:60} {executed:3}/{len(functions):3}")
    functionPercent: float = 100 * covered / max(total, 1)
    modulePercent: float = 100 * solid / max(modules, 1)
    print(f"functions: {covered}/{total} ({functionPercent:.1f} %)")
    print(f"modules with >= {args.solid:.0f} % of functions covered: {solid}/{modules} ({modulePercent:.1f} %)")
    failed: bool = functionPercent < args.min_functions or modulePercent < args.min_modules
    if failed:
        print("coverage gate FAILED", file=sys.stderr)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
