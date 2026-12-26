"""Example integration test for a report consuming different API shapes."""

import unittest
from pathlib import Path

from scopefixtures import Policy

POLICY = Policy.load(Path(__file__).resolve().parents[1] / "examples" / "tickets.json")


def billing_report(tickets):
    return [
        {
            "ticket": ticket["ticket_id"],
            "refund": ticket["refund_cents"],
            "contact": ticket.get("customer_email", "Unavailable"),
        }
        for ticket in tickets
    ]


class BillingReportTests(unittest.TestCase):
    def test_northern_report_shows_contact(self):
        tickets = list(POLICY.rows("billing", "north", count=2))
        report = billing_report(tickets)
        self.assertEqual(report[0]["contact"], tickets[0]["customer_email"])

    def test_southern_report_handles_missing_key(self):
        tickets = list(POLICY.rows("billing", "south", count=2))
        self.assertNotIn("customer_email", tickets[0])
        report = billing_report(tickets)
        self.assertEqual(report[0]["contact"], "Unavailable")
        self.assertEqual(report[0]["refund"], tickets[0]["refund_cents"])
