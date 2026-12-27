import pandas as pd

from triage.generate_tickets import CATEGORY_WEIGHTS, CSV_PATH, generate


def test_500_rows_with_unique_ids():
    tickets = generate()
    assert len(tickets) == 500
    assert tickets["id"].notna().all()
    assert tickets["id"].is_unique


def test_same_seed_gives_same_tickets():
    pd.testing.assert_frame_equal(generate(), generate())


def test_committed_csv_is_up_to_date():
    expected = generate().drop(columns="template_id").to_csv(index=False)
    assert CSV_PATH.read_text() == expected


def test_categories_and_time_order():
    tickets = generate()
    assert set(tickets["category"]) == set(CATEGORY_WEIGHTS)
    answered = tickets.dropna(subset=["first_response_at"])
    assert (answered["first_response_at"] >= answered["created_at"]).all()
    solved = tickets.dropna(subset=["resolved_at"])
    assert (solved["resolved_at"] >= solved["first_response_at"]).all()
