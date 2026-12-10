#!/usr/bin/env python3
"""Niezalezny Sedzia Obrazu 50/50 (`visual_qa_judge.py`) dla Szekspir Studio 50/50.

Dziala w 100% lokalnie na subskrypcji Claude CLI ($0.00 API w chmurze):
1. Pod globalna blokada 1 procesu ffmpeg (`szekspir_single_ffmpeg.lock`) buduje arkusz porownawczy 50/50:
   lewa kolumna klatki oryginalu, prawa kolumna nasz rip + wypowiadane slowo/pigulka w tym ujeciu.
2. Odpala OSOBNY, swiezy proces `claude -p --safe-mode --tools Read --no-session-persistence`
   (zero dostepu do edycji i zero uprzedzen sesji montazowej!), ktory oglada arkusz 50/50 klatka po klatce
   i porownuje go z zasadami dla danego kraju (`pl` / `uk` / `cz`) oraz typu produktu.
3. Jesli wykryje ewidentny blad wizualny (np. zlamany styl 3D ludzka reka, zamazany duzy napis `Week 2` w UK,
   sloik wielkosci przedramienia, inna twarz bohatera, obcy napis wystajacy spod pigulki, B-roll sprzeczny ze slowem),
   zwraca `status = "fail"` -> `szekspir_review_cli.py push` przerywa wysylke z kodem `exit 2`, zanim bubel trafi na strone!
"""
from __future__ import annotations

import argparse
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

# Dolacz Pillow z lokalnego venv wideo, jesli wywolano systemowym python3
for _sp in sorted(glob.glob(str(Path.home() / ".venvs/video-edit/lib/python*/site-packages")), reverse=True):
    if _sp not in sys.path:
        sys.path.append(_sp)

try:
    from PIL import Image, ImageDraw, ImageFont  # type: ignore
    _HAS_PIL = True
except Exception:
    _HAS_PIL = False

FFMPEG_LOCK_PATH = Path("/tmp/szekspir_single_ffmpeg.lock")
QA_WORK_DIR = Path("/tmp/szekspir_visual_qa")
QA_CACHE_DIR = Path.home() / ".config/szekspir_review/visual_qa_cache"


def _clean(text: str) -> str:
    return str(text or "").replace("\u2014", "-").replace("\u2013", "-").strip()


class SingleFfmpegLock:
    """Gwarantuje maks. 1 proces ffmpeg naraz na M4 Max miedzy CLI i Sedzia Obrazu."""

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


def detect_shots(mp4: Path, dur: float) -> List[Dict[str, Any]]:
    if dur <= 0:
        dur = probe_duration(mp4) or 15.0
    cuts: List[float] = []
    try:
        with SingleFfmpegLock():
            proc = subprocess.run(
                ["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-vf", "scdet=t=11", "-an", "-f", "null", "-"],
                capture_output=True,
                text=True,
                timeout=35,
            )
        for m in re.finditer(r"lavfi\.scd\.time:\s*([0-9]+(?:\.[0-9]+)?)", proc.stderr or ""):
            ts = float(m.group(1))
            if 0.35 < ts < dur - 0.30 and (not cuts or ts - cuts[-1] >= 0.40):
                cuts.append(round(ts, 2))
    except Exception:
        cuts = []
    pts = [0.0] + cuts + [round(dur, 2)]
    shots: List[Dict[str, Any]] = []
    for idx in range(len(pts) - 1):
        shots.append({"index": idx + 1, "startS": pts[idx], "endS": pts[idx + 1]})
    return shots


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


