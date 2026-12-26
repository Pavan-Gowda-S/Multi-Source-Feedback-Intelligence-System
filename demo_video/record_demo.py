"""Scripted 1080p Playwright demo recorder with animated DOM cursor & click ripples."""

from __future__ import annotations

import json
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
RAW_DIR = BASE_DIR / "raw_recordings"
RAW_DIR.mkdir(parents=True, exist_ok=True)

APP_URL = "http://localhost:8512"

CURSOR_JS = """
(() => {
  if (document.getElementById('demo-cursor')) return;
  const style = document.createElement('style');
  style.textContent = `
    #demo-cursor {
      position: fixed;
      width: 24px;
      height: 24px;
      border-radius: 50%;
      background: rgba(37, 99, 235, 0.85);
      border: 3px solid #ffffff;
      box-shadow: 0 0 14px rgba(37, 99, 235, 0.85);
      pointer-events: none;
      z-index: 999999;
      transform: translate(-50%, -50%);
      transition: left 0.35s cubic-bezier(0.22, 1, 0.36, 1), top 0.35s cubic-bezier(0.22, 1, 0.36, 1), transform 0.15s ease;
    }
    .demo-ripple {
      position: fixed;
      width: 18px;
      height: 18px;
      border-radius: 50%;
      border: 3px solid #38bdf8;
      pointer-events: none;
      z-index: 999998;
      transform: translate(-50%, -50%) scale(1);
      animation: demoRipple 0.6s ease-out forwards;
    }
    @keyframes demoRipple {
      to { transform: translate(-50%, -50%) scale(3.2); opacity: 0; }
    }
  `;
  document.head.appendChild(style);
  const cursor = document.createElement('div');
  cursor.id = 'demo-cursor';
  cursor.style.left = '960px';
  cursor.style.top = '540px';
  document.body.appendChild(cursor);

  window.__moveCursor = (x, y) => {
    cursor.style.left = x + 'px';
    cursor.style.top = y + 'px';
  };
  window.__clickRipple = (x, y) => {
    const r = document.createElement('div');
    r.className = 'demo-ripple';
    r.style.left = x + 'px';
    r.style.top = y + 'px';
    document.body.appendChild(r);
    setTimeout(() => r.remove(), 650);
  };
})();
"""


def _move_and_click(page: Page, locator, pause_ms: int = 700) -> None:
    locator.scroll_into_view_if_needed()
    box = locator.bounding_box()
    if box:
        x = box["x"] + box["width"] / 2
        y = box["y"] + box["height"] / 2
        page.evaluate(f"window.__moveCursor({x:.1f}, {y:.1f})")
        page.wait_for_timeout(420)
        page.evaluate(f"window.__clickRipple({x:.1f}, {y:.1f})")
    locator.click()
    page.wait_for_timeout(pause_ms)


def _move_to(page: Page, x: float, y: float, wait_ms: int = 500) -> None:
    page.evaluate(f"window.__moveCursor({x:.1f}, {y:.1f})")
    page.wait_for_timeout(wait_ms)


