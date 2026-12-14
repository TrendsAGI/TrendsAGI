import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import MagicMock

import pytest

from trendsagi import TrendsAGIClient, TrendsAGITools, exceptions


TRENDS_PAYLOAD = {
    "trends": [{"id": 7, "name": "AI chips", "volume": 1200, "category": "Technology"}],
    "total": 1,
}


def _tools(allow_writes=False):
    client = TrendsAGIClient(api_key="test-key", base_url="http://unused.invalid")
    client._request = MagicMock(return_value=TRENDS_PAYLOAD)
    return client, TrendsAGITools(client, allow_writes=allow_writes)


def test_read_only_by_default():
    _, tools = _tools()
    assert "add_to_watchlist" not in tools.names
    assert "update_recommendation" not in tools.names
    assert "list_trends" in tools.names

    _, writable = _tools(allow_writes=True)
    assert {"add_to_watchlist", "update_recommendation"} <= set(writable.names)


def test_wire_formats_share_one_contract():
    _, tools = _tools()
    openai = {t["function"]["name"]: t["function"]["parameters"] for t in tools.openai()}
    responses = {t["name"]: t["parameters"] for t in tools.openai_responses()}
    anthropic = {t["name"]: t["input_schema"] for t in tools.anthropic()}
    assert openai == responses == anthropic
    for schema in openai.values():
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is False


def test_list_trends_forwards_category_and_search_filters():
    client, tools = _tools()
    result = tools.call("list_trends", json.dumps({"category": "Technology", "search": "chips", "limit": 500}))

    assert result["result"]["trends"][0]["name"] == "AI chips"
    method, path = client._request.call_args.args
    params = client._request.call_args.kwargs["params"]
    assert (method, path) == ("GET", "/api/trends")
    assert params["category"] == "Technology"
    assert params["search"] == "chips"
    assert params["sort_by"] == "velocity"
    assert params["has_volume"] == "true"
    assert params["limit"] == 25  # clamped to the agent-safe maximum


def test_list_trends_forwards_region_and_deserializes_region_fields():
    client, tools = _tools()
    client._request.return_value = {
        "trends": [
            {
                "id": 9,
                "name": "Robotics Tokyo",
                "volume": 5400,
                "category": "Technology",
                "region": "Japan",
                "region_code": "JP",
                "regions": [{"code": "JP", "name": "Japan", "last_volume": 5400}],
            }
        ],
        "meta": {"total": 1, "limit": 10, "offset": 0, "region": "JP"},
    }
    result = tools.call("list_trends", {"region": "JP", "category": "Technology"})

    method, path = client._request.call_args.args
    params = client._request.call_args.kwargs["params"]
    assert (method, path) == ("GET", "/api/trends")
    assert params["region"] == "JP"
    assert params["has_volume"] == "true"
    trend = result["result"]["trends"][0]
    assert trend["region"] == "Japan"
    assert trend["region_code"] == "JP"
    assert trend["regions"][0]["code"] == "JP"
    assert result["result"]["meta"]["region"] == "JP"


def test_list_trend_regions_calls_active_regions_endpoint():
    client, tools = _tools()
    assert "list_trend_regions" in tools.names
    client._request.return_value = {
        "regions": [
            {"code": "US", "name": "United States", "trend_count": 42},
            {"code": "JP", "name": "Japan", "trend_count": 18},
        ],
        "meta": {"total_regions": 2, "has_volume": True},
    }

    result = tools.call("list_trend_regions", {"period": "24h", "category": "Technology"})

    client._request.assert_called_once_with(
        "GET",
        "/api/trends/regions",
        params={"period": "24h", "category": "Technology"},
    )
    assert [r["code"] for r in result["result"]["regions"]] == ["US", "JP"]
    assert result["result"]["meta"]["has_volume"] is True


def test_call_reports_errors_instead_of_raising():
    client, tools = _tools()
    assert "unknown tool" in tools.call("drop_tables")["error"]
    assert "missing required" in tools.call("get_trend", {})["error"]
    assert "unexpected arguments" in tools.call("get_trend", {"trend_id": 1, "sql": "x"})["error"]
    assert "not valid JSON" in tools.call("get_trend", "{nope")["error"]

    client._request.side_effect = exceptions.RateLimitError(429, "slow down")
    result = tools.call("list_trends", {})
    assert result["error"] == "rate_limited"
    assert "get_api_usage" in result["hint"]


