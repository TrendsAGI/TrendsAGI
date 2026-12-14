# TrendsAGI tool reference

Tools return a JSON value in a text content block (`open_trend_radar` and
action-request tools also return it as `structuredContent`). Read tools are
read-only. Write-like tools are named `request_*` and only create a pending
approval request with an exact preview and `approval_url`; nothing changes until
the signed-in owner approves it at `https://app.trendsagi.com/agent-actions`.
A tool-level failure arrives as `isError: true` with a JSON body; a protocol
failure arrives as a JSON-RPC error. Tool names, descriptions and argument
schemas in `tools/list` are authoritative for the connected account.

## Discovery and trends

| Tool | Use it for | Key arguments | Notes |
| --- | --- | --- | --- |
| `list_trends` | What is trending now, or around a brand, product or competitor | `region`, `category`, `search`, `sort_by` (`velocity`, `growth`, `volume`, `timestamp`, `name`; default `velocity`), `period` (`1h`, `24h`, `7d`, `30d`; default `24h`), `limit` (1-25; default 10) | `velocity` is the fastest-accelerating first. `volume` is the biggest audience right now. Always returns trends with measured volume (`has_volume=true`). |
| `list_trend_regions` | Active regions with recent measured volume | `period`, `category` | Call before filtering `list_trends` or `open_trend_radar` by `region`; stale and unmeasured regions are excluded automatically. |
| `list_trend_categories` | Valid category names | none | Call before `list_trends` when the category name is uncertain. |
| `search_trend_insights` | Find trends by theme, product or phrase | `query` (required), `limit` (1-25) | Plan-gated: needs insight search. Use when the user describes a topic rather than naming a trend. |
| `get_trend` | One trend's current snapshot | `trend_id` (required) | Volume, velocity, growth, category. |
| `get_trend_analytics` | Is the trend rising, flat or fading? | `trend_id` (required), `period` (`24h`, `7d`, `30d`; default `7d`) | Returns a time series. Plan-gated: needs trend analytics. |
| `get_trend_ai_insights` | Audience, sentiment, themes and marketing angles | `trend_id` (required) | Plan-gated: needs trend insights. Returns `not_found` or null when no insight exists yet. |
| `get_trend_dossier` | The source-backed story behind a label: subject, timeline, channels, content landscape, brands and products | `trend_id` (required) | Plan-gated: needs insights access. Returns `not_found` when no dossier has been generated yet. Evidence, not a measurement. |
| `list_web_trends` | Labels found in an external trend list that may not be in the measured table yet | `limit` (1-25; default 10) | Discovery evidence only: no measured volume or velocity. `matched_trend_id` links to a measured trend when one exists. |
| `list_trending_products` | Emerging physical products and software launches scored across TikTok Social Pulse, Launch feeds, and trend dossiers | `q`, `geo`, `category`, `product_type`, `marketplace`, `source`, `lifecycle`, `sort`, `limit` (1-25; default 10) | Filter by `geo` (e.g. `US`), `lifecycle` (`breakout`, `sustained`, ...), or `product_type` (`physical`, `software`). |
| `get_product` | One tracked product's cached search volume/CPC, search interest curve, related keywords, TikTok videos, and ads | `product_id` (required) | Enriched metrics populate after Search Volume checks or Product Deep Dives. |
| `review_trend_decisions` | Public 30-day campaign replay, cited client decision briefs, cultural commerce checks and 24h/7d/30d outcomes (including declines) | `mode` (`replay`, `brief`, `commerce`, `outcomes`; default `brief`), `q`, `category`, `limit` (1-6; default 4) | Free, read-only and unauthenticated (`/api/public/decisions`). Supply public topics only; keep private search-term and inventory CSVs on-device at `https://trendsagi.com/decisions`. |

## Trend Radar and ad targeting

