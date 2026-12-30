# TrendsAGI

[![PyPI Version](https://img.shields.io/pypi/v/trendsagi.svg)](https://pypi.org/project/trendsagi/)
[![npm Version](https://img.shields.io/npm/v/trendsagi.svg)](https://www.npmjs.com/package/trendsagi)
[![Python Versions](https://img.shields.io/pypi/pyversions/trendsagi.svg)](https://pypi.org/project/trendsagi/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## Campaign replay and outcomes

Run `trendsagi tools call review_trend_decisions --args '{"category":"Sports","mode":"outcomes","limit":4}'` with a connected account. For the public archive without a key, [open a replay](https://trendsagi.com/decisions?view=replay&utm_source=cli) or [request JSON](https://api.trendsagi.com/api/public/decisions?mode=replay&limit=4). Use `brief` or `commerce` for client and product review. Keep search-term and inventory files on the device.


Real-time trend intelligence for your code and your AI agents: what is trending on social platforms right now, with measured volume, velocity and growth, AI insights on why each topic is moving, source-backed dossiers, on-demand Deep Dives, post-level Social Evidence, evidence-backed recommendations, crisis alerts and watchlists. Paid media and growth teams use it to target what is rising, time spend to the trend curve and brief creative on measured demand.

| | |
| --- | --- |
| **Python client** | `TrendsAGIClient`, a typed REST client |
| **Command line** | `trendsagi`, one command per API action, tables in a terminal and JSON in a pipe |
| **Agent tools** | `TrendsAGITools` for OpenAI, Claude, LangChain and WebMCP |
| **Hosted MCP server** | `https://api.trendsagi.com/mcp` for Claude, ChatGPT, Grok, Cursor and Gemini CLI |
| **Cursor Agent SDK** | A ready agent project in [`agent-sdk/`](agent-sdk/): one connection file gives an Agent SDK agent every hosted tool |
| **Browser agents (WebMCP)** | Signed in to app.trendsagi.com, your browser's agent gets the same tools ([`webmcp/`](webmcp/)) |
| **Local MCP server** | `trendsagi mcp`, the same tools over stdio, sharing the CLI login |
| **Plugins** | Claude, OpenAI/ChatGPT, Grok, Cursor and Snowflake Cortex Code plugin in [`plugins/trendsagi`](plugins/trendsagi) and [`openai/trendsagi`](openai/trendsagi), Gemini CLI extension at the repo root |
| **Ad execution** | Executors that preview, then apply, Google, Meta, TikTok and LinkedIn ad changes from your own infrastructure |

## Install

```bash
pip install trendsagi            # client, agent tools and the trendsagi command
pip install "trendsagi[mcp]"     # adds the local MCP server (Python 3.10+)
pipx install trendsagi           # just the command line, in its own environment
npx trendsagi --help             # or the same command line from npm (Node.js 18+)
```

Sign in once. The browser flow approves a short code and saves an API key to
`~/.config/trendsagi/config.json`; the CLI and the local MCP server both use it:

```bash
trendsagi login
```

For CI and other non-interactive machines, create a key under Profile > API Keys at
[app.trendsagi.com](https://app.trendsagi.com) and export it instead:

```bash
export TRENDSAGI_API_KEY="your_api_key"
```

## Quickstart

```python
import os
from trendsagi import TrendsAGIClient

client = TrendsAGIClient(api_key=os.environ["TRENDSAGI_API_KEY"])

# Fastest-moving Technology topics in an active region right now
regions = client.get_trend_regions()
trends = client.get_trends(region="US", category="Technology", sort_by="velocity", has_volume=True, limit=5)
for trend in trends.trends:
    print(trend.id, trend.name, trend.region, trend.volume)

# Why is the top one moving?
insight = client.get_ai_insights(trends.trends[0].id)
if insight:
    print(insight.sentiment_summary, insight.key_themes)
```

## Command line

```bash
trendsagi login                  # approve a code in your browser; saved to ~/.config/trendsagi/config.json
trendsagi trends regions         # active regions with recent measured volume
trendsagi trends list --region US --category Technology --sort velocity --limit 10
trendsagi products list --geo US --lifecycle breakout --limit 10
trendsagi products deep-dive 42 --geo US        # search volume, TikTok videos & ads (1 credit)
trendsagi credits deep-dive                     # Deep Dive & AI credit balance
trendsagi trends dossier 123                    # source-backed story, timeline and channels
trendsagi trends enrich 123 --module search_demand
trendsagi trends social-evidence run 123 --module posts
trendsagi credits social-evidence
trendsagi insights get 123       # audience, sentiment and marketing angles
trendsagi sql "SELECT category, count(*) FROM trends GROUP BY 1 ORDER BY 2 DESC"
trendsagi recommendations list --priority high
trendsagi watchlist add "oat milk" --threshold 50000 --email
trendsagi api /api/integrations/delivery/health -q lookback_hours=24   # any endpoint
```

| Commands | What they do |
| --- | --- |
| `login`, `logout`, `whoami` | Sign in from the terminal (browser code or `--with-token`), forget and check the login |
| `trends` `list` `get` `analytics` `regions` `categories` `autocomplete` | Trending topics with measured volume, velocity, growth and active region filtering |
| `products` `list` `get` `search-volume` `deep-dive` | Emerging physical products & software launches, 30-day cached Google search volume, and credit-backed Deep Dives |
| `credits` `deep-dive` `social-evidence` `buy-social-evidence` | Deep Dive and Social Evidence credit balances and checkout packs |
| `insights` `get` `generate [--wait]` `status` `search` | AI insights per trend |
| `recommendations` `list` `action` `feedback` | Evidence-backed recommendations and their workflow status |
| `crisis` `list` `action` | Crisis events: acknowledge, archive, reopen |
| `watchlist` `list` `add` `remove` `rules` `toggle-rule` | Tracked keywords, categories, and automation rules |
| `keywords` `list` `add` `remove` `propose` | Saved ad-targeting keywords and human-reviewed proposals |
| `notifications` `prefs` `set` | Alert delivery preferences |
| `paid-media` `targets` `set-targets` `alerts` `acknowledge` | CPA/ROAS guardrail targets and alerts |
| `sql`, `schema` | One read-only PostgreSQL SELECT over your data, and the tables it can read |
| `ask` | Ask TrendsAGI across filtered trends, integrations, and workspace setup |
| `tools` `list` `call`, `find` | The agent tools, and whether TrendsAGI can do a task |
| `webhooks` | Create, change, test and run signed webhooks |
| `actions` `list` `get` `create` `cancel` | Agent approval queue: inspect or request a change for owner approval in the app (or immediate apply when the owner enabled Headless agent actions) |
| `reports` `sources` `saved` `marketing` | Marketing reports and saved reports (plan-gated) |
| `paid-media` `overview` `campaigns` `guardrails` `alerts` `fatigue` `retros` `trend-spend` `creative-matrix` | Paid media reads, guardrails and targets |
| `clients` `list` | Agency client workspaces |
| `ads` `providers` `connect` `mode` `sync` `resources` `preview` `apply` `report` `report-export` | Connected ad platforms: OAuth setup, modes, sync, trend-based changes and reports |
| `integrations` `availability` `status` `health` `value` | Integration status, Slack/Meta CAPI setup, and delivery health |
| `api-keys` `list` `create` `revoke` | Manage API keys from the CLI (never exposed via MCP) |
| `stream` | Live trend updates as JSON lines; `--region US,GB` limits them to those countries |
| `usage`, `status`, `api` | API usage, service status, and any endpoint without its own command |

Every command has `--help`. In a terminal, lists print as tables; piped or with `--json` they print JSON, so `trendsagi trends list | jq` works. The key comes from `--api-key`, then `TRENDSAGI_API_KEY`, then the saved login. Commands that delete something or change live ads ask first; pass `--yes` in scripts. Exit codes: 0 success, 1 API error, 2 invalid usage, 4 missing or rejected key.

The commands are declared once in [`src/trendsagi/cli_spec.json`](src/trendsagi/cli_spec.json); a dependency-free Node.js build of the same CLI lives in [`npm/`](npm/) and is published as [`trendsagi` on npm](https://www.npmjs.com/package/trendsagi). Guide: [trendsagi.com/api-docs/integrations/cli](https://trendsagi.com/api-docs/integrations/cli).

### One login: CLI and MCP

`trendsagi login` uses the OAuth 2.0 device flow (RFC 8628). It prints a short
code and a URL; approve it in a browser where you are signed in to TrendsAGI,
and the CLI receives an ordinary API key. The same saved login then starts the
local MCP server:

```bash
trendsagi login
claude mcp add trendsagi -- trendsagi mcp
```

No API key is copied into the client config, and `trendsagi-mcp` reads the same
file if you start it directly. When the `trendsagi` command is available, the
stdio server tells the agent so: for bulk reads, pagination or a full result set
it can run `trendsagi sql "SELECT ..." --json` (or any command with `--json`)
and filter the output before it reaches the model. The hosted server never sees
that steering because it has no terminal.

Non-interactive logins still work: `trendsagi login --with-token` reads a key
from standard input, `--api-key` and `TRENDSAGI_API_KEY` take precedence, and
`--no-browser` prints the URL without opening one.

The client calls any endpoint too: `client.request("GET", "/api/integrations/delivery/health", params={"lookback_hours": 24})`.

## Use TrendsAGI in your AI assistant (no install)

Add the hosted MCP server, sign in to TrendsAGI and approve the connection:

| Assistant | Setup |
| --- | --- |
| Claude | Open [TrendsAGI in the Claude directory](https://claude.ai/directory/trendsagi), or Settings > Connectors > Add custom connector with the URL below |
| Claude Code | `claude mcp add --transport http trendsagi https://api.trendsagi.com/mcp`, or `/plugin marketplace add TrendsAGI/TrendsAGI` then `/plugin install trendsagi@trendsagi` |
| ChatGPT | Add a custom connector with the URL below |
| Grok | Install the TrendsAGI plugin, or add the URL as a remote MCP server |
| Cursor | `{ "mcpServers": { "trendsagi": { "url": "https://api.trendsagi.com/mcp" } } }` |
| Snowflake Cortex Code | `cortex mcp add trendsagi https://api.trendsagi.com/mcp --type http`, or `cortex plugin install github:TrendsAGI/TrendsAGI/plugins/trendsagi` |
| Gemini CLI | `gemini extensions install https://github.com/TrendsAGI/TrendsAGI` |

```text
https://api.trendsagi.com/mcp
```

Then ask *"What is accelerating fastest in Technology this week, and who should I target with it?"* Direct hosted reads are read-only, write-like `request_*` tools only create pending actions for the signed-in owner to approve at https://app.trendsagi.com/agent-actions, and each call counts as one API request. New connector keys are scoped to reads plus action requests; existing API keys keep their authority. Each connection gets its own key, listed as "AI connector: <assistant>" under Profile > API Keys; delete it to disconnect. Clients without OAuth can send an API key as `Authorization: Bearer <key>`. Guide: [trendsagi.com/mcp](https://trendsagi.com/mcp).

The hosted server also publishes the TrendsAGI paid-media skill over MCP (SEP-2640) at `skill://trendsagi/SKILL.md`. Clients that support the `io.modelcontextprotocol/skills` extension discover it with `skills/list` and load it with `resources/read`; the manifest carries a SHA-256 digest and byte size for every file. Clients without the extension still receive the server instructions and tool descriptions, and the plugin distributions keep a bundled copy of the skill.

## Build an agent with Cursor Agent SDK

[Agent SDK](https://cursor.com/docs/agent-sdk) defines agents as a folder of Markdown and TypeScript. Add TrendsAGI with one file and the agent gets the hosted MCP server's read tools and owner-approved action-request tools by name:

```ts
// bot/mcp-connections/trendsagi.ts
import { defineConnection } from "@grok/agent-sdk/connections";

export default defineConnection({
  url: "https://api.trendsagi.com/mcp",
  headers: { authorization: "Bearer ${TRENDSAGI_API_KEY}" },  // filled by Agent SDK, not JavaScript
  advertiseTools: true,
  effects: "read",
});
```

```bash
agent-sdk run --dir . --message "What is rising fastest in Technology this week?"
```

[`agent-sdk/`](agent-sdk/) is a complete project to copy: instructions, a trend-brief skill, hosting settings (egress to `api.trendsagi.com`, a `TRENDSAGI_API_KEY` secret) and smoke evals. Guide: [trendsagi.com/api-docs/integrations/agent-sdk](https://trendsagi.com/api-docs/integrations/agent-sdk).

## Use TrendsAGI from your browser's agent (WebMCP)

[WebMCP](https://webmachinelearning.github.io/webmcp/) lets a web page hand tools to the AI agent built into the browser (Chrome and Edge in origin trials, ChatGPT desktop, Brave Leo). While you are signed in to [app.trendsagi.com](https://app.trendsagi.com), the app registers TrendsAGI's tools (reads and approval-gated action requests) with `document.modelContext`, so the agent uses them with your session: no connector or API key, and calls count as app use rather than API usage. trendsagi.com offers public tools (docs search, trend reports, plans and the free calculators) to every visitor.

To put TrendsAGI tools on **your own** site, register them in your page and run them on your server, which keeps the API key:

```python
tools = TrendsAGITools(TrendsAGIClient(api_key=os.environ["TRENDSAGI_API_KEY"]))

tools.webmcp()                     # serve to your page: name, title, description, inputSchema, annotations
tools.call("list_trends", args)    # run the call your page forwards
```

[`webmcp/`](webmcp/) has the browser module and a FastAPI server. Guide: [trendsagi.com/webmcp](https://trendsagi.com/webmcp).

## Agent tools

One registry, every format. The tools are **read-only by default**; write tools (`add_to_watchlist`, `update_recommendation`, `create_agent_action`, integration setup and guardrail edits) appear only with `allow_writes=True` (or `trendsagi mcp --allow-writes`).

| Tool | What the agent gets |
| --- | --- |
| `list_trends` | Trending topics by category or phrase, sorted by velocity, growth or volume |
| `list_trend_categories` | Valid category names |
| `search_trend_insights` | Trends and insights matching a theme |
| `get_trend` / `get_trend_analytics` | One trend and its volume time series |
| `get_trend_ai_insights` | Summary, key themes, sentiment, audience, marketing angles |
| `get_trend_dossier` / `list_web_trends` | The source-backed dossier, or labels from an external trend list |
| `get_search_demand` / `get_brand_momentum` / `get_trend_creators` | Search interest, brand coverage and the accounts posting most |
| `ask_trend` | A grounded answer about one trend, with citations |
| `get_social_evidence` / `get_social_evidence_credits` | Post-level Social Evidence and the credit balance |
| `list_recommendations` | Evidence-backed actions with a decision brief |
| `list_crisis_events` | Reputation and crisis events for monitored topics |
| `list_ad_platforms` / `preview_ad_targeting` / `list_targeting_proposals` | Connected ad platforms, a dry run of the targeting a trend would add to each selected campaign, and proposals waiting for approval in the app |
| `list_watchlist` / `get_api_usage` | Watched topics and remaining daily quota |
| `read_data_schema` / `execute_sql` | Read-only SQL for questions that need filters, joins or aggregation |
| `ask_workspace` / `list_integrations` | Cross-domain workspace assistant and sanitized integration connection states |
| `list_webhooks` / `list_targeting_keywords` / `get_notification_preferences` / `list_watchlist_rules` / `list_paid_media_alerts` | Account alert, keyword, and integration read tools |
| `find_capability` | Whether TrendsAGI can do a task, and which tool or app page does it |

`enrich_trend`, `run_social_evidence`, `create_social_evidence_checkout`, and integration/setup write tools (`get_integration_connect_url`, `update_ad_platform_mode`, `sync_ad_platform`, `connect_meta_capi`, `configure_slack_channel`, `disconnect_slack`, `create_webhook`, `test_webhook`, `delete_webhook`, `add_targeting_keyword`, `propose_keyword_targeting`, `delete_from_watchlist`, `toggle_watchlist_rule`, `update_notification_preferences`, `set_paid_media_targets`, `acknowledge_paid_media_alert`) appear only with `allow_writes=True` (or `trendsagi mcp --allow-writes`). Autonomous proposal approvals, API key creation/revocation, account deletion, and org invites are never exposed via MCP, and tool outputs strip credentials automatically.

### OpenAI

```python
import json, os
from openai import OpenAI
from trendsagi import TrendsAGIClient, TrendsAGITools

tools = TrendsAGITools(TrendsAGIClient(api_key=os.environ["TRENDSAGI_API_KEY"]))
openai = OpenAI()
messages = [{"role": "user", "content": "Find a fast-rising Technology trend and suggest a campaign angle."}]

while True:
    reply = openai.chat.completions.create(model="gpt-5-mini", messages=messages, tools=tools.openai())
    message = reply.choices[0].message
    messages.append(message)
    if not message.tool_calls:
        print(message.content)
        break
    for call in message.tool_calls:
        result = tools.call(call.function.name, call.function.arguments)
        messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})
```

### Claude, LangChain and others

```python
tools.anthropic()         # Anthropic Messages API tools=
tools.openai_responses()  # OpenAI Responses API tools=
tools.langchain()         # LangChain StructuredTools (pip install "trendsagi[langchain]")
tools.webmcp()            # WebMCP descriptors for document.modelContext.registerTool
```

With Claude, pass `tools=tools.anthropic()` and answer each `tool_use` block with `{"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(tools.call(block.name, block.input))}`. `tools.call` never raises: errors come back as `{"error": ...}` so the model can read a rate limit or a bad argument and recover.

### Local MCP server

```bash
pip install "trendsagi[mcp]"
trendsagi login
claude mcp add trendsagi -- trendsagi mcp
```

Or in any MCP client's JSON config (Claude Desktop, Cursor, VS Code), which
uses the saved login:

```json
{ "mcpServers": { "trendsagi": { "command": "trendsagi-mcp" } } }
```

On a machine without a saved login, pass a key explicitly with
`--env TRENDSAGI_API_KEY=your_api_key` (or in the JSON config's `env`).

The local server publishes the same skill as the hosted endpoint, at
`skill://trendsagi/SKILL.md`, and declares the `io.modelcontextprotocol/skills`
extension. It is read from the installed package, so it stays in step with the
version of `trendsagi` you installed. Supporting references cover the tool
surface, paid-media workflow, read-only SQL and error handling.

## Query with SQL

For answers no single endpoint returns, such as growth by category or the trends that match a watchlist:

```python
schema = client.get_data_schema()   # tables, columns, rules, examples
result = client.execute_sql(
    """
    SELECT category, count(*) AS trends, round(avg(growth_pct)::numeric, 1) AS avg_growth_pct
    FROM trends
    WHERE last_seen_at > now() - interval '7 days' AND growth_pct IS NOT NULL
    GROUP BY category ORDER BY avg_growth_pct DESC
    """,
    max_rows=20,
)
print(result["columns"], result["rows"])
```

Tables: `trends`, `trend_snapshots` (90 days of readings), `trend_categories`, `trend_insights`, `watchlist`, `recommendations` and `crisis_events`; the last three only contain your own account's rows. Queries are one validated `SELECT`, run read-only for at most 5 seconds, and count as one API request. A refused query raises `exceptions.QueryError` with a `code` (such as `unknown_table` or `timeout`), plus `hint` and `position` when known.

## Recommendations with decision briefs

```python
recommendations = client.get_recommendations(match_user_interests=True, priority="high", sort="priority", limit=10)
for rec in recommendations.recommendations:
    brief = rec.decision_brief
    if brief and brief.actionable:
        print(rec.title, brief.why_now, brief.next_steps[:1])
```

Each brief explains why an action is timely, the measured signals behind it and concrete next steps. Its confidence score measures evidence completeness, not the chance of success; use `actionable` and `data_quality` to hold back when signals are stale or incomplete.

## Ad execution in your own infrastructure

`GoogleAdsExecutor`, `MetaAdsExecutor`, `TikTokAdsExecutor` and `LinkedInAdsExecutor` take credentials at runtime, use deterministic idempotency keys, and support dry-run previews and strict validation:

```python
from trendsagi.integrations import GoogleAdsExecutor

insight = client.get_ai_insights(trend_id)  # the trend you decided to act on
google = GoogleAdsExecutor({
    "access_token": os.environ["GOOGLE_ADS_ACCESS_TOKEN"],
    "developer_token": os.environ["GOOGLE_ADS_DEVELOPER_TOKEN"],
})
# Positive keywords target an ad group; campaign criteria can only exclude.
preview = google.apply_targeting(
    insight,
    customer_id="1234567890",
    campaign_id="9876543210",
    ad_group_id="1122334455",
    dry_run=True,
    strict_mode=True,
)
print(preview.response)  # inspect before any real change
```

See [`INTEGRATIONS_BYOC.md`](INTEGRATIONS_BYOC.md) for every executor.

## Errors

```python
from trendsagi import exceptions

try:
    client.get_trends(limit=5)
except exceptions.RateLimitError:
    ...  # back off and retry
except exceptions.AuthenticationError:
    ...  # invalid or revoked key
```

## Other commands

```bash
trendsagi mcp [--allow-writes]                              # MCP server over stdio, sharing the login
trendsagi scaffold --type docker --output-dir ./runner      # executor runner template
trendsagi scaffold --type terraform --output-dir ./infra    # infrastructure template
```

## Plans and limits

The free Developer plan includes one API key and 100 API calls a day; Advantage, Scale and Enterprise raise the daily limit and add keys and team features. Calls above the daily allowance are billed as overage. See [pricing](https://trendsagi.com/subscription).

## Links

- [API documentation](https://trendsagi.com/api-docs) and [endpoint reference](https://trendsagi.com/api-docs/reference)
- [CLI guide](https://trendsagi.com/api-docs/integrations/cli)
- [MCP server guide](https://trendsagi.com/mcp) and [WebMCP guide](https://trendsagi.com/webmcp)
- [Changelog](CHANGELOG.md)
- Support: [trendsagi.com/contact](https://trendsagi.com/contact) or contact@trendsagi.com

## License

MIT. See [LICENSE](LICENSE).
