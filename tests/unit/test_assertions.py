"""The framework's own assertion helpers: empty results fail as checks, never as errors."""

import pytest

from tests.core.assertions import first, present

pytestmark = pytest.mark.unit


def test_first_returns_the_first_item() -> None:
    assert first([{"id": "FL-1"}, {"id": "FL-2"}], "flight") == {"id": "FL-1"}


def test_first_on_empty_list_is_an_assertion_with_context() -> None:
    with pytest.raises(AssertionError, match=r"expected at least 1 flight for DEL-DXB, got 0"):
        first([], "flight for DEL-DXB")


def test_present_returns_the_value_and_rejects_none() -> None:
    assert present({"id": "TC1"}, "booking row TC1") == {"id": "TC1"}
    with pytest.raises(AssertionError, match="expected booking row TC1 to exist"):
        present(None, "booking row TC1")
