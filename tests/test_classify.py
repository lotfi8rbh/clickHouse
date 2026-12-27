import json

import pytest

from triage.classify import RESULTS_PATH, classify_by_rules, evaluate


@pytest.mark.parametrize("text, expected", [
    ("Memory limit exceeded on GROUP BY", "memory_limit"),
    ("La mémoire est pleine", "memory_limit"),            # accents are ignored
    ("Our Kafka consumer is stuck", "ingestion_kafka"),
    ("Question about my invoice", "cloud_billing"),
    ("I forgot my password", "auth_access"),
    ("This query is slow", "slow_query"),
    ("Do you have stickers?", "other"),                   # no keyword at all
    ("Which program do you recommend?", "other"),         # "ram" inside a word
])
def test_rules(text, expected):
    assert classify_by_rules(text) == expected


def test_published_scores_are_reproducible():
    """The numbers in docs/results are the ones the code really gives."""
    published = json.loads(RESULTS_PATH.read_text())
    assert evaluate() == pytest.approx(published, abs=0.02)
