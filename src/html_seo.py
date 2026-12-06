"""Stdlib HTML parser for Technical SEO, OpenGraph, Twitter Cards, Canonical, and JSON-LD."""

from __future__ import annotations

import json
import urllib.parse
from html.parser import HTMLParser
from typing import Any, Dict, List, Mapping, Optional, Tuple

from src.models import HtmlSeoResult


class _HtmlSeoParser(HTMLParser):
    """Single-pass HTML parser extracting SEO metadata, structured data, and tech signals."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.html_lang: Optional[str] = None
        self.title_chunks: List[str] = []
        self._in_title = False
        self._in_h1 = False
        self._in_script_ld = False
        self._skip_text_depth = 0
        self._current_h1: List[str] = []
        self._current_ld: List[str] = []

        self.meta_description: Optional[str] = None
        self.meta_robots: Optional[str] = None
        self.viewport_present = False
        self.meta_generator: Optional[str] = None
        self.canonical_url: Optional[str] = None
        self.og_tags: Dict[str, str] = {}
        self.twitter_tags: Dict[str, str] = {}
        self.h1_texts: List[str] = []
        self.h2_count = 0
        self.total_images = 0
        self.images_missing_alt = 0
        self.json_ld_blocks: List[str] = []
        self.script_srcs: List[str] = []
        self.stylesheet_hrefs: List[str] = []
        self.body_words: int = 0

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map: Dict[str, str] = {}
        for k, v in attrs:
            if k:
                attr_map[k.lower()] = (v or "").strip()

        if t == "html" and attr_map.get("lang") and not self.html_lang:
            self.html_lang = attr_map["lang"]
        elif t == "title":
            self._in_title = True
        elif t == "h1":
            self._in_h1 = True
            self._current_h1 = []
        elif t == "h2":
            self.h2_count += 1
        elif t == "img":
            self.total_images += 1
            if "alt" not in attr_map or not attr_map["alt"]:
                self.images_missing_alt += 1
        elif t == "meta":
            name = attr_map.get("name", "").lower()
            prop = attr_map.get("property", "").lower()
            content = attr_map.get("content", "")
            if name == "description" and content and self.meta_description is None:
                self.meta_description = content
            elif name == "robots" and content:
                self.meta_robots = content
            elif name == "viewport" and content:
                self.viewport_present = True
            elif name == "generator" and content and self.meta_generator is None:
                self.meta_generator = content

            if prop.startswith("og:") and content:
                self.og_tags.setdefault(prop, content)
            elif (name.startswith("twitter:") or prop.startswith("twitter:")) and content:
                key = name if name.startswith("twitter:") else prop
                self.twitter_tags.setdefault(key, content)
        elif t == "link":
            rel = attr_map.get("rel", "").lower().split()
            href = attr_map.get("href", "")
            if "canonical" in rel and href and self.canonical_url is None:
                self.canonical_url = href
            if "stylesheet" in rel and href:
                self.stylesheet_hrefs.append(href)
        elif t == "script":
            self._skip_text_depth += 1
            src = attr_map.get("src", "")
            if src:
                self.script_srcs.append(src)
            script_type = attr_map.get("type", "").lower()
            if "ld+json" in script_type:
                self._in_script_ld = True
                self._current_ld = []
        elif t in ("style", "noscript"):
            self._skip_text_depth += 1

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = False
        elif t == "h1" and self._in_h1:
            self._in_h1 = False
            h1_text = " ".join("".join(self._current_h1).split()).strip()
            if h1_text:
                self.h1_texts.append(h1_text)
            self._current_h1 = []
        elif t == "script":
            if self._skip_text_depth > 0:
                self._skip_text_depth -= 1
            if self._in_script_ld:
                self._in_script_ld = False
                raw_json = "".join(self._current_ld).strip()
                if raw_json:
                    self.json_ld_blocks.append(raw_json)
                self._current_ld = []
        elif t in ("style", "noscript"):
            if self._skip_text_depth > 0:
                self._skip_text_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_chunks.append(data)
        if self._in_h1:
            self._current_h1.append(data)
        if self._in_script_ld:
            self._current_ld.append(data)
        elif self._skip_text_depth == 0:
            stripped = data.strip()
            if stripped:
                self.body_words += len(stripped.split())


def _extract_json_ld_types(node: Any, collected: List[str]) -> None:
    if isinstance(node, dict):
        raw_type = node.get("@type")
        if isinstance(raw_type, str) and raw_type.strip():
            collected.append(raw_type.strip())
        elif isinstance(raw_type, list):
            for item in raw_type:
                if isinstance(item, str) and item.strip():
                    collected.append(item.strip())
        graph = node.get("@graph")
        if isinstance(graph, list):
            for item in graph:
                _extract_json_ld_types(item, collected)
    elif isinstance(node, list):
        for item in node:
            _extract_json_ld_types(item, collected)


def _normalize_canonical_compare(url: str) -> str:
    parsed = urllib.parse.urlparse(url.strip())
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    return f"{parsed.scheme.lower()}://{(parsed.hostname or '').lower()}{path}"


def parse_html_seo(
    html_text: str,
    final_url: str,
    headers: Mapping[str, str],
) -> Tuple[HtmlSeoResult, Dict[str, Any]]:
    """Parse HTML SEO tags, JSON-LD, and return signals needed for tech fingerprinting."""
    parser = _HtmlSeoParser()
    parser.feed(html_text)
    parser.close()

    title = " ".join("".join(parser.title_chunks).split()).strip() or None
    meta_desc = " ".join(parser.meta_description.split()).strip() if parser.meta_description else None

    canonical_abs: Optional[str] = None
    canonical_matches: Optional[bool] = None
    if parser.canonical_url:
        canonical_abs = urllib.parse.urljoin(final_url, parser.canonical_url)
        canonical_matches = (
            _normalize_canonical_compare(canonical_abs)
            == _normalize_canonical_compare(final_url)
        )

    x_robots = headers.get("x-robots-tag") or None
    combined_robots = f"{parser.meta_robots or ''} {x_robots or ''}".lower()
    indexable = "noindex" not in combined_robots

    json_ld_valid = 0
    json_ld_invalid = 0
    raw_types: List[str] = []
    for block in parser.json_ld_blocks:
        try:
            decoded = json.loads(block)
            json_ld_valid += 1
            _extract_json_ld_types(decoded, raw_types)
        except json.JSONDecodeError:
            json_ld_invalid += 1

    seen_types = set()
    unique_types: List[str] = []
    for t in raw_types:
        if t not in seen_types:
            seen_types.add(t)
            unique_types.append(t)

    result = HtmlSeoResult(
        html_lang=parser.html_lang,
        title=title,
        title_length=len(title) if title else 0,
        meta_description=meta_desc,
        meta_description_length=len(meta_desc) if meta_desc else 0,
        canonical_url=canonical_abs,
        canonical_matches_final=canonical_matches,
        viewport_present=parser.viewport_present,
        meta_robots=parser.meta_robots,
        x_robots_tag=x_robots,
        indexable=indexable,
        h1_count=len(parser.h1_texts),
        first_h1=parser.h1_texts[0] if parser.h1_texts else None,
        h2_count=parser.h2_count,
        total_images=parser.total_images,
        images_missing_alt=parser.images_missing_alt,
        og_tags=dict(parser.og_tags),
        twitter_tags=dict(parser.twitter_tags),
        json_ld_count=json_ld_valid,
        json_ld_invalid_count=json_ld_invalid,
        json_ld_types=unique_types,
        word_count=parser.body_words,
    )

    signals = {
        "meta_generator": parser.meta_generator or "",
        "script_srcs": parser.script_srcs,
        "stylesheet_hrefs": parser.stylesheet_hrefs,
    }
    return result, signals
