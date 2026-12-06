"""Apify Actor and local CLI entrypoint for AI Site Readiness & Technical SEO Audit MCP."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from src.engine import SiteAuditEngine
from src.mcp_server import run_mcp_stdio
from src.models import AuditConfig


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-site-seo-llms-audit-mcp",
        description=(
            "Audit public websites for AI readiness (llms.txt/llms-full.txt & AI crawler policy), "
            "Technical SEO, XML Sitemaps, TLS certificates, security headers, and tech stack."
        ),
    )
    parser.add_argument(
        "--url",
        type=str,
        default=None,
        help="Single public domain or URL to audit (e.g., https://modelcontextprotocol.io).",
    )
    parser.add_argument(
        "--urls",
        type=str,
        default=None,
        help="Comma-separated list of public domains or URLs to audit.",
    )
    parser.add_argument(
        "--no-deep-probes",
        action="store_true",
        help="Disable /llms-full.txt and child sitemap probing.",
    )
    parser.add_argument(
        "--max-child-sitemaps",
        type=int,
        default=2,
        help="Max child sitemaps to probe for a sitemapindex (1-5).",
    )
    parser.add_argument(
        "--max-sites",
        type=int,
        default=10,
        help="Maximum number of sites to audit (1-50).",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=15.0,
        help="Per-request HTTP/TLS timeout in seconds (3-60).",
    )
    parser.add_argument(
        "--max-budget-usd",
        type=float,
        default=None,
        help="Optional finite PPE budget cap in USD.",
    )
    parser.add_argument(
        "--format",
        choices=("json", "markdown"),
        default="json",
        help="Stdout format for local CLI execution.",
    )
    parser.add_argument(
        "--output-json",
        type=str,
        default=None,
        help="Optional file path to write the full JSON audit summary.",
    )
    parser.add_argument(
        "--output-md",
        type=str,
        default=None,
        help="Optional file path to write AUDIT_REPORT.md.",
    )
    parser.add_argument(
        "--mcp",
        action="store_true",
        help="Run as a JSON-RPC 2.0 stdio Model Context Protocol (MCP) server.",
    )
    return parser


def _config_from_cli_args(args: argparse.Namespace) -> AuditConfig:
    raw: Dict[str, Any] = {
        "include_deep_probes": not args.no_deep_probes,
        "max_child_sitemaps": args.max_child_sitemaps,
        "max_sites": args.max_sites,
        "timeout_seconds": args.timeout_seconds,
    }
    if args.url is not None:
        raw["url"] = args.url
    if args.urls is not None:
        raw["urls"] = args.urls
    if args.max_budget_usd is not None:
        raw["max_budget_usd"] = args.max_budget_usd

    return AuditConfig.from_input(
        raw,
        env_max_charge_usd=os.environ.get("ACTOR_MAX_TOTAL_CHARGE_USD"),
    )


def run_cli(
    argv: Optional[Sequence[str]] = None,
    engine: Optional[SiteAuditEngine] = None,
) -> int:
    """Execute the standalone CLI or MCP stdio server."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.mcp:
        return run_mcp_stdio(engine=engine)

    config = _config_from_cli_args(args)
    active_engine = engine or SiteAuditEngine()
    result = active_engine.run(config)
    summary = result.to_summary_dict()

    if args.output_json:
        out_json = Path(args.output_json)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(
            json.dumps(summary, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )

    if args.output_md:
        out_md = Path(args.output_md)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(result.markdown_report, encoding="utf-8")

    if args.format == "markdown":
        sys.stdout.write(result.markdown_report)
    else:
        sys.stdout.write(json.dumps(summary, indent=2, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    return 0


async def run_apify_actor() -> None:
    """Run inside the Apify platform runtime with PPE charging and Dataset/KV outputs."""
    from apify import Actor  # type: ignore[import-not-found]

    async with Actor:
        raw_input = await Actor.get_input() or {}
        config = AuditConfig.from_input(
            raw_input,
            env_max_charge_usd=os.environ.get("ACTOR_MAX_TOTAL_CHARGE_USD"),
        )
        engine = SiteAuditEngine()
        result = await asyncio.to_thread(engine.run, config)

        charge_fn = getattr(Actor, "charge", None)
        if callable(charge_fn):
            for event_name, count in result.billing.get("events", {}).items():
                if count > 0:
                    try:
                        await charge_fn(event_name=event_name, count=int(count))
                    except Exception as exc:  # pragma: no cover - platform SDK fallback
                        Actor.log.warning(
                            f"PPE charge warning for {event_name} x{count}: {exc}"
                        )

        if result.sites:
            await Actor.push_data([site.to_dict() for site in result.sites])

        await Actor.set_value("OUTPUT", result.to_summary_dict())
        await Actor.set_value(
            "AUDIT_REPORT.md",
            result.markdown_report,
            content_type="text/markdown",
        )
        Actor.log.info(
            f"Completed AI Site Audit run: requested={result.total_requested}, "
            f"audited={result.total_audited}, avg_score={result.average_score}, "
            f"total_usd={result.billing.get('total_usd')}"
        )


def _should_use_apify_runtime(argv: Sequence[str]) -> bool:
    if argv:
        return False
    if os.environ.get("APIFY_IS_AT_HOME", "").strip().lower() in ("1", "true", "yes"):
        return True
    try:
        import apify  # noqa: F401  # type: ignore[import-not-found]
    except ImportError:
        return False
    return bool(os.environ.get("APIFY_DEFAULT_KEY_VALUE_STORE_ID"))


def main(argv: Optional[Sequence[str]] = None) -> int:
    effective_argv = list(sys.argv[1:] if argv is None else argv)
    if _should_use_apify_runtime(effective_argv):
        asyncio.run(run_apify_actor())
        return 0
    return run_cli(effective_argv)


if __name__ == "__main__":
    raise SystemExit(main())