| Tool | Use it for | Key arguments | Notes |
| --- | --- | --- | --- |
| `open_trend_radar` | Exploring trends visually, or "which trends can I target on my ad platforms?" | all optional: `region`, `category`, `search`, `sort_by` (`velocity`, `growth`, `volume`, `timestamp`), `period` (`1h`, `24h`, `7d`, `30d`), `eligible_only` (boolean) | Opens the interactive Trend Radar (an MCP App) in hosts that support it, beside the conversation where the host has a side panel. Every host also receives the same data: up to 25 measured-volume trends with `ad_suitability`, active `regions`, `suitability_counts` and the account's `ad_platforms`. |
| `list_ad_platforms` | Which ad platforms are connected, need reconnecting or have no campaign selected | none | Connection state only; never account, campaign or token details. Connecting is done under Integrations in the app. |
| `preview_ad_targeting` | What one trend would add on each connected ad platform | `trend_id` (required) | A dry run: nothing is changed or saved. `status` is `ready`, `no_connected_platforms` or `paid_targeting_unavailable`. Each change lists `added` terms, `current` terms, `target_kind` and any `block_reason`. |
| `list_targeting_proposals` | Targeting proposals waiting for approval in the app, or decided ones | `status` (`pending`, `applied`, `partially_applied`, `failed`, `dismissed`, `expired`, `all`; default `pending`) | Read-only. To approve, revert or dismiss one, call `request_ad_proposal_decision`; the owner confirms in the app. |

`ad_suitability` on a trend is TrendsAGI's paid-targeting classification:
`eligible` may be targeted, `review` needs a human decision, `ineligible` is
refused for paid targeting (research and organic content stay available), and a
missing value means not classified yet, never eligible.

### Views and plan previews

`list_trends`, `get_trend`, `get_trend_analytics`, `get_trend_ai_insights`,
`list_recommendations`, `preview_ad_targeting` and `list_ad_platforms` also
draw a compact card in hosts with interactive views; each card can open the
full Trend Radar. Their text result is unchanged.

A plan-gated tool (marked below) called by an account whose plan lacks it
returns a plan preview instead of an error: `view: "plan_preview"`, `title`,
`includes` (what it would show), the trend's free numbers when it names one,
and `upgrade_url`. It contains none of the gated data. Mention the plan once and
answer from the tools that returned data.

### Inside the Trend Radar view

While the Trend Radar is open, Claude can also call the view's own tools:
`radar_get_state` (filters, trends on screen, selection), `radar_set_filters`,
`radar_select_trend` (with a `trajectory`, `insight` or `targeting` tab) and
`radar_preview_targeting`. They change only what the view shows. Ask the user
to open the radar first; a view's tools arrive with the next message.

## Account intelligence

| Tool | Use it for | Key arguments | Notes |
| --- | --- | --- | --- |
| `list_recommendations` | The account's evidence-backed recommendations | `priority` (`low`, `medium`, `high`, `critical`, `all`), `status` (`new`, `viewed`, `actioned`, `dismissed`, `all`; default `new`), `recommendation_type`, `match_user_interests` (boolean), `limit` (1-10; default 5) | Plan-gated: needs recommendations. Each item carries a decision brief and evidence. |
| `list_crisis_events` | Reputation or crisis events on monitored topics | `status` (`active`, `resolved`, `all`; default `active`), `time_range` (`24h`, `7d`, `30d`; default `24h`), `limit` (1-25) | Plan-gated: needs crisis monitoring. Check before scaling spend on a brand. |
| `list_watchlist` | Topics the account watches and their alert conditions | none | Every plan. |
| `get_api_usage` | Remaining daily allowance and rate state | none | Call after a `429`, not on every turn. |

## SQL

| Tool | Use it for | Key arguments | Notes |
| --- | --- | --- | --- |
| `read_data_schema` | Tables, columns, rules and example queries for `execute_sql` | none | Call once per task, before writing SQL. |
| `execute_sql` | Filtering, joins, aggregation, counts, hourly series | `query` (one read-only `SELECT` or `WITH ... SELECT`, max 10,000 chars), `max_rows` (1-200 over MCP; default 50) | Results stop at `max_rows` and may be marked truncated. Use SQL instead of chaining narrow tools for comparisons. |

