"""robots.txt AI-crawler friendliness parser and llms.txt / llms-full.txt auditor."""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from src.models import LlmsFileResult, RobotsAuditResult

TRACKED_AI_CRAWLERS: Tuple[str, ...] = (
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "ClaudeBot",
    "anthropic-ai",
    "PerplexityBot",
    "Perplexity-User",
    "Google-Extended",
    "Googlebot",
    "Bingbot",
    "CCBot",
    "Applebot-Extended",
    "Meta-ExternalAgent",
    "Bytespider",
)

_HTML_SNIFF_RE = re.compile(r"^\s*(?:<!doctype\s+html|<html\b|<head\b|<body\b)", re.IGNORECASE)
_H1_RE = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)
_BLOCKQUOTE_RE = re.compile(r"^>\s+(.+?)\s*$", re.MULTILINE)
_H2_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


def _looks_like_html(content_type: Optional[str], text: str) -> bool:
    ct = (content_type or "").lower()
    if "text/html" in ct or "application/xhtml" in ct:
        return True
    sample = text[:512]
    return bool(_HTML_SNIFF_RE.search(sample))


def _strip_robots_comment(line: str) -> str:
    idx = line.find("#")
    if idx != -1:
        line = line[:idx]
    return line.strip()


def _evaluate_rules_for_agent(
    rules_by_agent: Dict[str, List[Tuple[str, str]]],
    agent_name: str,
) -> str:
    """Evaluate robots.txt directives for a specific crawler following RFC 9309 precedence."""
    key = agent_name.lower()
    specific = rules_by_agent.get(key)
    if specific is None:
        wildcard = rules_by_agent.get("*")
        if wildcard is None:
            return "allowed_default"
        specific = wildcard
        prefix = "inherited_"
    else:
        prefix = ""

    # Determine root path "/" longest match (RFC 9309: longest matching path wins; Allow beats Disallow on tie).
    allow_root = False
    disallow_root = False
    has_partial_disallow = False

    for directive, path in specific:
        cleaned_path = path.strip()
        if directive == "disallow":
            if cleaned_path == "/":
                disallow_root = True
            elif cleaned_path:
                has_partial_disallow = True
        elif directive == "allow":
            if cleaned_path == "/" or cleaned_path == "/*":
                allow_root = True

    if disallow_root and not allow_root:
        return f"{prefix}blocked"
    if has_partial_disallow:
        return f"{prefix}partially_blocked"
    return f"{prefix}allowed"


def analyze_robots_txt(
    url: str,
    status_code: Optional[int],
    content_type: Optional[str],
    text: str,
    error: Optional[str] = None,
) -> RobotsAuditResult:
    """Parse robots.txt directives, Sitemap declarations, and AI crawler policies."""
    if error:
        return RobotsAuditResult(url=url, status_code=status_code, found=False, error=error)

    if status_code != 200:
        return RobotsAuditResult(
            url=url,
            status_code=status_code,
            found=False,
            byte_size=len(text.encode("utf-8", errors="ignore")),
        )

    if _looks_like_html(content_type, text):
        return RobotsAuditResult(
            url=url,
            status_code=status_code,
            found=False,
            is_soft_404=True,
            byte_size=len(text.encode("utf-8", errors="ignore")),
            error="Soft-404 HTML returned instead of plain-text robots.txt.",
        )

    rules_by_agent: Dict[str, List[Tuple[str, str]]] = {}
    current_agents: List[str] = []
    seen_non_ua_directive = False
    sitemaps: List[str] = []
    seen_sitemaps = set()
    crawl_delay: Optional[float] = None

    for raw_line in text.splitlines():
        line = _strip_robots_comment(raw_line)
        if not line or ":" not in line:
            continue
        field, val = line.split(":", 1)
        field_lower = field.strip().lower()
        value = val.strip()

        if field_lower == "user-agent":
            if seen_non_ua_directive:
                current_agents = []
                seen_non_ua_directive = False
            agent_key = value.lower()
            if agent_key:
                current_agents.append(agent_key)
                rules_by_agent.setdefault(agent_key, [])
        elif field_lower in ("allow", "disallow"):
            seen_non_ua_directive = True
            for agent_key in current_agents:
                rules_by_agent.setdefault(agent_key, []).append((field_lower, value))
        elif field_lower == "sitemap":
            if value and value not in seen_sitemaps:
                seen_sitemaps.add(value)
                sitemaps.append(value)
        elif field_lower == "crawl-delay":
            seen_non_ua_directive = True
            if crawl_delay is None:
                try:
                    parsed_cd = float(value)
                    if parsed_cd >= 0:
                        crawl_delay = parsed_cd
                except ValueError:
                    pass

    ai_policy: Dict[str, str] = {}
    for crawler in TRACKED_AI_CRAWLERS:
        ai_policy[crawler] = _evaluate_rules_for_agent(rules_by_agent, crawler)

    wildcard_status = _evaluate_rules_for_agent(rules_by_agent, "*")
    wildcard_blocks_all = wildcard_status in ("blocked", "inherited_blocked")

    return RobotsAuditResult(
        url=url,
        status_code=status_code,
        found=True,
        is_soft_404=False,
        byte_size=len(text.encode("utf-8", errors="ignore")),
        sitemap_urls=sitemaps,
        crawl_delay=crawl_delay,
        wildcard_blocks_all=wildcard_blocks_all,
        ai_crawler_policy=ai_policy,
    )


