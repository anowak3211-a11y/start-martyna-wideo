#!/usr/bin/env python3
"""Modul renderowania jednolitych pigulek napisow V11.7 (1080x1920 @ stale 30fps CFR, 2x Lanczos, klatkowe gte(n,j0)*lt(n,j1), auto-snap <=3 kl. do ciec kamery, podloga fontu 54 px).
Uzycie:
  ~/.martyna_ai_venv/bin/python tools/render_pills_v116.py --in-mp4 clean.mp4 --captions-json caps.json --out-mp4 z_napisami.mp4
Format caps.json: [{"t0": 0.0, "t1": 2.1, "text": "Pierwsza karta napisu", "y": 1320, "min_w": 0}, ...]
"""
import argparse
import bisect
import json
import re
import subprocess
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

DEFAULT_FONT = Path(__file__).resolve().parent.parent / "assets" / "fonts" / "Montserrat-ExtraBold.ttf"
CFR_FPS = 30.0


def probe_duration_and_cfr_frames(in_mp4: str) -> tuple[float, int]:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "format=duration",
            "-of", "json", in_mp4,
        ],
        text=True,
    )
    info = json.loads(out)
    dur = float((info.get("format") or {}).get("duration") or 0.0)
    nbf_30 = max(1, int(round(dur * CFR_FPS)))
    return CFR_FPS, nbf_30


def detect_cut_frames(in_mp4: str, fps: float = CFR_FPS) -> list[int]:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", in_mp4, "-an", "-vf", "fps=30,scale=270:-2,scdet=threshold=14:sc_pass=0", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    cuts = sorted({
        int(round(float(m.group(2)) * fps))
        for m in re.finditer(r"lavfi\.scd\.score:\s*([\d.]+),\s*lavfi\.scd\.time:\s*([\d.]+)", proc.stderr)
    })
    return cuts


def snap_frame_to_cut(jf: int, cut_frames: list[int], n_total: int, max_dist: int = 3) -> int:
    if jf <= 0 or jf >= n_total or not cut_frames:
        return jf
    pos = bisect.bisect_left(cut_frames, jf)
    best_c, best_d = jf, max_dist + 1
    for idx in (pos - 1, pos):
        if 0 <= idx < len(cut_frames):
            d = abs(cut_frames[idx] - jf)
            if d <= max_dist and d < best_d:
                best_c, best_d = cut_frames[idx], d
    return best_c


def build_frame_locked_schedule(caps: list[dict], fps: float, n_total: int, cut_frames: list[int], max_breath_gap: float = 2.20) -> list[dict]:
    sorted_caps = [dict(c) for c in sorted(caps, key=lambda x: float(x["t0"]))]
    max_gap_f = int(round(max_breath_gap * fps))
    out = []
    for i, c in enumerate(sorted_caps):
        t0, t1 = float(c["t0"]), float(c["t1"])
        j0 = 0 if (i == 0 and t0 <= 0.12) else snap_frame_to_cut(max(0, min(n_total - 1, int(round(t0 * fps)))), cut_frames, n_total)
        if out and abs(j0 - out[-1]["j1"]) <= 3:
            j0 = out[-1]["j1"]
        j1 = snap_frame_to_cut(max(j0 + 1, min(n_total, int(round(t1 * fps)))), cut_frames, n_total)
        if i + 1 < len(sorted_caps):
            next_t0 = float(sorted_caps[i + 1]["t0"])
            next_j0 = snap_frame_to_cut(max(j0 + 1, min(n_total, int(round(next_t0 * fps)))), cut_frames, n_total)
            if j1 > next_j0 or (0 < (next_j0 - j1) <= max_gap_f):
                j1 = next_j0
        if j1 > j0:
            c["j0"], c["j1"] = j0, j1
            out.append(c)
    return out


