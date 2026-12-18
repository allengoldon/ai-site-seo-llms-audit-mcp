# AI Site Readiness (`llms.txt`), Technical SEO, Tech Stack, Sitemap & TLS Auditor MCP

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-allengoldon-ai-site-seo-llms-audit-mcp-9c512325/badge.svg)](https://www.tensorblock.co/mcp/servers/github-allengoldon-ai-site-seo-llms-audit-mcp-9c512325)

**Quick Try (Zero-Clone):** `uvx --from git+https://github.com/allengoldon/ai-site-seo-llms-audit-mcp ai-site-seo-llms-audit-mcp --url modelcontextprotocol.io` *(add `--mcp` for stdio MCP, or `pip install git+https://github.com/allengoldon/ai-site-seo-llms-audit-mcp`)*

Audit any public website or domain for **AI-Readiness (`llms.txt` / `llms-full.txt` & AI crawler policies)**, **Technical SEO** (meta tags, OpenGraph, Twitter Cards, canonical, JSON-LD), **XML Sitemaps** (including `.xml.gz` & `<sitemapindex>`), **TLS Certificate Validity**, **HTTP Security Headers**, and **Technology Stack Fingerprints** — in a single zero-browser Apify Actor, standalone CLI, or **Model Context Protocol (MCP)** stdio server.

Built with 100% Python standard library networking (no Playwright, no headless browser bloat, no anti-bot bypass) for ultra-low memory usage and fast batch execution.

---

## Key Capabilities

- **AI Readiness (`llms.txt` & AI Crawler Policy):**
  - Inspects `/llms.txt` and `/llms-full.txt` per `llmstxt.org` conventions (H1 title, blockquote summary, H2 sections, Markdown links, word/token count).
  - Automatically detects **Soft-404 HTML traps** where SPAs return HTTP `200 OK` HTML for missing `/llms.txt` or `/robots.txt` routes.
  - Parses `/robots.txt` for 14 major AI & search crawlers (`GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `ClaudeBot`, `anthropic-ai`, `PerplexityBot`, `Perplexity-User`, `Google-Extended`, `Googlebot`, `Bingbot`, `CCBot`, `Applebot-Extended`, `Meta-ExternalAgent`, `Bytespider`).
- **Technical SEO & Structured Data:**
  - Checks `<title>`, `<meta name="description">`, `<meta name="viewport">`, `<html lang>`, `<link rel="canonical">`, `meta robots` / `X-Robots-Tag`, `H1`/`H2` hierarchy, and image `alt` coverage.
  - Parses `<script type="application/ld+json">` blocks (supporting `@graph`), extracts Schema.org `@type` values, and flags invalid JSON-LD syntax.
  - Audits OpenGraph (`og:*`) and Twitter Card (`twitter:*`) completeness.
- **XML Sitemap Probing:**
  - Discovers sitemaps from `robots.txt` `Sitemap:` directives or `/sitemap.xml`.
  - Supports `<urlset>`, `<sitemapindex>`, and `.xml.gz` compressed sitemaps with decompression-bomb and XML entity/DOCTYPE safeguards.
  - Optionally probes child sitemaps inside a `<sitemapindex>` and reports URL counts and latest `<lastmod>`.
- **TLS & HTTP Security Posture:**
  - Performs a verified TLS handshake against the resolved public IP (`CERT_REQUIRED`), reporting protocol (`TLSv1.3`/`TLSv1.2`), cipher, issuer, SAN count, and `days_until_expiry`.
  - Evaluates `Strict-Transport-Security` (HSTS `max-age`, `includeSubDomains`, `preload`), `Content-Security-Policy` (`frame-ancestors`), `X-Frame-Options`, `Referrer-Policy`, `X-Content-Type-Options`, and `Permissions-Policy`.
- **Technology Stack Fingerprinting:**
  - Deterministic multi-signal detection across HTTP headers, `<meta name="generator">`, DOM markers, and asset paths for **Next.js, React, Nuxt, Vue.js, Astro, SvelteKit, Remix, Angular, Tailwind CSS, WordPress, Shopify, Webflow, Ghost, Drupal, Framer, Cloudflare, Vercel, Netlify, AWS CloudFront, Fastly, GitHub Pages, Nginx, GTM, GA4, Plausible, PostHog**, and more.
- **0–100 Composite Score & `AUDIT_REPORT.md`:**
  - Computes dimension scores (`ai_readiness_score`, `technical_seo_score`, `security_tls_score`, `performance_hygiene_score`), overall `0–100` score, `A+`–`F` grade, and prioritized remediation cards.
- **SSRF-Hardened Networking:**
  - Blocks private/LAN/loopback/CGNAT/link-local/cloud-metadata IPs (`169.254.169.254`, RFC 1918, `::1`, `fc00::/7`, etc.), raw IP literals, internal suffixes (`.local`, `.internal`, `.localhost`), embedded URL credentials, non-80/443 ports, and unsafe redirects.
- **Exact Micro-USD PPE Ledger:**
  - Apify Pay-Per-Event (PPE) billing with `math.isfinite()` protection for Unlimited platform runs and graceful soft-stopping under finite budget caps.

---

## Pay-Per-Event (PPE) Pricing

| Event Name | Description | Unit Price (USD) |
| --- | --- | ---: |
| `apify-actor-start` | Charged once per Actor run initialization | `$0.005` |
| `site-audit-completed` | Charged per public site audited (HTML/SEO/JSON-LD, tech stack, TLS, headers, robots.txt, llms.txt, primary sitemap) | `$0.015` |
| `deep-probe-checked` | Charged per site when deep probes (`/llms-full.txt` and child sitemaps) run | `$0.005` |

Example 5-site full audit run: `$0.005 + 5 × ($0.015 + $0.005) = $0.105`.

---

## Input Configuration

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `urls` | stringList | `["https://modelcontextprotocol.io"]` | Public URLs or bare domains to audit. |
| `url` | string | `""` | Optional single URL/domain (merged with `urls`). |
| `includeDeepProbes` | boolean | `true` | Probe `/llms-full.txt` and child sitemaps on `<sitemapindex>`. |
| `maxChildSitemaps` | integer | `2` | Maximum child sitemaps to inspect per `<sitemapindex>` (`1`–`5`). |
| `maxSites` | integer | `10` | Maximum sites audited per run (`1`–`50`). |
| `timeoutSeconds` | integer | `15` | HTTP/TLS timeout per request in seconds (`3`–`60`). |
| `maxBudgetCents` | integer | `0` | Optional soft budget cap in US cents (`0` inherits Apify spending limit). |

---

## Output Artifacts

1. **Dataset (`items`):** One structured JSON record per site with `overall_score`, `grade`, sub-scores, `llms_txt`, `llms_full_txt`, `robots`, `sitemap`, `tls`, `security_headers`, `html_seo`, `tech_stack`, and `recommendations`.
2. **Key-Value Store `OUTPUT`:** Full JSON execution report with `average_score`, `billing`, and `sites`.
3. **Key-Value Store `AUDIT_REPORT.md`:** Executive Markdown report with scorecard table, detailed breakdowns, and prioritized fixes.

---

## Local CLI Usage

No third-party dependencies are required for local CLI or MCP mode (Python 3.9+ standard library only).

```bash
# Audit one or more public sites and print JSON summary
python3 -B -m src.main --urls "modelcontextprotocol.io,docs.apify.com"

# Generate an executive Markdown report and save both JSON + MD outputs
python3 -B -m src.main \
  --url "https://modelcontextprotocol.io" \
  --format markdown \
  --output-json ./out/audit.json \
  --output-md ./out/AUDIT_REPORT.md
```

---

## MCP Server Integration (JSON-RPC 2.0 over stdio)

Start the MCP server:

```bash
python3 -B -m src.main --mcp
```

Example MCP client configuration (Claude Desktop / Cursor / Windsurf):

```json
{
  "mcpServers": {
    "ai-site-seo-llms-audit": {
      "command": "python3",
      "args": ["-B", "-m", "src.main", "--mcp"],
      "cwd": "/path/to/ai-site-seo-llms-audit-mcp"
    }
  }
}
```

### Exposed MCP Tools

- `audit_site_readiness`: Full AI-readiness, Technical SEO, sitemap, TLS, security headers, and tech stack audit.
- `get_audit_report_markdown`: Generates the `AUDIT_REPORT.md` Markdown report with prioritized recommendations.
- `check_ai_crawler_policy`: Focused inspection of `/robots.txt` AI crawler permissions + `/llms.txt` / `/llms-full.txt`.

### Exposed MCP Resources

- `site-audit://scoring-rubric`: JSON specification of the 100-point scoring rubric and grade thresholds.
- `site-audit://pricing`: JSON Pay-Per-Event (PPE) pricing schedule.

---

## Testing

```bash
python3 -B -m unittest discover -s tests -v
```

---

## Hosted Cloud MCP & Companion DevPulse Labs Tools

- **Run Hosted on Apify Store:** [Apify Actor (`devpulse_labs/ai-site-seo-llms-audit-mcp`)](https://apify.com/devpulse_labs/ai-site-seo-llms-audit-mcp) — Pay-Per-Event pricing with a free tier.
- **One-Click Hosted MCP Endpoint:** [`https://mcp.apify.com/?actors=devpulse_labs/ai-site-seo-llms-audit-mcp`](https://mcp.apify.com/?actors=devpulse_labs/ai-site-seo-llms-audit-mcp) *(connect Claude Desktop, Cursor, or Windsurf using your Apify API token via `@apify/actors-mcp-server`).*
- **Build Your Own Hardened MCP Servers:** [**MCP Server & AI Agent Guardrail Production Starter Kit (`$29` Starter / `$49` Pro)**](https://havsoul.gumroad.com/l/mcp-production-starter-kit) — 5 Python stdlib & TypeScript ESM `stdio` + Streamable HTTP templates with SSRF DNS-pinning, token-bucket rate limiting, prompt-injection quarantine, and micro-USD budget circuit breakers.
- **Clip Web Tables & Technical Docs Offline:** [**Web Table & Docs Clipper Pro (`$19` Personal / `$49` Team)**](https://havsoul.gumroad.com/l/web-table-docs-clipper-pro) — 100% client-side Chrome extension (`connect-src 'none'`) exporting HTML tables (`colspan`/`rowspan`) & docs to GFM Markdown, deduplicated JSON, and Excel-safe UTF-8 CSV.
- **Audit Websites for AI Search (GEO/SEO):** [**AI Search GEO/SEO Agency Delivery Kit (`$29` Solo / `$59` Agency)**](https://havsoul.gumroad.com/l/ai-geo-audit-agency-kit) + free browser [**DevPulse GEO Tools (`llms.txt`, 14 AI Bots `robots.txt` & JSON-LD)**](https://allengoldon.github.io/llms-txt-geo-tools/).
- **Save 60%+ With the Flagship Bundle:** [**DevPulse All-Access Bundle (`$99` Solo / `$149` Agency Unlimited)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle) **(`LIVE!`)** — flagship B2B engineering kits + Unified Audit Runner + All-18 Live Apify MCP Enterprise Bridge.
- **Full Ecosystem Hub:** Explore all 24 MCP servers (18 live on Apify), 13 live Gumroad packs, 16 zero-upload browser suites, 2 live Chrome Web Store extensions, and 1 GitHub Action at [github.com/allengoldon](https://github.com/allengoldon).
