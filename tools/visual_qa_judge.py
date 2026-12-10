#!/usr/bin/env python3
"""4-Warstwowy Zespol Sedziow Obrazu i Audio 50/50 + Chirurg Auto-Naprawy (`visual_qa_judge.py` v3).

100% lokalna subskrypcja Claude CLI ($0.00 kosztu API - wycina `ANTHROPIC_API_KEY` ze srodowiska procesow potomnych!):
- Wielostronicowe arkusze 50/50 (po 16 ujec na arkusz, do 4 stron = pokrycie do 64 ujec w dlugich VSL-ach 180 s bez slepych dziur!).
- Worker 0 (`cadence_math` - Python): 100% zdan i ciec (`1 zdanie = 1 B-roll`, mikro-migawki od 0.04 s, mruganie pigulek) + pomiar audio (`silencedetect` dziury ciszy >= 1.65 s, rozciagniecie dlugosci > +32%, glosnosc LUFS).
- Worker 1 (`broll_and_cuts` - Claude #1 rownolegle): B-rolle, zasada `1 zdanie = 1 B-roll`, `Obraz == Slowo`, skladniki 1:1 i zakaz naszego logo na wadach.
- Worker 2 (`captions_and_cleaning` - Claude #2 rownolegle): Pigulki 58px, zero szarych plam i wystajacych starych liter, czyste plansze `Week 2/4` w UK, zero cen i czysta plansza sklepu.
- Worker 3 (`style_cast_and_locale` - Claude #3 rownolegle): 1 format 3D/podcastu od 0:00 do konca, `1 postac == 1 twarz`, skala sloika w dloni i 100% lokalizacji kraju (PL/UK/CZ).
- Fail-closed: timeout lub blad ktoregos workera = automatyczne 1 ponowienie, a jesli nadal `unverified` -> brak wpisu do cache i blokada `exit 2`.
- `run_surgical_autofix_worker()`: przy `fail` odpala pod `flock` niezaleznego Workera-Chirurga na dokladnie wskazanych sekundach (maks. 2 rundy).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import fcntl
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

for _sp in sorted(glob.glob(str(Path.home() / ".venvs/video-edit/lib/python*/site-packages")), reverse=True):
    if _sp not in sys.path:
        sys.path.append(_sp)

try:
    from PIL import Image, ImageDraw, ImageFont  # type: ignore
    _HAS_PIL = True
except Exception:
    _HAS_PIL = False

SCHEMA_VERSION = "v3_multipage_audio"
FFMPEG_LOCK_PATH = Path("/tmp/szekspir_single_ffmpeg.lock")
QA_WORK_DIR = Path("/tmp/szekspir_visual_qa")
QA_CACHE_DIR = Path.home() / ".config/szekspir_review/visual_qa_cache"
SCDET_CACHE_DIR = Path.home() / ".config/szekspir_review/scdet_cache"

PAID_API_ENV_KEYS = (
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
)


def _clean(text: str) -> str:
    return str(text or "").replace("\u2014", "-").replace("\u2013", "-").strip()


def _subscription_only_env(job_tag: str) -> Dict[str, str]:
    """Usuwa klucze platnych API ze srodowiska, wymuszajac darmowa lokalna subskrypcje OAuth/Keychain."""
    env = dict(os.environ)
    for k in PAID_API_ENV_KEYS:
        env.pop(k, None)
    env["AGY_WORKER_JOB_TAG"] = job_tag
    return env


class SingleFfmpegLock:
    """Gwarantuje maks. 1 proces ffmpeg naraz na M4 Max miedzy CLI i wszystkimi workerami."""

    def __init__(self) -> None:
        self._fh: Optional[Any] = None

    def __enter__(self) -> "SingleFfmpegLock":
        FFMPEG_LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
        self._fh = open(FFMPEG_LOCK_PATH, "w", encoding="utf-8")
        fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX)
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if self._fh is not None:
            try:
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                self._fh.close()
            except Exception:
                pass
            self._fh = None


def probe_duration(mp4: Optional[Path]) -> float:
    if not mp4 or not mp4.is_file():
        return 0.0
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=nw=1:nk=1",
                str(mp4),
            ],
            text=True,
            timeout=10,
        ).strip()
        return max(0.0, float(out))
    except Exception:
        return 0.0


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def detect_shots_cached(mp4: Path, dur: float, file_sha: str = "") -> Tuple[List[Dict[str, Any]], bool]:
    """Wykrywa wszystkie ciecia kamery (lacznie z mikro-migawkami >= 0.04 s). Nie zapisuje cache przy bledzie/timeoucie!"""
    if dur <= 0:
        dur = probe_duration(mp4) or 15.0
    sha = file_sha or sha256_file(mp4)
    SCDET_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cp = SCDET_CACHE_DIR / f"v3_{sha}.json"
    if cp.is_file():
        try:
            cached = json.loads(cp.read_text(encoding="utf-8"))
            if isinstance(cached, list) and cached:
                return cached, True
        except Exception:
            pass

    cuts: List[float] = []
    scdet_ok = False
    try:
        with SingleFfmpegLock():
            proc = subprocess.run(
                ["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-vf", "scdet=t=11", "-an", "-f", "null", "-"],
                capture_output=True,
                text=True,
                timeout=75,
            )
        if proc.returncode == 0:
            scdet_ok = True
            for m in re.finditer(r"lavfi\.scd\.time:\s*([0-9]+(?:\.[0-9]+)?)", proc.stderr or ""):
                ts = float(m.group(1))
                if 0.04 <= ts < dur - 0.04 and (not cuts or ts - cuts[-1] >= 0.04):
                    cuts.append(round(ts, 3))
    except Exception:
        scdet_ok = False

    pts = [0.0] + cuts + [round(dur, 3)]
    shots: List[Dict[str, Any]] = []
    for idx in range(len(pts) - 1):
        if pts[idx + 1] > pts[idx]:
            shots.append({"index": idx + 1, "startS": round(pts[idx], 2), "endS": round(pts[idx + 1], 2)})
    if scdet_ok and shots:
        try:
            cp.write_text(json.dumps(shots) + "\n", encoding="utf-8")
        except Exception:
            pass
    return shots, scdet_ok


def probe_audio_anomalies(mp4: Path, dur_rip: float) -> Dict[str, Any]:
    """Szybki pomiar audio (< 0.8 s): dziury ciszy >= 1.65 s, niemy ogon > 3.5 s i glosnosc LUFS."""
    silences: List[Tuple[float, float, float]] = []
    lufs: Optional[float] = None
    try:
        with SingleFfmpegLock():
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-nostats",
                    "-i",
                    str(mp4),
                    "-af",
                    "silencedetect=n=-38dB:d=1.35,ebur128=peak=none",
                    "-vn",
                    "-f",
                    "null",
                    "-",
                ],
                capture_output=True,
                text=True,
                timeout=35,
            )
        log = (proc.stderr or "") + "\n" + (proc.stdout or "")
        cur_start: Optional[float] = None
        for line in log.splitlines():
            ms = re.search(r"silence_start:\s*([0-9]+(?:\.[0-9]+)?)", line)
            if ms:
                cur_start = float(ms.group(1))
            me = re.search(r"silence_end:\s*([0-9]+(?:\.[0-9]+)?)\s*\|\s*silence_duration:\s*([0-9]+(?:\.[0-9]+)?)", line)
            if me:
                s_end = float(me.group(1))
                s_dur = float(me.group(2))
                s_st = cur_start if cur_start is not None else max(0.0, s_end - s_dur)
                silences.append((round(s_st, 2), round(s_end, 2), round(s_dur, 2)))
                cur_start = None
        if cur_start is not None and dur_rip > cur_start:
            silences.append((round(cur_start, 2), round(dur_rip, 2), round(dur_rip - cur_start, 2)))
        ml = re.findall(r"I:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*LUFS", log)
        if ml:
            lufs = float(ml[-1])
    except Exception:
        pass
    return {"silences": silences, "lufs": lufs}


def map_rip_to_orig(rip_t: float, knots: List[List[float]], orig_dur: float, rip_dur: float) -> float:
    valid = [k for k in (knots or []) if isinstance(k, (list, tuple)) and len(k) >= 2]
    if len(valid) >= 2:
        sk = sorted([(float(k[0]), float(k[1])) for k in valid], key=lambda x: x[1])
        if rip_t <= sk[0][1]:
            t = sk[0][0] * (rip_t / sk[0][1]) if sk[0][1] > 0 else sk[0][0]
        elif rip_t >= sk[-1][1]:
            t = sk[-1][0] + (rip_t - sk[-1][1])
        else:
            t = rip_t
            for i in range(len(sk) - 1):
                o1, r1 = sk[i]
                o2, r2 = sk[i + 1]
                if r1 <= rip_t <= r2:
                    frac = (rip_t - r1) / (r2 - r1) if r2 > r1 else 0.0
                    t = o1 + frac * (o2 - o1)
                    break
    else:
        t = (rip_t * orig_dur / rip_dur) if (rip_dur > 0 and orig_dur > 0) else rip_t
    if orig_dur > 0:
        return max(0.05, min(orig_dur - 0.08, t))
    return max(0.05, t)


def _count_cuts_in_window(shots: List[Dict[str, Any]], t0: float, t1: float) -> int:
    return sum(1 for s in (shots or []) if (t0 + 0.12) < float(s.get("startS", 0)) < (t1 - 0.12))


def run_worker_0_cadence_and_audio_math(
    rip_mp4: Path,
    rip_shots: List[Dict[str, Any]],
    scdet_ok: bool,
    orig_shots: List[Dict[str, Any]],
    pills: List[Dict[str, Any]],
    vo_segments: List[Dict[str, Any]],
    knots: List[List[float]],
    dur_orig: float,
    dur_rip: float,
) -> Tuple[Dict[str, Any], str]:
    """Worker 0 (Python): pelna analiza 100% zdan, ciec i sciezki audio (dziury ciszy, rozciagniecie, LUFS)."""
    if not scdet_ok:
        return (
            {
                "id": "cadence_math",
                "label": "1. Rytm, Audio i 1 Zdanie = 1 B-roll",
                "status": "unverified",
                "summary": "Nie udalo sie odczytac ciec kamery (timeout scdet).",
                "issueCount": 0,
                "issues": [],
            },
            "Brak danych scdet.",
        )

    issues: List[Dict[str, Any]] = []
    cut_times = [float(s["startS"]) for s in rip_shots if float(s.get("startS", 0)) > 0.05]

    # 1. Mikro-migawki < 0.48 s po hooku (startS >= 5.0 s), lacznie z 1-2 klatkowymi (< 0.20 s)!
    for s in rip_shots:
        s0, s1 = float(s.get("startS", 0)), float(s.get("endS", 0))
        d = round(s1 - s0, 3)
        if s0 >= 5.0 and s1 < dur_rip - 0.30 and 0.0 < d < 0.48:
            issues.append(
                {
                    "timeS": round(s0, 1),
                    "rule": "1 zdanie = 1 B-roll / zakaz migawek",
                    "problem": f"Losowa mikro-przebitka trwa tylko {d:.2f} s ({s0:.2f}-{s1:.2f}s) po hooku (minimum >= 0.50 s).",
                    "worker": "Rytm/Audio",
                }
            )

    # 2. Chaotyczna seria >= 3 krotkich ciec (< 0.90 s kazde) pod rzad po hooku 6.0 s
    post_hook = [s for s in rip_shots if float(s.get("startS", 0)) >= 6.0]
    i = 0
    while i <= len(post_hook) - 3:
        trio = post_hook[i : i + 3]
        if all((float(x["endS"]) - float(x["startS"])) < 0.90 for x in trio):
            w0, w1 = float(trio[0]["startS"]), float(trio[-1]["endS"])
            orig_w0 = map_rip_to_orig(w0, knots, dur_orig, dur_rip)
            orig_w1 = map_rip_to_orig(w1, knots, dur_orig, dur_rip)
            orig_c = _count_cuts_in_window(orig_shots, min(orig_w0, orig_w1), max(orig_w0, orig_w1)) if orig_shots else 0
            if orig_c < 2:
                issues.append(
                    {
                        "timeS": round(w0, 1),
                        "rule": "1 zdanie = 1 B-roll (zakaz losowych ciec)",
                        "problem": f"Chaotyczna seria 3 krotkich ujec w {w0:.1f}-{w1:.1f}s (kazde < 0.9s), mimo ze oryginal nie ma tam wyliczanki.",
                        "worker": "Rytm/Audio",
                    }
                )
                i += 3
                continue
        i += 1

    # 3. Pelna analiza 100% zdan/pigulek vs ciec kamery (bez obcinania do 28!)
    clauses = vo_segments if vo_segments else pills
    map_lines: List[str] = []
    for idx, cl in enumerate(clauses):
        c0, c1 = float(cl.get("startS", 0)), float(cl.get("endS", 0))
        if c1 <= c0:
            continue
        txt = _clean(str(cl.get("text") or ""))[:64]
        mid_cuts = [round(ct, 2) for ct in cut_times if (c0 + 0.25) < ct < (c1 - 0.25)]
        if idx < 60 or mid_cuts:
            cuts_desc = str(mid_cuts) if mid_cuts else "0 (czyste 1 ujecie)"
            map_lines.append(f"  - Fraza #{idx+1} ({c0:.1f}-{c1:.1f}s, {c1-c0:.1f}s): \"{txt}\" | Ciecia w srodku: {cuts_desc}")
        if c0 >= 6.0 and (c1 - c0) <= 3.4 and len(mid_cuts) >= 2:
            orig_w0 = map_rip_to_orig(c0, knots, dur_orig, dur_rip)
            orig_w1 = map_rip_to_orig(c1, knots, dur_orig, dur_rip)
            orig_c = _count_cuts_in_window(orig_shots, min(orig_w0, orig_w1), max(orig_w0, orig_w1)) if orig_shots else 0
            if len(mid_cuts) >= orig_c + 2:
                issues.append(
                    {
                        "timeS": round(mid_cuts[0], 1),
                        "rule": "1 zdanie = 1 B-roll (poszatkowane zdanie)",
                        "problem": f"Krotka fraza \"{txt}\" ({c0:.1f}-{c1:.1f}s) poszatkowana {len(mid_cuts)} losowymi cieciami w srodku ({mid_cuts}).",
                        "worker": "Rytm/Audio",
                    }
                )

    # 4. Mruganie napisu 1-3 klatki (0.03-0.10 s) obok ciecia kamery
    flicker_times: List[float] = []
    for p in (pills or []):
        for edge in (float(p.get("startS", 0)), float(p.get("endS", 0))):
            if edge <= 0.2 or edge >= dur_rip - 0.2:
                continue
            for ct in cut_times:
                diff = abs(edge - ct)
                if 0.032 <= diff <= 0.105:
                    flicker_times.append(round(ct, 1))
                    break
    uniq_flickers = sorted(set(flicker_times))
    if len(uniq_flickers) >= 4:
        issues.append(
            {
                "timeS": uniq_flickers[0],
                "rule": "Snap pigulki do ciecia kamery",
                "problem": f"Pigulki zmieniaja sie 1-3 klatki obok ciecia kamery (mruganie na szwach: {uniq_flickers[:5]}s).",
                "worker": "Rytm/Audio",
            }
        )

    # 5. Kontrola Audio: dziury ciszy, niemy plik, rozciagniecie wzgledem oryginalu
    aud = probe_audio_anomalies(rip_mp4, dur_rip)
    lufs = aud.get("lufs")
    if lufs is not None and lufs < -36.0:
        issues.append(
            {
                "timeS": 0.0,
                "rule": "Audio / Brak glosu lub zbyt cichy miks",
                "problem": f"Sciezka audio ma zaledwie {lufs:.1f} LUFS (niemy plik lub uszkodzony miks lektora).",
                "worker": "Rytm/Audio",
            }
        )
    for s_st, s_end, s_dur in (aud.get("silences") or []):
        # Dziura ciszy w srodku filmu >= 1.75 s (gdy powinna grac mowa + BGM)
        if s_st >= 0.8 and s_end < dur_rip - 1.5 and s_dur >= 1.75:
            issues.append(
                {
                    "timeS": s_st,
                    "rule": "Audio / Martwa dziura ciszy w srodku filmu",
                    "problem": f"Martwa cisza ponizej -38 dB trwa {s_dur:.2f} s ({s_st:.1f}-{s_end:.1f}s) - wytnij dziure ciszy i podloz BGM.",
                    "worker": "Rytm/Audio",
                }
            )
        elif s_end >= dur_rip - 0.25 and s_dur > 3.5:
            issues.append(
                {
                    "timeS": s_st,
                    "rule": "Audio / Martwy niemy ogon na koncu",
                    "problem": f"Niemy ogon po zakonczeniu mowy trwa {s_dur:.2f} s ({s_st:.1f}-{s_end:.1f}s, limit <= 3.2 s).",
                    "worker": "Rytm/Audio",
                }
            )
    if dur_orig >= 20.0 and dur_rip > dur_orig * 1.35:
        issues.append(
            {
                "timeS": round(dur_orig, 1),
                "rule": "Rytm / Sztuczne rozciagniecie filmu",
                "problem": f"Rip trwa {dur_rip:.1f} s przy oryginale {dur_orig:.1f} s (+{int((dur_rip/dur_orig - 1)*100)}% rozciagniecia).",
                "worker": "Rytm/Audio",
            }
        )

    status = "fail" if issues else "pass"
    lufs_txt = f", {lufs:.1f} LUFS" if lufs is not None else ""
    summary = (
        f"Rytm {len(rip_shots)} ujec i audio{lufs_txt} czyste (0 migawek, 0 dziur ciszy)."
        if status == "pass"
        else f"Wykryto {len(issues)} bledow rytmu zdan / audio."
    )
    worker_meta = {
        "id": "cadence_math",
        "label": "1. Rytm, Audio i 1 Zdanie = 1 B-roll",
        "status": status,
        "summary": summary,
        "issueCount": len(issues),
        "issues": issues,
    }
    cadence_report_txt = f"Liczba ujec w ripie: {len(rip_shots)} (oryginal: {len(orig_shots) if orig_shots else 'brak'}{lufs_txt}). " + (
        "\nMapa fraz lektora/pigulek wzgledem ciec kamery:\n" + "\n".join(map_lines)
        if map_lines
        else "Brak pliku tekstowego pigulek - ocen rytm ujec z arkuszy 50/50."
    )
    return worker_meta, cadence_report_txt


def select_all_shots_multipage(shots: List[Dict[str, Any]], dur_rip: float, per_page: int = 16, max_pages: int = 4) -> List[Dict[str, Any]]:
    """Pokrywa 100% ujec filmu (az do 64 ujec na 4 arkuszach po 16 par) - zero slepych dziur w dlugich VSL-ach!"""
    clean = [s for s in (shots or []) if float(s.get("endS", 0)) - float(s.get("startS", 0)) >= 0.04]
    if not clean:
        step = max(2.0, dur_rip / 12.0)
        t = 0.0
        idx = 1
        while t < dur_rip - 0.15:
            e = min(dur_rip, round(t + step, 2))
            clean.append({"index": idx, "startS": round(t, 2), "endS": e})
            t = e
            idx += 1

    expanded: List[Dict[str, Any]] = []
    for s in clean:
        s0, s1 = float(s["startS"]), float(s["endS"])
        span = s1 - s0
        if span > 6.0 and len(clean) <= 6:
            parts = min(5, max(2, int(round(span / 4.0))))
            for p_i in range(parts):
                p0 = s0 + span * (p_i / parts)
                p1 = s0 + span * ((p_i + 1) / parts)
                expanded.append({"index": s["index"], "startS": round(p0, 2), "endS": round(p1, 2)})
        else:
            expanded.append(s)

    max_total = per_page * max_pages
    if len(expanded) <= max_total:
        return expanded

    # Dla ekstremalnie pocietych filmow (> 64 ujecia): zachowaj wszystkie podejrzane krotkie ciecia + rownomierna siatke 64 ujec
    suspicious = [i for i, s in enumerate(expanded) if float(s["startS"]) >= 5.0 and (float(s["endS"]) - float(s["startS"])) < 0.85][:10]
    rem = max_total - len(suspicious)
    even = {round(i * (len(expanded) - 1) / max(1, rem - 1)) for i in range(rem)}
    picked = sorted(set(suspicious) | even)[:max_total]
    return [expanded[i] for i in picked]


def active_text_at(t_s: float, pills: List[Dict[str, Any]], vo_segs: List[Dict[str, Any]]) -> str:
    texts: List[str] = []
    for src in (pills or []):
        if float(src.get("startS", 0)) - 0.12 <= t_s <= float(src.get("endS", 0)) + 0.12:
            tx = _clean(str(src.get("text") or ""))
            if tx and tx not in texts:
                texts.append(tx)
    if not texts:
        for src in (vo_segs or []):
            if float(src.get("startS", 0)) - 0.15 <= t_s <= float(src.get("endS", 0)) + 0.15:
                tx = _clean(str(src.get("text") or ""))
                if tx and tx not in texts:
                    texts.append(tx)
    return " / ".join(texts)[:90]


def _extract_single_frame(mp4: Path, t_s: float, out_jpg: Path, width: int = 250, height: int = 444) -> bool:
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{max(0.0, t_s):.2f}",
        "-i",
        str(mp4),
        "-frames:v",
        "1",
        "-vf",
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black",
        "-q:v",
        "4",
        str(out_jpg),
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=15)
    return proc.returncode == 0 and out_jpg.is_file()


def _load_font(size: int) -> Any:
    for fp in (
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
    ):
        if os.path.isfile(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def build_50_50_sheets(
    code: str,
    file_sha12: str,
    rip_mp4: Path,
    orig_mp4: Optional[Path],
    sample_rows: List[Dict[str, Any]],
    per_page: int = 16,
) -> List[Path]:
    """Buduje 1..4 stron arkuszy 50/50 (po maks. 16 par ujec na arkusz) obejmujacych caly film."""
    if not _HAS_PIL:
        raise RuntimeError("Brak biblioteki Pillow (PIL) do wygenerowania arkusza 50/50.")

    QA_WORK_DIR.mkdir(parents=True, exist_ok=True)
    tmp_dir = QA_WORK_DIR / f"frames_{code}_{os.getpid()}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    fw, fh = 248, 440
    has_distinct_orig = bool(orig_mp4 and orig_mp4.is_file() and orig_mp4.resolve() != rip_mp4.resolve())

    try:
        with SingleFfmpegLock():
            for idx, row in enumerate(sample_rows):
                rp_jpg = tmp_dir / f"rip_{idx:03d}.jpg"
                _extract_single_frame(rip_mp4, row["tRipS"], rp_jpg, fw, fh)
                row["_rip_jpg"] = rp_jpg
                if has_distinct_orig and orig_mp4 is not None:
                    or_jpg = tmp_dir / f"orig_{idx:03d}.jpg"
                    _extract_single_frame(orig_mp4, row["tOrigS"], or_jpg, fw, fh)
                    row["_orig_jpg"] = or_jpg
                else:
                    row["_orig_jpg"] = None

        total_pages = max(1, (len(sample_rows) + per_page - 1) // per_page)
        out_paths: List[Path] = []
        f_title = _load_font(17)
        f_head = _load_font(13)
        f_sub = _load_font(11)

        for p_idx in range(total_pages):
            chunk = sample_rows[p_idx * per_page : (p_idx + 1) * per_page]
            cols = 2 if len(chunk) > 1 else 1
            rows_n = (len(chunk) + cols - 1) // cols
            card_w = fw * 2 + 18
            head_h = 54
            card_h = head_h + fh + 10
            top_banner_h = 48
            canvas_w = cols * card_w + (cols + 1) * 12
            canvas_h = top_banner_h + rows_n * card_h + (rows_n + 1) * 10

            canvas = Image.new("RGB", (canvas_w, canvas_h), (15, 18, 25))
            draw = ImageDraw.Draw(canvas)
            orig_note = "LEWO = ORYGINAL | PRAWO = NASZ RIP" if has_distinct_orig else "BRAK ORYGINALU (sprawdz prawa klatke RIP)"
            draw.rectangle([0, 0, canvas_w, top_banner_h], fill=(24, 30, 44))
            draw.text(
                (14, 14),
                f"ARKUSZ 50/50: {code} - STRONA {p_idx + 1}/{total_pages} ({len(sample_rows)} ujec lacznie) - {orig_note}",
                fill=(240, 245, 255),
                font=f_title,
            )

            for local_i, row in enumerate(chunk):
                global_i = p_idx * per_page + local_i
                c_i = local_i % cols
                r_i = local_i // cols
                x0 = 12 + c_i * (card_w + 12)
                y0 = top_banner_h + 10 + r_i * (card_h + 10)
                dur_sh = row["endS"] - row["startS"]

                draw.rectangle([x0, y0, x0 + card_w, y0 + card_h], fill=(26, 31, 42), outline=(58, 68, 90), width=1)
                act_txt = row["activeText"] or "(brak tekstu w tej sekundzie)"
                hdr1 = f"#{global_i + 1} (Uj.{row['shotIndex']}, dl.{dur_sh:.1f}s) | RIP @{row['tRipS']:.1f}s ({row['startS']:.1f}-{row['endS']:.1f}s) | ORYG @{row['tOrigS']:.1f}s"
                hdr2 = f"Slowo/Pigulka: {act_txt}"
                draw.text((x0 + 8, y0 + 6), hdr1[:78], fill=(125, 211, 252), font=f_head)
                draw.text((x0 + 8, y0 + 27), hdr2[:84], fill=(226, 232, 240), font=f_sub)

                fy = y0 + head_h
                ox = x0 + 6
                if row.get("_orig_jpg") and Path(row["_orig_jpg"]).is_file():
                    with Image.open(row["_orig_jpg"]) as im_o:
                        canvas.paste(im_o.convert("RGB"), (ox, fy))
                else:
                    draw.rectangle([ox, fy, ox + fw, fy + fh], fill=(35, 38, 48))
                    draw.text((ox + 34, fy + fh // 2 - 10), "BRAK ORYGINALU", fill=(148, 163, 184), font=f_head)
                draw.rectangle([ox, fy, ox + 100, fy + 19], fill=(15, 23, 42))
                draw.text((ox + 5, fy + 3), f"ORYG @{row['tOrigS']:.1f}s", fill=(203, 213, 225), font=f_sub)

                rx = ox + fw + 6
                if row.get("_rip_jpg") and Path(row["_rip_jpg"]).is_file():
                    with Image.open(row["_rip_jpg"]) as im_r:
                        canvas.paste(im_r.convert("RGB"), (rx, fy))
                draw.rectangle([rx, fy, rx + 116, fy + 19], fill=(20, 83, 45))
                draw.text((rx + 5, fy + 3), f"RIP @{row['tRipS']:.1f}s", fill=(187, 247, 208), font=f_sub)

            suffix = f"_p{p_idx + 1}" if total_pages > 1 else ""
            out_p = QA_WORK_DIR / f"{code}_{file_sha12}_50_50{suffix}.jpg"
            out_p.parent.mkdir(parents=True, exist_ok=True)
            canvas.save(out_p, format="JPEG", quality=85, optimize=True)
            out_paths.append(out_p)

        return out_paths
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _extract_json_object(raw: str) -> Optional[Dict[str, Any]]:
    raw = raw.strip()
    if not raw:
        return None
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            if isinstance(obj.get("structured_output"), dict):
                return obj["structured_output"]
            if "status" in obj:
                return obj
            if isinstance(obj.get("result"), str):
                return _extract_json_object(obj["result"])
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", raw)
    if m:
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict) and "status" in obj:
                return obj
        except Exception:
            return None
    return None


def _run_claude_specialist_worker(
    claude_bin: str,
    worker_id: str,
    worker_label: str,
    short_tag: str,
    prompt: str,
    model: str,
) -> Dict[str, Any]:
    schema = json.dumps(
        {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["pass", "fail"]},
                "summary": {"type": "string"},
                "issues": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "timeS": {"type": "number"},
                            "rule": {"type": "string"},
                            "problem": {"type": "string"},
                        },
                        "required": ["timeS", "rule", "problem"],
                    },
                },
            },
            "required": ["status", "summary", "issues"],
        }
    )

    env = _subscription_only_env(f"visual_qa_{worker_id}")
    cmd = [
        claude_bin,
        "-p",
        "--safe-mode",
        "--no-session-persistence",
        "--model",
        model,
        "--tools",
        "Read",
        "--allowedTools",
        "Read",
        "--permission-mode",
        "bypassPermissions",
        "--output-format",
        "json",
        "--json-schema",
        schema,
        "--add-dir",
        str(QA_WORK_DIR),
        "--",
        _clean(prompt),
    ]

    parsed: Optional[Dict[str, Any]] = None
    last_err = "timeout"
    for attempt in range(2):
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=130)
            parsed = _extract_json_object(proc.stdout or "") or _extract_json_object(proc.stderr or "")
            if parsed:
                break
            last_err = _clean(((proc.stderr or "") or (proc.stdout or "") or f"exit {proc.returncode}")[-160:])
        except subprocess.TimeoutExpired:
            last_err = f"timeout po 130s (proba {attempt + 1}/2)"
        time.sleep(1.0)

    if not parsed:
        return {
            "id": worker_id,
            "label": worker_label,
            "status": "unverified",
            "summary": f"Worker nie odpowiedzial po 2 probach ({last_err[:90]})",
            "issueCount": 0,
            "issues": [],
        }

    issues_clean: List[Dict[str, Any]] = []
    for iss in (parsed.get("issues") or []):
        if isinstance(iss, dict):
            issues_clean.append(
                {
                    "timeS": round(float(iss.get("timeS") or 0.0), 1),
                    "rule": _clean(str(iss.get("rule") or short_tag)),
                    "problem": _clean(str(iss.get("problem") or "")),
                    "worker": short_tag,
                }
            )
    st = "fail" if (parsed.get("status") == "fail" and issues_clean) else "pass"
    default_msg = "Brak zastrzezen." if st == "pass" else f"Wykryto {len(issues_clean)} bledow."
    return {
        "id": worker_id,
        "label": worker_label,
        "status": st,
        "summary": _clean(str(parsed.get("summary") or default_msg)),
        "issueCount": len(issues_clean),
        "issues": issues_clean,
    }


def compute_composite_cache_key(
    file_sha: str,
    orig_sha: str,
    market: str,
    product_type: str,
    knots: List[List[float]],
    pills: List[Dict[str, Any]],
    extra_rules: List[str],
) -> str:
    payload = json.dumps(
        {
            "v": SCHEMA_VERSION,
            "rip": file_sha,
            "orig": orig_sha,
            "mkt": (market or "pl").lower(),
            "pt": (product_type or "all").lower(),
            "knots": knots or [],
            "pills": pills or [],
            "rules": extra_rules or [],
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def judge_video_50_50(
    code: str,
    rip_mp4: Path,
    orig_mp4: Optional[Path] = None,
    market: str = "pl",
    product_type: str = "all",
    brand: str = "",
    knots: Optional[List[List[float]]] = None,
    shots: Optional[List[Dict[str, Any]]] = None,
    pills: Optional[List[Dict[str, Any]]] = None,
    vo_segments: Optional[List[Dict[str, Any]]] = None,
    extra_rules_lines: Optional[List[str]] = None,
    model: str = "sonnet",
    use_cache: bool = True,
) -> Dict[str, Any]:
    """Uruchamia 4 wyspecjalizowanych workerow QA (1 matematyczno-dzwiekowy + 3 wizualnych Claude rownolegle)."""
    rip_mp4 = rip_mp4.resolve()
    file_sha = sha256_file(rip_mp4)
    has_orig = bool(orig_mp4 and orig_mp4.is_file() and orig_mp4.resolve() != rip_mp4.resolve())
    orig_sha = sha256_file(orig_mp4) if (has_orig and orig_mp4 is not None) else "no_orig"
    mkt = (market or "pl").lower()
    clean_extra = [_clean(r) for r in (extra_rules_lines or [])[:10] if _clean(r)]

    cache_key = compute_composite_cache_key(
        file_sha=file_sha,
        orig_sha=orig_sha,
        market=mkt,
        product_type=product_type,
        knots=knots or [],
        pills=pills or [],
        extra_rules=clean_extra,
    )
    QA_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = QA_CACHE_DIR / f"{cache_key}.json"

    if use_cache and cache_path.is_file():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if (
                cached.get("schemaVersion") == SCHEMA_VERSION
                and cached.get("status") == "pass"
                and cached.get("sheetPath")
                and Path(cached["sheetPath"]).is_file()
            ):
                cached["cached"] = True
                return cached
        except Exception:
            pass

    dur_rip = probe_duration(rip_mp4)
    dur_orig = probe_duration(orig_mp4) if has_orig else 0.0

    if shots and not all(str(s.get("label", "")).startswith("Okno ") for s in shots):
        rip_shots, scdet_ok = shots, True
    else:
        rip_shots, scdet_ok = detect_shots_cached(rip_mp4, dur_rip, file_sha)
    orig_shots, _ = detect_shots_cached(orig_mp4, dur_orig, orig_sha) if (has_orig and orig_mp4 is not None) else ([], True)

    w0_res, cadence_report_txt = run_worker_0_cadence_and_audio_math(
        rip_mp4=rip_mp4,
        rip_shots=rip_shots,
        scdet_ok=scdet_ok,
        orig_shots=orig_shots,
        pills=pills or [],
        vo_segments=vo_segments or [],
        knots=knots or [],
        dur_orig=dur_orig,
        dur_rip=dur_rip,
    )

    sampled = select_all_shots_multipage(rip_shots, dur_rip, per_page=16, max_pages=4)
    sample_rows: List[Dict[str, Any]] = []
    for sh in sampled:
        s0, s1 = float(sh["startS"]), float(sh["endS"])
        mid = round((s0 + s1) / 2.0, 2)
        t_orig = round(map_rip_to_orig(mid, knots or [], dur_orig, dur_rip), 2)
        sample_rows.append(
            {
                "shotIndex": int(sh.get("index", 1)),
                "startS": s0,
                "endS": s1,
                "tRipS": mid,
                "tOrigS": t_orig,
                "activeText": active_text_at(mid, pills or [], vo_segments or []),
            }
        )

    sheet_paths = build_50_50_sheets(code, file_sha[:12], rip_mp4, orig_mp4 if has_orig else None, sample_rows, per_page=16)
    primary_sheet = sheet_paths[0]
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    claude_bin = shutil.which("claude")
    if not claude_bin:
        return {
            "schemaVersion": SCHEMA_VERSION,
            "status": "fail" if w0_res["status"] == "fail" else "unverified",
            "checkedShots": len(sample_rows),
            "summary": w0_res["summary"] if w0_res["status"] == "fail" else "Brak Claude CLI na komputerze (unverified).",
            "workers": [{k: v for k, v in w0_res.items() if k != "issues"}],
            "issues": w0_res["issues"],
            "sheetPath": str(primary_sheet),
            "sheetPaths": [str(p) for p in sheet_paths],
            "sha256": file_sha,
            "checkedAt": now_iso,
        }

    has_exact_knots = len([k for k in (knots or []) if isinstance(k, (list, tuple)) and len(k) >= 2]) > 2
    knots_note = (
        "Kotwice KNOTS zdanie-do-zdania sa aktywne (lewa i prawa klatka to ten sam moment zdania)."
        if has_exact_knots
        else "UWAGA: Brak kotwic zdaniowych KNOTS (mapowanie liniowe) - lewa klatka ORYG moze byc przesunieta o 2-6 s wzgledem prawej klatki RIP! NIE zglaszaj samego przesuniecia czasu miedzy lewa a prawa klatka jako bledu; oceniaj twarde bledy na PRAWEJ klatce RIP."
    )
    read_sheets_instr = "\n".join(f"  - Strona {idx + 1}/{len(sheet_paths)}: {p}" for idx, p in enumerate(sheet_paths))
    shots_manifest = "\n".join(
        f"- #{i + 1} (Uj.{r['shotIndex']}, {r['startS']:.1f}-{r['endS']:.1f}s, dl.{r['endS']-r['startS']:.1f}s): RIP @{r['tRipS']:.1f}s vs ORYG @{r['tOrigS']:.1f}s | Slowo/Pigulka: {r['activeText'] or '(brak)'}"
        for i, r in enumerate(sample_rows)
    )
    dyn_rules = "\n".join(f"  * {r}" for r in clean_extra)
    brand_label = brand or "nasza marka"
    dyn_section = ("Najczestsze uwagi z czatow dla tego produktu:\n" + dyn_rules) if dyn_rules else ""

    common_header = f"""OBOWIAZKOWO najpierw uzyj narzedzia Read, aby obejrzec WSZYSTKIE strony arkusza 50/50 ({len(sheet_paths)} plikow JPG):
{read_sheets_instr}

