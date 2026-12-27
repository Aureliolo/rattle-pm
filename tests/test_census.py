#!/usr/bin/env python3
"""Regression tests for the contract-census scanner (#6).

saromanov reported one postcondition counted twice: `fn first() {}` next to
`fn second() -> u64 ensures { result ≡ 1 } { 1 }` made the scanner attribute
second's clause to first. The clause search is now scoped to the contract
region (it stops at the fn body), and fns with no postcondition count as
`absent` so consumers can assert it.
"""
import importlib.machinery
import importlib.util
import tempfile
import unittest
from pathlib import Path


def load_census():
    path = Path(__file__).resolve().parent.parent / "contract-census"
    loader = importlib.machinery.SourceFileLoader("cc", str(path))
    spec = importlib.util.spec_from_loader("cc", loader)
    cc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cc)
    return cc


class CensusAttributionTest(unittest.TestCase):
    def setUp(self):
        self.cc = load_census()

    def test_fn_without_postcondition_counts_absent(self):
        """The #6 repro: first gets no clauses, second keeps its ensures."""
        text = ("fn first() {}\n"
                "fn second() -> u64\n"
                "    ensures { result ≡ 1 }\n"
                "{ 1 }\n")
        contracts = self.cc.find_contracts(text)
        self.assertEqual(contracts[0]["clauses"], [])
        self.assertEqual([c["kind"] for c in contracts[1]["clauses"]],
                         ["ensures"])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "test.rt").write_text(text)
            _, totals, _ = self.cc.census(d)
            self.assertEqual(totals["equation"], 1)
            self.assertEqual(totals["absent"], 1)

    def test_precondition_on_first_does_not_leak(self):
        """Repeat with a precondition on first and only a postcondition on
        second: first carries requires but no ensures (absent), second keeps
        its ensures."""
        text = ("fn first(a: u64) -> u64\n"
                "    requires { a < 10 }\n"
                "{ a }\n"
                "fn second() -> u64\n"
                "    ensures { result ≡ 1 }\n"
                "{ 1 }\n")
        contracts = self.cc.find_contracts(text)
        self.assertEqual([c["kind"] for c in contracts[0]["clauses"]],
                         ["requires"])
        self.assertEqual([c["kind"] for c in contracts[1]["clauses"]],
                         ["ensures"])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "test.rt").write_text(text)
            _, totals, _ = self.cc.census(d)
            self.assertEqual(totals["equation"], 1)
            self.assertEqual(totals["absent"], 1)


if __name__ == "__main__":
    unittest.main()