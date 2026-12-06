"""0-100 AI-Readiness & Technical SEO scoring rubric and actionable recommendations."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from src.models import RecommendationItem, SiteAuditResult

SCORING_RUBRIC: Dict[str, Any] = {
    "version": "1.0",
    "total_max_points": 100,
    "dimensions": [
        {
            "key": "ai_readiness",
            "title": "AI Readiness & Structured Context",
            "max_points": 30,
            "checks": [
                "llms.txt presence, non-HTML validation, H1/blockquote/section/link quality (14 pts)",
                "llms-full.txt presence and non-HTML validation (4 pts)",
                "AI crawler friendliness in robots.txt (GPTBot, OAI-SearchBot, ClaudeBot, PerplexityBot, Google-Extended) (6 pts)",
                "Valid JSON-LD structured data and Schema.org @type richness (6 pts)",
            ],
        },
        {
            "key": "technical_seo",
            "title": "Technical SEO & Crawlability",
            "max_points": 30,
            "checks": [
                "robots.txt valid and non-blocking (6 pts)",
                "sitemap.xml valid XML with URLs and robots.txt Sitemap reference (8 pts)",
                "HTML SEO basics: indexable, title (10-70 chars), meta description (50-160 chars), single H1, viewport, html lang (10 pts)",
                "Canonical URL, OpenGraph, and Twitter Card completeness (6 pts)",
            ],
        },
        {
            "key": "security_tls",
            "title": "TLS & HTTP Security Posture",
            "max_points": 25,
            "checks": [
                "HTTPS + verified TLS certificate + TLS 1.2/1.3 + >=30 days remaining (12 pts)",
                "Strict-Transport-Security (HSTS) with >=180d max-age (4 pts)",
                "Content-Security-Policy (3 pts)",
                "Clickjacking protection (X-Frame-Options or CSP frame-ancestors) (2 pts)",
                "Referrer-Policy (2 pts) and X-Content-Type-Options: nosniff (2 pts)",
            ],
        },
        {
            "key": "performance_hygiene",
            "title": "Response Speed & Markup Hygiene",
            "max_points": 15,
            "checks": [
                "2xx final HTTP status and clean redirect chain (5 pts)",
                "Fast server response latency (<800ms full, <2000ms partial) (5 pts)",
                "Image alt-attribute coverage and semantic content signals (5 pts)",
            ],
        },
    ],
    "grades": {
        "A+": "90-100",
        "A": "80-89",
        "B": "70-79",
        "C": "55-69",
        "D": "40-54",
        "F": "0-39",
    },
}

_SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def get_scoring_rubric() -> Dict[str, Any]:
    return dict(SCORING_RUBRIC)


def score_to_grade(score: float) -> str:
    if score >= 90.0:
        return "A+"
    if score >= 80.0:
        return "A"
    if score >= 70.0:
        return "B"
    if score >= 55.0:
        return "C"
    if score >= 40.0:
        return "D"
    return "F"


def score_site_audit(site: SiteAuditResult) -> SiteAuditResult:
    """Compute dimension scores, 0-100 overall score, grade, and prioritized recommendations."""
    recs: List[RecommendationItem] = []

    # 1. AI Readiness (30 pts max)
    ai_pts = 0.0
    llms = site.llms_txt
    if llms.found:
        ai_pts += 8.0
        if llms.has_h1_title:
            ai_pts += 2.0
        if llms.has_blockquote_summary:
            ai_pts += 1.0
        if llms.section_count >= 1:
            ai_pts += 1.5
        if llms.link_count >= 3:
            ai_pts += 1.5
    else:
        detail = (
            "Site returned an HTML soft-404 page for /llms.txt instead of Markdown."
            if llms.is_soft_404
            else "No /llms.txt file found."
        )
        recs.append(
            RecommendationItem(
                severity="high",
                category="ai_readiness",
                check="llms_txt",
                message=detail,
                remediation="Publish a clean Markdown /llms.txt (per llmstxt.org) with an H1 title, summary blockquote, and curated documentation/product links.",
            )
        )

    if site.llms_full_txt is not None:
        if site.llms_full_txt.found:
            ai_pts += 4.0
        else:
            recs.append(
                RecommendationItem(
                    severity="low",
                    category="ai_readiness",
                    check="llms_full_txt",
                    message="No valid /llms-full.txt companion context file found.",
                    remediation="Optionally publish /llms-full.txt containing expanded plain-text documentation for LLM ingestion.",
                )
            )
    else:
        # When deep probes are disabled, award proportional baseline credit if llms.txt exists.
        if llms.found:
            ai_pts += 2.0

    # AI crawler friendliness (6 pts)
    robots = site.robots
    key_ai_bots = ("GPTBot", "OAI-SearchBot", "ClaudeBot", "PerplexityBot", "Google-Extended")
    if robots.wildcard_blocks_all:
        ai_pts += 0.0
    else:
        allowed_bots = sum(
            1
            for bot in key_ai_bots
            if not robots.ai_crawler_policy.get(bot, "allowed_default").endswith("blocked")
            or robots.ai_crawler_policy.get(bot, "").endswith("partially_blocked")
        )
        ai_pts += round(6.0 * (allowed_bots / len(key_ai_bots)), 2)
        blocked_bots = [
            bot
            for bot in key_ai_bots
            if robots.ai_crawler_policy.get(bot, "").endswith("blocked")
            and not robots.ai_crawler_policy.get(bot, "").endswith("partially_blocked")
        ]
        if blocked_bots:
            recs.append(
                RecommendationItem(
                    severity="medium",
                    category="ai_readiness",
                    check="ai_crawler_policy",
                    message=f"robots.txt blocks AI crawlers: {', '.join(blocked_bots)}.",
                    remediation="Allow search/answer crawlers (such as OAI-SearchBot and PerplexityBot) if you want AI answer citations while restricting training bots selectively if needed.",
                )
            )

    # JSON-LD structured data (6 pts)
    html = site.html_seo
    if html.json_ld_count >= 1:
        ai_pts += 4.0
        if len(html.json_ld_types) >= 2:
            ai_pts += 2.0
        elif html.json_ld_types:
            ai_pts += 1.0
    else:
        recs.append(
            RecommendationItem(
                severity="medium",
                category="ai_readiness",
                check="json_ld",
                message="No valid Schema.org JSON-LD structured data detected on the page.",
                remediation="Embed <script type=\"application/ld+json\"> with Organization, WebSite, Product, or Article schemas.",
            )
        )
    if html.json_ld_invalid_count > 0:
        recs.append(
            RecommendationItem(
                severity="high",
                category="ai_readiness",
                check="json_ld_syntax",
                message=f"Found {html.json_ld_invalid_count} invalid JSON-LD script block(s) with JSON syntax errors.",
                remediation="Fix malformed JSON-LD syntax so search engines and AI agents can parse entity metadata.",
            )
        )

    # 2. Technical SEO & Crawlability (30 pts max)
    seo_pts = 0.0
    if robots.found and not robots.wildcard_blocks_all:
        seo_pts += 6.0
    elif robots.found and robots.wildcard_blocks_all:
        seo_pts += 1.0
        recs.append(
            RecommendationItem(
                severity="critical",
                category="technical_seo",
                check="robots_blocking_all",
                message="robots.txt contains 'Disallow: /' for User-agent: *, blocking all search and AI crawlers.",
                remediation="Remove 'Disallow: /' from the wildcard section unless the site is intentionally private/staging.",
            )
        )
    else:
        recs.append(
            RecommendationItem(
                severity="medium",
                category="technical_seo",
                check="robots_txt",
                message="Valid plain-text /robots.txt was not found.",
                remediation="Serve a plain-text /robots.txt (HTTP 200) declaring crawl rules and your Sitemap URL.",
            )
        )

    sitemap = site.sitemap
    if sitemap.found and sitemap.sitemap_type in ("urlset", "sitemapindex"):
        seo_pts += 5.0
        if sitemap.url_count > 0 or sitemap.child_sitemap_count > 0:
            seo_pts += 1.5
        if sitemap.referenced_in_robots:
            seo_pts += 1.5
        else:
            recs.append(
                RecommendationItem(
                    severity="low",
                    category="technical_seo",
                    check="sitemap_in_robots",
                    message="Sitemap was found, but is not referenced via a Sitemap: directive in robots.txt.",
                    remediation=f"Add 'Sitemap: {sitemap.url}' to /robots.txt for faster crawler discovery.",
                )
            )
    else:
        recs.append(
            RecommendationItem(
                severity="high",
                category="technical_seo",
                check="sitemap_xml",
                message="No valid XML sitemap found at robots.txt Sitemap directives or /sitemap.xml.",
                remediation="Generate a valid XML sitemap (<urlset> or <sitemapindex>) and reference it in robots.txt.",
            )
        )

    # HTML SEO fundamentals (10 pts)
    if html.indexable:
        seo_pts += 2.0
    else:
        recs.append(
            RecommendationItem(
                severity="critical",
                category="technical_seo",
                check="noindex",
                message="Page is marked noindex via meta robots or X-Robots-Tag header.",
                remediation="Remove 'noindex' if this page should be indexed by search engines and AI search.",
            )
        )

    if html.title:
        seo_pts += 1.5
        if 10 <= html.title_length <= 70:
            seo_pts += 1.0
        else:
            recs.append(
                RecommendationItem(
                    severity="low",
                    category="technical_seo",
                    check="title_length",
                    message=f"Title length is {html.title_length} chars (recommended 10-70 chars).",
                    remediation="Tighten or expand <title> to 10-70 characters for optimal SERP display.",
                )
            )
    else:
        recs.append(
            RecommendationItem(
                severity="critical",
                category="technical_seo",
                check="missing_title",
                message="Missing <title> tag.",
                remediation="Add a descriptive, unique <title> element inside <head>.",
            )
        )

    if html.meta_description:
        seo_pts += 1.5
        if 50 <= html.meta_description_length <= 165:
            seo_pts += 1.0
    else:
        recs.append(
            RecommendationItem(
                severity="high",
                category="technical_seo",
                check="missing_meta_description",
                message="Missing <meta name=\"description\"> tag.",
                remediation="Add a concise 50-160 character meta description summarizing page value.",
            )
        )

    if html.h1_count == 1:
        seo_pts += 1.5
    elif html.h1_count > 1:
        seo_pts += 0.5
        recs.append(
            RecommendationItem(
                severity="low",
                category="technical_seo",
                check="multiple_h1",
                message=f"Page has {html.h1_count} <h1> tags (recommended: exactly 1).",
                remediation="Use a single primary <h1> heading and demote secondary headings to <h2>/<h3>.",
            )
        )
    else:
        recs.append(
            RecommendationItem(
                severity="medium",
                category="technical_seo",
                check="missing_h1",
                message="No <h1> heading detected in HTML.",
                remediation="Include a clear primary <h1> heading reflecting the page topic.",
            )
        )

    if html.viewport_present:
        seo_pts += 0.75
    else:
        recs.append(
            RecommendationItem(
                severity="medium",
                category="technical_seo",
                check="missing_viewport",
                message="Missing <meta name=\"viewport\"> tag.",
                remediation="Add <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">.",
            )
        )

    if html.html_lang:
        seo_pts += 0.75
    else:
        recs.append(
            RecommendationItem(
                severity="low",
                category="technical_seo",
                check="missing_html_lang",
                message="Missing lang attribute on <html> element.",
                remediation="Set <html lang=\"en\"> (or appropriate BCP-47 language tag).",
            )
        )

    # Canonical + OpenGraph + Twitter (6 pts)
    if html.canonical_url:
        seo_pts += 2.0
    else:
        recs.append(
            RecommendationItem(
                severity="medium",
                category="technical_seo",
                check="missing_canonical",
                message="Missing <link rel=\"canonical\"> tag.",
                remediation="Add an explicit absolute canonical URL to prevent duplicate-URL indexing issues.",
            )
        )

    if all(k in html.og_tags for k in ("og:title", "og:description")):
        seo_pts += 1.5
        if "og:image" in html.og_tags:
            seo_pts += 0.5
    else:
        recs.append(
            RecommendationItem(
                severity="low",
                category="technical_seo",
                check="incomplete_opengraph",
                message="Incomplete OpenGraph tags (og:title, og:description, og:image).",
                remediation="Add og:title, og:description, og:image, and og:url meta properties for clean link previews.",
            )
        )

    if "twitter:card" in html.twitter_tags:
        seo_pts += 2.0
    else:
        recs.append(
            RecommendationItem(
                severity="low",
                category="technical_seo",
                check="missing_twitter_card",
                message="Missing twitter:card meta tag.",
                remediation="Add <meta name=\"twitter:card\" content=\"summary_large_image\">.",
            )
        )

    # 3. TLS & Security Posture (25 pts max)
    sec_pts = 0.0
    tls = site.tls
    is_https = site.final_url.lower().startswith("https://")
    if is_https and tls.valid:
        sec_pts += 8.0
        if tls.protocol in ("TLSv1.3", "TLSv1.2"):
            sec_pts += 2.0
        if tls.days_until_expiry is not None and tls.days_until_expiry >= 30:
            sec_pts += 2.0
        elif tls.expiring_soon:
            sec_pts += 0.5
            recs.append(
                RecommendationItem(
                    severity="high",
                    category="security_tls",
                    check="tls_expiring_soon",
                    message=f"TLS certificate expires in {tls.days_until_expiry} days ({tls.not_after}).",
                    remediation="Renew TLS certificate and enable automated ACME/Let's Encrypt renewal.",
                )
            )
    else:
        recs.append(
            RecommendationItem(
                severity="critical",
                category="security_tls",
                check="tls_invalid_or_missing",
                message=tls.error or "Site is not served over valid HTTPS/TLS.",
                remediation="Enforce HTTPS with a valid TLS 1.2/1.3 certificate chain.",
            )
        )

    sh = site.security_headers
    if sh.hsts_present:
        sec_pts += 3.0
        if sh.hsts_max_age is not None and sh.hsts_max_age >= 15552000:
            sec_pts += 1.0
        else:
            recs.append(
                RecommendationItem(
                    severity="low",
                    category="security_tls",
                    check="hsts_short_max_age",
                    message="HSTS max-age is below 180 days (15552000s).",
                    remediation="Increase Strict-Transport-Security max-age to at least 31536000 (1 year).",
                )
            )
    else:
        recs.append(
            RecommendationItem(
                severity="high",
                category="security_tls",
                check="missing_hsts",
                message="Missing Strict-Transport-Security (HSTS) header.",
                remediation="Add 'Strict-Transport-Security: max-age=31536000; includeSubDomains'.",
            )
        )

    if sh.csp_present:
        sec_pts += 3.0
    else:
        recs.append(
            RecommendationItem(
                severity="medium",
                category="security_tls",
                check="missing_csp",
                message="Missing Content-Security-Policy (CSP) header.",
                remediation="Define a Content-Security-Policy header to mitigate XSS and unauthorized script injection.",
            )
        )

    if sh.x_frame_options or sh.csp_has_frame_ancestors:
        sec_pts += 2.0
    else:
        recs.append(
            RecommendationItem(
                severity="medium",
                category="security_tls",
                check="missing_clickjacking_protection",
                message="Neither X-Frame-Options nor CSP frame-ancestors is set.",
                remediation="Set 'X-Frame-Options: DENY' (or SAMEORIGIN) or CSP 'frame-ancestors'.",
            )
        )

    if sh.referrer_policy:
        sec_pts += 2.0
    else:
        recs.append(
            RecommendationItem(
                severity="low",
                category="security_tls",
                check="missing_referrer_policy",
                message="Missing Referrer-Policy header.",
                remediation="Add 'Referrer-Policy: strict-origin-when-cross-origin'.",
            )
        )

    if sh.x_content_type_options and "nosniff" in sh.x_content_type_options.lower():
        sec_pts += 2.0
    else:
        recs.append(
            RecommendationItem(
                severity="low",
                category="security_tls",
                check="missing_x_content_type_options",
                message="Missing 'X-Content-Type-Options: nosniff' header.",
                remediation="Add 'X-Content-Type-Options: nosniff' to prevent MIME-sniffing.",
            )
        )

    # 4. Performance & Markup Hygiene (15 pts max)
    perf_pts = 0.0
    if site.http_status is not None and 200 <= site.http_status < 300:
        perf_pts += 4.0
        if len(site.redirect_chain) <= 1:
            perf_pts += 1.0
    elif site.http_status is not None:
        recs.append(
            RecommendationItem(
                severity="critical" if site.http_status >= 500 else "high",
                category="performance",
                check="non_2xx_status",
                message=f"Target URL returned HTTP {site.http_status}.",
                remediation="Ensure primary public landing URLs return HTTP 200 OK cleanly.",
            )
        )

    if site.response_time_ms is not None:
        if site.response_time_ms <= 800:
            perf_pts += 5.0
        elif site.response_time_ms <= 2000:
            perf_pts += 3.0
        else:
            perf_pts += 1.0
            recs.append(
                RecommendationItem(
                    severity="medium",
                    category="performance",
                    check="slow_response",
                    message=f"Slow initial HTTP response ({site.response_time_ms} ms).",
                    remediation="Enable CDN edge caching or optimize server TTFB below 800 ms.",
                )
            )

    if html.total_images == 0:
        perf_pts += 3.5
    else:
        alt_ratio = (html.total_images - html.images_missing_alt) / html.total_images
        perf_pts += round(3.5 * alt_ratio, 2)
        if html.images_missing_alt > 0:
            recs.append(
                RecommendationItem(
                    severity="low",
                    category="performance",
                    check="images_missing_alt",
                    message=f"{html.images_missing_alt}/{html.total_images} <img> tags are missing alt text.",
                    remediation="Add descriptive alt attributes to all meaningful images for accessibility and visual search.",
                )
            )
    if html.word_count >= 50:
        perf_pts += 1.5

    overall = round(min(100.0, ai_pts + seo_pts + sec_pts + perf_pts), 1)
    site.ai_readiness_score = round((ai_pts / 30.0) * 100.0, 1)
    site.technical_seo_score = round((seo_pts / 30.0) * 100.0, 1)
    site.security_tls_score = round((sec_pts / 25.0) * 100.0, 1)
    site.performance_hygiene_score = round((perf_pts / 15.0) * 100.0, 1)
    site.overall_score = overall
    site.grade = score_to_grade(overall)

    recs.sort(key=lambda r: (_SEVERITY_ORDER.get(r.severity, 9), r.category, r.check))
    site.recommendations = recs
    return site
