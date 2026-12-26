"""Composite Playwright screen recording, visor overlays, Edge-TTS voiceover, and SRT captions."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
SEGMENTS_DIR = BASE_DIR / "segments"
SEGMENTS_DIR.mkdir(parents=True, exist_ok=True)
FINAL_OUT = BASE_DIR / "Feedback_Intelligence_Demo.mp4"


def _run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def _fmt_srt_time(seconds: float) -> str:
    ms = int(round((seconds % 1) * 1000))
    total_s = int(seconds)
    s = total_s % 60
    m = (total_s // 60) % 60
    h = total_s // 3600
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _build_srt(scenes: list[dict], seg_durations: list[float], out_srt: Path) -> None:
    """Create proportional multi-cue SRT captions across all scenes."""
    cues: list[str] = []
    idx = 1
    cursor = 0.0

    for scene, seg_dur in zip(scenes, seg_durations):
        words = scene["narration"].split()
        # Split into ~11-word chunks for crisp 1-2 line captions
        chunks = [" ".join(words[i : i + 11]) for i in range(0, len(words), 11)]
        active_span = max(1.0, seg_dur - 0.35)
        total_chars = max(1, sum(len(c) for c in chunks))

        t = cursor + 0.15
        for chunk in chunks:
            dur = active_span * (len(chunk) / total_chars)
            cues.append(
                f"{idx}\n{_fmt_srt_time(t)} --> {_fmt_srt_time(t + dur)}\n{chunk}\n"
            )
            t += dur
            idx += 1
        cursor += seg_dur

    out_srt.write_text("\n".join(cues), encoding="utf-8")


def main() -> None:
    scenes = json.loads((BASE_DIR / "demo_script.json").read_text(encoding="utf-8"))
    durations = json.loads((ASSETS_DIR / "durations.json").read_text(encoding="utf-8"))
    timings = json.loads((ASSETS_DIR / "timings.json").read_text(encoding="utf-8"))
    raw_video = Path((ASSETS_DIR / "raw_video_path.txt").read_text(encoding="utf-8").strip())

    segment_files: list[Path] = []
    seg_durations: list[float] = []

    for scene in scenes:
        sid = scene["id"]
        vo_mp3 = ASSETS_DIR / f"vo_{sid}.mp3"
        vo_dur = float(durations[sid])
        seg_dur = round(vo_dur + 0.55, 3)
        seg_out = SEGMENTS_DIR / f"seg_{sid}.mp4"

        if sid == "01_intro":
            _run(
                [
                    "ffmpeg", "-y",
                    "-loop", "1", "-t", str(seg_dur), "-i", str(ASSETS_DIR / "card_intro.png"),
                    "-i", str(vo_mp3),
                    "-vf", "fps=30,format=yuv420p,fade=t=in:st=0:d=0.4",
                    "-af", "adelay=150|150,apad",
                    "-t", str(seg_dur),
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    str(seg_out),
                ]
            )
        elif sid == "07_pdf_outro":
            t_start = timings[sid]["start"]
            t_end = timings[sid]["end"]
            ui_dur = min(10.0, seg_dur * 0.62)
            outro_dur = round(seg_dur - ui_dur, 3)
            rec_dur = max(0.5, t_end - t_start)
            speed_factor = ui_dur / rec_dur

            ui_part = SEGMENTS_DIR / "part_07_ui.mp4"
            outro_part = SEGMENTS_DIR / "part_07_outro.mp4"
            silent_concat = SEGMENTS_DIR / "part_07_silent.mp4"

            _run(
                [
                    "ffmpeg", "-y",
                    "-ss", f"{t_start:.3f}", "-to", f"{t_end:.3f}", "-i", str(raw_video),
                    "-i", str(ASSETS_DIR / f"visor_{sid}.png"),
                    "-filter_complex",
                    f"[0:v]setpts={speed_factor:.5f}*PTS,fps=30,scale=1920:1080[bg];"
                    f"[bg][1:v]overlay=0:0,format=yuv420p[v]",
                    "-map", "[v]", "-an", "-t", f"{ui_dur:.3f}",
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                    str(ui_part),
                ]
            )
            _run(
                [
                    "ffmpeg", "-y",
                    "-loop", "1", "-t", f"{outro_dur:.3f}", "-i", str(ASSETS_DIR / "card_outro.png"),
                    "-vf", "fps=30,format=yuv420p,fade=t=in:st=0:d=0.35",
                    "-an", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                    str(outro_part),
                ]
            )
            concat_txt = SEGMENTS_DIR / "concat_07.txt"
            concat_txt.write_text(
                f"file '{ui_part.as_posix()}'\nfile '{outro_part.as_posix()}'\n",
                encoding="utf-8",
            )
            _run(
                [
                    "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
                    "-c", "copy", str(silent_concat),
                ]
            )
            _run(
                [
                    "ffmpeg", "-y",
                    "-i", str(silent_concat),
                    "-i", str(vo_mp3),
                    "-af", "adelay=150|150,apad",
                    "-t", str(seg_dur),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    str(seg_out),
                ]
            )
        else:
            t_start = timings[sid]["start"]
            t_end = timings[sid]["end"]
            rec_dur = max(0.5, t_end - t_start)
            speed_factor = seg_dur / rec_dur

            _run(
                [
                    "ffmpeg", "-y",
                    "-ss", f"{t_start:.3f}", "-to", f"{t_end:.3f}", "-i", str(raw_video),
                    "-i", str(ASSETS_DIR / f"visor_{sid}.png"),
                    "-i", str(vo_mp3),
                    "-filter_complex",
                    f"[0:v]setpts={speed_factor:.5f}*PTS,fps=30,scale=1920:1080[bg];"
                    f"[bg][1:v]overlay=0:0,format=yuv420p[v]",
                    "-map", "[v]", "-map", "2:a",
                    "-af", "adelay=150|150,apad",
                    "-t", str(seg_dur),
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    str(seg_out),
                ]
            )

        segment_files.append(seg_out)
        seg_durations.append(seg_dur)
        print(f"Built segment {seg_out.name} ({seg_dur:.2f}s)")

    # Concatenate all segments
    master_concat = SEGMENTS_DIR / "concat_all.txt"
    master_concat.write_text(
        "\n".join(f"file '{p.as_posix()}'" for p in segment_files) + "\n",
        encoding="utf-8",
    )
    raw_joined = SEGMENTS_DIR / "joined_no_subs.mp4"
    _run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(master_concat),
            "-c", "copy", str(raw_joined),
        ]
    )

    # Generate & burn in SRT captions
    srt_path = ASSETS_DIR / "captions.srt"
    _build_srt(scenes, seg_durations, srt_path)
    srt_escaped = srt_path.as_posix().replace(":", "\\:")

    _run(
        [
            "ffmpeg", "-y",
            "-i", str(raw_joined),
            "-vf", (
                f"subtitles='{srt_escaped}':force_style="
                "'FontName=Segoe UI,FontSize=12,PrimaryColour=&H00FFFFFF,"
                "BackColour=&HB00F172A,BorderStyle=4,Outline=1,Shadow=0,MarginV=16'"
            ),
            "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            str(FINAL_OUT),
        ]
    )
    print(f"Final demonstration video exported: {FINAL_OUT}")


if __name__ == "__main__":
    main()
