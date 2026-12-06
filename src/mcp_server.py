"""JSON-RPC 2.0 stdio Model Context Protocol (MCP) Server for AI Site Readiness & SEO Auditor."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, IO, List, Mapping, Optional

from src import __version__
from src.engine import SiteAuditEngine
from src.models import AuditConfig
from src.scoring import get_scoring_rubric

MCP_PROTOCOL_VERSION: str = "2024-11-05"
PACKAGE_ROOT: Path = Path(__file__).resolve().parent.parent


def _load_pricing_plan() -> Dict[str, Any]:
    plan_path = PACKAGE_ROOT / ".actor" / "pay_per_event_plan.json"
    if plan_path.is_file():
        return json.loads(plan_path.read_text(encoding="utf-8"))
    return {"pricingModel": "PAY_PER_EVENT", "events": []}


TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "audit_site_readiness",
        "description": (
            "Audit one or more public websites/domains for AI readiness (llms.txt, llms-full.txt, "
            "AI crawler robots.txt policy), Technical SEO (meta, OpenGraph, canonical, JSON-LD), "
            "XML Sitemaps, TLS certificate validity, HTTP security headers, and tech stack fingerprints."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "urls": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of public domains or URLs to audit (e.g., ['https://modelcontextprotocol.io']).",
                },
                "url": {
                    "type": "string",
                    "description": "Single public domain or URL to audit if 'urls' is omitted.",
                },
                "include_deep_probes": {
                    "type": "boolean",
                    "description": "Probe /llms-full.txt and child sitemaps when a sitemapindex is present.",
                    "default": True,
                },
                "max_child_sitemaps": {
                    "type": "integer",
                    "description": "Maximum child sitemaps to probe per sitemapindex (1-5).",
                    "default": 2,
                },
                "max_sites": {
                    "type": "integer",
                    "description": "Maximum number of sites to audit in this call (1-50).",
                    "default": 10,
                },
                "max_budget_usd": {
                    "type": "number",
                    "description": "Optional finite PPE budget cap in USD.",
                },
            },
        },
    },
    {
        "name": "get_audit_report_markdown",
        "description": (
            "Run a site readiness & technical SEO audit and return an executive AUDIT_REPORT.md "
            "Markdown brief with scorecard table, TLS/security posture, and prioritized fixes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "urls": {"type": "array", "items": {"type": "string"}},
                "url": {"type": "string"},
                "include_deep_probes": {"type": "boolean", "default": True},
                "max_sites": {"type": "integer", "default": 5},
            },
        },
    },
    {
        "name": "check_ai_crawler_policy",
        "description": (
            "Inspect a single public domain's /robots.txt AI crawler permissions (GPTBot, OAI-SearchBot, "
            "ClaudeBot, PerplexityBot, Google-Extended) alongside /llms.txt and /llms-full.txt status."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "Public domain or URL to inspect (e.g., 'modelcontextprotocol.io').",
                },
                "include_deep_probes": {
                    "type": "boolean",
                    "description": "Also inspect /llms-full.txt.",
                    "default": True,
                },
            },
            "required": ["url"],
        },
    },
]

RESOURCE_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "uri": "site-audit://scoring-rubric",
        "name": "AI-Readiness & Technical SEO 100-Point Scoring Rubric",
        "description": "Dimension weights, checks, and letter-grade thresholds.",
        "mimeType": "application/json",
    },
    {
        "uri": "site-audit://pricing",
        "name": "Pay-Per-Event Pricing Plan",
        "description": "Apify Pay-Per-Event (PPE) event definitions and USD rates.",
        "mimeType": "application/json",
    },
]


class SiteAuditMcpServer:
    """Stateless JSON-RPC 2.0 MCP server wrapping SiteAuditEngine."""

    def __init__(self, engine: Optional[SiteAuditEngine] = None) -> None:
        self._engine = engine or SiteAuditEngine()

    def handle_request(self, request: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
        """Process a single JSON-RPC 2.0 request object and return a response dict (or None for notifications)."""
        if not isinstance(request, Mapping):
            return self._error(None, -32600, "Invalid Request: expected JSON object.")

        req_id = request.get("id")
        method = request.get("method")
        params = request.get("params") if isinstance(request.get("params"), Mapping) else {}

        if not isinstance(method, str) or not method:
            return self._error(req_id, -32600, "Invalid Request: missing method.")

        if method.startswith("notifications/"):
            return None

        if method == "initialize":
            return self._result(
                req_id,
                {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                    "serverInfo": {
                        "name": "ai-site-seo-llms-audit-mcp",
                        "version": __version__,
                    },
                },
            )

        if method == "ping":
            return self._result(req_id, {})

        if method == "tools/list":
            return self._result(req_id, {"tools": TOOL_DEFINITIONS})

        if method == "tools/call":
            return self._handle_tool_call(req_id, params)

        if method == "resources/list":
            return self._result(req_id, {"resources": RESOURCE_DEFINITIONS})

        if method == "resources/read":
            return self._handle_resource_read(req_id, params)

        return self._error(req_id, -32601, f"Method not found: {method}")

    def _handle_tool_call(
        self, req_id: Any, params: Mapping[str, Any]
    ) -> Dict[str, Any]:
        tool_name = str(params.get("name") or "").strip()
        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, Mapping):
            return self._error(req_id, -32602, "Tool arguments must be a JSON object.")

        if tool_name == "audit_site_readiness":
            config = AuditConfig.from_input(arguments)
            result = self._engine.run(config)
            summary = result.to_summary_dict()
            return self._result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(summary, indent=2, ensure_ascii=True),
                        }
                    ],
                    "structuredContent": summary,
                    "isError": False,
                },
            )

        if tool_name == "get_audit_report_markdown":
            config = AuditConfig.from_input(arguments)
            result = self._engine.run(config)
            return self._result(
                req_id,
                {
                    "content": [{"type": "text", "text": result.markdown_report}],
                    "structuredContent": {
                        "run_timestamp": result.run_timestamp,
                        "total_audited": result.total_audited,
                        "average_score": result.average_score,
                        "billing": result.billing,
                        "markdown_report": result.markdown_report,
                    },
                    "isError": False,
                },
            )

        if tool_name == "check_ai_crawler_policy":
            single_args = dict(arguments)
            single_args["max_sites"] = 1
            config = AuditConfig.from_input(single_args)
            result = self._engine.run(config)
            site = result.sites[0] if result.sites else None
            payload = {
                "run_timestamp": result.run_timestamp,
                "url": site.final_url if site else "",
                "status": site.status if site else "error",
                "ai_readiness_score": site.ai_readiness_score if site else 0.0,
                "ai_crawler_summary": site.ai_crawler_summary if site else "unknown",
                "robots": site.robots.to_dict() if site else {},
                "llms_txt": site.llms_txt.to_dict() if site else {},
                "llms_full_txt": (
                    site.llms_full_txt.to_dict()
                    if (site and site.llms_full_txt is not None)
                    else None
                ),
                "billing": result.billing,
            }
            return self._result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(payload, indent=2, ensure_ascii=True),
                        }
                    ],
                    "structuredContent": payload,
                    "isError": False,
                },
            )

        return self._error(req_id, -32602, f"Unknown tool: {tool_name}")

    def _handle_resource_read(
        self, req_id: Any, params: Mapping[str, Any]
    ) -> Dict[str, Any]:
        uri = str(params.get("uri") or "").strip()
        if uri == "site-audit://scoring-rubric":
            text = json.dumps(get_scoring_rubric(), indent=2, ensure_ascii=True)
            return self._result(
                req_id,
                {
                    "contents": [
                        {"uri": uri, "mimeType": "application/json", "text": text}
                    ]
                },
            )
        if uri == "site-audit://pricing":
            text = json.dumps(_load_pricing_plan(), indent=2, ensure_ascii=True)
            return self._result(
                req_id,
                {
                    "contents": [
                        {"uri": uri, "mimeType": "application/json", "text": text}
                    ]
                },
            )
        return self._error(req_id, -32602, f"Unknown resource URI: {uri}")

    def serve_stdio(
        self,
        stdin: Optional[IO[str]] = None,
        stdout: Optional[IO[str]] = None,
    ) -> None:
        """Serve newline-delimited JSON-RPC 2.0 MCP traffic over stdio."""
        in_stream = stdin or sys.stdin
        out_stream = stdout or sys.stdout

        for raw_line in in_stream:
            line = raw_line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
            except json.JSONDecodeError as exc:
                resp = self._error(None, -32700, f"Parse error: {exc}")
                out_stream.write(json.dumps(resp, ensure_ascii=True) + "\n")
                out_stream.flush()
                continue

            response = self.handle_request(request)
            if response is not None:
                out_stream.write(json.dumps(response, ensure_ascii=True) + "\n")
                out_stream.flush()

    @staticmethod
    def _result(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _error(req_id: Any, code: int, message: str) -> Dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": code, "message": message},
        }


def run_mcp_stdio(engine: Optional[SiteAuditEngine] = None) -> int:
    server = SiteAuditMcpServer(engine=engine)
    server.serve_stdio()
    return 0
