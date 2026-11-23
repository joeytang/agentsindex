"""Keyword classifier: one primary category + up to 3 secondary, from name/description/tool names."""
import re

# slug, display name, one-line blurb, keywords (lowercase, matched on word boundaries; '*' suffix = prefix match)
CATEGORIES = [
    ("image-video", "Image & Video", "Generate, edit and upscale images and videos.",
     "image* video* photo* picture* diffusion flux midjourney upscal* thumbnail animation render* sora veo kling seedance dall-e"),
    ("audio-voice", "Audio, Voice & Music", "Speech, transcription, text-to-speech, music and podcasts.",
     "audio speech voice* tts transcri* podcast music song* elevenlabs whisper sound*"),
    ("web-search", "Web Search & Scraping", "Search the web, crawl sites and extract page content.",
     "search* scrap* crawl* serp google bing duckduckgo extract* webpage* website*"),
    ("browser", "Browser Automation", "Drive a real browser: click, fill forms, take screenshots.",
     "browser* playwright puppeteer selenium headless screenshot*"),
    ("developer", "Developer Tools", "Code, repositories, CI, issue trackers and documentation for developers.",
     "github gitlab git code* repo* repositor* pull developer* ide sdk compiler lint* debug* npm pypi api-docs documentation kernel linux kconfig terminal shell cli"),
    ("cloud", "Cloud & DevOps", "Cloud platforms, containers, deployments, monitoring and logs.",
     "aws azure gcp cloud* kubernetes k8s docker deploy* serverless terraform infra* devops monitor* observability log* cloudflare vercel netlify"),
    ("data", "Databases & Data", "Query databases, warehouses and spreadsheets.",
     "database* sql postgres* mysql mongo* sqlite supabase bigquery snowflake warehouse redis query* dataset* spreadsheet* airtable csv"),
    ("analytics", "Analytics & BI", "Dashboards, metrics, product and web analytics.",
     "analytic* dashboard* metric* bi kpi report* mixpanel amplitude ga4 posthog tableau"),
    ("finance", "Finance & Payments", "Payments, invoicing, accounting, banking and market data.",
     "payment* invoice* accounting bank* stripe paypal financ* stock* trading tax* expense* ledger quickbooks"),
    ("crypto", "Crypto & Web3", "Blockchains, wallets, tokens and on-chain data.",
     "crypto* blockchain* web3 wallet* token* ethereum solana bitcoin defi nft onchain on-chain hyperliquid perps usdc x402 dex polymarket stablecoin*"),
    ("marketing", "Marketing & SEO", "SEO, ads, campaigns, email marketing and content.",
     "seo marketing ads advertis* campaign* newsletter* backlink* keyword* adwords"),
    ("sales", "Sales & CRM", "CRM records, leads, prospecting and outreach.",
     "crm sales lead* prospect* hubspot salesforce pipedrive outreach deal*"),
    ("support", "Customer Support", "Help desks, tickets and customer conversations.",
     "support ticket* helpdesk zendesk intercom freshdesk customer*"),
    ("productivity", "Productivity & Docs", "Notes, documents, calendars, tasks and files.",
     "note* notion document* docs calendar* task* todo file* drive dropbox obsidian confluence wiki pdf* word excel contacts outlook microsoft office"),
    ("communication", "Communication", "Email, chat and messaging apps.",
     "email* gmail mail slack discord telegram whatsapp sms chat* messag* teams"),
    ("project", "Project Management", "Issues, sprints, boards and roadmaps.",
     "project* jira linear asana trello sprint* kanban roadmap* issue*"),
    ("ecommerce", "E-commerce & Shopping", "Stores, products, orders and shopping.",
     "ecommerce e-commerce shop* store* product* order* cart shopify amazon woocommerce retail"),
    ("travel", "Travel, Maps & Places", "Maps, routes, flights, hotels and local places.",
     "travel* flight* hotel* map* geocod* route* location* places airbnb trip*"),
    ("health", "Health & Life Sciences", "Medical, clinical, fitness and biology data.",
     "health* medical clinic* patient* fhir drug* pharma* biolog* gene genes genetic* genom* protein* fitness nutrition"),
    ("legal", "Legal & Compliance", "Contracts, regulations, compliance and policy.",
     "legal law* contract* compliance regulat* court* patent* gdpr policy"),
    ("hr", "HR & Recruiting", "Hiring, candidates, payroll and people ops.",
     "recruit* hiring candidate* resume* job* hr payroll employee*"),
    ("research", "Research & Knowledge", "Papers, encyclopedias, knowledge bases and docs search.",
     "research* paper* arxiv academic* scholar* wikipedia knowledge* citation* science*"),
    ("security", "Security", "Vulnerability scanning, threat intel and identity.",
     "security secur* vulnerab* threat* malware pentest auth0 identity siem cve"),
    ("design", "Design & UI", "Design files, UI components and visual assets.",
     "design* figma ui ux component* icon* font* canva"),
    ("social", "Social Media", "Posting, monitoring and analysing social platforms.",
     "social twitter x.com tiktok instagram linkedin reddit youtube facebook bluesky"),
    ("news", "News & Content", "News feeds, blogs, RSS and publishing.",
     "news rss blog* article* publish* cms wordpress content"),
    ("real-estate", "Real Estate", "Property listings, valuations and housing data.",
     "real-estate realestate property propert* housing mortgage rent*"),
    ("open-data", "Government & Open Data", "Public datasets, weather, statistics and government records.",
     "government open-data census weather climate statistic* public-data gov"),
    ("memory", "Memory & RAG", "Long-term memory, vector stores and retrieval for agents.",
     "memory memories rag vector* embedding* retriev* semantic"),
    ("agents", "Agents & Orchestration", "Agent platforms, LLM gateways, workflows and multi-agent tools.",
     "agent* llm* workflow* orchestrat* prompt* model* gpt claude openai anthropic multi-agent"),
    ("automation", "Automation & Integrations", "Connect apps, webhooks and no-code automation.",
     "automat* integrat* zapier make.com n8n webhook* ifttt connector*"),
]
OTHER = ("other", "Other", "Agents and servers that don't fit a single category yet.")
BY_SLUG = {c[0]: c for c in CATEGORIES} | {OTHER[0]: OTHER + ("",)}

_PATTERNS = []
for slug, _, _, kws in CATEGORIES:
    parts = [re.escape(k[:-1]) + r"\w*" if k.endswith("*") else re.escape(k) for k in kws.split()]
    _PATTERNS.append((slug, re.compile(r"\b(?:" + "|".join(parts) + r")\b")))


def classify(name, title, description, tool_names):
    """Return (primary, [secondary...]). Description and title weigh more than tool names."""
    head = f"{title} {description} {name.split('/')[-1]}".lower().replace("_", " ")
    tools = " ".join(tool_names).lower().replace("_", " ")
    scores = {}
    for slug, pat in _PATTERNS:
        s = 3 * len(pat.findall(head)) + len(pat.findall(tools))
        if s:
            scores[slug] = s
    if not scores:
        return OTHER[0], []
    ranked = sorted(scores, key=lambda k: (-scores[k], k))
    # "agents" matches almost everything that mentions AI; only primary if nothing else is strong
    if ranked[0] == "agents" and len(ranked) > 1 and scores[ranked[1]] >= scores["agents"] * 0.5:
        ranked = ranked[1:] + ["agents"]
    return ranked[0], ranked[1:4]
