"""Step 8: one-page dashboard. Run with: streamlit run app.py"""

import json

import altair as alt
import pandas as pd
import streamlit as st

from triage.benchmark import RESULTS_PATH as BENCHMARK_PATH
from triage.classify import RESULTS_PATH as CLASSIFIER_PATH
from triage.classify import classify_by_rules
from triage.db import get_client

BLUE = "#257de0"

st.set_page_config(page_title="CH Support Triage", layout="wide")


def bar_chart(data, value, label, title, order="-x"):
    """Horizontal bars with the value written at the end of each bar."""
    base = alt.Chart(data).encode(
        x=alt.X(value, title=title, axis=alt.Axis(tickCount=5)),
        y=alt.Y(label, title=None, sort=order, axis=alt.Axis(labelLimit=260)),
        tooltip=[label, alt.Tooltip(value, title=title, format=",.0f")],
    )
    bars = base.mark_bar(color=BLUE, size=18, cornerRadiusEnd=4)
    text = base.mark_text(align="left", dx=5).encode(text=alt.Text(value, format=",.0f"))
    st.altair_chart((bars + text).properties(height=230), width="stretch")


client = get_client()  # one connection per page load: queries share its session
st.title("CH Support Triage")
st.caption("Synthetic tickets, generated for this demo. No real customer data.")

# --- Key numbers ---
total, open_count, first_response, resolution = client.query("""
    SELECT count(),
           countIf(resolved_at IS NULL),
           median(dateDiff('minute', created_at, first_response_at)),
           median(dateDiff('hour', created_at, resolved_at))
    FROM tickets""").first_row
if total == 0:
    st.warning("No tickets yet. Run `make load` first.")
    st.stop()
classifier = json.loads(CLASSIFIER_PATH.read_text())

tiles = st.columns(5)
tiles[0].metric("Tickets", f"{total:,}")
tiles[1].metric("Open tickets", f"{open_count:,}")
tiles[2].metric("Median first response", f"{first_response:.0f} min")
tiles[3].metric("Median resolution", f"{resolution:.0f} h")
tiles[4].metric("Auto-categorised correctly", f"{classifier['rules_accuracy']:.0%}",
                help=f"Keyword rules on a test set of {classifier['test_tickets']} labelled tickets")

# --- Charts ---
left, middle, right = st.columns(3)
with left:
    st.subheader("Open tickets by priority")
    by_priority = client.query_df("""
        SELECT toString(priority) AS priority, countIf(resolved_at IS NULL) AS open_tickets
        FROM tickets GROUP BY priority""")
    bar_chart(by_priority, "open_tickets:Q", "priority:N", "Open tickets",
              order=["urgent", "high", "normal", "low"])
with middle:
    st.subheader("Tickets by category")
    # Read from the pre-aggregated table filled by the materialized view.
    by_category = client.query_df("""
        SELECT category, sum(tickets) AS tickets FROM tickets_daily GROUP BY category""")
    bar_chart(by_category, "tickets:Q", "category:N", "Tickets")
with right:
    st.subheader("First response by priority")
    by_response = client.query_df("""
        SELECT toString(priority) AS priority,
               median(dateDiff('minute', created_at, first_response_at)) AS minutes
        FROM tickets GROUP BY priority""")
    bar_chart(by_response, "minutes:Q", "priority:N", "Median minutes",
              order=["urgent", "high", "normal", "low"])

# --- Work queue ---
st.subheader("What to answer next")
queue = client.query_df("""
    SELECT id, toString(priority) AS priority, customer_tier AS tier, language,
           subject, body, created_at,
           if(first_response_at IS NULL, 'waiting for first reply', 'in progress') AS status
    FROM tickets
    WHERE resolved_at IS NULL
    -- urgent first, then paying customers, then the longest wait
    ORDER BY tickets.priority DESC, indexOf(['enterprise', 'pro', 'free'], customer_tier), created_at
    LIMIT 100""")
# The category shown is the one suggested by the rules, not the stored label.
queue.insert(4, "suggested category", (queue["subject"] + " " + queue["body"]).map(classify_by_rules))
st.dataframe(queue.drop(columns="body"), hide_index=True, height=250, width="stretch")

# --- Query fixes ---
st.subheader("Two query problems, before and after")
if BENCHMARK_PATH.exists():
    b = json.loads(BENCHMARK_PATH.read_text())

    def describe(name):
        r = b[name]
        time_text = f"{r['ms']:,} ms" if r["error_code"] == 0 else f"fails (code {r['error_code']})"
        return time_text, f"{r['read_rows']:,}", f"{r['memory_mib']:,} MiB"

    rows = [
        ("Filter on town", "Before: sorted by address", *describe("slow_before")),
        ("Filter on town", "After: ORDER BY (town, date)", *describe("slow_after")),
        ("GROUP BY with 15M groups, 2 GiB limit", "Before: all in memory", *describe("memory_before")),
        ("GROUP BY with 15M groups, 2 GiB limit", "After: spill to disk above 1 GiB", *describe("memory_after")),
    ]
    st.table(pd.DataFrame(rows, columns=["Query", "Version", "Time", "Rows read", "Peak memory"])
             .set_index("Query"))
    st.caption(f"UK property prices, 28 million rows, ClickHouse {b['clickhouse_version']}. "
               "Medians from system.query_log.")
else:
    st.info("Run `make benchmark` to fill this section.")