## Paid media, reporting and clients

| Tool | Use it for | Key arguments | Notes |
| --- | --- | --- | --- |
| `get_paid_media_overview` | Paid media overview | `window_days`, `client_id` | Plan-gated `paid_media_access`. |
| `list_paid_media_campaigns` | Campaign table | `from_date`, `to_date`, `platform`, `client_id` | Plan-gated `campaign_view_access`; missing metrics are null, never zero. |
| `get_paid_media_campaign` | Campaign daily series, ad groups and ads | `platform`, `campaign_id`, `account_id`, `from_date`, `to_date`, `client_id` | Plan-gated `campaign_view_access`. |
| `get_paid_media_guardrails` / `get_paid_media_targets` | Profit guardrails and saved targets | `window_days`, `level`, `platform`, `client_id` | Plan-gated `profit_guardrails_access`; CPA/ROAS intervals are bounds, not guarantees. |
| `list_paid_media_alerts` / `get_paid_media_fatigue` | Anomaly and creative-fatigue signals | `status`, `severity`, `platform`, `limit`, `level`, `window_days`, `client_id` | Plan-gated `spend_radar_access`. |
| `list_paid_media_retros` / `get_paid_media_retro` | Weekly paid-media retros | `weeks`, `week_start` | Plan-gated `spend_retro_access`. |
| `list_trend_spend` | Trend-versus-spend matching | `trend_id`, `platform`, `client_id` | Plan-gated `trend_spend_radar_access`. |
| `get_creative_matrix` / `get_next_creative_test` | Creative matrix and next test | none | Plan-gated `creative_matrix_access`. |
| `list_report_sources`, `list_saved_reports`, `get_saved_report` | Reporting sources and saved reports | `report_id` | Plan-gated `reporting_access`. |
| `list_clients` | Agency client workspaces | none | Pass a returned `client_id` to client-scoped tools. |
| `list_agent_actions`, `get_agent_action` | Approval queue status, preview and result | `status`, `limit`, `action_id` | Read requests created by hosted `request_*` tools or `create_agent_action`. |

## Action requests (approval queue)

`request_*` creates a pending action with a preview and `approval_url`. Nothing
changes until the signed-in owner approves it in TrendsAGI; always show the URL,
summarize the exact preview, and poll `get_agent_action` after approval. Each
request expires after 48 hours.

| Tool | Action requested |
| --- | --- |
| `request_watchlist_add`, `request_watchlist_remove` | Add/remove a watchlist stream with alert settings. |
| `request_watchlist_rule_create/update/delete` | Create, change or delete a conditional watchlist rule. |
| `request_notification_preferences` | Change one notification preference. |
| `request_onboarding_complete` | Save feed focus and mark onboarding complete (no trial or plan change). |
| `request_report` | Run one ready-made marketing/trend/MMM report (uses the daily report allowance). |
| `request_ad_selection`, `request_ad_auto_apply` | Change the connected ad account/campaign selection, or request standing automatic targeting on that exact scope. |
| `request_ad_sync` | Queue an immediate ad-data sync. |
| `request_ad_apply_targeting`, `request_ad_proposal_decision` | Apply trend targeting to an exact ad scope, or approve/revert/dismiss a targeting proposal. |
| `request_targeting_keyword_add/remove/propose` | Save/remove a targeting keyword or build keyword proposals. |
| `request_paid_media_target`, `request_paid_media_alert_acknowledge` | Save CPA/ROAS guardrail targets or acknowledge a spend-radar alert. |

## Capability checks & workspace assistant