Metadane: Kod={code} | Marka={brand_label} | Rynek={mkt.upper()} | Produkt={product_type}
Synchronizacja: {knots_note}
Wykaz klatek na arkuszach (LEWO = Oryginal, PRAWO = Nasz Rip):
{shots_manifest}

KALIBRACJA (NIE ZGLASZAJ JAKO BLAD): Nasze dodane pigulki z napisami ({mkt.upper()}), podmiana obcego opakowania na nasz produkt ({brand_label}) oraz nasza koncowa plansza sklepu sa CELOWE. Zglaszaj status="fail" WYLACZNIE przy ewidentnym, widocznym golym okiem zlamaniu Twojej dzialki ponizej (nie wchodz w dzialki innych workerow!)."""

    prompt_w1 = f"""Jestes WORKEREM #1: Sedzia B-Rolli, Rytmu '1 Zdanie = 1 B-Roll' i Zgodnosci Obraz == Slowo.
{common_header}

Dane rytmu ciec z Workera 0:
{cadence_report_txt}

SPRAWDZ WYLACZNIE SWOJA DZIALKE (B-ROLLE + ZDANIE=B-ROLL + OBRAZ==SLOWO):
1. ZASADA '1 ZDANIE = 1 B-ROLL' i ZERO LOSOWYCH CIEC: po hooku (0-6s) ujecie ma trzymac jedna mysl/zdanie bez przypadkowych przebitek w polowie zdania i bez ucinania cieplej sceny (np. przytulania pary) sztucznym B-rollem produktu. Zmiana mysli, wejscie 2. skladnika (np. 'and Saw Palmetto') lub wyliczanka godzin (2 AM / 4 AM / 6 AM) ma wlasny pasujacy B-roll (zero powtarzania identycznego B-rolla 5 s pozniej).
2. OBRAZ == SLOWO i SKLADNIK/NARZAD 1:1: obraz na prawej klatce musi pasowac do tekstu w naglowku ujecia! Jesli tekst mowi o konkretnym skladniku lub osobie (Saw Palmetto = palma sabalowa, Pumpkin Seed Oil = pestki dyni/ciemnorubinowy olej, stomach acid = zoladek z kwasem, wife = zona/para a nie samotny cierpiacy facet), kadr nie moze pokazywac sprzecznego obiektu! Ujecie wkladania kapsulki do ust jest dozwolone TYLKO gdy mowa o braniu/polykaniu kapsulki.
3. ZAKAZ SABOTAZU NASZYM LOGO i OCHRONA DOBRYCH B-ROLLI ORYGINALU: na zdaniach o wadach, bolu lub zgniataniu zwyklych produktow NIE WOLNO pokazywac naszego obrandowanego produktu ({brand_label})! Jesli lewa klatka oryginalu ma swietny prawdziwy B-roll z grafikami (2X/3X, czerwone kolka bolu), prawa klatka nie moze psuc go losowym AI-slopem sprzecznym ze slowem.
{dyn_section}

