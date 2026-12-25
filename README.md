# AI Site Readiness (`llms.txt`), Technical SEO & TLS Auditor MCP

**Audit any public website for `llms.txt` / `llms-full.txt` AI search readiness, 14 AI crawler `robots.txt` rules, Technical SEO, XML sitemaps, TLS expiry, security headers, and tech stack — zero headless browser, zero API keys.**

| ☁️ Try Hosted Cloud MCP (24×7) | ⚡ Run Zero-Install via `uvx` | 📄 White-Label Agency PDF & Kit |
| --- | --- | --- |
| [**Launch on Apify Cloud MCP →**](https://mcp.apify.com/?actors=devpulse_labs/ai-site-seo-llms-audit-mcp)<br>[Apify Store (`devpulse_labs`)](https://apify.com/devpulse_labs/ai-site-seo-llms-audit-mcp) | [**Copy `.vscode/mcp.json` & `uvx` →**](#quick-start-zero-install-uvx--ide-mcp-setup)<br>[GitHub Source](https://github.com/allengoldon/ai-site-seo-llms-audit-mcp) | [**Preview White-Label Agency PDF (`Cmd/Ctrl+P`) →**](https://allengoldon.github.io/previews/ai-geo-agency-audit-report.html)<br>[**Buy AI GEO Agency Kit ($29/$59)**](https://havsoul.gumroad.com/l/ai-geo-audit-agency-kit) · [**All-Access ($99)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle) |

> **Free Browser Studio, Playbook & CI Gate:** [**Free `llms.txt` & GEO Studio**](https://allengoldon.github.io/llms-txt-geo-tools/) · [**llms.txt, 14 AI Crawler robots.txt Policies & GEO Agency Audit Guide**](https://allengoldon.github.io/guides/llms-txt-geo-ai-search-agency-audit-guide.html) · [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate)

---

## Live Sample Output (Real Engine JSON + `AUDIT_REPORT.md`)

Running `ai-site-seo-llms-audit-mcp` scores AI Search Readiness (`llms.txt` + Soft-404 detection + 14 AI bots), Technical SEO, XML Sitemaps, TLS/Headers, and Tech Stack in one `0–100` (`A+`–`F`) scorecard:

```json
{
  "hostname": "modelcontextprotocol.io",
  "status": "audited",
  "http_status": 200,
  "overall_score": 91.5,
  "grade": "A",
  "ai_readiness_score": 95.0,
  "technical_seo_score": 90.0,
  "security_tls_score": 88.0,
  "llms_txt_present": true,
  "llms_full_txt_present": true,
  "robots_txt_present": true,
  "sitemap_present": true,
  "tls_valid": true,
  "tls_days_remaining": 68,
  "security_headers_present": 5,
  "ai_crawler_summary": "14/14 allowed (GPTBot, ClaudeBot, PerplexityBot)",
  "detected_tech_names": ["Next.js", "Cloudflare", "Tailwind CSS"]
}
```

Sample `AUDIT_REPORT.md` Executive Scorecard:

| Site | Status | Overall | Grade | AI Ready | Tech SEO | Security/TLS | `llms.txt` | Sitemap | TLS Days | Tech Stack |
| --- | --- | ---: | :---: | ---: | ---: | ---: | :---: | :---: | ---: | --- |
| `modelcontextprotocol.io` | `audited` | **91.5** | **A** | 95.0 | 90.0 | 88.0 | YES | YES (42) | 68 | Next.js, Cloudflare, Tailwind CSS |

---

## Quick Start: Zero-Install `uvx` & IDE MCP Setup

Built with 100% Python 3.9+ standard library networking (no Playwright, no headless browser bloat, zero third-party dependencies).

### 1. Run Immediately via `uvx` (Zero Clone)

```bash
# Audit public domains and render AUDIT_REPORT.md
uvx --from git+https://github.com/allengoldon/ai-site-seo-llms-audit-mcp \
  ai-site-seo-llms-audit-mcp \
  --urls "modelcontextprotocol.io,docs.apify.com" \
  --format markdown

# Local CLI run exporting both JSON and AUDIT_REPORT.md
python3 -B -m src.main \
  --url "https://modelcontextprotocol.io" \
  --format markdown \
  --output-json ./out/audit.json \
  --output-md ./out/AUDIT_REPORT.md
```

### 2. VS Code (`.vscode/mcp.json`)

```json
{
  "servers": {
    "ai-site-seo-llms-audit": {
      "type": "stdio",
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/allengoldon/ai-site-seo-llms-audit-mcp",
        "ai-site-seo-llms-audit-mcp",
        "--mcp"
      ]
    }
  }
}
```

### 3. Claude Desktop / Cursor / Windsurf (`mcp.json`)

```json
{
  "mcpServers": {
    "ai-site-seo-llms-audit": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/allengoldon/ai-site-seo-llms-audit-mcp",
        "ai-site-seo-llms-audit-mcp",
        "--mcp"
      ]
    }
  }
}
```

### 4. Hosted Cloud MCP (24×7 Zero-Maintenance)

- **One-Click Cloud MCP:** [`https://mcp.apify.com/?actors=devpulse_labs/ai-site-seo-llms-audit-mcp`](https://mcp.apify.com/?actors=devpulse_labs/ai-site-seo-llms-audit-mcp)
- **Apify Store Actor:** [`https://apify.com/devpulse_labs/ai-site-seo-llms-audit-mcp`](https://apify.com/devpulse_labs/ai-site-seo-llms-audit-mcp)

---

## Free CLI/MCP vs. Commercial White-Label Kit ($29–$59 / $99 Bundle)

| Capability | Free Open-Source CLI & MCP (MIT) | [AI Search GEO/SEO Agency Kit ($29 Solo / $59 Agency)](https://havsoul.gumroad.com/l/ai-geo-audit-agency-kit) | [DevPulse All-Access Bundle ($99 Solo / $149 Team)](https://havsoul.gumroad.com/l/devpulse-all-access-bundle) |
| --- | :---: | :---: | :---: |
| `llms.txt`, 14 AI crawler `robots.txt`, JSON-LD, sitemap & TLS JSON + MD | ✅ | ✅ | ✅ |
| `uvx` Stdio MCP Server + Apify Cloud MCP integration | ✅ | ✅ | ✅ |
| **Client-Ready White-Label Print/PDF Agency Audit Report** ([Live Preview](https://allengoldon.github.io/previews/ai-geo-agency-audit-report.html)) | — | ✅ | ✅ |
| **Batch Client Domain CLI + `llms.txt` & 14-Bot `robots.txt` Remediation Generators** | — | ✅ | ✅ |
| **Agency Proposal Templates + Commercial White-Label Re-Delivery Rights** | — | ✅ | ✅ |
| **All 10+ GEO/SEO, DevSecOps, AI FinOps, OpsGuard & MCP Starter Kits (Save 60%+)** | — | — | ✅ |
| **Pricing Model** | Free (MIT) / Pay-Per-Event on Apify | **One-time purchase (Zero SaaS lock-in)** | **One-time purchase (All future v1.x updates)** |

---

## Key Capabilities

- **AI Readiness (`llms.txt` & AI Crawler Policy):** Inspects `/llms.txt` and `/llms-full.txt` per `llmstxt.org` conventions, catches **Soft-404 HTML traps** on SPAs, and parses `/robots.txt` for 14 major AI & search crawlers (`GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `ClaudeBot`, `anthropic-ai`, `PerplexityBot`, `Perplexity-User`, `Google-Extended`, `Googlebot`, `Bingbot`, `CCBot`, `Applebot-Extended`, `Meta-ExternalAgent`, `Bytespider`).
- **Technical SEO & Structured Data:** Audits `<title>`, meta description, viewport, `<html lang>`, canonical, `meta robots` / `X-Robots-Tag`, `H1`/`H2`, image `alt` coverage, OpenGraph, Twitter Cards, and `<script type="application/ld+json">` (`@graph`) Schema.org blocks.
- **XML Sitemap Probing:** Discovers sitemaps from `robots.txt` or `/sitemap.xml`, supports `<urlset>`, `<sitemapindex>`, and `.xml.gz` with decompression-bomb and XML entity/DOCTYPE safeguards.
- **TLS & HTTP Security Posture:** Performs verified TLS handshakes (`TLSv1.3`/`TLSv1.2`, cipher, issuer, `days_until_expiry`) and evaluates HSTS, CSP (`frame-ancestors`), `X-Frame-Options`, `Referrer-Policy`, `X-Content-Type-Options`, and `Permissions-Policy`.
- **Technology Stack Fingerprinting:** Deterministic detection for Next.js, React, Nuxt, Vue.js, Astro, SvelteKit, Tailwind CSS, WordPress, Shopify, Webflow, Ghost, Cloudflare, Vercel, Netlify, AWS CloudFront, Fastly, GitHub Pages, Nginx, GA4, Plausible, PostHog, and more.
- **SSRF-Hardened Networking:** Blocks private/LAN/loopback/CGNAT/link-local/cloud-metadata IPs, raw IP literals, internal suffixes, embedded credentials, non-80/443 ports, and unsafe redirects.

---

## Pay-Per-Event (PPE) Pricing & Input Configuration

| Event Name | Description | Unit Price (USD) |
| --- | --- | ---: |
| `apify-actor-start` | Charged once per Actor run initialization | `$0.005` |
| `site-audit-completed` | Charged per public site audited (HTML/SEO/JSON-LD, tech stack, TLS, headers, robots.txt, llms.txt, primary sitemap) | `$0.015` |
| `deep-probe-checked` | Charged per site when deep probes (`/llms-full.txt` and child sitemaps) run | `$0.005` |

Example 5-site full audit run: `$0.005 + 5 × ($0.015 + $0.005) = $0.105`.

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `urls` / `url` | stringList / string | `["https://modelcontextprotocol.io"]` | Public URLs or bare domains to audit. |
| `includeDeepProbes` | boolean | `true` | Probe `/llms-full.txt` and child sitemaps on `<sitemapindex>`. |
| `maxChildSitemaps` / `maxSites` | integer | `2` / `10` | Max child sitemaps (`1`–`5`) and max sites (`1`–`50`) per run. |
| `timeoutSeconds` / `maxBudgetCents` | integer | `15` / `0` | Per-request timeout (`3`–`60`s) and optional soft budget cap in USD cents. |

### Exposed MCP Tools & Resources

- **Tools:** `audit_site_readiness`, `get_audit_report_markdown`, `check_ai_crawler_policy`
- **Resources:** `site-audit://scoring-rubric`, `site-audit://pricing`
- **Output Artifacts:** Apify Dataset (`items`), Key-Value Store `OUTPUT`, Key-Value Store `AUDIT_REPORT.md`.

### Companion AI Search & Security Header Tools

- [**Website Tech Stack & Security Headers (A+–F) MCP**](https://github.com/allengoldon/website-tech-stack-headers-mcp) ([Hosted MCP](https://mcp.apify.com/?actors=devpulse_labs/website-tech-stack-headers-mcp)) · [**Domain TLS/DNS Security MCP**](https://github.com/allengoldon/domain-tls-dns-security-mcp)
- [**Free `llms.txt` & GEO Browser Studio**](https://allengoldon.github.io/llms-txt-geo-tools/) · [**Free CSP & Security Headers Studio**](https://allengoldon.github.io/csp-security-headers-studio/)

---

## Testing

```bash
python3 -B -m unittest discover -s tests -v
```

---

## Upgrade to White-Label Agency PDFs, CI/CD PR Gates & 24×7 Hosted MCP

- **Agency Toolkit:** [**AI Search GEO/SEO Agency Delivery Kit ($29 Solo / $59 Agency)**](https://havsoul.gumroad.com/l/ai-geo-audit-agency-kit) — Printable White-Label HTML/PDF Agency Audit Reports ([**Live Interactive Preview**](https://allengoldon.github.io/previews/ai-geo-agency-audit-report.html) — press `Cmd/Ctrl+P` in browser to test PDF export), batch client domain CLI, and `llms.txt`/14-bot remediation templates.
- **Full 10-in-1 Engineering, GEO, FinOps & DevSecOps Suite (Save 60%+):** Unlock the [**DevPulse All-Access Bundle ($99 Solo / $149 Team)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle).
- **Automated GitHub CI/CD PR Blocking Gate:** Enforce `llms.txt`, 14-bot `robots.txt`, CSP/HSTS headers, and OpenAPI checks on every PR with [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate).
- **24×7 Hosted Cloud MCP & Apify Store:** Schedule recurring site readiness audits on [Apify Store (`devpulse_labs/ai-site-seo-llms-audit-mcp`)](https://apify.com/devpulse_labs/ai-site-seo-llms-audit-mcp) or wire Claude Desktop, Cursor, and Windsurf directly to [`https://mcp.apify.com/?actors=devpulse_labs/ai-site-seo-llms-audit-mcp`](https://mcp.apify.com/?actors=devpulse_labs/ai-site-seo-llms-audit-mcp) · [GitHub Source](https://github.com/allengoldon/ai-site-seo-llms-audit-mcp).
