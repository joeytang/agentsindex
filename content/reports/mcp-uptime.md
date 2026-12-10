<!-- {"slug": "mcp-uptime", "title": "We probed every remote MCP server in the official registry daily for two weeks. Here's what breaks.", "description": "Two weeks of daily probes of 59,786 remote MCP registry entries: 88.6% answer, 9.5% never answered our prober, 7.4% flapped. Entry and host-level numbers, with the limits stated.", "updated": "2026-12-10"} -->

Data as of 2026-12-10, covering the last 14 daily probes (about two weeks, up to 2026-12-09). The official MCP Registry lists 85,934 servers, and 60,225 of them declare a remote (hosted) endpoint. For [Agents Index](https://agentsindex.org) we probe those endpoints daily, so we can say something concrete about what answers. One caveat first: it is what answers our prober, from one location, without credentials.

Short version: most endpoints answer, about one in nine does not answer our prober, and a smaller group flaps in and out. Details below, with the unit of every number stated.

## What we probed

Each day our probe sends an endpoint a standard MCP `initialize` request followed by `tools/list`. It never calls a tool. Each endpoint gets one try with a 12-second timeout, from one location, with no credentials. The full rules are on the [methodology page](https://agentsindex.org/methodology/).

We do not probe every one of the 60,225 registry entries that declare a remote. We probe 59,786 entries: 59,741 from the registry plus 45 hand-approved submitted entries that are not in the registry. The other 485 registry entries have no probeable URL (not https, or a templated URL with placeholders). When an entry lists several remotes we try at most the first three and keep the best result.

Two units appear in this article, and every number says which one it uses:

- **Entry**: one registry entry with its probed endpoint. This is the default unit.
- **Host**: one unique hostname. The 59,786 entries sit on 46,395 hosts, and 11,306 entries are on hosts that carry 10 or more entries. A host counts as answering if at least one of its entries answers.

Statuses are:

- **online**: handshake completed and tools listed, no sign-in needed.
- **auth**: the endpoint answered, but with a demand for OAuth or an API key (typically a 401). It answered; it just did not let us in.
- **down**: no valid MCP answer, from our prober. This includes timeouts, DNS and TLS errors, 404s, rate limits (429) and other refusals.

### The history window

Our history file keeps only the last 14 results per endpoint, so everything about stability covers at most 14 probes. For most endpoints those are the 14 daily runs from 2026-11-25 to 2026-12-09: that window spans 15 calendar days, and there was no run on 2026-12-03. Before 2026-11-25 only about 200 endpoints were probed per day, so earlier days are not used. For anything about stability I use the 48,972 entries that have a result on each of those 14 distinct days and are still probed today. Where an endpoint has two results on the same day (178 entries; in 6 of them the two results disagreed), we keep the later one. This is two weeks of data, not a long-term uptime record.

## Do the endpoints answer?

Our latest probe holds results for 59,786 entries:

| Status | Entries | Share |
|---|---|---|
| online, no sign-in | 34,119 | 57.1% |
| auth required | 18,852 | 31.5% |
| down | 6,815 | 11.4% |

So 88.6% of entries answer in some form. "Answer" includes auth-required responses, so it does not mean you can use the server without an account. By host the picture is almost the same: of 46,395 hosts, 41,211 (88.8%) have at least one answering entry and 5,184 (11.2%) have none. Hosts by best status: 25,605 (55.2%) have an open entry, 15,606 (33.6%) answer only with auth, and 5,184 (11.2%) are down.

Among the 18,852 auth entries, 16,944 point to OAuth and 1,826 to an API key (82 are unclassified). Auth is the norm for servers that act on your account, so a 401 on its own is not a failure of the server.

Among answering entries, the median handshake took 1,158 ms and the 90th percentile 2,050 ms. Open and auth entries are about the same speed (1,168 ms and 1,132 ms medians).

## Why the 6,815 down entries are down

The most common reasons, from what the endpoint sent back to our prober (entries):

- HTTP 404: 1,862
- No response, DNS/TLS/connection error: 1,606
- HTTP 429, rate limited: 1,063
- No response, timeout: 405
- HTTP 200 that is not an MCP response: 335
- HTTP 503: 293
- HTTP 400: 277
- HTTP 502: 238
- HTTP 402: 165
- HTTP 405: 136

A 404 or a connection-level error accounts for 3,468 of the 6,815, or 50.9%. That share mixes two different things: 404s (the URL is gone) and DNS/TLS/connection errors (the host is gone, or not reachable from us). It is a little over half, not an overwhelming majority, and it does not by itself prove the servers are dead. A plausible explanation is that people publish a listing, later take the deployment down, and never deprecate the registry entry; we have not verified that. The 429s and 402s are partly our own doing, because we are one client hitting many hosts, so treat them as an upper bound on real access trouble.

## What flaps

Looking at the 48,972 entries with a result on each of the 14 days (entries, not hosts):

- 40,677 (83.1%) were never down.
- 4,656 (9.5%) never answered our prober on any check.
- 3,639 (7.4%) were both up and down at some point.

At host level, using the 37,464 hosts those entries sit on: 31,434 hosts (83.9%) had no down check on any of their entries, 3,736 (10.0%) had every entry down on every check, and 2,294 (6.1%) were in between.

"Never answered our prober" is not the same as dead. For the 4,656 entries, the latest probe returned:

- DNS/TLS/connection error: 1,352
- HTTP 404 or 410: 1,246
- HTTP 429, rate limited: 810
- HTTP 5xx: 532
- Other HTTP 3xx/4xx: 427
- HTTP 200 that is not an MCP response: 119
- HTTP 402: 106
- Timeout: 64

Some of these (the 429s, the 402s, and some of the other 4xx) may be servers that work for other clients but refuse or throttle our single prober. 404s and connection errors are the strongest sign of a missing deployment. We did not test from a second location.

Of the 3,639 flappers, 2,820 were up on their first check and later went down at least once, 1,436 were down on the final day, and 574 changed state four or more times (the median is two changes). Across the whole 48,972-entry set the average entry was answering on 88.5% of its checked days, and 8,295 entries were below 99%.

### Auth versus open

To avoid looking only at survivors, I group all 48,972 entries by the status they showed when they answered (their most common non-down status), regardless of how they ended the window. Of 29,129 entries that answered as open, 2,973 (10.2%) were down at least once. Of 15,187 that answered as auth, 666 (4.4%) were. 272 entries switched between open and auth and are grouped by whichever they showed more often. The 4,656 entries that never answered are in neither group. So auth-required entries were down less often in these two weeks. This is a correlation only, and we did not test why.

## Tool lists

Among the 34,119 open entries, the median tool count is 7 and the 90th percentile is 31. 387 answer but list no tools at all, and 1,215 list exactly one. Our probe keeps at most 80 tools per server, and 521 entries hit that cap, so large numbers should be read as "at least 80". Every tool definition is text a model has to read, so 80 or more tools is a real context cost. These are per-entry figures.

## Bulk publishing

The registry has 52,801 publisher namespaces. The five biggest account for 11,940 of the 85,934 entries (13.9%): `io.github.mrfentmen` (4,383, none with a remote endpoint), `io.github.sadri-dridi` (2,366), `io.github.pipeworx-io` (2,144), `io.usefulapi` (1,927) and `io.github.mcp-dir` (1,120).

The pattern is many near-identical entries behind one host, which is why entry counts overstate how many independent servers there are. The 2,366 sadri-dridi entries sit on 2 hosts, the 2,144 pipeworx-io entries on 1 (`gateway.pipeworx.io`), and the 1,890 entries on `mcp.apify.com` on 1. `io.usefulapi` is the opposite: 1,927 entries on 1,927 hosts. Quality varies: `io.github.mcp-dir` has 1,120 entries on one host and 395 of them are down. Across the 19 namespaces with at least 100 entries each (10,864 entries, 18.2% of all probed, on 3,322 hosts), 81.7% of entries answer, compared with 90.1% for everyone else.

## First-party endpoints: a nuance

The obvious advice is "use the vendor's own endpoint". We match the entry's hostname against its namespace domain (for example, `com.example/...` served from `example.com`). Because bulk publishers distort this comparison, I report it both ways.

All entries, as first computed: 36,800 match and 90.1% answer. Where the host differs (1,806 entries) it is 93.2%, and for the 21,180 under `io.github.*` it is 85.6%.

Excluding the 19 namespaces with 100 or more entries and every host that carries 100 or more entries (12,646 entries removed, 47,140 left): 33,328 matching entries answer 91.4% (30,816 hosts, 91.7%), 1,368 entries on a different host answer 91.1% (1,237 hosts, 90.6%), and 12,444 `io.github.*` entries answer 85.1% (11,365 hosts, 85.2%). Once bulk publishers are out, matching and non-matching hosts are indistinguishable (91.4% against 91.1%), so first-party hosting is not an uptime signal in this data. Its value is accountability: the registry verifies that the publisher controls the domain or GitHub account, so you know whose server you are connecting to. The `io.github.*` entries answer about six points less often.

## Practical takeaways

1. **Check history, not a single ping.** 7.4% of entries with a full 14 days of data both failed and succeeded. A one-time test tells you little.
2. **Do not read a 401 as a verdict either way.** 31.5% of entries require sign-in and OAuth is the dominant method (16,944 versus 1,826 API-key entries). A 401 shows the server is there and speaks HTTP; it does not show that the MCP handshake or the tools work behind the login.
3. **Prefer a publisher you can name.** The registry's namespace check ties a listing to a domain or GitHub account; bulk-published entries behind a shared host are weaker evidence.
4. **Watch tool count.** The median open server has 7 tools; dozens cost context.
5. **Expect about one second of handshake latency.** The median is 1,158 ms and the 90th percentile 2,050 ms.
6. **Start from curated lists when you can.** We keep hand-checked ones, such as [developer MCP servers](https://agentsindex.org/best/developer-mcp-servers/) and [browser automation MCP servers](https://agentsindex.org/best/browser-automation-mcp-servers/), each with live status from the same daily probe. The full census is in the [State of MCP report](https://agentsindex.org/reports/state-of-mcp/).

Data: Agents Index (agentsindex.org), CC BY 4.0.
