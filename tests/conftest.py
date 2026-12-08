"""Tests that read the built data skip, with a pointer to the build, until it has been run."""
from pathlib import Path

import pytest

from coursegraph import config

REASON = "needs the built data: run `python -m coursegraph.build` first"


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    exc = call.excinfo
    missing = Path(getattr(exc.value, "filename", "") or "") if exc else None
    if exc and exc.errisinstance(FileNotFoundError) and config.DATA_DIR in missing.resolve().parents:
        report.outcome = "skipped"
        report.longrepr = (str(item.path), item.location[1], f"Skipped: {REASON}")
    return report