| Tool | Use it for | Key arguments | Notes |
| --- | --- | --- | --- |
| `ask_workspace` | Ask the workspace AI assistant about filtered trends (region + category + topic), connected integrations, or workspace setup | `question` (required), `context` (optional) | Runs read-only on the hosted server and when the local SDK has `allow_writes=False`. Never exposes raw credentials. |
| `list_integrations` | Plan availability and connection status across ad platforms, Slack, and Meta CAPI | none | Returns sanitized connection state only; never tokens or account IDs. |
| `find_capability` | A task no other tool covers: alerts, reports, CSV ad-report exports, connecting an ad account, in-app settings | `goal` (a few words, max 200 chars) | Returns the tools that cover the task, or the page in the TrendsAGI app where the user does it. |

## Return shapes

- Most tools return the API object directly: lists use keys such as `trends`,
  `categories`, `recommendations` or `crisis_events`; single-item tools return
  the object.
- SQL returns `columns`, `rows`, `row_count`, `truncated`, `truncated_reason`,
  `tables` and `elapsed_ms`.
- A tool error returns `{"error": "...", "detail": "...", "hint": "..."}` with
  `isError: true`. Read `hint` before retrying.
- Large results are replaced with `result_truncated`, `result_preview` and a
  `hint`. Narrow the request; do not ask for the same result again unchanged.

## Local SDK-only read tools

These exist in the Python SDK's `TrendsAGITools` registry and its local stdio
server. They are not part of the hosted connection.

| Tool | Use it for | Key arguments | Notes |
| --- | --- | --- | --- |
| `get_search_demand` | Relative search-interest series and related queries | `trend_id` (required), `geo` (default `US`) | Interest is a 0-100 index, not absolute search volume. |
| `get_brand_momentum` | Brands visible in the coverage and their movement | `trend_id` (required), `window` (`24h`, `7d`, `30d`; default `7d`) | Share of coverage, not market share. |
| `get_trend_creators` | Accounts posting most about the trend | `trend_id` (required) | Posting activity, not influence. |
| `ask_trend` | A grounded answer about one trend | `trend_id`, `question` | Returns citations; `grounded=false` when evidence is insufficient. |
| `get_social_evidence` | The stored Social Evidence report | `trend_id` (required) | Free to read; `not_found` when no report exists yet. |
| `get_social_evidence_credits` | The Social Evidence credit balance | none | Free; does not consume a credit. |
| `get_deep_dive_credits` | The Deep Dive and AI credit balance | none | Free; does not consume a credit. |
| `list_webhooks` | Configured trend event webhook subscriptions | none | Signing secrets are stripped. |
| `list_targeting_keywords` | Saved ad-targeting keywords | none | Used to match rising trends. |
| `get_notification_preferences` | Email, Slack, webhook, and push alert settings | none | Account delivery booleans. |
| `list_watchlist_rules` | Conditional watchlist automation rules | none | Shows enabled state and channels. |
| `list_paid_media_alerts` | Paid media CPA/ROAS guardrail alerts | `status`, `limit` | Active, acknowledged, or resolved alerts. |

## Local SDK-only write tools

The tools below exist only in the local Python SDK when `allow_writes=True` is passed (`trendsagi mcp --allow-writes`). They are never exposed on the hosted connection:

- **Watchlist, recommendations & credits:** `add_to_watchlist`, `delete_from_watchlist`, `toggle_watchlist_rule`, `update_recommendation`, `enrich_trend`, `check_product_search_volume`, `deep_dive_product`, `run_social_evidence`, `create_social_evidence_checkout`.
- **Integrations & webhooks:** `get_integration_connect_url`, `update_ad_platform_mode`, `sync_ad_platform`, `connect_meta_capi`, `configure_slack_channel`, `disconnect_slack`, `create_webhook`, `test_webhook`, `delete_webhook`.
- **Targeting, notifications, guardrails & approvals:** `add_targeting_keyword`, `propose_keyword_targeting`, `update_notification_preferences`, `set_paid_media_targets`, `acknowledge_paid_media_alert`, `create_agent_action` (creates a pending request; the owner approves it in the app).

Autonomous proposal approvals, API key creation/revocation, account deletion, and organization invites are intentionally never exposed as MCP tools.
