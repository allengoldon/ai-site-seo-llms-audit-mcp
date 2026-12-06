"""Core orchestration engine for AI-Readiness, Technical SEO, Tech Stack, Sitemap & TLS audits."""

from __future__ import annotations

import urllib.parse
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence

from src.billing import (
    BillingLedger,
    EVENT_ACTOR_START,
    EVENT_DEEP_PROBE,
    EVENT_SITE_AUDITED,
)
from src.fetcher import FetchError, HttpResponse, SafeHttpFetcher, SSRFBlockedError, validate_public_url
from src.html_seo import parse_html_seo
from src.llms_robots import analyze_llms_txt, analyze_robots_txt, summarize_ai_crawler_policy
from src.models import (
    AuditConfig,
    AuditRunResult,
    LlmsFileResult,
    RobotsAuditResult,
    SiteAuditResult,
    SitemapAuditResult,
    TlsAuditResult,
)
from src.scoring import score_site_audit
from src.sitemap_probe import parse_sitemap_xml
from src.tech_fingerprint import detect_tech_stack
from src.tls_security import audit_security_headers, inspect_tls_certificate


def _origin_of(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def _hostname_of(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    return (parsed.hostname or "").strip().lower().rstrip(".")


def build_audit_markdown_report(
    run_timestamp: str,
    config: AuditConfig,
    sites: Sequence[SiteAuditResult],
    billing: Dict[str, Any],
    average_score: float,
) -> str:
    """Render an executive AUDIT_REPORT.md brief summarizing all audited websites."""
    lines: List[str] = [
        "# AI Site Readiness & Technical SEO Audit Report",
        "",
        f"- **Generated (UTC):** `{run_timestamp}`",
        f"- **Sites Audited:** `{len(sites)}` (average score: `{average_score:.1f}/100`)",
        f"- **Deep Probes Enabled:** `{config.include_deep_probes}` (llms-full.txt & child sitemaps)",
        f"- **PPE Billing Summary:** `${billing.get('total_usd', 0.0):.6f} USD` (budget stopped: `{billing.get('budget_stopped', False)}`)",
        "",
        "## Executive Scorecard",
        "",
        "| Site | Status | Overall | Grade | AI Ready | Tech SEO | Security/TLS | `llms.txt` | Sitemap | TLS Days | Tech Stack |",
        "| --- | --- | ---: | :---: | ---: | ---: | ---: | :---: | :---: | ---: | --- |",
    ]

    for site in sites:
        tech_str = ", ".join(site.detected_tech_names[:5]) if site.detected_tech_names else "-"
        llms_flag = "YES" if site.llms_txt_present else ("SOFT-404" if site.llms_txt.is_soft_404 else "NO")
        sitemap_flag = f"YES ({site.sitemap.url_count or site.sitemap.child_sitemap_count})" if site.sitemap_present else "NO"
        tls_days = str(site.tls_days_remaining) if site.tls_days_remaining is not None else "-"
        lines.append(
            f"| `{site.hostname or site.input_url}` | `{site.status}` | **{site.overall_score:.1f}** | "
            f"**{site.grade}** | {site.ai_readiness_score:.1f} | {site.technical_seo_score:.1f} | "
            f"{site.security_tls_score:.1f} | {llms_flag} | {sitemap_flag} | {tls_days} | {tech_str} |"
        )

    for idx, site in enumerate(sites, start=1):
        lines.extend(
            [
                "",
                f"## {idx}. {site.hostname or site.input_url} — Score `{site.overall_score:.1f}/100` ({site.grade})",
                "",
                f"- **Final URL:** `{site.final_url}` (HTTP `{site.http_status}`, latency `{site.response_time_ms} ms`)",
            ]
        )
        if site.error:
            lines.append(f"- **Audit Error:** `{site.error}`")
            continue

        # AI Readiness
        llms_detail = (
            f"Found ({site.llms_txt.byte_size} bytes, {site.llms_txt.section_count} sections, "
            f"{site.llms_txt.link_count} links, ~{site.llms_txt.estimated_tokens} tokens)"
            if site.llms_txt.found
            else (site.llms_txt.error or f"Not found (HTTP {site.llms_txt.status_code})")
        )
        lines.extend(
            [
                f"- **AI Readiness (`{site.ai_readiness_score:.1f}/100`):**",
                f"  - `llms.txt`: {llms_detail}",
                f"  - AI Crawler Policy (`robots.txt`): `{site.ai_crawler_summary}`",
                f"  - JSON-LD Structured Data: `{site.html_seo.json_ld_count}` valid blocks (`{', '.join(site.html_seo.json_ld_types) or 'none'}`)",
            ]
        )
        if site.llms_full_txt is not None:
            full_detail = (
                f"Found ({site.llms_full_txt.byte_size} bytes, ~{site.llms_full_txt.estimated_tokens} tokens)"
                if site.llms_full_txt.found
                else f"Not found (HTTP {site.llms_full_txt.status_code})"
            )
            lines.append(f"  - `llms-full.txt`: {full_detail}")

        # Technical SEO & Sitemap
        lines.extend(
            [
                f"- **Technical SEO (`{site.technical_seo_score:.1f}/100`):**",
                f"  - Title ({site.html_seo.title_length} chars): `{site.html_seo.title or 'MISSING'}`",
                f"  - Meta Description ({site.html_seo.meta_description_length} chars): `{'Present' if site.html_seo.meta_description else 'MISSING'}` | Canonical: `{'Present' if site.html_seo.canonical_url else 'MISSING'}` | H1 Count: `{site.html_seo.h1_count}`",
                f"  - `robots.txt`: `{'Found' if site.robots.found else 'Missing'}` | `sitemap.xml`: `{site.sitemap.sitemap_type}` (`{site.sitemap.url_count}` URLs, `{site.sitemap.child_sitemap_count}` child sitemaps, latest lastmod: `{site.sitemap.latest_lastmod or 'n/a'}`)",
            ]
        )

        # Security & TLS
        sh = site.security_headers
        lines.extend(
            [
                f"- **TLS & Security (`{site.security_tls_score:.1f}/100`):**",
                f"  - TLS: `{'Valid' if site.tls.valid else 'Invalid'}` | Protocol: `{site.tls.protocol or 'n/a'}` | Issuer: `{site.tls.issuer or 'n/a'}` | Expires: `{site.tls.not_after or 'n/a'}` (`{site.tls.days_until_expiry}` days left)",
                f"  - Security Headers (`{sh.present_count}/{sh.total_checked}`): HSTS=`{sh.hsts_present}` | CSP=`{sh.csp_present}` | X-Frame-Options=`{sh.x_frame_options or 'missing'}` | Referrer-Policy=`{sh.referrer_policy or 'missing'}` | X-Content-Type-Options=`{sh.x_content_type_options or 'missing'}`",
            ]
        )

        # Tech Stack
        if site.tech_stack:
            tech_formatted = ", ".join(
                f"{item.name} ({item.category})" for item in site.tech_stack
            )
        else:
            tech_formatted = "None identified"
        lines.append(f"- **Detected Tech Stack:** {tech_formatted}")

        # Top Recommendations
        if site.recommendations:
            lines.append("- **Priority Recommendations:**")
            for rec in site.recommendations[:8]:
                lines.append(
                    f"  - `[{rec.severity.upper()}]` **{rec.check}**: {rec.message} -> _{rec.remediation}_"
                )
        else:
            lines.append("- **Priority Recommendations:** None — all checked signals passed.")

    return "\n".join(lines) + "\n"


class SiteAuditEngine:
    """Orchestrates SSRF-safe HTTP/TLS probing, parsing, scoring, and PPE billing."""

    def __init__(
        self,
        fetcher: Optional[SafeHttpFetcher] = None,
        tls_inspector: Optional[Callable[[str, float, datetime], TlsAuditResult]] = None,
        now_provider: Optional[Callable[[], datetime]] = None,
        charge_callback: Optional[Callable[[str, int], None]] = None,
    ) -> None:
        self._fetcher = fetcher
        self._tls_inspector = tls_inspector
        self._now_provider = now_provider or (lambda: datetime.now(timezone.utc))
        self._charge_callback = charge_callback

    def _get_fetcher(self, timeout_seconds: float) -> SafeHttpFetcher:
        if self._fetcher is not None:
            return self._fetcher
        return SafeHttpFetcher(timeout_seconds=timeout_seconds)

    def _inspect_tls(
        self, hostname: str, timeout_seconds: float, now: datetime
    ) -> TlsAuditResult:
        if self._tls_inspector is not None:
            return self._tls_inspector(hostname, timeout_seconds, now)
        return inspect_tls_certificate(
            hostname=hostname,
            timeout_seconds=timeout_seconds,
            now=now,
        )

    def _audit_single_site(
        self,
        target_url: str,
        config: AuditConfig,
        fetcher: SafeHttpFetcher,
        ledger: BillingLedger,
        now: datetime,
    ) -> SiteAuditResult:
        hostname = _hostname_of(target_url)

        # Pre-flight SSRF check when using the default live fetcher or validate_public_url directly.
        try:
            if self._fetcher is None:
                validate_public_url(target_url, allow_http=True, resolve_dns=True)
            else:
                # Even with a mock fetcher, still enforce scheme/host/IP literal SSRF rules.
                validate_public_url(target_url, allow_http=True, resolve_dns=False)
        except SSRFBlockedError as exc:
            return SiteAuditResult(
                input_url=target_url,
                final_url=target_url,
                hostname=hostname,
                status="blocked_ssrf",
                error=str(exc),
            )
        except FetchError as exc:
            return SiteAuditResult(
                input_url=target_url,
                final_url=target_url,
                hostname=hostname,
                status="fetch_error",
                error=str(exc),
            )

        # 1. Fetch primary page HTML
        try:
            page_resp: HttpResponse = fetcher.fetch(
                target_url,
                accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                allow_http=True,
                allow_error_status=True,
            )
        except SSRFBlockedError as exc:
            return SiteAuditResult(
                input_url=target_url,
                final_url=target_url,
                hostname=hostname,
                status="blocked_ssrf",
                error=str(exc),
            )
        except FetchError as exc:
            return SiteAuditResult(
                input_url=target_url,
                final_url=target_url,
                hostname=hostname,
                status="fetch_error",
                error=str(exc),
            )

        final_url = page_resp.final_url or target_url
        final_host = _hostname_of(final_url) or hostname
        origin = _origin_of(final_url)
        is_https = final_url.lower().startswith("https://")

        # 2. TLS & Security Headers
        if is_https:
            tls_res = self._inspect_tls(final_host, config.timeout_seconds, now)
        else:
            tls_res = TlsAuditResult(
                checked=False,
                valid=False,
                error="Target resolved to non-HTTPS HTTP origin.",
            )
        sec_headers = audit_security_headers(page_resp.headers, is_https=is_https)

        # 3. HTML SEO & Tech Stack Fingerprinting
        html_text = page_resp.body.decode("utf-8", errors="replace")
        html_seo_res, html_signals = parse_html_seo(
            html_text=html_text,
            final_url=final_url,
            headers=page_resp.headers,
        )
        tech_stack = detect_tech_stack(
            headers=page_resp.headers,
            html_text=html_text,
            signals=html_signals,
        )

        # 4. robots.txt
        robots_url = f"{origin}/robots.txt"
        try:
            robots_resp = fetcher.fetch(
                robots_url,
                accept="text/plain,*/*;q=0.5",
                max_bytes=1024 * 1024,
                allow_http=True,
                allow_error_status=True,
            )
            robots_text = robots_resp.body.decode("utf-8", errors="replace")
            robots_res = analyze_robots_txt(
                url=robots_url,
                status_code=robots_resp.status_code,
                content_type=robots_resp.headers.get("content-type"),
                text=robots_text,
            )
        except FetchError as exc:
            robots_res = RobotsAuditResult(url=robots_url, found=False, error=str(exc))

        # 5. llms.txt
        llms_url = f"{origin}/llms.txt"
        try:
            llms_resp = fetcher.fetch(
                llms_url,
                accept="text/markdown,text/plain,*/*;q=0.5",
                max_bytes=2 * 1024 * 1024,
                allow_http=True,
                allow_error_status=True,
            )
            llms_text = llms_resp.body.decode("utf-8", errors="replace")
            llms_res = analyze_llms_txt(
                url=llms_url,
                status_code=llms_resp.status_code,
                content_type=llms_resp.headers.get("content-type"),
                text=llms_text,
            )
        except FetchError as exc:
            llms_res = LlmsFileResult(url=llms_url, found=False, error=str(exc))

        # 6. Primary Sitemap probe
        default_sitemap_url = f"{origin}/sitemap.xml"
        candidate_sitemaps = list(robots_res.sitemap_urls) or [default_sitemap_url]
        primary_sitemap_url = candidate_sitemaps[0]
        referenced_in_robots = primary_sitemap_url in robots_res.sitemap_urls
        child_sitemaps_to_probe: List[str] = []

        try:
            sm_resp = fetcher.fetch(
                primary_sitemap_url,
                accept="application/xml,text/xml,application/gzip,*/*;q=0.5",
                max_bytes=5 * 1024 * 1024,
                allow_http=True,
                allow_error_status=True,
            )
            if sm_resp.status_code == 200:
                parsed_sm = parse_sitemap_xml(
                    raw_bytes=sm_resp.body,
                    url=primary_sitemap_url,
                    content_type=sm_resp.headers.get("content-type"),
                )
                child_sitemaps_to_probe = list(parsed_sm.get("child_sitemaps") or [])
                sitemap_res = SitemapAuditResult(
                    url=primary_sitemap_url,
                    status_code=sm_resp.status_code,
                    found=parsed_sm["sitemap_type"] in ("urlset", "sitemapindex"),
                    sitemap_type=parsed_sm["sitemap_type"],
                    referenced_in_robots=referenced_in_robots,
                    url_count=parsed_sm["url_count"],
                    child_sitemap_count=parsed_sm["child_sitemap_count"],
                    latest_lastmod=parsed_sm["latest_lastmod"],
                    sample_urls=parsed_sm["sample_urls"],
                    error=parsed_sm["error"],
                )
            else:
                sitemap_res = SitemapAuditResult(
                    url=primary_sitemap_url,
                    status_code=sm_resp.status_code,
                    found=False,
                    sitemap_type="missing",
                    referenced_in_robots=referenced_in_robots,
                )
        except FetchError as exc:
            sitemap_res = SitemapAuditResult(
                url=primary_sitemap_url,
                found=False,
                sitemap_type="missing",
                referenced_in_robots=referenced_in_robots,
                error=str(exc),
            )

        # Charge base site audit PPE event now that primary probes completed.
        ledger.charge(EVENT_SITE_AUDITED, 1)

        # 7. Deep probes (llms-full.txt + child sitemaps) if enabled & within budget
        llms_full_res: Optional[LlmsFileResult] = None
        if config.include_deep_probes and ledger.can_afford(EVENT_DEEP_PROBE, 1):
            llms_full_url = f"{origin}/llms-full.txt"
            try:
                full_resp = fetcher.fetch(
                    llms_full_url,
                    accept="text/markdown,text/plain,*/*;q=0.5",
                    max_bytes=4 * 1024 * 1024,
                    allow_http=True,
                    allow_error_status=True,
                )
                full_text = full_resp.body.decode("utf-8", errors="replace")
                llms_full_res = analyze_llms_txt(
                    url=llms_full_url,
                    status_code=full_resp.status_code,
                    content_type=full_resp.headers.get("content-type"),
                    text=full_text,
                )
            except FetchError as exc:
                llms_full_res = LlmsFileResult(
                    url=llms_full_url, found=False, error=str(exc)
                )

            if child_sitemaps_to_probe and sitemap_res.sitemap_type == "sitemapindex":
                probed = 0
                sampled_urls_count = 0
                for child_url in child_sitemaps_to_probe[: config.max_child_sitemaps]:
                    try:
                        c_resp = fetcher.fetch(
                            child_url,
                            accept="application/xml,text/xml,application/gzip,*/*;q=0.5",
                            max_bytes=5 * 1024 * 1024,
                            allow_http=True,
                            allow_error_status=True,
                        )
                        probed += 1
                        if c_resp.status_code == 200:
                            c_parsed = parse_sitemap_xml(
                                raw_bytes=c_resp.body,
                                url=child_url,
                                content_type=c_resp.headers.get("content-type"),
                            )
                            sampled_urls_count += c_parsed.get("url_count", 0)
                            if not sitemap_res.sample_urls and c_parsed.get("sample_urls"):
                                sitemap_res.sample_urls = list(c_parsed["sample_urls"][:10])
                    except FetchError:
                        continue
                sitemap_res.probed_child_sitemaps = probed
                sitemap_res.child_urls_sampled = sampled_urls_count

            ledger.charge(EVENT_DEEP_PROBE, 1)

        site_result = SiteAuditResult(
            input_url=target_url,
            final_url=final_url,
            hostname=final_host,
            status="audited",
            http_status=page_resp.status_code,
            response_time_ms=page_resp.elapsed_ms,
            redirect_chain=list(page_resp.redirect_chain),
            llms_txt_present=llms_res.found,
            llms_full_txt_present=bool(llms_full_res and llms_full_res.found),
            robots_txt_present=robots_res.found,
            sitemap_present=sitemap_res.found,
            tls_valid=tls_res.valid,
            tls_days_remaining=tls_res.days_until_expiry,
            security_headers_present=sec_headers.present_count,
            detected_tech_names=[t.name for t in tech_stack],
            ai_crawler_summary=summarize_ai_crawler_policy(robots_res.ai_crawler_policy),
            tls=tls_res,
            security_headers=sec_headers,
            robots=robots_res,
            llms_txt=llms_res,
            llms_full_txt=llms_full_res,
            sitemap=sitemap_res,
            html_seo=html_seo_res,
            tech_stack=tech_stack,
        )
        return score_site_audit(site_result)

    def run(self, config: AuditConfig) -> AuditRunResult:
        """Execute the full site readiness & SEO audit workflow with PPE budget enforcement."""
        now = self._now_provider()
        run_timestamp = now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        ledger = BillingLedger(
            max_budget_usd=config.max_budget_usd,
            charge_callback=self._charge_callback,
        )
        fetcher = self._get_fetcher(config.timeout_seconds)

        sites: List[SiteAuditResult] = []
        if ledger.charge(EVENT_ACTOR_START, 1):
            for target_url in config.urls[: config.max_sites]:
                if not ledger.can_afford(EVENT_SITE_AUDITED, 1):
                    # Trigger budget_stopped state cleanly when budget cannot afford next site.
                    ledger.charge(EVENT_SITE_AUDITED, 1)
                    break
                res = self._audit_single_site(
                    target_url=target_url,
                    config=config,
                    fetcher=fetcher,
                    ledger=ledger,
                    now=now,
                )
                sites.append(res)

        audited_sites = [s for s in sites if s.status == "audited"]
        avg_score = (
            round(sum(s.overall_score for s in audited_sites) / len(audited_sites), 1)
            if audited_sites
            else 0.0
        )
        billing_dict = ledger.to_dict()
        markdown_report = build_audit_markdown_report(
            run_timestamp=run_timestamp,
            config=config,
            sites=sites,
            billing=billing_dict,
            average_score=avg_score,
        )

        return AuditRunResult(
            run_timestamp=run_timestamp,
            total_requested=len(config.urls),
            total_audited=len(audited_sites),
            average_score=avg_score,
            sites=sites,
            billing=billing_dict,
            markdown_report=markdown_report,
        )
