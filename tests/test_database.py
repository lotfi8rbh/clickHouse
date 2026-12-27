from triage.load_tickets import load


def test_row_count(loaded):
    assert loaded.command("SELECT count() FROM tickets") == 500


def test_loading_twice_does_not_duplicate(loaded):
    assert load(loaded) == 500
    assert loaded.command("SELECT sum(tickets) FROM tickets_daily") == 500


def test_empty_dates_are_null(loaded):
    # An open ticket must be NULL, not 1970-01-01.
    assert loaded.command("SELECT countIf(resolved_at IS NULL) FROM tickets") > 0
    assert loaded.command("SELECT countIf(resolved_at < created_at) FROM tickets") == 0


def test_materialized_view_matches_the_raw_table(loaded):
    from_view = loaded.query("""
        SELECT day, category, sum(tickets), medianMerge(first_response_minutes)
        FROM tickets_daily GROUP BY day, category ORDER BY day, category""").result_rows
    from_raw = loaded.query("""
        SELECT toDate(created_at) AS day, category, count(),
               median(dateDiff('minute', created_at, first_response_at))
        FROM tickets GROUP BY day, category ORDER BY day, category""").result_rows
    assert len(from_view) > 0
    assert from_view == from_raw


def test_priority_sorts_by_urgency(loaded):
    rows = loaded.query("SELECT DISTINCT priority FROM tickets ORDER BY priority DESC").result_rows
    assert [row[0] for row in rows] == ["urgent", "high", "normal", "low"]
