# TrendsAGI tool reference

Tools return a JSON value in a text content block (`open_trend_radar` and
action-request tools also return it as `structuredContent`). Read tools are
read-only. Write-like tools are named `request_*`; by default they create a
pending approval request with an exact preview and `approval_url`, and nothing
changes until the signed-in owner approves it at
`https://app.trendsagi.com/agent-actions`. If the owner has explicitly enabled
Headless agent actions (Agent actions or Profile > API Keys), supported
requests from API-key connections apply immediately and return `status:
"completed"` or `"failed"` with the result. Many read results include
`next_steps` (a label, tool and arguments) suggesting one useful follow-up
question to offer the user. A tool-level failure arrives as `isError: true` with
a JSON body; a protocol failure arrives as a JSON-RPC error. Tool names,
descriptions and argument schemas in `tools/list` are authoritative for the
connected account.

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

## Trend Radar and ad targeting

| Tool | Use it for | Key arguments | Notes |
| --- | --- | --- | --- |
| `open_trend_radar` | Exploring trends visually, or "which trends can I target on my ad platforms?" | all optional: `region`, `category`, `search`, `sort_by` (`velocity`, `growth`, `volume`, `timestamp`), `period` (`1h`, `24h`, `7d`, `30d`), `eligible_only` (boolean) | Opens the interactive Trend Radar (an MCP App) in hosts that support it, beside the conversation where the host has a side panel. Every host also receives the same data: up to 25 measured-volume trends with `ad_suitability`, active `regions`, `suitability_counts` and the account's `ad_platforms`. |
| `list_ad_platforms` | Which ad platforms are connected, need reconnecting or have no campaign selected | none | Connection state only; never account, campaign or token details. Connecting is done under Integrations in the app. |
| `preview_ad_targeting` | What one trend would add on each connected ad platform | `trend_id` (required) | A dry run: nothing is changed or saved. `status` is `ready`, `no_connected_platforms` or `paid_targeting_unavailable`. Each change lists `added` terms, `current` terms, `target_kind` and any `block_reason`. On `ready`, `next_steps` offers `request_ad_apply_targeting`. |
| `list_targeting_proposals` | Targeting proposals waiting for approval in the app, or decided ones | `status` (`pending`, `applied`, `partially_applied`, `failed`, `dismissed`, `expired`, `all`; default `pending`) | Includes pending proposals' `changes_hash`. To approve, revert or dismiss one, call `request_ad_proposal_decision`; the owner confirms in the app unless headless auto-approval is enabled. `next_steps` offers the first pending decision. |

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
`upgrade_url`, and `next_steps` with a choose-plan link and `see_plans`. It
contains none of the gated data. Mention the plan once, offer the upgrade link
as the clear next step, and answer from the tools that returned data.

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

## Paid media, reporting and client workspaces

| Tool | Use it for | Key arguments | Notes |
| --- | --- | --- | --- |
| `get_dashboard_overview` | Account dashboard summary | none | Active signals, watchlist coverage, alerts and usage. |
| `get_paid_media_overview` | Paid media account overview | none | Plan-gated `paid_media_access`; connected accounts, spend, results and findings. |
| `list_paid_media_campaigns` | Campaign table | `from`, `to`, `platform`, `client_id` | Plan-gated `campaign_view_access`; missing metrics are `null`, never zero, never sum currencies. |
| `get_paid_media_campaign` | One campaign's daily series, ad groups and ads | `platform` (required), `campaign_id` (required), `account_id`, `from`, `to`, `client_id` | Plan-gated `campaign_view_access`. |
| `get_paid_media_guardrails` / `get_paid_media_targets` | Profit guardrails and saved CPA/ROAS targets | `window_days`, `level`, `platform`, `client_id` | Plan-gated `profit_guardrails_access`; intervals are bounds, not guarantees. |
| `list_paid_media_alerts` / `get_paid_media_fatigue` | Anomaly and creative-fatigue alerts | `status`, `severity`, `platform`, `limit`, `level`, `window_days`, `client_id` | Plan-gated `spend_radar_access`. |
| `list_paid_media_retros` / `get_paid_media_retro` | Weekly paid-media retros | `week_start` (required for get) | Plan-gated `spend_retro_access`. |
| `list_trend_spend` | Trend-versus-spend matching | `trend_id`, `platform`, `client_id` | Plan-gated `trend_spend_radar_access`. |
| `get_creative_matrix` / `get_next_creative_test` | Tested creative angles and next test | none | Plan-gated `creative_matrix_access`. |
| `list_report_sources`, `list_saved_reports`, `get_saved_report` | Reporting catalog and saved reports | `report_id` for get | Plan-gated `reporting_access`; `request_report` asks the owner to run a marketing report. |
| `list_clients` | Agency client workspaces | none | Pass a returned `client_id` to client-scoped tools and action requests. |
| `list_saved_views`, `list_notifications`, `get_notification_preferences`, `list_watchlist_rules`, `list_hidden_watchlist_trends`, `list_targeting_keywords` | Workspace settings and state | optional filters | Read-only. |
| `get_ad_resources`, `list_ad_stream_configs`, `get_ad_reporting_catalog` | Ad account resources, per-stream config and reporting fields | `platform` (required), optional ids/`client_id` | Read-only. Use before requesting selection/targeting changes. |
| `get_integration_status`, `get_integration_delivery_health`, `get_integration_value_summary`, `get_integration_connect_url` | Integration status, delivery health and browser OAuth link | `provider` | Slack connect link is gated on `slack_notifications` and returns a plan preview without the feature. |

## Action requests (approval queue)

`request_*` creates a pending action with a preview and `approval_url` by
default. Nothing changes until the signed-in owner approves it in TrendsAGI;
always show the URL, summarize the exact preview, and poll `get_agent_action`
after approval. If the owner enabled headless auto-approval, a new request from
an API-key connection applies immediately and returns `status: "completed"` or
`"failed"` with the result. Each pending request expires after 48 hours.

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
| `get_agent_action`, `list_agent_actions` | Poll the status, preview and result of requests. |

## Capability checks & feedback

| Tool | Use it for | Key arguments | Notes |
| --- | --- | --- | --- |
| `find_capability` | A task no other tool covers: alerts, reporting, CSV ad-report exports, connecting an ad account, in-app settings | `goal` (a few words, max 200 chars) | Returns the tools that cover the task, or the page in the TrendsAGI app where the user does it. |
| `send_feedback` | Report a bug, missing capability, missing data, confusing schema, or friction | `feedback` (required), `category` (`bug`, `missing_capability`, `missing_data`, `confusing_schema`, `slow_or_rate_limited`, `other`), `tool_name`, `severity` (`low`, `medium`, `high`), `expected` | Every tool also accepts an optional `intent` string (brief user goal, no personal data or secrets) to help improve tool quality. |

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

## Local SDK-only write tools

`add_to_watchlist`, `update_recommendation`, `enrich_trend`,
`run_social_evidence` and `create_social_evidence_checkout` exist only in the
local Python SDK's stdio server when it is started with `--allow-writes`. They
are not part of the hosted connection and must never be described as available
here. Hosted write-like tools are the `request_*` approval-queue tools above.
`enrich_trend` and `run_social_evidence` reserve credits; the checkout tool
only returns a Stripe URL the user must open.
