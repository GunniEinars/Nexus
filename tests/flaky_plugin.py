"""D167 (owner A7, D149): a test labelled `known_flaky` gets exactly one tracked retry when it fails, so a load-
sensitive test cannot revert a whole merge in a Low merge gate (H1 and H3, 2026-12-10). The canonical gate already
reruns failures in isolation; this covers every suite. Unlabelled tests never get a retry. Each labelled test is on
READY_PLAN's must-fix-before-"ready" list; the label is tracking, not forgiveness."""
import pytest


def pytest_configure(config):
    config.addinivalue_line("markers", "known_flaky(reason): one tracked retry on failure (D167); must be fixed "
                                       "before 'ready'")


def pytest_runtest_protocol(item, nextitem):
    if item.get_closest_marker("known_flaky") is None:
        return None
    from _pytest.runner import runtestprotocol
    item.ihook.pytest_runtest_logstart(nodeid=item.nodeid, location=item.location)
    reports = runtestprotocol(item, nextitem=nextitem, log=False)
    if any(r.failed for r in reports):
        reports = runtestprotocol(item, nextitem=nextitem, log=False)
        for r in reports:
            r.user_properties.append(("known_flaky_retried", True))
            r.sections.append(("known_flaky", "retried once after a failure (D167, tracked)"))
    for r in reports:
        item.ihook.pytest_runtest_logreport(report=r)
    item.ihook.pytest_runtest_logfinish(nodeid=item.nodeid, location=item.location)
    return True
