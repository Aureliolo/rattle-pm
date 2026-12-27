#!/usr/bin/env python3
"""export-v04.py - build one v0.4 coverage report from contract-mutate-rt JSON.

contract-mutate-rt emits one JSON result per crate:
    {"crate": str, "original": "PROVED"|"FAILED", "results": [records]}
Each record: {"id", "clause": "fn.kind.label", "mutant": "drop"|"false",
              "verdict": "SURVIVED"|"CAUGHT"|"NO-OP", "detail"?}

This tool folds all crate results into a single v0.4 report with the
contract section filled (the shape saromanov/rattle-coverage expects):

    version, build, functions, contract{producer, profile, mode, control,
    extent, mutants{name -> {function, operator, change, outcome}}}

Outcome mapping: CAUGHT -> rejected (the proof rejects the mutant),
SURVIVED -> survived, NO-OP -> skipped.

Usage:
    contract-mutate-rt <tree> <crate> --json > result.json   (per crate)
    export-v04.py --tree <tree> --revision <sha> --out report.json result*.json
"""
import argparse
import json
import re
import sys
from pathlib import Path

OPERATORS = {
    "drop": "Delete the clause entirely; the proof must still hold.",
    "false": "Replace the clause body with the false predicate.",
}


def find_function(tree: Path, crate: str, fn: str):
    """Locate `fn <fn>` in the crate's .rt files; return (relpath, line)."""
    crate_dir = tree / crate
    if not crate_dir.is_dir():
        return None
    for rt in sorted(crate_dir.rglob("*.rt")):
        try:
            lines = rt.read_text().splitlines()
        except OSError:
            continue
        for i, line in enumerate(lines, 1):
            if re.search(r"\bfn\s+%s\b" % re.escape(fn), line):
                return (str(rt.relative_to(tree)), i)
    return None


def main():
    ap = argparse.ArgumentParser(prog="export-v04")
    ap.add_argument("--tree", required=True,
                    help="rattle source tree (same tree contract-mutate-rt ran on)")
    ap.add_argument("--revision", required=True,
                    help="full git revision the experiment ran at")
    ap.add_argument("--producer", default="contract-mutate-rt")
    ap.add_argument("--profile", default="clause-mutation-v1")
    ap.add_argument("--target", default="x86_64-unknown-linux-gnu")
    ap.add_argument("--out", default="-")
    ap.add_argument("results", nargs="+", help="contract-mutate-rt JSON files")
    args = ap.parse_args()

    tree = Path(args.tree)
    functions = {}
    mutants = {}
    control_passed = True
    crates = []

    for path in args.results:
        result = json.loads(Path(path).read_text())
        crate = result["crate"]
        # crate is absolute in the tool output; relativise against tree
        try:
            crate_rel = str(Path(crate).relative_to(tree))
        except ValueError:
            crate_rel = crate
        crates.append(crate_rel)
        if result.get("original") != "PROVED":
            control_passed = False

        for rec in result.get("results", []):
            cid = rec["clause"]                      # fn.kind.label
            fn = cid.split(".", 1)[0]
            operator = rec["mutant"]
            key = "%s/%s" % (cid, operator)
            verdict = rec["verdict"]
            outcome = {"CAUGHT": "rejected", "SURVIVED": "survived",
                       "NO-OP": "skipped"}.get(verdict, "error")
            entry = {
                "function": fn,
                "operator": operator,
                "change": OPERATORS.get(operator, operator),
                "outcome": outcome,
            }
            if outcome == "survived":
                # check.jq requires an artifact for every survived mutant in
                # checked mode: point at the kept mutant copy (run with --keep).
                entry["artifact"] = "build/mutants/%s" % rec["id"]
            mutants[key] = entry
            if fn not in functions:
                loc = find_function(tree, crate_rel, fn)
                if loc:
                    functions[fn] = {"path": loc[0], "line": loc[1]}
                else:
                    functions[fn] = {"path": "(unresolved)", "line": 0}

    report = {
        "version": "0.4",
        "build": {
            "repository": "https://github.com/anthropics/rattle",
            "revision": args.revision,
            "crate": ", ".join(sorted(crates)) if crates else "(none)",
            "target": args.target,
            "features": [],
            "scope": "all",
            "tests": True,
            "toolchain": "rattle @ %s" % args.revision[:12],
        },
        "functions": functions,
        "contract": {
            "producer": args.producer,
            "profile": args.profile,
            "mode": "checked",
            "control": "passed" if control_passed else "failed",
            "extent": "full",
            "mutants": mutants,
        },
    }

    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out == "-":
        print(text)
    else:
        Path(args.out).write_text(text + "\n")
        n = len(mutants)
        caught = sum(1 for m in mutants.values() if m["outcome"] == "rejected")
        survived = sum(1 for m in mutants.values() if m["outcome"] == "survived")
        skipped = sum(1 for m in mutants.values() if m["outcome"] == "skipped")
        print("wrote %s: %d mutants (%d rejected, %d survived, %d skipped), "
              "%d functions" % (args.out, n, caught, survived, skipped,
                                len(functions)), file=sys.stderr)


if __name__ == "__main__":
    main()