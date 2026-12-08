#!/usr/bin/env python3
"""Strumieniowy czysciciel starych napisow na Modal GPU L4 (< 400 MB RAM nawet na 3-minutowym filmie!).
- Ochrona rekwizytow/etykiet: domyslnie skanuje tylko strefe napisow (y=0.55..0.88) z symetryczna maska i-3..i+3.
- Dlugie filmy dzieli na odcinki po 288 klatek (zakladka 9 klatek) i wysyla rownolegle przez .map() na L4.
- Zawsze zapisuje czysty wynik w natywnym 1080x1920 (Lanczos).

Uzycie:
  ~/.martyna_ai_venv/bin/python tools/clean_subtitles_modal_l4.py --in-mp4 orig.mp4 --out-mp4 clean.mp4 --max-usd 1.50
"""
import argparse
import math
import os
import shlex
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

L4_HOURLY_USD = 0.80
APP_NAME = "martyna-minimax-l4-cleaner-v1"
MODEL_DIR = "/models/minimax-remover"
REPO_DIR = "/opt/MiniMax-Remover"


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


try:
    import modal

    minimax_image = (
        modal.Image.debian_slim(python_version="3.11")
        .apt_install("git", "ffmpeg", "libgl1", "libglib2.0-0")
        .pip_install(
            "torch==2.6.0",
            "torchvision==0.21.0",
            "diffusers==0.33.1",
            "transformers>=4.46.0",
            "accelerate>=0.30.1",
            "huggingface_hub>=0.30.0",
            "einops==0.8.0",
            "scipy>=1.13.0",
            "numpy==1.26.4",
            "opencv-python-headless>=4.10.0.84",
            "Pillow>=10.0.0",
            "hf_transfer",
        )
        .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
        .run_commands(
            f"git clone --depth 1 https://github.com/zibojia/MiniMax-Remover.git {REPO_DIR}",
            f"python3 -c \"from huggingface_hub import snapshot_download; snapshot_download('zibojia/minimax-remover', local_dir='{MODEL_DIR}', allow_patterns=['vae/*', 'transformer/*', 'scheduler/*'])\"",
        )
        .pip_install("transformers==4.49.0", "huggingface_hub==0.29.3", "accelerate==1.4.0")
    )
    app = modal.App(APP_NAME, image=minimax_image)

    # TWARDY KAGANIEC SPRZETOWY: WYLACZNIE gpu="L4" ($0.80/h), max 3 kontenery, auto-uspienie po 2s!
    @app.cls(gpu="L4", timeout=600, max_containers=3, scaledown_window=2)
    class L4BandCleaner:
        @modal.enter()
        def load_model(self):
            import torch
            sys.path.insert(0, REPO_DIR)
            from diffusers.models import AutoencoderKLWan
            from diffusers.schedulers import UniPCMultistepScheduler
            from transformer_minimax_remover import Transformer3DModel
            from pipeline_minimax_remover import Minimax_Remover_Pipeline

            self.device = torch.device("cuda:0")
            vae = AutoencoderKLWan.from_pretrained(f"{MODEL_DIR}/vae", torch_dtype=torch.float16)
            transformer = Transformer3DModel.from_pretrained(f"{MODEL_DIR}/transformer", torch_dtype=torch.float16)
            scheduler = UniPCMultistepScheduler.from_pretrained(f"{MODEL_DIR}/scheduler")
            self.pipe = Minimax_Remover_Pipeline(transformer=transformer, vae=vae, scheduler=scheduler).to(self.device)

        @modal.method()
        def clean_band(self, payload: dict) -> bytes:
            """Przetwarza pojedynczy odcinek <= 297 klatek z niskim zuzyciem RAM."""
            import numpy as np
            import torch

            w, h, n_exp = int(payload["w"]), int(payload["h"]), int(payload["n_frames"])
            with tempfile.NamedTemporaryFile(suffix=".mp4", delete=True) as tf:
                tf.write(payload["mp4_bytes"])
                tf.flush()
                raw_rgb = subprocess.check_output(["ffmpeg", "-v", "error", "-i", tf.name, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
            arr_rgb = np.frombuffer(raw_rgb, dtype=np.uint8).reshape((-1, h, w, 3))[:n_exp]
            arr_msk = np.frombuffer(zlib.decompress(payload["zlib_masks"]), dtype=np.uint8).reshape((n_exp, h, w))
            n_orig = len(arr_rgb)

            def run_chunk(c_rgb, c_msk):
                nc = len(c_rgb)
                if all(m.max() <= 0.5 for m in c_msk):
                    return [c_rgb[k] for k in range(nc)]
                n_pad = max(9, 4 * math.ceil(max(1, nc - 1) / 4) + 1)
                while len(c_rgb) < n_pad:
                    c_rgb.append(c_rgb[-1])
                    c_msk.append(c_msk[-1])
                imgs_t = torch.from_numpy(np.stack(c_rgb, axis=0).astype(np.float32)) / 127.5 - 1.0
                msks_t = torch.from_numpy(np.stack(c_msk, axis=0).astype(np.float32))
                out_f = self.pipe(
                    images=imgs_t, masks=msks_t, num_frames=n_pad, height=h, width=w,
                    num_inference_steps=10, generator=torch.Generator(device=self.device).manual_seed(42), iterations=3
                ).frames[0]
                out_f = np.asarray(out_f)
                if out_f.max() <= 1.5:
                    out_f = out_f * 255.0
                return [np.clip(out_f[k], 0, 255).astype(np.uint8) for k in range(nc)]

            pred_u8 = [None] * n_orig
            stride, overlap, pos = 72, 9, 0
            tail_f32 = {}
            while pos < n_orig:
                end = min(n_orig, pos + stride + overlap)
                c_rgb = [arr_rgb[k] for k in range(pos, end)]
                c_msk = [(arr_msk[k] > 127).astype(np.float32)[..., None] for k in range(pos, end)]
                sub = run_chunk(c_rgb, c_msk)
                new_tail = {}
                for kl, kg in enumerate(range(pos, end)):
                    if kg in tail_f32:
                        a = (kl + 1) / float(overlap + 1)
                        blended = tail_f32.pop(kg) * (1.0 - a) + sub[kl].astype(np.float32) * a
                        pred_u8[kg] = np.clip(blended, 0, 255).astype(np.uint8)
                    elif end < n_orig and kg >= pos + stride:
                        new_tail[kg] = sub[kl].astype(np.float32)
                        pred_u8[kg] = sub[kl]
                    else:
                        pred_u8[kg] = sub[kl]
                tail_f32 = new_tail
                if end == n_orig:
                    break
                pos += stride
            torch.cuda.empty_cache()

            with tempfile.NamedTemporaryFile(suffix=".mp4", delete=True) as tf_out:
                p = subprocess.Popen(
                    ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "30", "-i", "-",
                     "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "11", "-g", "1", "-pix_fmt", "yuv444p", tf_out.name],
                    stdin=subprocess.PIPE,
                )
                for r in pred_u8:
                    p.stdin.write(r.tobytes())
                p.stdin.close()
                if p.wait() != 0:
                    raise RuntimeError("FFmpeg encode failed on L4")
                return tf_out.read()
except ImportError:
    modal = None


def scan_and_clean_streaming(in_mp4: Path, out_mp4: Path, max_usd: float, y_min_frac: float, y_max_frac: float):
    import cv2
    import numpy as np
    from rapidocr_onnxruntime import RapidOCR

    if modal is None:
        raise SystemExit("Brak pakietu modal! Odpal: bash tools/setup_martyna_mac.sh")
    if not os.environ.get("MODAL_TOKEN_ID") and not (Path.home() / ".modal.toml").exists():
        raise SystemExit("Brak MODAL_TOKEN_ID / MODAL_TOKEN_SECRET! Odpal: bash tools/setup_martyna_mac.sh")

    ocr = RapidOCR()
    cap = cv2.VideoCapture(str(in_mp4))
    if not cap.isOpened():
        raise SystemExit(f"Nie udalo sie otworzyc wideo: {in_mp4}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    y0_s, y1_s = int(orig_h * y_min_frac), int(orig_h * y_max_frac)

    # PRZEBIEG 1 (STRUMIENIOWY < 100 MB RAM): zapisujemy tylko wspolrzedne ramek co 3 klatki
    sampled_boxes = {}
    n_f = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if n_f % 3 == 0:
            res, _ = ocr(fr[y0_s:y1_s, :])
            b_list = []
            if res:
                for pts, _txt, conf in res:
                    if float(conf) < 0.55:
                        continue
                    xs = [int(p[0]) for p in pts]
                    ys = [int(p[1]) + y0_s for p in pts]
                    x0, x1 = max(0, min(xs) - 28), min(orig_w, max(xs) + 28)
                    y0, y1 = max(0, min(ys) - 24), min(orig_h, max(ys) + 24)
                    b_list.append((x0, y0, x1, y1))
            if b_list:
                sampled_boxes[n_f] = b_list
        n_f += 1
    cap.release()

    if n_f == 0:
        raise SystemExit(f"Puste wideo: {in_mp4}")

    # Symetryczne rozszerzenie masek na sasiednie klatki (k-3 .. k+3), zeby napis nie mignal na przejsciach
    frame_boxes = [[] for _ in range(n_f)]
    by_top, by_bot = orig_h, 0
    for k_src, bl in sampled_boxes.items():
        for x0, y0, x1, y1 in bl:
            by_top = min(by_top, y0)
            by_bot = max(by_bot, y1)
        for k_dst in range(max(0, k_src - 3), min(n_f, k_src + 4)):
            frame_boxes[k_dst].extend(bl)

    active_count = sum(1 for bl in frame_boxes if bl)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    if active_count == 0 or by_bot <= by_top:
        print(f"[CLEAN $0.00] Brak napisow w pasmie {y_min_frac:.2f}..{y_max_frac:.2f} -> eksport 1080x1920.")
        subprocess.check_call([
            "ffmpeg", "-y", "-v", "error", "-i", str(in_mp4),
            "-vf", "scale=1080:1920:flags=lanczos,setsar=1",
            "-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "copy", str(out_mp4),
        ])
        return

    pad_band = 48
    cy0 = max(0, ((by_top - pad_band) // 16) * 16)
    cy1 = min(orig_h, (((by_bot + pad_band) + 15) // 16) * 16)
    bh = max(64, ((cy1 - cy0) // 16) * 16)
    cy1 = min(orig_h, cy0 + bh)
    cy0 = max(0, cy1 - bh)

    work_w = min(720, max(64, (orig_w // 16) * 16))
    work_h = max(64, round((cy1 - cy0) * (work_w / float(orig_w)) / 16.0) * 16)

    # Szacunek kosztu z uwzglednieniem powierzchni pasa (wzgledem standardowego pasa 720x256)
    area_factor = max(0.6, (work_w * work_h) / float(720 * 256))
    shard_stride, shard_overlap = 288, 9
    n_shards = max(1, math.ceil(max(1, n_f - shard_overlap) / float(shard_stride)))
    est_gpu_s = active_count * 0.22 * area_factor + n_shards * 7.0
    est_usd = est_gpu_s * (L4_HOURLY_USD / 3600.0)
    print(f"[PRE-FLIGHT L4] Klatek z napisem: {active_count}/{n_f} | Pas: {work_w}x{work_h} | Odcinki: {n_shards} | Koszt: ~${est_usd:.3f} (limit ${max_usd:.2f})")
    if est_usd > max_usd:
        raise SystemExit(f"BLOKADA KOSZTU: Szacowany koszt ${est_usd:.2f} przekracza limit --max-usd {max_usd:.2f}!")

    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        # PRZEBIEG 2 (STRUMIENIOWY): kodujemy waski pasek do dysku i tniemy na odcinki po 288 klatek
        shard_ranges = []
        pos = 0
        while pos < n_f:
            end = min(n_f, pos + shard_stride + shard_overlap)
            shard_ranges.append((pos, end))
            if end == n_f:
                break
            pos += shard_stride

        payloads = []
        active_shard_indices = []
        kernel = np.ones((9, 9), np.uint8)

        for s_idx, (s0, s1) in enumerate(shard_ranges):
            has_any = any(frame_boxes[k] for k in range(s0, s1))
            if not has_any:
                payloads.append(None)
                continue
            cap2 = cv2.VideoCapture(str(in_mp4))
            cap2.set(cv2.CAP_PROP_POS_FRAMES, s0)
            sh_mp4 = td_p / f"sh_in_{s_idx}.mp4"
            p = subprocess.Popen(
                ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{work_w}x{work_h}", "-r", "30", "-i", "-",
                 "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "12", "-g", "1", "-pix_fmt", "yuv420p", str(sh_mp4)],
                stdin=subprocess.PIPE,
            )
            m_list = []
            for k in range(s0, s1):
                ok, fr = cap2.read()
                if not ok:
                    fr = np.zeros((orig_h, orig_w, 3), dtype=np.uint8)
                crop_bgr = cv2.resize(fr[cy0:cy1, :], (work_w, work_h), interpolation=cv2.INTER_AREA)
                p.stdin.write(crop_bgr.tobytes())
                m_band = np.zeros((cy1 - cy0, orig_w), dtype=np.uint8)
                for x0, y0, x1, y1 in frame_boxes[k]:
                    yy0, yy1 = max(0, y0 - cy0), min(cy1 - cy0, y1 - cy0)
                    if yy1 > yy0:
                        m_band[yy0:yy1, x0:x1] = 255
                cm = cv2.dilate(cv2.resize(m_band, (work_w, work_h), interpolation=cv2.INTER_NEAREST), kernel, iterations=1)
                m_list.append(cm)
            cap2.release()
            p.stdin.close()
            if p.wait() != 0:
                raise RuntimeError("Blad kodowania odcinka pasma")
            payloads.append({
                "w": work_w,
                "h": work_h,
                "n_frames": s1 - s0,
                "mp4_bytes": sh_mp4.read_bytes(),
                "zlib_masks": zlib.compress(np.stack(m_list, axis=0).tobytes(), level=6),
            })
            sh_mp4.unlink(missing_ok=True)
            active_shard_indices.append(s_idx)

        to_send = [payloads[i] for i in active_shard_indices]
        print(f"[MODAL L4] Wysylanie {len(to_send)} aktywnych odcinkow rownolegle na karty NVIDIA L4...")
        with app.run():
            cleaned_blobs = list(L4BandCleaner().clean_band.map(to_send))

        # Zapis wyczyszczonego pasma na dysk (strumieniowo z zakladka 9 klatek)
        full_band_clean = td_p / "full_band_clean.mp4"
        band_enc = subprocess.Popen(
            ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{work_w}x{work_h}", "-r", "30", "-i", "-",
             "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "11", "-g", "1", "-pix_fmt", "yuv444p", str(full_band_clean)],
            stdin=subprocess.PIPE,
        )
        blob_map = dict(zip(active_shard_indices, cleaned_blobs))
        tail_blend = {}
        for s_idx, (s0, s1) in enumerate(shard_ranges):
            if s_idx in blob_map:
                sh_out = td_p / f"sh_out_{s_idx}.mp4"
                sh_out.write_bytes(blob_map[s_idx])
                raw_b = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(sh_out), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"])
                sh_out.unlink(missing_ok=True)
                arr_b = np.frombuffer(raw_b, dtype=np.uint8).reshape((-1, work_h, work_w, 3))[: (s1 - s0)]
            else:
                arr_b = np.zeros((s1 - s0, work_h, work_w, 3), dtype=np.uint8)
            new_tail = {}
            for kl, kg in enumerate(range(s0, s1)):
                if kg in tail_blend:
                    a = (kl + 1) / float(shard_overlap + 1)
                    mixed = np.clip(tail_blend.pop(kg) * (1.0 - a) + arr_b[kl].astype(np.float32) * a, 0, 255).astype(np.uint8)
                    band_enc.stdin.write(mixed.tobytes())
                elif s1 < n_f and kg >= s0 + shard_stride:
                    new_tail[kg] = arr_b[kl].astype(np.float32)
                else:
                    band_enc.stdin.write(arr_b[kl].tobytes())
            tail_blend = new_tail
        for kg in sorted(tail_blend.keys()):
            band_enc.stdin.write(np.clip(tail_blend[kg], 0, 255).astype(np.uint8).tobytes())
        band_enc.stdin.close()
        if band_enc.wait() != 0:
            raise RuntimeError("Blad sklejania odcinkow pasma")

        # PRZEBIEG 3 (STRUMIENIOWY): wklejenie pasma na oryginal i skalowanie Lanczos do 1080x1920
        cap_orig = cv2.VideoCapture(str(in_mp4))
        cap_band = cv2.VideoCapture(str(full_band_clean))
        vid_only = td_p / "vid_clean_1080.mp4"
        enc = subprocess.Popen(
            ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{orig_w}x{orig_h}", "-r", f"{fps:.3f}", "-i", "-",
             "-vf", "scale=1080:1920:flags=lanczos,setsar=1",
             "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p", str(vid_only)],
            stdin=subprocess.PIPE,
        )
        dil_k = np.ones((15, 15), np.uint8)
        for i in range(n_f):
            ok1, base = cap_orig.read()
            ok2, b_cln = cap_band.read()
            if not ok1:
                break
            if ok2 and frame_boxes[i]:
                m_band = np.zeros((cy1 - cy0, orig_w), dtype=np.uint8)
                for x0, y0, x1, y1 in frame_boxes[i]:
                    yy0, yy1 = max(0, y0 - cy0), min(cy1 - cy0, y1 - cy0)
                    if yy1 > yy0:
                        m_band[yy0:yy1, x0:x1] = 255
                up_clean = cv2.resize(b_cln, (orig_w, cy1 - cy0), interpolation=cv2.INTER_LANCZOS4)
                m_soft = (cv2.GaussianBlur(cv2.dilate(m_band, dil_k), (21, 21), 0).astype(np.float32) / 255.0)[..., None]
                base[cy0:cy1, :] = np.clip(up_clean * m_soft + base[cy0:cy1, :] * (1.0 - m_soft), 0, 255).astype(np.uint8)
            enc.stdin.write(base.tobytes())
        cap_orig.release()
        cap_band.release()
        enc.stdin.close()
        if enc.wait() != 0:
            raise RuntimeError("Blad sklejania wideo 1080x1920")

        subprocess.check_call([
            "ffmpeg", "-y", "-v", "error", "-i", str(vid_only), "-i", str(in_mp4),
            "-map", "0:v:0", "-map", "1:a?", "-c:v", "copy", "-c:a", "copy", str(out_mp4),
        ])
    print(f"[CLEAN GOTOWE 1080x1920] {out_mp4}")


def main():
    load_martyna_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-mp4", required=True)
    ap.add_argument("--out-mp4", required=True)
    ap.add_argument("--max-usd", type=float, default=1.50)
    ap.add_argument("--y-min", type=float, default=0.55, help="Gorna granica skanowania napisow (domyslnie 0.55 chroni zegary i hook)")
    ap.add_argument("--y-max", type=float, default=0.88, help="Dolna granica skanowania napisow (domyslnie 0.88)")
    args = ap.parse_args()
    if args.max_usd > 3.0:
        raise SystemExit("BLOKADA: Maksymalny limit bezpieczenstwa --max-usd to 3.00 USD!")
    scan_and_clean_streaming(Path(args.in_mp4), Path(args.out_mp4), args.max_usd, args.y_min, args.y_max)


if __name__ == "__main__":
    main()