def test_write_tool_is_unavailable_without_opt_in():
    client, tools = _tools()
    assert "unknown tool" in tools.call("add_to_watchlist", {"keyword": "x", "alert_condition_type": "volume_threshold"})["error"]
    client._request.assert_not_called()


class _FakeAPI(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - http.server naming
        if self.headers.get("X-API-Key") != "mcp-test-key":
            self.send_response(401)
            self.end_headers()
            return
        body = json.dumps(TRENDS_PAYLOAD).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.mark.skipif(sys.version_info < (3, 10), reason="the MCP extra needs Python 3.10+")
def test_mcp_server_end_to_end():
    mcp = pytest.importorskip("mcp")
    import anyio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    api = HTTPServer(("127.0.0.1", 0), _FakeAPI)
    threading.Thread(target=api.serve_forever, daemon=True).start()
    try:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "trendsagi.cli", "mcp", "--base-url", f"http://127.0.0.1:{api.server_port}"],
            env={**os.environ, "TRENDSAGI_API_KEY": "mcp-test-key"},
        )

        async def scenario():
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    listed = await session.list_tools()
                    names = {tool.name for tool in listed.tools}
                    assert "list_trends" in names and "add_to_watchlist" not in names
                    called = await session.call_tool("list_trends", {"category": "Technology"})
                    return json.loads(called.content[0].text)

        result = anyio.run(scenario)
        assert result["result"]["trends"][0]["name"] == "AI chips"
    finally:
        api.shutdown()


def test_find_capability_is_read_only_and_calls_the_api():
    client, tools = _tools()
    assert "find_capability" in tools.names
    client._request = MagicMock(return_value={"goal": "export trends", "matches": [{"capability": "Export data"}]})

    result = tools.call("find_capability", {"goal": "export trends"})

    client._request.assert_called_once_with("GET", "/api/agent/capabilities", params={"goal": "export trends"})
    assert result["result"]["matches"][0]["capability"] == "Export data"
    assert "error" in tools.call("find_capability", {})


def test_requests_identify_the_sdk():
    client = TrendsAGIClient(api_key="test-key", base_url="http://unused.invalid")
    assert client._session.headers["User-Agent"].startswith("trendsagi-python/")


def test_execute_sql_posts_the_query_with_a_result_budget():
    client, tools = _tools()
    client._request.return_value = {"columns": [{"name": "n", "type": "int8"}], "rows": [[3]], "row_count": 1, "truncated": False}
    result = tools.call("execute_sql", {"query": "SELECT count(*) AS n FROM trends", "max_rows": 5000})

    assert result["result"]["rows"] == [[3]]
    method, path = client._request.call_args.args
    body = client._request.call_args.kwargs["json"]
    assert (method, path) == ("POST", "/api/agent/sql")
    assert body["query"] == "SELECT count(*) AS n FROM trends"
    assert body["max_rows"] == 200  # clamped to the agent-safe maximum
    assert body["max_result_bytes"] < 20000  # stays inside the tool-result cap


def test_execute_sql_returns_the_servers_reason_to_the_model():
    client, tools = _tools()
    client._request.side_effect = exceptions.APIError(400, "Unknown table", body={
        "error": "unknown_table", "detail": "Unknown table \"users\".", "hint": "Call read_data_schema.", "position": 15,
    })
    result = tools.call("execute_sql", {"query": "SELECT * FROM users"})
    assert result == {"error": "unknown_table", "detail": "Unknown table \"users\".", "hint": "Call read_data_schema.", "position": 15}

    client._request.side_effect = exceptions.APIError(500, "boom", body={"detail": "boom"})
    assert tools.call("execute_sql", {"query": "SELECT 1"})["error"] == "APIError"


def test_read_data_schema_is_a_get():
    client, tools = _tools()
    client._request.return_value = {"tables": [{"name": "trends", "columns": []}]}
    assert tools.call("read_data_schema")["result"]["tables"][0]["name"] == "trends"
    assert client._request.call_args.args == ("GET", "/api/agent/schema")


