"""Safe XML / gzipped sitemap parser with XXE and decompression-bomb safeguards."""

from __future__ import annotations

import gzip
import io
import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional

MAX_UNCOMPRESSED_SITEMAP_BYTES: int = 10 * 1024 * 1024  # 10 MiB hard cap
_UNSAFE_XML_DECL_RE = re.compile(rb"<!(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


def _strip_ns(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def safe_decompress_sitemap(
    raw_bytes: bytes,
    url: str,
    content_type: Optional[str] = None,
    max_bytes: int = MAX_UNCOMPRESSED_SITEMAP_BYTES,
) -> bytes:
    """Safely decompress .xml.gz sitemaps with strict uncompressed byte caps."""
    is_gzip_magic = len(raw_bytes) >= 2 and raw_bytes[:2] == b"\x1f\x8b"
    ct = (content_type or "").lower()
    if is_gzip_magic or url.lower().endswith(".gz") or "gzip" in ct:
        buf = io.BytesIO(raw_bytes)
        with gzip.GzipFile(fileobj=buf, mode="rb") as gz:
            data = gz.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise ValueError(
                    f"Decompressed sitemap exceeded {max_bytes} bytes safety limit."
                )
            return data
    return raw_bytes[:max_bytes]


def parse_sitemap_xml(
    raw_bytes: bytes,
    url: str,
    content_type: Optional[str] = None,
) -> Dict[str, Any]:
    """Parse a sitemap urlset or sitemapindex XML document safely."""
    try:
        xml_bytes = safe_decompress_sitemap(raw_bytes, url=url, content_type=content_type)
    except Exception as exc:
        return {
            "sitemap_type": "invalid",
            "url_count": 0,
            "child_sitemap_count": 0,
            "child_sitemaps": [],
            "sample_urls": [],
            "latest_lastmod": None,
            "error": f"Failed to decompress sitemap: {exc}",
        }

    if _UNSAFE_XML_DECL_RE.search(xml_bytes[:4096]):
        return {
            "sitemap_type": "invalid",
            "url_count": 0,
            "child_sitemap_count": 0,
            "child_sitemaps": [],
            "sample_urls": [],
            "latest_lastmod": None,
            "error": "Unsafe XML DOCTYPE/ENTITY declaration rejected.",
        }

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        return {
            "sitemap_type": "invalid",
            "url_count": 0,
            "child_sitemap_count": 0,
            "child_sitemaps": [],
            "sample_urls": [],
            "latest_lastmod": None,
            "error": f"Malformed XML: {exc}",
        }

    root_tag = _strip_ns(root.tag).lower()
    lastmods: List[str] = []

    if root_tag == "urlset":
        urls: List[str] = []
        for elem in root:
            if _strip_ns(elem.tag).lower() != "url":
                continue
            for child in elem:
                ctag = _strip_ns(child.tag).lower()
                text = (child.text or "").strip()
                if ctag == "loc" and text:
                    urls.append(text)
                elif ctag == "lastmod" and text:
                    lastmods.append(text)
        return {
            "sitemap_type": "urlset",
            "url_count": len(urls),
            "child_sitemap_count": 0,
            "child_sitemaps": [],
            "sample_urls": urls[:10],
            "latest_lastmod": max(lastmods) if lastmods else None,
            "error": None,
        }

    if root_tag == "sitemapindex":
        child_sitemaps: List[str] = []
        for elem in root:
            if _strip_ns(elem.tag).lower() != "sitemap":
                continue
            for child in elem:
                ctag = _strip_ns(child.tag).lower()
                text = (child.text or "").strip()
                if ctag == "loc" and text:
                    child_sitemaps.append(text)
                elif ctag == "lastmod" and text:
                    lastmods.append(text)
        return {
            "sitemap_type": "sitemapindex",
            "url_count": 0,
            "child_sitemap_count": len(child_sitemaps),
            "child_sitemaps": child_sitemaps[:20],
            "sample_urls": [],
            "latest_lastmod": max(lastmods) if lastmods else None,
            "error": None,
        }

    return {
        "sitemap_type": "invalid",
        "url_count": 0,
        "child_sitemap_count": 0,
        "child_sitemaps": [],
        "sample_urls": [],
        "latest_lastmod": None,
        "error": f"Unexpected sitemap root tag <{root_tag}>.",
    }
