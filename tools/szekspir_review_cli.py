#!/usr/bin/env python3
"""Klient CLI dla Szekspir Studio 50/50 (`https://szekspir.vercel.app/review`) - wspolny dla Jakuba i Martyny.

Komendy:
1. `szekspir_review_cli.py configure --url https://szekspir.vercel.app --token szk_cli_...`
2. `szekspir_review_cli.py pull [<folder_paczki>] [--slug <slug>]`
   - Pobiera przed montazem Wieczysty Kanon Zasad AI + aktywne pinezki i zatwierdzenia dla paczki (< 5 KB),
     zapisuje `.szekspir_pull_receipt.json`, `UWAGI_JAKUBA_DO_TEJ_PACZKI.md`, `review_decisions.json` i `surgical_edit_scope_<KOD>.json`.
3. `szekspir_review_cli.py push <folder_paczki> [--slug <slug>] [--brand <marka>] [--market pl|uk|cz]`
   - Po udanym `post_worker_gate.py` wysyla nowe/zmienione MP4 + stykowki + KNOTS + timeline ujec do Szekspir Studio 50/50
     (z cache SHA-256, wiec poprawka 1 filmu leci w 2 s) i zwraca gotowy link `/review/<slug>`.
4. `szekspir_review_cli.py seed-5-batches`
   - Jednym poleceniem laduje 5 aktywnych paczek z Biurka Jakuba wraz z odzyskanymi 52 uwagami z Chrome prosto do Studio 50/50.
"""
from __future__ import annotations

import argparse
import base64
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_FFMPEG_SINGLE_LOCK = threading.Lock()
_FFMPEG_OS_LOCK_PATH = Path("/tmp/szekspir_single_ffmpeg.lock")
_CLOUD_PROXY_DIR = Path("/tmp/szekspir_cloud_proxies")

CONFIG_FILE = Path.home() / ".config/szekspir_review/config.json"
BATCH_REGISTRY_FILE = Path.home() / ".config/szekspir_review/batch_registry.json"
PUSHED_SHAS_FILE = Path.home() / ".config/szekspir_review/pushed_shas.json"
QA_ATTEMPTS_FILE = Path.home() / ".config/szekspir_review/visual_qa_attempts.json"
DEFAULT_API_BASE = "https://szekspir.vercel.app"

KNOWN_DESKTOP_BATCHES: List[Tuple[str, str, str, str, str]] = [
    ("bennett-uk-uromend-231-240", "Bennett UK Uromend: 10 Ripow (VID-00231..240)", "Bennett & Seed UK", "uk", "/Users/jakubcabanowski/Desktop/01 - Sklepy i Marki/02 - Bennett & Seed UK/01 - Wideo i Montaż/BENNETT_UK_10_WIDEO_UROMEND_PROSTATE_V107"),
    ("bennett-uk-elivora-226-228", "Bennett UK Elivora: 3 Ripy (VID-00226..228)", "Bennett & Seed UK", "uk", "/Users/jakubcabanowski/Desktop/01 - Sklepy i Marki/02 - Bennett & Seed UK/01 - Wideo i Montaż/BENNETT_UK_3_RIPY_WIDEO_ELIVORA_PROSTATE_V107"),
    ("bennett-uk-prostate-v7-221-225", "Bennett UK Prostate V7: 5 Ripow (VID-00221..225)", "Bennett & Seed UK", "uk", "/Users/jakubcabanowski/Desktop/01 - Sklepy i Marki/02 - Bennett & Seed UK/01 - Wideo i Montaż/BENNETT_UK_5_NOWYCH_WIDEO_PROSTATE_V7"),
    ("orthomax-stealthlift-b2-sl07-16", "Orthomax StealthLift PL Batch 2 (SL-07..16)", "Orthomax PL", "pl", "/Users/jakubcabanowski/Desktop/01 - Sklepy i Marki/01 - Orthomax/01 - Wideo i Kreacje/ORTHOMAX_STEALTHLIFT_BATCH2_SL07_SL16"),
    ("orthomax-stepmax-pl-sm01-09", "Orthomax Stepmax PL Batch 1 (SM-01..09)", "Orthomax PL", "pl", "/Users/jakubcabanowski/Desktop/01 - Sklepy i Marki/01 - Orthomax/01 - Wideo i Kreacje/ORTHOMAX_STEPMAX_PL_10_WIDEO"),
    ("orthomax-cloudsole-pl-om301-306", "Orthomax Stepmax CloudSole PL (OM-301..306)", "Orthomax PL", "pl", "/Users/jakubcabanowski/Desktop/01 - Sklepy i Marki/01 - Orthomax/01 - Wideo i Kreacje/ORTHOMAX_CLOUDSOLE_PL_6_WIDEO"),
    ("orthomax-tiktok-short-paczka2", "Orthomax Stepmax TikTok Short Paczka 2 (3 filmy)", "Orthomax PL", "pl", "/Users/jakubcabanowski/Desktop/01 - Sklepy i Marki/01 - Orthomax/01 - Wideo i Kreacje/TIKTOK_PACZKA2_SHORT_GOTOWE"),
    ("ortovera-wkladki-b2-ov011-18", "Ortovera Max Wkladki Batch 2 (OV-011..18)", "Ortovera PL", "pl", "/Users/jakubcabanowski/Desktop/01 - Sklepy i Marki/08 - Ortovera/ORTHOFLEXX_BATCH2_DO_LAUNCHA_29_11"),
    ("ortovera-wkladki-b1-ov001-10", "Ortovera Max Wkladki Batch 1 (OV-001..10)", "Ortovera PL", "pl", "/Users/jakubcabanowski/Desktop/01 - Sklepy i Marki/08 - Ortovera/GOTOWE_RIPY_1_1_ORTOVERA_28_11"),
    ("ortovera-flexlock-b2-fl12-15", "Ortovera KneeFlex / FlexLock Batch 2 (FL-12..15)", "Ortovera PL", "pl", "/Users/jakubcabanowski/Desktop/01 - Sklepy i Marki/08 - Ortovera/ORTOVERA_FLEXLOCK_BATCH2_4_WIDEO"),
    ("ortovera-flexlock-b1-fl01-11", "Ortovera KneeFlex / FlexLock Batch 1 (FL-01..11)", "Ortovera PL", "pl", "/Users/jakubcabanowski/Desktop/01 - Sklepy i Marki/08 - Ortovera/ORTOVERA_FLEXLOCK_WIDEO"),
    ("titano-cz-wideo-1080p-tcz00-40", "Titano CZ Wideo 1080p (TCZ-V00..40)", "Titano / Ortochuze CZ", "cz", "/Users/jakubcabanowski/Desktop/01 - Sklepy i Marki/03 - Titano CZ/TITANO_CZ_WIDEO_1080P_UPSCALED"),
]
SKIP_DIR_TOKENS = (
    "00_oryginal",
    "00_orig",
    "00_swipe",
    "00_referencje",
    "02_produkcja",
    "02_czyste",
    "02_bez_napisow",
    "_archiwum",
    "archiwum",
    "_odrzucone",
    "_rejected",
    "_flow",
    "_work",
    "_wip",
    "_audio_src",
    "_banned_quarantine",
    "clean",
    "qa_sheets",
)
AD_CODE_RX = re.compile(r"^(?:VID-\d+|SM-\d+|SL-\d+|OM-\d+|OV-\d+|FL-\d+|TCZ-V\d+|0\d_ORTHOMAX_[A-Z0-9_]+|MS_[A-Z0-9_]+|BS-\d+|FEL-\d+|SAR-\d+)$", re.IGNORECASE)


def _clean(s: str) -> str:
    return str(s or "").replace("\u2014", "-").replace("\u2013", "-")


def load_config() -> Dict[str, str]:
    cfg: Dict[str, str] = {}
    if CONFIG_FILE.is_file():
        try:
            cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    url = (os.environ.get("SZEKSPIR_URL") or cfg.get("api_base") or DEFAULT_API_BASE).rstrip("/")
    tok = (os.environ.get("SZEKSPIR_CLI_TOKEN") or cfg.get("token") or "").strip()
    return {"api_base": url, "token": tok}


def save_config(url: str, token: str) -> None:
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = {"api_base": url.rstrip("/"), "token": token.strip(), "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    CONFIG_FILE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.chmod(CONFIG_FILE, 0o600)


def slugify(text: str) -> str:
    t = text.lower().strip()
    trans = str.maketrans("ąćęłńóśźż", "acelnoszz")
    t = t.translate(trans)
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:80] or "batch"


def infer_product_type(text_blob: str) -> str:
    s = text_blob.lower()
    if any(k in s for k in ("uromend", "elivora", "prostate", "bennett")):
        return "supplement"
    if any(k in s for k in ("stealthlift", "cloudlift")):
        return "lifter"
    if any(k in s for k in ("flexlock", "kneeflex")):
        return "knee_brace"
    if any(k in s for k in ("titano", "patelni")):
        return "kitchen"
    if any(k in s for k in ("stepmax", "ortovera", "orthoflexx", "cloudsole", "tiktok_paczka2")):
        return "insole"
    return "all"


def register_batch_identity(folder: Path, slug: str, title: str, brand: str, market: str, product_type: str = "") -> None:
    BATCH_REGISTRY_FILE.parent.mkdir(parents=True, exist_ok=True)
    reg: Dict[str, Any] = {}
    if BATCH_REGISTRY_FILE.is_file():
        try:
            reg = json.loads(BATCH_REGISTRY_FILE.read_text(encoding="utf-8"))
        except Exception:
            reg = {}
    rec = {
        "slug": slug,
        "title": title,
        "brand": brand,
        "market": market,
        "productType": product_type or infer_product_type(f"{slug} {brand} {title} {folder}"),
        "updatedAt": int(time.time()),
    }
    for key_p in {str(folder), str(folder.resolve())}:
        reg[key_p] = rec
    BATCH_REGISTRY_FILE.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def resolve_batch_identity(folder: Path, explicit_slug: str = "", explicit_brand: str = "", explicit_market: str = "", explicit_title: str = "") -> Dict[str, str]:
    brand_auto, market_auto = infer_brand_and_market(folder)
    resolved_folder = folder.resolve()
    found_rec: Dict[str, Any] = {}

    # 1. Local `.szekspir_batch.json` in folder or parent
    for anc in (folder, folder.parent, resolved_folder, resolved_folder.parent):
        bp = anc / ".szekspir_batch.json"
        if bp.is_file():
            try:
                found_rec = json.loads(bp.read_text(encoding="utf-8"))
                break
            except Exception:
                pass

    # 2. Central `~/.config/szekspir_review/batch_registry.json`
    if not found_rec and BATCH_REGISTRY_FILE.is_file():
        try:
            reg = json.loads(BATCH_REGISTRY_FILE.read_text(encoding="utf-8"))
            for cand in (str(folder), str(resolved_folder), str(folder.parent), str(resolved_folder.parent)):
                if cand in reg and isinstance(reg[cand], dict):
                    found_rec = reg[cand]
                    break
        except Exception:
            pass

    # 3. Built-in known 12 Desktop batches (handles symlink Desktop <-> iCloud Mobile Documents + subfolders like PRACA_A / 01_GOTOWE)
    if not found_rec:
        for k_slug, k_title, k_brand, k_mkt, k_path_s in KNOWN_DESKTOP_BATCHES:
            kp = Path(k_path_s)
            try:
                kp_res = kp.resolve()
            except Exception:
                kp_res = kp
            if resolved_folder == kp_res or str(resolved_folder).startswith(str(kp_res) + os.sep) or folder == kp or str(folder).startswith(str(kp) + os.sep):
                found_rec = {"slug": k_slug, "title": k_title, "brand": k_brand, "market": k_mkt}
                break

    slug = explicit_slug or str(found_rec.get("slug") or "") or slugify(folder.name)
    brand = explicit_brand or str(found_rec.get("brand") or "") or brand_auto
    market = (explicit_market or str(found_rec.get("market") or "") or market_auto).lower()
    title = _clean(explicit_title or str(found_rec.get("title") or "") or folder.name.replace("_", " "))
    prod_type = str(found_rec.get("productType") or "") or infer_product_type(f"{slug} {brand} {title} {folder}")
    return {"slug": slug, "brand": brand, "market": market, "title": title, "productType": prod_type}


