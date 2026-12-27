#!/usr/bin/env python3
"""Unit tests for contract-mutate-rt verdict classification (#8).

8endit reported that every nonzero mutant build was recorded as CAUGHT, so a
copied crate failing on target configuration read as a proof rejection.
The harness now classifies the diagnostic: proof text -> CAUGHT, structural
text -> BUILD_FAIL, anything else -> ERROR.
"""
import importlib.machinery
import importlib.util
import unittest
from pathlib import Path


def load_mutate():
    path = Path(__file__).resolve().parent.parent / "contract-mutate-rt"
    loader = importlib.machinery.SourceFileLoader("cm", str(path))
    spec = importlib.util.spec_from_loader("cm", loader)
    cm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cm)
    return cm


class VerdictClassificationTest(unittest.TestCase):
    def setUp(self):
        self.cm = load_mutate()

    def test_build_success_survives(self):
        self.assertEqual(self.cm.classify_verdict(True, ""), "SURVIVED")

    def test_proof_diagnostic_caught(self):
        self.assertEqual(
            self.cm.classify_verdict(
                False, "error: goal does not follow from the premises"),
            "CAUGHT")

    def test_structural_break_is_build_fail(self):
        self.assertEqual(
            self.cm.classify_verdict(
                False, "error: expected type u64, found bool"),
            "BUILD_FAIL")

    def test_unclassified_diagnostic_is_error(self):
        self.assertEqual(
            self.cm.classify_verdict(False, "bazel: something strange"),
            "ERROR")


if __name__ == "__main__":
    unittest.main()