def summarize_ai_crawler_policy(ai_policy: Dict[str, str]) -> str:
    """Produce a concise human-readable summary of AI crawler access."""
    if not ai_policy:
        return "unknown"
    key_bots = ("GPTBot", "OAI-SearchBot", "ClaudeBot", "PerplexityBot", "Google-Extended")
    statuses = [ai_policy.get(bot, "allowed_default") for bot in key_bots]
    blocked_count = sum(1 for st in statuses if st.endswith("blocked") and not st.endswith("partially_blocked"))
    if blocked_count == 0:
        return "open_to_ai"
    if blocked_count == len(key_bots):
        return "blocks_major_ai"
    return f"selective ({blocked_count}/{len(key_bots)} blocked)"


def analyze_llms_txt(
    url: str,
    status_code: Optional[int],
    content_type: Optional[str],
    text: str,
    error: Optional[str] = None,
) -> LlmsFileResult:
    """Validate and inspect llms.txt or llms-full.txt according to llmstxt.org conventions."""
    if error:
        return LlmsFileResult(url=url, status_code=status_code, found=False, error=error)

    raw_bytes = len(text.encode("utf-8", errors="ignore"))
    if status_code != 200:
        return LlmsFileResult(
            url=url,
            status_code=status_code,
            found=False,
            content_type=content_type,
            byte_size=raw_bytes,
        )

    if _looks_like_html(content_type, text) or not text.strip():
        is_html = _looks_like_html(content_type, text)
        return LlmsFileResult(
            url=url,
            status_code=status_code,
            found=False,
            is_soft_404=is_html,
            content_type=content_type,
            byte_size=raw_bytes,
            error="Soft-404 HTML page returned instead of Markdown llms.txt."
            if is_html
            else "Empty llms.txt response.",
        )

    h1_match = _H1_RE.search(text)
    h1_title = h1_match.group(1).strip() if h1_match else None
    has_blockquote = bool(_BLOCKQUOTE_RE.search(text))
    sections = [m.strip() for m in _H2_RE.findall(text)]
    links = _MD_LINK_RE.findall(text)
    words = text.split()
    word_count = len(words)
    estimated_tokens = int(round(word_count * 1.3))

    return LlmsFileResult(
        url=url,
        status_code=status_code,
        found=True,
        is_soft_404=False,
        content_type=content_type,
        byte_size=raw_bytes,
        line_count=len(text.splitlines()),
        word_count=word_count,
        estimated_tokens=estimated_tokens,
        has_h1_title=bool(h1_title),
        h1_title=h1_title,
        has_blockquote_summary=has_blockquote,
        section_count=len(sections),
        sections=sections[:25],
        link_count=len(links),
    )