Zwroc czysty JSON: {{"status": "pass" lub "fail", "summary": "1 krotkie zdanie po polsku bez dlugich myslnikow", "issues": [{{"timeS": 4.2, "rule": "1 zdanie = 1 B-roll / Obraz == Slowo", "problem": "konkretny opis bledu B-rolla @Xs"}}]}}"""

    uk_boards_rule = (
        "3. DUZE CZYSTE PLANSZE EN W UK (Week 2 / Week 4 / Day 90): jesli na lewej klatce oryginalu widac duzy, czysty angielski tytul etapu (np. 'By Week 2', 'Week 4', 'Day 90'), to na prawej klatce NIE WOLNO go rozmazywac brudna plama i naklejac na wierzch malej bialej pigulki!"
        if mkt == "uk"
        else "3. BRAK OBCYCH NAPISOW W PL/CZ: na prawej klatce poza naszymi pigulkami i rekwizytami nie moga zostac nieprzetlumaczone obce naglowki konkurenta."
    )
    prompt_w2 = f"""Jestes WORKEREM #2: Sedzia Napisow (Pigulek 58px), Czystosci Inpaintingu, Cen i Planszy Sklepu.
{common_header}

SPRAWDZ WYLACZNIE SWOJA DZIALKE (PIGULKI + PLAMY + CENY + SKLEP):
1. BRUDNE PLAMY PO INPAINTINGU I WYSTAJACE STARE LITERY: sprawdz dokladnie okolice naszych pigulek, rogi kadru i rekwizyty (kalendarze, zegarki, tlo). Jesli widac rozmyta szara/kolorowa plame z wystajacymi ucietymi obcymi literami lub cyframi (np. rozmazana kartka kalendarza z resztkami cyfr, niedoczyszczony obcy napis wystajacy spod pigulki albo rozmazane cyfry 14,000 / 3:00 na zegarku) -> ZGLOS FAIL!
2. GEOMETRIA, STALA WYSOKOSC Y I BRAK MARTWEGO KARAOKE W PIGULKACH V11.8 (58-60px): pigulka to 1 zgrabny wspolny prostokat na jednej spojnej wysokosci Y w filmie. Zglos FAIL, jesli widzisz gigantyczne biale cegly zakrywajace pol ekranu, schodkowe osobne paski pod kazda linijka, chaotyczne skakanie napisow gora-dol miedzy ujeciami, pigulke nalozona prosto na czolo mowiacej twarzy albo martwe kolorowe (np. fioletowe) podswietlenie stojace na losowym slowie zamiast czystej pigulki.
{uk_boards_rule}
4. ZERO CEN I CZYSTA PLANSZA SKLEPU: w zadnej klatce (takze na koncowym ekranie sklepu!) nie moze byc zadnej ceny pienieznej cyframi (zl, £, $, KC) ani obcego rabatu '% off'. Na koncowej planszy sklepu pigulka NIE MOZE zakrywac przycisku zamowienia (CTA) ani nazwy produktu, nie moze byc zepsutych znakow (kwadracikow zamiast gwiazdek) ani koslawej wygenerowanej przez AI makiety zamiast prawdziwego sklepu.

