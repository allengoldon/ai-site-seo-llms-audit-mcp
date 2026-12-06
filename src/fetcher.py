"""SSRF-hardened HTTP/HTTPS client using Python stdlib with DNS and redirect checks."""

from __future__ import annotations

import ipaddress
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, FrozenSet, Iterable, List, Optional, Tuple

DEFAULT_USER_AGENT: str = (
    "AISiteSeoLlmsAuditMCP/0.1 (+https://github.com/allengoldon/ai-site-seo-llms-audit-mcp)"
)
MAX_RESPONSE_BYTES: int = 5 * 1024 * 1024  # 5 MiB per artifact safety cap
MAX_REDIRECTS: int = 5
RETRYABLE_HTTP_STATUSES: FrozenSet[int] = frozenset({429, 502, 503, 504})

_BLOCKED_V4_NETWORKS = (
    ipaddress.ip_network("0.0.0.0/8"),       # Unspecified / current network
    ipaddress.ip_network("10.0.0.0/8"),      # RFC 1918 private LAN
    ipaddress.ip_network("100.64.0.0/10"),   # CGNAT shared address space
    ipaddress.ip_network("127.0.0.0/8"),     # Loopback
    ipaddress.ip_network("169.254.0.0/16"),  # Link-local / Cloud IMDS metadata
    ipaddress.ip_network("172.16.0.0/12"),   # RFC 1918 private LAN
    ipaddress.ip_network("192.168.0.0/16"),  # RFC 1918 private LAN
    ipaddress.ip_network("224.0.0.0/4"),     # Multicast
    ipaddress.ip_network("240.0.0.0/4"),     # Reserved / broadcast
)
_BLOCKED_V6_NETWORKS = (
    ipaddress.ip_network("::/128"),          # Unspecified
    ipaddress.ip_network("::1/128"),         # Loopback
    ipaddress.ip_network("fc00::/7"),        # Unique local address (ULA)
    ipaddress.ip_network("fe80::/10"),       # Link-local
    ipaddress.ip_network("ff00::/8"),        # Multicast
)
_METADATA_IPS = frozenset({"169.254.169.254", "169.254.170.2", "fd00:ec2::254"})
_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata.google.internal",
        "metadata",
    }
)
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".arpa", ".lan", ".home")


class FetchError(RuntimeError):
    """Raised when an upstream network request fails."""


class SSRFBlockedError(FetchError):
    """Raised when a URL violates public scheme, hostname, port, or public IP checks."""


@dataclass
class HttpResponse:
    url: str
    final_url: str
    status_code: int
    headers: Dict[str, str]
    body: bytes
    elapsed_ms: int
    redirect_chain: List[str] = field(default_factory=list)
    resolved_ips: List[str] = field(default_factory=list)


def is_non_public_ip(ip_text: str) -> bool:
    """Return True if the IP belongs to loopback, private LAN, CGNAT, link-local, or metadata ranges."""
    cleaned = ip_text.split("%", 1)[0].strip()
    if cleaned in _METADATA_IPS:
        return True
    try:
        addr = ipaddress.ip_address(cleaned)
    except ValueError:
        return True

    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped

    if isinstance(addr, ipaddress.IPv4Address):
        return any(addr in net for net in _BLOCKED_V4_NETWORKS)
    return any(addr in net for net in _BLOCKED_V6_NETWORKS)


def default_dns_resolver(hostname: str, port: int) -> Iterable[str]:
    infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    return [info[4][0] for info in infos if info and info[4]]


