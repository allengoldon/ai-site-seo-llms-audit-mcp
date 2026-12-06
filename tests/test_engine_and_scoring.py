"""Unit tests for SiteAuditEngine orchestration, 0-100 scoring, and PPE budget caps."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.engine import SiteAuditEngine
from src.fetcher import HttpResponse
from src.models import AuditConfig, TlsAuditResult

FIXED_NOW = datetime(2026, 12, 6, 12, 0, 0, tzinfo=timezone.utc)


class _MockSiteFetcher:
    def __init__(self, routes: Dict[str, HttpResponse]) -> None:
        self._routes = routes
        self.requested_urls = []

    def fetch(
        self,
        url: str,
        accept: str = "*/*",
        max_bytes: int | None = None,
        allow_http: bool = True,
        allow_error_status: bool = True,
    ) -> HttpResponse:
        self.requested_urls.append(url)
        if url in self._routes:
            return self._routes[url]
        return HttpResponse(
            url=url,
            final_url=url,
            status_code=404,
            headers={"content-type": "text/plain"},
            body=b"Not Found",
            elapsed_ms=25,
        )


def _good_tls(hostname: str, timeout: float, now: datetime) -> TlsAuditResult:
    return TlsAuditResult(
        checked=True,
        valid=True,
        protocol="TLSv1.3",
        cipher="TLS_AES_256_GCM_SHA384",
        subject_cn=hostname,
        issuer="Let's Encrypt",
        san_count=2,
        not_before="2026-11-01T00:00:00Z",
        not_after="2027-02-01T00:00:00Z",
        days_until_expiry=57,
        expiring_soon=False,
    )


class TestEngineAndScoring(unittest.TestCase):
    def _build_routes(self) -> Dict[str, HttpResponse]:
        html = """<!DOCTYPE html>
        <html lang="en">
        <head>
          <title>Stellar AI Docs — Developer Documentation Hub</title>
          <meta name="description" content="Complete developer guides, MCP integrations, and API references for Stellar AI workflows." />
          <meta name="viewport" content="width=device-width, initial-scale=1" />
          <link rel="canonical" href="https://stellar.example.com/" />
          <meta property="og:title" content="Stellar AI Docs" />
          <meta property="og:description" content="Developer guides and APIs" />
          <meta property="og:image" content="https://stellar.example.com/og.png" />
          <meta name="twitter:card" content="summary_large_image" />
          <script type="application/ld+json">
          {"@context":"https://schema.org","@graph":[{"@type":"Organization","name":"Stellar"},{"@type":"WebSite","name":"Stellar Docs"}]}
          </script>
          <script src="/_next/static/chunks/app.js"></script>
        </head>
        <body>
          <h1>Stellar AI Developer Documentation</h1>
          <img src="/arch.png" alt="Architecture diagram" />
          <p>Explore our zero-latency APIs, SDKs, MCP servers, and production deployment templates built for AI agents and developers worldwide. Read quickstart guides, inspect REST and streaming references, configure authentication policies, monitor usage telemetry, validate security headers, automate sitemap indexing, and deploy resilient services across global edge regions with predictable billing and full observability.</p>
        </body>
        </html>""".encode("utf-8")

        sec_headers = {
            "content-type": "text/html; charset=utf-8",
            "strict-transport-security": "max-age=31536000; includeSubDomains",
            "content-security-policy": "default-src 'self'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "referrer-policy": "strict-origin-when-cross-origin",
            "x-content-type-options": "nosniff",
            "cf-ray": "99999-SIN",
        }
        sitemap_index = b"""<?xml version="1.0" encoding="UTF-8"?>
        <sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <sitemap><loc>https://stellar.example.com/sitemap-docs.xml</loc><lastmod>2026-12-06</lastmod></sitemap>
        </sitemapindex>"""
        child_sitemap = b"""<?xml version="1.0" encoding="UTF-8"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <url><loc>https://stellar.example.com/</loc></url>
          <url><loc>https://stellar.example.com/docs</loc></url>
        </urlset>"""

        return {
            "https://stellar.example.com/": HttpResponse(
                url="https://stellar.example.com/",
                final_url="https://stellar.example.com/",
                status_code=200,
                headers=sec_headers,
                body=html,
                elapsed_ms=120,
            ),
            "https://stellar.example.com/robots.txt": HttpResponse(
                url="https://stellar.example.com/robots.txt",
                final_url="https://stellar.example.com/robots.txt",
                status_code=200,
                headers={"content-type": "text/plain"},
                body=b"User-agent: *\nAllow: /\nSitemap: https://stellar.example.com/sitemap.xml\n",
                elapsed_ms=30,
            ),
            "https://stellar.example.com/llms.txt": HttpResponse(
                url="https://stellar.example.com/llms.txt",
                final_url="https://stellar.example.com/llms.txt",
                status_code=200,
                headers={"content-type": "text/markdown"},
                body=b"# Stellar AI\n> Official documentation index.\n\n## Docs\n- [API](https://stellar.example.com/api)\n- [SDK](https://stellar.example.com/sdk)\n- [MCP](https://stellar.example.com/mcp)\n",
                elapsed_ms=25,
            ),
            "https://stellar.example.com/llms-full.txt": HttpResponse(
                url="https://stellar.example.com/llms-full.txt",
                final_url="https://stellar.example.com/llms-full.txt",
                status_code=200,
                headers={"content-type": "text/markdown"},
                body=b"# Stellar AI Full Reference\nDetailed docs content here.",
                elapsed_ms=35,
            ),
            "https://stellar.example.com/sitemap.xml": HttpResponse(
                url="https://stellar.example.com/sitemap.xml",
                final_url="https://stellar.example.com/sitemap.xml",
                status_code=200,
                headers={"content-type": "application/xml"},
                body=sitemap_index,
                elapsed_ms=40,
            ),
            "https://stellar.example.com/sitemap-docs.xml": HttpResponse(
                url="https://stellar.example.com/sitemap-docs.xml",
                final_url="https://stellar.example.com/sitemap-docs.xml",
                status_code=200,
                headers={"content-type": "application/xml"},
                body=child_sitemap,
                elapsed_ms=35,
            ),
        }

    def test_full_high_scoring_site_audit_and_child_sitemap_probe(self) -> None:
        fetcher = _MockSiteFetcher(self._build_routes())
        engine = SiteAuditEngine(
            fetcher=fetcher,  # type: ignore[arg-type]
            tls_inspector=_good_tls,
            now_provider=lambda: FIXED_NOW,
        )
        cfg = AuditConfig.from_input({"urls": ["stellar.example.com"]})
        res = engine.run(cfg)

        self.assertEqual(res.total_audited, 1)
        site = res.sites[0]
        self.assertEqual(site.status, "audited")
        self.assertEqual(site.overall_score, 100.0)
        self.assertEqual(site.grade, "A+")
        self.assertTrue(site.llms_txt_present)
        self.assertTrue(site.llms_full_txt_present)
        self.assertEqual(site.sitemap.probed_child_sitemaps, 1)
        self.assertEqual(site.sitemap.child_urls_sampled, 2)
        self.assertIn("Cloudflare", site.detected_tech_names)
        self.assertIn("Next.js", site.detected_tech_names)
        self.assertEqual(res.billing["total_micro_usd"], 25_000)  # 5k + 15k + 5k
        self.assertIn("Score `100.0/100` (A+)", res.markdown_report)

    def test_ssrf_url_blocked_without_charging_site_event_and_budget_stops_cleanly(self) -> None:
        fetcher = _MockSiteFetcher(self._build_routes())
        engine = SiteAuditEngine(
            fetcher=fetcher,  # type: ignore[arg-type]
            tls_inspector=_good_tls,
            now_provider=lambda: FIXED_NOW,
        )
        # 1st URL blocked by SSRF (0 site charge), 2nd URL audited ($0.015),
        # deep probe ($0.005) fits in $0.025, 3rd URL stopped by budget.
        cfg = AuditConfig.from_input(
            {
                "urls": [
                    "http://169.254.169.254/latest/meta-data/",
                    "https://stellar.example.com/",
                    "https://second.example.com/",
                ],
                "maxBudgetUsd": 0.025,
            }
        )
        res = engine.run(cfg)
        self.assertEqual(len(res.sites), 2)
        self.assertEqual(res.sites[0].status, "blocked_ssrf")
        self.assertEqual(res.sites[1].status, "audited")
        self.assertTrue(res.billing["budget_stopped"])
        self.assertEqual(res.billing["events"]["site-audit-completed"], 1)
        self.assertEqual(res.billing["total_micro_usd"], 25_000)


if __name__ == "__main__":
    unittest.main()
