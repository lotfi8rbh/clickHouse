"""Step 5: keyword rules first, then TF-IDF + logistic regression."""

import json
import unicodedata

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score
from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict, train_test_split
from sklearn.pipeline import make_pipeline

from triage.db import ROOT
from triage.generate_tickets import CSV_PATH, TEMPLATE_IDS_PATH

RESULTS_PATH = ROOT / "docs/results/classifier.json"

# English and French keywords, lowercase and without accents.
# When two categories have the same score, the first one in this list wins.
RULES = {
    "memory_limit": ["memory limit", "code 241", "out of memory", "oom", "ram",
                     "max_memory_usage", "memoire"],
    "ingestion_kafka": ["kafka", "consumer", "too many parts", "clickpipe", "topic",
                        "ingest", "insert", "producer", "producteur"],
    "cloud_billing": ["invoice", "billing", "credit", "payment", "cost", "pricing",
                      "charged", "facture", "paiement", "tarif"],
    "auth_access": ["password", "authentication", "login", "sso", "privileges", "grant",
                    "access", "mot de passe", "authentification", "droits", "connexion"],
    "slow_query": ["slow", "timeout", "performance", "seconds", "full scan", "order by",
                   "primary key", "lent", "secondes"],
}


def normalise(text):
    """Lowercase and remove accents, so 'Mémoire' matches 'memoire'."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def classify_by_rules(text):
    """Count the keywords of each category that start a word. Most hits wins."""
    # Punctuation becomes a space, then " ram" cannot match inside "program".
    clean = "".join(c if c.isalnum() or c == "_" else " " for c in normalise(text))
    clean = " " + " ".join(clean.split())
    scores = {category: sum(f" {word}" in clean for word in words)
              for category, words in RULES.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "other"


def build_model():
    return make_pipeline(
        # Turn text into word and word-pair weights: frequent here, rare elsewhere.
        TfidfVectorizer(strip_accents="unicode", ngram_range=(1, 2), sublinear_tf=True),
        LogisticRegression(max_iter=1000),
    )


def evaluate():
    tickets = pd.read_csv(CSV_PATH).merge(pd.read_csv(TEMPLATE_IDS_PATH), on="id")
    text = tickets["subject"] + " " + tickets["body"]
    label = tickets["category"]

    # Test 1: a random 20 % of the tickets, same category mix as the rest.
    x_train, x_test, y_train, y_test = train_test_split(
        text, label, test_size=0.2, stratify=label, random_state=42)
    model = build_model().fit(x_train, y_train)

    # Test 2, harder: 5 rounds, and in each one the model is tested on ticket
    # templates it never saw. Test 1 cannot show this, because a template can
    # appear in both its training and its test part.
    folds = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)
    unseen = cross_val_predict(build_model(), text, label, cv=folds,
                               groups=tickets["template_id"])

    return {
        "test_tickets": len(x_test),
        "rules_accuracy": round(accuracy_score(y_test, x_test.map(classify_by_rules)), 3),
        "model_accuracy": round(accuracy_score(y_test, model.predict(x_test)), 3),
        "templates": int(tickets["template_id"].nunique()),
        "rules_accuracy_all_tickets": round(accuracy_score(label, text.map(classify_by_rules)), 3),
        "model_accuracy_unseen_wording": round(accuracy_score(label, unseen), 3),
    }


if __name__ == "__main__":
    results = evaluate()
    RESULTS_PATH.write_text(json.dumps(results, indent=2) + "\n")
    print(f"Test set: {results['test_tickets']} tickets (random 20 %)")
    print(f"  keyword rules  {results['rules_accuracy']:.1%}")
    print(f"  TF-IDF model   {results['model_accuracy']:.1%}")
    print("All 500 tickets, model tested only on wording it never saw")
    print(f"  keyword rules  {results['rules_accuracy_all_tickets']:.1%}")
    print(f"  TF-IDF model   {results['model_accuracy_unseen_wording']:.1%}")