def validate_public_url(
    url: str,
    allow_http: bool = True,
    resolve_dns: bool = True,
    dns_resolver: Callable[[str, int], Iterable[str]] = default_dns_resolver,
) -> Tuple[str, List[str]]:
    """Validate that a URL targets a public HTTP(S) host resolving strictly to public IPs."""
    if not isinstance(url, str) or not url.strip():
        raise SSRFBlockedError("Empty URL is not allowed.")

    cleaned_url = url.strip()
    parsed = urllib.parse.urlparse(cleaned_url)
    scheme = parsed.scheme.lower()
    allowed_schemes = ("https", "http") if allow_http else ("https",)
    if scheme not in allowed_schemes:
        raise SSRFBlockedError(
            f"Unsupported scheme '{parsed.scheme}'; only {', '.join(allowed_schemes).upper()} permitted."
        )
    if parsed.username is not None or parsed.password is not None:
        raise SSRFBlockedError("Embedded URL credentials are not permitted.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise SSRFBlockedError("URL must contain a valid hostname.")

    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(_BLOCKED_SUFFIXES):
        raise SSRFBlockedError(f"Internal or reserved hostname is blocked: {hostname}")

    if "." not in hostname:
        raise SSRFBlockedError(f"Single-label internal hostname is blocked: {hostname}")

    # Reject raw IP literals unconditionally.
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        raise SSRFBlockedError(f"Direct IP literal access is blocked: {hostname}")

    default_port = 443 if scheme == "https" else 80
    port = parsed.port if parsed.port is not None else default_port
    if port not in (80, 443):
        raise SSRFBlockedError(f"Non-standard port is blocked: {port}")

    resolved_ips: List[str] = []
    if resolve_dns:
        try:
            resolved_ips = [str(ip) for ip in dns_resolver(hostname, port)]
        except OSError as exc:
            raise FetchError(f"DNS resolution failed for {hostname}: {exc}") from exc
        if not resolved_ips:
            raise SSRFBlockedError(f"DNS returned no addresses for {hostname}.")
        for ip_text in resolved_ips:
            if is_non_public_ip(ip_text):
                raise SSRFBlockedError(
                    f"Resolved non-public/SSRF IP address '{ip_text}' for host '{hostname}'."
                )

    return cleaned_url, resolved_ips


class _PublicRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Validate every HTTP redirect destination against SSRF checks and record the hop chain."""

    def __init__(
        self,
        allow_http: bool,
        dns_resolver: Callable[[str, int], Iterable[str]],
        redirect_chain: List[str],
        max_redirects: int = MAX_REDIRECTS,
    ) -> None:
        super().__init__()
        self._allow_http = allow_http
        self._dns_resolver = dns_resolver
        self._redirect_chain = redirect_chain
        self._max_redirects = max_redirects

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> Optional[urllib.request.Request]:
        if len(self._redirect_chain) >= self._max_redirects:
            raise FetchError(f"Exceeded maximum redirect limit ({self._max_redirects}).")
        target = urllib.parse.urljoin(req.full_url, newurl)
        validate_public_url(
            target,
            allow_http=self._allow_http,
            resolve_dns=True,
            dns_resolver=self._dns_resolver,
        )
        self._redirect_chain.append(target)
        effective_code = 307 if code == 308 else code
        return super().redirect_request(req, fp, effective_code, msg, headers, target)

    http_error_307 = urllib.request.HTTPRedirectHandler.http_error_302
    http_error_308 = urllib.request.HTTPRedirectHandler.http_error_302


def _normalize_headers(raw_headers: Any) -> Dict[str, str]:
    result: Dict[str, str] = {}
    if not raw_headers:
        return result
    items = raw_headers.items() if hasattr(raw_headers, "items") else []
    for k, v in items:
        key = str(k).strip().lower()
        if not key:
            continue
        if key in result:
            result[key] = f"{result[key]}, {str(v).strip()}"
        else:
            result[key] = str(v).strip()
    return result


class SafeHttpFetcher:
    """Retry-capable, SSRF-hardened HTTP/HTTPS fetcher for public websites and technical files."""

    def __init__(
        self,
        timeout_seconds: float = 15.0,
        max_retries: int = 1,
        backoff_seconds: float = 0.5,
        max_response_bytes: int = MAX_RESPONSE_BYTES,
        user_agent: str = DEFAULT_USER_AGENT,
        dns_resolver: Callable[[str, int], Iterable[str]] = default_dns_resolver,
        sleep_fn: Callable[[float], None] = time.sleep,
        opener_factory: Optional[
            Callable[[List[str]], urllib.request.OpenerDirector]
        ] = None,
    ) -> None:
        self.timeout_seconds = max(3.0, float(timeout_seconds))
        self.max_retries = max(0, int(max_retries))
        self.backoff_seconds = max(0.0, float(backoff_seconds))
        self.max_response_bytes = max(1024, int(max_response_bytes))
        self.user_agent = user_agent
        self._dns_resolver = dns_resolver
        self._sleep = sleep_fn
        self._opener_factory = opener_factory

    def _build_opener(
        self, allow_http: bool, redirect_chain: List[str]
    ) -> urllib.request.OpenerDirector:
        if self._opener_factory is not None:
            return self._opener_factory(redirect_chain)
        redirect_handler = _PublicRedirectHandler(
            allow_http=allow_http,
            dns_resolver=self._dns_resolver,
            redirect_chain=redirect_chain,
        )
        return urllib.request.build_opener(redirect_handler)

    def fetch(
        self,
        url: str,
        accept: str = "text/html,application/xhtml+xml,application/xml;q=0.9,text/plain;q=0.8,*/*;q=0.5",
        max_bytes: Optional[int] = None,
        allow_http: bool = True,
        allow_error_status: bool = True,
    ) -> HttpResponse:
        """Fetch an arbitrary public URL safely, returning status, headers, body, and timing."""
        safe_url, resolved_ips = validate_public_url(
            url,
            allow_http=allow_http,
            resolve_dns=True,
            dns_resolver=self._dns_resolver,
        )
        byte_cap = max(1024, int(max_bytes or self.max_response_bytes))
        last_error: Optional[Exception] = None

        for attempt in range(self.max_retries + 1):
            redirect_chain: List[str] = []
            opener = self._build_opener(allow_http=allow_http, redirect_chain=redirect_chain)
            req = urllib.request.Request(
                safe_url,
                headers={
                    "Accept": accept,
                    "Accept-Encoding": "identity",
                    "User-Agent": self.user_agent,
                },
                method="GET",
            )
            started = time.monotonic()
            try:
                with opener.open(req, timeout=self.timeout_seconds) as resp:
                    body = resp.read(byte_cap + 1)
                    if len(body) > byte_cap:
                        body = body[:byte_cap]
                    elapsed_ms = int(round((time.monotonic() - started) * 1000))
                    final_url = getattr(resp, "geturl", lambda: safe_url)() or safe_url
                    status_code = int(getattr(resp, "status", None) or getattr(resp, "code", 200))
                    return HttpResponse(
                        url=safe_url,
                        final_url=final_url,
                        status_code=status_code,
                        headers=_normalize_headers(getattr(resp, "headers", None)),
                        body=body,
                        elapsed_ms=elapsed_ms,
                        redirect_chain=redirect_chain,
                        resolved_ips=resolved_ips,
                    )
            except SSRFBlockedError:
                raise
            except urllib.error.HTTPError as exc:
                status_code = int(getattr(exc, "code", 0) or 0)
                if status_code in RETRYABLE_HTTP_STATUSES and attempt < self.max_retries:
                    delay = self.backoff_seconds * (2**attempt)
                    self._sleep(min(delay, 3.0))
                    last_error = exc
                    continue
                if allow_error_status and status_code > 0:
                    elapsed_ms = int(round((time.monotonic() - started) * 1000))
                    body = b""
                    try:
                        body = exc.read(min(byte_cap, 256 * 1024))
                    except Exception:
                        body = b""
                    final_url = getattr(exc, "geturl", lambda: safe_url)() or safe_url
                    return HttpResponse(
                        url=safe_url,
                        final_url=final_url,
                        status_code=status_code,
                        headers=_normalize_headers(getattr(exc, "headers", None)),
                        body=body,
                        elapsed_ms=elapsed_ms,
                        redirect_chain=redirect_chain,
                        resolved_ips=resolved_ips,
                    )
                raise FetchError(
                    f"HTTP {status_code} from {safe_url}: {exc.reason}"
                ) from exc
            except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
                if attempt < self.max_retries:
                    self._sleep(min(self.backoff_seconds * (2**attempt), 3.0))
                    last_error = exc
                    continue
                raise FetchError(f"Network error calling {safe_url}: {exc}") from exc

        raise FetchError(f"Failed fetching {safe_url}: {last_error}")
