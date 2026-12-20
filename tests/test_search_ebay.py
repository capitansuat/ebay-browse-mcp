"""search_ebay tool: argument forwarding and response shaping."""
from unittest.mock import Mock

import pytest

import server


@pytest.fixture
def search_items(monkeypatch, search_response):
    """Stand-in for the client call, returning the sample search payload."""
    stub = Mock(return_value=search_response)
    monkeypatch.setattr(server, "search_items", stub)
    return stub


def test_listings_are_flattened(search_items):
    assert server.search_ebay("thinkpad x1 carbon") == {
        "environment": "sandbox",
        "marketplace": "EBAY_GB",
        "query": "thinkpad x1 carbon",
        "total": 137,
        "returned": 2,
        "items": [
            {
                "item_id": "v1|110551991234|0",
                "title": (
                    'Lenovo ThinkPad X1 Carbon Gen 9 14" i7-1165G7 16GB RAM '
                    "512GB SSD Win 11 Pro"
                ),
                "price": "449.99",
                "currency": "GBP",
                "condition": "Used",
                "seller_username": "refurb_laptops_uk",
                "seller_feedback_pct": "99.4",
                "seller_feedback_score": 15234,
                "item_location": "GB",
                "url": "https://www.sandbox.ebay.co.uk/itm/110551991234",
                "image": "https://i.ebayimg.com/images/g/x1c9AAOSw/s-l225.jpg",
            },
            {
                "item_id": "v1|110551995678|0",
                "title": "ThinkPad X1 Carbon 6th Gen - spares or repairs, no charger",
                "price": "62.00",
                "currency": "GBP",
                "condition": "For parts or not working",
                "seller_username": "attic_clearout_leeds",
                "seller_feedback_pct": "100.0",
                "seller_feedback_score": 212,
                "item_location": "GB",
                "url": "https://www.sandbox.ebay.co.uk/itm/110551995678",
                "image": None,
            },
        ],
    }


@pytest.mark.parametrize(
    "listing",
    [
        {"itemId": "v1|110551990000|0"},
        {
            "itemId": "v1|110551990000|0",
            "price": None,
            "seller": None,
            "itemLocation": None,
            "image": None,
        },
    ],
    ids=["absent", "null"],
)
def test_missing_listing_fields_become_none(search_items, listing):
    search_items.return_value = {"total": 1, "itemSummaries": [listing]}

    assert server.search_ebay("thinkpad")["items"] == [
        {
            "item_id": "v1|110551990000|0",
            "title": None,
            "price": None,
            "currency": None,
            "condition": None,
            "seller_username": None,
            "seller_feedback_pct": None,
            "seller_feedback_score": None,
            "item_location": None,
            "url": None,
            "image": None,
        }
    ]


def test_no_matches_returns_an_empty_list(search_items):
    # eBay omits itemSummaries entirely when nothing matches.
    search_items.return_value = {"total": 0, "limit": 10, "offset": 0}

    assert server.search_ebay("no such listing") == {
        "environment": "sandbox",
        "marketplace": "EBAY_GB",
        "query": "no such listing",
        "total": 0,
        "returned": 0,
        "items": [],
    }


def test_defaults_are_forwarded_to_the_client(search_items):
    server.search_ebay("thinkpad")

    search_items.assert_called_once_with(
        query="thinkpad", limit=10, filter_expr=None, sort=None
    )


def test_arguments_are_forwarded_to_the_client(search_items):
    server.search_ebay(
        "thinkpad", limit=50, filter_expr="conditions:{NEW}", sort="newlyListed"
    )

    search_items.assert_called_once_with(
        query="thinkpad", limit=50, filter_expr="conditions:{NEW}", sort="newlyListed"
    )


def test_input_schema(tool_schemas):
    schema = tool_schemas["search_ebay"]

    assert list(schema["properties"]) == ["query", "limit", "filter_expr", "sort"]
    assert schema["required"] == ["query"]
    assert schema["properties"]["limit"]["default"] == 10
