from unittest.mock import MagicMock

import pytest

from trendsagi import TrendsAGIClient, TrendsAGITools, exceptions


def _client():
    client = TrendsAGIClient(api_key="test-key", base_url="http://unused.invalid")
    client._request = MagicMock()
    return client


def test_dossier_and_social_evidence_reads_return_none_on_404():
    client = _client()
    client._request.side_effect = exceptions.NotFoundError(404, "not found")
    assert client.get_trend_dossier(7) is None
    assert client.get_social_evidence(7) is None


def test_deep_dive_and_social_evidence_bodies():
    client = _client()
    client._request.return_value = {"trend_id": 7, "status": "complete"}

    client.enrich_trend(7, modules=["search_demand"], region="UK")
    method, path = client._request.call_args.args
    assert (method, path) == ("POST", "/api/trends/7/enrich")
    assert client._request.call_args.kwargs["json"] == {
        "modules": ["search_demand"],
        "region": "UK",
        "force": False,
    }

    client.run_social_evidence(7, modules=["posts"], force=True, request_id="req-1")
    method, path = client._request.call_args.args
    assert (method, path) == ("POST", "/api/trends/7/social-evidence")
    assert client._request.call_args.kwargs["json"] == {
        "modules": ["posts"],
        "region": "US",
        "force": True,
        "request_id": "req-1",
    }


def test_new_reads_use_the_documented_paths():
    client = _client()
    client._request.return_value = {
        "trend_id": 7,
        "status": "complete",
        "discoveries": [],
        "series": [],
        "related": [],
        "creators": [],
        "brands": [],
        "citations": [],
        "answer": "",
    }

    client.get_trend_discoveries(limit=500)
    assert client._request.call_args.kwargs["params"] == {"limit": 200}

    client.get_search_demand(7, geo="UK")
    assert client._request.call_args.args == ("GET", "/api/trends/7/search-demand")
    assert client._request.call_args.kwargs["params"] == {"geo": "UK"}

    client.get_brand_momentum(7, window="30d")
    assert client._request.call_args.args == ("GET", "/api/trends/7/brand-momentum")
    assert client._request.call_args.kwargs["params"] == {"window": "30d"}

    client.get_trend_creators(7)
    assert client._request.call_args.args == ("GET", "/api/trends/7/creators")

    client.ask_trend(7, "What should we do next?")
    assert client._request.call_args.args == ("POST", "/api/trends/7/ask")
    assert client._request.call_args.kwargs["json"] == {"question": "What should we do next?"}

    client.get_social_evidence_credits()
    assert client._request.call_args.args == ("GET", "/api/user/social-evidence-credits")


def test_agent_tools_gate_credit_spending():
    client = _client()
    read_only = TrendsAGITools(client)
    assert "get_trend_dossier" in read_only.names
    assert "get_social_evidence" in read_only.names
    assert "get_social_evidence_credits" in read_only.names
    assert "enrich_trend" not in read_only.names
    assert "run_social_evidence" not in read_only.names
    assert "create_social_evidence_checkout" not in read_only.names

    writable = TrendsAGITools(client, allow_writes=True)
    assert {"enrich_trend", "run_social_evidence", "create_social_evidence_checkout"} <= set(writable.names)
    annotations = {tool["name"]: tool["annotations"] for tool in writable.webmcp()}
    assert annotations["get_trend_dossier"]["readOnlyHint"] is True
    assert annotations["run_social_evidence"]["readOnlyHint"] is False


def test_ask_trend_rejects_an_empty_question():
    client = _client()
    with pytest.raises(ValueError):
        client.ask_trend(7, "  ")


def test_products_and_meta_trends_client_methods():
    client = _client()
    client._request.return_value = {"products": [], "total": 0}

    client.list_products(q="serum", geo="us", product_type="physical", lifecycle="breakout", sort="views", limit=15)
    assert client._request.call_args.args == ("GET", "/api/products")
    assert client._request.call_args.kwargs["params"] == {
        "q": "serum",
        "geo": "US",
        "product_type": "physical",
        "lifecycle": "breakout",
        "sort": "views",
        "limit": 15,
        "offset": 0,
    }

    client.get_product(42)
    assert client._request.call_args.args == ("GET", "/api/products/42")

    client.check_product_search_volume(42, geo="gb")
    assert client._request.call_args.args == ("POST", "/api/products/42/search-volume")
    assert client._request.call_args.kwargs["json"] == {"geo": "GB"}

    client.deep_dive_product(42, geo="us")
    assert client._request.call_args.args == ("POST", "/api/products/42/deep-dive")
    assert client._request.call_args.kwargs["json"] == {"geo": "US"}

    client.list_meta_trends(q="clean", commercial_only=True, limit=12)
    assert client._request.call_args.args == ("GET", "/api/meta-trends")
    assert client._request.call_args.kwargs["params"] == {
        "q": "clean",
        "commercial_only": "true",
        "limit": 12,
        "offset": 0,
    }

    client.deep_dive_meta_trend("Clean beauty", meta_trend_id=9, geo="uk")
    assert client._request.call_args.args == ("POST", "/api/meta-trends/deep-dive")
    assert client._request.call_args.kwargs["json"] == {"label": "Clean beauty", "geo": "UK", "id": 9}

    client.get_deep_dive_credits()
    assert client._request.call_args.args == ("GET", "/api/user/credits")


def test_products_and_meta_trends_validation_and_tool_gating():
    client = _client()
    with pytest.raises(ValueError):
        client.get_product(0)
    with pytest.raises(ValueError):
        client.deep_dive_product(-1)
    with pytest.raises(ValueError):
        client.deep_dive_meta_trend("   ")

    read_only = TrendsAGITools(client)
    assert {"list_trending_products", "get_product", "list_meta_trends", "get_deep_dive_credits"} <= set(read_only.names)
    assert "check_product_search_volume" not in read_only.names
    assert "deep_dive_product" not in read_only.names
    assert "deep_dive_meta_trend" not in read_only.names

    writable = TrendsAGITools(client, allow_writes=True)
    assert {"check_product_search_volume", "deep_dive_product", "deep_dive_meta_trend"} <= set(writable.names)
    annotations = {tool["name"]: tool["annotations"] for tool in writable.webmcp()}
    assert annotations["list_trending_products"]["readOnlyHint"] is True
    assert annotations["get_product"]["readOnlyHint"] is True
    assert annotations["list_meta_trends"]["readOnlyHint"] is True
    assert annotations["get_deep_dive_credits"]["readOnlyHint"] is True
    assert annotations["deep_dive_product"]["readOnlyHint"] is False
    assert annotations["deep_dive_meta_trend"]["readOnlyHint"] is False
