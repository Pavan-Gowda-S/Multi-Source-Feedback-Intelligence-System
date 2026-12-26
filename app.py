"""Streamlit Dashboard for the Multi-Source Feedback Intelligence System."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure `src/` is on sys.path when launched via `streamlit run app.py`
_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from feedback_intel.analysis.issues import classify_issue_category, extract_top_keywords, prioritize_issues
from feedback_intel.analysis.pipeline import enrich_items
from feedback_intel.analysis.sentiment import SentimentAnalyzer
from feedback_intel.analysis.trends import compute_time_trends, detect_trend_summary
from feedback_intel.fetchers.app_store import AppStoreRSSFetcher
from feedback_intel.fetchers.csv_loader import SurveyCSVFetcher, detect_csv_columns
from feedback_intel.fetchers.demo_data import generate_demo_feedback
from feedback_intel.fetchers.google_play import GooglePlayFetcher
from feedback_intel.models import SeverityTier
from feedback_intel.reporting.pdf_generator import generate_weekly_pdf
from feedback_intel.storage import FeedbackStore

st.set_page_config(
    page_title="Multi-Source Feedback Intelligence",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

SENTIMENT_COLORS = {
    "Positive": "#10B981",
    "Neutral": "#F59E0B",
    "Negative": "#EF4444",
}
SEVERITY_BADGES = {
    SeverityTier.CRITICAL: "🔴 CRITICAL",
    SeverityTier.HIGH: "🟠 HIGH",
    SeverityTier.MEDIUM: "🟡 MEDIUM",
    SeverityTier.LOW: "🟢 LOW",
}


@st.cache_resource
def get_store() -> FeedbackStore:
    return FeedbackStore()


@st.cache_resource
def get_analyzer() -> SentimentAnalyzer:
    return SentimentAnalyzer()


def _ingest_and_store(items, store: FeedbackStore, analyzer: SentimentAnalyzer) -> int:
    enriched = enrich_items(items, analyzer=analyzer)
    return store.upsert_items(enriched)


def main() -> None:
    store = get_store()
    analyzer = get_analyzer()

    # Seed realistic demo data automatically on first launch if DB is empty
    if store.count() == 0 and "demo_seeded" not in st.session_state:
        demo_items = generate_demo_feedback(days=45, total_items=180)
        _ingest_and_store(demo_items, store, analyzer)
        st.session_state["demo_seeded"] = True

    st.title("📊 Multi-Source Feedback Intelligence System")
    st.caption(
        "Aggregate Google Play, App Store RSS, and Survey CSVs — track sentiment trends, "
        "prioritize critical issues, and export executive weekly PDF reports."
    )

    # ---------------- Sidebar: Ingestion & Filters ----------------
    with st.sidebar:
        st.header("1. Data Ingestion")

        with st.expander("🤖 Google Play Store", expanded=False):
            gp_pkg = st.text_input("Package ID", value="com.slack", key="gp_pkg")
            gp_col1, gp_col2 = st.columns(2)
            gp_country = gp_col1.text_input("Country", value="us", key="gp_country")
            gp_count = gp_col2.number_input("Count", min_value=10, max_value=500, value=100, step=10)
            if st.button("Fetch Play Store", use_container_width=True):
                with st.spinner(f"Fetching Google Play reviews for {gp_pkg}..."):
                    res = GooglePlayFetcher().fetch(gp_pkg, count=int(gp_count), country=gp_country)
                for err in res.errors:
                    st.error(err)
                for warn in res.warnings:
                    st.warning(warn)
                if res.items:
                    saved = _ingest_and_store(res.items, store, analyzer)
                    st.success(f"Ingested {saved} Google Play reviews.")
                    st.rerun()

        with st.expander("🍎 Apple App Store (RSS)", expanded=False):
            as_id = st.text_input("Apple App ID (numeric)", value="618783545", key="as_id")
            as_col1, as_col2 = st.columns(2)
            as_country = as_col1.text_input("Country", value="us", key="as_country")
            as_pages = as_col2.number_input("Pages (50/pg)", min_value=1, max_value=10, value=2)
            if st.button("Fetch App Store RSS", use_container_width=True):
                with st.spinner(f"Fetching App Store RSS for ID {as_id}..."):
                    res = AppStoreRSSFetcher().fetch(as_id, country=as_country, max_pages=int(as_pages))
                for err in res.errors:
                    st.error(err)
                for warn in res.warnings:
                    st.warning(warn)
                if res.items:
                    saved = _ingest_and_store(res.items, store, analyzer)
                    st.success(f"Ingested {saved} App Store reviews.")
                    st.rerun()

        with st.expander("📄 Survey CSV Upload", expanded=False):
            uploaded = st.file_uploader("Upload Survey/Support CSV", type=["csv"])
            survey_name = st.text_input("Survey / Source Label", value="Customer_Survey.csv")
            col_map = None
            if uploaded is not None:
                preview_df = pd.read_csv(uploaded, nrows=5)
                uploaded.seek(0)
                detected = detect_csv_columns(list(preview_df.columns))
                cols = ["(None)"] + list(preview_df.columns)
                text_idx = cols.index(detected["content"]) if detected["content"] in cols else 0
                rate_idx = cols.index(detected["rating"]) if detected["rating"] in cols else 0
                date_idx = cols.index(detected["created_at"]) if detected["created_at"] in cols else 0

                sel_text = st.selectbox("Feedback Text Column*", cols, index=text_idx)
                sel_rate = st.selectbox("Rating / NPS Column", cols, index=rate_idx)
                sel_date = st.selectbox("Date Column", cols, index=date_idx)
                col_map = {
                    "content": None if sel_text == "(None)" else sel_text,
                    "rating": None if sel_rate == "(None)" else sel_rate,
                    "created_at": None if sel_date == "(None)" else sel_date,
                }
                if st.button("Import CSV", use_container_width=True):
                    res = SurveyCSVFetcher().fetch(
                        uploaded, survey_name=survey_name, column_map=col_map
                    )
                    for err in res.errors:
                        st.error(err)
                    for warn in res.warnings:
                        st.warning(warn)
                    if res.items:
                        saved = _ingest_and_store(res.items, store, analyzer)
                        st.success(f"Imported {saved} survey responses.")
                        st.rerun()

        db_col1, db_col2 = st.columns(2)
        if db_col1.button("Load Demo Data", use_container_width=True):
            demo_items = generate_demo_feedback(days=45, total_items=180)
            _ingest_and_store(demo_items, store, analyzer)
            st.success("Loaded 180 demo records.")
            st.rerun()
        if db_col2.button("Clear DB", use_container_width=True):
            store.clear()
            st.session_state["demo_seeded"] = True
            st.info("Database cleared.")
            st.rerun()

        st.divider()
        st.header("2. Dashboard Filters")

    raw_df = store.load_dataframe()
    if raw_df.empty:
        st.info(
            "No feedback records in the database. Use the sidebar to fetch reviews from "
            "Google Play, App Store RSS, upload a Survey CSV, or click **Load Demo Data**."
        )
        return

    with st.sidebar:
        min_dt = raw_df["created_at"].min().date()
        max_dt = raw_df["created_at"].max().date()
        date_range = st.date_input(
            "Date Range",
            value=(min_dt, max_dt),
            min_value=min_dt,
            max_value=max_dt,
        )

        available_sources = sorted(raw_df["source"].dropna().unique().tolist())
        selected_sources = st.multiselect("Sources", available_sources, default=available_sources)

        available_sentiments = ["Positive", "Neutral", "Negative"]
        selected_sentiments = st.multiselect(
            "Sentiment", available_sentiments, default=available_sentiments
        )

        rating_range = st.slider("Star Rating Range", 1.0, 5.0, (1.0, 5.0), step=0.5)
        include_unrated = st.checkbox("Include unrated feedback", value=True)
        keyword_query = st.text_input("Keyword Search", placeholder="e.g. crash, otp, refund")

    # Apply filters
    df = raw_df.copy()
    if isinstance(date_range, tuple) and len(date_range) == 2:
        start_d, end_d = date_range
        df = df[(df["created_at"].dt.date >= start_d) & (df["created_at"].dt.date <= end_d)]
    if selected_sources:
        df = df[df["source"].isin(selected_sources)]
    if selected_sentiments:
        df = df[df["sentiment_label"].isin(selected_sentiments)]

    rating_mask = df["rating"].between(rating_range[0], rating_range[1])
    if include_unrated:
        rating_mask = rating_mask | df["rating"].isna()
    df = df[rating_mask]

    if keyword_query.strip():
        q = keyword_query.strip().lower()
        df = df[
            df["content"].str.lower().str.contains(q, na=False)
            | df["title"].str.lower().str.contains(q, na=False)
        ]

    if df.empty:
        st.warning("No feedback matches the current filter criteria. Adjust filters in the sidebar.")
        return

    # ---------------- Top KPI Row & Anomaly Banner ----------------
    trend_summary = detect_trend_summary(df, freq="W")
    issues = prioritize_issues(df)
    critical_issues = [i for i in issues if i.severity == SeverityTier.CRITICAL]

    total_count = len(df)
    avg_rating = df["rating"].dropna().mean() if df["rating"].notna().any() else None
    pos_pct = (df["sentiment_label"] == "Positive").mean() * 100
    neg_pct = (df["sentiment_label"] == "Negative").mean() * 100
    avg_conf = df["confidence"].mean() * 100

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Total Feedback", f"{total_count:,}")
    k2.metric("Avg Rating", f"{avg_rating:.2f} ★" if avg_rating is not None else "N/A")
    k3.metric("Positive %", f"{pos_pct:.1f}%")
    k4.metric("Negative %", f"{neg_pct:.1f}%")
    k5.metric("Avg Confidence", f"{avg_conf:.1f}%")
    k6.metric(
        "Sentiment Trend",
        trend_summary.direction,
        delta=f"{trend_summary.sentiment_delta:+.3f}",
    )

    if critical_issues or trend_summary.anomalies:
        alert_parts = []
        if critical_issues:
            names = ", ".join(i.category for i in critical_issues[:3])
            alert_parts.append(f"**{len(critical_issues)} Critical Issue(s):** {names}")
        if trend_summary.anomalies:
            latest_anom = trend_summary.anomalies[-1]
            alert_parts.append(
                f"**Negative Spike Detected ({latest_anom['period']}):** "
                f"{latest_anom['negative_count']} negative items ({latest_anom['negative_pct']}%)"
            )
        st.error("🚨 " + " | ".join(alert_parts))

    # ---------------- Main Tabs ----------------
    tab_overview, tab_issues, tab_explorer, tab_pdf = st.tabs(
        [
            "📈 Overview & Trends",
            "🔥 Issue Prioritization",
            "🔍 Feedback Explorer & Live Analyzer",
            "📑 Weekly PDF Report",
        ]
    )

    with tab_overview:
        granularity = st.radio("Time Granularity", ["Weekly", "Daily"], horizontal=True)
        freq = "W" if granularity == "Weekly" else "D"
        trends_df = compute_time_trends(df, freq=freq)

        c1, c2 = st.columns([2, 1])
        with c1:
            st.subheader("Sentiment & Volume Over Time")
            if not trends_df.empty:
                fig_trend = go.Figure()
                fig_trend.add_trace(
                    go.Bar(
                        x=trends_df["period"],
                        y=trends_df["total_count"],
                        name="Volume",
                        marker_color="#CBD5E1",
                        opacity=0.6,
                        yaxis="y2",
                    )
                )
                fig_trend.add_trace(
                    go.Scatter(
                        x=trends_df["period"],
                        y=trends_df["avg_sentiment"],
                        name="Avg Sentiment",
                        mode="lines+markers",
                        line=dict(color="#2563EB", width=3),
                    )
                )
                fig_trend.update_layout(
                    yaxis=dict(title="Avg Sentiment (-1 to +1)", range=[-1, 1]),
                    yaxis2=dict(title="Volume", overlaying="y", side="right"),
                    legend=dict(orientation="h", y=1.12),
                    height=380,
                    margin=dict(l=20, r=20, t=30, b=20),
                )
                st.plotly_chart(fig_trend, use_container_width=True)

        with c2:
            st.subheader("Sentiment Distribution")
            fig_pie = px.pie(
                df,
                names="sentiment_label",
                color="sentiment_label",
                color_discrete_map=SENTIMENT_COLORS,
                hole=0.45,
            )
            fig_pie.update_layout(height=380, margin=dict(l=10, r=10, t=30, b=10))
            st.plotly_chart(fig_pie, use_container_width=True)

        c3, c4 = st.columns(2)
        with c3:
            st.subheader("Sentiment by Source")
            src_counts = df.groupby(["source", "sentiment_label"]).size().reset_index(name="count")
            fig_src = px.bar(
                src_counts,
                x="source",
                y="count",
                color="sentiment_label",
                color_discrete_map=SENTIMENT_COLORS,
                barmode="stack",
            )
            fig_src.update_layout(height=320, margin=dict(l=20, r=20, t=20, b=20))
            st.plotly_chart(fig_src, use_container_width=True)

        with c4:
            st.subheader("Star Rating Distribution")
            rated_df = df.dropna(subset=["rating"])
            if not rated_df.empty:
                fig_rate = px.histogram(
                    rated_df,
                    x="rating",
                    color="sentiment_label",
                    color_discrete_map=SENTIMENT_COLORS,
                    nbins=5,
                    barmode="group",
                )
                fig_rate.update_layout(height=320, margin=dict(l=20, r=20, t=20, b=20))
                st.plotly_chart(fig_rate, use_container_width=True)
            else:
                st.info("No numeric ratings in the current selection.")

    with tab_issues:
        st.subheader("Prioritized Product Issues & Recurring Complaints")
        if not issues:
            st.info("No recurring negative issue clusters detected in the selected feedback.")
        else:
            issue_df = pd.DataFrame(
                [
                    {
                        "Category": i.category,
                        "Severity": SEVERITY_BADGES[i.severity],
                        "Priority Score": i.priority_score,
                        "Negative Mentions": i.negative_mentions,
                        "Neg Share %": i.negative_share_pct,
                        "Avg Sentiment": i.avg_sentiment,
                        "Avg Rating": i.avg_rating,
                        "Recent Velocity %": i.trend_delta_pct,
                    }
                    for i in issues
                ]
            )
            m_col1, m_col2 = st.columns([1.2, 1])
            with m_col1:
                st.dataframe(issue_df, use_container_width=True, hide_index=True)
            with m_col2:
                fig_matrix = px.scatter(
                    issue_df,
                    x="Negative Mentions",
                    y="Priority Score",
                    size="Priority Score",
                    color="Category",
                    hover_data=["Avg Sentiment", "Recent Velocity %"],
                    title="Issue Priority Matrix",
                )
                fig_matrix.update_layout(height=320, margin=dict(l=10, r=10, t=35, b=10))
                st.plotly_chart(fig_matrix, use_container_width=True)

            st.divider()
            st.subheader("Issue Drill-Down & Verbatim Evidence")
            for iss in issues:
                header = (
                    f"{SEVERITY_BADGES[iss.severity]}  **{iss.category}** — "
                    f"Priority: **{iss.priority_score}/100** | "
                    f"Negative Mentions: **{iss.negative_mentions}** ({iss.negative_share_pct}%) | "
                    f"Recent Velocity: **{iss.trend_delta_pct:+.1f}%**"
                )
                with st.expander(header, expanded=(iss.severity == SeverityTier.CRITICAL)):
                    st.write(f"**Affected Sources:** {', '.join(iss.affected_sources)}")
                    st.write(f"**Top Keywords:** {', '.join(iss.top_keywords) or 'N/A'}")
                    st.write("**Representative Customer Quotes:**")
                    for quote in iss.sample_quotes:
                        st.markdown(f"> *\"{quote}\"*")

        neg_texts = df[df["sentiment_label"] == "Negative"]["content"].tolist()
        if neg_texts:
            top_neg_kw = extract_top_keywords(neg_texts, top_n=10)
            st.info(f"**Top Keywords in Negative Feedback:** {', '.join(top_neg_kw)}")

    with tab_explorer:
        st.subheader("Single Feedback Live Analyzer")
        la_col1, la_col2 = st.columns([3, 1])
        sample_text = la_col1.text_input(
            "Test any review or survey comment",
            placeholder="e.g. App crashes every time I try to upload a photo after the new update!",
        )
        if sample_text.strip():
            pred = analyzer.predict(sample_text)
            cat = classify_issue_category(sample_text)
            st.success(
                f"**Sentiment:** {pred.label} (`{pred.score:+.3f}`) | "
                f"**Confidence:** `{pred.confidence * 100:.1f}%` | "
                f"**Detected Issue:** `{cat}`"
            )

        st.divider()
        st.subheader(f"Filtered Feedback Records ({len(df):,})")
        display_cols = [
            "created_at",
            "source",
            "rating",
            "sentiment_label",
            "sentiment_score",
            "confidence",
            "issue_category",
            "title",
            "content",
            "author",
        ]
        st.dataframe(
            df[display_cols].sort_values("created_at", ascending=False),
            use_container_width=True,
            hide_index=True,
        )
        csv_export = df[display_cols].to_csv(index=False).encode("utf-8")
        st.download_button(
            "⬇️ Export Filtered Data as CSV",
            data=csv_export,
            file_name="filtered_feedback_intelligence.csv",
            mime="text/csv",
        )

    with tab_pdf:
        st.subheader("Generate Stakeholder-Ready Weekly PDF Report")
        r_col1, r_col2 = st.columns(2)
        prod_name = r_col1.text_input("Product / App Name", value="Acme Workspace App")
        period_label = r_col2.text_input("Report Period Label", value="Weekly Insight Report")

        if st.button("📄 Build Weekly PDF Report", type="primary"):
            with st.spinner("Generating charts and compiling PDF..."):
                pdf_bytes = generate_weekly_pdf(
                    df,
                    product_name=prod_name,
                    report_period=period_label,
                )
            st.session_state["latest_pdf"] = pdf_bytes
            st.success("Weekly PDF Report generated successfully!")

        if "latest_pdf" in st.session_state:
            st.download_button(
                "⬇️ Download Weekly Insight Report (PDF)",
                data=st.session_state["latest_pdf"],
                file_name="weekly_feedback_intelligence_report.pdf",
                mime="application/pdf",
            )


if __name__ == "__main__":
    main()
