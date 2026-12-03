#!/bin/bash
# Daily refresh: registry -> probes -> static site -> deploy.
# Runs on the Mac mini via launchd (~/Library/LaunchAgents/org.agentsindex.daily.plist).
set -uo pipefail
cd "$(dirname "$0")/.."
LOG=~/seo-reports/agentsindex/daily.log
exec >> "$LOG" 2>&1
echo "===== $(date) ====="

# launchd's PATH has no node: npx lives under nvm, so the deploy step died with
# "npx: command not found" on the first two scheduled runs. Use the newest installed version.
NODE_BIN=$(ls -d "$HOME"/.nvm/versions/node/*/bin 2>/dev/null | sort -V | tail -1)
export PATH="${NODE_BIN:+$NODE_BIN:}/opt/homebrew/bin:/usr/local/bin:$PATH"
command -v npx >/dev/null || { echo "npx not found on PATH, cannot deploy"; exit 1; }
# launchd has no proxy; reuse the one ~/claude.sh uses on this machine (read only).
PROXY=$(sed -n 's/^PROXY="\(.*\)"/\1/p' ~/claude.sh)
export http_proxy=$PROXY https_proxy=$PROXY HTTP_PROXY=$PROXY HTTPS_PROXY=$PROXY
export no_proxy=localhost,127.0.0.1 NO_PROXY=localhost,127.0.0.1
export SITE_URL="${SITE_URL:-$(cat site_url.txt 2>/dev/null || echo https://agentsindex.org)}"

curl -sfL -m 300 -o data/tranco.zip https://tranco-list.eu/top-1m.csv.zip && unzip -o -q data/tranco.zip -d data || echo "tranco refresh failed, keeping old list"
python3 scripts/fetch_registry.py || { echo "fetch failed"; exit 1; }
python3 scripts/probe.py || { echo "probe failed"; exit 1; }
# First-seen dates and GitHub stars feed the New / Popular badges; a failure keeps yesterday's data.
( set -a; . ~/.config/freellm/github.env; set +a; python3 scripts/signals.py ) || echo "signals failed, keeping old data"
"$HOME/.local/bin/uv" run -q --with google-auth --with requests python3 scripts/search_pages.py || echo "search pages refresh failed, keeping old list"
python3 scripts/build.py || { echo "build failed"; exit 1; }
npx wrangler deploy || { echo "deploy failed"; exit 1; }
# New sitemap URLs to IndexNow (Bing etc.); history in ~/seo-reports/agentsindex/indexnow.json.
# The site is fetched directly: the proxy has cached a stale NXDOMAIN for the new domain before.
no_proxy="agentsindex.org,$no_proxy" NO_PROXY="agentsindex.org,$NO_PROXY" python3 ~/bin/indexnow_submit.py agentsindex 2>&1 | tail -3
echo "github flag: profile $(curl -s -o /dev/null -w '%{http_code}' -m 20 https://github.com/joeytang) (404 = still hidden, 200 = lifted)"
echo "paypal live: $(python3 scripts/paypal_check.py 2>&1 | tail -1)"
python3 scripts/workers_usage.py 2>&1 | tail -2
echo "open submissions:"; python3 scripts/submissions.py || echo "submissions check failed"
echo "done $(date)"
