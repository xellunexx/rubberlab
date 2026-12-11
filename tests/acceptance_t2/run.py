"""Runs the RUBBERLAB turn-2 hardening contract and prints one verdict line on stdout.

Owner: Jarvis. Lanes: READ-ONLY. Run in the project root:
    C:\\Python312\\python.exe tests\\acceptance_t2\\run.py
PASS needs every pinned test to run, none failing, none skipped.
"""
import sys

sys.dont_write_bytecode = True

import unittest  # noqa: E402
from pathlib import Path  # noqa: E402

EXPECTED_TESTS = 13


def main():
    here = Path(__file__).resolve().parent
    suite = unittest.defaultTestLoader.discover(str(here), pattern="test_*.py", top_level_dir=str(here))
    result = unittest.TextTestRunner(stream=sys.stderr, verbosity=1).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    skipped = len(result.skipped) + len(result.expectedFailures)
    passed = failed == 0 and skipped == 0 and result.testsRun == EXPECTED_TESTS
    tag = "T2_CONTRACT_PASS" if passed else "T2_CONTRACT_FAIL"
    print("%s tests=%d expected=%d failed=%d skipped=%d" % (
        tag, result.testsRun, EXPECTED_TESTS, failed, skipped))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
