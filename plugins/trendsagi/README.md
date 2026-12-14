# TrendsAGI

Live trend intelligence for paid media and growth teams, inside Claude, Claude
Code, ChatGPT, Grok, Cursor and Snowflake Cortex Code. Ask what is accelerating
in your market, whether a trend is still rising before you move budget, which
audiences and themes sit behind it, and which ad angles to test. Then prepare
account changes — watchlists, rules, reports, ad targeting and proposal
decisions — for the signed-in owner to approve in TrendsAGI.

## What it contains

| Component | Path | Purpose |
| --- | --- | --- |
| Hosted MCP server | `.mcp.json` | `https://api.trendsagi.com/mcp` (Streamable HTTP, OAuth 2.1 sign-in) |
| Skill | `skills/trendsagi/SKILL.md` | Paid-media workflows, response style and reporting rules for the tools |
| Manifests | `.claude-plugin/`, `.grok-plugin/`, `.cursor-plugin/`, `.cortex-plugin/` | Claude, Grok Build / Grok Bot, Cursor, Snowflake Cortex Code |

The plugin contains the hosted server declaration, plugin manifests and one
skill. It ships no hooks, scripts, commands or executables. The skill covers the
hosted MCP tools and also includes optional REST API and CLI reference
instructions; an assistant may run those CLI examples in the user's terminal
only when the user asks for that path. The OpenAI plugin lives under
`openai/trendsagi/` in the same repository.

The hosted server also publishes the same paid-media workflow as an Agent Skill
over MCP (SEP-2640) at `skill://trendsagi/SKILL.md`. An assistant that supports
the `io.modelcontextprotocol/skills` extension discovers it automatically, so a
server-side skill update does not need a plugin release. The bundled
`skills/trendsagi/SKILL.md` remains the fallback for assistants that do not
support the extension.

## Interactive Trend Radar

Ask Claude to "open the TrendsAGI trend radar". The radar is an MCP App: in
Claude on the web and desktop it opens beside the conversation (or inline where
the side panel is not available), and you and Claude work in the same view.

- Live trends with volume, growth and **paid-targeting eligibility**:
  eligible, needs review, or excluded (politics, conflict, tragedy). Excluded
  trends stay available for research and organic content.
- Your connected ad platforms (Google Ads, Meta, TikTok, LinkedIn, Microsoft,
  Snapchat, Pinterest, Reddit Ads) and whether each campaign is selected or
  needs reconnecting.
- Per trend: the 7-day trajectory, the insight (audience, keywords, angles)
  and an **ad-targeting dry run**: the keywords, interests or facets the trend
  would add to each selected campaign. Nothing is changed by the dry run; the
  assistant can then prepare an exact approval request or you can act in the
  TrendsAGI app.
- Claude can filter the radar, select a trend and run the dry run in the open
  view, and the view can hand Claude a campaign-brief request.

Other assistants that support MCP Apps show the same view; the rest receive the
same data as text. Opening the radar from Claude's Artifacts page and showing
the full TrendsAGI app inside it need a Verified directory listing; they turn
on without a plugin update once that happens.

## Tools

- **Reads:** trending topics (`list_trends`, `open_trend_radar`), categories
  and active regions, trajectories (`get_trend_analytics`), AI insights and
  dossiers, insight search, recommendations, crisis events, watchlist and rules,
  notifications, saved views, client workspaces, paid-media reads/guardrails/
  alerts/fatigue/retros/creative matrix, reporting sources and saved reports,
  ad-platform connection state, targeting dry runs and proposals, read-only SQL
  (`read_data_schema`, `execute_sql`), integration status/connect links,
  `find_capability` and `get_api_usage`.
- **Owner-approved action requests:** tools named `request_*` create one
  specific pending action with an exact preview and `approval_url` at
  `https://app.trendsagi.com/agent-actions`. They cover watchlists, rules,
  notification preferences, onboarding, reports, ad selection, sync, live
  targeting apply, proposal approve/revert/dismiss, auto-apply, targeting
  keywords, paid-media targets and alert acknowledgements. The signed-in owner
  approves or rejects each pending request in TrendsAGI; API keys have no
  approve endpoint. When the owner enables Headless agent actions below,
  supported requests from API-key connections apply automatically as the owner
  without a separate approval step.
