"""Data models and input normalization for AI Site Readiness & Technical SEO Audit MCP."""

from __future__ import annotations

import math
import urllib.parse
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

DEFAULT_TARGET_URLS: Tuple[str, ...] = ("https://modelcontextprotocol.io",)


def _clean_string_list(value: Any) -> Tuple[str, ...]:
    """Normalize a list or comma/newline-separated string into unique stripped strings."""
    if value is None:
        return ()
    items: Iterable[Any]
    if isinstance(value, str):
        normalized = value.replace("\n", ",")
        items = normalized.split(",")
    elif isinstance(value, (list, tuple, set)):
        items = value
    else:
        return ()
    seen = set()
    cleaned: List[str] = []
    for raw in items:
        text = str(raw).strip()
        if not text:
            continue
        key = text.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
    return tuple(cleaned)


def _clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _parse_bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "y", "on"):
        return True
    if text in ("0", "false", "no", "n", "off"):
        return False
    return default


def parse_optional_budget_usd(value: Any) -> Optional[float]:
    """Parse an optional budget limit in USD safely.

    Returns ``None`` when unlimited, empty, non-finite (e.g., ``float('inf')``
    from Apify Unlimited budget runs), or non-positive.
    """
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(parsed) or parsed <= 0.0:
        return None
    return parsed


def normalize_target_url(raw: str) -> str:
    """Normalize a bare domain or URL into a clean URL string.

    Bare domains such as ``example.com`` or ``example.com/docs`` default to ``https://``.
    Explicit schemes (including invalid ones like ``file://`` or ``ftp://``) are preserved
    so downstream SSRF validation can inspect and reject unsafe schemes explicitly.
    """
    text = str(raw or "").strip()
    if not text:
        return ""
    if "://" not in text:
        text = f"https://{text}"
    parsed = urllib.parse.urlparse(text)
    clean_parsed = parsed._replace(fragment="")
    if not clean_parsed.path:
        clean_parsed = clean_parsed._replace(path="/")
    return urllib.parse.urlunparse(clean_parsed)


@dataclass(frozen=True)
class AuditConfig:
    """Normalized execution configuration for a site readiness & SEO audit run."""

    urls: Tuple[str, ...] = DEFAULT_TARGET_URLS
    include_deep_probes: bool = True
    max_child_sitemaps: int = 2
    max_sites: int = 10
    timeout_seconds: float = 15.0
    max_budget_usd: Optional[float] = None

    @classmethod
    def from_input(
        cls,
        raw: Optional[Mapping[str, Any]] = None,
        env_max_charge_usd: Optional[str] = None,
    ) -> "AuditConfig":
        """Build a validated AuditConfig from Apify camelCase or CLI/MCP snake_case dict."""
        data: Mapping[str, Any] = raw or {}

        collected: List[str] = []
        for key in ("urls", "domains", "targetUrls", "target_urls"):
            collected.extend(_clean_string_list(data.get(key)))
        for key in ("url", "domain", "targetUrl", "target_url"):
            single = data.get(key)
            if isinstance(single, str) and single.strip():
                collected.append(single.strip())

        deduped_urls: List[str] = []
        seen = set()
        for item in collected:
            norm = normalize_target_url(item)
            if not norm:
                continue
            key = norm.lower()
            if key not in seen:
                seen.add(key)
                deduped_urls.append(norm)

        if not deduped_urls:
            deduped_urls = list(DEFAULT_TARGET_URLS)

        include_deep_probes = _parse_bool(
            data.get("includeDeepProbes", data.get("include_deep_probes")),
            default=True,
        )
        max_child_sitemaps = _clamp_int(
            data.get("maxChildSitemaps", data.get("max_child_sitemaps", 2)),
            default=2,
            minimum=1,
            maximum=5,
        )
        max_sites = _clamp_int(
            data.get("maxSites", data.get("max_sites", 10)),
            default=10,
            minimum=1,
            maximum=50,
        )

        raw_timeout = data.get("timeoutSeconds", data.get("timeout_seconds", 15.0))
        try:
            timeout_seconds = float(raw_timeout)
            if not math.isfinite(timeout_seconds):
                timeout_seconds = 15.0
        except (TypeError, ValueError):
            timeout_seconds = 15.0
        timeout_seconds = max(3.0, min(60.0, timeout_seconds))

        explicit_usd = parse_optional_budget_usd(
            data.get("maxBudgetUsd", data.get("max_budget_usd"))
        )
        if explicit_usd is None:
            raw_cents = data.get("maxBudgetCents", data.get("max_budget_cents"))
            try:
                cents_val = int(raw_cents) if raw_cents is not None else 0
            except (TypeError, ValueError):
                cents_val = 0
            if cents_val > 0:
                explicit_usd = cents_val / 100.0

        env_usd = parse_optional_budget_usd(env_max_charge_usd)
        if explicit_usd is not None and env_usd is not None:
            max_budget_usd: Optional[float] = min(explicit_usd, env_usd)
        elif explicit_usd is not None:
            max_budget_usd = explicit_usd
        else:
            max_budget_usd = env_usd

        return cls(
            urls=tuple(deduped_urls[:max_sites]),
            include_deep_probes=include_deep_probes,
            max_child_sitemaps=max_child_sitemaps,
            max_sites=max_sites,
            timeout_seconds=timeout_seconds,
            max_budget_usd=max_budget_usd,
        )


