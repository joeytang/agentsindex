# Agents Index

An open index of AI agents and MCP servers, checked and ranked by evidence.

- Listings come from the [official MCP Registry](https://registry.modelcontextprotocol.io).
- Every remote endpoint is probed daily with MCP `initialize` + `tools/list` (no tool calls).
- Rankings use a published evidence score. Nobody can pay for position.

## List or claim your agent

Publish to the official MCP Registry and your agent appears after the next daily refresh.
To claim or correct a listing, [open an issue](https://github.com/joeytang/agentsindex/issues/new).

## How it is built

```
python3 scripts/fetch_registry.py   # data/registry.json
python3 scripts/probe.py            # data/probes.json, data/history.json
python3 scripts/build.py            # static site in public/
npx wrangler deploy                 # Cloudflare Worker + static assets
```

`src/worker.ts` serves the JSON API (`/api/search`, `/api/agents`, `/api/agent/:id`, `/api/categories`)
and a stateless MCP endpoint at `/mcp` with `search_agents`, `get_agent` and `list_categories`.

Data is CC BY 4.0. Code is MIT.
