"""Smoke test: packages import and expose a version."""

import moneytree
import riskgate


def test_packages_import() -> None:
    assert moneytree.__version__
    assert riskgate.__doc__ and "independent" in riskgate.__doc__.lower()
