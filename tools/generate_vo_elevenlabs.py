#!/usr/bin/env python3
"""Generator lektora ElevenLabs V10.13 (Zloty Standard - cache blokow SHA1, retry sieciowy, s16 mono).
Uzycie:
  ~/.martyna_ai_venv/bin/python tools/generate_vo_elevenlabs.py --text-file skrypt_tts.txt --out vo.wav --lang pl --voice-id ATDYKq0ifCwKb9Q3kY4J
"""
import argparse
import hashlib
import os
import re
import shlex
import subprocess
import tempfile
import time
from pathlib import Path

BANNED_VOICES = {
    "0el4HQ5fH8KITMM7DKzD": "Tomasz (ospaly - zakazany)",
    "zNsotODqUhvbJ5wMG7Ei": "Charles (zakazany)",
    "FF59babHL8N8gfTgtBMT": "Jodi (zakazany)",
}


def load_martyna_env():
    env_p = Path.home() / ".martyna_env"
    if env_p.exists():
        for line in env_p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("export ") and "=" in line:
                k, v = line[7:].split("=", 1)
                if k not in os.environ and k != "PATH":
                    parts = shlex.split(v)
                    os.environ[k] = parts[0] if parts else v.strip("\"'")


def split_long_text_into_blocks(text: str, max_words: int = 125) -> list[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    if len(text.split()) <= 180:
        return [text.strip()]
    blocks, cur, cur_w = [], [], 0
    for s in sentences:
        w = len(s.split())
        if cur and cur_w + w > max_words:
            blocks.append(" ".join(cur))
            cur, cur_w = [s], w
        else:
            cur.append(s)
            cur_w += w
    if cur:
        blocks.append(" ".join(cur))
    return blocks


def trim_deep_silence_center(in_wav: Path, out_wav: Path):
    """Wycina wylacznie srodek glebokiej ciszy -60 dB >= 0.70s, zostawiajac min. 0.40s oddechu."""
    import wave
    import numpy as np

    with wave.open(str(in_wav), "rb") as wf:
        sr = wf.getframerate()
        n_ch = wf.getnchannels()
        sampw = wf.getsampwidth()
        if sampw != 2:
            raise RuntimeError(f"Oczekiwano 16-bit PCM WAV (sampwidth=2), otrzymano sampwidth={sampw}")
        raw = wf.readframes(wf.getnframes())

    arr = np.frombuffer(raw, dtype=np.int16)
    mono = arr.reshape(-1, n_ch).mean(axis=1) if n_ch > 1 else arr.astype(np.float32)

    win = max(1, int(sr * 0.02))
    n_wins = len(mono) // win
    if n_wins < 10:
        out_wav.write_bytes(in_wav.read_bytes())
        return

    rms = np.sqrt(np.mean((mono[: n_wins * win].reshape(n_wins, win) / 32768.0) ** 2, axis=1) + 1e-12)
    thresh = 10.0 ** (-60.0 / 20.0)
    silent = rms < thresh

    keep_mask = np.ones(len(arr) // n_ch, dtype=bool)
    min_wins = int(0.70 / 0.02)
    buf_wins = int(0.20 / 0.02)

    i = 0
    while i < n_wins:
        if not silent[i]:
            i += 1
            continue
        j = i
        while j < n_wins and silent[j]:
            j += 1
        if (j - i) >= min_wins:
            cut_s = (i + buf_wins) * win
            cut_e = (j - buf_wins) * win
            if cut_e > cut_s:
                keep_mask[cut_s:cut_e] = False
        i = j

    speech_idx = np.where(~silent)[0]
    if len(speech_idx) > 0:
        lead = max(0, (speech_idx[0] - 2) * win)
        tail = min(len(keep_mask), (speech_idx[-1] + 5) * win)
        keep_mask[:lead] = False
        keep_mask[tail:] = False

    kept = arr.reshape(-1, n_ch)[keep_mask].reshape(-1) if n_ch > 1 else arr[keep_mask]
    with wave.open(str(out_wav), "wb") as wf_out:
        wf_out.setnchannels(n_ch)
        wf_out.setsampwidth(sampw)
        wf_out.setframerate(sr)
        wf_out.writeframes(kept.tobytes())


def fetch_tts_with_retry(api_key: str, voice_id: str, body: dict) -> bytes:
    import requests

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128"
    headers = {"xi-api-key": api_key, "Content-Type": "application/json"}
    delays = [2.0, 5.0, 10.0]
    last_err = ""
    for attempt in range(len(delays) + 1):
        try:
            r = requests.post(url, headers=headers, json=body, timeout=90)
            if r.status_code == 400 and body.get("model_id") == "eleven_v4" and "eleven_v4" in r.text:
                body = dict(body, model_id="eleven_multilingual_v2")
                r = requests.post(url, headers=headers, json=body, timeout=90)
            if r.status_code == 200 and len(r.content) > 500:
                return r.content
            last_err = f"HTTP {r.status_code}: {r.text[:250]}"
            if r.status_code not in (429, 500, 502, 503, 504):
                break
        except Exception as exc:
            last_err = str(exc)
        if attempt < len(delays):
            time.sleep(delays[attempt])
    raise SystemExit(f"Blad ElevenLabs po ponowieniach: {last_err}")


def main():
    load_martyna_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--text-file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--lang", choices=["pl", "cz", "en"], default="pl")
    ap.add_argument("--voice-id", default="ATDYKq0ifCwKb9Q3kY4J")
    ap.add_argument("--tempo", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=23)
    args = ap.parse_args()

    if args.voice_id in BANNED_VOICES:
        raise SystemExit(f"BLOKADA: Glos {args.voice_id} jest zakazany ({BANNED_VOICES[args.voice_id]})!")

    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("Brak ELEVENLABS_API_KEY! Odpal najpierw: bash tools/setup_martyna_mac.sh")

    raw_text = Path(args.text_file).read_text(encoding="utf-8").strip().replace("\u2014", "-").replace("\u2013", "-")
    if re.search(r"\[(rushed|fast)\]", raw_text, re.IGNORECASE):
        raise SystemExit("BLOKADA: Zakaz uzywania tagow [rushed] i [fast] w skrypcie!")

    tempo = args.tempo if args.tempo > 0 else (1.16 if args.lang in ("pl", "cz") else 1.07)
    if tempo < 1.00 or tempo > 1.18:
        raise SystemExit(f"BLOKADA: Niedozwolone tempo={tempo} (dozwolone 1.00..1.18, tylko 1x!).")

    out_p = Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    cache_dir = out_p.parent / "_vo_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    blocks = split_long_text_into_blocks(raw_text)
    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        norm_wavs = []
        for idx, blk in enumerate(blocks):
            prev_txt = blocks[idx - 1][-180:] if idx > 0 else ""
            next_txt = blocks[idx + 1][:180] if idx + 1 < len(blocks) else ""
            ckey = hashlib.sha1(f"{args.voice_id}|{args.seed}|{blk}|{prev_txt}|{next_txt}".encode("utf-8")).hexdigest()[:16]
            cached_mp3 = cache_dir / f"blk_{ckey}.mp3"

            if cached_mp3.exists() and cached_mp3.stat().st_size > 500:
                mp3_bytes = cached_mp3.read_bytes()
            else:
                body = {
                    "text": blk,
                    "model_id": "eleven_v4",
                    "seed": args.seed,
                    "voice_settings": {"stability": 0.55, "similarity_boost": 0.75},
                }
                if prev_txt:
                    body["previous_text"] = prev_txt
                if next_txt:
                    body["next_text"] = next_txt
                mp3_bytes = fetch_tts_with_retry(api_key, args.voice_id, body)
                cached_mp3.write_bytes(mp3_bytes)

            mp3_p = td_p / f"blk_{idx}.mp3"
            raw_w = td_p / f"blk_{idx}_raw.wav"
            cln_w = td_p / f"blk_{idx}_cln.wav"
            nrm_w = td_p / f"blk_{idx}_nrm.wav"
            mp3_p.write_bytes(mp3_bytes)
            subprocess.check_call(
                ["ffmpeg", "-y", "-v", "error", "-i", str(mp3_p), "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(raw_w)]
            )
            trim_deep_silence_center(raw_w, cln_w)
            subprocess.check_call(
                ["ffmpeg", "-y", "-v", "error", "-i", str(cln_w), "-af", "loudnorm=I=-16:TP=-1.5:LRA=9", "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(nrm_w)]
            )
            norm_wavs.append(nrm_w)

        if len(norm_wavs) == 1:
            joined_w = norm_wavs[0]
        else:
            sil_w = td_p / "breath_040.wav"
            subprocess.check_call(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "0.40", "-c:a", "pcm_s16le", str(sil_w)]
            )
            lst = td_p / "concat.txt"
            lines = []
            for i, nw in enumerate(norm_wavs):
                lines.append(f"file '{nw}'")
                if i + 1 < len(norm_wavs):
                    lines.append(f"file '{sil_w}'")
            lst.write_text("\n".join(lines) + "\n", encoding="utf-8")
            joined_w = td_p / "joined.wav"
            subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined_w)])

        subprocess.check_call(
            ["ffmpeg", "-y", "-v", "error", "-i", str(joined_w), "-af", f"atempo={tempo:.4f}", "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(out_p)]
        )

    dur = float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(out_p)],
            text=True,
        ).strip()
    )
    words = len(raw_text.split())
    wpm = words / max(0.01, dur / 60.0)
    lo, hi = (130, 180) if args.lang in ("pl", "cz") else (165, 200)
    status = "OK" if lo <= wpm <= hi else f"UWAGA poza oknem {lo}-{hi} WPM (dobierz inne --seed lub --tempo)"
    print(f"[VO GOTOWE] {out_p} | {dur:.2f}s | {words} slow | {wpm:.1f} WPM -> {status}")


if __name__ == "__main__":
    main()