Zwroc czysty JSON: {{"status": "pass" lub "fail", "summary": "1 krotkie zdanie po polsku bez dlugich myslnikow", "issues": [{{"timeS": 48.2, "rule": "Napisy / Plama / Sklep", "problem": "konkretny opis plamy, wystajacego napisu, ceny lub zaslonietego przycisku @Xs"}}]}}"""

    locale_rule = (
        "4. LOKALIZACJA UK: zakaz amerykanskiego leku 'Flomax' na pudelku/blistrze (ma byc brytyjski 'Tamsulosin') i zakaz szerokich amerykanskich podjazdow z USA zamiast brytyjskich ceglanych szeregowcow. W Bennett UK wylacznie szroniony sloik z miedziana zakretka (zakaz brazowych aptecznych butelek 'Night-Ease')."
        if mkt == "uk"
        else "4. LOKALIZACJA PL: zakaz obcych banknotow/walut ($, EUR, 20 CHF - w PL tylko banknoty PLN!), zakaz amerykanskich drewnianych domkow z przedmiesc USA (w PL bloki, kamienice, kostka brukowa) oraz zakaz niezlokalizowanych streamerow z USA/Azji w hooku."
        if mkt == "pl"
        else "4. LOKALIZACJA CZ: zakaz slowa 'Orthomax' i polskich zlotych 'zl/PLN' na ekranie."
    )
    prompt_w3 = f"""Jestes WORKEREM #3: Sedzia Spojnosci Stylu 1:1, Postaci, Skali Produktu w Dloni i Lokalizacji Kraju ({mkt.upper()}).
{common_header}

