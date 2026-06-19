"""
CLI entrypoint.

Subcommands to implement (Day 4):
    billing init                              -- create / migrate the DB
    billing customer add <name> <email> <country> [--state CODE]
    billing plan list
    billing subscribe <customer_id> <plan_id> [--trial-days N] [--discount CODE]
    billing bill run [--date YYYY-MM-DD]
    billing invoice show <invoice_id>          -- prints PLAIN TEXT invoice
    billing upgrade <subscription_id> <new_plan_id> [--date YYYY-MM-DD]   (STRETCH)
    billing demo                              -- run the scripted scenario

Use argparse with subparsers. Keep each subcommand handler in its own function.

PDF rendering is OUT OF SCOPE for the core project — `invoice show` should
print a clean PLAIN-TEXT invoice (see helper `format_invoice_text` below).
PDF generation is BONUS: see `billing_engine/pdf/renderer.py`.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date

from billing_engine.models import Invoice


def format_invoice_text(invoice: Invoice, customer_name: str, plan_name: str) -> str:
    """Render an invoice as a plain-text receipt. Pure function — easy to test."""
    # TODO Day 4
    #
    #     INVOICE #<id>
    #     ============================================================
    #     Customer: Alice Verma
    #     Plan:     Pro
    #     Period:   2026-01-01 to 2026-02-01
    #     ------------------------------------------------------------
    #     Base                                            ₹ 1000.00
    #     Discount (10%)                                  ₹  -100.00
    #     CGST (9%)                                       ₹    81.00
    #     SGST (9%)                                       ₹    81.00
    #     ------------------------------------------------------------
    #     TOTAL                                           ₹  1062.00
    #     Status: ISSUED
    #
    # Use invoice.line_items, invoice.total, invoice.status, invoice.period_start/end.
    raise NotImplementedError("Day 4: implement format_invoice_text")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="billing", description="Subscription Billing CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # TODO Day 4

    sub.add_parser("init", help="initialize the database")
    sub.add_parser("demo", help="run the demo scenario")
    # TODO Day 4

    args = parser.parse_args(argv)
    print(f"TODO: implement command '{args.cmd}'", file=sys.stderr)
    return 2


def run_demo() -> int:
    """Scripted end-to-end scenario for the `demo` subcommand.

    Should mirror `tests/test_demo_scenario.py::TestEndToEndScenario::test_full_lifecycle`
    and print a human-readable summary to stdout.
    """
    # TODO Day 4
    raise NotImplementedError("Day 4: implement run_demo")


if __name__ == "__main__":
    raise SystemExit(main())
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum
from typing import NamedTuple, Optional

from billing_engine.models import LedgerEntry, LedgerDirection, SubscriptionStatus, Invoice

class DunningState(Enum):
    SUCCEEDED = "SUCCEEDED"
    RETRYING = "RETRYING"
    FAILED_FINAL = "FAILED_FINAL"

class DunningOutcome(NamedTuple):
    state: DunningState
    attempt_no: int
    next_retry_at: Optional[datetime]

MAX_ATTEMPTS = 3
RETRY_DELAYS_DAYS = {1: 1, 2: 3, 3: 7}  # Map attempt_no to wait durations

class DunningProcess:
    def __init__(self, gateway, invoice_repo, attempt_repo, subscription_repo, ledger_repo):
        self.gateway = gateway
        self.invoice_repo = invoice_repo
        self.attempt_repo = attempt_repo
        self.subscription_repo = subscription_repo
        self.ledger_repo = ledger_repo

    def attempt(self, invoice: Invoice, customer_id: int, now: datetime) -> DunningOutcome:
        attempt_no = self.attempt_repo.count_for_invoice(invoice.id) + 1
        result = self.gateway.charge(invoice)

        if result.success:
            self.invoice_repo.mark_paid(invoice.id)
            self.ledger_repo.add(LedgerEntry(
                id=None, invoice_id=invoice.id, customer_id=customer_id,
                amount=invoice.total_amount, currency=invoice.subtotal.currency,
                direction=LedgerDirection.CREDIT,
                reason=f"Payment received for invoice {invoice.id}",
            ))
            self.attempt_repo.add(invoice.id, attempt_no, "SUCCESS", None, None)
            return DunningOutcome(DunningState.SUCCEEDED, attempt_no, None)

        if attempt_no >= MAX_ATTEMPTS:
            self.invoice_repo.mark_failed(invoice.id)
            self.subscription_repo.update_status(
                invoice.subscription_id, SubscriptionStatus.PAST_DUE,
                past_due_since=now.date(),
            )
            self.attempt_repo.add(invoice.id, attempt_no, "FAILED", result.failure_reason, None)
            return DunningOutcome(DunningState.FAILED_FINAL, attempt_no, None)

        delay = RETRY_DELAYS_DAYS.get(attempt_no, 1)
        next_retry = now + timedelta(days=delay)
        self.attempt_repo.add(invoice.id, attempt_no, "FAILED", result.failure_reason, next_retry)
        return DunningOutcome(DunningState.RETRYING, attempt_no, next_retry)

    @staticmethod
    def should_cancel(past_due_since: Optional[date], today: date, grace_days: int = 7) -> bool:
        if past_due_since is None:
            return False
        return (today - past_due_since).days >= grace_daysx