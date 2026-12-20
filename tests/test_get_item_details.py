"""get_item_details tool: argument forwarding and response shaping."""
from unittest.mock import Mock

import pytest

import server


@pytest.fixture
def get_item(monkeypatch, item_response):
    """Stand-in for the client call, returning the sample item payload."""
    stub = Mock(return_value=item_response)
    monkeypatch.setattr(server, "get_item", stub)
    return stub


def test_item_is_flattened(get_item):
    assert server.get_item_details("v1|110551991234|0") == {
        "environment": "sandbox",
        "marketplace": "EBAY_GB",
        "item_id": "v1|110551991234|0",
        "legacy_item_id": "110551991234",
        "title": (
            'Lenovo ThinkPad X1 Carbon Gen 9 14" i7-1165G7 16GB RAM '
            "512GB SSD Win 11 Pro"
        ),
        "subtitle": "Grade A refurbished - 12 month warranty",
        "short_description": (
            "Lenovo ThinkPad X1 Carbon Gen 9. Intel Core i7-1165G7, 16GB RAM, "
            "512GB SSD, 14 inch display, Windows 11 Pro."
        ),
        "description": (
            "ThinkPad X1 Carbon Gen 9\n"
            "Grade A refurbished & fully tested.\n"
            "12 month warranty.\n"
            "Intel Core i7-1165G7\n"
            "16GB RAM / 512GB SSD"
        ),
        "description_truncated": False,
        "price": "449.99",
        "currency": "GBP",
        "condition": "Used",
        "condition_id": "3000",
        "brand": "Lenovo",
        "mpn": "20XW005JUK",
        "category_path": (
            "Computers/Tablets & Networking|Laptops & Netbooks|PC Laptops & Netbooks"
        ),
        "buying_options": ["FIXED_PRICE", "BEST_OFFER"],
        "estimated_availabilities": [
            {
                "deliveryOptions": ["SHIP_TO_HOME"],
                "estimatedAvailabilityStatus": "IN_STOCK",
                "estimatedAvailableQuantity": 4,
                "estimatedSoldQuantity": 11,
                "estimatedRemainingQuantity": 4,
            }
        ],
        "aspects": {
            "Brand": "Lenovo",
            "Processor": "Intel Core i7 11th Gen.",
            "RAM Size": "16 GB",
            "SSD Capacity": "512 GB",
        },
        "images": [
            "https://i.ebayimg.com/images/g/x1c9AAOSw/s-l1600.jpg",
            "https://i.ebayimg.com/images/g/x1c9BBOSw/s-l1600.jpg",
            "https://i.ebayimg.com/images/g/x1c9CCOSw/s-l1600.jpg",
        ],
        "seller": {
            "username": "refurb_laptops_uk",
            "feedback_pct": "99.4",
            "feedback_score": 15234,
        },
        "item_location": {
            "country": "GB",
            "city": "Manchester",
            "postal_code": "M1***",
        },
        "shipping_options": [
            {
                "type": "Economy Delivery",
                "cost": "0.00",
                "currency": "GBP",
                "min_estimated_delivery": "2026-12-22T00:00:00.000Z",
                "max_estimated_delivery": "2026-12-24T00:00:00.000Z",
            },
            {
                "type": "Expedited Delivery",
                "cost": "9.99",
                "currency": "GBP",
                "min_estimated_delivery": "2026-12-21T00:00:00.000Z",
                "max_estimated_delivery": "2026-12-21T00:00:00.000Z",
            },
        ],
        "return_terms": {
            "returns_accepted": True,
            "return_period": 30,
            "refund_method": "MONEY_BACK",
            "return_shipping_cost_payer": "SELLER",
        },
        "url": "https://www.sandbox.ebay.co.uk/itm/110551991234",
    }


