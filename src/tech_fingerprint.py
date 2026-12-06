"""Deterministic multi-signal web technology stack fingerprinting."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Sequence

from src.models import TechStackItem


def _add_match(
    bucket: Dict[str, Dict[str, Any]],
    name: str,
    category: str,
    confidence: str,
    evidence: str,
) -> None:
    entry = bucket.get(name)
    if entry is None:
        bucket[name] = {
            "name": name,
            "category": category,
            "confidence": confidence,
            "evidence": [evidence],
        }
        return
    if confidence == "high":
        entry["confidence"] = "high"
    if evidence not in entry["evidence"]:
        entry["evidence"].append(evidence)


def detect_tech_stack(
    headers: Mapping[str, str],
    html_text: str,
    signals: Optional[Mapping[str, Any]] = None,
) -> List[TechStackItem]:
    """Identify frameworks, CMS/e-commerce platforms, CDN/hosting, and analytics from public signals."""
    norm_headers = {str(k).lower(): str(v) for k, v in headers.items()}
    sig = signals or {}
    generator = str(sig.get("meta_generator") or "")
    gen_lower = generator.lower()
    scripts: Sequence[str] = sig.get("script_srcs") or ()
    styles: Sequence[str] = sig.get("stylesheet_hrefs") or ()
    asset_blob = " ".join([*scripts, *styles]).lower()
    html_sample = html_text[:300_000]
    html_lower = html_sample.lower()

    found: Dict[str, Dict[str, Any]] = {}

    # --- CDN / Hosting / Edge ---
    server_hdr = norm_headers.get("server", "").lower()
    powered_by = norm_headers.get("x-powered-by", "").lower()
    via_hdr = norm_headers.get("via", "").lower()

    if "cf-ray" in norm_headers or "cloudflare" in server_hdr or "cf-cache-status" in norm_headers:
        _add_match(found, "Cloudflare", "CDN / Edge", "high", "header:cf-ray/server")
    if "x-vercel-id" in norm_headers or "vercel" in server_hdr or "x-vercel-cache" in norm_headers:
        _add_match(found, "Vercel", "Hosting / Edge", "high", "header:x-vercel-id")
    if "x-nf-request-id" in norm_headers or "netlify" in server_hdr:
        _add_match(found, "Netlify", "Hosting / Edge", "high", "header:x-nf-request-id")
    if "x-amz-cf-id" in norm_headers or "x-amz-cf-pop" in norm_headers or "cloudfront" in via_hdr:
        _add_match(found, "AWS CloudFront", "CDN / Edge", "high", "header:x-amz-cf-id")
    if "x-served-by" in norm_headers and "cache-" in norm_headers.get("x-served-by", "").lower():
        _add_match(found, "Fastly", "CDN / Edge", "medium", "header:x-served-by")
    if "x-github-request-id" in norm_headers or "github.com" in server_hdr:
        _add_match(found, "GitHub Pages", "Hosting / Edge", "high", "header:x-github-request-id")
    if "nginx" in server_hdr:
        _add_match(found, "Nginx", "Web Server", "high", "header:server=nginx")
    if "apache" in server_hdr:
        _add_match(found, "Apache", "Web Server", "high", "header:server=apache")
    if "litespeed" in server_hdr:
        _add_match(found, "LiteSpeed", "Web Server", "high", "header:server=litespeed")

    # --- Frameworks ---
    if (
        "__next_data__" in html_lower
        or "/_next/static/" in html_lower
        or "next.js" in powered_by
        or "x-nextjs-cache" in norm_headers
    ):
        _add_match(found, "Next.js", "Frontend Framework", "high", "html:/_next/ or __NEXT_DATA__")
        _add_match(found, "React", "UI Library", "medium", "implied-by:Next.js")

    if "__nuxt" in html_lower or "/_nuxt/" in html_lower or "nuxt" in gen_lower:
        _add_match(found, "Nuxt", "Frontend Framework", "high", "html:/_nuxt/ or __NUXT__")
        _add_match(found, "Vue.js", "UI Library", "medium", "implied-by:Nuxt")

    if "astro" in gen_lower or "/_astro/" in html_lower or "data-astro-cid" in html_lower:
        _add_match(found, "Astro", "Web Framework", "high", "html:/_astro/ or meta:generator")

    if "__sveltekit" in html_lower or "/_app/immutable/" in html_lower:
        _add_match(found, "SvelteKit", "Frontend Framework", "high", "html:/_app/immutable/")

    if "window.__remixcontext" in html_lower:
        _add_match(found, "Remix", "Frontend Framework", "high", "html:window.__remixContext")
        _add_match(found, "React", "UI Library", "medium", "implied-by:Remix")

    if "data-reactroot" in html_lower or "react-dom" in asset_blob or "__reactfiber" in html_lower:
        _add_match(found, "React", "UI Library", "high", "html:react-dom/data-reactroot")

    if "data-v-" in html_lower or "vue.runtime" in asset_blob or "vue.global" in asset_blob:
        _add_match(found, "Vue.js", "UI Library", "high", "html:data-v-/vue")

    if "ng-version=" in html_lower:
        _add_match(found, "Angular", "Frontend Framework", "high", "html:ng-version")

    if "gatsby" in gen_lower or "___gatsby" in html_lower:
        _add_match(found, "Gatsby", "Frontend Framework", "high", "html:___gatsby")

    if "tailwindcss" in asset_blob or "--tw-ring-" in html_lower or "cdn.tailwindcss.com" in asset_blob:
        _add_match(found, "Tailwind CSS", "CSS Framework", "medium", "html/css:tailwind")

    # --- CMS / E-Commerce ---
    if (
        "wordpress" in gen_lower
        or "/wp-content/" in html_lower
        or "/wp-includes/" in html_lower
        or "wp-json" in html_lower
    ):
        _add_match(found, "WordPress", "CMS", "high", "html:/wp-content/ or meta:generator")

    if (
        "x-shopify-stage" in norm_headers
        or "x-shopid" in norm_headers
        or "cdn.shopify.com" in html_lower
        or "shopify.theme" in html_lower
    ):
        _add_match(found, "Shopify", "E-Commerce", "high", "header:x-shopify or cdn.shopify.com")

    if "webflow" in gen_lower or "assets.website-files.com" in html_lower or "cdn.prod.website-files.com" in html_lower:
        _add_match(found, "Webflow", "CMS / Builder", "high", "html:website-files.com or meta:generator")

    if "ghost" in gen_lower or "x-ghost-cache-status" in norm_headers:
        _add_match(found, "Ghost", "CMS", "high", "meta:generator=Ghost or header")

    if "drupal" in gen_lower or "x-drupal-cache" in norm_headers or "/sites/default/files/" in html_lower:
        _add_match(found, "Drupal", "CMS", "high", "header:x-drupal-cache or meta:generator")

    if "squarespace" in html_lower or "static1.squarespace.com" in html_lower:
        _add_match(found, "Squarespace", "CMS / Builder", "high", "html:squarespace.com")

    if "framer" in gen_lower or "framerusercontent.com" in html_lower:
        _add_match(found, "Framer", "CMS / Builder", "high", "html:framerusercontent.com")

    # --- Analytics / Monitoring ---
    if "googletagmanager.com/gtm.js" in html_lower:
        _add_match(found, "Google Tag Manager", "Analytics / Tagging", "high", "script:gtm.js")
    if "googletagmanager.com/gtag/js" in html_lower or "google-analytics.com/analytics.js" in html_lower:
        _add_match(found, "Google Analytics", "Analytics", "high", "script:gtag/analytics.js")
    if "plausible.io/js/" in html_lower:
        _add_match(found, "Plausible Analytics", "Analytics", "high", "script:plausible.io")
    if "static.cloudflareinsights.com/beacon.min.js" in html_lower:
        _add_match(found, "Cloudflare Web Analytics", "Analytics", "high", "script:cloudflareinsights")
    if "posthog" in asset_blob or "us.i.posthog.com" in html_lower or "app.posthog.com" in html_lower:
        _add_match(found, "PostHog", "Analytics", "high", "script:posthog")

    items = [
        TechStackItem(
            name=v["name"],
            category=v["category"],
            confidence=v["confidence"],
            evidence=v["evidence"],
        )
        for v in found.values()
    ]
    items.sort(key=lambda item: (item.category, item.name))
    return items