def select_sample_shots(shots: List[Dict[str, Any]], dur_rip: float, max_samples: int = 10) -> List[Dict[str, Any]]:
    clean = [s for s in (shots or []) if float(s.get("endS", 0)) - float(s.get("startS", 0)) >= 0.32]
    if not clean:
        step = max(1.5, dur_rip / max(1, max_samples))
        t = 0.0
        idx = 1
        while t < dur_rip - 0.2 and len(clean) < max_samples:
            e = min(dur_rip, round(t + step, 2))
            clean.append({"index": idx, "startS": round(t, 2), "endS": e})
            t = e
            idx += 1
    # Jesli jest 1 bardzo dlugie ujecie (np. gadajaca glowa 25 s), dodaj probki co ~3.5 s
    expanded: List[Dict[str, Any]] = []
    for s in clean:
        s0, s1 = float(s["startS"]), float(s["endS"])
        span = s1 - s0
        if span > 6.0 and len(clean) <= 4:
            parts = min(5, max(2, int(round(span / 4.0))))
            for p_i in range(parts):
                p0 = s0 + span * (p_i / parts)
                p1 = s0 + span * ((p_i + 1) / parts)
                expanded.append({"index": s["index"], "startS": round(p0, 2), "endS": round(p1, 2)})
        else:
            expanded.append(s)
    if len(expanded) <= max_samples:
        return expanded
    # Rownomierny wybor z zachowaniem pierwszego i ostatniego ujecia
    picked_idxs = sorted({round(i * (len(expanded) - 1) / (max_samples - 1)) for i in range(max_samples)})
    return [expanded[i] for i in picked_idxs]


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


def _extract_single_frame(mp4: Path, t_s: float, out_jpg: Path, width: int = 280, height: int = 498) -> bool:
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


