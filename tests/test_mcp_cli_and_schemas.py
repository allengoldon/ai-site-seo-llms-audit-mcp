"""Unit tests for MCP JSON-RPC 2.0 server, CLI entrypoint, and Apify .actor schema compliance."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.billing import PPE_PRICES_MICRO_USD
from src.engine import SiteAuditEngine
from src.fetcher import HttpResponse
from src.main import run_cli
from src.mcp_server import SiteAuditMcpServer
from src.models import TlsAuditResult

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ACTOR_DIR = PROJECT_ROOT / ".actor"
FIXED_NOW = datetime(2026, 12, 6, 12, 0, 0, tzinfo=timezone.utc)


class _StubFetcher:
    def fetch(
        self,
        url: str,
        accept: str = "*/*",
        max_bytes: int | None = None,
        allow_http: bool = True,
        allow_error_status: bool = True,
    ) -> HttpResponse:
        if url.endswith("/robots.txt"):
            return HttpResponse(
                url=url,
                final_url=url,
                status_code=200,
                headers={"content-type": "text/plain"},
                body=b"User-agent: *\nAllow: /\nSitemap: https://demo.example.com/sitemap.xml\n",
                elapsed_ms=20,
            )
        if url.endswith("/llms.txt"):
            return HttpResponse(
                url=url,
                final_url=url,
                status_code=200,
                headers={"content-type": "text/markdown"},
                body=b"# Demo Site\n> Concise docs.\n\n## API\n- [Home](https://demo.example.com/)\n",
                elapsed_ms=20,
            )
        if url.endswith("/sitemap.xml"):
            return HttpResponse(
                url=url,
                final_url=url,
                status_code=200,
                headers={"content-type": "application/xml"},
                body=b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://demo.example.com/</loc></url></urlset>',
                elapsed_ms=20,
            )
        return HttpResponse(
            url=url,
            final_url=url,
            status_code=200,
            headers={"content-type": "text/html", "strict-transport-security": "max-age=31536000"},
            body=b"<!DOCTYPE html><html lang='en'><head><title>Demo Site Title</title><meta name='description' content='Demo site description for testing technical SEO.' /></head><body><h1>Demo</h1></body></html>",
            elapsed_ms=50,
        )


class TestMcpCliAndSchemas(unittest.TestCase):
    def _make_engine(self) -> SiteAuditEngine:
        return SiteAuditEngine(
            fetcher=_StubFetcher(),  # type: ignore[arg-type]
            tls_inspector=lambda host, timeout, now: TlsAuditResult(
                checked=True, valid=True, protocol="TLSv1.3", days_until_expiry=60
            ),
            now_provider=lambda: FIXED_NOW,
        )

    def test_mcp_protocol_end_to_end_over_stdio(self) -> None:
        server = SiteAuditMcpServer(engine=self._make_engine())
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "audit_site_readiness",
                    "arguments": {"url": "https://demo.example.com/"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "get_audit_report_markdown",
                    "arguments": {"url": "https://demo.example.com/"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "check_ai_crawler_policy",
                    "arguments": {"url": "https://demo.example.com/"},
                },
            },
            {"jsonrpc": "2.0", "id": 7, "method": "resources/list"},
            {
                "jsonrpc": "2.0",
                "id": 8,
                "method": "resources/read",
                "params": {"uri": "site-audit://scoring-rubric"},
            },
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "resources/read",
                "params": {"uri": "site-audit://pricing"},
            },
            {"jsonrpc": "2.0", "id": 10, "method": "unknown/method"},
        ]

        stdin_buf = io.StringIO("\n".join(json.dumps(r) for r in requests) + "\n{bad json\n")
        stdout_buf = io.StringIO()
        server.serve_stdio(stdin=stdin_buf, stdout=stdout_buf)

        lines = [json.loads(line) for line in stdout_buf.getvalue().splitlines() if line.strip()]
        self.assertEqual(len(lines), 11)
        by_id = {msg["id"]: msg for msg in lines if msg.get("id") is not None}

        self.assertEqual(by_id[1]["result"]["serverInfo"]["name"], "ai-site-seo-llms-audit-mcp")
        self.assertEqual(by_id[2]["result"], {})
        tool_names = [t["name"] for t in by_id[3]["result"]["tools"]]
        self.assertEqual(
            tool_names,
            ["audit_site_readiness", "get_audit_report_markdown", "check_ai_crawler_policy"],
        )
        self.assertEqual(by_id[4]["result"]["structuredContent"]["total_audited"], 1)
        self.assertIn(
            "# AI Site Readiness & Technical SEO Audit Report",
            by_id[5]["result"]["content"][0]["text"],
        )
        self.assertEqual(by_id[6]["result"]["structuredContent"]["ai_crawler_summary"], "open_to_ai")
        self.assertEqual(len(by_id[7]["result"]["resources"]), 2)
        self.assertIn("total_max_points", by_id[8]["result"]["contents"][0]["text"])
        self.assertIn("PAY_PER_EVENT", by_id[9]["result"]["contents"][0]["text"])
        self.assertEqual(by_id[10]["error"]["code"], -32601)
        self.assertEqual(lines[-1]["error"]["code"], -32700)

    def test_cli_outputs_json_and_markdown_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_json = Path(tmpdir) / "audit.json"
            out_md = Path(tmpdir) / "AUDIT_REPORT.md"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = run_cli(
                    argv=[
                        "--url",
                        "https://demo.example.com/",
                        "--output-json",
                        str(out_json),
                        "--output-md",
                        str(out_md),
                    ],
                    engine=self._make_engine(),
                )
            self.assertEqual(rc, 0)
            stdout_data = json.loads(buf.getvalue())
            self.assertEqual(stdout_data["total_audited"], 1)
            self.assertTrue(out_json.is_file())
            self.assertTrue(out_md.is_file())
            self.assertIn("demo.example.com", out_md.read_text(encoding="utf-8"))

    def test_apify_actor_schemas_follow_cloud_build_rules(self) -> None:
        required_files = [
            "actor.json",
            "input_schema.json",
            "output_schema.json",
            "dataset_schema.json",
            "pay_per_event_plan.json",
        ]
        for fname in required_files:
            self.assertTrue((ACTOR_DIR / fname).is_file(), f"Missing .actor/{fname}")

        actor = json.loads((ACTOR_DIR / "actor.json").read_text(encoding="utf-8"))
        self.assertEqual(actor["actorSpecification"], 1)
        self.assertRegex(actor["version"], r"^\d+\.\d+$")
        self.assertTrue((ACTOR_DIR / actor["dockerfile"]).is_file())

        input_schema = json.loads((ACTOR_DIR / "input_schema.json").read_text(encoding="utf-8"))
        self.assertEqual(input_schema["type"], "object")
        self.assertEqual(input_schema["schemaVersion"], 1)
        valid_apify_v1_types = {"string", "boolean", "integer", "array", "object"}
        props = input_schema["properties"]
        for name, spec in props.items():
            self.assertIn(spec["type"], valid_apify_v1_types, f"Invalid Apify v1 type on {name}")
            if spec.get("editor") == "stringList":
                self.assertNotIn("items", spec)
            if spec.get("editor") == "json":
                self.assertNotIn("items", spec)
        self.assertTrue(props["urls"].get("prefill"))

        output_schema = json.loads((ACTOR_DIR / "output_schema.json").read_text(encoding="utf-8"))
        self.assertEqual(output_schema.get("type"), "object")
        self.assertEqual(output_schema.get("actorOutputSchemaVersion"), 1)

        dataset_schema = json.loads((ACTOR_DIR / "dataset_schema.json").read_text(encoding="utf-8"))
        self.assertEqual(dataset_schema.get("actorSpecification"), 1)
        self.assertIn("overview", dataset_schema.get("views", {}))

        ppe_plan = json.loads((ACTOR_DIR / "pay_per_event_plan.json").read_text(encoding="utf-8"))
        plan_prices = {ev["eventName"]: ev["priceMicroUsd"] for ev in ppe_plan["events"]}
        self.assertEqual(plan_prices, PPE_PRICES_MICRO_USD)


if __name__ == "__main__":
    unittest.main()
