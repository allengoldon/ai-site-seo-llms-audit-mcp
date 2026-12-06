"""Unit tests for SSRF-hardened HTTP fetcher and TLS certificate inspector."""

from __future__ import annotations

import io
import ssl
import sys
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.fetcher import (
    FetchError,
    SafeHttpFetcher,
    SSRFBlockedError,
    _PublicRedirectHandler,
    validate_public_url,
)
from src.tls_security import audit_security_headers, inspect_tls_certificate


class _DummyResponse:
    def __init__(
        self,
        payload: bytes,
        status: int = 200,
        url: str = "https://example.com/",
        headers: dict | None = None,
    ) -> None:
        self._buf = io.BytesIO(payload)
        self.status = status
        self._url = url
        self.headers = headers or {"Content-Type": "text/html"}

    def read(self, amt: int = -1) -> bytes:
        return self._buf.read(amt)

    def geturl(self) -> str:
        return self._url

    def __enter__(self) -> "_DummyResponse":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None


class _MockOpener(urllib.request.OpenerDirector):
    def __init__(self, outcomes: List[Any]) -> None:
        super().__init__()
        self._outcomes = list(outcomes)
        self.calls = 0

    def open(self, fullurl: Any, data: Any = None, timeout: Any = None) -> Any:
        self.calls += 1
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class TestFetcherAndTls(unittest.TestCase):
    def test_blocks_unsafe_schemes_internal_hosts_ports_creds_and_ip_literals(self) -> None:
        public_dns = lambda host, port: ["93.184.216.34"]

        bad_urls = [
            "file:///etc/passwd",
            "ftp://example.com/file",
            "https://localhost/admin",
            "https://internal.local/status",
            "https://metadata.google.internal/computeMetadata/v1/",
            "https://redis/info",
            "https://169.254.169.254/latest/meta-data/",
            "https://127.0.0.1/",
            "https://[::1]/",
            "https://example.com:8443/",
            "https://user:pass@example.com/",
        ]
        for bad in bad_urls:
            with self.subTest(url=bad):
                with self.assertRaises(SSRFBlockedError):
                    validate_public_url(bad, dns_resolver=public_dns)

    def test_blocks_private_loopback_metadata_and_cgnat_dns_resolutions(self) -> None:
        blocked_ips = [
            "127.0.0.1",
            "10.0.0.1",
            "172.16.0.5",
            "192.168.1.10",
            "169.254.169.254",
            "100.64.0.1",
            "::1",
            "fe80::1",
            "fc00::1",
            "::ffff:127.0.0.1",
        ]
        for ip in blocked_ips:
            with self.subTest(ip=ip):
                with self.assertRaises(SSRFBlockedError):
                    validate_public_url(
                        "https://example.com/",
                        dns_resolver=lambda host, port, _ip=ip: [_ip],
                    )

    def test_retries_transient_503_and_captures_404_status(self) -> None:
        err_503 = urllib.error.HTTPError(
            url="https://example.com/",
            code=503,
            msg="Service Unavailable",
            hdrs={},
            fp=None,
        )
        ok_resp = _DummyResponse(b"<html><title>OK</title></html>")
        opener = _MockOpener([err_503, ok_resp])
        slept: List[float] = []

        fetcher = SafeHttpFetcher(
            max_retries=1,
            backoff_seconds=0.05,
            dns_resolver=lambda host, port: ["93.184.216.34"],
            sleep_fn=slept.append,
            opener_factory=lambda chain: opener,
        )
        resp = fetcher.fetch("https://example.com/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(opener.calls, 2)
        self.assertEqual(len(slept), 1)

        err_404 = urllib.error.HTTPError(
            url="https://example.com/llms.txt",
            code=404,
            msg="Not Found",
            hdrs={"Content-Type": "text/plain"},
            fp=io.BytesIO(b"Not Found"),
        )
        opener_404 = _MockOpener([err_404])
        fetcher_404 = SafeHttpFetcher(
            max_retries=1,
            dns_resolver=lambda host, port: ["93.184.216.34"],
            opener_factory=lambda chain: opener_404,
        )
        resp_404 = fetcher_404.fetch("https://example.com/llms.txt")
        self.assertEqual(resp_404.status_code, 404)
        self.assertEqual(opener_404.calls, 1)

    def test_redirect_handler_supports_308_and_blocks_ssrf_redirects(self) -> None:
        chain: List[str] = []
        handler = _PublicRedirectHandler(
            allow_http=True,
            dns_resolver=lambda host, port: ["93.184.216.34"],
            redirect_chain=chain,
        )
        self.assertTrue(callable(getattr(handler, "http_error_308", None)))

        req = urllib.request.Request("https://example.com/")
        redirected = handler.redirect_request(
            req, None, 308, "Permanent Redirect", {}, "/docs/intro"
        )
        self.assertIsNotNone(redirected)
        self.assertEqual(chain, ["https://example.com/docs/intro"])

        with self.assertRaises(SSRFBlockedError):
            handler.redirect_request(
                req, None, 302, "Found", {}, "http://127.0.0.1/admin"
            )

    def test_tls_certificate_inspection_and_expiry_calculation(self) -> None:
        fixed_now = datetime(2026, 12, 6, 12, 0, 0, tzinfo=timezone.utc)
        sample_cert = {
            "subject": ((("commonName", "example.com"),),),
            "issuer": ((("organizationName", "Let's Encrypt"),), (("commonName", "R10"),)),
            "subjectAltName": (("DNS", "example.com"), ("DNS", "www.example.com")),
            "notBefore": "Nov  1 00:00:00 2026 GMT",
            "notAfter": "Jan 25 12:00:00 2027 GMT",
        }
        tls_res = inspect_tls_certificate(
            hostname="example.com",
            dns_resolver=lambda host, port: ["93.184.216.34"],
            now=fixed_now,
            ssl_probe=lambda ip, host, port, timeout: (sample_cert, "TLSv1.3", "TLS_AES_256_GCM_SHA384"),
        )
        self.assertTrue(tls_res.checked)
        self.assertTrue(tls_res.valid)
        self.assertEqual(tls_res.protocol, "TLSv1.3")
        self.assertEqual(tls_res.issuer, "Let's Encrypt")
        self.assertEqual(tls_res.san_count, 2)
        self.assertEqual(tls_res.days_until_expiry, 50)
        self.assertFalse(tls_res.expiring_soon)

        # Expiring soon (< 30 days)
        expiring_cert = dict(sample_cert, notAfter="Dec 20 12:00:00 2026 GMT")
        exp_res = inspect_tls_certificate(
            hostname="example.com",
            dns_resolver=lambda host, port: ["93.184.216.34"],
            now=fixed_now,
            ssl_probe=lambda ip, host, port, timeout: (expiring_cert, "TLSv1.3", "TLS_AES_256_GCM_SHA384"),
        )
        self.assertTrue(exp_res.valid)
        self.assertEqual(exp_res.days_until_expiry, 14)
        self.assertTrue(exp_res.expiring_soon)

        # Verification error handled cleanly
        def _fail_probe(ip: str, host: str, port: int, timeout: float) -> Any:
            raise ssl.SSLCertVerificationError("certificate verify failed")

        bad_tls = inspect_tls_certificate(
            hostname="example.com",
            dns_resolver=lambda host, port: ["93.184.216.34"],
            now=fixed_now,
            ssl_probe=_fail_probe,
        )
        self.assertTrue(bad_tls.checked)
        self.assertFalse(bad_tls.valid)
        self.assertIn("certificate verify failed", bad_tls.error or "")

    def test_security_headers_audit(self) -> None:
        headers = {
            "Strict-Transport-Security": "max-age=31536000; includeSubDomains; preload",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "X-Content-Type-Options": "nosniff",
            "Permissions-Policy": "geolocation=()",
        }
        res = audit_security_headers(headers, is_https=True)
        self.assertTrue(res.hsts_present)
        self.assertEqual(res.hsts_max_age, 31536000)
        self.assertTrue(res.hsts_include_subdomains)
        self.assertTrue(res.hsts_preload)
        self.assertTrue(res.csp_present)
        self.assertTrue(res.csp_has_frame_ancestors)
        self.assertEqual(res.present_count, 6)


if __name__ == "__main__":
    unittest.main()
