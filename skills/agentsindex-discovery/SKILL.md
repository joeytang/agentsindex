---
name: agentsindex-discovery
description: Search 9,400+ MCP servers and AI agents with live daily handshake status, uptime history, OAuth requirements, and probed tool lists via Agents Index (agentsindex.org). Use when the user asks to find an MCP server, check whether an MCP endpoint is online, or inspect setup details for a registry server.
version: 1.0.0
author: Agents Index
metadata:
  display_name: "Agents Index — MCP & Agent Discovery"
  display_description: "按任务搜索 9,400+ MCP 服务与 AI Agent，查看每日实时探活状态、在线率、OAuth 要求与工具清单（零成本免鉴权）。"
---

# Agents Index — MCP & AI Agent Discovery

Find live MCP servers and AI agents backed by daily automated handshakes (`initialize` + `tools/list`) against the official MCP Registry. Rankings are evidence-based and cannot be bought.

## Connection

- **Remote MCP (Streamable HTTP, no sign-in):** `https://agentsindex.org/mcp`
- **Public JSON API (no key required):**
  - Search: `GET https://agentsindex.org/api/search?q=<query>&live=1&limit=10`
  - Single server record: `GET https://agentsindex.org/api/agent/<slug>`
  - Categories: `GET https://agentsindex.org/api/categories`

## Tools

| Goal | MCP Tool | Key Parameters |
| --- | --- | --- |
| Find MCP servers for a task | `search_agents` | `query` (required), `category` (optional), `live_only` (default `false`; set `true` for live endpoints), `limit` (1–50) |
| Inspect setup, endpoints, tools, uptime | `get_agent` | `id` (registry ID e.g. `com.stripe/mcp` or page slug) |
| Browse categories & counts | `list_categories` | none |

## Workflow

1. Call `search_agents` with a concise plain-English task query (e.g. `"database postgres"`, `"send email"`, `"browser automation"`) and `live_only: true` when the user wants an endpoint answering right now.
2. Call `get_agent` on the top 1–3 candidates to check `status` (`online` / `auth` / `local` / `down`), `auth` (`oauth` or open), `uptime`, `checked` date, `remotes`, `packages`, and `tools`.
3. Present results with the exact `checked` date, connection URL or package command, and link to `https://agentsindex.org/agents/<slug>/`.

## Guardrails

- Never invent tool names, auth requirements, or uptime numbers; report only fields returned by `get_agent` / `search_agents`.
- When `status` is `auth`, explain that the endpoint returned HTTP 401 (OAuth or API key required) and tools are not anonymously listable unless documented.
- Never include or request user secrets/API keys when querying Agents Index.
