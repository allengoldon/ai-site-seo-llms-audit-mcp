"""Unit tests for robots.txt, llms.txt, sitemap XML/gz, HTML SEO, and tech stack detectors."""

from __future__ import annotations

import gzip
import sys
import unittest
from pathlib import Path

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.html_seo import parse_html_seo
from src.llms_robots import analyze_llms_txt, analyze_robots_txt, summarize_ai_crawler_policy
from src.sitemap_probe import parse_sitemap_xml
from src.tech_fingerprint import detect_tech_stack


class TestAuditors(unittest.TestCase):
    def test_robots_txt_ai_crawler_policy_and_sitemaps(self) -> None:
        robots_txt = """
        User-agent: *
        Allow: /
        Disallow: /private/
        Crawl-delay: 2

        User-agent: GPTBot
        Disallow: /

        User-agent: OAI-SearchBot
        Allow: /

        Sitemap: https://example.com/sitemap.xml
        """
        res = analyze_robots_txt(
            url="https://example.com/robots.txt",
            status_code=200,
            content_type="text/plain; charset=utf-8",
            text=robots_txt,
        )
        self.assertTrue(res.found)
        self.assertFalse(res.wildcard_blocks_all)
        self.assertEqual(res.crawl_delay, 2.0)
        self.assertEqual(res.sitemap_urls, ["https://example.com/sitemap.xml"])
        self.assertEqual(res.ai_crawler_policy["GPTBot"], "blocked")
        self.assertEqual(res.ai_crawler_policy["OAI-SearchBot"], "allowed")
        self.assertEqual(res.ai_crawler_policy["ClaudeBot"], "inherited_partially_blocked")
        self.assertIn("1/5 blocked", summarize_ai_crawler_policy(res.ai_crawler_policy))

    def test_llms_txt_valid_and_soft_404_detection(self) -> None:
        md = """# Example Docs
> Concise developer platform for fast API workflows.

## Documentation
- [Quickstart](https://example.com/docs/quickstart)
- [API Reference](https://example.com/docs/api)
- [SDK Guide](https://example.com/docs/sdk)
"""
        valid_res = analyze_llms_txt(
            url="https://example.com/llms.txt",
            status_code=200,
            content_type="text/markdown; charset=utf-8",
            text=md,
        )
        self.assertTrue(valid_res.found)
        self.assertFalse(valid_res.is_soft_404)
        self.assertTrue(valid_res.has_h1_title)
        self.assertEqual(valid_res.h1_title, "Example Docs")
        self.assertTrue(valid_res.has_blockquote_summary)
        self.assertEqual(valid_res.section_count, 1)
        self.assertEqual(valid_res.link_count, 3)

        # SPA soft-404 returning 200 OK HTML
        soft404_res = analyze_llms_txt(
            url="https://example.com/llms.txt",
            status_code=200,
            content_type="text/html; charset=utf-8",
            text="<!DOCTYPE html><html><body><div id='root'></div></body></html>",
        )
        self.assertFalse(soft404_res.found)
        self.assertTrue(soft404_res.is_soft_404)

    def test_sitemap_urlset_gzip_sitemapindex_and_xxe_guard(self) -> None:
        urlset_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <url><loc>https://example.com/</loc><lastmod>2026-12-01</lastmod></url>
          <url><loc>https://example.com/pricing</loc><lastmod>2026-12-05</lastmod></url>
        </urlset>"""
        gz_bytes = gzip.compress(urlset_xml)
        parsed_gz = parse_sitemap_xml(gz_bytes, url="https://example.com/sitemap.xml.gz")
        self.assertEqual(parsed_gz["sitemap_type"], "urlset")
        self.assertEqual(parsed_gz["url_count"], 2)
        self.assertEqual(parsed_gz["latest_lastmod"], "2026-12-05")

        index_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <sitemap><loc>https://example.com/sitemap-posts.xml</loc><lastmod>2026-12-06</lastmod></sitemap>
        </sitemapindex>"""
        parsed_idx = parse_sitemap_xml(index_xml, url="https://example.com/sitemap.xml")
        self.assertEqual(parsed_idx["sitemap_type"], "sitemapindex")
        self.assertEqual(parsed_idx["child_sitemap_count"], 1)

        xxe_xml = b"""<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><urlset/>"""
        parsed_xxe = parse_sitemap_xml(xxe_xml, url="https://example.com/sitemap.xml")
        self.assertEqual(parsed_xxe["sitemap_type"], "invalid")
        self.assertIn("DOCTYPE", parsed_xxe["error"])

    def test_html_seo_json_ld_and_tech_stack_fingerprinting(self) -> None:
        html = """<!DOCTYPE html>
        <html lang="en">
        <head>
          <title>Acme Cloud — AI Infrastructure Platform</title>
          <meta name="description" content="Acme Cloud provides ultra-fast serverless APIs and real-time analytics for engineering teams." />
          <meta name="viewport" content="width=device-width, initial-scale=1" />
          <meta name="generator" content="WordPress 6.7" />
          <link rel="canonical" href="https://acme.example.com/" />
          <meta property="og:title" content="Acme Cloud" />
          <meta property="og:description" content="Serverless APIs" />
          <meta property="og:image" content="https://acme.example.com/og.png" />
          <meta name="twitter:card" content="summary_large_image" />
          <script type="application/ld+json">
          {"@context":"https://schema.org","@graph":[{"@type":"Organization","name":"Acme"},{"@type":"WebSite","name":"Acme Cloud"}]}
          </script>
          <script type="application/ld+json">{broken json</script>
          <script src="/_next/static/chunks/main.js"></script>
        </head>
        <body>
          <h1>Build Faster with Acme Cloud</h1>
          <img src="/hero.png" alt="Acme hero" />
          <img src="/logo.png" />
          <p>Acme Cloud delivers global edge compute, developer SDKs, observability, and zero-ops scaling for modern teams.</p>
          <script id="__NEXT_DATA__" type="application/json">{}</script>
        </body>
        </html>"""
        headers = {
            "cf-ray": "abc123-SIN",
            "x-vercel-id": "sin1::xyz",
        }
        seo_res, signals = parse_html_seo(
            html_text=html,
            final_url="https://acme.example.com",
            headers=headers,
        )
        self.assertEqual(seo_res.html_lang, "en")
        self.assertTrue(seo_res.canonical_matches_final)
        self.assertTrue(seo_res.indexable)
        self.assertEqual(seo_res.h1_count, 1)
        self.assertEqual(seo_res.total_images, 2)
        self.assertEqual(seo_res.images_missing_alt, 1)
        self.assertEqual(seo_res.json_ld_count, 1)
        self.assertEqual(seo_res.json_ld_invalid_count, 1)
        self.assertEqual(seo_res.json_ld_types, ["Organization", "WebSite"])

        tech = detect_tech_stack(headers=headers, html_text=html, signals=signals)
        tech_names = {t.name for t in tech}
        self.assertIn("Cloudflare", tech_names)
        self.assertIn("Vercel", tech_names)
        self.assertIn("Next.js", tech_names)
        self.assertIn("React", tech_names)


if __name__ == "__main__":
    unittest.main()