def infer_brand_and_market(folder: Path) -> Tuple[str, str]:
    s = str(folder).lower()
    if "bennett" in s or "uromend" in s or "elivora" in s or "_uk" in s:
        return ("Bennett & Seed UK", "uk")
    if "titano" in s or "ortochuze" in s or "_cz" in s:
        return ("Titano / Ortochuze CZ", "cz")
    if "ortovera" in s or "flexlock" in s or "orthoflexx" in s:
        return ("Ortovera PL", "pl")
    if "feliora" in s:
        return ("Feliora PL", "pl")
    if "sardian" in s:
        return ("Sardian PL", "pl")
    return ("Orthomax PL", "pl")


def probe_duration_s(mp4: Path) -> float:
    for ffprobe in ("/opt/homebrew/bin/ffprobe", "/usr/local/bin/ffprobe", "ffprobe"):
        try:
            out = subprocess.check_output(
                [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(mp4)],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=8,
            ).strip()
            return round(float(out), 3)
        except Exception:
            continue
    return 0.0


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        while True:
            b = fh.read(1048576)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def api_post_json(api_base: str, token: str, endpoint: str, payload: Dict[str, Any], timeout: int = 45) -> Dict[str, Any]:
    url = f"{api_base.rstrip('/')}{endpoint}"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    last_exc: Optional[Exception] = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError:
            raise
        except Exception as exc:
            last_exc = exc
            time.sleep(1.2 * (attempt + 1))
    raise last_exc  # type: ignore[misc]


def _prepare_cloud_video_bytes(file_path: Path, digest: str) -> bytes:
    """For cloud streaming (`!is_localhost`), encodes > 12 MB master MP4s via Apple Silicon hardware `h264_videotoolbox`
    (strictly 1 ffmpeg at a time via `_FFMPEG_SINGLE_LOCK`!) into fast-start 720p ~2.2 Mbps streamable MP4s (~3-6 MB instead of 107 MB),
    leaving the Desktop master file 100% untouched."""
    sz = file_path.stat().st_size
    if sz <= 12 * 1024 * 1024 or file_path.suffix.lower() != ".mp4":
        return file_path.read_bytes()
    _CLOUD_PROXY_DIR.mkdir(parents=True, exist_ok=True)
    proxy_p = _CLOUD_PROXY_DIR / f"{digest[:24]}.mp4"
    if proxy_p.is_file() and proxy_p.stat().st_size > 10000:
        return proxy_p.read_bytes()
    with _FFMPEG_SINGLE_LOCK:
        _FFMPEG_OS_LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(_FFMPEG_OS_LOCK_PATH, "w", encoding="utf-8") as _os_lf:
            fcntl.flock(_os_lf.fileno(), fcntl.LOCK_EX)
            try:
                if proxy_p.is_file() and proxy_p.stat().st_size > 10000:
                    return proxy_p.read_bytes()
                tmp_p = _CLOUD_PROXY_DIR / f"{digest[:24]}.tmp.mp4"
                for ff in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "ffmpeg"):
                    try:
                        subprocess.run(
                            [
                                ff,
                                "-y",
                                "-i",
                                str(file_path),
                                "-vf",
                                "scale='min(720,iw)':-2",
                                "-c:v",
                                "h264_videotoolbox",
                                "-b:v",
                                "2100k",
                                "-maxrate",
                                "2800k",
                                "-bufsize",
                                "4200k",
                                "-pix_fmt",
                                "yuv420p",
                                "-c:a",
                                "aac",
                                "-b:a",
                                "128k",
                                "-movflags",
                                "+faststart",
                                str(tmp_p),
                            ],
                            check=True,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            timeout=90,
                        )
                        if tmp_p.is_file() and tmp_p.stat().st_size > 10000:
                            tmp_p.replace(proxy_p)
                            return proxy_p.read_bytes()
                    except Exception:
                        continue
            finally:
                try:
                    fcntl.flock(_os_lf.fileno(), fcntl.LOCK_UN)
                except Exception:
                    pass
    return file_path.read_bytes()


def _tus_upload_supabase(signed: Dict[str, Any], data: bytes, ctype: str) -> None:
    """Uploads `data` via TUS 1.0.0 Resumable Upload in 6 MB chunks (supports up to 2 GB on Supabase Storage)."""
    endpoint = str(signed["endpoint"])
    meta_pairs = {
        "bucketName": str(signed["bucket"]),
        "objectName": str(signed["path"]),
        "contentType": ctype,
        "cacheControl": "3600",
    }
    upload_meta = ",".join(f"{k} {base64.b64encode(v.encode('utf-8')).decode('ascii')}" for k, v in meta_pairs.items())
    create_headers = {
        "Tus-Resumable": "1.0.0",
        "Upload-Length": str(len(data)),
        "Upload-Metadata": upload_meta,
        "x-signature": str(signed["token"]),
        "apikey": str(signed["publishableKey"]),
    }
    req_create = urllib.request.Request(endpoint, data=b"", headers=create_headers, method="POST")
    with urllib.request.urlopen(req_create, timeout=30) as resp:
        loc = resp.headers.get("Location") or ""
    if not loc:
        raise RuntimeError("Brak naglowka Location z TUS create")
    upload_url = urllib.parse.urljoin(endpoint, loc)
    chunk_sz = 6 * 1024 * 1024
    offset = 0
    while offset < len(data):
        chunk = data[offset : offset + chunk_sz]
        patch_headers = {
            "Tus-Resumable": "1.0.0",
            "Upload-Offset": str(offset),
            "Content-Type": "application/offset+octet-stream",
            "Content-Length": str(len(chunk)),
            "x-signature": str(signed["token"]),
            "apikey": str(signed["publishableKey"]),
        }
        req_patch = urllib.request.Request(upload_url, data=chunk, headers=patch_headers, method="PATCH")
        with urllib.request.urlopen(req_patch, timeout=180) as resp:
            new_off = resp.headers.get("Upload-Offset")
            offset = int(new_off) if new_off is not None else (offset + len(chunk))


def upload_media_if_needed(
    api_base: str,
    token: str,
    file_path: Path,
    kind: str,
    cache: Dict[str, str],
    prefer_local_stream: bool = False,
    force_master: bool = False,
) -> str:
    is_localhost = "127.0.0.1" in api_base or "localhost" in api_base
    if prefer_local_stream and is_localhost:
        return f"/api/video-review/local-media?path={urllib.parse.quote(str(file_path.resolve()))}&v={int(file_path.stat().st_mtime)}"

    digest = sha256_file(file_path)
    tier = "master1080" if force_master else "preview"
    cache_key = f"{api_base}::{kind}::{tier}::{digest}"
    if not force_master and f"{api_base}::{kind}::{digest}" in cache and cache[f"{api_base}::{kind}::{digest}"]:
        return cache[f"{api_base}::{kind}::{digest}"]
    if cache_key in cache and cache[cache_key]:
        return cache[cache_key]

    ext = file_path.suffix.lower().lstrip(".") or ("mp4" if kind == "video" else "jpg")
    ctype = "video/mp4" if ext in ("mp4", "mov") else ("image/png" if ext == "png" else "image/webp" if ext == "webp" else "image/jpeg")

    # Cloud direct signed upload (checks `alreadyExists` BEFORE encoding, then uses fast hardware proxy or 1080p master via TUS!)
    if not is_localhost:
        cloud_path = f"sources/{digest[:20]}m1080/source.{ext}" if force_master else f"sources/{digest[:24]}/source.{ext}"
        pre_check = api_post_json(
            api_base,
            token,
            "/api/video-review/cli",
            {"action": "sign_upload", "path": cloud_path, "size": max(1, min(file_path.stat().st_size, 50_000_000)), "contentType": ctype},
            timeout=30,
        )
        if pre_check.get("alreadyExists") and pre_check.get("url"):
            cache[cache_key] = str(pre_check["url"])
            return cache[cache_key]

        data = (
            file_path.read_bytes()
            if (force_master or kind != "video")
            else _prepare_cloud_video_bytes(file_path, digest)
        )
        signed = api_post_json(
            api_base,
            token,
            "/api/video-review/cli",
            {"action": "sign_upload", "path": cloud_path, "size": len(data), "contentType": ctype},
            timeout=30,
        )
        if signed.get("alreadyExists") and signed.get("url"):
            cache[cache_key] = str(signed["url"])
            return cache[cache_key]
        if signed.get("endpoint") and signed.get("token") and signed.get("publishableKey") and (force_master or len(data) > 40 * 1024 * 1024):
            _tus_upload_supabase(signed, data, ctype)
            cache[cache_key] = str(signed["url"])
            return cache[cache_key]
        if signed.get("signedUrl") and signed.get("url"):
            try:
                put_req = urllib.request.Request(
                    str(signed["signedUrl"]),
                    data=data,
                    headers={"Content-Type": ctype, "Content-Length": str(len(data))},
                    method="PUT",
                )
                with urllib.request.urlopen(put_req, timeout=240) as _:
                    pass
                cache[cache_key] = str(signed["url"])
                return cache[cache_key]
            except (urllib.error.HTTPError, urllib.error.URLError, BrokenPipeError, TimeoutError) as he:
                if isinstance(he, urllib.error.HTTPError) and he.code == 409:
                    cache[cache_key] = str(signed["url"])
                    return cache[cache_key]
                if signed.get("endpoint") and signed.get("token"):
                    _tus_upload_supabase(signed, data, ctype)
                    cache[cache_key] = str(signed["url"])
                    return cache[cache_key]
                time.sleep(2.0)
                put_req2 = urllib.request.Request(
                    str(signed["signedUrl"]),
                    data=data,
                    headers={"Content-Type": ctype, "Content-Length": str(len(data))},
                    method="PUT",
                )
                with urllib.request.urlopen(put_req2, timeout=240) as _:
                    pass
                cache[cache_key] = str(signed["url"])
                return cache[cache_key]

    data = file_path.read_bytes()
    url = f"{api_base.rstrip('/')}/api/video-review/cli-upload?kind={kind}&ext={ext}&sha256={digest}&filename={urllib.parse.quote(file_path.name)}"
    headers = {
        "Content-Type": ctype,
        "Content-Length": str(len(data)),
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=240) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            if res.get("url"):
                cache[cache_key] = str(res["url"])
                return cache[cache_key]
    except Exception:
        if is_localhost:
            return f"/api/video-review/local-media?path={urllib.parse.quote(str(file_path.resolve()))}&v={int(file_path.stat().st_mtime)}"
        raise
    raise RuntimeError(f"Brak URL po uploadzie {file_path}")


