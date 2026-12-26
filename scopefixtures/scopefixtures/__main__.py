"""Command-line interface for scopefixtures."""

import argparse
import csv
import json
import sys
from difflib import unified_diff
from pathlib import Path

from . import Policy, load_json


def _render(value):
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("example", help="print a sample ticket policy as JSON")
    generate = commands.add_parser("generate", help="emit one role and region")
    generate.add_argument("policy")
    generate.add_argument("--role", required=True)
    generate.add_argument("--region", required=True)
    generate.add_argument("--count", type=int, default=5)
    generate.add_argument("--seed", type=int, default=0)
    generate.add_argument("--format", choices=["json", "csv", "jsonl"], default="json")
    snapshot = commands.add_parser("snapshot", help="print all allowed column lists")
    snapshot.add_argument("policy")
    check = commands.add_parser(
        "check", help="compare visible columns to a reviewed snapshot"
    )
    check.add_argument("policy")
    check.add_argument("baseline")
    args = parser.parse_args(argv)
    try:
        if args.command == "example":
            # Wheels package the same examples alongside this module.
            folder = Path(__file__).resolve().parent
            sample = folder / "examples" / "tickets.json"
            if not sample.is_file() and (folder.parent / "pyproject.toml").is_file():
                sample = folder.parent / "examples" / "tickets.json"
            sys.stdout.write(sample.read_text(encoding="utf-8"))
            return 0
        policy = Policy.load(args.policy)
        if args.command == "snapshot":
            sys.stdout.write(_render(policy.snapshot()))
        elif args.command == "check":
            before = _render(load_json(args.baseline))
            after = _render(policy.snapshot())
            if before != after:
                sys.stderr.writelines(
                    unified_diff(
                        before.splitlines(True),
                        after.splitlines(True),
                        fromfile=args.baseline,
                        tofile=args.policy,
                    )
                )
                return 1
        else:
            rows = policy.rows(args.role, args.region, args.count, args.seed)
            if args.format == "csv":
                writer = csv.DictWriter(
                    sys.stdout,
                    policy.columns(args.role, args.region),
                    lineterminator="\n",
                )
                writer.writeheader()
                writer.writerows(rows)
            elif args.format == "jsonl":
                for row in rows:
                    print(json.dumps(row))
            else:
                print("[")
                for i, row in enumerate(rows, 1):
                    print("  " + json.dumps(row), end=",\n" if i < args.count else "\n")
                print("]")
    except BrokenPipeError:
        return 1
    except (OSError, ValueError) as error:
        print(f"scopefixtures: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
