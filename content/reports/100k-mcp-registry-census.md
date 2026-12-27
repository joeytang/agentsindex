<!-- {"slug": "100k-mcp-registry-census", "title": "The Official MCP Registry Passed 100,000 Servers: What Probing 76,408 Endpoints Reveals", "description": "Census of 105,594 official MCP Registry entries and 76,408 daily endpoint probes (2026-12-26 UTC snapshot): 89.7% answer, 18.9% come from 37 bulk namespaces, and 6.0% flapped over 14 days.", "updated": "2026-12-27"} -->

Data from our 2026-12-26 UTC snapshot (published 2026-12-27). In late December 2026 the [official MCP Registry](https://registry.modelcontextprotocol.io) crossed 100,000 active latest-version server entries. Today our snapshot holds **105,594** servers across **65,822** distinct publisher namespaces — up **19,660 servers (+22.9%)** and **13,021 namespaces (+24.7%)** from the **85,934** servers we measured 17 days earlier on [2026-12-10](/reports/mcp-uptime/).

Headline counts alone are misleading, though. Because [Agents Index](https://agentsindex.org) probes every remote endpoint each day, we can separate active servers from bulk-published wrappers and dead deployments. One caveat up front: all reachability numbers reflect what answered our single prober, from one location, without credentials, within a 12-second timeout.

## How fast the registry grew in late 2026

Looking at the latest-version `publishedAt` month across all 105,594 active entries:

| Month | Latest-version entries |
|---|---|
| 2026-07 | 3,020 |
| 2026-08 | 5,151 |
| 2026-09 | 8,797 |
| 2026-10 | 14,283 |
| 2026-11 | 26,053 |
| 2026-12 (through Dec 26 UTC) | 39,947 |

By week of earliest version `publishedAt` from the official registry's version history (`first_seen.json`, covering all 107,326 names including 1,733 later deprecated/deleted), new server names ran between **5,683** and **8,745** per week over the last six weeks (peaking at **8,745** in the week of 2026-12-14, and **7,299** through Dec 26 in the partial week starting 2026-12-21; restricted to the 105,594 currently active entries, the six-week range is **5,553**–**8,697**, with **7,278** in the partial week of Dec 21).

Most of that growth is remote (hosted) servers rather than local CLI packages:

- **Remote endpoints declared**: **76,866** entries (**72.8%** of the registry), up **16,641 (+27.6%)** from 60,225 on Dec 10.
- **Local packages only**: **27,960** entries (**26.5%**). Across all package declarations (including servers that declare both a remote and a package), **npm** leads with **23,845**, followed by **pypi** (**6,952**), **mcpb** (**3,781**), **oci** (**3,030**), **cargo** (**239**), and **nuget** (**231**).
- **Neither remote nor package declared**: **768** entries (**0.7%**).
- **Remote transports**: **78,185** `streamable-http` declarations vs **1,176** legacy `sse` (**98.5%** Streamable HTTP across 79,361 declarations, since some servers declare multiple remotes).

## Live probe results across 76,408 endpoints

Of the 76,866 registry entries that declare a remote, **76,294** have a probeable HTTPS URL (all **572** unprobed entries use HTTPS URLs containing `{...}` templated placeholders; zero use non-HTTPS). Together with **114** hand-approved submissions not in the official registry, our latest probe covers **76,408** remote entries across **58,886** unique hostnames.

| Status | Probed entries | Entry share | Unique hosts (best status) | Host share |
|---|---|---|---|---|
| `online` (handshake + tools, no sign-in) | 44,568 | 58.3% | 33,535 | 56.9% |
| `auth` (answered; OAuth or API key required) | 23,951 | 31.3% | 19,472 | 33.1% |
| `down` (no valid MCP answer) | 7,889 | 10.3% | 5,879 | 10.0% |
| **Total** | **76,408** | **100%** | **58,886** | **100%** |

Key observations from the latest run:

- **89.7%** of probed entries (**68,519 / 76,408**) and **90.0%** of unique hosts (**53,007 / 58,886**) answered our prober — slightly higher than the 88.6% entry / 88.8% host rate on Dec 10.
- **Auth is overwhelmingly OAuth**: among the 23,951 `auth` entries, **21,586** point to OAuth, **2,277** require an API key, and **88** are unclassified.
- **Probe latency**: across all 68,519 answering entries (`initialize` for Streamable HTTP, `server/discover` for 99 stateless 2026-07-28 endpoints, and HTTP `GET` read for 414 SSE endpoints), median response time is **1,049 ms** and p90 is **1,735 ms** (**1,056 ms** median for open endpoints, **1,037 ms** for auth-required endpoints).
- **Tool surface area**: across the 44,568 open servers, we catalogued **537,898** tools (capped at 80 tools per server). Median tool count is **7** and p90 is **31**; **118** Streamable HTTP open servers returned 0 tools (another **355** open entries are SSE endpoints where our probe checks reachability without calling `tools/list`), **2,080** expose exactly 1 tool, and **624** hit our 80-tool cap.

## Why 105,594 entries is not 105,594 independent products

The registry is sharply bimodal:

- **59,895** of the 65,822 namespaces (**91.0%**) publish exactly **1** server.
- At the other end, **210** namespaces publish more than 20 servers each (**26,429** entries, **25.0%** of the registry), and just **37** namespaces with 100+ servers account for **19,907** entries (**18.9%**).
- At the host level, **157** hostnames carry 10 or more probed entries each, accounting for **14,617** entries (**19.1%** of all probed endpoints). The largest single hostnames by probed entries are `mcp.apify.com` (**2,528** probed entries; 2,613 registry remote declarations including secondary remotes), `agent-observatory-sensor.nolimit-observatory.workers.dev` (**2,365**), `gateway.pipeworx.io` (**2,274**), and `api.mcp.ai` (**1,131**).

The ten largest publisher namespaces account for **15,693** entries (**14.9%** of the registry):

| Publisher namespace | Registry entries |
|---|---|
| `io.github.mrfentmen` | 4,409 |
| `io.github.sadri-dridi` | 2,366 |
| `io.github.pipeworx-io` | 2,274 |
| `io.usefulapi` | 2,082 |
| `io.github.mcp-dir` | 1,129 |
| `io.github.CloudCorpRecords` | 1,047 |
| `io.github.theluckystrike` | 869 |
| `app.apick` | 650 |
| `dev.cotlet` | 492 |
| `io.github.Evozim` | 375 |

Bulk namespaces also break more often: across the 37 namespaces with 100+ registry entries (**13,141** probed entries; 9 of those 37 namespaces are local-only with zero probed endpoints), **83.6%** (**10,986**) answered our probe, compared with **90.9%** (**57,533 / 63,267**) for all other probed entries. This is why [Agents Index's methodology](/methodology/) caps each publisher at 20 listed servers and applies a bulk-publishing penalty in the evidence score.

## Why 7,889 remote endpoints failed our probe

| Failure bucket | Probed entries | Share of down |
|---|---|---|
| No HTTP response (timeout, DNS, or TLS failure) | 2,498 | 31.7% |
| Endpoint gone (HTTP 404 / 410) | 2,047 | 25.9% |
| Rate limited (HTTP 429) | 1,417 | 18.0% |
| Server error (HTTP 5xx) | 993 | 12.6% |
| Rejected the MCP request (other 4xx) | 414 | 5.2% |
| HTTP 200, but not an MCP response | 236 | 3.0% |
| Payment required (HTTP 402) | 216 | 2.7% |
| Redirect instead of an answer (HTTP 3xx) | 66 | 0.8% |
| Other | 2 | <0.1% |

Together, network/TLS/timeout failures and 404/410 responses make up **4,545** of the **7,889** failures (**57.6%**). Rate limits (429) and payment gates (402) may still work for authenticated or lower-rate clients and should be read as upper bounds on breakage from our single prober.

## 14-day stability (2026-12-13 to 2026-12-26)

Our history file retains the last 14 daily checks per endpoint. Across the **62,894** currently probed entries that have a recorded check on every contiguous day from 2026-12-13 through 2026-12-26:

- **53,559** (**85.2%**) answered on all 14 days (never down).
- **5,583** (**8.9%**) never answered our prober on any of the 14 days.
- **3,752** (**6.0%**) flapped (answered on some days and failed on others).

Over the contiguous 7-day window from 2026-12-20 through 2026-12-26 (**70,193** tracked entries), **61,417** (**87.5%**) answered every day, **6,278** (**8.9%**) were down every day, and **2,498** (**3.6%**) changed state at least once.

## What this means if you ship an MCP server

Publishing to the official registry now drops your server into a pool of over 105,000 entries, where bulk wrappers compete for the same search keywords. Three practical steps keep a production server discoverable:

1. **Keep your handshake fast and clean.** Return a valid `initialize` + `tools/list` response (or a standards-compliant OAuth `401` with `WWW-Authenticate` metadata) on your own verified domain.
2. **Claim your listing for free.** Check your server's live probe history on [Agents Index](/search/) and [claim your page](/submit/#claim) from your domain or GitHub repository to unlock the Partner badge, fix category tags, and receive monthly search and probe reports.
3. **Need launch visibility?** Rankings stay strictly evidence-based, but verified servers and AI tools can book a labeled [Fast-track review ($29) or Sponsored placement ($99 one-time)](/advertise/) on the homepage and category top slots without touching the ranking.

The live daily census is updated automatically at [State of MCP servers](/reports/state-of-mcp/), and the compact index is available under CC BY 4.0 via `/api/agents` or our remote MCP endpoint at `https://agentsindex.org/mcp`.