def test_sql_tools_are_read_only_and_listed():
    _, tools = _tools()
    assert {"read_data_schema", "execute_sql"} <= set(tools.names)
    assert tools.names.index("execute_sql") < tools.names.index("find_capability")


def test_webmcp_format_shares_the_contract_and_marks_hints():
    _, tools = _tools()
    webmcp = {t["name"]: t for t in tools.webmcp()}
    assert {name: t["inputSchema"] for name, t in webmcp.items()} == {t["name"]: t["input_schema"] for t in tools.anthropic()}
    assert all(t["annotations"]["readOnlyHint"] for t in webmcp.values())
    # Results quoting social posts or generated insights are untrusted text;
    # the account's own settings are not.
    assert webmcp["list_trends"]["annotations"]["untrustedContentHint"] is True
    assert webmcp["execute_sql"]["annotations"]["untrustedContentHint"] is True
    assert webmcp["list_watchlist"]["annotations"]["untrustedContentHint"] is False
    json.dumps(tools.webmcp())  # served to the page as JSON
    assert webmcp["list_trends"]["title"] == "List trending topics"
    assert all(t.get("title") for t in webmcp.values()), "every WebMCP tool needs a title for the browser's UI"

    _, writable = _tools(allow_writes=True)
    read_only = {t["name"]: t["annotations"]["readOnlyHint"] for t in writable.webmcp()}
    assert read_only["add_to_watchlist"] is False
    assert read_only["update_recommendation"] is False


def test_ad_targeting_tools_are_read_only_and_call_the_api():
    client, tools = _tools()
    assert {"list_ad_platforms", "preview_ad_targeting", "list_targeting_proposals"} <= set(tools.names)

    client._request = MagicMock(return_value={"status": "ready", "changes": [], "stored": False})
    result = tools.call("preview_ad_targeting", {"trend_id": 41})
    client._request.assert_called_once_with("GET", "/api/targeting-proposals/draft", params={"trend_id": 41})
    assert result["result"]["stored"] is False

    client._request = MagicMock(return_value={"proposals": []})
    tools.call("list_targeting_proposals", {})
    client._request.assert_called_once_with("GET", "/api/targeting-proposals", params={"status": "pending"})
    client._request = MagicMock(return_value={"proposals": []})
    tools.call("list_targeting_proposals", {"status": "all"})
    client._request.assert_called_once_with("GET", "/api/targeting-proposals", params={})


def test_list_ad_platforms_returns_connection_state_only():
    client, tools = _tools()
    client._request = MagicMock(return_value={"providers": [
        {"platform": "google_ads", "display_name": "Google Ads", "configured": True, "is_connected": True,
         "selection": {"account_id": "123-456-7890", "campaign_name": "Secret Q4"}},
        {"platform": "meta_ads", "display_name": "Meta Ads", "configured": True, "is_connected": False},
    ]})
    result = tools.call("list_ad_platforms", {})
    assert result["result"]["connected"] == 1
    assert result["result"]["platforms"][0]["campaign_selected"] is True
    encoded = json.dumps(result)
    assert "123-456-7890" not in encoded and "Secret Q4" not in encoded


def test_ask_workspace_and_list_integrations_read_only_and_sanitized():
    client, ro_tools = _tools(allow_writes=False)
    assert {"ask_workspace", "list_integrations", "list_webhooks", "list_targeting_keywords",
            "get_notification_preferences", "list_watchlist_rules", "list_paid_media_alerts"} <= set(ro_tools.names)

    client._request = MagicMock(return_value={"answer": "Beauty up +42% in US", "filters_applied": {"region": "US"}})
    res = ro_tools.call("ask_workspace", {"question": "What is trending in US clothing?"})
    assert res["result"]["answer"] == "Beauty up +42% in US"
    assert client._request.call_args.args == ("POST", "/api/assistant/ask")
    assert client._request.call_args.kwargs["json"]["read_only"] is True
    assert client._request.call_args.kwargs["json"]["surface"] == "mcp"

    client._request = MagicMock(side_effect=[
        {"ad_platforms": True, "slack": True},
        {"providers": [{"platform": "meta_ads", "display_name": "Meta Ads", "configured": True, "is_connected": True, "selection": {"account_id": "act_secret"}}]},
        {"connected": True, "channel_name": "#alerts", "access_token": "xoxb-secret"},
        {"connected": True, "pixel_id": "px_123", "access_token": "EAAG-secret"},
    ])
    integ = ro_tools.call("list_integrations", {})
    encoded = json.dumps(integ)
    assert integ["result"]["ad_platforms"]["connected"] == 1
    assert integ["result"]["slack"]["channel_name"] == "#alerts"
    assert integ["result"]["meta_capi"]["pixel_id"] == "px_123"
    assert "act_secret" not in encoded and "xoxb-secret" not in encoded and "EAAG-secret" not in encoded


