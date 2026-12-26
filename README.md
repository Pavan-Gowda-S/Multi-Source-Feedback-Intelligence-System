<div align="center">

<img src="docs/media/thumbnail.png" alt="Multi-Source Feedback Intelligence System Banner" width="100%" />

# 📊 Multi-Source Feedback Intelligence System

**Turn fragmented app store reviews and customer surveys into prioritized product insights & executive PDF reports — in real time.**

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Plotly](https://img.shields.io/badge/Plotly-Interactive_Charts-3F4F75?style=for-the-badge&logo=plotly&logoColor=white)](https://plotly.com/)
[![ReportLab](https://img.shields.io/badge/ReportLab-PDF_Reports-2563EB?style=for-the-badge)](https://www.reportlab.com/)
[![Tests](https://img.shields.io/badge/Pytest-10%2F10_Passing-10B981?style=for-the-badge&logo=pytest&logoColor=white)](#testing)

</div>

---

## 🎥 Product Walkthrough Video

> **Watch the full 1m 51s 1080p walkthrough** demonstrating live multi-source ingestion, anomaly alerts, 0–100 issue prioritization, live sentiment classification, and one-click Weekly PDF export:

📹 **[Download / Watch Full Demo Video (`Feedback_Intelligence_Demo.mp4`)](docs/media/Feedback_Intelligence_Demo.mp4)**

---

## ✨ Why This Exists

Product teams drown in scattered feedback across **Google Play Store**, **Apple App Store**, and **Survey tools** (Typeform, Google Forms, Zendesk, NPS exports). This system unifies all channels into a single, production-style intelligence pipeline:

| Capability | What It Does |
| :--- | :--- |
| **🔌 Zero-Key Multi-Source Ingestion** | Pulls live reviews from **Google Play** (`google-play-scraper`), **Apple App Store** (official iTunes RSS JSON feed), and **Survey CSVs** with smart column auto-detection & 0–10 NPS normalization. |
| **🧠 Confidence-Scored Sentiment** | Combines **VADER + TextBlob** in a calibrated ensemble producing `Positive` / `Neutral` / `Negative` labels, polarity scores `[-1, +1]`, and confidence `[0, 1]`. |
| **📈 Trend & Anomaly Detection** | Aggregates Daily/Weekly trajectories, computes sentiment slope & delta, and flags **z-score negative volume spikes** automatically. |
| **🔥 0–100 Issue Prioritization** | Clusters complaints into actionable product categories, extracts **TF-IDF keywords**, and ranks issues by frequency, negativity, velocity, and star-rating impact. |
| **📑 Executive Weekly PDF Reports** | Generates stakeholder-ready **ReportLab + Matplotlib** PDFs with KPI tables, embedded trend/source charts, prioritized bugs, and verbatim quotes. |

---

## 🏗️ System Architecture

```mermaid
flowchart LR
    subgraph Sources["1. Multi-Source Ingestion"]
        GP["Google Play\n(google-play-scraper)"]
        AS["Apple App Store\n(iTunes RSS JSON)"]
        CSV["Survey CSVs\n(Auto-Map + NPS)"]
        DEMO["45-Day Demo\nDataset"]
    end

    subgraph Core["2. Normalization & NLP Pipeline"]
        SCHEMA["Canonical Pydantic\nFeedbackItem"]
        SENT["VADER + TextBlob\nSentiment & Confidence"]
        CAT["Taxonomy Classifier\n& TF-IDF Keywords"]
        DB[("SQLite Store\n(source, id) Dedup")]
    end

    subgraph Insights["3. Intelligence & Outputs"]
        TREND["Trend & Z-Score\nAnomaly Detector"]
        PRIO["0–100 Issue\nPrioritization Engine"]
        UI["Streamlit Dashboard\n(4 Interactive Tabs)"]
        PDF["ReportLab Weekly\nPDF Generator"]
    end

    GP & AS & CSV & DEMO --> SCHEMA --> SENT --> CAT --> DB
    DB --> TREND & PRIO
    TREND & PRIO --> UI & PDF
```

---

## 📸 Dashboard Showcase

### 1. Executive KPIs, Anomaly Alerts & Sentiment Trends
Real-time KPI cards, automated negative-spike alert banners, and interactive Weekly/Daily sentiment & volume trajectories.

![Dashboard Overview and KPIs](docs/media/dashboard_overview.png)

### 2. Issue Prioritization Matrix & Verbatim Evidence
Ranks recurring complaints from `0` to `100` (`Critical`, `High`, `Medium`, `Low`) with TF-IDF keywords and representative customer quotes.

![Issue Prioritization Matrix](docs/media/issue_prioritization.png)

### 3. Live Feedback Analyzer & Filterable Explorer
Test any raw review or support comment in real time and export filtered, enriched records to CSV.

![Live Feedback Analyzer](docs/media/live_analyzer.png)

---

## 🧮 Issue Priority Scoring Formula

Each detected product issue category is scored on a **0–100 scale**:

$$\text{Priority Score} = \text{Frequency (35 pts)} + \text{Negativity Severity (30 pts)} + \text{Recent Velocity (20 pts)} + \text{Rating Impact (15 pts)}$$

- **Critical (`>= 70`)** | **High (`>= 50`)** | **Medium (`>= 30`)** | **Low (`< 30`)**

---

## 🚀 Quick Start

### 1. Clone & Install
```bash
git clone https://github.com/Pavan-Gowda-S/Multi-Source-Feedback-Intelligence-System.git
cd Multi-Source-Feedback-Intelligence-System

# Recommended: using uv
uv venv
uv pip install -r requirements.txt

# Or using standard pip
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Launch the Streamlit Dashboard
```bash
streamlit run app.py
```
On first launch, the app automatically seeds a realistic 45-day multi-source demo dataset so you can explore every chart, filter, and PDF export immediately. Use the **Sidebar** to fetch live reviews from:
- **Google Play Store** — e.g., `com.slack`, `com.whatsapp`, `com.spotify.music` *(no API key needed)*
- **Apple App Store (RSS)** — e.g., `618783545` (Slack), `310633997` (WhatsApp) *(no API key needed)*
- **Survey CSV Upload** — test with [`sample_data/sample_survey.csv`](sample_data/sample_survey.csv)

### 3. Run via Headless CLI
```bash
# Generate a weekly PDF report from demo + sample survey CSV
python cli.py --demo --csv sample_data/sample_survey.csv --pdf reports/weekly_report.pdf

# Fetch live Google Play + App Store reviews and export PDF
python cli.py --play-id com.slack --play-count 100 --appstore-id 618783545 --pdf reports/slack_weekly.pdf
```

---

## 📁 Project Structure

```text
├── app.py                              # 4-Tab Interactive Streamlit Dashboard
├── cli.py                              # Headless CLI for ingestion, analysis & PDF export
├── pyproject.toml                      # Project config (pytest, ruff)
├── requirements.txt                    # Python dependencies
├── sample_data/
│   └── sample_survey.csv               # Sample NPS survey export for testing
├── docs/media/                         # Demo video, thumbnail & clean UI screenshots
├── src/feedback_intel/
│   ├── models.py                       # Pydantic schemas (FeedbackItem, FetchResult, PrioritizedIssue)
│   ├── storage.py                      # SQLite persistence & (source, id) deduplication
│   ├── fetchers/
│   │   ├── base.py                     # BaseFetcher ABC & exponential backoff retry
│   │   ├── google_play.py              # Google Play Store review fetcher
│   │   ├── app_store.py                # Apple App Store RSS JSON feed fetcher
│   │   ├── csv_loader.py               # Survey CSV loader with auto-mapping & NPS normalization
│   │   └── demo_data.py                # 45-day multi-source demo dataset generator
│   ├── analysis/
│   │   ├── sentiment.py                # VADER + TextBlob ensemble with calibrated confidence
│   │   ├── trends.py                   # Weekly/Daily aggregation & z-score anomaly detection
│   │   ├── issues.py                   # Taxonomy classification, TF-IDF & 0-100 priority scoring
│   │   └── pipeline.py                 # End-to-end enrichment pipeline
│   └── reporting/
│       └── pdf_generator.py            # ReportLab + Matplotlib Weekly Executive PDF Report
└── tests/
    ├── test_fetchers.py                # Fetcher & error-handling unit tests
    └── test_analysis_and_reporting.py  # Sentiment, trend, issue, storage & PDF integration tests
```

---

## 🧪 Testing

```bash
pytest -v
```
All **10 unit & integration tests** cover mocked Google Play/App Store APIs, HTTP rate-limit/invalid-ID error handling, CSV auto-detection & NPS normalization, ensemble sentiment confidence, trend/anomaly detection, SQLite deduplication, and PDF binary generation.

---

## 🛡️ Error Handling & Rate Limits
- **No paid API keys required** — both `google-play-scraper` and Apple's public iTunes Customer Reviews RSS feed work out of the box.
- **Resilient retries** — `retry_with_backoff` handles transient network errors and HTTP `429` rate limits with exponential backoff and clear UI/CLI diagnostics.
