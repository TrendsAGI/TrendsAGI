"""Tool definitions that let AI agents use TrendsAGI.

One registry, several wire formats. The same tool names, descriptions, and
JSON schemas are exported for OpenAI function calling, Anthropic tool use,
LangChain, WebMCP (browser agents), and the bundled MCP server
(``trendsagi mcp``), so an agent built on any of them sees an identical
surface and :meth:`TrendsAGITools.call` executes the request.

Read-only by default. Tools that change account state (adding a watchlist
topic, moving a recommendation through its workflow) are only exposed when
``allow_writes=True`` is passed explicitly.

Example::

    from openai import OpenAI
    from trendsagi import TrendsAGIClient
    from trendsagi.agent_tools import TrendsAGITools

    tools = TrendsAGITools(TrendsAGIClient(api_key="..."))
    response = OpenAI().chat.completions.create(
        model="gpt-5-mini",
        messages=[{"role": "user", "content": "What is trending in Technology?"}],
        tools=tools.openai(),
    )
    for call in response.choices[0].message.tool_calls or []:
        result = tools.call(call.function.name, call.function.arguments)
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Union

from . import exceptions
from .client import TrendsAGIClient

__all__ = ["AgentTool", "TrendsAGITools"]

# Keep tool results small enough to fit comfortably in a model context window.
_MAX_LIST_ITEMS = 25
_MAX_SQL_ROWS = 200
_MAX_RESULT_CHARS = 20000


@dataclass(frozen=True)
class AgentTool:
    """A single tool: its public contract plus the function that serves it."""

    name: str
    description: str
    parameters: Dict[str, Any]
    handler: Callable[..., Any]
    writes: bool = False
    # The result quotes text TrendsAGI did not write (social posts, trend
    # names, insights generated from them). WebMCP passes this to the agent
    # as untrustedContentHint.
    untrusted_output: bool = False
    # A short label for user interfaces, such as the browser's list of tools
    # a page offers over WebMCP. Matches the hosted server's tool titles.
    title: str = ""
    # Only set for creation responses whose one-time secret should be returned once.
    allow_one_time_secret: bool = False


_AD_PLATFORMS = [
    "google_ads",
    "meta_ads",
    "tiktok_ads",
    "linkedin_ads",
    "microsoft_ads",
    "snapchat_ads",
    "pinterest_ads",
    "reddit_ads",
]
_SECRET_OUTPUT_KEYS = frozenset({
    "access_token",
    "refresh_token",
    "password_hash",
    "key_hash",
    "client_secret",
})
_ONE_TIME_SECRET_KEYS = frozenset({"full_key", "signing_secret"})


def _sanitize_tool_output(value: Any, *, allow_one_time_secret: bool = False) -> Any:
    """Strip sensitive credential and secret fields before returning data to an agent."""
    blocked = _SECRET_OUTPUT_KEYS if allow_one_time_secret else (_SECRET_OUTPUT_KEYS | _ONE_TIME_SECRET_KEYS)
    if isinstance(value, list):
        return [_sanitize_tool_output(item, allow_one_time_secret=allow_one_time_secret) for item in value]
    if isinstance(value, dict):
        cleaned: Dict[str, Any] = {}
        for key, item in value.items():
            if str(key).lower() in blocked:
                continue
            cleaned[key] = _sanitize_tool_output(item, allow_one_time_secret=allow_one_time_secret)
        return cleaned
    return value


def _integrations_summary(c: TrendsAGIClient) -> Dict[str, Any]:
    """Return plan availability and connection states without tokens or campaign IDs."""
    availability: Dict[str, Any] = {}
    try:
        raw_avail = c.get_integrations_availability()
        if isinstance(raw_avail, dict):
            availability = raw_avail
    except (exceptions.TrendsAGIError, ValueError, TypeError):
        availability = {}

    ad_platforms: Dict[str, Any] = {"platforms": [], "connected": 0}
    try:
        ad_platforms = _ad_platforms(c.get_ad_platforms())
    except (exceptions.TrendsAGIError, ValueError, TypeError):
        pass

    def _safe_status(getter: Callable[[], Any]) -> Dict[str, Any]:
        try:
            raw = _to_jsonable(getter())
            if isinstance(raw, dict):
                channel = raw.get("channel") or raw.get("channel_name")
                return {
                    "connected": bool(raw.get("connected") or raw.get("is_connected") or raw.get("is_active")),
                    **({"channel_name": channel} if channel else {}),
                    **({"pixel_id": raw["pixel_id"]} if raw.get("pixel_id") else {}),
                }
        except (exceptions.TrendsAGIError, ValueError, TypeError):
            pass
        return {"connected": False}

    return {
        "availability": availability,
        "ad_platforms": ad_platforms,
        "slack": _safe_status(lambda: c.request("GET", "/api/integrations/slack/status")),
        "meta_capi": _safe_status(c.get_meta_capi_status),
        "supported_categories": [*_AD_PLATFORMS, "slack", "meta_capi", "webhooks", "mcp", "cli"],
        "setup_url": "https://app.trendsagi.com/integrations",
    }


def _get_integration_connect_url(c: TrendsAGIClient, provider: str, client_id: Optional[str] = None) -> Any:
    if provider == "slack":
        return c.get_slack_auth_url()
    if provider not in _AD_PLATFORMS:
        raise ValueError(f"unsupported provider {provider!r}; use an ad platform or slack")
    return c.get_ad_platform_auth_url(provider, client_id=client_id)


def _ad_platforms(response: Any) -> Dict[str, Any]:
    """Connection state only: never the saved account or campaign selection."""
    rows = response.get("providers", []) if isinstance(response, dict) else []
    platforms = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("platform"):
            continue
        selection = row.get("selection") if isinstance(row.get("selection"), dict) else {}
        connected = bool(row.get("is_connected"))
        platforms.append({
            "platform": row.get("platform"),
            "name": row.get("display_name") or row.get("platform"),
            "available": bool(row.get("configured")),
            "connected": connected,
            "campaign_selected": connected and bool(selection.get("account_id") or selection.get("customer_id")),
            "needs_reconnect": bool(row.get("needs_reconnect")),
            "token_expired": bool(row.get("token_expired")),
        })
    return {"platforms": platforms, "connected": sum(1 for p in platforms if p["connected"])}


def _schema(properties: Dict[str, Any], required: Optional[List[str]] = None) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": required or [],
        "additionalProperties": False,
    }


def _limit(default: int = 10, maximum: int = _MAX_LIST_ITEMS) -> Dict[str, Any]:
    return {
        "type": "integer",
        "minimum": 1,
        "maximum": maximum,
        "default": default,
        "description": f"Number of results to return (1-{maximum}).",
    }


def _to_jsonable(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", exclude_none=True, by_alias=False)
    if isinstance(value, list):
        return [_to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: _to_jsonable(item) for key, item in value.items()}
    return value


class TrendsAGITools:
    """Agent tool registry bound to a :class:`TrendsAGIClient`.

    :param client: An authenticated client.
    :param allow_writes: Expose tools that modify account state. Off by default
        so an autonomous agent cannot change anything unless you opt in.
    """

    def __init__(self, client: TrendsAGIClient, allow_writes: bool = False):
        self.client = client
        self.allow_writes = allow_writes
        self._tools: Dict[str, AgentTool] = {}
        for tool in self._build():
            if tool.writes and not allow_writes:
                continue
            self._tools[tool.name] = tool

    # -- registry --------------------------------------------------------

    @property
    def tools(self) -> List[AgentTool]:
        return list(self._tools.values())

    @property
    def names(self) -> List[str]:
        return list(self._tools)

    def _build(self) -> List[AgentTool]:
        c = self.client
        return [
            AgentTool(
                name="list_trends",
                title="List trending topics",
                description=(
                    "List topics trending right now on social platforms with measured volume, "
                    "velocity and growth. Sort by velocity to find what is accelerating fastest - "
                    "the best moment to target an audience or launch a creative before competitors "
                    "bid on it. Filter by active region, category or a search phrase."
                ),
                parameters=_schema({
                    "region": {
                        "type": "string",
                        "description": "Active region ISO-2 code or name (e.g. 'US', 'GB', 'JP'). Use list_trend_regions for active markets with measured volume.",
                    },
                    "category": {"type": "string", "description": "Category name, e.g. 'Technology'. Use list_trend_categories for valid names."},
                    "search": {"type": "string", "description": "Only return trends whose name matches this phrase."},
                    "sort_by": {
                        "type": "string",
                        "enum": ["velocity", "growth", "volume", "timestamp", "name"],
                        "default": "velocity",
                    },
                    "period": {"type": "string", "description": "Optional lookback window, e.g. '24h' or '7d'."},
                    "limit": _limit(),
                }),
                handler=lambda region=None, category=None, search=None, sort_by="velocity", period=None, limit=10: c.get_trends(
                    region=region, category=category, search=search, sort_by=sort_by, period=period, limit=limit, has_volume=True
                ),
                untrusted_output=True,
            ),
            AgentTool(
                name="review_trend_decisions",
                title="Review public trend decisions",
                description="Free campaign replay, cited briefs, commerce checks and 24h/7d/30d outcomes. Public topics only. Match private files locally in the linked tool.",
                parameters=_schema({
                    "mode": {"type": "string", "enum": ["brief", "replay", "commerce", "outcomes"], "default": "brief"},
                    "q": {"type": "string", "description": "Public topic or headline fragment."},
                    "category": {"type": "string", "description": "Exact category, such as Sports."},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 6, "default": 4},
                }),
                handler=lambda **kwargs: c.review_trend_decisions(**kwargs),
                untrusted_output=True,
            ),
            AgentTool(
                name="list_trend_regions",
                title="List active trend regions",
                description=(
                    "List regions that currently have recently populated trends with measured "
                    "volume metrics (excluding stale or collecting-only markets). Use a returned "
                    "code or name with list_trends."
                ),
                parameters=_schema({
                    "period": {"type": "string", "description": "Optional lookback window, e.g. '24h' or '7d'."},
                    "category": {"type": "string", "description": "Optional category name to scope active regions."},
                }),
                handler=lambda period=None, category=None: c.get_trend_regions(period=period, category=category),
            ),
            AgentTool(
                name="list_trend_categories",
                title="List trend categories",
                description="List the trend category names that list_trends accepts.",
                parameters=_schema({}),
                handler=lambda: c.get_trend_categories(),
            ),
            AgentTool(
                name="search_trend_insights",
                title="Search trend insights",
                description=(
                    "Search AI-generated trend insights by theme, e.g. 'AI chips' or 'sustainable "
                    "packaging', to find related trends, why they are moving and which audiences "
                    "care - useful for building interest and keyword targeting around a product."
                ),
                parameters=_schema({
                    "query": {"type": "string", "description": "Theme or phrase to search for."},
                    "limit": _limit(),
                }, ["query"]),
                handler=lambda query, limit=10: c.search_insights(key_theme_contains=query, limit=limit),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_trend",
                title="Get a trend",
                description="Get one trend by its numeric id, including volume, growth and category.",
                parameters=_schema({"trend_id": {"type": "integer", "minimum": 1}}, ["trend_id"]),
                handler=lambda trend_id: c.get_trend(trend_id),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_trend_ai_insights",
                title="Get trend insight",
                description=(
                    "Get the cached AI insight for a trend: summary, key themes, sentiment, audience "
                    "and suggested marketing angles to use in ad copy and creative briefs. Returns "
                    "null when no insight exists yet."
                ),
                parameters=_schema({"trend_id": {"type": "integer", "minimum": 1}}, ["trend_id"]),
                handler=lambda trend_id: c.get_ai_insights(trend_id),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_trend_analytics",
                title="Get trend trajectory",
                description=(
                    "Get the time series of a trend's volume over a period, to judge whether it is "
                    "still rising (scale spend) or already fading (pull back) before committing budget."
                ),
                parameters=_schema({
                    "trend_id": {"type": "integer", "minimum": 1},
                    "period": {"type": "string", "enum": ["24h", "7d", "30d"], "default": "7d"},
                }, ["trend_id"]),
                handler=lambda trend_id, period="7d": c.get_trend_analytics(trend_id, period=period),
                untrusted_output=True,
            ),
            AgentTool(
                name="list_recommendations",
                title="List recommendations",
                description=(
                    "List evidence-backed recommendations for this account (content ideas, marketing "
                    "angles, PR responses, SEO actions) with a decision brief. The confidence score "
                    "measures evidence completeness, not the probability of success."
                ),
                parameters=_schema({
                    "priority": {"type": "string", "enum": ["low", "medium", "high", "critical", "all"]},
                    "status": {"type": "string", "enum": ["new", "viewed", "actioned", "dismissed", "all"], "default": "new"},
                    "recommendation_type": {
                        "type": "string",
                        "enum": [
                            "pr_response", "content_idea", "marketing_angle", "seo_optimization",
                            "influencer_collab", "product_improvement", "crm_strategy", "monitoring", "other", "all",
                        ],
                    },
                    "match_user_interests": {"type": "boolean", "default": False},
                    "limit": _limit(),
                }),
                handler=lambda priority=None, status="new", recommendation_type=None, match_user_interests=False, limit=10: c.get_recommendations(
                    limit=limit, priority=priority, status=status,
                    recommendation_type=recommendation_type, match_user_interests=match_user_interests,
                ),
                untrusted_output=True,
            ),
            AgentTool(
                name="list_crisis_events",
                title="List crisis events",
                description=(
                    "List reputation or crisis events detected for this account's monitored topics - "
                    "check before scaling spend on a brand or topic."
                ),
                parameters=_schema({
                    "status": {"type": "string", "enum": ["active", "resolved", "all"], "default": "active"},
                    "time_range": {"type": "string", "enum": ["24h", "7d", "30d"], "default": "24h"},
                    "limit": _limit(),
                }),
                handler=lambda status="active", time_range="24h", limit=10: c.get_crisis_events(
                    limit=limit, status=status, time_range=time_range
                ),
                untrusted_output=True,
            ),
            AgentTool(
                name="list_watchlist",
                title="List watchlist",
                description="List the topics this account is watching, with their alert conditions.",
                parameters=_schema({}),
                handler=lambda: c.get_topic_interests(),
            ),
            AgentTool(
                name="get_api_usage",
                title="Get API usage",
                description="Get this API key's usage against its daily limit, so the agent can pace itself.",
                parameters=_schema({}),
                handler=lambda: c.get_api_usage(),
            ),
            AgentTool(
                name="read_data_schema",
                title="Read the SQL data schema",
                description=(
                    "List the tables execute_sql can query, with every column's type and meaning, "
                    "the query rules and example queries. Call once before writing SQL."
                ),
                parameters=_schema({}),
                handler=lambda: c.get_data_schema(),
            ),
            AgentTool(
                name="execute_sql",
                title="Run a read-only SQL query",
                description=(
                    "Run one read-only PostgreSQL SELECT over the account's TrendsAGI data (tables from "
                    "read_data_schema: trends, trend_snapshots, trend_categories, trend_regions, trend_insights, "
                    "watchlist, recommendations, crisis_events). Use for questions that need filtering, "
                    "joins or aggregation. Returns columns and rows; results stop at max_rows."
                ),
                parameters=_schema({
                    "query": {
                        "type": "string",
                        "maxLength": 10000,
                        "description": (
                            "One SELECT (WITH ... SELECT is fine), e.g. SELECT name, volume, growth_pct "
                            "FROM trends WHERE last_seen_at > now() - interval '24 hours' "
                            "ORDER BY velocity_per_hour DESC NULLS LAST LIMIT 20."
                        ),
                    },
                    "max_rows": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": _MAX_SQL_ROWS,
                        "default": 50,
                        "description": f"Most rows to return (1-{_MAX_SQL_ROWS}).",
                    },
                }, ["query"]),
                # The server stops adding rows below the result cap, so a large
                # result arrives as valid JSON marked truncated, not as a preview.
                handler=lambda query, max_rows=50: c.execute_sql(
                    query, max_rows=max(1, min(int(max_rows), _MAX_SQL_ROWS)),
                    max_result_bytes=_MAX_RESULT_CHARS - 2000,
                ),
                untrusted_output=True,
            ),
            AgentTool(
                name="find_capability",
                title="Find a TrendsAGI capability",
                description=(
                    "Check whether TrendsAGI can do a task and how: returns the tools that cover it, "
                    "or the page in the TrendsAGI app where the user does it. Use when no other tool "
                    "fits the user's request, for example setting up an alert, running a report or "
                    "connecting an ad account. Describe the task in a few words; do not include "
                    "personal details."
                ),
                parameters=_schema({
                    "goal": {
                        "type": "string",
                        "maxLength": 200,
                        "description": "The task in a few words, e.g. 'alert me when a topic spikes'.",
                    },
                }, ["goal"]),
                handler=lambda goal: c.find_capability(goal),
            ),
            AgentTool(
                name="list_ad_platforms",
                title="List connected ad platforms",
                description=(
                    "List the ad platforms TrendsAGI supports and which ones this account has "
                    "connected, with whether each needs reconnecting and whether a campaign is "
                    "selected for targeting. Use before preview_ad_targeting."
                ),
                parameters=_schema({}),
                handler=lambda: _ad_platforms(c.get_ad_platforms()),
            ),
            AgentTool(
                name="preview_ad_targeting",
                title="Preview ad targeting for a trend",
                description=(
                    "Dry-run the keywords, interests or targeting facets one trend would add to the "
                    "selected campaign on each connected ad platform, after the paid-targeting "
                    "suitability and brand-safety checks. Nothing is changed or saved. status is "
                    "ready, no_connected_platforms or paid_targeting_unavailable."
                ),
                parameters=_schema({"trend_id": {"type": "integer", "minimum": 1}}, ["trend_id"]),
                handler=lambda trend_id: c.preview_ad_targeting(int(trend_id)),
                untrusted_output=True,
            ),
            AgentTool(
                name="list_targeting_proposals",
                title="List targeting proposals",
                description=(
                    "List the ad-targeting proposals waiting for approval in the TrendsAGI app, or "
                    "decided ones. Approving, applying and dismissing happen only in the app."
                ),
                parameters=_schema({
                    "status": {
                        "type": "string",
                        "enum": ["pending", "applied", "partially_applied", "failed", "dismissed", "expired", "all"],
                        "default": "pending",
                    },
                }),
                handler=lambda status="pending": c.get_targeting_proposals(status),
                untrusted_output=True,
            ),
            AgentTool(
                name="add_to_watchlist",
                title="Add a topic to the watchlist",
                description=(
                    "Start watching a topic and alert when it crosses a volume threshold or a "
                    "percentage growth. Changes account state."
                ),
                parameters=_schema({
                    "keyword": {"type": "string", "description": "Topic to watch."},
                    "alert_condition_type": {"type": "string", "enum": ["volume_threshold", "percentage_growth"]},
                    "volume_threshold_value": {"type": "integer", "minimum": 1},
                    "percentage_growth_value": {"type": "number", "exclusiveMinimum": 0},
                }, ["keyword", "alert_condition_type"]),
                handler=lambda keyword, alert_condition_type, volume_threshold_value=None, percentage_growth_value=None: c.create_topic_interest(
                    keyword=keyword, alert_condition_type=alert_condition_type,
                    volume_threshold_value=volume_threshold_value, percentage_growth_value=percentage_growth_value,
                ),
                writes=True,
            ),
            AgentTool(
                name="update_recommendation",
                title="Update a recommendation",
                description=(
                    "Move a recommendation through its workflow (viewed, actioned, dismissed) or "
                    "leave feedback. Provide exactly one of action or feedback. Changes account state."
                ),
                parameters=_schema({
                    "recommendation_id": {"type": "integer", "minimum": 1},
                    "action": {"type": "string", "enum": ["new", "viewed", "actioned", "dismissed"]},
                    "feedback": {"type": "string", "maxLength": 500},
                }, ["recommendation_id"]),
                handler=lambda recommendation_id, action=None, feedback=None: c.perform_recommendation_action(
                    recommendation_id, action=action, feedback=feedback
                ),
                writes=True,
            ),
            AgentTool(
                name="get_trend_dossier",
                title="Get a trend dossier",
                description=(
                    "Read the source-backed dossier for a trend: the resolved subject, evidence "
                    "coverage, dated timeline, channels, content landscape, brands and products. "
                    "Returns not_found when no dossier exists yet."
                ),
                parameters=_schema({"trend_id": {"type": "integer", "minimum": 1}}, ["trend_id"]),
                handler=lambda trend_id: c.get_trend_dossier(trend_id),
                untrusted_output=True,
            ),
            AgentTool(
                name="list_web_trends",
                title="List external web trends",
                description=(
                    "List labels found in an external trend list, deduplicated and cached. "
                    "Discovery evidence only: no measured volume or velocity. matched_trend_id "
                    "points at the measured trend when one already exists."
                ),
                parameters=_schema({"limit": _limit(default=20)}),
                handler=lambda limit=20: c.get_trend_discoveries(limit=limit),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_search_demand",
                title="Get search demand",
                description=(
                    "Read the stored relative search-interest series and related queries for a "
                    "trend. Interest is a 0-100 index, not an absolute search volume."
                ),
                parameters=_schema({
                    "trend_id": {"type": "integer", "minimum": 1},
                    "geo": {"type": "string", "description": "Two-letter market code. Default: US."},
                }, ["trend_id"]),
                handler=lambda trend_id, geo="US": c.get_search_demand(trend_id, geo=geo),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_brand_momentum",
                title="Get brand momentum",
                description=(
                    "Read which brands are visible in a trend's coverage and how their share of "
                    "that coverage moved. Share of coverage, not market share."
                ),
                parameters=_schema({
                    "trend_id": {"type": "integer", "minimum": 1},
                    "window": {"type": "string", "enum": ["24h", "7d", "30d"], "default": "7d"},
                }, ["trend_id"]),
                handler=lambda trend_id, window="7d": c.get_brand_momentum(trend_id, window=window),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_trend_creators",
                title="Get trend creators",
                description=(
                    "List the accounts posting most about a trend. Posting activity, not influence."
                ),
                parameters=_schema({"trend_id": {"type": "integer", "minimum": 1}}, ["trend_id"]),
                handler=lambda trend_id: c.get_trend_creators(trend_id),
                untrusted_output=True,
            ),
            AgentTool(
                name="ask_trend",
                title="Ask about a trend",
                description=(
                    "Ask a question about one trend. The answer is grounded in the evidence "
                    "TrendsAGI captured for that trend and returns numbered citations. When the "
                    "evidence is insufficient, grounded is false and the response says why."
                ),
                parameters=_schema({
                    "trend_id": {"type": "integer", "minimum": 1},
                    "question": {"type": "string", "maxLength": 500},
                }, ["trend_id", "question"]),
                handler=lambda trend_id, question: c.ask_trend(trend_id, question),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_social_evidence",
                title="Get Social Evidence",
                description=(
                    "Read the stored Social Evidence report for a trend: posts, transcripts, "
                    "creators, comments, ads, sponsors, hashtags and brand mentions. Reading is "
                    "free; returns not_found when no report exists yet."
                ),
                parameters=_schema({"trend_id": {"type": "integer", "minimum": 1}}, ["trend_id"]),
                handler=lambda trend_id: c.get_social_evidence(trend_id),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_social_evidence_credits",
                title="Get Social Evidence credits",
                description=(
                    "Read the account's Social Evidence credit balance, included allowance and "
                    "available one-time packs. Free; does not consume a credit."
                ),
                parameters=_schema({}),
                handler=lambda: c.get_social_evidence_credits(),
            ),
            AgentTool(
                name="list_trending_products",
                title="List trending products",
                description=(
                    "List tracked emerging physical products and software launches scored across "
                    "TikTok Social Pulse, Launch feeds, and trend dossiers. Filter by market geo, "
                    "category, type, lifecycle stage, or source."
                ),
                parameters=_schema({
                    "q": {"type": "string", "description": "Optional search phrase across product name, brand, or description."},
                    "geo": {"type": "string", "description": "Optional two-letter market code, e.g. 'US' or 'GB'."},
                    "category": {"type": "string", "description": "Optional category name."},
                    "product_type": {"type": "string", "enum": ["physical", "software"]},
                    "marketplace": {"type": "string", "description": "Optional marketplace (e.g. 'amazon', 'tiktok_shop', 'direct')."},
                    "source": {"type": "string", "enum": ["tiktok", "dossier", "launch", "multi"]},
                    "lifecycle": {"type": "string", "enum": ["breakout", "sustained", "viral_spike", "emerging", "fading"]},
                    "sort": {"type": "string", "enum": ["score", "views", "velocity", "mentions", "search_volume", "newest"], "default": "score"},
                    "limit": _limit(default=10),
                }),
                handler=lambda q=None, geo=None, category=None, product_type=None, marketplace=None, source=None, lifecycle=None, sort="score", limit=10: c.list_products(
                    q=q,
                    geo=geo,
                    category=category,
                    product_type=product_type,
                    marketplace=marketplace,
                    source=source,
                    lifecycle=lifecycle,
                    sort=sort,
                    limit=limit,
                ),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_product",
                title="Get a tracked product",
                description=(
                    "Get one tracked product by its numeric id, including search demand history, "
                    "related keywords, TikTok video evidence, Meta/TikTok ads, and linked trends."
                ),
                parameters=_schema({"product_id": {"type": "integer", "minimum": 1}}, ["product_id"]),
                handler=lambda product_id: c.get_product(product_id),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_deep_dive_credits",
                title="Get Deep Dive credits",
                description="Read the account's Deep Dive and AI credit balance. Free; does not consume a credit.",
                parameters=_schema({}),
                handler=lambda: c.get_deep_dive_credits(),
            ),
            AgentTool(
                name="enrich_trend",
                title="Run a Deep Dive",
                description=(
                    "Run an on-demand Deep Dive for a trend and return search demand, ads or "
                    "creator evidence. Reserves Deep Dive credits only when usable live data is "
                    "produced. Changes account credit state."
                ),
                parameters=_schema({
                    "trend_id": {"type": "integer", "minimum": 1},
                    "modules": {
                        "type": "array",
                        "items": {"type": "string", "enum": ["search_demand", "ads", "creators"]},
                        "description": "Modules to build; omit for the trend's default set.",
                    },
                    "region": {"type": "string", "description": "Two-letter market code. Default: US."},
                    "force": {"type": "boolean", "default": False},
                    "request_id": {"type": "string", "description": "Optional idempotency key."},
                }, ["trend_id"]),
                handler=lambda trend_id, modules=None, region="US", force=False, request_id=None: c.enrich_trend(
                    trend_id, modules=modules, region=region, force=force, request_id=request_id
                ),
                writes=True,
                untrusted_output=True,
            ),
            AgentTool(
                name="run_social_evidence",
                title="Run Social Evidence",
                description=(
                    "Run or refresh Social Evidence for a trend. Reserves one Social Evidence "
                    "credit per run, cache hit or miss, and can take 30-50 seconds. Changes "
                    "account credit state."
                ),
                parameters=_schema({
                    "trend_id": {"type": "integer", "minimum": 1},
                    "modules": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": ["posts", "transcripts", "creators", "comments", "ads", "sponsors", "hashtags", "mentions"],
                        },
                        "description": "Modules to build; omit for the full report.",
                    },
                    "region": {"type": "string", "description": "Two-letter market code. Default: US."},
                    "force": {"type": "boolean", "default": False},
                    "request_id": {"type": "string", "description": "Optional idempotency key."},
                }, ["trend_id"]),
                handler=lambda trend_id, modules=None, region="US", force=False, request_id=None: c.run_social_evidence(
                    trend_id, modules=modules, region=region, force=force, request_id=request_id
                ),
                writes=True,
                untrusted_output=True,
            ),
            AgentTool(
                name="create_social_evidence_checkout",
                title="Buy Social Evidence credits",
                description=(
                    "Create a Stripe Checkout session for a Social Evidence credit pack. "
                    "Returns a checkout URL the user must open to pay."
                ),
                parameters=_schema({
                    "pack_id": {"type": "string", "description": "Pack id from get_social_evidence_credits."},
                    "success_url": {"type": "string"},
                    "cancel_url": {"type": "string"},
                }, ["pack_id"]),
                handler=lambda pack_id, success_url=None, cancel_url=None: c.create_social_evidence_checkout(
                    pack_id, success_url=success_url, cancel_url=cancel_url
                ),
                writes=True,
            ),
            AgentTool(
                name="check_product_search_volume",
                title="Check product search volume",
                description=(
                    "Fetch 30-day cached or live Google Search Volume, CPC, and 12-month history "
                    "for a tracked product."
                ),
                parameters=_schema({
                    "product_id": {"type": "integer", "minimum": 1},
                    "geo": {"type": "string", "description": "Two-letter market code. Default: US."},
                }, ["product_id"]),
                handler=lambda product_id, geo="US": c.check_product_search_volume(product_id, geo=geo),
                writes=True,
                untrusted_output=True,
            ),
            AgentTool(
                name="deep_dive_product",
                title="Deep dive a product",
                description=(
                    "Run an on-demand Deep Dive for a tracked product: pulls Google Search Volume/CPC, "
                    "Search Interest curve, related commercial keywords, TikTok videos, and live Meta "
                    "and TikTok ads. Reserves 1 Deep Dive credit (automatically refunded if zero external "
                    "sources return data)."
                ),
                parameters=_schema({
                    "product_id": {"type": "integer", "minimum": 1},
                    "geo": {"type": "string", "description": "Two-letter market code. Default: US."},
                }, ["product_id"]),
                handler=lambda product_id, geo="US": c.deep_dive_product(product_id, geo=geo),
                writes=True,
                untrusted_output=True,
            ),
            # -- Workspace Ask AI & Integration / Workflow Tools ---------
            AgentTool(
                name="ask_workspace",
                title="Ask TrendsAGI workspace assistant",
                description=(
                    "Ask the workspace AI assistant any cross-domain question about live trends "
                    "(filtered by country/region, category, or brand), connected integrations, ad "
                    "targeting, or workspace setup. Runs read-only unless writes are enabled."
                ),
                parameters=_schema({
                    "question": {"type": "string", "maxLength": 600, "description": "Natural-language question for TrendsAGI."},
                    "context": {"type": "string", "maxLength": 4000, "description": "Optional context hint for the assistant."},
                }, ["question"]),
                handler=lambda question, context=None: c.ask_workspace(
                    question=question, surface="mcp", read_only=not self.allow_writes, context=context
                ),
                untrusted_output=True,
            ),
            AgentTool(
                name="list_integrations",
                title="List integrations",
                description=(
                    "List available and connected integrations across ad platforms, Slack, "
                    "Meta CAPI, and plan eligibility without exposing credentials or account IDs."
                ),
                parameters=_schema({}),
                handler=lambda: _integrations_summary(c),
            ),
            AgentTool(
                name="list_webhooks",
                title="List webhooks",
                description="List configured trend event webhook subscriptions (without signing secrets).",
                parameters=_schema({}),
                handler=lambda: c.request("GET", "/api/integrations/webhooks"),
            ),
            AgentTool(
                name="list_targeting_keywords",
                title="List targeting keywords",
                description="List saved ad-targeting keywords used to match rising trends.",
                parameters=_schema({}),
                handler=lambda: c.get_targeting_keywords(),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_notification_preferences",
                title="Get notification preferences",
                description="Read email, Slack, webhook, and push alert delivery settings.",
                parameters=_schema({}),
                handler=lambda: c.get_notification_preferences(),
            ),
            AgentTool(
                name="list_watchlist_rules",
                title="List watchlist rules",
                description="List conditional watchlist automation rules configured on the account.",
                parameters=_schema({}),
                handler=lambda: c.get_watchlist_rules(),
            ),
            AgentTool(
                name="list_paid_media_alerts",
                title="List paid media alerts",
                description="List paid media spend-radar and anomaly alerts (spend spike/collapse, delivery stopped, conversion drought, CPA breakout, creative fatigue).",
                parameters=_schema({
                    "status": {"type": "string", "enum": ["active", "acknowledged", "resolved"]},
                    "severity": {"type": "string"},
                    "platform": {"type": "string"},
                    "client_id": {"type": "string"},
                    "limit": _limit(default=10),
                }),
                handler=lambda status=None, limit=10, severity=None, platform=None, client_id=None: c.get_paid_media_alerts(
                    status=status, limit=limit, severity=severity, platform=platform, client_id=client_id
                ),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_paid_media_overview",
                title="Get paid media overview",
                description="Read connected ad accounts, spend, results, findings and sync state across ad platforms.",
                parameters=_schema({
                    "window_days": {"type": "integer", "minimum": 1, "maximum": 365},
                    "client_id": {"type": "string"},
                }),
                handler=lambda window_days=None, client_id=None: c.get_paid_media_overview(window_days=window_days, client_id=client_id),
                untrusted_output=True,
            ),
            AgentTool(
                name="list_paid_media_campaigns",
                title="List paid media campaigns",
                description="List campaigns with spend, impressions, clicks, CTR, CPC, CPM, conversions, CPA and ROAS. Missing metrics are null, never zero; never sum currencies.",
                parameters=_schema({
                    "from_date": {"type": "string", "description": "Start date YYYY-MM-DD."},
                    "to_date": {"type": "string", "description": "End date YYYY-MM-DD (never after the last complete day)."},
                    "platform": {"type": "string"},
                    "client_id": {"type": "string"},
                }),
                handler=lambda from_date=None, to_date=None, platform=None, client_id=None: c.get_paid_media_campaigns(
                    from_date=from_date, to_date=to_date, platform=platform, client_id=client_id
                ),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_paid_media_campaign",
                title="Get paid media campaign detail",
                description="Read one campaign's daily series, ad groups and ads with delivery, conversions, CPA, ROAS and creative fields.",
                parameters=_schema({
                    "platform": {"type": "string", "enum": _AD_PLATFORMS},
                    "campaign_id": {"type": "string"},
                    "account_id": {"type": "string"},
                    "from_date": {"type": "string"},
                    "to_date": {"type": "string"},
                    "client_id": {"type": "string"},
                }, ["platform", "campaign_id"]),
                handler=lambda platform, campaign_id, account_id=None, from_date=None, to_date=None, client_id=None: c.get_paid_media_campaign(
                    platform=platform, campaign_id=campaign_id, account_id=account_id, from_date=from_date, to_date=to_date, client_id=client_id
                ),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_paid_media_guardrails",
                title="Read profit guardrails",
                description="Evaluate profit guardrails (cut, watch, scale, hold, insufficient evidence). CPA/ROAS intervals are bounds, never guaranteed point values.",
                parameters=_schema({
                    "window_days": {"type": "integer", "minimum": 1, "maximum": 365},
                    "level": {"type": "string", "enum": ["ad", "ad_group", "campaign"]},
                    "platform": {"type": "string"},
                    "client_id": {"type": "string"},
                }),
                handler=lambda window_days=None, level=None, platform=None, client_id=None: c.get_paid_media_guardrails(
                    window_days=window_days, level=level, platform=platform, client_id=client_id
                ),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_paid_media_fatigue",
                title="Read creative fatigue",
                description="Read creative fatigue scores per campaign or ad. An unknown creative age is reported as not scored, never assumed fresh.",
                parameters=_schema({
                    "level": {"type": "string", "enum": ["campaign", "ad"]},
                    "window_days": {"type": "integer", "minimum": 1, "maximum": 365},
                    "client_id": {"type": "string"},
                }),
                handler=lambda level=None, window_days=None, client_id=None: c.get_paid_media_fatigue(level=level, window_days=window_days, client_id=client_id),
                untrusted_output=True,
            ),
            AgentTool(
                name="list_paid_media_retros",
                title="List weekly paid media retros",
                description="List completed weekly paid-media retros.",
                parameters=_schema({"weeks": {"type": "integer", "minimum": 1, "maximum": 52}}),
                handler=lambda weeks=12: c.get_paid_media_retros(weeks=weeks),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_paid_media_retro",
                title="Get weekly paid media retro",
                description="Read one weekly paid-media retro by week_start (YYYY-MM-DD).",
                parameters=_schema({"week_start": {"type": "string"}}, ["week_start"]),
                handler=lambda week_start: c.get_paid_media_retro(week_start),
                untrusted_output=True,
            ),
            AgentTool(
                name="list_trend_spend",
                title="Read trend-versus-spend matching",
                description="Read which trends appeared alongside campaign spend.",
                parameters=_schema({
                    "trend_id": {"type": "integer", "minimum": 1},
                    "platform": {"type": "string"},
                    "client_id": {"type": "string"},
                }),
                handler=lambda trend_id=None, platform=None, client_id=None: c.get_trend_spend(trend_id=trend_id, platform=platform, client_id=client_id),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_paid_media_targets",
                title="List paid media guardrail targets",
                description="List saved CPA/ROAS and unit-economics guardrail targets.",
                parameters=_schema({}),
                handler=lambda: c.get_paid_media_targets(),
            ),
            AgentTool(
                name="get_creative_matrix",
                title="Read creative matrix",
                description="Read tested creative angles, formats and outcomes for connected campaigns.",
                parameters=_schema({}),
                handler=lambda: c.get_creative_matrix(),
                untrusted_output=True,
            ),
            AgentTool(
                name="get_next_creative_test",
                title="Read next creative test",
                description="Read the next recommended creative test from the creative matrix.",
                parameters=_schema({}),
                handler=lambda: c.get_next_creative_test(),
            ),
            AgentTool(
                name="list_report_sources",
                title="List report sources",
                description="List connected ad platforms, followed topics/categories and report readiness.",
                parameters=_schema({}),
                handler=lambda: c.get_report_sources(),
            ),
            AgentTool(
                name="list_saved_reports",
                title="List saved reports",
                description="List saved custom and marketing reports.",
                parameters=_schema({}),
                handler=lambda: c.get_saved_reports(),
            ),
            AgentTool(
                name="get_saved_report",
                title="Get a saved report",
                description="Read one saved report definition and its last result.",
                parameters=_schema({"report_id": {"type": "integer", "minimum": 1}}, ["report_id"]),
                handler=lambda report_id: c.get_saved_report(int(report_id)),
            ),
            AgentTool(
                name="list_clients",
                title="List client workspaces",
                description="List agency client workspaces with pending proposal counts and connected platforms; pass a returned client_id to client-scoped tools.",
                parameters=_schema({}),
                handler=lambda: c.list_clients(),
            ),
            AgentTool(
                name="list_agent_actions",
                title="List agent action requests",
                description="List the account's approval-queue requests, optionally filtered by status.",
                parameters=_schema({
                    "status": {"type": "string", "enum": ["pending", "executing", "completed", "failed", "rejected", "canceled", "expired", "all"]},
                    "limit": _limit(default=20, maximum=50),
                }),
                handler=lambda status=None, limit=20: c.get_agent_actions(status=status, limit=limit),
            ),
            AgentTool(
                name="get_agent_action",
                title="Get an agent action request",
                description="Read the status, preview and result of one agent action request. Poll after the owner approves it in the app.",
                parameters=_schema({"action_id": {"type": "integer", "minimum": 1}}, ["action_id"]),
                handler=lambda action_id: c.get_agent_action(int(action_id)),
            ),
            AgentTool(
                name="get_agent_settings",
                title="Get agent action settings",
                description="Read whether this account requires owner approval for agent action requests or has enabled headless auto-apply.",
                parameters=_schema({}),
                handler=lambda: c.get_agent_settings(),
                untrusted_output=False,
            ),
            # -- Opt-in write tools (require allow_writes=True) ----------
            AgentTool(
                name="get_integration_connect_url",
                title="Get integration connect URL",
                description=(
                    "Generate a browser OAuth authorization URL to connect an ad platform or Slack. "
                    "Requires the user to open the returned URL to authorize access."
                ),
                parameters=_schema({
                    "provider": {"type": "string", "enum": [*_AD_PLATFORMS, "slack"]},
                    "client_id": {"type": "string"},
                }, ["provider"]),
                handler=lambda provider, client_id=None: _get_integration_connect_url(
                    c, provider=provider, client_id=client_id
                ),
                writes=True,
            ),
            AgentTool(
                name="update_ad_platform_mode",
                title="Update ad platform targeting mode",
                description=(
                    "Update targeting mode ('off', 'ask', 'auto'), trend categories, or safety guardrails "
                    "on a connected ad platform. API-key callers cannot enable unattended 'auto' apply."
                ),
                parameters=_schema({
                    "platform": {"type": "string", "enum": _AD_PLATFORMS},
                    "auto_apply_mode": {"type": "string", "enum": ["off", "ask", "auto"]},
                    "trend_categories": {"type": "array", "items": {"type": "string"}},
                    "strict_safety": {"type": "boolean"},
                    "client_id": {"type": "string"},
                }, ["platform", "auto_apply_mode"]),
                handler=lambda platform, auto_apply_mode, trend_categories=None, strict_safety=None, client_id=None: c.update_ad_platform_selection(
                    platform=platform,
                    auto_apply_mode=auto_apply_mode,
                    trend_categories=trend_categories,
                    strict_safety=strict_safety,
                    client_id=client_id,
                ),
                writes=True,
            ),
            AgentTool(
                name="sync_ad_platform",
                title="Sync connected ad platform",
                description="Trigger an immediate campaign and metric sync for a connected ad platform.",
                parameters=_schema({
                    "platform": {"type": "string", "enum": _AD_PLATFORMS},
                    "client_id": {"type": "string"},
                }, ["platform"]),
                handler=lambda platform, client_id=None: c.sync_ad_platform_now(platform=platform, client_id=client_id),
                writes=True,
            ),
            AgentTool(
                name="connect_meta_capi",
                title="Connect Meta Conversions API",
                description="Connect Meta Conversions API (CAPI) using a Pixel ID and access token.",
                parameters=_schema({
                    "pixel_id": {"type": "string"},
                    "access_token": {"type": "string"},
                    "event_name": {"type": "string"},
                    "test_event_code": {"type": "string"},
                    "client_id": {"type": "string"},
                }, ["pixel_id", "access_token"]),
                handler=lambda pixel_id, access_token, event_name=None, test_event_code=None, client_id=None: c.connect_meta_capi(
                    pixel_id=pixel_id,
                    access_token=access_token,
                    event_name=event_name,
                    test_event_code=test_event_code,
                    client_id=client_id,
                ),
                writes=True,
            ),
            AgentTool(
                name="configure_slack_channel",
                title="Configure Slack alert channel",
                description="Save the Slack channel ID (and optional name) that receives trend and crisis alerts.",
                parameters=_schema({
                    "channel_id": {"type": "string"},
                    "channel_name": {"type": "string"},
                }, ["channel_id"]),
                handler=lambda channel_id, channel_name="": c.save_slack_channel(channel_id=channel_id, channel_name=channel_name),
                writes=True,
            ),
            AgentTool(
                name="disconnect_slack",
                title="Disconnect Slack",
                description="Disconnect the workspace Slack integration.",
                parameters=_schema({}),
                handler=lambda: c.disconnect_slack(),
                writes=True,
            ),
            AgentTool(
                name="create_webhook",
                title="Create webhook subscription",
                description=(
                    "Create a webhook subscription that delivers trend alerts to your HTTPS endpoint. "
                    "Returns the one-time signing secret on creation."
                ),
                parameters=_schema({
                    "url": {"type": "string"},
                    "trigger_type": {"type": "string", "enum": ["trend_velocity", "trend_category"]},
                    "delivery_mode": {"type": "string", "enum": ["threshold", "instant_stream"]},
                    "threshold_value": {"type": "number"},
                    "keywords": {"type": "array", "items": {"type": "string"}},
                    "cooldown_seconds": {"type": "integer", "minimum": 1},
                }, ["url", "trigger_type"]),
                handler=lambda url, trigger_type, delivery_mode=None, threshold_value=None, keywords=None, cooldown_seconds=None: c.create_webhook(
                    url=url,
                    trigger_type=trigger_type,
                    delivery_mode=delivery_mode,
                    threshold_value=threshold_value,
                    keywords=keywords,
                    cooldown_seconds=cooldown_seconds,
                ),
                writes=True,
                allow_one_time_secret=True,
            ),
            AgentTool(
                name="test_webhook",
                title="Test webhook",
                description="Send a test event delivery to a configured webhook subscription.",
                parameters=_schema({"webhook_id": {"type": "integer", "minimum": 1}}, ["webhook_id"]),
                handler=lambda webhook_id: c.test_webhook(int(webhook_id)),
                writes=True,
            ),
            AgentTool(
                name="delete_webhook",
                title="Delete webhook",
                description="Delete a webhook subscription.",
                parameters=_schema({"webhook_id": {"type": "integer", "minimum": 1}}, ["webhook_id"]),
                handler=lambda webhook_id: c.delete_webhook(int(webhook_id)),
                writes=True,
            ),
            AgentTool(
                name="add_targeting_keyword",
                title="Add targeting keyword",
                description="Save a targeting keyword for matching rising trends.",
                parameters=_schema({"keyword": {"type": "string"}}, ["keyword"]),
                handler=lambda keyword: c.add_targeting_keyword(keyword),
                writes=True,
            ),
            AgentTool(
                name="propose_keyword_targeting",
                title="Propose keyword targeting",
                description=(
                    "Generate pending ad-targeting proposals from saved or supplied keywords for "
                    "human approval in the TrendsAGI app. Does not apply changes."
                ),
                parameters=_schema({
                    "keywords": {"type": "array", "items": {"type": "string"}},
                }),
                handler=lambda keywords=None: c.propose_keyword_targeting(keywords=keywords),
                writes=True,
                untrusted_output=True,
            ),
            AgentTool(
                name="delete_from_watchlist",
                title="Remove watchlist topic",
                description="Remove a tracked keyword or category from the watchlist by item ID.",
                parameters=_schema({"interest_id": {"type": "integer", "minimum": 1}}, ["interest_id"]),
                handler=lambda interest_id: c.delete_topic_interest(int(interest_id)),
                writes=True,
            ),
            AgentTool(
                name="toggle_watchlist_rule",
                title="Toggle watchlist rule",
                description="Enable or disable a conditional watchlist rule by ID.",
                parameters=_schema({
                    "rule_id": {"type": "integer", "minimum": 1},
                    "enabled": {"type": "boolean"},
                }, ["rule_id", "enabled"]),
                handler=lambda rule_id, enabled: c.update_watchlist_rule(int(rule_id), enabled=bool(enabled)),
                writes=True,
            ),
            AgentTool(
                name="update_notification_preferences",
                title="Update notification preferences",
                description="Update account email, Slack, webhook, or push notification booleans.",
                parameters=_schema({
                    "preferences": {
                        "type": "object",
                        "additionalProperties": {"type": "boolean"},
                    },
                }, ["preferences"]),
                handler=lambda preferences: c.update_notification_preferences(preferences),
                writes=True,
            ),
            AgentTool(
                name="set_paid_media_targets",
                title="Set paid media guardrail targets",
                description="Set CPA or ROAS guardrail targets for a connected ad account or campaign.",
                parameters=_schema({
                    "platform": {"type": "string", "enum": _AD_PLATFORMS},
                    "account_id": {"type": "string"},
                    "campaign_id": {"type": "string"},
                    "target_cpa": {"type": "number", "minimum": 0},
                    "target_roas": {"type": "number", "minimum": 0},
                }, ["platform", "account_id"]),
                handler=lambda platform, account_id, campaign_id=None, target_cpa=None, target_roas=None: c.set_paid_media_targets(
                    platform=platform,
                    account_id=account_id,
                    campaign_id=campaign_id,
                    target_cpa=target_cpa,
                    target_roas=target_roas,
                ),
                writes=True,
            ),
            AgentTool(
                name="acknowledge_paid_media_alert",
                title="Acknowledge paid media alert",
                description="Acknowledge an active paid media guardrail alert by ID.",
                parameters=_schema({"alert_id": {"type": "integer", "minimum": 1}}, ["alert_id"]),
                handler=lambda alert_id: c.acknowledge_paid_media_alert(int(alert_id)),
                writes=True,
            ),
            AgentTool(
                name="create_agent_action",
                title="Request an account action for owner approval",
                description=(
                    "Create an action request in the approval queue. By default nothing changes until the signed-in "
                    "owner approves the returned approval_url in TrendsAGI; if the owner enabled Headless agent actions "
                    "for the account, a new API-key request applies immediately and returns status completed or failed "
                    "with the result. Supported types include watchlist.add, watchlist.remove, report.run, "
                    "ad.apply_targeting, ad.selection.update, ad.auto_apply and ad.proposal.decision."
                ),
                parameters=_schema({
                    "action_type": {"type": "string"},
                    "params": {"type": "object", "additionalProperties": True},
                    "idempotency_key": {"type": "string"},
                    "client_id": {"type": "string"},
                }, ["action_type", "params"]),
                handler=lambda action_type, params, idempotency_key=None, client_id=None: c.create_agent_action(
                    action_type, params=params, idempotency_key=idempotency_key, client_id=client_id
                ),
                writes=True,
            ),
        ]

    # -- wire formats ----------------------------------------------------

    def openai(self) -> List[Dict[str, Any]]:
        """Tools for OpenAI Chat Completions ``tools=``."""
        return [
            {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}
            for t in self.tools
        ]

    def openai_responses(self) -> List[Dict[str, Any]]:
        """Tools for the OpenAI Responses API ``tools=``."""
        return [
            {"type": "function", "name": t.name, "description": t.description, "parameters": t.parameters}
            for t in self.tools
        ]

    def anthropic(self) -> List[Dict[str, Any]]:
        """Tools for the Anthropic Messages API ``tools=``."""
        return [{"name": t.name, "description": t.description, "input_schema": t.parameters} for t in self.tools]

    def webmcp(self) -> List[Dict[str, Any]]:
        """Tool descriptions for WebMCP (``document.modelContext.registerTool``).

        Serve this list to your web page, register each entry with an
        ``execute`` callback that posts the arguments to your server, and run
        the call there with :meth:`call`. The API key stays on the server.
        """
        return [
            {
                "name": t.name,
                **({"title": t.title} if t.title else {}),
                "description": t.description,
                "inputSchema": t.parameters,
                "annotations": {"readOnlyHint": not t.writes, "untrustedContentHint": t.untrusted_output},
            }
            for t in self.tools
        ]

    def langchain(self) -> List[Any]:
        """LangChain ``StructuredTool`` objects (requires ``langchain-core``)."""
        try:
            from langchain_core.tools import StructuredTool
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise ImportError("Install langchain-core to use TrendsAGITools.langchain()") from exc

        def make(tool: AgentTool) -> Any:
            def run(**kwargs: Any) -> str:
                return json.dumps(self.call(tool.name, kwargs))

            return StructuredTool.from_function(
                func=run, name=tool.name, description=tool.description, args_schema=tool.parameters
            )

        return [make(tool) for tool in self.tools]

    # -- execution -------------------------------------------------------

    def call(self, name: str, arguments: Union[str, Dict[str, Any], None] = None) -> Dict[str, Any]:
        """Execute a tool and return a JSON-serialisable result.

        Errors are returned as ``{"error": ...}`` rather than raised, so an agent
        loop can show the failure to the model and let it recover.
        """
        tool = self._tools.get(name)
        if tool is None:
            return {"error": f"unknown tool {name!r}", "available_tools": self.names}
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments) if arguments.strip() else {}
            except json.JSONDecodeError as exc:
                return {"error": f"arguments are not valid JSON: {exc}"}
        arguments = dict(arguments or {})
        allowed = set(tool.parameters.get("properties", {}))
        unknown = sorted(set(arguments) - allowed)
        if unknown:
            return {"error": f"unexpected arguments: {', '.join(unknown)}"}
        missing = [key for key in tool.parameters.get("required", []) if arguments.get(key) in (None, "")]
        if missing:
            return {"error": f"missing required arguments: {', '.join(missing)}"}
        if "limit" in arguments:
            try:
                arguments["limit"] = max(1, min(int(arguments["limit"]), _MAX_LIST_ITEMS))
            except (TypeError, ValueError):
                return {"error": "limit must be an integer"}

        try:
            result = _sanitize_tool_output(
                _to_jsonable(tool.handler(**arguments)),
                allow_one_time_secret=tool.allow_one_time_secret,
            )
        except exceptions.QueryError as exc:
            # The model fixes its SQL from these, so pass them through whole.
            error = {"error": exc.code, "detail": exc.error_detail}
            if exc.hint:
                error["hint"] = exc.hint
            if exc.position:
                error["position"] = exc.position
            return error
        except exceptions.RateLimitError as exc:
            return {"error": "rate_limited", "detail": str(exc), "hint": "Call get_api_usage and wait before retrying."}
        except exceptions.AuthenticationError as exc:
            return {"error": "authentication_failed", "detail": str(exc)}
        except exceptions.NotFoundError as exc:
            return {"error": "not_found", "detail": str(exc)}
        except (exceptions.TrendsAGIError, ValueError) as exc:
            return {"error": type(exc).__name__, "detail": str(exc)}

        payload = {"result": result}
        encoded = json.dumps(payload, default=str)
        if len(encoded) > _MAX_RESULT_CHARS:
            payload = {
                "result_truncated": True,
                "result_preview": encoded[:_MAX_RESULT_CHARS],
                "hint": "Narrow the request with a smaller limit or a filter.",
            }
        return payload
