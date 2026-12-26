"""Generate Edge-TTS voiceover tracks, exact durations, title cards, and visor overlays."""

from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path

import edge_tts
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
ASSETS_DIR.mkdir(parents=True, exist_ok=True)

VOICE = "en-US-AndrewNeural"
WIDTH, HEIGHT = 1920, 1080


def _get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _probe_duration(audio_path: Path) -> float:
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(res.stdout.strip())


async def _synth_all(scenes: list[dict]) -> dict[str, float]:
    durations: dict[str, float] = {}
    for scene in scenes:
        sid = scene["id"]
        out_mp3 = ASSETS_DIR / f"vo_{sid}.mp3"
        comm = edge_tts.Communicate(scene["narration"], VOICE, rate="+4%")
        await comm.save(str(out_mp3))
        durations[sid] = _probe_duration(out_mp3)
        print(f"Synthesized {out_mp3.name}: {durations[sid]:.2f}s")
    return durations


def _render_title_card(scene: dict, out_path: Path, is_outro: bool = False) -> None:
    img = Image.new("RGBA", (WIDTH, HEIGHT), (15, 23, 42, 255))
    draw = ImageDraw.Draw(img)

    # Subtle accent gradient bars
    draw.rectangle([0, 0, WIDTH, 10], fill=(37, 99, 235, 255))
    draw.rectangle([0, HEIGHT - 10, WIDTH, HEIGHT], fill=(16, 185, 129, 255))

    # Center card
    card_box = [180, 240, WIDTH - 180, HEIGHT - 240]
    draw.rounded_rectangle(card_box, radius=28, fill=(30, 41, 59, 245), outline=(59, 130, 246, 200), width=3)

    font_badge = _get_font(26, bold=True)
    font_title = _get_font(62, bold=True)
    font_sub = _get_font(30, bold=False)
    font_footer = _get_font(24, bold=False)

    badge_text = "PRODUCT WALKTHROUGH DEMO" if not is_outro else "READY FOR PRODUCTION"
    draw.rounded_rectangle([240, 300, 650, 355], radius=18, fill=(37, 99, 235, 255))
    draw.text((265, 312), badge_text, font=font_badge, fill=(255, 255, 255, 255))

    title = (
        "Multi-Source Feedback\nIntelligence System"
        if not is_outro
        else "Start Analyzing Customer\nFeedback in Minutes"
    )
    draw.multiline_text((240, 395), title, font=font_title, fill=(248, 250, 252, 255), spacing=14)

    sub = (
        "Google Play  •  Apple App Store RSS  •  Survey CSVs\n"
        "Ensemble Sentiment  •  Trend & Anomaly Detection  •  Weekly PDF Reports"
        if not is_outro
        else "Run:  streamlit run app.py   |   cli.py --demo --pdf reports/weekly_report.pdf\n"
        "Modular Python  •  SQLite Deduplication  •  10/10 Automated Tests Passing"
    )
    draw.multiline_text((240, 585), sub, font=font_sub, fill=(148, 163, 184, 255), spacing=12)

    draw.text(
        (240, 745),
        "Built with Python, Streamlit, Plotly, VADER + TextBlob, Scikit-Learn & ReportLab",
        font=font_footer,
        fill=(16, 185, 129, 255),
    )

    img.convert("RGB").save(out_path)


def _render_visor_overlay(scene: dict, out_path: Path) -> None:
    """Render a transparent 1920x1080 PNG with a sleek top-right headover visor."""
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    font_badge = _get_font(18, bold=True)
    font_head = _get_font(24, bold=True)
    font_sub = _get_font(16, bold=False)

    # Top-right sleek headover visor card (sits cleanly in top-right whitespace)
    box_x1, box_y1, box_x2, box_y2 = WIDTH - 760, 18, WIDTH - 26, 128
    draw.rounded_rectangle(
        [box_x1, box_y1, box_x2, box_y2],
        radius=16,
        fill=(15, 23, 42, 232),
        outline=(59, 130, 246, 235),
        width=2,
    )
    draw.rectangle([box_x1, box_y1 + 14, box_x1 + 7, box_y2 - 14], fill=(16, 185, 129, 255))

    # Step badge inside top of card
    draw.ellipse([box_x1 + 22, box_y1 + 16, box_x1 + 34, box_y1 + 28], fill=(16, 185, 129, 255))
    draw.text((box_x1 + 44, box_y1 + 11), scene["badge"], font=font_badge, fill=(96, 165, 250, 255))
    draw.text((box_x1 + 22, box_y1 + 42), scene["headline"], font=font_head, fill=(248, 250, 252, 255))
    draw.text((box_x1 + 22, box_y1 + 78), scene["subline"], font=font_sub, fill=(148, 163, 184, 255))

    img.save(out_path)


def main() -> None:
    scenes = json.loads((BASE_DIR / "demo_script.json").read_text(encoding="utf-8"))
    durations = asyncio.run(_synth_all(scenes))
    (ASSETS_DIR / "durations.json").write_text(json.dumps(durations, indent=2), encoding="utf-8")

    _render_title_card(scenes[0], ASSETS_DIR / "card_intro.png", is_outro=False)
    _render_title_card(scenes[-1], ASSETS_DIR / "card_outro.png", is_outro=True)
    for scene in scenes[1:]:
        _render_visor_overlay(scene, ASSETS_DIR / f"visor_{scene['id']}.png")

    print("All voiceover tracks, title cards, and visor overlays generated.")


if __name__ == "__main__":
    main()
