"""ebay_client: OAuth token handling, request construction and error reporting."""
import runpy
import sys
from types import SimpleNamespace
from urllib.parse import parse_qsl, urlsplit

import pytest

import ebay_client

TOKEN_URL = "https://api.sandbox.ebay.com/identity/v1/oauth2/token"
SEARCH_URL = "https://api.sandbox.ebay.com/buy/browse/v1/item_summary/search"
ITEM_URL = "https://api.sandbox.ebay.com/buy/browse/v1/item"
CLIENT_PATH = ebay_client.__file__


def query_of(request) -> dict:
    return dict(parse_qsl(urlsplit(request.url).query))


# --- OAuth token -----------------------------------------------------------


def test_token_is_requested_with_client_credentials_grant(api, token):
    api.get(SEARCH_URL, json={"total": 0})

    ebay_client.search_items("thinkpad")

    request = api.calls[0].request
    assert request.method == "POST"
    assert request.url == TOKEN_URL
    assert (
        request.headers["Authorization"]
        == "Basic dGVzdC1jbGllbnQtaWQ6dGVzdC1jbGllbnQtc2VjcmV0"
    )
    assert request.headers["Content-Type"] == "application/x-www-form-urlencoded"
    assert request.body == (
        "grant_type=client_credentials"
        "&scope=https%3A%2F%2Fapi.ebay.com%2Foauth%2Fapi_scope"
    )


def test_token_is_reused_across_calls(api, token):
    api.get(SEARCH_URL, json={"total": 0})

    ebay_client.search_items("thinkpad")
    ebay_client.search_items("thinkpad")

    assert [call.request.method for call in api.calls] == ["POST", "GET", "GET"]


def test_token_is_refreshed_60s_before_expiry(api, monkeypatch):
    api.post(TOKEN_URL, json={"access_token": "first", "expires_in": 7200})
    api.post(TOKEN_URL, json={"access_token": "second", "expires_in": 7200})
    api.get(SEARCH_URL, json={"total": 0})
    now = [1000.0]
    monkeypatch.setattr(ebay_client, "time", SimpleNamespace(time=lambda: now[0]))

    ebay_client.search_items("thinkpad")
    now[0] = 8139.0
    ebay_client.search_items("thinkpad")
    now[0] = 8140.0
    ebay_client.search_items("thinkpad")

    searches = [call.request for call in api.calls if call.request.method == "GET"]
    assert [request.headers["Authorization"] for request in searches] == [
        "Bearer first",
        "Bearer first",
        "Bearer second",
    ]


@pytest.mark.parametrize("setting", ["CLIENT_ID", "CLIENT_SECRET"])
def test_missing_credentials_fail_before_any_request(api, monkeypatch, setting):
    monkeypatch.setattr(ebay_client, setting, "")

    with pytest.raises(RuntimeError) as excinfo:
        ebay_client.search_items("thinkpad")

    assert str(excinfo.value) == (
        "EBAY_CLIENT_ID and EBAY_CLIENT_SECRET must be set in .env"
    )
    assert len(api.calls) == 0


def test_token_failure_reports_status_and_truncated_body(api):
    api.post(TOKEN_URL, status=401, body="e" * 400)

    with pytest.raises(RuntimeError) as excinfo:
        ebay_client.search_items("thinkpad")

    assert str(excinfo.value) == f"Token request failed (401): {'e' * 300}"


# --- search_items ----------------------------------------------------------


def test_search_sends_query_marketplace_and_bearer_token(api, token, search_response):
    api.get(SEARCH_URL, json=search_response)

    result = ebay_client.search_items("thinkpad x1 carbon")

    request = api.calls[1].request
    assert request.url == f"{SEARCH_URL}?q=thinkpad+x1+carbon&limit=10"
    assert request.headers["Authorization"] == "Bearer test-token"
    assert request.headers["X-EBAY-C-MARKETPLACE-ID"] == "EBAY_GB"
    assert result == search_response


def test_search_passes_filter_and_sort(api, token):
    api.get(SEARCH_URL, json={"total": 0})

    ebay_client.search_items(
        "thinkpad",
        limit=25,
        filter_expr="price:[100..500],priceCurrency:GBP",
        sort="-price",
    )

    assert query_of(api.calls[1].request) == {
        "q": "thinkpad",
        "limit": "25",
        "filter": "price:[100..500],priceCurrency:GBP",
        "sort": "-price",
    }


@pytest.mark.parametrize("limit, offset", [(1, 1), (20, 40)])
def test_search_passes_offset(api, token, limit, offset):
    api.get(SEARCH_URL, json={"total": 0})

    ebay_client.search_items("thinkpad", limit=limit, offset=offset)

    assert api.calls[1].request.url == (
        f"{SEARCH_URL}?q=thinkpad&limit={limit}&offset={offset}"
    )


@pytest.mark.parametrize("offset", [0, -20])
def test_search_omits_offset_on_the_first_page(api, token, offset):
    api.get(SEARCH_URL, json={"total": 0})

    ebay_client.search_items("thinkpad", offset=offset)

    assert api.calls[1].request.url == f"{SEARCH_URL}?q=thinkpad&limit=10"


@pytest.mark.parametrize(
    "requested, sent",
    [(-5, "1"), (0, "1"), (1, "1"), (200, "200"), (201, "200")],
)
def test_search_clamps_limit_to_the_api_range(api, token, requested, sent):
    api.get(SEARCH_URL, json={"total": 0})

    ebay_client.search_items("thinkpad", limit=requested)

    assert query_of(api.calls[1].request)["limit"] == sent


def test_search_failure_reports_status_and_truncated_body(api, token):
    api.get(SEARCH_URL, status=400, body="e" * 600)

    with pytest.raises(RuntimeError) as excinfo:
        ebay_client.search_items("thinkpad")

    assert str(excinfo.value) == f"Search failed (400): {'e' * 500}"


