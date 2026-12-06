"""Unit tests for micro-USD PPE billing ledger and infinite-budget safety."""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.billing import (
    BillingLedger,
    EVENT_ACTOR_START,
    EVENT_DEEP_PROBE,
    EVENT_SITE_AUDITED,
    normalize_budget_micro_usd,
)
from src.models import AuditConfig


class TestBillingLedger(unittest.TestCase):
    def test_infinite_and_nan_budgets_never_overflow(self) -> None:
        self.assertIsNone(normalize_budget_micro_usd(None))
        self.assertIsNone(normalize_budget_micro_usd(float("inf")))
        self.assertIsNone(normalize_budget_micro_usd(float("-inf")))
        self.assertIsNone(normalize_budget_micro_usd(float("nan")))

        ledger = BillingLedger(max_budget_usd=float("inf"))
        self.assertTrue(ledger.is_unlimited)
        self.assertIsNone(ledger.remaining_micro_usd())
        self.assertTrue(ledger.charge(EVENT_ACTOR_START, 1))
        self.assertTrue(ledger.charge(EVENT_SITE_AUDITED, 2))
        self.assertTrue(ledger.charge(EVENT_DEEP_PROBE, 2))
        self.assertFalse(ledger.budget_stopped)
        # 5000 + 30000 + 10000 = 45000 micro-USD = $0.045
        self.assertEqual(ledger.total_micro_usd, 45_000)
        self.assertEqual(ledger.total_usd, 0.045)

    def test_finite_budget_soft_stop_exact_micro_usd(self) -> None:
        callbacks = []
        # Budget: $0.020 -> start ($0.005) + 1 site ($0.015) = $0.020 -> deep probe ($0.005) stops!
        ledger = BillingLedger(
            max_budget_usd=0.02,
            charge_callback=lambda ev, cnt: callbacks.append((ev, cnt)),
        )
        self.assertFalse(ledger.is_unlimited)
        self.assertEqual(ledger.budget_micro_usd, 20_000)
        self.assertTrue(ledger.charge(EVENT_ACTOR_START, 1))
        self.assertTrue(ledger.charge(EVENT_SITE_AUDITED, 1))
        self.assertEqual(ledger.remaining_micro_usd(), 0)
        self.assertFalse(ledger.can_afford(EVENT_DEEP_PROBE, 1))
        self.assertFalse(ledger.charge(EVENT_DEEP_PROBE, 1))
        self.assertTrue(ledger.budget_stopped)
        self.assertEqual(ledger.total_micro_usd, 20_000)
        self.assertEqual(ledger.total_usd, 0.02)
        self.assertEqual(
            callbacks,
            [(EVENT_ACTOR_START, 1), (EVENT_SITE_AUDITED, 1)],
        )

    def test_negative_budget_and_unknown_event_rejected(self) -> None:
        with self.assertRaises(ValueError):
            BillingLedger(max_budget_usd=-0.5)

        ledger = BillingLedger()
        with self.assertRaises(ValueError):
            ledger.charge("unknown-event", 1)

    def test_config_handles_apify_inf_env_budget(self) -> None:
        cfg_inf = AuditConfig.from_input({}, env_max_charge_usd="inf")
        self.assertIsNone(cfg_inf.max_budget_usd)

        cfg_infinity = AuditConfig.from_input({}, env_max_charge_usd="Infinity")
        self.assertIsNone(cfg_infinity.max_budget_usd)

        cfg_capped = AuditConfig.from_input(
            {"maxBudgetCents": 30}, env_max_charge_usd="0.15"
        )
        self.assertEqual(cfg_capped.max_budget_usd, 0.15)

        cfg_cents = AuditConfig.from_input(
            {"maxBudgetCents": 25}, env_max_charge_usd=str(math.inf)
        )
        self.assertEqual(cfg_cents.max_budget_usd, 0.25)


if __name__ == "__main__":
    unittest.main()
