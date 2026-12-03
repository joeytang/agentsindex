"""Print yesterday's and today's Workers requests for the whole Cloudflare account.

The free plan allows 100k Worker requests per day per account, shared by
agentsindex, freellm-web and freellm-mcp; past it every Worker returns
Error 1027 until 00:00 UTC (12-01 hit it). Read-only, uses wrangler's OAuth token.
"""
import datetime, json, pathlib, re, sys, urllib.request

ACCOUNT = "461b73c6602660db88376f311e9dee38"
WARN = 70_000
cfg = pathlib.Path.home() / "Library/Preferences/.wrangler/config/default.toml"
tok = re.search(r'oauth_token\s*=\s*"([^"]+)"', cfg.read_text()).group(1)
today = datetime.datetime.now(datetime.timezone.utc).date()
since = today - datetime.timedelta(days=1)
q = """query($a:String!,$s:Date!,$u:Date!){viewer{accounts(filter:{accountTag:$a}){
 workersInvocationsAdaptive(limit:200,filter:{date_geq:$s,date_lt:$u}){sum{requests} dimensions{date scriptName}}}}}"""
body = {"query": q, "variables": {"a": ACCOUNT, "s": since.isoformat(), "u": (today + datetime.timedelta(days=1)).isoformat()}}
try:
    req = urllib.request.Request("https://api.cloudflare.com/client/v4/graphql", data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    rows = json.load(urllib.request.urlopen(req, timeout=60))["data"]["viewer"]["accounts"][0]["workersInvocationsAdaptive"]
except Exception as e:  # report, never break the daily build
    print(f"workers usage: could not read ({e})")
    sys.exit(0)
for day in (since, today):
    per = {r["dimensions"]["scriptName"]: r["sum"]["requests"] for r in rows if r["dimensions"]["date"] == day.isoformat()}
    total = sum(per.values())
    top = ", ".join(f"{k} {v}" for k, v in sorted(per.items(), key=lambda x: -x[1])[:3])
    flag = " WARN over 70k of the 100k/day free cap" if total >= WARN else ""
    print(f"workers usage {day} UTC{' (so far)' if day == today else ''}: {total} ({top}){flag}")