- **Optional headless mode:** the account owner can explicitly enable **Headless
  agent actions** in Agent actions or Profile > API Keys. Newly created requests
  from API-key connections then apply immediately and return `status:
  completed` (or `failed`) with the result. Approval stays the default, and
  budgets, bids and campaign status never change through this setting.
- **Plan path:** plan-gated tools stay available and return a `plan_preview`
  with what a plan would show, a tagged `upgrade_url` and `next_steps` instead
  of an error. `see_plans` shows the entry plan and 7-day free trial when
  available. Tool results also include `next_steps` with a ready-to-ask
  business-owner follow-up, such as previewing targeting for a trend or
  connecting an ad platform.

## Install

- **Claude Code:** `/plugin marketplace add TrendsAGI/TrendsAGI`, then
  `/plugin install trendsagi@trendsagi`, then `/mcp` to sign in. Or add only the
  server: `claude mcp add --transport http trendsagi https://api.trendsagi.com/mcp`.
- **Claude (web, desktop, mobile):** Settings > Connectors > Add custom connector,
  paste `https://api.trendsagi.com/mcp`, then sign in to TrendsAGI.
- **ChatGPT:** connect the hosted MCP server at `https://api.trendsagi.com/mcp`
  (or install the TrendsAGI plugin where listed) and sign in with TrendsAGI.
- **Grok:** add the TrendsAGI plugin, or add the URL as a remote MCP server.
- **Cursor:** add `{ "mcpServers": { "trendsagi": { "url": "https://api.trendsagi.com/mcp" } } }`.
- **Snowflake Cortex Code (CoCo):** `cortex plugin install github:TrendsAGI/TrendsAGI/plugins/trendsagi`,
  then `/mcp` in a session to sign in. Or add only the server:
  `cortex mcp add trendsagi https://api.trendsagi.com/mcp --type http`.
  There is no public Cortex Code MCP directory, so the plugin installs straight
  from this repository.

Setup guide, plans and example prompts: <https://trendsagi.com/mcp>

## Requirements

A TrendsAGI account. Trends, categories, trajectories, watchlist reads, client
list, API usage, basic SQL and public `review_trend_decisions` are available on
every plan. AI insights, dossiers, insight search, crisis events, paid-media
features, reporting and Slack notifications depend on the plan; gated tools
return a clear plan preview with an upgrade link. Each tool call counts as one
request toward the plan's daily API limit, and each connection uses one of the
plan's API keys.

## Data, network and credentials

- **Network:** hosted tool calls go to `https://api.trendsagi.com` only. The
  optional REST examples in the skill also call only
  `https://api.trendsagi.com`. The plugin declares no other destination.
- **Credentials:** the plugin stores no credentials. On first use you sign in to
  TrendsAGI and approve the assistant on a consent page that names it and shows
  where access is sent. TrendsAGI then issues that connection its own API key,
  listed as "AI connector: <assistant>" under Profile > API Keys; delete it to
  disconnect. The optional REST/CLI examples in the skill may use a TrendsAGI
  API key from `TRENDSAGI_API_KEY` or the CLI's saved login at
  `~/.config/trendsagi/config.json` when the user chooses that path; it is sent
  only to `https://api.trendsagi.com`. Never print it.
- **What TrendsAGI receives:** only the tool requests the assistant sends, such
  as a category, a search phrase or a trend id, never your conversation. Those
  requests are logged like any other API call.
- **Writes and approvals:** direct read tools are read-only and cannot change
  your account. By default, write-like tools named `request_*` create one
  pending request with an exact preview that the signed-in owner approves or
  rejects in TrendsAGI under Agent actions; API keys have no approve endpoint.
  If the owner explicitly enables **Headless agent actions**, supported new
  requests from API-key connections apply immediately as the owner without
  further approval, while existing pending and browser-created requests still
  require approval. Campaign budgets, bids and campaign status never change.

## Privacy

TrendsAGI's privacy policy, including how AI assistant connections are handled
and how long their keys are kept: <https://trendsagi.com/privacy>

## Support

<https://trendsagi.com/contact> or contact@trendsagi.com

## License

MIT. See [LICENSE](LICENSE).