@dataclass
class TlsAuditResult:
    checked: bool = False
    valid: bool = False
    protocol: Optional[str] = None
    cipher: Optional[str] = None
    subject_cn: Optional[str] = None
    issuer: Optional[str] = None
    san_count: int = 0
    not_before: Optional[str] = None
    not_after: Optional[str] = None
    days_until_expiry: Optional[int] = None
    expiring_soon: bool = False
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SecurityHeadersResult:
    hsts_present: bool = False
    hsts_max_age: Optional[int] = None
    hsts_include_subdomains: bool = False
    hsts_preload: bool = False
    csp_present: bool = False
    csp_has_frame_ancestors: bool = False
    x_frame_options: Optional[str] = None
    referrer_policy: Optional[str] = None
    x_content_type_options: Optional[str] = None
    permissions_policy_present: bool = False
    present_count: int = 0
    total_checked: int = 6

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RobotsAuditResult:
    url: str = ""
    status_code: Optional[int] = None
    found: bool = False
    is_soft_404: bool = False
    byte_size: int = 0
    sitemap_urls: List[str] = field(default_factory=list)
    crawl_delay: Optional[float] = None
    wildcard_blocks_all: bool = False
    ai_crawler_policy: Dict[str, str] = field(default_factory=dict)
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LlmsFileResult:
    url: str = ""
    status_code: Optional[int] = None
    found: bool = False
    is_soft_404: bool = False
    content_type: Optional[str] = None
    byte_size: int = 0
    line_count: int = 0
    word_count: int = 0
    estimated_tokens: int = 0
    has_h1_title: bool = False
    h1_title: Optional[str] = None
    has_blockquote_summary: bool = False
    section_count: int = 0
    sections: List[str] = field(default_factory=list)
    link_count: int = 0
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SitemapAuditResult:
    url: str = ""
    status_code: Optional[int] = None
    found: bool = False
    sitemap_type: str = "missing"  # urlset | sitemapindex | invalid | missing
    referenced_in_robots: bool = False
    url_count: int = 0
    child_sitemap_count: int = 0
    probed_child_sitemaps: int = 0
    child_urls_sampled: int = 0
    latest_lastmod: Optional[str] = None
    sample_urls: List[str] = field(default_factory=list)
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class HtmlSeoResult:
    html_lang: Optional[str] = None
    title: Optional[str] = None
    title_length: int = 0
    meta_description: Optional[str] = None
    meta_description_length: int = 0
    canonical_url: Optional[str] = None
    canonical_matches_final: Optional[bool] = None
    viewport_present: bool = False
    meta_robots: Optional[str] = None
    x_robots_tag: Optional[str] = None
    indexable: bool = True
    h1_count: int = 0
    first_h1: Optional[str] = None
    h2_count: int = 0
    total_images: int = 0
    images_missing_alt: int = 0
    og_tags: Dict[str, str] = field(default_factory=dict)
    twitter_tags: Dict[str, str] = field(default_factory=dict)
    json_ld_count: int = 0
    json_ld_invalid_count: int = 0
    json_ld_types: List[str] = field(default_factory=list)
    word_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TechStackItem:
    name: str
    category: str
    confidence: str
    evidence: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RecommendationItem:
    severity: str  # critical | high | medium | low
    category: str  # ai_readiness | technical_seo | security_tls | performance
    check: str
    message: str
    remediation: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SiteAuditResult:
    input_url: str
    final_url: str
    hostname: str
    status: str  # audited | blocked_ssrf | fetch_error
    http_status: Optional[int] = None
    response_time_ms: Optional[int] = None
    redirect_chain: List[str] = field(default_factory=list)
    overall_score: float = 0.0
    grade: str = "F"
    ai_readiness_score: float = 0.0
    technical_seo_score: float = 0.0
    security_tls_score: float = 0.0
    performance_hygiene_score: float = 0.0
    llms_txt_present: bool = False
    llms_full_txt_present: bool = False
    robots_txt_present: bool = False
    sitemap_present: bool = False
    tls_valid: bool = False
    tls_days_remaining: Optional[int] = None
    security_headers_present: int = 0
    detected_tech_names: List[str] = field(default_factory=list)
    ai_crawler_summary: str = "unknown"
    tls: TlsAuditResult = field(default_factory=TlsAuditResult)
    security_headers: SecurityHeadersResult = field(default_factory=SecurityHeadersResult)
    robots: RobotsAuditResult = field(default_factory=RobotsAuditResult)
    llms_txt: LlmsFileResult = field(default_factory=LlmsFileResult)
    llms_full_txt: Optional[LlmsFileResult] = None
    sitemap: SitemapAuditResult = field(default_factory=SitemapAuditResult)
    html_seo: HtmlSeoResult = field(default_factory=HtmlSeoResult)
    tech_stack: List[TechStackItem] = field(default_factory=list)
    recommendations: List[RecommendationItem] = field(default_factory=list)
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "input_url": self.input_url,
            "final_url": self.final_url,
            "hostname": self.hostname,
            "status": self.status,
            "http_status": self.http_status,
            "response_time_ms": self.response_time_ms,
            "redirect_chain": list(self.redirect_chain),
            "overall_score": self.overall_score,
            "grade": self.grade,
            "ai_readiness_score": self.ai_readiness_score,
            "technical_seo_score": self.technical_seo_score,
            "security_tls_score": self.security_tls_score,
            "performance_hygiene_score": self.performance_hygiene_score,
            "llms_txt_present": self.llms_txt_present,
            "llms_full_txt_present": self.llms_full_txt_present,
            "robots_txt_present": self.robots_txt_present,
            "sitemap_present": self.sitemap_present,
            "tls_valid": self.tls_valid,
            "tls_days_remaining": self.tls_days_remaining,
            "security_headers_present": self.security_headers_present,
            "detected_tech_names": list(self.detected_tech_names),
            "ai_crawler_summary": self.ai_crawler_summary,
            "tls": self.tls.to_dict(),
            "security_headers": self.security_headers.to_dict(),
            "robots": self.robots.to_dict(),
            "llms_txt": self.llms_txt.to_dict(),
            "llms_full_txt": (
                self.llms_full_txt.to_dict() if self.llms_full_txt is not None else None
            ),
            "sitemap": self.sitemap.to_dict(),
            "html_seo": self.html_seo.to_dict(),
            "tech_stack": [item.to_dict() for item in self.tech_stack],
            "recommendations": [rec.to_dict() for rec in self.recommendations],
            "error": self.error,
        }


@dataclass
class AuditRunResult:
    run_timestamp: str
    total_requested: int
    total_audited: int
    average_score: float
    sites: List[SiteAuditResult]
    billing: Dict[str, Any]
    markdown_report: str

    def to_summary_dict(self) -> Dict[str, Any]:
        return {
            "run_timestamp": self.run_timestamp,
            "total_requested": self.total_requested,
            "total_audited": self.total_audited,
            "average_score": self.average_score,
            "billing": self.billing,
            "sites": [site.to_dict() for site in self.sites],
        }