def _parse_html_knots_and_copy(folder: Path) -> Tuple[Dict[str, List[List[float]]], Dict[str, Dict[str, str]], Dict[str, str]]:
    """Extracts KNOTS, ad copy, and paired original paths from existing `index.html` if present."""
    knots_by_code: Dict[str, List[List[float]]] = {}
    copy_by_code: Dict[str, Dict[str, str]] = {}
    orig_by_code: Dict[str, str] = {}
    html_candidates = [folder / "index.html"] + sorted(folder.glob("01_GOTOWE*/index.html"))
    hp = next((p for p in html_candidates if p.is_file()), None)
    if not hp:
        return knots_by_code, copy_by_code, orig_by_code

    raw = hp.read_text(encoding="utf-8", errors="replace")
    # Map pair index -> code + orig src
    idx_to_code: Dict[str, str] = {}
    for sec in re.split(r"(?=<(?:section|div)\b[^>]*class=[\"'][^\"']*card\b)", raw, flags=re.IGNORECASE)[1:]:
        vids = re.findall(r"<(?:video|source)[^>]*\bsrc=[\"']([^\"']+)[\"']", sec, re.IGNORECASE)
        if not vids:
            continue
        rip_src = vids[1].split("?")[0] if len(vids) >= 2 else vids[0].split("?")[0]
        code = Path(urllib.parse.unquote(rip_src)).stem
        dk_m = re.search(r"data-knots=[\"'](\[[\s\S]*?\])[\"']", sec, re.IGNORECASE)
        if dk_m:
            try:
                dk_parsed = json.loads(dk_m.group(1))
                if isinstance(dk_parsed, list) and dk_parsed:
                    knots_by_code[code] = dk_parsed
            except Exception:
                pass
        idx_m = re.search(r"syncPlay\(\s*['\"]?(\w+)['\"]?\s*\)", sec)
        if idx_m:
            idx_to_code[idx_m.group(1)] = code
        if len(vids) >= 2:
            orig_rel = urllib.parse.unquote(vids[0].split("?")[0])
            cand_o = (hp.parent / orig_rel).resolve()
            if cand_o.is_file():
                orig_by_code[code] = str(cand_o)
        cm = re.search(r"<div[^>]*class=[\"'][^\"']*copy[^\"']*[\"'][^>]*>([\s\S]*?)</div>", sec, re.IGNORECASE)
        if cm:
            clean_cp = re.sub(r"<br\s*/?>", "\n", cm.group(1), flags=re.IGNORECASE)
            clean_cp = re.sub(r"<[^>]+>", "", clean_cp).strip()
            copy_by_code[code] = {"primaryText": _clean(clean_cp)}

    for km in re.finditer(r"KNOTS\[\s*['\"]?(\w+)['\"]?\s*\]\s*=\s*(\[\s*\[[\s\S]*?\]\s*\])\s*;", raw):
        k_idx, k_json = km.group(1), km.group(2)
        c = idx_to_code.get(k_idx)
        if c:
            try:
                parsed = json.loads(k_json)
                if isinstance(parsed, list):
                    knots_by_code[c] = parsed
            except Exception:
                pass
    return knots_by_code, copy_by_code, orig_by_code


def _extract_timeline_for_code(folder: Path, code: str, dur_rip: float) -> Dict[str, Any]:
    shots: List[Dict[str, Any]] = []
    pills: List[Dict[str, Any]] = []
    vo_segs: List[Dict[str, Any]] = []

    # Check timeline_<CODE>.json, rip_map_<CODE>.json, shot_plan_<CODE>.json, or plans/<CODE>.json
    for cand in (
        list(folder.glob(f"**/timeline_{code}.json"))
        + list(folder.glob(f"**/rip_map_{code}.json"))
        + list(folder.glob(f"**/shot_plan_{code}.json"))
        + list(folder.glob(f"**/plans/{code}.json"))
    ):
        try:
            d = json.loads(cand.read_text(encoding="utf-8"))
            raw_shots = d.get("shots") or d.get("segments") or d.get("segs") or []
            for idx, sh in enumerate(raw_shots):
                if isinstance(sh, dict):
                    s0 = float(sh.get("start_s") or sh.get("t0") or sh.get("dst0") or (sh.get("p0", 0) / 30.0))
                    s1 = float(sh.get("end_s") or sh.get("t1") or sh.get("dst1") or (sh.get("p1", 0) / 30.0))
                    if s1 > s0:
                        shots.append({"index": idx + 1, "startS": round(s0, 2), "endS": round(s1, 2), "label": _clean(str(sh.get("src") or sh.get("label") or f"Ujecie {idx+1}"))[:60]})
            if not pills and isinstance(d.get("cards") or d.get("pills"), list):
                for idx, p in enumerate(d.get("cards") or d.get("pills") or []):
                    if isinstance(p, dict):
                        t0 = float(p.get("t0") if "t0" in p else p.get("start", 0))
                        t1 = float(p.get("t1") if "t1" in p else p.get("end", 0))
                        if t1 > t0:
                            pills.append({"index": idx + 1, "startS": round(t0, 2), "endS": round(t1, 2), "text": _clean(str(p.get("text") or " ".join(p.get("lines") or [])))[:90]})
            if not vo_segs and isinstance(d.get("sents") or d.get("sentences"), list):
                for s_item in (d.get("sents") or d.get("sentences") or []):
                    if isinstance(s_item, dict):
                        st0 = float(s_item.get("t0") if "t0" in s_item else s_item.get("start", 0))
                        st1 = float(s_item.get("t1") if "t1" in s_item else s_item.get("end", 0))
                        if st1 > st0:
                            vo_segs.append({"startS": round(st0, 2), "endS": round(st1, 2), "text": _clean(str(s_item.get("text") or ""))[:110]})
            if shots:
                break
        except Exception:
            pass

    for cap_cand in list(folder.glob(f"**/*captions*{code}*.json")) + list(folder.glob(f"**/{code}_info.json")):
        try:
            cd = json.loads(cap_cand.read_text(encoding="utf-8"))
            plist = cd if isinstance(cd, list) else (cd.get("pills") or cd.get("captions") or [])
            for idx, p in enumerate(plist):
                if isinstance(p, dict) and ("start" in p or "t0" in p):
                    t0 = float(p.get("start") if "start" in p else p.get("t0", 0))
                    t1 = float(p.get("end") if "end" in p else p.get("t1", 0))
                    if t1 > t0:
                        pills.append({"index": idx + 1, "startS": round(t0, 2), "endS": round(t1, 2), "text": _clean(str(p.get("text") or ""))[:90]})
            if pills:
                break
        except Exception:
            pass

    # Never fabricate a 3.0s grid when real shot boundaries JSON is missing: leave `shots` empty
    # so `surgical_edit_scope` computes real camera scene cuts via `ffmpeg scdet` around flagged timestamps!
    return {"shots": shots, "pills": pills, "voSegments": vo_segs}


def _detect_real_shot_window_around(mp4_path: Optional[Path], t0_s: float, t1_s: Optional[float]) -> Tuple[float, float]:
    """Detects exact camera cut boundaries around `[t0_s, t1_s]` using `ffmpeg scdet` on a 14s window (< 0.25s)."""
    end_ref = float(t1_s) if (t1_s is not None and float(t1_s) > t0_s) else t0_s
    win_start = max(0.0, t0_s - 6.0)
    win_dur = max(8.0, (end_ref - win_start) + 6.0)
    if mp4_path and mp4_path.is_file():
        for ff in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "ffmpeg"):
            try:
                proc = subprocess.run(
                    [ff, "-hide_banner", "-ss", f"{win_start:.3f}", "-t", f"{win_dur:.3f}", "-i", str(mp4_path), "-vf", "scdet=t=11", "-an", "-f", "null", "-"],
                    capture_output=True,
                    text=True,
                    timeout=8,
                )
                cuts = sorted(
                    win_start + float(m.group(1))
                    for m in re.finditer(r"lavfi\.scd\.time:\s*([0-9]+(?:\.[0-9]+)?)", (proc.stderr or "") + "\n" + (proc.stdout or ""))
                )
                if cuts:
                    before = [c for c in cuts if c <= t0_s + 0.08]
                    after = [c for c in cuts if c >= end_ref + 0.15]
                    s0 = before[-1] if before else win_start
                    s1 = after[0] if after else (end_ref + 2.5)
                    if s1 - s0 >= 0.4:
                        return (round(s0, 2), round(s1, 2))
            except Exception:
                continue
    return (round(max(0.0, t0_s - 1.5), 2), round(max(t0_s + 0.8, end_ref + 2.0), 2))


def discover_batch_items(folder: Path) -> List[Dict[str, Any]]:
    knots_map, copy_map, html_orig_map = _parse_html_knots_and_copy(folder)
    found_mp4s: Dict[str, Path] = {}
    for p in sorted(folder.rglob("*.mp4")):
        rel_parts = [x.lower() for x in p.relative_to(folder).parts[:-1]]
        if any(any(tok in part for tok in SKIP_DIR_TOKENS) for part in rel_parts):
            continue
        stem = p.stem
        if stem.lower().endswith("_orig") or "clean" in stem.lower():
            continue
        if AD_CODE_RX.match(stem):
            if stem not in found_mp4s or p.stat().st_mtime > found_mp4s[stem].stat().st_mtime:
                found_mp4s[stem] = p

    items = []
    for code, rip_p in sorted(found_mp4s.items()):
        orig_p: Optional[Path] = None
        if code in html_orig_map and Path(html_orig_map[code]).is_file():
            orig_p = Path(html_orig_map[code])
        if not orig_p:
            for cand_o in (
                folder / "00_ORYGINALY_SWIPE" / f"{code}_orig.mp4",
                folder / "00_ORYGINALY" / f"{code}_orig.mp4",
                rip_p.parent / "00_ORYGINALY_SWIPE" / f"{code}_orig.mp4",
            ):
                if cand_o.is_file():
                    orig_p = cand_o
                    break
        if not orig_p:
            # Check rip_map_<CODE>.json
            for rm in folder.glob(f"**/rip_map_{code}.json"):
                try:
                    ro = json.loads(rm.read_text(encoding="utf-8")).get("original")
                    if ro and Path(ro).is_file():
                        orig_p = Path(ro)
                        break
                except Exception:
                    pass

        qa_p = next((q for q in [rip_p.with_name(f"{code}_ALL_SHOTS_QA.jpg"), folder / "QA_SHEETS" / f"{code}_ALL_SHOTS_QA.jpg"] if q.is_file()), None)
        dur_rip = probe_duration_s(rip_p)
        dur_orig = probe_duration_s(orig_p) if orig_p else dur_rip
        knots = knots_map.get(code) or [[0.0, 0.0], [max(0.1, dur_orig), max(0.1, dur_rip)]]
        timeline = _extract_timeline_for_code(folder, code, dur_rip)

        items.append(
            {
                "code": code,
                "rip_path": rip_p,
                "orig_path": orig_p,
                "qa_path": qa_p,
                "dur_rip_s": dur_rip,
                "dur_orig_s": dur_orig,
                "sha256": sha256_file(rip_p),
                "mtime": int(rip_p.stat().st_mtime),
                "knots": knots,
                "timeline": timeline,
                "ad_copy": copy_map.get(code, {}),
            }
        )
    return items


def _fetch_live_judge_rules(api_base: str, token: str, market: str, prod_type: str) -> List[str]:
    """Pobiera z Mozgu Zasad Szekspira najczesciej lamane zasady dla danego rynku i produktu."""
    try:
        res = api_post_json(api_base, token, "/api/video-review/cli", {"action": "canon_rules"}, timeout=8)
        rules = res.get("rules") or []
        mkt = (market or "all").lower()
        pt = (prod_type or "all").lower()
        filtered = [
            r
            for r in rules
            if isinstance(r, dict)
            and (r.get("market") in (None, "", "all", mkt))
            and (r.get("productType") in (None, "", "all", pt))
        ]
        filtered.sort(key=lambda r: (int(r.get("hitCount") or 0), 1 if r.get("severity") == "critical" else 0), reverse=True)
        out: List[str] = []
        for r in filtered[:8]:
            title = _clean(str(r.get("title") or r.get("id") or ""))
            bad = _clean(str(r.get("badExample") or r.get("text") or ""))[:140]
            hits = int(r.get("hitCount") or 0)
            out.append(f"{title}{' (x' + str(hits) + ')' if hits else ''}: ZLE = {bad}")
        return out
    except Exception:
        return []


