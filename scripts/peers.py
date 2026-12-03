"""How a listing compares with the others in its category, from our own probe data. Nobody else has these numbers,
so they are what makes an agent page more than a copy of the registry entry."""
from bisect import bisect_left, bisect_right

MIN_PEERS = 5  # below this a percentage says nothing


def category_stats(items):
    """Sorted score, latency and tool-count lists for one category, built once and shared by its pages."""
    live = [r for r in items if r["status"] in ("online", "auth")]
    return {"n": len(items),
            "latency": sorted(r["latency_ms"] for r in live if r["latency_ms"]),
            "tools": sorted(len(r["tools"]) for r in items if r["tools"])}


def peer_stats(r, stats):
    """{"n", "faster_pct", "more_tools_pct"} for one listing; None when the category is too small."""
    if stats["n"] < MIN_PEERS:
        return None
    out = {"n": stats["n"]}
    lat = stats["latency"]
    if r["latency_ms"] and r["status"] in ("online", "auth") and len(lat) >= MIN_PEERS:
        out["faster_pct"] = round(100 * (len(lat) - bisect_right(lat, r["latency_ms"])) / len(lat))
    tools = stats["tools"]
    if r["tools"] and len(tools) >= MIN_PEERS:
        out["more_tools_pct"] = round(100 * bisect_left(tools, len(r["tools"])) / len(tools))
    return out


def peer_sentence(r, p, category_label):
    """One plain sentence for the facts table and the FAQ."""
    parts = []
    if "faster_pct" in p:
        parts.append(f"responded faster than {p['faster_pct']}% of the live ones")
    if "more_tools_pct" in p:
        parts.append(f"offers more tools than {p['more_tools_pct']}% of those that list tools")
    if not parts:
        return ""
    return f"Among {p['n']:,} {category_label} listings, {r['title']} " + " and ".join(parts) + " (our probe, latest check)."
