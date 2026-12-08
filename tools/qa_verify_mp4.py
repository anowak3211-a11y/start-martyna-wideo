#!/usr/bin/env python3
"""Bramka kontrolna QA dla Martyny i Claude przed oddaniem paczki (V11.7).
Sprawdza na gotowych plikach MP4 i index.html:
1. Rozdzielczosc natywna 1080x1920 i nazwe MS_<PRODUKT>_<NUMER>.mp4 (zero zakazanych slow medycznych).
2. Glosnosc EBU R128 (-17.8 .. -12.8 LUFS, wymagana sciezka audio!) oraz dynamike LRA >= 1.65 LU (blokuje przyspieszona wiewiorke 1.45x).
3. Brak mikro-przebitek < 0.55 s po hooku 4.8 s.
4. Skan klatek RapidOCR pod katem zakazanych cen (zl, £, €, % off, 99,99, 47.98) - blad OCR = twardy blad zamiast cichego pominiecia!
5. Brak dlugich myslnikow (U+2014 / U+2013) w index.html i JSON-ach oraz dynamiczne ?v=<timestamp> (blokuje sztywne ?v=1).

Uzycie:
  ~/.martyna_ai_venv/bin/python tools/qa_verify_mp4.py <folder_paczki_lub_plik.mp4>
"""
import json
import re
import subprocess
import sys
from pathlib import Path

BANNED_NAME_RX = re.compile(r"(prostate|bladder|leak|dht|glp-?1|ozempic|ostrog)", re.I)
PRICE_OCR_RX = re.compile(
    r"(?:\b\d{1,4}[.,]\d{2}\s*(?:z[łl]|pln|eur|czk|k[čc])\b|[£€$]\s*\d{1,4}(?:[.,]\d{2})?|\b\d{1,2}\s*%\s*(?:off|taniej|rabat\w*)\b|\b(?:99[.,]99|119[.,]99|149[.,]99|155[.,]00|47[.,]98|23[.,]99|31[.,]99)\b)",
    re.I,
)


def check_one_mp4(mp4: Path, errors: list[str], ocr_engine) -> None:
    if BANNED_NAME_RX.search(mp4.name):
        errors.append(f"{mp4.name}: zakazane slowo medyczne w nazwie pliku MP4!")

    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "json", str(mp4)],
        text=True,
    )
    info = json.loads(out)
    st = (info.get("streams") or [{}])[0]
    w, h = int(st.get("width", 0)), int(st.get("height", 0))
    dur = float((info.get("format") or {}).get("duration") or 0.0)
    if (w, h) != (1080, 1920):
        errors.append(f"{mp4.name}: zla rozdzielczosc {w}x{h} (wymagane 1080x1920)!")

    eb = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(mp4), "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True,
    ).stderr
    m_i = re.findall(r"I:\s+(-?[\d.]+) LUFS", eb)
    m_lra = re.findall(r"LRA:\s+([\d.]+) LU", eb)
    if not m_i:
        errors.append(f"{mp4.name}: brak sciezki audio lub cisza w pliku MP4!")
    else:
        lufs = float(m_i[-1])
        if not (-17.8 <= lufs <= -12.8):
            errors.append(f"{mp4.name}: glosnosc {lufs:.1f} LUFS poza oknem (-15 LUFS docelowo)!")
    if m_lra:
        lra = float(m_lra[-1])
        if lra < 1.65:
            errors.append(f"{mp4.name}: za plaska dynamika audio LRA={lra:.2f} < 1.65 LU (sprawdz czy nie scisnieto lektora >1.18x i czy gra podklad BGM)!")

    sc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-an", "-vf", "scale=270:-2,scdet=threshold=14:sc_pass=0", "-f", "null", "-"],
        capture_output=True, text=True,
    ).stderr
    cuts = [float(m.group(2)) for m in re.finditer(r"lavfi\.scd\.score:\s*([\d.]+),\s*lavfi\.scd\.time:\s*([\d.]+)", sc)]
    flashes = [f"{a:.2f}s ({b-a:.2f}s)" for a, b in zip(cuts, cuts[1:]) if a >= 4.8 and (b - a) < 0.55]
    if flashes:
        errors.append(f"{mp4.name}: krotkie przebitki-migawki po hooku: {', '.join(flashes[:4])} (min. 1.20 s na ujecie)!")

    try:
        import cv2

        cap = cv2.VideoCapture(str(mp4))
        if not cap.isOpened():
            raise RuntimeError("cv2.VideoCapture nie otworzyl pliku MP4")
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        n_samples = max(4, min(20, int(dur // 2.5)))
        for k in range(n_samples):
            t_s = dur * ((k + 0.5) / n_samples)
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(t_s * fps)))
            ok, fr = cap.read()
            if not ok or fr is None:
                continue
            res, _ = ocr_engine(fr)
            txt = " ".join(str(it[1]) for it in (res or []) if len(it) >= 2)
            pm = PRICE_OCR_RX.search(txt)
            if pm:
                errors.append(f"{mp4.name} @{t_s:.1f}s: wykryto zakazana cene / rabat na ekranie (`{pm.group(0)}`)!")
                break
        cap.release()
    except Exception as exc:
        errors.append(f"{mp4.name}: blad skanera OCR klatek ({exc}) - uruchom przez ~/.martyna_ai_venv/bin/python!")


def main():
    if len(sys.argv) < 2:
        raise SystemExit("Uzycie: qa_verify_mp4.py <folder_paczki_lub_plik.mp4>")
    target = Path(sys.argv[1]).resolve()
    if not target.exists():
        print(f"[QA BRAMKA MARTYNY - BLAD]: Sciezka nie istnieje: {target}", file=sys.stderr)
        sys.exit(2)

    errors: list[str] = []
    mp4s = [target] if target.is_file() and target.suffix.lower() == ".mp4" else sorted(
        p for p in target.glob("*.mp4") if not p.name.startswith(".")
    )
    if not mp4s:
        print(f"[QA BRAMKA MARTYNY - BLAD]: Brak plikow .mp4 do sprawdzenia w {target}!", file=sys.stderr)
        sys.exit(2)

    try:
        from rapidocr_onnxruntime import RapidOCR
        ocr_engine = RapidOCR()
    except Exception as exc:
        print(f"[QA BRAMKA MARTYNY - BLAD]: Brak RapidOCR ({exc})! Uruchom przez ~/.martyna_ai_venv/bin/python", file=sys.stderr)
        sys.exit(2)

    for m in mp4s:
        check_one_mp4(m, errors, ocr_engine)

    folder = target if target.is_dir() else target.parent
    for doc in list(folder.glob("*.html")) + list(folder.glob("*.json")) + list((folder / "01_ROBOCZE").glob("*.json")):
        if not doc.is_file():
            continue
        raw = doc.read_text(encoding="utf-8", errors="ignore")
        if "\u2014" in raw or "\u2013" in raw:
            errors.append(f"{doc.name}: zawiera zakazany dlugi myslnik (U+2014 / U+2013)!")
        if doc.name == "index.html" and re.search(r"\?v=1(?![0-9])", raw):
            errors.append("index.html: statyczne ?v=1 zamiast dynamicznego ?v=<mtime_pliku>!")

    if errors:
        print("[QA BRAMKA MARTYNY - WYKRYTO BLEDY DO POPRAWY]:", file=sys.stderr)
        for e in errors:
            print(" -", e, file=sys.stderr)
        sys.exit(2)
    print(f"[QA BRAMKA MARTYNY OK] Zweryfikowano {len(mp4s)} film(ow) MP4 w {folder.name} - 0 bledow!")


if __name__ == "__main__":
    main()