def test_tool_output_strips_credentials_except_one_time_webhook_secret():
    client, ro_tools = _tools(allow_writes=False)
    client._request = MagicMock(return_value=[{
        "id": 9,
        "url": "https://example.com/hook",
        "trigger_type": "trend_velocity",
        "signing_secret": "whsec_hidden",
        "access_token": "tok_hidden",
        "refresh_token": "ref_hidden",
        "password_hash": "ph_hidden",
        "key_hash": "kh_hidden",
        "client_secret": "cs_hidden",
        "full_key": "ltc_live_hidden",
    }])
    listed = ro_tools.call("list_webhooks", {})
    encoded_list = json.dumps(listed)
    for leaked in ("whsec_hidden", "tok_hidden", "ref_hidden", "ph_hidden", "kh_hidden", "cs_hidden", "ltc_live_hidden"):
        assert leaked not in encoded_list

    client, wr_tools = _tools(allow_writes=True)
    client._request = MagicMock(return_value={
        "id": 10,
        "url": "https://example.com/hook",
        "signing_secret": "whsec_once",
        "access_token": "tok_never",
        "client_secret": "cs_never",
    })
    created = wr_tools.call("create_webhook", {"url": "https://example.com/hook", "trigger_type": "trend_velocity"})
    assert created["result"]["signing_secret"] == "whsec_once"
    assert "access_token" not in created["result"]
    assert "client_secret" not in created["result"]


def test_agentic_write_tools_and_excluded_sensitive_actions():
    _, ro_tools = _tools(allow_writes=False)
    for write_name in (
        "get_integration_connect_url",
        "update_ad_platform_mode",
        "sync_ad_platform",
        "connect_meta_capi",
        "configure_slack_channel",
        "disconnect_slack",
        "create_webhook",
        "test_webhook",
        "delete_webhook",
        "add_targeting_keyword",
        "propose_keyword_targeting",
        "delete_from_watchlist",
        "toggle_watchlist_rule",
        "update_notification_preferences",
        "set_paid_media_targets",
        "acknowledge_paid_media_alert",
    ):
        assert write_name not in ro_tools.names

    client, wr_tools = _tools(allow_writes=True)
    for forbidden in (
        "approve_targeting_proposal",
        "create_api_key",
        "delete_api_key",
        "delete_account",
        "invite_organization_member",
    ):
        assert forbidden not in wr_tools.names

    client._request = MagicMock(return_value={"auth_url": "https://oauth.example.com/reddit"})
    res = wr_tools.call("get_integration_connect_url", {"provider": "reddit_ads"})
    assert res["result"]["auth_url"] == "https://oauth.example.com/reddit"
    assert client._request.call_args.args == ("GET", "/api/integrations/ads/reddit_ads/auth")

    # Unknown or removed providers are refused locally instead of calling a dead route.
    err = wr_tools.call("get_integration_connect_url", {"provider": "legacy_connector"})
    assert "error" in err

    client._request = MagicMock(return_value={"success": True})
    wr_tools.call("update_ad_platform_mode", {"platform": "reddit_ads", "auto_apply_mode": "ask", "trend_categories": ["Gaming"]})
    assert client._request.call_args.args == ("PUT", "/api/integrations/ads/reddit_ads/selection")
    assert client._request.call_args.kwargs["json"] == {"auto_apply_mode": "ask", "trend_categories": ["Gaming"]}

    client._request = MagicMock(return_value={"id": 4, "keyword": "streetwear"})
    wr_tools.call("add_targeting_keyword", {"keyword": "streetwear"})
    assert client._request.call_args.args == ("POST", "/api/targeting-keywords")
    assert client._request.call_args.kwargs["json"] == {"keyword": "streetwear"}

    client._request = MagicMock(return_value={"id": 7, "enabled": False})
    wr_tools.call("toggle_watchlist_rule", {"rule_id": 7, "enabled": False})
    assert client._request.call_args.args == ("PATCH", "/api/user/watchlist-rules/7")
    assert client._request.call_args.kwargs["json"] == {"enabled": False}

    client._request = MagicMock(return_value={"platform": "google_ads", "account_id": "123", "target_cpa": 24.5})
    wr_tools.call("set_paid_media_targets", {"platform": "google_ads", "account_id": "123", "target_cpa": 24.5})
    assert client._request.call_args.args == ("PUT", "/api/paid-media/targets")
    assert client._request.call_args.kwargs["json"] == {"platform": "google_ads", "account_id": "123", "target_cpa": 24.5}