SPRAWDZ WYLACZNIE SWOJA DZIALKE (STYL 1:1 + POSTACIE + SKALA W DLONI + KRAJ):
1. JEDEN FORMAT WIZUALNY OD 0:00 DO KONCA:
   - Jesli 100% wszystkich klatek oryginalu po lewej to czysta animacja 3D / szkielet / claymation (ZERO zywych ludzi w calym oryginale po lewej!), to pojawienie sie zywej ludzkiej dloni, fotki stockowej lub slideshowu na prawej klatce RIPU = TWARDY FAIL! (Uwaga: jesli oryginal po lewej SAM miesza animacje 3D z zywymi ludzmi/kuchnia/parami, to mieszany VSL z ludzmi i rekwizytami w ripie jest PRAWIDLOWY!).
   - Jesli oryginal po lewej to podcast / gadajaca glowa (>= 35% kadrow z mowiaca twarza), a rip wycial twarz zostawiajac sam brzuch/mikrofon albo nalozyl dwa wideo AI na siebie = FAIL!
2. 1 POSTAC == 1 TWARZ I CIAGLOSC STROJU: ten sam glowny bohater musi miec te sama twarz, wiek i zarost w calym filmie oraz w jednoczesnym okienku PiP (np. gladko ogolony prezenter w PiP + brodaty obcy facet jako on na randce w kawiarni = FAIL!). W rozmowie 2 osob siedza 2 rozne postacie naprzeciw siebie (zakaz 2 klonow tej samej osoby).
3. REALISTYCZNA SKALA PRODUKTU W DLONI I FIZYKA AI: sloik, butelka lub wkladka trzymana w rece musi miec naturalna skale ludzkiej dloni - gigantyczny sloik wielkosci przedramienia, zdeformowana 6-palczasta dlon AI lub lewitujacy w powietrzu but = TWARDY FAIL!
{locale_rule}

