"""Long-form data reports written in markdown (content/reports/*.md), served at /reports/<slug>/."""
import json, re
from pathlib import Path

from render import SITE, breadcrumbs, e, page

REPORTS_DIR = Path(__file__).resolve().parent.parent / "content" / "reports"


def load_reports():
    out = []
    for f in sorted(REPORTS_DIR.glob("*.md")):
        text = f.read_text()
        m = re.match(r"<!--\s*(\{.*?\})\s*-->\s*", text, re.S)
        if m:
            out.append({**json.loads(m.group(1)), "md": text[m.end():]})
    return out


def inline(s):
    s = e(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    return re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+|/[^)\s]*)\)", r'<a href="\2">\1</a>', s)


def markdown(md):
    """The small subset the reports use: headings, paragraphs, bullet and numbered lists, tables."""
    out, lines, i = [], md.split("\n"), 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            i += 1
        elif ln.startswith("#"):
            n = len(ln) - len(ln.lstrip("#"))
            out.append(f"<h{n}>{inline(ln[n:].strip())}</h{n}>")
            i += 1
        elif ln.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            head, body = rows[0], [r for r in rows[2:]]
            out.append("<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body) + "</tbody></table>")
        elif re.match(r"(- |\d+\. )", ln):
            tag = "ul" if ln.startswith("- ") else "ol"
            items = []
            while i < len(lines) and re.match(r"(- |\d+\. )", lines[i]):
                items.append(re.sub(r"^(- |\d+\. )", "", lines[i]))
                i += 1
            out.append(f"<{tag}>" + "".join(f"<li>{inline(x)}</li>" for x in items) + f"</{tag}>")
        else:
            para = []
            while i < len(lines) and lines[i].strip() and not re.match(r"(#|\||- |\d+\. )", lines[i]):
                para.append(lines[i])
                i += 1
            out.append(f"<p>{inline(' '.join(para))}</p>")
    return "\n".join(out)


def report_page(cfg, r):
    path = f"/reports/{r['slug']}/"
    crumb_html, crumb_ld = breadcrumbs(cfg, [("Home", "/"), ("State of MCP", "/reports/state-of-mcp/"), (r["title"], "")])
    article = {"@context": "https://schema.org", "@type": "Article", "headline": r["title"], "description": r["description"],
               "dateModified": r["updated"], "license": "https://creativecommons.org/licenses/by/4.0/",
               "author": {"@type": "Organization", "name": SITE, "url": cfg["site_url"] + "/"},
               "publisher": {"@type": "Organization", "name": SITE}, "mainEntityOfPage": cfg["site_url"] + path}
    body = f"""{crumb_html}<article class="prose"><h1>{e(r['title'])}</h1><p class="muted">Updated {e(r['updated'])}</p>
{markdown(r['md'])}
<h2>Cite this</h2><pre><code>Agents Index, "{e(r['title'])}", {e(r['updated'])}. {e(cfg['site_url'])}{path}</code></pre></article>"""
    return page(cfg, path, r["title"], r["description"], body, ld=(article, crumb_ld))
