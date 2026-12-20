"""Shared fixtures. The suite runs offline: every HTTP call is served by `responses`."""
import asyncio
import importlib
import json
import os
from pathlib import Path

# ebay_client reads its settings at import time, and load_dotenv does not
# override variables that are already set. Pinning them before the import
# keeps the suite independent of any developer .env file.
os.environ.update(
    EBAY_CLIENT_ID="test-client-id",
    EBAY_CLIENT_SECRET="test-client-secret",
    EBAY_MARKETPLACE="EBAY_GB",
    EBAY_ENV="sandbox",
)

import pytest
import responses

import ebay_client
import server

DATA_DIR = Path(__file__).parent / "data"
TOKEN_URL = "https://api.sandbox.ebay.com/identity/v1/oauth2/token"


def _load(name: str) -> dict:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _empty_token_cache():
    ebay_client._token_cache.update(value=None, expires_at=0.0)


@pytest.fixture
def api():
    """Mocked eBay API. Unregistered requests fail, as do registered ones never made."""
    with responses.RequestsMock() as mock:
        yield mock


@pytest.fixture
def token(api):
    api.post(TOKEN_URL, json={"access_token": "test-token", "expires_in": 7200})


@pytest.fixture
def search_response() -> dict:
    """Two listings modelled on the Browse API schema: one fixed price, one auction."""
    return _load("search_response.json")


@pytest.fixture
def item_response() -> dict:
    return _load("item_response.json")


@pytest.fixture(scope="session")
def tool_schemas() -> dict:
    """Input schema advertised to MCP hosts, keyed by tool name."""
    tools = asyncio.run(server.mcp.list_tools())
    return {tool.name: tool.inputSchema for tool in tools}


@pytest.fixture
def reload_client(monkeypatch):
    """Re-import ebay_client under a modified environment and restore it afterwards."""
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)

    def _reload(**env):
        for name, value in env.items():
            if value is None:
                monkeypatch.delenv(name, raising=False)
            else:
                monkeypatch.setenv(name, value)
        return importlib.reload(ebay_client)

    yield _reload
    monkeypatch.undo()
    importlib.reload(ebay_client)
