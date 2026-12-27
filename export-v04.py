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

Outcome mapping: a CAUGHT mutant is classified from its diagnostic - a
confirmed proof failure -> rejected, a structural build break (name
resolution, scoping, typing) -> compile_error, anything else -> error.
SURVIVED -> survived, NO-OP -> skipped. The raw per-crate JSON preserves
the build exit status and diagnostic; each report mutant points at it.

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

# A CAUGHT mutant means the bazel build returned nonzero. That is not
# always a proof rejection: the mutation can break name resolution,
# scoping or typing before the proof checker ever runs. Classify the
# diagnostic so the report distinguishes proof rejections from structural
# build breaks (the v0.4 outcome enum: rejected / compile_error / error).
PROOF_RE = re.compile(
    r"has goals that its tactic doesn't prove"
    r"|goal does not follow"
    r"|no occurrence of the path"
    r"|grind"
    r"|tactic",
    re.IGNORECASE,
)
COMPILE_RE = re.compile(
    r"expected type"
    r"|has no .* that can be named"
    r"|has no field"
    r"|is not in scope"
    r"|is not a field of record"
    r"|types differ"
    r"|syntax error"
    r"|unbound"
    r"|namespace mismatch"
    r"|no such target"
    r"|failed to load"
    r"|unknown",
    re.IGNORECASE,
)


def classify_caught(detail):
    if not detail:
        return "error"
    if PROOF_RE.search(detail):
        return "rejected"
    if COMPILE_RE.search(detail):
        return "compile_error"
    return "error"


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
            # Crate-qualify so identities and function refs stay unique and
            # stable across crates and source paths (two crates may share a
            # function name; a bare name would collide).
            fn_ref = "%s::%s" % (crate_rel, fn)
            cid_ref = "%s::%s" % (crate_rel, cid)
            key = "%s/%s" % (cid_ref, operator)
            verdict = rec["verdict"]
            if verdict == "CAUGHT":
                outcome = classify_caught(rec.get("detail", ""))
            elif verdict == "SURVIVED":
                outcome = "survived"
            elif verdict == "BUILD_FAIL":
                outcome = "compile_error"
            elif verdict == "NO-OP":
                outcome = "skipped"
            else:
                outcome = "error"
            entry = {
                "function": fn_ref,
                "operator": operator,
                "change": OPERATORS.get(operator, operator),
                "outcome": outcome,
            }
            # Artifact: pointer into the raw per-crate record, which
            # preserves the deterministic mutant id, the exact clause,
            # the operator, the control build and the build diagnostic.
            entry["artifact"] = "raw/%s#%s" % (Path(path).stem, rec["id"])
            mutants[key] = entry
            if fn_ref not in functions:
                loc = find_function(tree, crate_rel, fn)
                if loc:
                    functions[fn_ref] = {"path": loc[0], "line": loc[1]}
                else:
                    functions[fn_ref] = {"path": "(unresolved)", "line": 0}

    report = {
        "version": "0.4",
        "build": {
            "repository": "https://github.com/anthropics/rattle",
            "revision": args.revision,
            "crate": ", ".join(sorted(crates)) if crates else "(none)",
            "target": args.target,
            "features": [],
            "scope": "all",
            # A proof-enabled build, not a separate test run.
            "tests": False,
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
        counts = {}
        for m in mutants.values():
            counts[m["outcome"]] = counts.get(m["outcome"], 0) + 1
        print("wrote %s: %d mutants (%s), %d functions" % (
            args.out, len(mutants),
            ", ".join("%s %d" % (k, v) for k, v in sorted(counts.items())),
            len(functions)), file=sys.stderr)


if __name__ == "__main__":
    main()