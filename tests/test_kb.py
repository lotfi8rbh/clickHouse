"""The knowledge base must be complete, and its check queries must run."""

import re

import pytest

from triage.db import ROOT

ARTICLES = sorted((ROOT / "docs/kb").glob("[0-9]*.md"))
SECTIONS = {
    "en": ["## Symptom", "## Cause", "## Fix", "## How to check"],
    "fr": ["## Symptôme", "## Cause", "## Solution", "## Comment vérifier"],
}


def test_five_articles_and_one_translation():
    assert len([a for a in ARTICLES if not a.name.endswith(".fr.md")]) == 5
    assert len([a for a in ARTICLES if a.name.endswith(".fr.md")]) == 1


@pytest.mark.parametrize("article", ARTICLES, ids=lambda a: a.name)
def test_article(article, client):
    text = article.read_text()
    sections = SECTIONS["fr" if article.name.endswith(".fr.md") else "en"]
    for section in sections:
        assert section in text, f"{section} is missing"

    # Run every SQL block of the last section. They only read system tables.
    client.command("SYSTEM FLUSH LOGS")  # creates system.query_log on a new server
    check_part = text.split(sections[-1])[1]
    queries = re.findall(r"```sql\n(.*?)```", check_part, re.DOTALL)
    assert queries, "no SQL to verify the fix"
    for query in queries:
        client.query(query.strip().rstrip(";"))