Zwroc czysty JSON: {{"status": "pass" lub "fail", "summary": "1 krotkie zdanie po polsku bez dlugich myslnikow", "issues": [{{"timeS": 18.7, "rule": "Styl 1:1 / Postac / Skala / Kraj", "problem": "konkretny opis defektu stylu, twarzy, skali sloika lub kraju @Xs"}}]}}"""

    worker_specs = [
        ("broll_and_cuts", "2. B-rolle i Obraz == Slowo", "B-rolle", prompt_w1),
        ("captions_and_cleaning", "3. Napisy 58px, Plamy i Sklep", "Napisy/Plamy", prompt_w2),
        ("style_cast_and_locale", "4. Styl 1:1, Postac, Skala i Kraj", "Styl/Postac/Kraj", prompt_w3),
    ]

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futs = [
            pool.submit(_run_claude_specialist_worker, claude_bin, w_id, w_lbl, w_tag, w_pr, model)
            for (w_id, w_lbl, w_tag, w_pr) in worker_specs
        ]
        ai_results = [f.result() for f in futs]

    all_workers_raw = [w0_res] + ai_results
    merged_issues: List[Dict[str, Any]] = []
    for w in all_workers_raw:
        for iss in (w.get("issues") or []):
            dup = any(
                abs(float(ex["timeS"]) - float(iss["timeS"])) <= 0.8 and ex.get("problem", "")[:28].lower() == iss.get("problem", "")[:28].lower()
                for ex in merged_issues
            )
            if not dup:
                merged_issues.append(iss)
    merged_issues.sort(key=lambda x: float(x.get("timeS") or 0.0))

    workers_public = [
        {
            "id": w["id"],
            "label": w["label"],
            "status": w["status"],
            "summary": w["summary"],
            "issueCount": int(w.get("issueCount") or 0),
        }
        for w in all_workers_raw
    ]

    any_fail = any(w["status"] == "fail" for w in workers_public) and len(merged_issues) > 0
    any_unverified = any(w["status"] == "unverified" for w in workers_public)

    # FAIL-CLOSED: jesli ktorykolwiek worker ma fail -> fail; jesli ktorykolwiek ma unverified (timeout) -> unverified (NIGDY pass!)
    if any_fail:
        overall_status = "fail"
    elif any_unverified:
        overall_status = "unverified"
    else:
        overall_status = "pass"

    failed_labels = [w["label"].split(". ", 1)[-1] for w in workers_public if w["status"] == "fail"]
    unver_labels = [w["label"].split(". ", 1)[-1] for w in workers_public if w["status"] == "unverified"]
    if overall_status == "pass":
        overall_summary = f"4/4 workerow PASS ({len(sample_rows)} ujec na {len(sheet_paths)} ark., rytm {len(rip_shots)} ciec)."
    elif overall_status == "fail":
        overall_summary = f"Zablokowano przez: {', '.join(failed_labels)} ({len(merged_issues)} bledow do poprawy)."
    else:
        overall_summary = f"Niepelna weryfikacja (timeout/brak odpowiedzi): {', '.join(unver_labels)}."

    report = {
        "schemaVersion": SCHEMA_VERSION,
        "cacheKey": cache_key,
        "status": overall_status,
        "checkedShots": len(sample_rows),
        "pageCount": len(sheet_paths),
        "summary": _clean(overall_summary),
        "workers": workers_public,
        "issues": merged_issues,
        "sheetPath": str(primary_sheet),
        "sheetPaths": [str(p) for p in sheet_paths],
        "sha256": file_sha,
        "checkedAt": now_iso,
    }
    if overall_status == "pass":
        cache_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def run_surgical_autofix_worker(
    folder: Path,
    code: str,
    rip_mp4: Path,
    orig_mp4: Optional[Path],
    qa_report: Dict[str, Any],
    round_num: int = 1,
    model: str = "sonnet",
) -> bool:
    """Odpala pod `flock` niezaleznego Workera-Chirurga ($0.00 API), ktory naprawia WYLACZNIE sekundy odrzucone przez 4 Sedziow."""
    claude_bin = shutil.which("claude")
    if not claude_bin:
        return False

    autofix_json = folder / f"qa_autofix_{code}.json"
    autofix_json.write_text(json.dumps(qa_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lock_p = Path(f"/tmp/szekspir_autofix_{code}.lock")

    issues_lines = "\n".join(
        f"- @{float(iss.get('timeS') or 0):.1f}s [{iss.get('worker', 'QA')} | {iss.get('rule')}]: {iss.get('problem')}"
        for iss in (qa_report.get("issues") or [])
    )
    sheets_list = ", ".join(qa_report.get("sheetPaths") or [str(qa_report.get("sheetPath") or "")])
    orig_hint = str(orig_mp4) if orig_mp4 else "(brak osobnego oryginalu)"

    prompt = _clean(
        f"""Jestes Chirurgiem Auto-Naprawy Wideo (runda {round_num}/2, $0.00 API).