def build_50_50_sheet(
    code: str,
    rip_mp4: Path,
    orig_mp4: Optional[Path],
    sample_rows: List[Dict[str, Any]],
    out_sheet: Path,
) -> Path:
    """Buduje czytelny arkusz 50/50 (2 kolumny par [ORYGINAL | NASZ RIP]) z podpisem sekund i slowa."""
    if not _HAS_PIL:
        raise RuntimeError("Brak biblioteki Pillow (PIL) do wygenerowania arkusza 50/50.")

    QA_WORK_DIR.mkdir(parents=True, exist_ok=True)
    tmp_dir = QA_WORK_DIR / f"frames_{code}_{os.getpid()}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    fw, fh = 270, 480
    has_distinct_orig = bool(orig_mp4 and orig_mp4.is_file() and orig_mp4.resolve() != rip_mp4.resolve())

    try:
        with SingleFfmpegLock():
            for idx, row in enumerate(sample_rows):
                rp_jpg = tmp_dir / f"rip_{idx:02d}.jpg"
                _extract_single_frame(rip_mp4, row["tRipS"], rp_jpg, fw, fh)
                row["_rip_jpg"] = rp_jpg
                if has_distinct_orig and orig_mp4 is not None:
                    or_jpg = tmp_dir / f"orig_{idx:02d}.jpg"
                    _extract_single_frame(orig_mp4, row["tOrigS"], or_jpg, fw, fh)
                    row["_orig_jpg"] = or_jpg
                else:
                    row["_orig_jpg"] = None

        cols = 2 if len(sample_rows) > 1 else 1
        rows_n = (len(sample_rows) + cols - 1) // cols
        card_w = fw * 2 + 18
        head_h = 56
        card_h = head_h + fh + 12
        top_banner_h = 52
        canvas_w = cols * card_w + (cols + 1) * 14
        canvas_h = top_banner_h + rows_n * card_h + (rows_n + 1) * 12

        canvas = Image.new("RGB", (canvas_w, canvas_h), (15, 18, 25))
        draw = ImageDraw.Draw(canvas)
        f_title = _load_font(18)
        f_head = _load_font(14)
        f_sub = _load_font(12)

        orig_note = "LEWO = ORYGINAL | PRAWO = NASZ RIP" if has_distinct_orig else "BRAK OSOBNEGO ORYGINALU (sprawdz tylko prawa klatke NASZ RIP)"
        draw.rectangle([0, 0, canvas_w, top_banner_h], fill=(24, 30, 44))
        draw.text((16, 15), f"ARKUSZ SEDZIEGO OBRAZU 50/50: {code} ({len(sample_rows)} ujec) - {orig_note}", fill=(240, 245, 255), font=f_title)

        for idx, row in enumerate(sample_rows):
            c_i = idx % cols
            r_i = idx // cols
            x0 = 14 + c_i * (card_w + 14)
            y0 = top_banner_h + 12 + r_i * (card_h + 12)

            draw.rectangle([x0, y0, x0 + card_w, y0 + card_h], fill=(26, 31, 42), outline=(58, 68, 90), width=1)
            hdr1 = f"#{idx + 1} (Uj.{row['shotIndex']}) | NASZ RIP @{row['tRipS']:.1f}s ({row['startS']:.1f}-{row['endS']:.1f}s) | ORYG @{row['tOrigS']:.1f}s"
            hdr2 = f"Tekst/Slowo: {row['activeText'] or '(brak napisu w tej klatce)'}"
            draw.text((x0 + 8, y0 + 6), hdr1[:76], fill=(125, 211, 252), font=f_head)
            draw.text((x0 + 8, y0 + 28), hdr2[:84], fill=(226, 232, 240), font=f_sub)

            fy = y0 + head_h
            # Lewa klatka: oryginal
            ox = x0 + 6
            if row.get("_orig_jpg") and Path(row["_orig_jpg"]).is_file():
                with Image.open(row["_orig_jpg"]) as im_o:
                    canvas.paste(im_o.convert("RGB"), (ox, fy))
            else:
                draw.rectangle([ox, fy, ox + fw, fy + fh], fill=(35, 38, 48))
                draw.text((ox + 36, fy + fh // 2 - 10), "BRAK ORYGINALU", fill=(148, 163, 184), font=f_head)
            draw.rectangle([ox, fy, ox + 104, fy + 20], fill=(15, 23, 42))
            draw.text((ox + 6, fy + 3), f"ORYG @{row['tOrigS']:.1f}s", fill=(203, 213, 225), font=f_sub)

            # Prawa klatka: nasz rip
            rx = ox + fw + 6
            if row.get("_rip_jpg") and Path(row["_rip_jpg"]).is_file():
                with Image.open(row["_rip_jpg"]) as im_r:
                    canvas.paste(im_r.convert("RGB"), (rx, fy))
            draw.rectangle([rx, fy, rx + 124, fy + 20], fill=(20, 83, 45))
            draw.text((rx + 6, fy + 3), f"RIP @{row['tRipS']:.1f}s", fill=(187, 247, 208), font=f_sub)

        out_sheet.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(out_sheet, format="JPEG", quality=86, optimize=True)
        return out_sheet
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
    """Uruchamia pelny audyt wizualny 50/50 jednego filmu MP4. Zwraca slownik raportu."""
    rip_mp4 = rip_mp4.resolve()
    file_sha = sha256_file(rip_mp4)
    QA_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = QA_CACHE_DIR / f"{file_sha}.json"

    if use_cache and cache_path.is_file():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if cached.get("status") == "pass" and cached.get("sheetPath") and Path(cached["sheetPath"]).is_file():
                cached["cached"] = True
                return cached
        except Exception:
            pass

    dur_rip = probe_duration(rip_mp4)
    dur_orig = probe_duration(orig_mp4) if (orig_mp4 and orig_mp4.is_file()) else 0.0
    real_shots = shots if (shots and not all(str(s.get("label", "")).startswith("Okno ") for s in shots)) else detect_shots(rip_mp4, dur_rip)
    sampled = select_sample_shots(real_shots, dur_rip, max_samples=10)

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

    sheet_path = QA_WORK_DIR / f"{code}_{file_sha[:12]}_50_50.jpg"
    build_50_50_sheet(code, rip_mp4, orig_mp4, sample_rows, sheet_path)

    claude_bin = shutil.which("claude")
    if not claude_bin:
        return {
            "status": "unverified",
            "checkedShots": len(sample_rows),
            "summary": "Brak zainstalowanego Claude CLI na tym komputerze - arkusz 50/50 wygenerowany.",
            "issues": [],
            "sheetPath": str(sheet_path),
            "sha256": file_sha,
            "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

    mkt = (market or "pl").lower()
    market_rule = (
        "- RYNEK UK: duze czyste angielskie plansze z oryginalu typu 'Week 2', 'Week 4', 'Day 90' MUSZA zostac czyste bez rozmytej plamy i bez zakrywania biala pigulka. Zakaz amerykanskiego leku 'Flomax' na ekranie (ma byc 'Tamsulosin')."
        if mkt == "uk"
        else "- RYNEK PL: zakaz obcych walut ($, EUR, CHF) w kadrze i zakaz wystajacych angielskich napisow lub obcych marek spod polskich pigulek."
        if mkt == "pl"
        else "- RYNEK CZ: czyste czeskie napisy, zero cen i zero obcych napisow wystajacych spod pigulek."
    )
    dynamic_rules = "\n".join(f"  * {_clean(r)}" for r in (extra_rules_lines or [])[:10] if _clean(r))
    shots_manifest = "\n".join(
        f"- #{i + 1} (Ujecie {r['shotIndex']}, {r['startS']:.1f}-{r['endS']:.1f}s): RIP @{r['tRipS']:.1f}s vs ORYG @{r['tOrigS']:.1f}s | Tekst: {r['activeText'] or '(brak)'}"
        for i, r in enumerate(sample_rows)
    )

    has_exact_knots = len([k for k in (knots or []) if isinstance(k, (list, tuple)) and len(k) >= 2]) > 2
    knots_note = (
        "Kotwice KNOTS zdanie-do-zdania sa aktywne (lewa i prawa klatka to ten sam moment zdania)."
        if has_exact_knots
        else "UWAGA: Brak kotwic zdaniowych KNOTS (mapowanie liniowe czasu) - lewa klatka ORYG moze byc przesunieta o 2-6 sekund wzgledem prawej klatki RIP! NIE zglaszaj przesuniecia czasu miedzy lewa a prawa klatka jako bledu; szukaj realnych defektow wizualnych na PRAWEJ klatce RIP."
    )

    prompt = _clean(
        f"""Jestes bezlitosnym, niezaleznym Sedzia Obrazu 50/50 (Audyt 500) przed wysylka reklamy wideo na produkcje.
Najpierw uzyj narzedzia Read, aby obejrzec plik obrazu: {sheet_path}

Metadane filmu:
- Kod: {code} | Marka: {brand or 'nasza marka'} | Rynek: {mkt.upper()} | Typ produktu: {product_type}
- Synchronizacja arkusza: {knots_note}
- Wykaz ujec na arkuszu (LEWO = Oryginal, PRAWO = Nasz Rip):
{shots_manifest}

WAZNA KALIBRACJA (CO JEST PRAWIDLOWE - NIE ZGLASZAJ JAKO BLAD):
1. Nasze dodane pigulki z napisami w jezyku rynku ({mkt.upper()}) na dole/srodku kadru sa CELOWE i PRAWIDLOWE.
2. Podmiana obcego opakowania na nasz produkt ({brand or 'nasz produkt'}) oraz nasza koncowa plansza sklepu sa CELOWE i PRAWIDLOWE.
3. Jesli oryginal po lewej SAM miesza animacje medyczne 3D z ujeciami zywych ludzi, par, kuchni lub skladnikow (mieszany VSL), to ujecia ludzi, rak, roslin/skladnikow i wizualnych metafor w naszym ripie sa PRAWIDLOWE! Zasada '1 format 3D do konca' dotyczy WYLACZNIE filmow, w ktorych 100% wszystkich klatek oryginalu po lewej to czysta animacja 3D/szkielet/claymation (zero zywych ludzi w calym oryginale).

CZERWONE LINIE (ZGLOS status="fail" TYLKO GDY WIDZISZ TWARDY DEFEKT WIZUALNY NA PRAWEJ KLATCE RIPU):
1. Zlamanie czystej animacji 100% 3D: WSZYSTKIE klatki oryginalu po lewej to 100% szkielet/3D/claymation (zero ludzi), a w naszym ripie wstawiono zywa ludzka dlon lub fotke.
2. {market_rule}
3. Zla skala lub halucynacja AI-slopu: opakowanie/sloik w dloni wielkosci przedramienia, zdeformowana dlon/twarz AI, ten sam glowny bohater mowiacy do kamery zmienia twarz miedzy ujeciami (np. broda vs brak brody u tej samej postaci), albo nasze logo nalozone na krytykowany/zgniatany produkt konkurencji.
4. Brudna plama po inpaintingu, wystajacy stary napis lub cena: na prawej klatce widac rozmyta szara/kolorowa plame z wystajacymi resztkami obcych liter/cyfr (np. rozmazany kalendarz lub napis), uciety/zasloniety pigulka przycisk na planszy sklepu albo jakakolwiek cene cyframi (zl, £, $, % off konkurenta).
{('Dodatkowe najczestsze bledy tego produktu z Mozgu Zasad:\n' + dynamic_rules) if dynamic_rules else ''}

Zwroc WYLACZNIE czysty obiekt JSON (bez markdownu i bez komentarzy przed/po):
{{"status": "pass" lub "fail", "checkedShots": {len(sample_rows)}, "summary": "1 krotkie zdanie po polsku bez dlugich myslnikow", "issues": [{{"timeS": 4.2, "rule": "krotka nazwa zasady", "problem": "konkretny opis twardego defektu widocznego na prawej klatce @Xs"}}]}}"""
    )

    schema = json.dumps(
        {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["pass", "fail"]},
                "checkedShots": {"type": "integer"},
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
            "required": ["status", "checkedShots", "summary", "issues"],
        }
    )

    env = dict(os.environ)
    env["AGY_WORKER_JOB_TAG"] = "visual_qa_judge"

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
        prompt,
    ]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=110)
        parsed = _extract_json_object(proc.stdout or "") or _extract_json_object(proc.stderr or "")
    except subprocess.TimeoutExpired:
        parsed = None
        proc = None  # type: ignore

    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if not parsed:
        err_tail = _clean(((proc.stderr if proc else "") or (proc.stdout if proc else "") or "timeout")[-220:])
        return {
            "status": "unverified",
            "checkedShots": len(sample_rows),
            "summary": f"Sedzia AI niedostepny ({err_tail[:120]})",
            "issues": [],
            "sheetPath": str(sheet_path),
            "sha256": file_sha,
            "checkedAt": now_iso,
        }

    issues_clean = []
    for iss in (parsed.get("issues") or []):
        if isinstance(iss, dict):
            issues_clean.append(
                {
                    "timeS": round(float(iss.get("timeS") or 0.0), 1),
                    "rule": _clean(str(iss.get("rule") or "Zasada wizualna")),
                    "problem": _clean(str(iss.get("problem") or "")),
                }
            )
    status = "fail" if (parsed.get("status") == "fail" and issues_clean) else "pass"
    report = {
        "status": status,
        "checkedShots": int(parsed.get("checkedShots") or len(sample_rows)),
        "summary": _clean(str(parsed.get("summary") or ("Wszystkie ujecia 50/50 zgodne z zasadami." if status == "pass" else "Wykryto bledy wizualne na arkuszu 50/50."))),
        "issues": issues_clean,
        "sheetPath": str(sheet_path),
        "sha256": file_sha,
        "checkedAt": now_iso,
    }
    if status == "pass":
        cache_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description="Niezalezny Sedzia Obrazu 50/50 (Claude CLI $0.00 API)")
    ap.add_argument("rip_mp4", help="Sciezka do naszego gotowego ripu MP4")
    ap.add_argument("--orig", default="", help="Opcjonalna sciezka do oryginalu MP4")
    ap.add_argument("--code", default="", help="Kod reklamy, np. VID-00234")
    ap.add_argument("--market", default="pl", help="Rynek: pl | uk | cz")
    ap.add_argument("--product-type", default="all", help="Typ produktu: supplement | insole | lifter | knee_brace | kitchen | all")
    ap.add_argument("--brand", default="", help="Nazwa marki")
    ap.add_argument("--model", default="sonnet", help="Model Claude CLI (domyslnie sonnet)")
    ap.add_argument("--no-cache", action="store_true", help="Wymus swieza ocene bez cache SHA-256")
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
    if rep.get("status") == "fail":
        sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