def wrap_balanced_two_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words = text.strip().split()
    if not words:
        return [""]
    full_w = draw.textbbox((0, 0), " ".join(words), font=font)[2]
    if full_w <= max_w or len(words) == 1:
        return [" ".join(words)]
    best_split, best_diff = None, 10**9
    for k in range(1, len(words)):
        l1, l2 = " ".join(words[:k]), " ".join(words[k:])
        w1 = draw.textbbox((0, 0), l1, font=font)[2]
        w2 = draw.textbbox((0, 0), l2, font=font)[2]
        if max(w1, w2) <= max_w:
            diff = abs(w1 - w2)
            if diff < best_diff:
                best_diff, best_split = diff, [l1, l2]
    if best_split:
        return best_split
    mid = max(1, len(words) // 2)
    return [" ".join(words[:mid]), " ".join(words[mid:])]


def render_pill_rgba(
    text: str,
    font_path: Path = DEFAULT_FONT,
    font_px: int = 58,
    pad_x: int = 34,
    pad_y: int = 20,
    radius: int = 22,
    max_text_w: int = 780,
    min_w: int = 0,
    min_h: int = 0,
    bg_rgba: tuple = (255, 255, 255, 255),
    fg_rgba: tuple = (15, 17, 21, 255),
) -> Image.Image:
    scale = 2
    clean_txt = text.replace("\u2014", "-").replace("\u2013", "-").strip()
    dummy = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    d0 = ImageDraw.Draw(dummy)

    cur_px = int(font_px)
    eff_max_w = int(max_text_w)
    while True:
        font = ImageFont.truetype(str(font_path), cur_px * scale)
        lines = wrap_balanced_two_lines(d0, clean_txt, font, eff_max_w * scale)
        widths = [d0.textbbox((0, 0), ln, font=font)[2] for ln in lines]
        if max(widths, default=0) <= eff_max_w * scale:
            break
        if cur_px > 54:
            cur_px -= 2
        elif eff_max_w < 868:
            eff_max_w = 868
        elif cur_px > 52:
            cur_px = 52
        else:
            break

    asc, desc = font.getmetrics()
    line_step = max(asc + desc, round(cur_px * 1.24) * scale)
    box_w = max(int(min_w) * scale, max(widths, default=0) + 2 * pad_x * scale)
    box_h = max(int(min_h) * scale, len(lines) * line_step + 2 * pad_y * scale)
    if (box_w // scale) > 1040:
        raise SystemExit(
            f"BLOKADA SZEROKOSCI PIGULKI ({box_w // scale} px > 1040 px): podziel za dluga karte `{clean_txt[:50]}...` na 2 krotsze pigulki w captions JSON!"
        )

    m = 16 * scale
    canvas = Image.new("RGBA", (box_w + 2 * m, box_h + 2 * m), (0, 0, 0, 0))
    dc = ImageDraw.Draw(canvas)
    dc.rounded_rectangle([m, m + 4 * scale, m + box_w, m + box_h + 4 * scale], radius=radius * scale, fill=(0, 0, 0, 68))
    dc.rounded_rectangle([m, m, m + box_w, m + box_h], radius=radius * scale, fill=bg_rgba)

    cur_y = m + (box_h - len(lines) * line_step) // 2
    for ln, lw in zip(lines, widths):
        tx = m + (box_w - lw) // 2
        dc.text((tx, cur_y), ln, font=font, fill=fg_rgba)
        cur_y += line_step

    return canvas.resize((canvas.width // scale, canvas.height // scale), Image.Resampling.LANCZOS)


def apply_pill_batch(in_mp4: str, batch_caps: list[dict], out_mp4: str, font_px: int, default_y: int, scale_first: bool):
    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", in_mp4]
        fc_parts = []
        if scale_first:
            # Wymuszenie stalego fps=30 przed overlay gwarantuje 100% zgodnosc klatki n z czasem na wideo VFR z telefonu/TikToka!
            fc_parts.append("[0:v]fps=30,scale=1080:1920:flags=lanczos,setsar=1[vbase]")
            prev_lbl = "[vbase]"
        else:
            prev_lbl = "[0:v]"

        for i, c in enumerate(batch_caps):
            png_p = td_p / f"pill_{i:04d}.png"
            img = render_pill_rgba(
                c["text"],
                font_px=font_px,
                min_w=int(c.get("min_w", 0)),
                min_h=int(c.get("min_h", 0)),
            )
            img.save(png_p)
            cmd.extend(["-i", str(png_p)])
            cy = int(min(1640, max(700, int(c.get("y", default_y)))))
            top_y = max(20, min(1880 - img.height, cy - img.height // 2))
            j0, j1 = int(c["j0"]), int(c["j1"])
            nxt_lbl = f"[v{i}]"
            fc_parts.append(f"{prev_lbl}[{i+1}:v]overlay=(W-w)/2:{top_y}:enable='gte(n\\,{j0})*lt(n\\,{j1})'{nxt_lbl}")
            prev_lbl = nxt_lbl

        cmd.extend([
            "-filter_complex", ";".join(fc_parts),
            "-map", prev_lbl, "-map", "0:a?",
            "-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            "-c:a", "copy", out_mp4,
        ])
        subprocess.check_call(cmd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-mp4", required=True)
    ap.add_argument("--captions-json", required=True)
    ap.add_argument("--out-mp4", required=True)
    ap.add_argument("--font-px", type=int, default=58)
    ap.add_argument("--default-y", type=int, default=1320)
    args = ap.parse_args()

    if Path(args.in_mp4).resolve() == Path(args.out_mp4).resolve():
        raise SystemExit("BLOKADA: --out-mp4 nie moze byc tym samym plikiem co --in-mp4 (ochrona czystej bazy)!")
    if args.font_px > 64:
        raise SystemExit(f"BLOKADA V11.7: Zakaz wielkich bialych cegiel >64 px (podano {args.font_px} px). Standard to 58 px (podloga 54 px)!")

    fps, n_total = probe_duration_and_cfr_frames(args.in_mp4)
    cuts = detect_cut_frames(args.in_mp4, fps)
    raw_caps = json.loads(Path(args.captions_json).read_text(encoding="utf-8"))
    caps = build_frame_locked_schedule(raw_caps, fps=fps, n_total=n_total, cut_frames=cuts)

    Path(args.out_mp4).parent.mkdir(parents=True, exist_ok=True)
    if not caps:
        subprocess.check_call([
            "ffmpeg", "-y", "-v", "error", "-i", args.in_mp4,
            "-vf", "fps=30,scale=1080:1920:flags=lanczos,setsar=1",
            "-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", "-c:a", "copy", args.out_mp4,
        ])
        return

    chunk_sz = 35
    if len(caps) <= chunk_sz:
        apply_pill_batch(args.in_mp4, caps, args.out_mp4, args.font_px, args.default_y, scale_first=True)
    else:
        with tempfile.TemporaryDirectory() as td:
            cur_in = args.in_mp4
            chunks = [caps[i : i + chunk_sz] for i in range(0, len(caps), chunk_sz)]
            for ci, ch in enumerate(chunks):
                is_last = ci == len(chunks) - 1
                cur_out = args.out_mp4 if is_last else str(Path(td) / f"pass_{ci}.mp4")
                apply_pill_batch(cur_in, ch, cur_out, args.font_px, args.default_y, scale_first=(ci == 0))
                cur_in = cur_out

    print(f"[PIGULKI V11.7 GOTOWE 1080x1920] {args.out_mp4} ({len(caps)} kart, snap do {len(cuts)} ciec)")


if __name__ == "__main__":
    main()