def test_paid_media_reporting_clients_and_action_queue_tools():
    client, tools = _tools()
    expected = {
        "get_paid_media_overview", "list_paid_media_campaigns", "get_paid_media_campaign",
        "get_paid_media_guardrails", "get_paid_media_fatigue", "list_paid_media_retros",
        "get_paid_media_retro", "list_trend_spend", "get_paid_media_targets",
        "get_creative_matrix", "get_next_creative_test", "list_report_sources",
        "list_saved_reports", "get_saved_report", "list_clients",
        "list_agent_actions", "get_agent_action", "get_agent_settings",
    }
    assert expected <= set(tools.names)

    client._request = MagicMock(return_value={"auto_approve_actions": False, "approval_required": True})
    tools.call("get_agent_settings", {})
    assert client._request.call_args.args == ("GET", "/api/user/agent-settings")

    client._request = MagicMock(return_value={"auto_approve_actions": True, "approval_required": False})
    assert client.set_agent_auto_approve(True)["auto_approve_actions"] is True
    assert client._request.call_args.args == ("PUT", "/api/user/agent-settings")
    assert client._request.call_args.kwargs["json"] == {"auto_approve_actions": True}

    client._request = MagicMock(return_value={"agent_connect_callout_dismissed": True})
    client.dismiss_agent_connect_callout()
    assert client._request.call_args.args == ("POST", "/api/user/agent-connect-callout/dismiss")

    client._request = MagicMock(return_value={"campaigns": []})
    tools.call("list_paid_media_campaigns", {"from_date": "2026-11-01", "to_date": "2026-11-30", "platform": "meta_ads", "client_id": "7"})
    assert client._request.call_args.args == ("GET", "/api/paid-media/campaigns")
    assert client._request.call_args.kwargs["params"] == {"client_id": "7", "from": "2026-11-01", "to": "2026-11-30", "platform": "meta_ads"}

    client._request = MagicMock(return_value={"actions": []})
    tools.call("list_agent_actions", {"status": "pending", "limit": 5})
    assert client._request.call_args.args == ("GET", "/api/agent/actions")
    assert client._request.call_args.kwargs["params"] == {"limit": 5, "status": "pending"}

    client._request = MagicMock(return_value={"action": {"id": 3}})
    tools.call("get_agent_action", {"action_id": 3})
    assert client._request.call_args.args == ("GET", "/api/agent/actions/3")

    writable_client, writable = _tools(allow_writes=True)
    writable_client._request = MagicMock(return_value={"id": 11, "status": "pending", "approval_url": "https://app.trendsagi.com/agent-actions/11"})
    created = writable.call("create_agent_action", {"action_type": "watchlist.add", "params": {"keyword": "oat milk"}})
    assert created["result"]["status"] == "pending"
    assert writable_client._request.call_args.args == ("POST", "/api/agent/actions")
    assert writable_client._request.call_args.kwargs["json"] == {"action_type": "watchlist.add", "params": {"keyword": "oat milk"}}


def test_free_decision_tools_omit_credentials():
    client, tools = _tools()
    for mode in ("replay", "brief", "commerce", "outcomes"):
        tools.call("review_trend_decisions", {"mode": mode, "q": "public", "limit": 12})
        assert client._request.call_args.args == ("GET", "/api/public/decisions")
        kw = client._request.call_args.kwargs
        assert kw["headers"]["X-API-Key"] is None
        assert kw["params"]["mode"] == mode and kw["params"]["limit"] == 6
