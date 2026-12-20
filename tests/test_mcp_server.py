"""The server as an MCP host sees it, exercised over an in-memory transport."""
import asyncio
import json

from mcp.shared.memory import create_connected_server_and_client_session

import server

SEARCH_URL = "https://api.sandbox.ebay.com/buy/browse/v1/item_summary/search"


def call_tool(name: str, arguments: dict):
    async def _call():
        async with create_connected_server_and_client_session(server.mcp) as session:
            return await session.call_tool(name, arguments)

    return asyncio.run(_call())


def test_both_tools_are_registered(tool_schemas):
    assert list(tool_schemas) == ["search_ebay", "get_item_details"]


def test_search_result_is_returned_as_json_text(api, token, search_response):
    api.get(SEARCH_URL, json=search_response)

    result = call_tool("search_ebay", {"query": "thinkpad x1 carbon", "limit": 2})

    assert api.calls[1].request.url == f"{SEARCH_URL}?q=thinkpad+x1+carbon&limit=2"
    assert result.isError is False
    assert json.loads(result.content[0].text) == {
        "environment": "sandbox",
        "marketplace": "EBAY_GB",
        "query": "thinkpad x1 carbon",
        "total": 137,
        "returned": 2,
        "next_offset": 2,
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
                "buying_options": ["FIXED_PRICE", "BEST_OFFER"],
                "current_bid": None,
                "bid_count": None,
                "end_date": None,
                "shipping_cost": "0.00",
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
                "buying_options": ["AUCTION"],
                "current_bid": "62.00",
                "bid_count": 7,
                "end_date": "2026-12-23T19:30:00.000Z",
                "shipping_cost": "8.95",
                "seller_username": "attic_clearout_leeds",
                "seller_feedback_pct": "100.0",
                "seller_feedback_score": 212,
                "item_location": "GB",
                "url": "https://www.sandbox.ebay.co.uk/itm/110551995678",
                "image": None,
            },
        ],
    }


def test_api_failure_is_reported_as_a_tool_error(api, token):
    api.get(SEARCH_URL, status=400, body="Invalid filter")

    result = call_tool("search_ebay", {"query": "thinkpad", "filter_expr": "bogus"})

    assert result.isError is True
    assert result.content[0].text == (
        "Error executing tool search_ebay: Search failed (400): Invalid filter"
    )
