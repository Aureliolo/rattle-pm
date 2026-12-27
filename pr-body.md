# examples/contract-mutation: the 288-mutant report

Adds a `contract` section example to the v0.4 format: the full
contract-mutation experiment over the six shipped example crates of the
Rattle tree, at revision 3237c14.

## Why this example

Saromanov's proposal in anthropics/rattle#355 was to combine three
complementary dimensions into one verification coverage report:

1. `verification` - does the proof hold at all?
2. `implementation` mutation - does the clause reject changed behaviour?
3. `contract` mutation - does the proof pin the clause down?

The format had `verification` and `implementation` examples but no
`contract` example. This fills the third slot with real data instead of a
demo: 288 mutants, raw verdicts, pinned revision, machine-readable.

## The data

| crate | mutants | rejected | survived | skipped |
|---|---|---|---|---|
| `tests/programs/by_hand/clauses` | 42 | 27 | 14 | 1 |
| `examples/chunks` | 18 | 18 | 0 | 0 |
| `examples/exprc` | 106 | 106 | 0 | 0 |
| `examples/rounding` | 50 | 50 | 0 | 0 |
| `examples/ray_tracer` (`plain/plain`) | 66 | 66 | 0 | 0 |
| `examples/zlib` (`variants/faster/codec`) | 6 | 6 | 0 | 0 |

Every shipped example is fully pinned: 246 mutants, all caught. The only
survivors are in the by_hand clause-kind showcase, and they are structural
(`wait.total_if { forever ≡ false }` survives a drop because the
`while forever {}` body makes totality moot; `halves.requires.small`
survives because no caller passes n >= 100). A surviving clause is either
redundant at its use sites or pinned only by something outside the crate.

## Reproduce

    contract-mutate-rt TREE CRATE [--target T] --json   # per crate
    export-v04.py --tree TREE --revision <sha> --out report.json results/*.json

Both tools live in Zdgsd/rattle-pm. The report maps CAUGHT -> rejected,
SURVIVED -> survived, NO-OP -> skipped, resolves each function's path and
line from the tree, and sets `control: passed` when every original crate
proved.

## Related

- anthropics/rattle#355 (Socialpranker) - the implementation-mutation half.
- anthropics/rattle#1695 (Omnet) - spec adequacy: 22 promises a model found
  too weak without seeing the implementation. A third angle on the same
  question; this report is the mechanical one.