def _record_failed_qa_attempt(key: str, sha: str) -> int:
    """Zlicza kolejne rozne próby (rozne SHA-256) tego samego kodu w ciagu 3 godzin."""
    QA_ATTEMPTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    data: Dict[str, Any] = {}
    if QA_ATTEMPTS_FILE.is_file():
        try:
            data = json.loads(QA_ATTEMPTS_FILE.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    now = time.time()
    rec = data.get(key) if isinstance(data.get(key), dict) else {"shas": [], "ts": now}
    if now - float(rec.get("ts") or 0) > 10800:
        rec = {"shas": [], "ts": now}
    shas = list(rec.get("shas") or [])
    if sha not in shas:
        shas.append(sha)
    rec["shas"] = shas[-5:]
    rec["ts"] = now
    data[key] = rec
    QA_ATTEMPTS_FILE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return len(rec["shas"])


def _clear_qa_attempts(key: str) -> None:
    if not QA_ATTEMPTS_FILE.is_file():
        return
    try:
        data = json.loads(QA_ATTEMPTS_FILE.read_text(encoding="utf-8"))
        if key in data:
            del data[key]
            QA_ATTEMPTS_FILE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass


def cmd_push(args: argparse.Namespace) -> int:
    cfg = load_config()
    api_base = (args.url or cfg["api_base"]).rstrip("/")
    token = (args.token or cfg["token"]).strip()
    folder = Path(args.folder).resolve()
    if not folder.is_dir():
        sys.stderr.write(f"[BLAD] Nie znaleziono folderu paczki: {folder}\n")
        return 1

    ident = resolve_batch_identity(folder, args.slug, args.brand, args.market, args.title)
    slug, brand, market, title, prod_type = ident["slug"], ident["brand"], ident["market"], ident["title"], ident["productType"]

    discovered = discover_batch_items(folder)
    if not discovered:
        sys.stderr.write(f"[BLAD] Brak gotowych filmow MP4 w {folder}\n")
        return 1

    explicit_codes = {c.strip().upper() for c in str(getattr(args, "codes", "") or "").split(",") if c.strip()}
    if explicit_codes:
        discovered = [it for it in discovered if it["code"].upper() in explicit_codes]
        if not discovered:
            sys.stderr.write(f"[BLAD] Nie znaleziono podanych kodow ({explicit_codes}) w {folder}\n")
            return 1

    cache_file = CONFIG_FILE.parent / "media_cache.json"
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    media_cache: Dict[str, str] = {}
    if cache_file.is_file():
        try:
            media_cache = json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            media_cache = {}

    pushed_shas: Dict[str, str] = {}
    if PUSHED_SHAS_FILE.is_file():
        try:
            pushed_shas = json.loads(PUSHED_SHAS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pushed_shas = {}

    # Sprawdz zatwierdzone kody (zablokowanych SHA-256 nigdy nie blokujemy ponownie)
    approved_shas: Dict[str, str] = {}
    for dec_cand in (folder / ".szekspir_cloud_decisions.json", folder / "review_decisions.json"):
        if dec_cand.is_file():
            try:
                dec_obj = json.loads(dec_cand.read_text(encoding="utf-8"))
                for c_k, d_v in (dec_obj.get("items") or {}).items():
                    if isinstance(d_v, dict) and d_v.get("status") == "approved" and d_v.get("approvedSha256"):
                        approved_shas.setdefault(c_k, str(d_v["approvedSha256"]))
            except Exception:
                pass

    # Atomowy snapshot do /tmp/szekspir_push_snap, zeby zaden równolegly proces nie podmienil MP4 w trakcie oceny Sedziow!
    snap_root = Path("/tmp/szekspir_push_snap") / f"{slug}_{os.getpid()}"
    snap_root.mkdir(parents=True, exist_ok=True)
    snap_paths: Dict[str, Path] = {}
    for it in discovered:
        sp = snap_root / f"{it['code']}_{it['sha256'][:16]}.mp4"
        shutil.copy2(it["rip_path"], sp)
        if sha256_file(sp) != it["sha256"]:
            shutil.rmtree(snap_root, ignore_errors=True)
            sys.stderr.write(f"[BLAD WYSCIGU PLIKU (EXIT 2)] Plik {it['rip_path']} zmienil sie w trakcie kopiowania! Zatrzymaj render i ponow push.\n")
            return 2
        snap_paths[it["code"]] = sp

    skip_vqa = bool(getattr(args, "skip_visual_qa", False))
    allow_qa_warn = bool(getattr(args, "allow_qa_warn", False))
    auto_fix_enabled = bool(getattr(args, "auto_fix", False)) or (
        not bool(getattr(args, "no_auto_fix", False))
        and not os.environ.get("CLAUDECODE")
        and not os.environ.get("AGY_WORKER_JOB_TAG")
    )
    visual_qa_by_code: Dict[str, Dict[str, Any]] = {}
    gate_cache_file = CONFIG_FILE.parent / "gate_pass_cache.json"
    gate_cache: Dict[str, float] = {}
    if gate_cache_file.is_file():
        try:
            gate_cache = json.loads(gate_cache_file.read_text(encoding="utf-8"))
        except Exception:
            gate_cache = {}

    def _verify_single_mp4_gate(code_k: str, mp4_snap: Path, sha_k: str) -> Optional[str]:
        """Sprawdza pojedynczy MP4 przez `post_worker_gate.py --check-only` (cache po SHA-256), o ile bramka istnieje lokalnie."""
        if sha_k in gate_cache:
            return None
        gate_py = Path("/Users/jakubcabanowski/Projects/video-worker/post_worker_gate.py")
        venv_py = Path("/Users/jakubcabanowski/.venvs/video-edit/bin/python")
        if not gate_py.is_file() or not venv_py.is_file():
            return None
        iso_dir = Path(tempfile.mkdtemp(prefix=f"szk_gate_{code_k}_"))
        try:
            shutil.copy2(mp4_snap, iso_dir / f"{code_k}.mp4")
            proc = subprocess.run(
                [str(venv_py), str(gate_py), "--check-only", str(iso_dir)],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if proc.returncode != 0:
                tail = _clean(((proc.stderr or "") + "\n" + (proc.stdout or ""))[-600:])
                return f"Bramka post_worker_gate.py odrzucila {code_k} (exit {proc.returncode}): {tail}"
            gate_cache[sha_k] = time.time()
            try:
                gate_cache_file.write_text(json.dumps(gate_cache, indent=2) + "\n", encoding="utf-8")
            except Exception:
                pass
            return None
        except Exception as ge:
            return f"Blad wykonania post_worker_gate.py dla {code_k}: {ge}"
        finally:
            shutil.rmtree(iso_dir, ignore_errors=True)

    try:
        if not skip_vqa:
            try:
                here_dir = str(Path(__file__).resolve().parent)
                if here_dir not in sys.path:
                    sys.path.insert(0, here_dir)
                import visual_qa_judge as vqa  # type: ignore
            except Exception as imp_err:
                sys.stderr.write(f"[BLAD KRYTYCZNY (EXIT 2)] Nie udalo sie zaladowac visual_qa_judge.py: {imp_err}\n")
                return 2

            to_judge = [
                it
                for it in discovered
                if bool(explicit_codes) or pushed_shas.get(f"{slug}:{it['code']}") != it["sha256"]
            ]
            live_rules = _fetch_live_judge_rules(api_base, token, market, prod_type) if to_judge else []
            blocked_failures: List[Tuple[str, Dict[str, Any]]] = []

            for it in to_judge:
                code = it["code"]
                sha = it["sha256"]
                if approved_shas.get(code) == sha:
                    visual_qa_by_code[code] = {
                        "status": "pass",
                        "checkedShots": len((it.get("timeline") or {}).get("shots") or []),
                        "summary": "Zatwierdzony przez Jakuba (zablokowany SHA-256).",
                        "issues": [],
                        "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    }
                    continue

                # 1. Twardy wymog przejscia post_worker_gate.py dla tego dokladnego SHA-256
                gate_err = _verify_single_mp4_gate(code, snap_paths[code], sha)
                if gate_err and not allow_qa_warn:
                    blocked_failures.append(
                        (
                            code,
                            {
                                "status": "fail",
                                "summary": "Zablokowano przez twarda bramke post_worker_gate.py",
                                "sheetPath": "(brak - zatrzymano na bramce matematycznej/OCR/audio)",
                                "workers": [{"id": "post_worker_gate", "label": "0. Bramka post_worker_gate.py", "status": "fail", "summary": gate_err[:220], "issueCount": 1}],
                                "issues": [{"timeS": 0.0, "worker": "Gate", "rule": "post_worker_gate.py", "problem": gate_err[:320]}],
                            },
                        )
                    )
                    continue

                # 2. Ocena przez 4 Niezaleznych Sedziow (+ do 2 rund automatycznej samonaprawy, jesli auto_fix_enabled)
                max_rounds = 3 if auto_fix_enabled else 1
                rep: Dict[str, Any] = {}
                for r_idx in range(max_rounds):
                    print(f"  [4 SEDZIOW OBRAZU 50/50] Sprawdzam {code} (runda {r_idx + 1}/{max_rounds}: 1.Rytm/Audio | 2.B-rolle | 3.Napisy/Plamy | 4.Styl/Kraj, $0.00 API)...", flush=True)
                    tl = it.get("timeline") or {}
                    rep = vqa.judge_video_50_50(
                        code=code,
                        rip_mp4=snap_paths[code],
                        orig_mp4=it["orig_path"],
                        market=market,
                        product_type=prod_type,
                        brand=brand,
                        knots=it.get("knots"),
                        shots=tl.get("shots"),
                        pills=tl.get("pills"),
                        vo_segments=tl.get("voSegments"),
                        extra_rules_lines=live_rules,
                        use_cache=(r_idx == 0),
                    )
                    if rep.get("status") != "fail" or not auto_fix_enabled or r_idx >= max_rounds - 1:
                        break
                    print(f"    -> [AUTO-NAPRAWA CHIRURGICZNA {r_idx + 1}/2] Odpalam osobnego Workera-Chirurga dla {code}...", flush=True)
                    fixed = vqa.run_surgical_autofix_worker(
                        folder=folder,
                        code=code,
                        rip_mp4=it["rip_path"],
                        orig_mp4=it["orig_path"],
                        qa_report=rep,
                        round_num=r_idx + 1,
                    )
                    if not fixed:
                        break
                    # Odswiez snapshot i metadane po udanej auto-naprawie
                    new_sha = sha256_file(it["rip_path"])
                    new_snap = snap_root / f"{code}_{new_sha[:16]}.mp4"
                    shutil.copy2(it["rip_path"], new_snap)
                    snap_paths[code] = new_snap
                    it["sha256"] = new_sha
                    it["mtime"] = int(it["rip_path"].stat().st_mtime)
                    it["dur_rip_s"] = probe_duration_s(new_snap)
                    it["timeline"] = _extract_timeline_for_code(folder, code, it["dur_rip_s"])
                    sha = new_sha
                    gate_err2 = _verify_single_mp4_gate(code, new_snap, new_sha)
                    if gate_err2:
                        rep = {
                            "status": "fail",
                            "summary": "Auto-naprawa zlamala bramke post_worker_gate.py",
                            "sheetPath": rep.get("sheetPath"),
                            "workers": [{"id": "post_worker_gate", "label": "0. Bramka post_worker_gate.py", "status": "fail", "summary": gate_err2[:220], "issueCount": 1}],
                            "issues": [{"timeS": 0.0, "worker": "Gate", "rule": "post_worker_gate.py", "problem": gate_err2[:320]}],
                        }
                        break

                sheet_p = Path(str(rep.get("sheetPath") or "")) if rep.get("sheetPath") else None
                workers_list = rep.get("workers") or []

                # FAIL-CLOSED: zarowno `fail`, jak i `unverified` (timeout sedziego) blokuja push (exit 2), chyba ze jawnie podano --allow-qa-warn!
                if rep.get("status") in ("fail", "unverified"):
                    if not allow_qa_warn:
                        blocked_failures.append((code, rep))
                        continue
                    sheet_url = upload_media_if_needed(api_base, token, sheet_p, "image", media_cache, prefer_local_stream=args.local_fast) if (sheet_p and sheet_p.is_file()) else ""
                    visual_qa_by_code[code] = {
                        "status": "warn",
                        "checkedShots": int(rep.get("checkedShots") or 0),
                        "summary": _clean(str(rep.get("summary") or "")),
                        "workers": workers_list,
                        "issues": rep.get("issues") or [],
                        "sheetUrl": sheet_url,
                        "checkedAt": str(rep.get("checkedAt") or ""),
                    }
                else:
                    _clear_qa_attempts(f"{slug}:{code}")
                    sheet_url = upload_media_if_needed(api_base, token, sheet_p, "image", media_cache, prefer_local_stream=args.local_fast) if (sheet_p and sheet_p.is_file()) else ""
                    visual_qa_by_code[code] = {
                        "status": "pass",
                        "checkedShots": int(rep.get("checkedShots") or 0),
                        "summary": _clean(str(rep.get("summary") or "")),
                        "workers": workers_list,
                        "issues": [],
                        "sheetUrl": sheet_url,
                        "checkedAt": str(rep.get("checkedAt") or ""),
                    }
                    print(f"    -> [PASS] {code}: {visual_qa_by_code[code]['summary']}", flush=True)

            if blocked_failures:
                cache_file.write_text(json.dumps(media_cache, indent=2) + "\n", encoding="utf-8")
                sys.stderr.write("\n====================================================================\n")
                sys.stderr.write("[BLOKADA 4 SEDZIOW OBRAZU 50/50 (EXIT 2) - POPRAW ZANIM WYSLESZ NA STRONE]\n")
                for b_code, b_rep in blocked_failures:
                    (folder / f"qa_autofix_{b_code}.json").write_text(json.dumps(b_rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    sys.stderr.write(f"\n* {b_code}: {b_rep.get('summary')}\n")
                    sys.stderr.write(f"  Arkusz 50/50: {b_rep.get('sheetPath')}\n")
                    for w_r in (b_rep.get("workers") or []):
                        sys.stderr.write(f"  [{str(w_r.get('status') or '').upper()}] {w_r.get('label')}: {w_r.get('summary')}\n")
                    for iss in (b_rep.get("issues") or []):
                        w_tag = f"[{iss.get('worker')}] " if iss.get("worker") else ""
                        sys.stderr.write(f"  - @{float(iss.get('timeS') or 0):.1f}s {w_tag}[{iss.get('rule')}]: {iss.get('problem')}\n")
                sys.stderr.write("\nPopraw powyzsze ujecia lokalnie (albo odpal z `--auto-fix`) i uruchom `push` ponownie.\n")
                sys.stderr.write("====================================================================\n")
                return 2

        # Sprawdz ponownie SHA-256 na dysku przed wysylka (ochrona przed podmiana pliku w trakcie oceny!)
        for it in discovered:
            live_sha = sha256_file(it["rip_path"])
            if live_sha != it["sha256"]:
                sys.stderr.write(f"[BLAD WYSCIGU PLIKU (EXIT 2)] Plik {it['rip_path']} zostal zmieniony przez inny proces w trakcie oceny Sedziow! Ponow push.\n")
                return 2

        is_localhost = "127.0.0.1" in api_base or "localhost" in api_base
        include_masters = bool(getattr(args, "include_masters", False))
        import concurrent.futures

        def _build_one(it: Dict[str, Any]) -> Dict[str, Any]:
            code = it["code"]
            rip_p: Path = it["rip_path"]
            snap_p: Path = snap_paths[code]
            is_proxy = (not is_localhost) and (not include_masters) and (snap_p.stat().st_size > 12 * 1024 * 1024)
            upload_src = rip_p if args.local_fast else snap_p
            rip_url = upload_media_if_needed(api_base, token, upload_src, "video", media_cache, prefer_local_stream=args.local_fast, force_master=include_masters)
            master_url = rip_url if (not is_proxy) else ""
            orig_url = (
                upload_media_if_needed(api_base, token, it["orig_path"], "video", media_cache, prefer_local_stream=args.local_fast)
                if it["orig_path"]
                else ""
            )
            qa_url = (
                upload_media_if_needed(api_base, token, it["qa_path"], "image", media_cache, prefer_local_stream=args.local_fast)
                if it["qa_path"]
                else ""
            )
            rec_out: Dict[str, Any] = {
                "code": code,
                "ripMediaUrl": rip_url,
                "masterMediaUrl": master_url,
                "isPreviewProxy": is_proxy,
                "origMediaUrl": orig_url,
                "qaSheetUrl": qa_url,
                "localRipPath": str(rip_p),
                "localOrigPath": str(it["orig_path"] or ""),
                "durRipS": it["dur_rip_s"],
                "durOrigS": it["dur_orig_s"],
                "sha256": it["sha256"],
                "mtime": it["mtime"],
                "knots": it["knots"],
                "timeline": it["timeline"],
                "adCopy": it["ad_copy"],
            }
            if code in visual_qa_by_code:
                rec_out["visualQa"] = visual_qa_by_code[code]
            return rec_out

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            payload_items = list(pool.map(_build_one, discovered))
    finally:
        shutil.rmtree(snap_root, ignore_errors=True)

    cache_file.write_text(json.dumps(media_cache, indent=2) + "\n", encoding="utf-8")
    res = api_post_json(
        api_base,
        token,
        "/api/video-review/cli",
        {
            "action": "push_batch",
            "slug": slug,
            "title": title,
            "brand": brand,
            "market": market,
            "productType": prod_type,
            "localFolderHint": str(folder),
            "items": payload_items,
        },
    )
    for it in discovered:
        pushed_shas[f"{slug}:{it['code']}"] = it["sha256"]
    PUSHED_SHAS_FILE.parent.mkdir(parents=True, exist_ok=True)
    PUSHED_SHAS_FILE.write_text(json.dumps(pushed_shas, indent=2) + "\n", encoding="utf-8")

    register_batch_identity(folder, slug, title, brand, market, prod_type)
    review_url = f"{api_base}/review/{slug}"
    print(f"[SZEKSPIR STUDIO 50/50 OK] Wgrano {len(payload_items)} filmow -> {review_url}")
    if res.get("workspaceId") and res.get("workspaceId") != "owner":
        print(f"Workspace: {res.get('workspaceId')}")
    return 0


def cmd_push_masters(args: argparse.Namespace) -> int:
    """Uploads native 1080x1920 master MP4s via TUS ONLY for approved codes (or explicit `--codes`) so Meta Uploader always gets 1080p!"""
    cfg = load_config()
    api_base = (args.url or cfg["api_base"]).rstrip("/")
    token = (args.token or cfg["token"]).strip()
    folder = Path(args.folder).resolve()
    if not folder.is_dir():
        sys.stderr.write(f"[BLAD] Nie znaleziono folderu paczki: {folder}\n")
        return 1

    ident = resolve_batch_identity(folder, args.slug)
    slug, market = ident["slug"], ident["market"]
    discovered = {it["code"]: it for it in discover_batch_items(folder)}
    if not discovered:
        sys.stderr.write(f"[BLAD] Brak plikow MP4 w {folder}\n")
        return 1

    wanted_codes: List[str] = [c.strip() for c in (args.codes or "").split(",") if c.strip()]
    if not wanted_codes:
        brief_res = api_post_json(api_base, token, "/api/video-review/cli", {"action": "agent_brief", "slug": slug, "market": market, "allowMissing": False})
        decisions = brief_res.get("decisions") or {}
        wanted_codes = [code for code, d in decisions.items() if isinstance(d, dict) and d.get("status") == "approved"]
        if not wanted_codes:
            print(f"[INFO] Brak zatwierdzonych filmow (status=approved) w paczce {slug}. Zatwierdz filmy na /review/{slug} lub podaj --codes.")
            return 0

    cache_file = CONFIG_FILE.parent / "media_cache.json"
    media_cache = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.is_file() else {}
    masters_payload: Dict[str, Dict[str, str]] = {}
    for code in wanted_codes:
        it = discovered.get(code)
        if not it:
            sys.stderr.write(f"[WARN] Pominieto {code}: nie znaleziono pliku MP4 w {folder}\n")
            continue
        print(f"  -> Wgrywam natywny master 1080p dla {code} ({it['rip_path'].stat().st_size // 1048576} MB)...", flush=True)
        m_url = upload_media_if_needed(api_base, token, it["rip_path"], "video", media_cache, force_master=True)
        masters_payload[code] = {"masterMediaUrl": m_url, "sha256": it["sha256"]}

    cache_file.write_text(json.dumps(media_cache, indent=2) + "\n", encoding="utf-8")
    if masters_payload:
        api_post_json(api_base, token, "/api/video-review/cli", {"action": "attach_masters", "slug": slug, "masters": masters_payload})
        print(f"[MASTER 1080P OK] Podpieto {len(masters_payload)} natywnych plikow 1080p do paczki {slug} (gotowe do Meta Uploadera PAUSED).")
    return 0


def cmd_pull(args: argparse.Namespace) -> int:
    cfg = load_config()
    api_base = (args.url or cfg["api_base"]).rstrip("/")
    token = (args.token or cfg["token"]).strip()
    folder = Path(args.folder or ".").resolve()
    ident = resolve_batch_identity(folder, args.slug, "", args.market, "")
    slug, market, prod_type = ident["slug"], ident["market"], ident["productType"]

    try:
        res = api_post_json(
            api_base,
            token,
            "/api/video-review/cli",
            {"action": "agent_brief", "slug": slug, "market": market, "productType": prod_type, "allowMissing": True},
            timeout=20,
        )
    except urllib.error.HTTPError as he:
        body_err = ""
        try:
            body_err = he.read().decode("utf-8", errors="replace")[:240]
        except Exception:
            pass
        if he.code in (401, 403):
            sys.stderr.write(
                f"[BLAD AUTORYZACJI {he.code} SZEKSPIR STUDIO 50/50] Klucz CLI jest brakujacy, nieprawidlowy lub uniewazniony! "
                f"Skonfiguruj swiezy klucz z /review: python3 {Path(__file__).name} configure --url {api_base} --token szk_cli_...\n"
            )
            return 2
        sys.stderr.write(f"[BLAD HTTP {he.code} PULL Z SZEKSPIRA ({slug})]: {body_err}\n")
        return 1
    except Exception as exc:
        # Genuine network offline fallback (never overwrites existing `review_decisions.json`!)
        local_book = Path("/Users/jakubcabanowski/Projects/video-worker/UWAGI_JAKUBA_Z_HTML_OBOWIAZKOWE.md")
        if local_book.is_file():
            txt = local_book.read_text(encoding="utf-8")[:5500]
            receipt = {"slug": slug, "revision": "local_fallback", "pulled_at": time.time(), "folder": str(folder)}
            if folder.is_dir():
                (folder / ".szekspir_pull_receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            print(f"[OFFLINE FALLBACK - {exc}]\n{txt}")
            return 0
        sys.stderr.write(f"[BLAD PULL Z SZEKSPIRA]: {exc}\n")
        return 1

    brief_md = _clean(str(res.get("briefMarkdown") or res.get("brief") or ""))
    revision = str(res.get("revision") or int(time.time()))
    decisions = res.get("decisions") if isinstance(res.get("decisions"), dict) else {}

    if folder.is_dir():
        (folder / "UWAGI_JAKUBA_DO_TEJ_PACZKI.md").write_text(brief_md + "\n", encoding="utf-8")
        cloud_payload = json.dumps({"slug": slug, "revision": revision, "items": decisions}, ensure_ascii=False, indent=2) + "\n"
        # Osobny plik chmurowy, ktorego lokalny demon Chrome HTML nigdy nie nadpisze!
        (folder / ".szekspir_cloud_decisions.json").write_text(cloud_payload, encoding="utf-8")
        if decisions or not (folder / "review_decisions.json").is_file():
            (folder / "review_decisions.json").write_text(cloud_payload, encoding="utf-8")
        (folder / ".szekspir_pull_receipt.json").write_text(
            json.dumps({"slug": slug, "revision": revision, "pulled_at": time.time(), "folder": str(folder)}, indent=2) + "\n",
            encoding="utf-8",
        )
        # Auto-generate surgical_edit_scope_<CODE>.json using REAL camera cuts (`scdet`) for items with active pins!
        mp4_lookup: Dict[str, Path] = {}
        if any(isinstance(d, dict) and d.get("status") == "changes_requested" for d in decisions.values()):
            for p in folder.rglob("*.mp4"):
                if AD_CODE_RX.match(p.stem) and not any(tok in str(p).lower() for tok in SKIP_DIR_TOKENS):
                    mp4_lookup[p.stem] = p
        for code, d in decisions.items():
            if not isinstance(d, dict):
                continue
            pins = d.get("pins") or []
            if d.get("status") == "changes_requested" and pins:
                windows = []
                for p in pins:
                    if p.get("shotStartS") is not None and p.get("shotEndS") is not None:
                        s0, s1 = float(p["shotStartS"]), float(p["shotEndS"])
                    else:
                        s0, s1 = _detect_real_shot_window_around(mp4_lookup.get(code), float(p.get("t0S", 0)), p.get("t1S"))
                    windows.append([round(s0, 2), round(max(s0 + 0.5, s1), 2)])
                scope_file = folder / f"surgical_edit_scope_{code}.json"
                scope_file.write_text(
                    json.dumps({"code": code, "source": "szekspir_studio_50_50", "allowed_windows_s": windows, "pins": pins}, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )

    print(brief_md)
    return 0


def cmd_seed_5(args: argparse.Namespace) -> int:
    cfg = load_config()
    api_base = (args.url or cfg["api_base"]).rstrip("/")
    token = (args.token or cfg["token"]).strip()
    batches = KNOWN_DESKTOP_BATCHES

    local_db_path = Path("/Users/jakubcabanowski/Projects/video-worker/uwagi_jakuba_z_html_db.json")
    local_db = json.loads(local_db_path.read_text(encoding="utf-8")) if local_db_path.is_file() else {}
    pkgs_db = local_db.get("packages") or {}

    for slug, title, brand, market, folder_s in batches:
        fp = Path(folder_s)
        if not fp.is_dir():
            continue
        register_batch_identity(fp, slug, title, brand, market)
        ns = argparse.Namespace(folder=folder_s, slug=slug, title=title, brand=brand, market=market, codes="", url=api_base, token=token, local_fast=args.local_fast, include_masters=False, skip_visual_qa=True, allow_qa_warn=False)
        cmd_push(ns)

        # Import active & historical pins from Chrome recovery DB
        pkg_rec = pkgs_db.get(folder_s) or {}
        cur_items = pkg_rec.get("current_items") or {}
        hist_pins = pkg_rec.get("historical_pins") or {}
        pins_to_seed = []
        for code, d in cur_items.items():
            for p in (d.get("pins") or []):
                pins_to_seed.append(
                    {
                        "code": code,
                        "t0S": float(p.get("t0") or 0),
                        "t1S": float(p["t1"]) if p.get("t1") is not None else None,
                        "note": _clean(str(p.get("note") or "")),
                        "saveAsRule": True,
                        "resolved": False,
                    }
                )
        for code, plist in hist_pins.items():
            active_notes = {x["note"] for x in pins_to_seed if x["code"] == code}
            for p in plist:
                nt = _clean(str(p.get("note") or ""))
                if nt and nt not in active_notes and nt not in ("??", "???", "?????"):
                    pins_to_seed.append(
                        {
                            "code": code,
                            "t0S": float(p.get("t0") or 0),
                            "t1S": float(p["t1"]) if p.get("t1") is not None else None,
                            "note": nt,
                            "saveAsRule": True,
                            "resolved": True,
                        }
                    )
        if pins_to_seed:
            api_post_json(
                api_base,
                token,
                "/api/video-review/cli",
                {"action": "seed_pins", "slug": slug, "pins": pins_to_seed},
            )
            print(f"  -> Zasilono {len(pins_to_seed)} uwag (aktywne + historia zasad AI) dla {slug}")
        if slug == "bennett-uk-prostate-v7-221-225":
            try:
                vid221_p = next(fp.rglob("VID-00221.mp4"), None)
                v221_sha = sha256_file(vid221_p) if vid221_p else None
                api_post_json(
                    api_base,
                    token,
                    "/api/video-review/cli",
                    {"action": "set_decision", "slug": slug, "code": "VID-00221", "status": "approved", "version": 1, "sha256": v221_sha},
                )
            except Exception:
                pass

    return 0


def _find_scripts_json_in_folder(folder: Path, explicit_path: str = "") -> Optional[Path]:
    if explicit_path:
        p = Path(explicit_path)
        if not p.is_absolute():
            p = folder / p
        if p.is_file():
            return p.resolve()
    for cand in (
        folder / "00_SKRYPTY" / "master_scripts.json",
        folder / "00_SKRYPTY" / "scripts_draft.json",
        folder / "master_scripts.json",
        folder / "scripts_draft.json",
        folder / "02_PRODUKCJA_SRC" / "scripts_v2.json",
    ):
        if cand.is_file():
            return cand.resolve()
    return None


def _find_orig_mp4_for_code(folder: Path, code: str, hint_path: str = "") -> Optional[Path]:
    if hint_path:
        hp = Path(hint_path)
        if not hp.is_absolute():
            hp = folder / hp
        if hp.is_file():
            return hp.resolve()
    for cand in (
        folder / "00_ORYGINALY_SWIPE" / f"{code}_orig.mp4",
        folder / "00_ORYGINALY_SWIPE" / f"{code}.mp4",
        folder / "00_ORYGINALY" / f"{code}_orig.mp4",
        folder / "00_ORYGINALY" / f"{code}.mp4",
    ):
        if cand.is_file():
            return cand.resolve()
    return None


def cmd_push_scripts(args: argparse.Namespace) -> int:
    """ETAP 1: Wrzuca same skrypty lektora, pigulki, copy Meta + oryginaly konkurenta na strone Studio 50/50 PRZED obrobka wideo."""
    cfg = load_config()
    api_base = (args.url or cfg["api_base"]).rstrip("/")
    token = (args.token or cfg["token"]).strip()
    if not token:
        sys.stderr.write("[BLAD] Brak skonfigurowanego tokenu CLI Szekspira.\n")
        return 2

    folder = Path(args.folder).resolve()
    if not folder.is_dir():
        sys.stderr.write(f"[BLAD] Nie znaleziono folderu paczki: {folder}\n")
        return 1

    if "127.0.0.1:3105" in api_base or "localhost:3105" in api_base:
        try:
            import batch_autofix_orchestrator as orch

            orch.ensure_local_dev_cli_token(token)
        except Exception:
            pass

    ident = resolve_batch_identity(folder, args.slug, args.brand, args.market, args.title)
    slug, brand, market, title, prod_type = ident["slug"], ident["brand"], ident["market"], ident["title"], ident["productType"]

    scripts_json_p = _find_scripts_json_in_folder(folder, getattr(args, "scripts_json", ""))
    if not scripts_json_p:
        sys.stderr.write(
            f"[BLAD] Nie znaleziono pliku skryptow JSON w {folder} (oczekiwano `00_SKRYPTY/master_scripts.json` lub `--scripts-json <plik>`).\n"
        )
        return 1

    raw_cfg = json.loads(scripts_json_p.read_text(encoding="utf-8"))
    if isinstance(raw_cfg, list):
        videos_map = {str(x.get("code") or ""): x for x in raw_cfg if isinstance(x, dict) and x.get("code")}
    elif isinstance(raw_cfg, dict) and isinstance(raw_cfg.get("videos"), dict):
        videos_map = raw_cfg["videos"]
    elif isinstance(raw_cfg, dict):
        videos_map = {k: v for k, v in raw_cfg.items() if isinstance(v, dict)}
    else:
        videos_map = {}

    if not videos_map:
        sys.stderr.write(f"[BLAD] Plik {scripts_json_p} nie zawiera zadnych pozycji skryptow.\n")
        return 1

    cache_file = CONFIG_FILE.parent / "media_cache.json"
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    media_cache: Dict[str, str] = {}
    if cache_file.is_file():
        try:
            media_cache = json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            media_cache = {}

    items_out: List[Dict[str, Any]] = []
    for raw_code, v in sorted(videos_map.items()):
        code = str(raw_code).strip().upper()
        if not code or not isinstance(v, dict):
            continue
        pills_list = [
            _clean(p.get("text") if isinstance(p, dict) else p)
            for p in (v.get("pills") or v.get("segments") or [])
            if _clean(p.get("text") if isinstance(p, dict) else p)
        ]
        is_silent = str(v.get("voice_id") or "").strip().upper() == "NONE"
        our_vo = "" if is_silent else _clean(
            v.get("display_script")
            or v.get("display")
            or v.get("ourFullVoText")
            or v.get("script")
            or v.get("vo_script")
            or " ".join(pills_list)
        )
        tts_txt = "" if is_silent else _clean(v.get("tts_script") or v.get("tts") or v.get("ttsText") or our_vo)
        orig_txt = _clean(v.get("orig_script") or v.get("orig_text") or v.get("origFullText") or "")

        lines_out: List[Dict[str, Any]] = []
        if isinstance(v.get("lines"), list) and v["lines"]:
            for idx, ln in enumerate(v["lines"]):
                if isinstance(ln, dict):
                    lines_out.append(
                        {
                            "index": int(ln.get("index") or (idx + 1)),
                            **({"startOrigS": float(ln["startOrigS"])} if ln.get("startOrigS") is not None else {}),
                            **({"endOrigS": float(ln["endOrigS"])} if ln.get("endOrigS") is not None else {}),
                            "origText": _clean(ln.get("origText") or ln.get("orig") or ""),
                            "ourVoText": "" if is_silent else _clean(ln.get("ourVoText") or ln.get("vo") or ln.get("text") or ""),
                            "pillText": _clean(ln.get("pillText") or ln.get("pill") or ln.get("ourVoText") or ""),
                            **({"shotNote": _clean(ln["shotNote"])} if ln.get("shotNote") else {}),
                            **({"voiceId": _clean(ln["voiceId"])} if ln.get("voiceId") else {}),
                            **({"speaker": _clean(ln["speaker"])} if ln.get("speaker") else {}),
                        }
                    )
        elif pills_list:
            orig_sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", orig_txt) if s.strip()] if orig_txt else []
            for idx, pl in enumerate(pills_list):
                lines_out.append(
                    {
                        "index": idx + 1,
                        "origText": orig_sents[idx] if idx < len(orig_sents) else "",
                        "ourVoText": pl,
                        "pillText": pl,
                    }
                )

        raw_copy = v.get("ad_copy") or v.get("adCopy") or {}
        ad_copy = {
            "primaryText": _clean(raw_copy.get("primaryText") or v.get("primary_text") or ""),
            "headline": _clean(raw_copy.get("headline") or v.get("headline") or ""),
            "description": _clean(raw_copy.get("description") or v.get("description") or ""),
            "landingUrl": _clean(raw_copy.get("landingUrl") or v.get("landing_url") or ""),
        }

        orig_p = _find_orig_mp4_for_code(folder, code, str(v.get("orig_swipe") or ""))
        orig_url = ""
        dur_orig = 0.0
        if orig_p and orig_p.is_file():
            dur_orig = probe_duration_s(orig_p)
            orig_url = upload_media_if_needed(
                api_base,
                token,
                orig_p,
                "video",
                media_cache,
                prefer_local_stream=bool(getattr(args, "local_fast", False)),
            )

        items_out.append(
            {
                "code": code,
                **({"origMediaUrl": orig_url, "localOrigPath": str(orig_p), "durOrigS": dur_orig} if orig_url else {}),
                "origFullText": orig_txt,
                "ourFullVoText": our_vo,
                "ttsText": tts_txt,
                **({"lines": lines_out} if lines_out else {}),
                **({"voiceId": str(v["voice_id"])} if v.get("voice_id") else {}),
                "adCopy": ad_copy,
            }
        )

    extra_assets: Dict[str, str] = {}
    if not bool(getattr(args, "local_fast", False)):
        for extra_sub in ("_REF", "_CZYSTE_BAZY_CL", "_BROLL_STEALTHLIFT"):
            ed = folder / extra_sub
            if ed.is_dir():
                for ef in sorted(ed.iterdir()):
                    if ef.is_file() and not ef.name.startswith(".") and ef.suffix.lower() in (".mp4", ".mov", ".jpg", ".jpeg", ".png", ".webp"):
                        kind = "video" if ef.suffix.lower() in (".mp4", ".mov") else "image"
                        u = upload_media_if_needed(api_base, token, ef, kind, media_cache, prefer_local_stream=False)
                        if u:
                            extra_assets[f"{extra_sub}/{ef.name}"] = u

    cache_file.write_text(json.dumps(media_cache, indent=2) + "\n", encoding="utf-8")

    res = api_post_json(
        api_base,
        token,
        "/api/video-review/cli",
        {
            "action": "push_scripts",
            "slug": slug,
            "title": title,
            "brand": brand,
            "market": market,
            "productType": prod_type,
            "localFolderHint": str(folder),
            "forceOverwriteApproved": bool(getattr(args, "force", False)),
            **({"extraAssets": extra_assets} if extra_assets else {}),
            "items": items_out,
        },
        timeout=60,
    )
    register_batch_identity(folder, slug, title, brand, market, prod_type)
    sk_dir = folder / "00_SKRYPTY"
    sk_dir.mkdir(parents=True, exist_ok=True)
    receipt = {
        "slug": slug,
        "api_base": api_base,
        "scripts_json": str(scripts_json_p),
        "codes": [x["code"] for x in items_out],
        "pushed_at": time.time(),
    }
    (sk_dir / ".szekspir_scripts_pushed.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (folder / ".szekspir_batch.json").write_text(
        json.dumps({"slug": slug, "title": title, "brand": brand, "market": market, "productType": prod_type}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    flagged = res.get("flaggedCodes") or []
    if flagged:
        print(f"[UWAGA DR] Wykryto flagi do sprawdzenia w skryptach: {', '.join(flagged)}")
    print(f"[ETAP 1 GOTOWY] Wgrano {len(items_out)} skryptow przed obrobka wideo -> {api_base}/review/{slug}?stage=scripts")
    return 0


def cmd_pull_scripts(args: argparse.Namespace) -> int:
    """ETAP 1B: Pobiera ze Studio 50/50 zatwierdzone przez Jakuba/Olke skrypty i opcjonalnie generuje Lektora WAV (`--build-vo`)."""
    cfg = load_config()
    api_base = (args.url or cfg["api_base"]).rstrip("/")
    token = (args.token or cfg["token"]).strip()
    if not token:
        sys.stderr.write("[BLAD] Brak skonfigurowanego tokenu CLI Szekspira.\n")
        return 2

    folder = Path(args.folder).resolve()
    if "127.0.0.1:3105" in api_base or "localhost:3105" in api_base:
        try:
            import batch_autofix_orchestrator as orch

            orch.ensure_local_dev_cli_token(token)
        except Exception:
            pass

    ident = resolve_batch_identity(folder, args.slug)
    slug = ident["slug"]
    res = api_post_json(api_base, token, "/api/video-review/cli", {"action": "pull_scripts", "slug": slug}, timeout=30)

    approved_codes: List[str] = list(res.get("approvedCodes") or [])
    unapproved: List[Dict[str, Any]] = list(res.get("unapprovedCodes") or [])
    scripts_map: Dict[str, Any] = dict(res.get("scripts") or {})

    sk_dir = folder / "00_SKRYPTY"
    sk_dir.mkdir(parents=True, exist_ok=True)

    # Naloz zatwierdzone w przegladarce teksty na lokalny master_scripts.json (zachowujac seed, voice_id, turns, anchors)
    base_json_p = _find_scripts_json_in_folder(folder)
    base_videos: Dict[str, Any] = {}
    default_voice_id = ""
    if base_json_p and base_json_p.is_file():
        try:
            bc = json.loads(base_json_p.read_text(encoding="utf-8"))
            if isinstance(bc, dict):
                default_voice_id = str(bc.get("default_voice_id") or "")
                base_videos = bc.get("videos") if isinstance(bc.get("videos"), dict) else bc
        except Exception:
            base_videos = {}

    merged_approved_videos: Dict[str, Any] = {}
    built_shas: Dict[str, str] = {}
    for code in approved_codes:
        entry = scripts_map.get(code) or {}
        sd = entry.get("scriptDraft") or {}
        ad_copy = entry.get("adCopy") or {}
        prev_v = dict(base_videos.get(code) or {}) if isinstance(base_videos.get(code), dict) else {}
        lines = sd.get("lines") or []
        pills = [_clean(ln.get("pillText") or ln.get("ourVoText")) for ln in lines if isinstance(ln, dict) and _clean(ln.get("pillText") or ln.get("ourVoText"))]
        is_sil_pull = str(sd.get("voiceId") or prev_v.get("voice_id") or "").strip().upper() == "NONE"
        our_vo = "" if is_sil_pull else _clean(sd.get("ourFullVoText") or " ".join(pills))
        tts_vo = "" if is_sil_pull else _clean(sd.get("ttsText") or our_vo)
        prev_v.update(
            {
                "display_script": our_vo,
                "tts_script": tts_vo,
                **({"pills": pills} if pills else {}),
                "ad_copy": ad_copy,
                "approved_script_sha256": str(sd.get("approvedScriptSha256") or sd.get("scriptSha256") or ""),
                "approved_script_version": int(sd.get("approvedScriptVersion") or sd.get("scriptVersion") or 1),
            }
        )
        if sd.get("voiceId"):
            prev_v["voice_id"] = sd["voiceId"]
        merged_approved_videos[code] = prev_v
        built_shas[code] = str(sd.get("approvedScriptSha256") or sd.get("scriptSha256") or "")

    approved_out_p = sk_dir / "approved_scripts_from_studio.json"
    approved_payload = {
        "slug": slug,
        "pulled_at": time.time(),
        "all_approved": bool(res.get("allApproved")),
        "approved_codes": approved_codes,
        "unapproved_codes": unapproved,
        **({"default_voice_id": default_voice_id} if default_voice_id else {}),
        "videos": merged_approved_videos,
    }
    approved_out_p.write_text(json.dumps(approved_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if unapproved:
        un_str = ", ".join(f"{u.get('code')} ({u.get('status')})" for u in unapproved)
        print(f"[INFO] Skrypty czekajace jeszcze na akceptacje w Studio 50/50: {un_str}")

    if getattr(args, "require_approved", False) and (not approved_codes or unapproved):
        sys.stderr.write(
            f"[BLOKADA ETAPU 1 (EXIT 2)] Nie wszystkie skrypty w paczce `{slug}` zostaly zatwierdzone przez Jakuba!\n"
            f"Zatwierdz je najpierw na: {api_base}/review/{slug}?stage=scripts\n"
        )
        return 2

    # Auto-pobieranie z chmury wszystkich oryginalow MP4 oraz czystych baz i referencji (_REF, _CZYSTE_BAZY_CL, _BROLL_STEALTHLIFT)
    orig_out_dir = folder / "00_ORYGINALY_SWIPE"
    orig_out_dir.mkdir(parents=True, exist_ok=True)
    dl_count = 0
    for code, entry in sorted(scripts_map.items()):
        m_url = str((entry or {}).get("origMediaUrl") or "").strip()
        dst_mp4 = orig_out_dir / f"{code}_orig.mp4"
        if m_url.startswith("http") and (not dst_mp4.is_file() or dst_mp4.stat().st_size < 1024):
            urllib.request.urlretrieve(m_url, str(dst_mp4))
            dl_count += 1
    extra_map = res.get("extraAssets") or {}
    if isinstance(extra_map, dict):
        for rel_k, a_url in sorted(extra_map.items()):
            safe_rel = Path(str(rel_k)).as_posix().lstrip("/")
            if ".." in safe_rel or not str(a_url).startswith("http"):
                continue
            dst_a = folder / safe_rel
            if not dst_a.is_file() or dst_a.stat().st_size < 256:
                dst_a.parent.mkdir(parents=True, exist_ok=True)
                urllib.request.urlretrieve(str(a_url), str(dst_a))
                dl_count += 1
    if dl_count:
        print(f"[OK] Pobrano automatycznie z chmury {dl_count} plikow wideo i referencji do {folder}")

    if getattr(args, "build_vo", False):
        if not approved_codes:
            sys.stderr.write(f"[BLOKADA ETAPU 1 (EXIT 2)] Brak zatwierdzonych skryptow do wygenerowania lektora WAV ({slug})!\n")
            return 2
        mkt = (res.get("market") or ident["market"] or "pl").lower()
        lang = getattr(args, "lang", "") or ("en" if mkt == "uk" else "cs" if mkt == "cz" else "pl")
        vo_dir = sk_dir / "vo"
        vo_dir.mkdir(parents=True, exist_ok=True)
        gen_py = Path(__file__).resolve().parent / "generate_vo_elevenlabs.py"
        for code in approved_codes:
            v_cfg = merged_approved_videos.get(code) or {}
            vid = str(v_cfg.get("voice_id") or default_voice_id or "ATDYKq0ifCwKb9Q3kY4J").strip()
            sd_lines = ((scripts_map.get(code) or {}).get("scriptDraft") or {}).get("lines") or []
            if vid.upper() == "NONE" or not str(v_cfg.get("tts_script") or v_cfg.get("display_script") or "").strip():
                (vo_dir / f"{code}_BEZ_LEKTORA.txt").write_text("Film bez lektora (tylko studyjny BGM + pigulki 58 px).\n", encoding="utf-8")
                continue
            out_wav = vo_dir / f"{code}_vo.wav"
            spoken_lines = [ln for ln in sd_lines if isinstance(ln, dict) and str(ln.get("ourVoText") or "").strip()]
            distinct_voices = {str(ln.get("voiceId") or vid).strip() for ln in spoken_lines}
            if len(distinct_voices) > 1 and spoken_lines:
                part_wavs: List[Path] = []
                with tempfile.TemporaryDirectory(prefix=f"vo_{code}_") as td_vo:
                    for idx_l, ln in enumerate(spoken_lines):
                        l_txt = str(ln.get("ourVoText") or "").strip()
                        l_vid = str(ln.get("voiceId") or vid).strip()
                        tf = Path(td_vo) / f"t_{idx_l}.txt"
                        wf = Path(td_vo) / f"t_{idx_l}.wav"
                        tf.write_text(l_txt, encoding="utf-8")
                        subprocess.run([sys.executable, str(gen_py), "--text-file", str(tf), "--out", str(wf), "--lang", lang, "--voice-id", l_vid], check=True)
                        part_wavs.append(wf)
                    concat_txt = Path(td_vo) / "concat.txt"
                    concat_txt.write_text("".join(f"file '{pw}'\n" for pw in part_wavs), encoding="utf-8")
                    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(out_wav)], check=True)
            else:
                txt_p = vo_dir / f"{code}_tts.txt"
                txt_p.write_text(str(v_cfg.get("tts_script") or v_cfg.get("display_script") or ""), encoding="utf-8")
                subprocess.run([sys.executable, str(gen_py), "--text-file", str(txt_p), "--out", str(out_wav), "--lang", lang, "--voice-id", vid], check=True)
        api_post_json(
            api_base,
            token,
            "/api/video-review/cli",
            {"action": "mark_vo_built", "slug": slug, "builtShas": built_shas},
            timeout=20,
        )
        print(f"[ETAP 1 DOMKNIETY] Wygenerowano Lektora WAV w {vo_dir} ({len(approved_codes)} filmow).")
    else:
        print(f"[OK] Pobrano {len(approved_codes)} zatwierdzonych skryptow (razem w paczce: {len(scripts_map)}) do {approved_out_p}")
    return 0


def cmd_audit_notes(args: argparse.Namespace) -> int:
    import batch_autofix_orchestrator as orch

    cfg = load_config()
    api_base = (args.url or cfg["api_base"]).rstrip("/")
    token = (args.token or cfg["token"]).strip()
    if not token:
        sys.stderr.write("[BLAD] Brak skonfigurowanego tokenu CLI Szekspira.\n")
        return 2

    target = str(args.target or "").strip()
    p_cand = Path(target)
    if p_cand.is_dir():
        ident = resolve_batch_identity(p_cand, args.slug)
        slug = ident["slug"]
        folder_hint = str(p_cand.resolve())
    else:
        slug = args.slug or target
        loc_f = orch.resolve_local_folder_for_slug(slug)
        folder_hint = str(loc_f) if loc_f else ""

    if "127.0.0.1:3105" in api_base or "localhost:3105" in api_base:
        orch.ensure_local_dev_cli_token(token)

    snap = api_post_json(api_base, token, "/api/video-review/cli", {"action": "batch_notes_snapshot", "slug": slug}, timeout=25)
    decisions = snap.get("decisions") or {}
    to_fix = [c for c, d in sorted(decisions.items()) if isinstance(d, dict) and d.get("status") == "changes_requested"]
    mode = "audit_and_fix" if getattr(args, "fix", False) else "audit_only"
    claimed = {
        "claimed": True,
        "workspaceId": "owner",
        "slug": slug,
        "title": snap.get("title") or slug,
        "brand": snap.get("brand") or "",
        "market": snap.get("market") or "pl",
        "productType": snap.get("productType") or "all",
        "localFolderHint": snap.get("localFolderHint") or folder_hint,
        "pins": snap.get("pins") or [],
        "decisions": decisions,
        "job": {"jobId": "", "mode": mode, "codes": to_fix},
    }
    mirrors: List[Tuple[str, str]] = []
    if orch._is_local_studio_up() and api_base != orch.LOCAL_STUDIO_URL:
        orch.ensure_local_dev_cli_token(token)
        mirrors.append((orch.LOCAL_STUDIO_URL, token))
    elif api_base == orch.LOCAL_STUDIO_URL and cfg["api_base"] != orch.LOCAL_STUDIO_URL:
        mirrors.append((cfg["api_base"], token))

    rc = orch.process_claimed_job(api_base, token, claimed, mirror_targets=mirrors)
    print(f"[OK] Zakonczono {'audyt uwag + naprawe' if mode == 'audit_and_fix' else 'audyt uwag po batchu'} dla {slug} (exit={rc}).")
    return rc


def cmd_run_fix_worker(args: argparse.Namespace) -> int:
    import batch_autofix_orchestrator as orch

    if getattr(args, "once", False):
        ran = orch.poll_once_and_process(args.url, args.token)
        print("[OK] Wykonano 1 zadanie z kolejki." if ran else "[OK] Kolejka pusta.")
        return 0
    print("[START] Worker kolejki `Popraw zaznaczone` nasluchuje w tle ($0.00 API)...")
    while True:
        try:
            orch.poll_once_and_process(args.url, args.token)
        except Exception as exc:
            sys.stderr.write(f"[WARN] Blad petli kolejki: {exc}\n")
        time.sleep(6.0)


def main() -> None:
    ap = argparse.ArgumentParser(description="Szekspir Studio 50/50 CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_cfg = sub.add_parser("configure")
    p_cfg.add_argument("--url", default=DEFAULT_API_BASE)
    p_cfg.add_argument("--token", required=True)

    p_pull = sub.add_parser("pull")
    p_pull.add_argument("folder", nargs="?", default=".")
    p_pull.add_argument("--slug", default="")
    p_pull.add_argument("--market", default="")
    p_pull.add_argument("--url", default="")
    p_pull.add_argument("--token", default="")

    p_push = sub.add_parser("push")
    p_push.add_argument("folder")
    p_push.add_argument("--slug", default="")
    p_push.add_argument("--title", default="")
    p_push.add_argument("--brand", default="")
    p_push.add_argument("--market", default="")
    p_push.add_argument("--codes", default="", help="Opcjonalnie tylko wybrane kody po przecinku, np. VID-00232,VID-00234")
    p_push.add_argument("--url", default="")
    p_push.add_argument("--token", default="")
    p_push.add_argument("--local-fast", action="store_true")
    p_push.add_argument("--include-masters", action="store_true")
    p_push.add_argument("--skip-visual-qa", action="store_true", help="Tylko do masowego importu historycznych paczek")
    p_push.add_argument("--allow-qa-warn", action="store_true", help="Wymus wyslanie z pomaranczowa flaga OSTRZEZENIE zamiast exit 2")
    p_push.add_argument("--auto-fix", action="store_true", help="Przy bledzie Sedziow uruchom automatycznie do 2 rund Workera-Chirurga")
    p_push.add_argument("--no-auto-fix", action="store_true", help="Wylacz automatyczna samonaprawe przy pushu")

    p_mast = sub.add_parser("push-masters")
    p_mast.add_argument("folder")
    p_mast.add_argument("--slug", default="")
    p_mast.add_argument("--codes", default="")
    p_mast.add_argument("--url", default="")
    p_mast.add_argument("--token", default="")

    p_seed = sub.add_parser("seed-5-batches")
    p_seed.add_argument("--url", default="")
    p_seed.add_argument("--token", default="")
    p_seed.add_argument("--local-fast", action="store_true")

    p_seed_all = sub.add_parser("seed-all-batches")
    p_seed_all.add_argument("--url", default="")
    p_seed_all.add_argument("--token", default="")
    p_seed_all.add_argument("--local-fast", action="store_true")

    p_push_scr = sub.add_parser("push-scripts", help="ETAP 1: Wgraj same skrypty, pigulki, copy Meta i oryginaly przed obrobka wideo")
    p_push_scr.add_argument("folder")
    p_push_scr.add_argument("--scripts-json", default="", help="Opcjonalna sciezka do pliku JSON ze skryptami")
    p_push_scr.add_argument("--slug", default="")
    p_push_scr.add_argument("--title", default="")
    p_push_scr.add_argument("--brand", default="")
    p_push_scr.add_argument("--market", default="")
    p_push_scr.add_argument("--url", default="")
    p_push_scr.add_argument("--token", default="")
    p_push_scr.add_argument("--local-fast", action="store_true")
    p_push_scr.add_argument("--force", action="store_true", help="Nadpisz nawet wczesniej zatwierdzone skrypty")

    p_pull_scr = sub.add_parser("pull-scripts", help="ETAP 1B: Pobierz zatwierdzone skrypty ze Studio 50/50 i opcjonalnie zbuduj Lektora WAV")
    p_pull_scr.add_argument("folder")
    p_pull_scr.add_argument("--slug", default="")
    p_pull_scr.add_argument("--lang", default="", choices=("", "pl", "en", "cs"))
    p_pull_scr.add_argument("--require-approved", action="store_true", help="Zakoncz z exit 2 jesli jakikolwiek skrypt nie ma akceptacji")
    p_pull_scr.add_argument("--build-vo", action="store_true", help="Od razu wygeneruj nagrania Lektora WAV i zablokuj Starter Pack")
    p_pull_scr.add_argument("--url", default="")
    p_pull_scr.add_argument("--token", default="")

    p_audit = sub.add_parser("audit-notes", help="Audyt 500 wszystkich uwag Jakuba z batcha + zapis nowych zasad do pamieci (+ opcjonalnie --fix)")
    p_audit.add_argument("target", help="Sciezka do folderu paczki albo slug paczki")
    p_audit.add_argument("--slug", default="")
    p_audit.add_argument("--fix", action="store_true", help="Po audycie napraw od razu zaznaczone filmy i wgraj v2")
    p_audit.add_argument("--url", default="")
    p_audit.add_argument("--token", default="")

    p_worker = sub.add_parser("run-fix-worker", help="Slucha przycisku `Popraw zaznaczone` ze strony Studio 50/50")
    p_worker.add_argument("--once", action="store_true")
    p_worker.add_argument("--url", default="")
    p_worker.add_argument("--token", default="")

    args = ap.parse_args()
    if args.cmd == "configure":
        save_config(args.url, args.token)
        print(f"[OK] Zapisano konfiguracje Szekspir Studio 50/50 w {CONFIG_FILE}")
        sys.exit(0)
    if args.cmd == "pull":
        sys.exit(cmd_pull(args))
    if args.cmd == "push":
        sys.exit(cmd_push(args))
    if args.cmd == "push-masters":
        sys.exit(cmd_push_masters(args))
    if args.cmd in ("seed-5-batches", "seed-all-batches"):
        sys.exit(cmd_seed_5(args))
    if args.cmd == "push-scripts":
        sys.exit(cmd_push_scripts(args))
    if args.cmd == "pull-scripts":
        sys.exit(cmd_pull_scripts(args))
    if args.cmd == "audit-notes":
        sys.exit(cmd_audit_notes(args))
    if args.cmd == "run-fix-worker":
        sys.exit(cmd_run_fix_worker(args))


if __name__ == "__main__":
    main()
