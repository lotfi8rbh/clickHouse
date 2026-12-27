"""Step 2: generate 500 FICTIONAL support tickets. No real customer data.

Each ticket starts from a hand-written template in ticket_templates.py.
The same seed always gives the same CSV.
"""

import random
from datetime import datetime, timedelta

import pandas as pd

from triage.db import ROOT
from triage.ticket_templates import ASIDES, CLOSINGS, GREETINGS, TEMPLATES

CSV_PATH = ROOT / "data/synthetic_tickets.csv"
# Which template each ticket came from. Used only to test on unseen wording.
TEMPLATE_IDS_PATH = ROOT / "data/synthetic_ticket_templates.csv"

SEED = 42
N_TICKETS = 500
PERIOD_END = datetime(2026, 11, 30)  # fixed, so the file never depends on today
PERIOD_DAYS = 90

# How often each category appears (percent).
CATEGORY_WEIGHTS = {
    "slow_query": 25, "memory_limit": 15, "ingestion_kafka": 18,
    "cloud_billing": 14, "auth_access": 14, "other": 14,
}
# Typical minutes to a first response, and typical hours to a resolution.
RESPONSE_MINUTES = {"urgent": 15, "high": 45, "normal": 150, "low": 400}
RESOLUTION_HOURS = {"urgent": 6, "high": 24, "normal": 90, "low": 200}


def pick(rng, weights):
    """Pick one key of a {value: weight} dictionary."""
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def make_ticket(rng, ticket_id, created_at):
    """Build one ticket that nobody has answered yet."""
    category = pick(rng, CATEGORY_WEIGHTS)
    language = pick(rng, {"EN": 70, "FR": 30})
    number = rng.randrange(len(TEMPLATES[category][language]))
    subject, body = TEMPLATES[category][language][number]

    # Fill the {placeholders} so that two tickets are rarely identical.
    values = {
        "table": rng.choice(["events", "orders", "page_views", "sensor_data", "logs"]),
        "n": rng.randint(2, 90),
        "size": rng.choice(["200 million", "1.5 billion", "40 million", "12 billion"]),
    }
    parts = [rng.choice(GREETINGS[language]), body.format(**values)]
    if rng.random() < 0.15:  # real customers often mention a second topic
        parts.append(rng.choice(ASIDES[language]))
    parts.append(rng.choice(CLOSINGS[language]))

    return {
        "id": ticket_id,
        "created_at": created_at,
        "customer_tier": pick(rng, {"free": 30, "pro": 45, "enterprise": 25}),
        "channel": pick(rng, {"email": 40, "chat": 35, "slack": 20, "phone": 5}),
        "language": language,
        "subject": subject.format(**values),
        "body": " ".join(parts),
        "category": category,
        "priority": pick(rng, {"urgent": 8, "high": 22, "normal": 50, "low": 20}),
        "template_id": f"{category}-{language}-{number}",
    }


def add_support_times(rng, ticket):
    """Add first_response_at and resolved_at, or None if not reached yet."""
    # lognormvariate(0, s) has a median of 1 and a long tail, like real delays.
    response = timedelta(
        minutes=RESPONSE_MINUTES[ticket["priority"]] * rng.lognormvariate(0, 0.6))
    resolution = timedelta(
        hours=RESOLUTION_HOURS[ticket["priority"]] * rng.lognormvariate(0, 0.8))

    first_response_at = (ticket["created_at"] + response).replace(microsecond=0)
    resolved_at = (first_response_at + resolution).replace(microsecond=0)
    # Anything after the end of the period has not happened yet.
    ticket["first_response_at"] = first_response_at if first_response_at < PERIOD_END else None
    ticket["resolved_at"] = resolved_at if resolved_at < PERIOD_END else None
    return ticket


def generate(n=N_TICKETS, seed=SEED):
    rng = random.Random(seed)
    # Draw and sort the dates first, so that ids follow time.
    dates = sorted(
        PERIOD_END - timedelta(seconds=rng.randint(60, PERIOD_DAYS * 24 * 3600))
        for _ in range(n))
    return pd.DataFrame(
        [add_support_times(rng, make_ticket(rng, i, date))
         for i, date in enumerate(dates, start=1)])


if __name__ == "__main__":
    tickets = generate()
    tickets.drop(columns="template_id").to_csv(CSV_PATH, index=False)
    tickets[["id", "template_id"]].to_csv(TEMPLATE_IDS_PATH, index=False)
    print(f"Wrote {len(tickets)} synthetic tickets to {CSV_PATH.relative_to(ROOT)}")
