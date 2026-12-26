"""Professional Weekly Feedback Intelligence PDF Report Generator."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from feedback_intel.analysis.issues import prioritize_issues
from feedback_intel.analysis.trends import compute_time_trends, detect_trend_summary
from feedback_intel.models import PrioritizedIssue, SeverityTier


_BRAND_PRIMARY = colors.HexColor("#1E293B")
_BRAND_ACCENT = colors.HexColor("#2563EB")
_BG_LIGHT = colors.HexColor("#F8FAFC")
_BORDER_COLOR = colors.HexColor("#CBD5E1")
_SEVERITY_COLORS = {
    SeverityTier.CRITICAL: colors.HexColor("#DC2626"),
    SeverityTier.HIGH: colors.HexColor("#EA580C"),
    SeverityTier.MEDIUM: colors.HexColor("#D97706"),
    SeverityTier.LOW: colors.HexColor("#059669"),
}


def _render_trend_chart(trends_df: pd.DataFrame) -> io.BytesIO:
    """Render sentiment & volume trend chart as PNG bytes."""
    fig, ax1 = plt.subplots(figsize=(6.8, 2.8), dpi=180)
    x_labels = [pd.Timestamp(p).strftime("%b %d") for p in trends_df["period"]]
    x = range(len(x_labels))

    ax1.bar(x, trends_df["total_count"], color="#CBD5E1", alpha=0.65, label="Total Volume")
    ax1.set_ylabel("Feedback Volume", color="#475569", fontsize=9)
    ax1.tick_params(axis="y", labelcolor="#475569", labelsize=8)
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(x_labels, rotation=25, ha="right", fontsize=8)

    ax2 = ax1.twinx()
    ax2.plot(
        list(x),
        trends_df["avg_sentiment"],
        color="#2563EB",
        marker="o",
        linewidth=2.2,
        label="Avg Sentiment",
    )
    ax2.axhline(0.0, color="#94A3B8", linestyle="--", linewidth=0.9)
    ax2.set_ylabel("Avg Sentiment (-1 to +1)", color="#2563EB", fontsize=9)
    ax2.set_ylim(-1.0, 1.0)
    ax2.tick_params(axis="y", labelcolor="#2563EB", labelsize=8)

    ax1.set_title("Weekly Volume & Sentiment Trajectory", fontsize=10, fontweight="bold", pad=10)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=180)
    plt.close(fig)
    buf.seek(0)
    return buf


def _render_source_chart(df: pd.DataFrame) -> io.BytesIO:
    """Render sentiment distribution by source as PNG bytes."""
    pivot = (
        df.groupby(["source", "sentiment_label"])
        .size()
        .unstack(fill_value=0)
    )
    for col in ("Positive", "Neutral", "Negative"):
        if col not in pivot.columns:
            pivot[col] = 0
    pivot = pivot[["Positive", "Neutral", "Negative"]]

    fig, ax = plt.subplots(figsize=(6.8, 2.5), dpi=180)
    pivot.plot(
        kind="barh",
        stacked=True,
        ax=ax,
        color=["#10B981", "#F59E0B", "#EF4444"],
        edgecolor="white",
    )
    ax.set_title("Feedback Sentiment Breakdown by Source", fontsize=10, fontweight="bold", pad=8)
    ax.set_xlabel("Number of Reviews", fontsize=9)
    ax.set_ylabel("")
    ax.tick_params(labelsize=8)
    ax.legend(loc="lower right", frameon=True, fontsize=8)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=180)
    plt.close(fig)
    buf.seek(0)
    return buf


def generate_weekly_pdf(
    df: pd.DataFrame,
    output_path: str | Path | None = None,
    *,
    product_name: str = "Product Feedback Intelligence",
    report_period: str = "Weekly Executive Summary",
) -> bytes:
    """Generate a stakeholder-ready PDF report and optionally save to `output_path`."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        rightMargin=0.55 * inch,
        leftMargin=0.55 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=19,
        textColor=colors.white,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "ReportSubtitle",
        parent=styles["Normal"],
        fontSize=10,
        textColor=colors.HexColor("#E2E8F0"),
    )
    section_style = ParagraphStyle(
        "SectionHeader",
        parent=styles["Heading2"],
        fontSize=13,
        textColor=_BRAND_PRIMARY,
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "BodyTextCustom",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#334155"),
    )

    story: list = []

    # Header Banner
    generated_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    sources_str = ", ".join(sorted(df["source"].dropna().unique().tolist())) if not df.empty else "None"
    header_table = Table(
        [
            [Paragraph(f"<b>{product_name}</b>", title_style)],
            [Paragraph(f"{report_period} | Sources: {sources_str} | Generated: {generated_ts}", subtitle_style)],
        ],
        colWidths=[7.4 * inch],
    )
    header_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _BRAND_PRIMARY),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (0, 0), 12),
                ("BOTTOMPADDING", (0, -1), (0, -1), 12),
            ]
        )
    )
    story.append(header_table)
    story.append(Spacer(1, 12))

    if df.empty:
        story.append(Paragraph("No feedback data available for the selected filters.", body_style))
        doc.build(story)
        pdf_bytes = buf.getvalue()
        if output_path:
            Path(output_path).write_bytes(pdf_bytes)
        return pdf_bytes

    # KPI Summary
    total = len(df)
    avg_rating = df["rating"].dropna().mean() if df["rating"].notna().any() else None
    pos_pct = (df["sentiment_label"] == "Positive").mean() * 100
    neg_pct = (df["sentiment_label"] == "Negative").mean() * 100
    avg_sent = df["sentiment_score"].mean()
    trend_summary = detect_trend_summary(df, freq="W")
    issues: list[PrioritizedIssue] = prioritize_issues(df)
    critical_count = sum(1 for i in issues if i.severity == SeverityTier.CRITICAL)

    story.append(Paragraph("1. Executive KPI Summary", section_style))
    kpi_data = [
        ["Total Feedback", "Avg Rating", "Positive %", "Negative %", "Net Sentiment", "Trend"],
        [
            f"{total:,}",
            f"{avg_rating:.2f} / 5.0" if avg_rating is not None else "N/A",
            f"{pos_pct:.1f}%",
            f"{neg_pct:.1f}%",
            f"{avg_sent:+.3f}",
            f"{trend_summary.direction} ({trend_summary.sentiment_delta:+.3f})",
        ],
    ]
    kpi_table = Table(kpi_data, colWidths=[1.15 * inch, 1.15 * inch, 1.05 * inch, 1.05 * inch, 1.2 * inch, 1.8 * inch])
    kpi_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), _BRAND_ACCENT),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("BACKGROUND", (0, 1), (-1, 1), _BG_LIGHT),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, _BORDER_COLOR),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(kpi_table)
    story.append(Spacer(1, 8))
    story.append(
        Paragraph(
            f"<b>Executive Takeaway:</b> Analyzed <b>{total:,}</b> feedback items across {sources_str}. "
            f"Overall sentiment is <b>{trend_summary.direction}</b> "
            f"({trend_summary.negative_share_delta_pp:+.1f} pp change in negative share). "
            f"<b>{critical_count}</b> critical issue(s) and <b>{len(trend_summary.anomalies)}</b> "
            f"negative volume anomaly bucket(s) were flagged.",
            body_style,
        )
    )

    # Charts
    trends_df = compute_time_trends(df, freq="W")
    if not trends_df.empty and len(trends_df) >= 2:
        story.append(Paragraph("2. Sentiment & Source Trends", section_style))
        trend_img = _render_trend_chart(trends_df)
        story.append(Image(trend_img, width=7.1 * inch, height=2.9 * inch))
        story.append(Spacer(1, 6))

    source_img = _render_source_chart(df)
    story.append(Image(source_img, width=7.1 * inch, height=2.55 * inch))

    # Prioritized Issues Table
    story.append(Paragraph("3. Prioritized Issues & Critical Bugs", section_style))
    if issues:
        issue_rows = [
            ["Issue Category", "Severity", "Priority", "Neg. Mentions", "Avg Rating", "Recent Velocity"]
        ]
        for iss in issues[:8]:
            issue_rows.append(
                [
                    iss.category,
                    iss.severity.value,
                    f"{iss.priority_score:.1f} / 100",
                    f"{iss.negative_mentions} ({iss.negative_share_pct:.1f}%)",
                    f"{iss.avg_rating:.2f}" if iss.avg_rating is not None else "N/A",
                    f"{iss.trend_delta_pct:+.1f}%",
                ]
            )
        issue_table = Table(
            issue_rows,
            colWidths=[2.0 * inch, 0.9 * inch, 1.0 * inch, 1.25 * inch, 0.95 * inch, 1.3 * inch],
        )
        style_cmds = [
            ("BACKGROUND", (0, 0), (-1, 0), _BRAND_PRIMARY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("ALIGN", (1, 0), (-1, -1), "CENTER"),
            ("ALIGN", (0, 0), (0, -1), "LEFT"),
            ("GRID", (0, 0), (-1, -1), 0.5, _BORDER_COLOR),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _BG_LIGHT]),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]
        for row_idx, iss in enumerate(issues[:8], start=1):
            sev_color = _SEVERITY_COLORS.get(iss.severity, _BRAND_PRIMARY)
            style_cmds.append(("TEXTCOLOR", (1, row_idx), (1, row_idx), sev_color))
            style_cmds.append(("FONTNAME", (1, row_idx), (1, row_idx), "Helvetica-Bold"))

        issue_table.setStyle(TableStyle(style_cmds))
        story.append(issue_table)

        story.append(Paragraph("4. Key Verbatim Evidence & Recommended Actions", section_style))
        for iss in issues[:4]:
            quote = iss.sample_quotes[0] if iss.sample_quotes else "No verbatim available."
            kw_str = ", ".join(iss.top_keywords[:4]) if iss.top_keywords else "N/A"
            story.append(
                Paragraph(
                    f"<b>[{iss.severity.value}] {iss.category}</b> (Score: {iss.priority_score:.1f}) — "
                    f"<i>Keywords: {kw_str}</i><br/>"
                    f"Sample Quote: \"{quote[:220]}{'...' if len(quote) > 220 else ''}\"",
                    body_style,
                )
            )
            story.append(Spacer(1, 5))
    else:
        story.append(Paragraph("No critical or recurring negative issues detected.", body_style))

    doc.build(story)
    pdf_bytes = buf.getvalue()
    if output_path:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(output_path).write_bytes(pdf_bytes)
    return pdf_bytes
