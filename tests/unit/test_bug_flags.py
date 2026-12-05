"""The BUG_MODE harness itself: off by default, all-on, or a chosen subset."""

import allure
import pytest

from common.bugs import Bug, active_bugs, is_active

pytestmark = [pytest.mark.unit, allure.feature("Bug-mode harness (unit)")]


def test_off_by_default() -> None:
    assert active_bugs() == []


def test_all_bugs_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BUG_MODE", "true")
    assert len(active_bugs()) == 10


def test_subset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BUG_MODE", "TRUE")
    monkeypatch.setenv("BUGS", "bug-03, BUG-07")
    assert active_bugs() == ["BUG-03", "BUG-07"]
    assert is_active(Bug.IDOR) and not is_active(Bug.DOUBLE_DEBIT)