4 Niezaleznych Sedziow zablokowalo wysylke filmu `{rip_mp4}` ({code}).

Wykryte bledy do naprawy:
{issues_lines}

Arkusze porownawcze 50/50 do wgladu (Read): {sheets_list}
Oryginal MP4: {orig_hint}
Folder paczki: {folder}

ZASADY CHIRURGII:
1. Napraw WYLACZNIE powyzsze zgloszone sekundy/ujecia (reszta filmu oraz zatwierdzone sceny musza pozostac nietkniete 1:1, zachowaj audio `-c:a copy`, chyba ze blad dotyczy dziury ciszy/ogona audio).
2. Korzystaj z czystych baz (`clean/`, `02_PRODUKCJA_SRC/`, oryginalu lub `patch_fast.py` z `/Users/jakubcabanowski/Projects/video-worker/patch_fast.py`) - NIGDY nie zamazuj wypalonej naszej pigulki na gotowym MP4!
3. Przed nadpisaniem `{rip_mp4}` odloz kopie do `{folder}/_ARCHIWUM/{code}_before_autofix_r{round_num}.mp4`.
4. Na M4 Max uruchamiaj maksymalnie 1 proces ffmpeg naraz (`-threads 4`). Po zapisie zweryfikuj `ffprobe` (1080x1920) i zakoncz krotkim podsumowaniem."""
    )

    env = _subscription_only_env(f"surgical_autofix_{code}_r{round_num}")
    before_sha = sha256_file(rip_mp4)

    with open(lock_p, "w", encoding="utf-8") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            subprocess.run(
                [
                    claude_bin,
                    "-p",
                    "--no-session-persistence",
                    "--model",
                    model,
                    "--permission-mode",
                    "bypassPermissions",
                    "--add-dir",
                    str(folder),
                    str(Path("/Users/jakubcabanowski/Projects/video-worker")),
                    str(QA_WORK_DIR),
                    "--",
                    prompt,
                ],
                env=env,
                cwd=str(folder),
                timeout=360,
            )
        except Exception:
            return False
        finally:
            try:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass

    if not rip_mp4.is_file():
        return False
    after_sha = sha256_file(rip_mp4)
    return after_sha != before_sha


def main() -> None:
    ap = argparse.ArgumentParser(description="4-Warstwowy Zespol Sedziow Obrazu i Audio 50/50 v3 ($0.00 API)")
    ap.add_argument("rip_mp4", help="Sciezka do naszego gotowego ripu MP4")
    ap.add_argument("--orig", default="", help="Opcjonalna sciezka do oryginalu MP4")
    ap.add_argument("--code", default="", help="Kod reklamy, np. VID-00234")
    ap.add_argument("--market", default="pl", help="Rynek: pl | uk | cz")
    ap.add_argument("--product-type", default="all", help="Typ produktu: supplement | insole | lifter | knee_brace | kitchen | all")
    ap.add_argument("--brand", default="", help="Nazwa marki")
    ap.add_argument("--model", default="sonnet", help="Model Claude CLI (domyslnie sonnet)")
    ap.add_argument("--no-cache", action="store_true", help="Wymus swieza ocene wszystkich 4 workerow")
    args = ap.parse_args()

    rip_p = Path(args.rip_mp4).resolve()
    if not rip_p.is_file():
        sys.stderr.write(f"[BLAD] Nie znaleziono pliku: {rip_p}\n")
        sys.exit(1)
    orig_p = Path(args.orig).resolve() if args.orig else None
    code = args.code or rip_p.stem

    rep = judge_video_50_50(
        code=code,
        rip_mp4=rip_p,
        orig_mp4=orig_p,
        market=args.market,
        product_type=args.product_type,
        brand=args.brand,
        model=args.model,
        use_cache=not args.no_cache,
    )
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    if rep.get("status") in ("fail", "unverified"):
        sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
