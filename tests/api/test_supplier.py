"""Supplier-service API (the mock external supplier) including its control plane."""

import allure
import pytest

from tests.core.assertions import assert_error, assert_status
from tests.core.clients import SupplierClient
from tests.core.timeutil import local_date

pytestmark = [pytest.mark.api, pytest.mark.regression, allure.feature("Supplier")]


@allure.story("Inventory")
def test_quote_reports_price_and_availability(supplier_api, flight_factory) -> None:
    flight = flight_factory(seats=4, price=7300)
    quote = assert_status(supplier_api.quote(flight["id"], 3), 200)
    assert (quote["unit_price"], quote["available"], quote["units_available"]) == (7300, True, 4)
    assert quote["item"]["id"] == flight["id"]
    assert assert_status(supplier_api.quote(flight["id"], 5), 200)["available"] is False


@allure.story("Inventory")
def test_reserve_and_release_move_inventory(supplier_api, flight_factory) -> None:
    flight = flight_factory(seats=4)
    held = assert_status(supplier_api.reserve(flight["id"], 3, "TCSUP1"), 200)
    assert held["units_available"] == 1
    assert_error(supplier_api.reserve(flight["id"], 2, "TCSUP2"), 409, "SOLD_OUT")
    released = assert_status(supplier_api.release(flight["id"], 3, "TCSUP1"), 200)
    assert released["units_available"] == 4


@allure.story("Inventory")
def test_release_never_exceeds_capacity(supplier_api, flight_factory) -> None:
    flight = flight_factory(seats=2)
    assert assert_status(supplier_api.release(flight["id"], 5, "TCX"), 200)["units_available"] == 2


@allure.story("Inventory")
@pytest.mark.negative
@pytest.mark.parametrize("quantity", [0, 10, -1])
def test_quantity_bounds(supplier_api, flight: dict, quantity: int) -> None:
    assert_error(supplier_api.quote(flight["id"], quantity), 422, "VALIDATION_ERROR")


@allure.story("Inventory")
@pytest.mark.negative
@pytest.mark.parametrize("item_id", ["FL-NOPE", "HT-NOPE", "XX-1"])
def test_unknown_item_is_404(supplier_api, item_id: str) -> None:
    assert_error(supplier_api.quote(item_id), 404, "ITEM_NOT_FOUND")


@allure.story("Inventory")
@pytest.mark.negative
def test_api_key_is_required(config) -> None:
    outsider = SupplierClient(config.supplier_url, api_key="")
    assert_error(outsider.search_hotels("GOI"), 401, "UNAUTHORIZED")


@allure.story("Behaviour control")
def test_behaviour_rules_are_scoped_and_resettable(
    supplier_api, flight: dict, supplier_behaviour
) -> None:
    supplier_behaviour("price_changed", flight["id"])
    rules = assert_status(supplier_api.behaviour(), 200)["rules"]
    assert rules[flight["id"]]["mode"] == "price_changed"
    assert assert_status(supplier_api.quote(flight["id"]), 200)["unit_price"] == round(
        flight["price"] * 1.12, 2
    )
    assert_status(supplier_api.clear_behaviour(flight["id"]), 200)
    assert assert_status(supplier_api.quote(flight["id"]), 200)["unit_price"] == flight["price"]


@allure.story("Behaviour control")
def test_route_rule_affects_search_but_not_other_routes(
    supplier_api, flight_factory, supplier_behaviour
) -> None:
    broken, healthy = flight_factory(), flight_factory()
    supplier_behaviour("error_500", f"{broken['origin']}-{broken['destination']}")
    day = local_date(broken["depart_at"]).isoformat()
    assert (
        supplier_api.search_flights(broken["origin"], broken["destination"], day).status_code == 500
    )
    ok = supplier_api.search_flights(
        healthy["origin"], healthy["destination"], local_date(healthy["depart_at"]).isoformat()
    )
    assert ok.status_code == 200


@allure.story("Behaviour control")
@pytest.mark.negative
def test_unknown_mode_is_rejected(supplier_api) -> None:
    assert_error(supplier_api.set_behaviour("explode", "*"), 422, "VALIDATION_ERROR")
