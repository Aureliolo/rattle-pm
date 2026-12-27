# Contract mutation: does the proof pin each clause down?

This example is a `contract` section report produced by `contract-mutate-rt`
(Zdgsd/rattle-pm) over the six shipped example crates of the Rattle tree at
revision 3237c14.

## What it tests

Each contract clause gets two mutants:

1. `drop` - delete the clause's line(s) entirely.
2. `false` - replace the clause's body with `⊥` (false).

The whole crate is copied under `build/mutants/`, rebuilt with bazel, and the
verdict follows:

- `CAUGHT` (outcome `rejected`): the build fails. The proof depends on the
  clause; the mutant is distinguishable from the original.
- `SURVIVED` (outcome `survived`): the mutant builds. The proof cannot tell
  it from the original - the clause is either redundant at its use sites or
  pinned only by something outside the crate.
- `NO-OP` (outcome `skipped`): the mutation changed nothing.

## Results (288 mutants)

| crate | mutants | rejected | survived | skipped |
|---|---|---|---|---|
| `tests/programs/by_hand/clauses` | 42 | 27 | 14 | 1 |
| `examples/chunks` | 18 | 18 | 0 | 0 |
| `examples/exprc` | 106 | 106 | 0 | 0 |
| `examples/rounding` | 50 | 50 | 0 | 0 |
| `examples/ray_tracer` (`plain/plain`) | 66 | 66 | 0 | 0 |
| `examples/zlib` (`variants/faster/codec`) | 6 | 6 | 0 | 0 |

Every shipped example is fully pinned: 246 mutants, all caught. The only
survivors are in the by_hand clause-kind showcase, and they are structural:
`wait.total_if { forever ≡ false }` survives a drop because the
`while forever {}` body makes totality moot, and `halves.requires.small`
survives a drop because no caller passes n ≥ 100.

## Reproduce

    contract-mutate-rt TREE CRATE [--target T] --json   # per crate; add --keep
    export-v04.py --tree TREE --revision 3237c14... --out report.json results/*.json

`export-v04.py` folds the per-crate JSON into this report: it maps verdicts
to outcomes, resolves each function's path and line from the tree, and sets
`control: passed` when every original crate proved. Survivor `artifact`
values point at `build/mutants/<id>` in the tree; re-run the clauses crate
with `--keep` to regenerate those copies.

## Relationship to the other two dimensions

- `verification` (this tool's sibling): does the proof hold at all?
- `implementation` mutation (#355, Socialpranker): does the clause reject
  changed behaviour?
- `contract` mutation (this example): does the proof pin the clause down?

Three tools, three questions. This report answers the third.