def main() -> None:
    durations = json.loads((ASSETS_DIR / "durations.json").read_text(encoding="utf-8"))
    timings: dict[str, dict[str, float]] = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            record_video_dir=str(RAW_DIR),
            record_video_size={"width": 1920, "height": 1080},
        )
        t0 = time.monotonic()
        page = ctx.new_page()
        page.goto(APP_URL, wait_until="networkidle")
        # Wait for dashboard title & KPIs to render completely
        page.get_by_text("Multi-Source Feedback Intelligence System").wait_for(
            state="visible", timeout=30000
        )
        page.get_by_text("Total Feedback").wait_for(state="visible", timeout=30000)
        page.wait_for_timeout(1800)
        page.evaluate(CURSOR_JS)

        def mark_start(sid: str) -> float:
            now = time.monotonic() - t0
            timings[sid] = {"start": now}
            return now

        def mark_end(sid: str, start_t: float) -> None:
            target_dur = durations[sid] + 0.4
            elapsed = (time.monotonic() - t0) - start_t
            if elapsed < target_dur:
                page.wait_for_timeout(int((target_dur - elapsed) * 1000))
            timings[sid]["end"] = time.monotonic() - t0

        # Scene 02: KPIs & Anomaly Banner
        s = mark_start("02_kpis")
        _move_to(page, 460, 260, 1200)
        _move_to(page, 850, 260, 1200)
        _move_to(page, 1300, 260, 1200)
        _move_to(page, 1650, 260, 1200)
        _move_to(page, 900, 345, 1800)  # Alert banner
        mark_end("02_kpis", s)

        # Scene 03: Multi-Source Ingestion & Filters in Sidebar
        s = mark_start("03_ingestion")
        _move_and_click(page, page.get_by_text("🤖 Google Play Store"), pause_ms=1400)
        _move_and_click(page, page.get_by_text("🍎 Apple App Store (RSS)"), pause_ms=1400)
        _move_and_click(page, page.get_by_text("📄 Survey CSV Upload"), pause_ms=1400)
        # Scroll sidebar down to show filters
        sidebar = page.locator('[data-testid="stSidebarContent"]')
        sidebar.evaluate("el => el.scrollTop = 420")
        _move_to(page, 170, 560, 1500)
        _move_to(page, 170, 740, 1500)
        sidebar.evaluate("el => el.scrollTop = 0")
        mark_end("03_ingestion", s)

        # Scene 04: Overview & Trends
        s = mark_start("04_trends")
        _move_to(page, 700, 520, 1500)
        _move_and_click(page, page.get_by_text("Daily", exact=True), pause_ms=2000)
        _move_and_click(page, page.get_by_text("Weekly", exact=True), pause_ms=1500)
        page.evaluate("window.scrollTo({top: 420, behavior: 'smooth'})")
        _move_to(page, 620, 700, 1500)
        _move_to(page, 1380, 700, 1500)
        page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
        mark_end("04_trends", s)

        # Scene 05: Issue Prioritization
        s = mark_start("05_issues")
        _move_and_click(page, page.get_by_role("tab", name="🔥 Issue Prioritization"), pause_ms=1800)
        _move_to(page, 650, 580, 1500)
        _move_to(page, 1450, 580, 1500)
        page.evaluate("window.scrollTo({top: 380, behavior: 'smooth'})")
        _move_to(page, 750, 680, 2000)
        page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
        mark_end("05_issues", s)

        # Scene 06: Feedback Explorer & Live Analyzer
        s = mark_start("06_explorer")
        _move_and_click(
            page,
            page.get_by_role("tab", name="🔍 Feedback Explorer & Live Analyzer"),
            pause_ms=1200,
        )
        inp = page.get_by_placeholder(
            "e.g. App crashes every time I try to upload a photo after the new update!"
        )
        _move_and_click(page, inp, pause_ms=400)
        inp.type(
            "App crashes every time I upload a PDF attachment after the new update!",
            delay=45,
        )
        inp.press("Enter")
        page.wait_for_timeout(1800)
        _move_to(page, 750, 620, 1800)
        mark_end("06_explorer", s)

        # Scene 07: Weekly PDF Report (first ~9.5s of scene 07, then Outro card in post)
        s = mark_start("07_pdf_outro")
        _move_and_click(page, page.get_by_role("tab", name="📑 Weekly PDF Report"), pause_ms=1000)
        _move_and_click(
            page,
            page.get_by_role("button", name="📄 Build Weekly PDF Report"),
            pause_ms=2600,
        )
        _move_to(page, 520, 640, 2000)
        # Keep recording at least 10s for UI portion before outro card
        elapsed = (time.monotonic() - t0) - s
        if elapsed < 10.2:
            page.wait_for_timeout(int((10.2 - elapsed) * 1000))
        timings["07_pdf_outro"]["end"] = time.monotonic() - t0

        video_path = page.video.path()
        ctx.close()
        browser.close()

    (ASSETS_DIR / "timings.json").write_text(json.dumps(timings, indent=2), encoding="utf-8")
    print(f"Recorded raw video: {video_path}")
    # Save latest video path
    (ASSETS_DIR / "raw_video_path.txt").write_text(str(video_path), encoding="utf-8")


if __name__ == "__main__":
    main()