def test_absent_fields_are_left_empty(get_item):
    # A COMPACT response carries only a handful of the fields read here.
    get_item.return_value = {"itemId": "v1|110551991234|0"}

    assert server.get_item_details("v1|110551991234|0", fieldgroups="COMPACT") == {
        "environment": "sandbox",
        "marketplace": "EBAY_GB",
        "item_id": "v1|110551991234|0",
        "legacy_item_id": None,
        "title": None,
        "subtitle": None,
        "short_description": None,
        "description": None,
        "description_truncated": False,
        "price": None,
        "currency": None,
        "condition": None,
        "condition_id": None,
        "brand": None,
        "mpn": None,
        "category_path": None,
        "buying_options": None,
        "estimated_availabilities": None,
        "aspects": {},
        "images": [],
        "seller": {"username": None, "feedback_pct": None, "feedback_score": None},
        "item_location": {"country": None, "city": None, "postal_code": None},
        "shipping_options": [],
        "return_terms": {
            "returns_accepted": None,
            "return_period": None,
            "refund_method": None,
            "return_shipping_cost_payer": None,
        },
        "url": None,
    }


def test_incomplete_nested_entries_are_tolerated(get_item):
    get_item.return_value = {
        "additionalImages": [
            {"imageUrl": "https://i.ebayimg.com/images/g/x1c9BBOSw/s-l1600.jpg"},
            {"width": 1600, "height": 1200},
        ],
        "localizedAspects": [
            {"name": "Colour", "value": "Black"},
            {"name": "Model"},
            {"value": "Unnamed"},
        ],
        "shippingOptions": [{"type": "Collection in Person"}],
    }

    result = server.get_item_details("v1|110551991234|0")

    assert result["images"] == ["https://i.ebayimg.com/images/g/x1c9BBOSw/s-l1600.jpg"]
    assert result["aspects"] == {"Colour": "Black"}
    assert result["shipping_options"] == [
        {
            "type": "Collection in Person",
            "cost": None,
            "currency": None,
            "min_estimated_delivery": None,
            "max_estimated_delivery": None,
        }
    ]


def test_description_is_cut_to_the_requested_length(get_item):
    result = server.get_item_details("v1|110551991234|0", max_description_chars=24)

    assert result["description"] == "ThinkPad X1 Carbon Gen 9"
    assert result["description_truncated"] is True


@pytest.mark.parametrize(
    "length, truncated",
    [(1999, False), (2000, False), (2001, True)],
)
def test_description_defaults_to_2000_characters(get_item, length, truncated):
    get_item.return_value = {"description": f"<p>{'a' * length}</p>"}

    result = server.get_item_details("v1|110551991234|0")

    assert result["description"] == "a" * min(length, 2000)
    assert result["description_truncated"] is truncated


@pytest.mark.parametrize("max_chars", [0, -1])
def test_description_can_be_left_out(get_item, max_chars):
    result = server.get_item_details(
        "v1|110551991234|0", max_description_chars=max_chars
    )

    assert result["description"] == ""
    assert result["description_truncated"] is True


def test_empty_description_is_not_reported_as_truncated(get_item):
    get_item.return_value = {"description": "<div><br></div>"}

    result = server.get_item_details("v1|110551991234|0", max_description_chars=0)

    assert result["description"] == ""
    assert result["description_truncated"] is False


def test_defaults_are_forwarded_to_the_client(get_item):
    server.get_item_details("v1|110551991234|0")

    get_item.assert_called_once_with(item_id="v1|110551991234|0", fieldgroups=None)


def test_fieldgroups_are_forwarded_to_the_client(get_item):
    server.get_item_details("v1|110551991234|0", fieldgroups="PRODUCT")

    get_item.assert_called_once_with(item_id="v1|110551991234|0", fieldgroups="PRODUCT")


def test_input_schema(tool_schemas):
    schema = tool_schemas["get_item_details"]

    assert list(schema["properties"]) == [
        "item_id",
        "fieldgroups",
        "max_description_chars",
    ]
    assert schema["required"] == ["item_id"]
    assert schema["properties"]["max_description_chars"]["default"] == 2000
