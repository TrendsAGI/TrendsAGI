# trendsagi

The TrendsAGI command line: what is trending on social platforms right now, with measured volume, velocity and growth, AI insights on why each topic is moving, evidence-backed recommendations, crisis events, your watchlist, read-only SQL, paid-media reads, reporting and agent action requests, from a terminal or a shell script. No dependencies; Node.js 18 or later.

## Campaign replay and outcomes

Run `trendsagi tools call review_trend_decisions --args '{"category":"Sports","mode":"outcomes","limit":4}'` with a connected account. For the public archive without a key, [open a replay](https://trendsagi.com/decisions?view=replay&utm_source=cli) or [request JSON](https://api.trendsagi.com/api/public/decisions?mode=replay&limit=4). Use `brief` or `commerce` for client and product review. Keep search-term and inventory files on the device.


```bash
npx trendsagi login              # approve a code in your browser (or --with-token in CI)
npx trendsagi trends list --category Technology --sort velocity --limit 10
```

Or install it once:

```bash
npm install -g trendsagi
trendsagi --help
```

## Examples

```bash
trendsagi trends regions                                  # active regions with recent measured volume
trendsagi trends list --region US --sort velocity --limit 10  # fastest-moving topics in one market
trendsagi products list --geo US --lifecycle breakout --limit 10   # emerging physical products & software launches
trendsagi products deep-dive 42 --geo US                           # search volume, TikTok videos & ads (1 credit)
trendsagi credits deep-dive                                        # Deep Dive & AI credit balance
trendsagi trends analytics 123 --period 7d                # one trend's readings over time
trendsagi trends dossier 123                               # source-backed story, timeline and channels
trendsagi trends enrich 123 --module search_demand         # on-demand Deep Dive (can reserve credits)
trendsagi trends social-evidence get 123                   # stored post-level evidence
trendsagi trends social-evidence run 123 --module posts    # refresh it (reserves one credit)
trendsagi credits social-evidence                          # balance and one-time packs
trendsagi insights get 123                                # audience, sentiment and marketing angles
trendsagi insights generate 123 --wait                    # build fresh insights, then print them
trendsagi recommendations list --priority high            # prioritised actions with their evidence
trendsagi crisis list --status active
trendsagi watchlist add "oat milk" --threshold 50000 --email
trendsagi schema                                          # tables the sql command can read
trendsagi sql "SELECT category, count(*) FROM trends GROUP BY 1 ORDER BY 2 DESC"
trendsagi webhooks create --url https://example.com/hooks/trends --trigger trend_velocity --threshold 50
trendsagi ads preview meta_ads --trend 123 --level ad_group
trendsagi stream --follow "AI,#SaaS"                      # live updates as JSON lines (Node.js 22+)
trendsagi stream --region US,GB                           # only trends seen in the US or UK
trendsagi api /api/integrations/delivery/health -q lookback_hours=24   # any endpoint
```

| Commands | What they do |
| --- | --- |
| `login`, `logout`, `whoami` | Save, forget and check the API key |
| `trends` | Trending topics: `list`, `get`, `analytics`, `regions`, `categories`, `autocomplete`, `dossier`, `discoveries`, `enrich`, `search-demand`, `brand-momentum`, `creators`, `ask`, `social-evidence get\|run` |
| `products` | Tracked products & launches: `list`, `get`, `search-volume`, `deep-dive` |
| `credits` | `deep-dive` balance, `social-evidence` balance, `buy-social-evidence` checkout |
| `insights` | AI insights: `get`, `generate`, `status`, `search` |
| `recommendations` (`recs`) | `list`, `action`, `feedback` |
| `crisis` | `list`, `action` (acknowledge, archive, reopen) |
| `ask` | Ask TrendsAGI across filtered trends, integrations, and workspace setup |
| `watchlist` | `list`, `add`, `remove`, `rules`, `toggle-rule` |
| `keywords` | `list`, `add`, `remove`, `propose` |
| `notifications` | `prefs`, `set` |
| `paid-media` | `targets`, `set-targets`, `alerts`, `acknowledge` |
| `sql`, `schema` | One read-only PostgreSQL SELECT over your data, and the tables it can read |
| `tools`, `find` | The agent tools (`list`, `call`), and whether TrendsAGI can do a task |
| `webhooks` | Create, change, test and run signed webhooks |
| `actions` | `list`, `get`, `create`, `cancel` agent approval-queue requests (auto-applied when the owner enabled Headless agent actions) |
| `reports`, `paid-media`, `clients` | Reporting, paid-media reads/guardrails and client workspaces |
| `ads` | Connected ad platforms: `providers`, `connect`, `mode`, `sync`, `resources`, `preview`, `apply`, `streams`, `report`, `report-export` |
| `integrations` | `availability`, `status`, `health`, `value`, `slack-*`, `meta-capi-*` |
| `api-keys` | `list`, `create`, `revoke` |
| `stream` | Live trend updates |
| `usage`, `status`, `api` | API usage, service status, and any endpoint without its own command |

## How it behaves

- **Key:** `--api-key`, then `TRENDSAGI_API_KEY`, then the key `trendsagi login` saved to `~/.config/trendsagi/config.json` (`%APPDATA%\trendsagi` on Windows). The Python CLI (`pip install trendsagi`) reads the same file, and so does the local MCP server: `trendsagi mcp` runs `trendsagi-mcp` with the same saved login.
- **Output:** lists print as tables in a terminal, and as JSON when piped or with `--json`: `trendsagi trends list | jq '.trends[].name'`.
- **Safety:** commands that delete something or change live ads ask first; pass `--yes` in scripts.
- **Exit codes:** 0 success, 1 API or request error, 2 invalid usage, 4 missing or rejected API key.
- **Usage:** each command is the API request it makes and counts against your plan's daily limit.

Run `trendsagi <command> --help` for every option. Guide: [trendsagi.com/api-docs/integrations/cli](https://trendsagi.com/api-docs/integrations/cli). API reference: [trendsagi.com/api-docs/reference](https://trendsagi.com/api-docs/reference).

## Also from TrendsAGI

- Python client, agent tools and a local MCP server: `pip install trendsagi`
- Hosted MCP server for Claude, ChatGPT, Grok and Cursor: `https://api.trendsagi.com/mcp` ([setup](https://trendsagi.com/mcp))

Source: [github.com/TrendsAGI/TrendsAGI](https://github.com/TrendsAGI/TrendsAGI/tree/main/npm). MIT licensed.
