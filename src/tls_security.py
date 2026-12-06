"""TLS certificate inspection and HTTP security response header auditing."""

from __future__ import annotations

import re
import socket
import ssl
from datetime import datetime, timezone
from typing import Callable, Iterable, Mapping, Optional, Tuple

from src.fetcher import FetchError, SSRFBlockedError, default_dns_resolver, validate_public_url
from src.models import SecurityHeadersResult, TlsAuditResult

_MAX_AGE_RE = re.compile(r"max-age\s*=\s*(\d+)", re.IGNORECASE)


def _format_utc_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _extract_rdn_field(rdn_seq: Iterable[Any], field_name: str) -> Optional[str]:
    for rdn in rdn_seq:
        for pair in rdn:
            if len(pair) >= 2 and pair[0] == field_name:
                return str(pair[1])
    return None


def inspect_tls_certificate(
    hostname: str,
    port: int = 443,
    timeout_seconds: float = 10.0,
    dns_resolver: Callable[[str, int], Iterable[str]] = default_dns_resolver,
    now: Optional[datetime] = None,
    ssl_probe: Optional[Callable[[str, str, int, float], Tuple[Dict[str, Any], Optional[str], Optional[str]]]] = None,
) -> TlsAuditResult:
    """Validate public IP via SSRF guard, perform a verified TLS handshake, and inspect cert metadata."""
    clean_host = (hostname or "").strip().lower().rstrip(".")
    if not clean_host:
        return TlsAuditResult(checked=False, valid=False, error="Empty hostname.")

    try:
        _, resolved_ips = validate_public_url(
            f"https://{clean_host}",
            allow_http=False,
            resolve_dns=True,
            dns_resolver=dns_resolver,
        )
    except SSRFBlockedError as exc:
        return TlsAuditResult(checked=False, valid=False, error=str(exc))
    except FetchError as exc:
        return TlsAuditResult(checked=True, valid=False, error=str(exc))

    target_ip = resolved_ips[0]
    current_now = now or datetime.now(timezone.utc)

    try:
        if ssl_probe is not None:
            cert, protocol, cipher_name = ssl_probe(
                target_ip, clean_host, port, timeout_seconds
            )
        else:
            context = ssl.create_default_context()
            context.check_hostname = True
            context.verify_mode = ssl.CERT_REQUIRED
            with socket.create_connection((target_ip, port), timeout=timeout_seconds) as raw_sock:
                with context.wrap_socket(raw_sock, server_hostname=clean_host) as tls_sock:
                    cert = tls_sock.getpeercert() or {}
                    protocol = tls_sock.version()
                    cipher_info = tls_sock.cipher()
                    cipher_name = cipher_info[0] if cipher_info else None
    except (ssl.SSLCertVerificationError, ssl.SSLError, OSError, TimeoutError) as exc:
        return TlsAuditResult(
            checked=True,
            valid=False,
            error=f"TLS handshake/verification failed: {exc}",
        )

    subject_cn = _extract_rdn_field(cert.get("subject", ()), "commonName")
    issuer_org = _extract_rdn_field(cert.get("issuer", ()), "organizationName")
    issuer_cn = _extract_rdn_field(cert.get("issuer", ()), "commonName")
    issuer = issuer_org or issuer_cn

    sans = [entry[1] for entry in cert.get("subjectAltName", ()) if len(entry) >= 2 and entry[0] == "DNS"]

    not_before_iso: Optional[str] = None
    not_after_iso: Optional[str] = None
    days_remaining: Optional[int] = None
    expiring_soon = False
    valid = True

    raw_nb = cert.get("notBefore")
    if isinstance(raw_nb, str) and raw_nb:
        try:
            nb_ts = ssl.cert_time_to_seconds(raw_nb)
            nb_dt = datetime.fromtimestamp(nb_ts, tz=timezone.utc)
            not_before_iso = _format_utc_iso(nb_dt)
            if current_now < nb_dt:
                valid = False
        except (ValueError, OverflowError):
            pass

    raw_na = cert.get("notAfter")
    if isinstance(raw_na, str) and raw_na:
        try:
            na_ts = ssl.cert_time_to_seconds(raw_na)
            na_dt = datetime.fromtimestamp(na_ts, tz=timezone.utc)
            not_after_iso = _format_utc_iso(na_dt)
            days_remaining = int((na_dt - current_now).total_seconds() // 86400)
            if days_remaining < 0:
                valid = False
            elif days_remaining < 30:
                expiring_soon = True
        except (ValueError, OverflowError):
            pass

    return TlsAuditResult(
        checked=True,
        valid=valid,
        protocol=protocol,
        cipher=cipher_name,
        subject_cn=subject_cn,
        issuer=issuer,
        san_count=len(sans),
        not_before=not_before_iso,
        not_after=not_after_iso,
        days_until_expiry=days_remaining,
        expiring_soon=expiring_soon,
        error=None if valid else "Certificate outside validity window.",
    )


def audit_security_headers(
    headers: Mapping[str, str],
    is_https: bool = True,
) -> SecurityHeadersResult:
    """Evaluate key HTTP security response headers (HSTS, CSP, X-Frame-Options, Referrer-Policy, etc.)."""
    norm = {str(k).strip().lower(): str(v).strip() for k, v in headers.items()}

    hsts_raw = norm.get("strict-transport-security", "")
    hsts_present = bool(hsts_raw) and is_https
    hsts_max_age: Optional[int] = None
    if hsts_present:
        m = _MAX_AGE_RE.search(hsts_raw)
        if m:
            hsts_max_age = int(m.group(1))
    hsts_include_subdomains = hsts_present and ("includesubdomains" in hsts_raw.lower())
    hsts_preload = hsts_present and ("preload" in hsts_raw.lower())

    csp_raw = norm.get("content-security-policy", "")
    csp_present = bool(csp_raw)
    csp_has_frame_ancestors = csp_present and ("frame-ancestors" in csp_raw.lower())

    x_frame_options = norm.get("x-frame-options") or None
    referrer_policy = norm.get("referrer-policy") or None
    x_content_type_options = norm.get("x-content-type-options") or None
    permissions_policy_present = bool(norm.get("permissions-policy"))

    present_count = sum(
        1
        for flag in (
            hsts_present,
            csp_present,
            bool(x_frame_options),
            bool(referrer_policy),
            bool(x_content_type_options),
            permissions_policy_present,
        )
        if flag
    )

    return SecurityHeadersResult(
        hsts_present=hsts_present,
        hsts_max_age=hsts_max_age,
        hsts_include_subdomains=hsts_include_subdomains,
        hsts_preload=hsts_preload,
        csp_present=csp_present,
        csp_has_frame_ancestors=csp_has_frame_ancestors,
        x_frame_options=x_frame_options,
        referrer_policy=referrer_policy,
        x_content_type_options=x_content_type_options,
        permissions_policy_present=permissions_policy_present,
        present_count=present_count,
        total_checked=6,
    )