# --- get_item --------------------------------------------------------------


def test_get_item_percent_encodes_the_item_id(api, token, item_response):
    api.get(f"{ITEM_URL}/v1%7C110551991234%7C0", json=item_response)

    result = ebay_client.get_item("v1|110551991234|0")

    request = api.calls[1].request
    assert request.url == f"{ITEM_URL}/v1%7C110551991234%7C0"
    assert request.headers["Authorization"] == "Bearer test-token"
    assert request.headers["X-EBAY-C-MARKETPLACE-ID"] == "EBAY_GB"
    assert result == item_response


def test_get_item_keeps_reserved_characters_inside_the_id_segment(api, token):
    api.get(f"{ITEM_URL}/..%2Fitem_summary%2Fsearch%3Fq%3Dx%23y", json={})

    ebay_client.get_item("../item_summary/search?q=x#y")

    assert api.calls[1].request.url == (
        f"{ITEM_URL}/..%2Fitem_summary%2Fsearch%3Fq%3Dx%23y"
    )


def test_get_item_passes_fieldgroups(api, token):
    api.get(f"{ITEM_URL}/v1%7C110551991234%7C0", json={})

    ebay_client.get_item("v1|110551991234|0", fieldgroups="COMPACT")

    assert api.calls[1].request.url == (
        f"{ITEM_URL}/v1%7C110551991234%7C0?fieldgroups=COMPACT"
    )


def test_get_item_failure_reports_status_and_truncated_body(api, token):
    api.get(f"{ITEM_URL}/v1%7C110551991234%7C0", status=404, body="e" * 600)

    with pytest.raises(RuntimeError) as excinfo:
        ebay_client.get_item("v1|110551991234|0")

    assert str(excinfo.value) == f"getItem failed (404): {'e' * 500}"


# --- environment selection -------------------------------------------------


def test_defaults_to_sandbox_and_the_uk_marketplace(reload_client):
    client = reload_client(EBAY_ENV=None, EBAY_MARKETPLACE=None)

    assert client.ENV == "sandbox"
    assert client.MARKETPLACE == "EBAY_GB"
    assert client.TOKEN_URL == "https://api.sandbox.ebay.com/identity/v1/oauth2/token"


@pytest.mark.parametrize("value", ["production", "PRODUCTION"])
def test_production_environment_targets_the_live_api(reload_client, value):
    client = reload_client(EBAY_ENV=value)

    assert client.ENV == "production"
    assert client.TOKEN_URL == "https://api.ebay.com/identity/v1/oauth2/token"
    assert client.SEARCH_URL == "https://api.ebay.com/buy/browse/v1/item_summary/search"
    assert client.ITEM_URL == "https://api.ebay.com/buy/browse/v1/item"


def test_unrecognised_environment_falls_back_to_sandbox(reload_client):
    client = reload_client(EBAY_ENV="staging")

    assert client.SEARCH_URL == (
        "https://api.sandbox.ebay.com/buy/browse/v1/item_summary/search"
    )


def test_configured_marketplace_is_sent_with_requests(reload_client, api, token):
    client = reload_client(EBAY_MARKETPLACE="EBAY_DE")
    api.get(SEARCH_URL, json={"total": 0})

    client.search_items("thinkpad")

    assert api.calls[1].request.headers["X-EBAY-C-MARKETPLACE-ID"] == "EBAY_DE"


# --- command line ----------------------------------------------------------


def test_cli_search_prints_the_first_three_results(
    api, token, search_response, monkeypatch, capsys
):
    api.get(SEARCH_URL, json=search_response)
    monkeypatch.setattr(sys, "argv", ["ebay_client.py", "thinkpad x1 carbon"])

    runpy.run_path(CLIENT_PATH, run_name="__main__")

    assert api.calls[1].request.url == f"{SEARCH_URL}?q=thinkpad+x1+carbon&limit=3"
    assert capsys.readouterr().out == (
        "[env: sandbox, marketplace: EBAY_GB]\n"
        "Searching: thinkpad x1 carbon\n"
        "\n"
        "Total: 137\n"
        "Returned: 2\n"
        "\n"
        '- Lenovo ThinkPad X1 Carbon Gen 9 14" i7-1165G7 16GB RAM 512GB SSD Win 11 Pro\n'
        "  itemId: v1|110551991234|0\n"
        "  449.99 GBP\n"
        "  https://www.sandbox.ebay.co.uk/itm/110551991234\n"
        "\n"
        "- ThinkPad X1 Carbon 6th Gen - spares or repairs, no charger\n"
        "  itemId: v1|110551995678|0\n"
        "  62.00 GBP\n"
        "  https://www.sandbox.ebay.co.uk/itm/110551995678\n"
        "\n"
    )


def test_cli_item_prints_a_summary(api, token, item_response, monkeypatch, capsys):
    api.get(f"{ITEM_URL}/v1%7C110551991234%7C0", json=item_response)
    monkeypatch.setattr(sys, "argv", ["ebay_client.py", "item", "v1|110551991234|0"])

    runpy.run_path(CLIENT_PATH, run_name="__main__")

    assert capsys.readouterr().out == (
        "[env: sandbox, marketplace: EBAY_GB]\n"
        "Fetching item: v1|110551991234|0\n"
        "\n"
        'Title: Lenovo ThinkPad X1 Carbon Gen 9 14" i7-1165G7 16GB RAM 512GB SSD Win 11 Pro\n'
        "Price: 449.99 GBP\n"
        "Condition: Used\n"
        "Seller: refurb_laptops_uk (99.4%, 15234 feedback)\n"
        "Web URL: https://www.sandbox.ebay.co.uk/itm/110551991234\n"
    )
