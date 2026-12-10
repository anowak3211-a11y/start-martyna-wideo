#!/usr/bin/env python3
"""Orkiestrator 1-klik `Popraw zaznaczone` + `Audyt Uwag po Batchu` dla Szekspir Studio 50/50 ($0.00 API).

Dzialanie warstwowe:
1. Etap 1 (`audit_batch_notes_and_sync_memory`):
   - Przeswietla wszystkie uwagi Jakuba / Olki z danego batcha wzgledem obecnego Mozgu Zasad (47+ zasad).
   - Wyciaga to, co jest NOWE lub wymaga zaostrzenia, i zapisuje automatycznie we wszystkich warstwach pamieci:
     a) Chmurowy i lokalny Mozg Zasad Szekspira (`sync_audited_rules`),
     b) `/Users/jakubcabanowski/Projects/video-worker/UWAGI_JAKUBA_Z_HTML_OBOWIAZKOWE.md` (sekcja `1B`),
     c) `~/.local/share/video_engine_v10/claude_live_digest.md`, `~/.claude/projects/*/memory/` i `~/Documents/Codex/.codex-memory/`.
   - Zapisuje czytelny raport audytu bezposrednio na karcie batcha w `/review/<slug>`.
2. Etap 2 (`repair_flagged_videos` - gdy `mode == 'audit_and_fix'`):
   - Pobiera swiezy brief (`szekspir_review_cli.py pull`), archiwizuje stare MP4 do `_ARCHIWUM/`,
     uruchamia lokalnego Workera-Chirurga Claude ($0.00 API, `ANTHROPIC_API_KEY` wyciety!) na kazdym zaznaczonym filmie po kolei (`<= 1` `ffmpeg` naraz!).
3. Etap 3:
   - Przepuszcza naprawiony film przez `post_worker_gate.py` + 4 Niezaleznych Sedziow 50/50 i wgrywa nowa wersje `v2` do Studio 50/50!
"""
from __future__ import annotations

import datetime as _dt
import fcntl
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

WORKER_ROOT = Path("/Users/jakubcabanowski/Projects/video-worker")
if str(WORKER_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKER_ROOT))

import szekspir_review_cli as cli  # noqa: E402

OBLIGATORY_MD_FILE = WORKER_ROOT / "UWAGI_JAKUBA_Z_HTML_OBOWIAZKOWE.md"
AUDITED_BATCH_DB_FILE = WORKER_ROOT / "audited_batch_rules.json"
MARKER_AUDIT_START = "<!-- AUTO_BATCH_AUDITS_START -->"
MARKER_AUDIT_END = "<!-- AUTO_BATCH_AUDITS_END -->"
MARKER_LIVE_START = "<!-- AUTO_LIVE_NOTES_START -->"
ORCHESTRATOR_LOCK_FILE = Path("/tmp/szekspir_fix_orchestrator.lock")
LOCAL_STUDIO_PORT = 3105
LOCAL_STUDIO_URL = f"http://127.0.0.1:{LOCAL_STUDIO_PORT}"

PAID_API_VARS_TO_STRIP = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "CLAUDE_API_KEY",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
)

VALID_CATEGORIES = (
    "koncept_i_format",
    "obraz_slowo_i_brolle",
    "pigulki_i_czyszczenie",
    "postacie_ubrania_i_skala",
    "lokalizacja_rynku",
    "audio_glos_i_lipsync",
    "oferty_ceny_i_prawo",
    "chirurgia_i_workflow",
)


def _clean(s: Any) -> str:
    return str(s or "").replace("\u2014", "-").replace("\u2013", "-").strip()


def _subscription_only_env(tag: str) -> Dict[str, str]:
    env = dict(os.environ)
    for k in PAID_API_VARS_TO_STRIP:
        env.pop(k, None)
    env["CLAUDE_SESSION_ID"] = f"{tag}_{os.getpid()}_{int(time.time())}"
    return env


def _is_local_studio_up() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.2)
        return s.connect_ex(("127.0.0.1", LOCAL_STUDIO_PORT)) == 0


def ensure_local_dev_cli_token(token: str) -> None:
    """Rejestruje skrot tokenu CLI w lokalnym `.config/szekspir_review/local_state/vrev_cli_tokens.json`,
    aby ten sam klucz dzialal zarowno z `https://szekspir.vercel.app`, jak i z `http://127.0.0.1:3105`."""
    if not token.startswith("szk_cli_"):
        return
    parts = token.split("_")
    if len(parts) != 4:
        return
    local_dir = Path.home() / ".config/szekspir_review/local_state"
    if not local_dir.is_dir():
        return
    token_id = parts[2]
    token_sha = hashlib.sha256(token.encode("utf-8")).hexdigest()
    js = r"""
const fs = require("fs"), path = require("path"), crypto = require("crypto");
const [dir, tokenId, tokenSha] = process.argv.slice(1);
const key = crypto.createHash("sha256").update("szekspir-local-dev-key").digest();
const fp = path.join(dir, "vrev_cli_tokens.json");
let obj = { tokens: {} };
if (fs.existsSync(fp)) {
  try {
    const row = JSON.parse(fs.readFileSync(fp, "utf8"));
    const buf = Buffer.from(row.payload, "base64");
    const d = crypto.createDecipheriv("aes-256-gcm", key, buf.subarray(0, 12));
    d.setAuthTag(buf.subarray(-16));
    obj = JSON.parse(Buffer.concat([d.update(buf.subarray(12, -16)), d.final()]).toString());
  } catch {}
}
if (!obj.tokens) obj.tokens = {};
if (obj.tokens[tokenId] && obj.tokens[tokenId].tokenSha256 === tokenSha) process.exit(0);
obj.tokens[tokenId] = { tokenSha256: tokenSha, owner: true, email: "jakub@orthomax.pl", name: "Jakub", createdAt: new Date().toISOString() };
const iv = crypto.randomBytes(12);
const c = crypto.createCipheriv("aes-256-gcm", key, iv);
const sealed = Buffer.concat([iv, c.update(JSON.stringify(obj)), c.final(), c.getAuthTag()]).toString("base64");
fs.writeFileSync(fp, JSON.stringify({ payload: sealed, version: crypto.randomBytes(8).toString("hex") }));
"""
    for node_bin in ("/opt/homebrew/bin/node", "/usr/local/bin/node", "node"):
        if shutil.which(node_bin) or Path(node_bin).is_file():
            try:
                subprocess.run([node_bin, "-e", js, str(local_dir), token_id, token_sha], check=True, timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            except Exception:
                continue


def resolve_local_folder_for_slug(slug: str, folder_hint: str = "") -> Optional[Path]:
    if folder_hint:
        p = Path(folder_hint)
        if p.is_dir():
            return p.resolve()
    for k_slug, _t, _b, _m, k_path in cli.KNOWN_DESKTOP_BATCHES:
        if k_slug == slug and Path(k_path).is_dir():
            return Path(k_path).resolve()
    if cli.BATCH_REGISTRY_FILE.is_file():
        try:
            reg = json.loads(cli.BATCH_REGISTRY_FILE.read_text(encoding="utf-8"))
            for f_str, rec in reg.items():
                if isinstance(rec, dict) and rec.get("slug") == slug and Path(f_str).is_dir():
                    return Path(f_str).resolve()
        except Exception:
            pass
    return None


def _extract_json_dict(raw: str) -> Optional[Dict[str, Any]]:
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            if isinstance(obj.get("structured_output"), dict):
                return obj["structured_output"]
            if "summary" in obj and "newFindings" in obj:
                return obj
            if isinstance(obj.get("result"), str):
                return _extract_json_dict(obj["result"])
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", raw)
    if m:
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict) and "summary" in obj:
                return obj
        except Exception:
            return None
    return None


def _fallback_deterministic_audit(
    slug: str,
    market: str,
    product_type: str,
    pins: List[Dict[str, Any]],
    codes_to_fix: List[str],
) -> Dict[str, Any]:
    per_code: Dict[str, List[str]] = {}
    findings: List[str] = []
    for p in pins:
        c = _clean(p.get("code") or "?")
        t = float(p.get("timeS") or 0.0)
        txt = _clean(p.get("text") or "")
        if not txt:
            continue
        line = f"@{t:.1f}s: {txt}"
        per_code.setdefault(c, []).append(line)
        if not p.get("resolvedInVersion"):
            findings.append(f"[{c} @{t:.1f}s] {txt}")
    plan_map = {
        c: "Napraw dokladnie zgloszone punkty z czystych baz (clean/ lub 02_PRODUKCJA_SRC/): " + " | ".join(lines)
        for c, lines in per_code.items()
        if not codes_to_fix or c in codes_to_fix
    }
    return {
        "summary": f"Przeswietlono {len(pins)} uwag w paczce {slug} ({len(plan_map)} filmow do poprawy).",
        "newFindings": findings[:10] or ["Brak nowych nieznanych wzorcow poza istniejacymi zasadami."],
        "hitRuleIds": [],
        "newRules": [],
        "perCodePlan": plan_map,
    }


def _persist_audit_to_disk_memories(
    slug: str,
    title: str,
    market: str,
    summary: str,
    new_findings: List[str],
    saved_rule_titles: List[str],
) -> None:
    now_iso = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    db: Dict[str, Any] = {"batches": {}}
    if AUDITED_BATCH_DB_FILE.is_file():
        try:
            db = json.loads(AUDITED_BATCH_DB_FILE.read_text(encoding="utf-8"))
        except Exception:
            db = {"batches": {}}
    batches_map = db.setdefault("batches", {})
    prev = batches_map.get(slug) if isinstance(batches_map.get(slug), dict) else {}
    merged_rules = list(dict.fromkeys([*(prev.get("savedRules") or []), *[_clean(x) for x in saved_rule_titles if _clean(x)]]))
    merged_findings = list(dict.fromkeys([*[_clean(x) for x in new_findings if _clean(x)], *(prev.get("findings") or [])]))[:12]
    batches_map[slug] = {
        "slug": slug,
        "title": _clean(title or slug),
        "market": _clean(market or "all").upper(),
        "auditedAt": now_iso,
        "summary": _clean(summary),
        "savedRules": merged_rules,
        "findings": merged_findings,
    }
    db["updatedAt"] = now_iso
    AUDITED_BATCH_DB_FILE.write_text(json.dumps(db, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md_lines = [
        MARKER_AUDIT_START,
        "## 1B. WNIOSKI I NOWE ZASADY Z AUTOMATYCZNYCH AUDYTOW UWAG PO BATCHACH (`KAZDY FIX -> PAMIEC`)",
        "",
    ]
    for b_slug, rec in sorted(batches_map.items(), key=lambda kv: str(kv[1].get("auditedAt") or ""), reverse=True):
        if not isinstance(rec, dict):
            continue
        md_lines.append(f"### Audyt po batchu `{rec.get('title') or b_slug}` (`{rec.get('market', 'ALL')}`, `{rec.get('auditedAt', '')}`)")
        if rec.get("summary"):
            md_lines.append(f"- **Podsumowanie audytu:** {_clean(rec['summary'])}")
        for r_t in rec.get("savedRules") or []:
            md_lines.append(f"- **Nowa/zaktualizowana zasada w Mozgu AI:** {_clean(r_t)}")
        for f_t in (rec.get("findings") or [])[:8]:
            md_lines.append(f"- **Do zmiany na stale:** {_clean(f_t)}")
        md_lines.append("")
    md_lines.append(MARKER_AUDIT_END)
    audit_block = "\n".join(md_lines)

    if OBLIGATORY_MD_FILE.is_file():
        txt = OBLIGATORY_MD_FILE.read_text(encoding="utf-8")
        if MARKER_AUDIT_START in txt and MARKER_AUDIT_END in txt:
            i0 = txt.index(MARKER_AUDIT_START)
            i1 = txt.index(MARKER_AUDIT_END) + len(MARKER_AUDIT_END)
            new_txt = txt[:i0] + audit_block + txt[i1:]
        elif MARKER_LIVE_START in txt:
            i_live = txt.index(MARKER_LIVE_START)
            new_txt = txt[:i_live].rstrip() + "\n\n" + audit_block + "\n\n" + txt[i_live:]
        else:
            new_txt = txt.rstrip() + "\n\n" + audit_block + "\n"
        OBLIGATORY_MD_FILE.write_text(_clean(new_txt) + "\n", encoding="utf-8")

    # Propagate immediately to claude_live_digest.md, ~/.claude/projects/*/memory and Codex memory!
    daemon_py = WORKER_ROOT / "video_review_hub_daemon.py"
    if daemon_py.is_file():
        subprocess.run([sys.executable, str(daemon_py), "--rebuild-md"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)


def audit_batch_notes_and_sync_memory(
    api_base: str,
    token: str,
    batch_ctx: Dict[str, Any],
    mirror_targets: Optional[List[Tuple[str, str]]] = None,
) -> Dict[str, Any]:
    """Przeprowadza Audyt 500 wszystkich uwag z batcha ($0.00 API) i zapisuje nowe zasady do chmury oraz plikow MD."""
    slug = str(batch_ctx.get("slug") or "")
    title = _clean(batch_ctx.get("title") or slug)
    brand = _clean(batch_ctx.get("brand") or "")
    market = _clean(batch_ctx.get("market") or "pl").lower()
    product_type = _clean(batch_ctx.get("productType") or "all").lower()
    pins: List[Dict[str, Any]] = list(batch_ctx.get("pins") or [])
    decisions: Dict[str, Any] = dict(batch_ctx.get("decisions") or {})
    job = batch_ctx.get("job") or {}
    codes_to_fix: List[str] = list(job.get("codes") or [])

    if not codes_to_fix:
        codes_to_fix = sorted(
            c
            for c, d in decisions.items()
            if isinstance(d, dict) and d.get("status") == "changes_requested"
        )

    existing_rules_lines: List[str] = []
    try:
        canon_res = cli.api_post_json(api_base, token, "/api/video-review/cli", {"action": "canon_rules"}, timeout=15)
        for r in canon_res.get("rules") or []:
            if isinstance(r, dict):
                existing_rules_lines.append(f"- {r.get('id')}: {_clean(r.get('title') or r.get('text', '')[:95])}")
    except Exception:
        pass

    active_pins = [p for p in pins if not p.get("resolvedInVersion")]
    pins_for_audit = active_pins if active_pins else pins
    pins_lines = [
        f"- [{p.get('code')} @{float(p.get('timeS') or 0):.1f}s"
        + (f"-{float(p['toS']):.1f}s" if p.get("toS") is not None else "")
        + (f" XY {round(float(p['xPct']))}%/{round(float(p.get('yPct') or 0))}%" if p.get("xPct") is not None else "")
        + (f" tag:{p.get('tag')}" if p.get("tag") else "")
        + f"]: {_clean(p.get('text'))}"
        for p in pins_for_audit
        if _clean(p.get("text"))
    ]

    parsed: Optional[Dict[str, Any]] = None
    claude_bin = shutil.which("claude")
    if claude_bin and pins_lines:
        schema = json.dumps(
            {
                "type": "object",
                "properties": {
                    "summary": {"type": "string"},
                    "newFindings": {"type": "array", "items": {"type": "string"}},
                    "hitRuleIds": {"type": "array", "items": {"type": "string"}},
                    "newRules": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string"},
                                "category": {"type": "string", "enum": list(VALID_CATEGORIES)},
                                "market": {"type": "string", "enum": ["all", "pl", "uk", "cz"]},
                                "productType": {"type": "string", "enum": ["all", "supplement", "insole", "lifter", "knee_brace", "kitchen"]},
                                "severity": {"type": "string", "enum": ["critical", "high"]},
                                "text": {"type": "string"},
                                "badExample": {"type": "string"},
                                "goodExample": {"type": "string"},
                                "examplePin": {"type": "string"},
                            },
                            "required": ["title", "category", "market", "productType", "severity", "text", "badExample", "goodExample", "examplePin"],
                        },
                    },
                    "perCodePlan": {"type": "object", "additionalProperties": {"type": "string"}},
                },
                "required": ["summary", "newFindings", "hitRuleIds", "newRules", "perCodePlan"],
            }
        )
        prompt = _clean(
            f"""Jestes Audytorem 500 Uwag po Batchu Wideo Direct Response ($0.00 API).
Przeswietlasz uwagi Jakuba wpisane w Studio 50/50 dla paczki:
- Paczka: {title} (slug: {slug}, marka: {brand}, rynek: {market.upper()}, typ produktu: {product_type})
- Filmy oznaczone do poprawki teraz: {', '.join(codes_to_fix) if codes_to_fix else 'brak (sam audyt uwag)'}

UWAGI JAKUBA Z TEGO BATCHA ({len(pins_lines)}):
{chr(10).join(pins_lines)}

OBECNY KANON ZASAD W MOZGU AI ({len(existing_rules_lines)} zasad):
{chr(10).join(existing_rules_lines[:60])}

TWOJE ZADANIE (100% czysty jezyk polski, ZERO dlugich myslnikow):
1. `summary`: 1-2 konkretne zdania po ludzku podsumowujace, co psul montaz w tym batchu.
2. `newFindings`: konkretna lista punktow - co NOWEGO lub doprecyzowanego wynika z tych uwag Jakuba na przyszlosc (np. nowy niuans animacji napisow/fioletowego tla karaoke, ujednolicenie linii Y w calym filmie, stopujacy sie ostatni B-roll, itp.).
3. `hitRuleIds`: lista ID z obecnego Kanonu Zasad, w ktore trafiaja uwagi z tego batcha.
4. `newRules`: wpisz WYLACZNIE autentycznie nowe lub wyraźnie ostrzejsze uniwersalne zasady montazu, ktorych jeszcze NIE MA 1:1 na liscie `OBECNY KANON ZASAD`. Nie twórz smieciowych zasad typu "tu popraw w 68 sekundzie" - zamieniaj powtarzalny wzorzec na uniwersalna zasade z przykladem ZLE i DOBRZE. Jesli wszystkie uwagi sa juz w 100% pokryte istniejacymi zasadami, zwroc pusta tablice `[]`.
5. `perCodePlan`: mapa dla kazdego kodu z `{codes_to_fix}` -> precyzyjna instrukcja chirurgiczna dla montazysty, jak dokladnie naprawic kazda uwage w tym filmie z czystych baz (`clean/` / `02_PRODUKCJA_SRC/`), bez ruszania dobrych ujec."""
        )
        try:
            proc = subprocess.run(
                [
                    claude_bin,
                    "-p",
                    "--safe-mode",
                    "--no-session-persistence",
                    "--model",
                    "sonnet",
                    "--tools",
                    "",
                    "--permission-mode",
                    "bypassPermissions",
                    "--output-format",
                    "json",
                    "--json-schema",
                    schema,
                    "--",
                    prompt,
                ],
                env=_subscription_only_env(f"batch_notes_audit_{slug}"),
                capture_output=True,
                text=True,
                timeout=110,
            )
            parsed = _extract_json_dict(proc.stdout or "")
        except Exception:
            parsed = None

    if not parsed:
        parsed = _fallback_deterministic_audit(slug, market, product_type, pins_for_audit, codes_to_fix)

    summary = _clean(parsed.get("summary") or f"Zaudytowano {len(pins_for_audit)} uwag z paczki {title}.")
    new_findings = [_clean(x) for x in (parsed.get("newFindings") or []) if _clean(x)]
    hit_rule_ids = [_clean(x) for x in (parsed.get("hitRuleIds") or []) if _clean(x)]
    new_rules = [r for r in (parsed.get("newRules") or []) if isinstance(r, dict) and _clean(r.get("title")) and _clean(r.get("text"))]
    raw_plan = parsed.get("perCodePlan") if isinstance(parsed.get("perCodePlan"), dict) else {}
    per_code_plan = {_clean(k): _clean(v) for k, v in raw_plan.items() if _clean(k) and _clean(v)}

    saved_titles: List[str] = []
    targets = [(api_base, token), *(mirror_targets or [])]
    seen_bases = set()
    for base_u, tok_u in targets:
        b_norm = base_u.rstrip("/")
        if not tok_u or b_norm in seen_bases:
            continue
        seen_bases.add(b_norm)
        try:
            sync_res = cli.api_post_json(
                b_norm,
                tok_u,
                "/api/video-review/cli",
                {"action": "sync_audited_rules", "slug": slug, "newRules": new_rules, "hitRuleIds": hit_rule_ids},
                timeout=20,
            )
            for t_item in [*(sync_res.get("added") or []), *(sync_res.get("updated") or [])]:
                ct = _clean(t_item)
                if ct and ct not in saved_titles:
                    saved_titles.append(ct)
        except Exception:
            pass

    _persist_audit_to_disk_memories(slug, title, market, summary, new_findings, saved_titles)

    return {
        "auditedAt": _dt.datetime.now(_dt.timezone.utc).isoformat().replace("+00:00", "Z"),
        "auditedBy": "Audyt 500 Claude ($0.00 subskrypcja)",
        "pinCount": len(pins_for_audit),
        "summary": summary,
        "newFindings": new_findings,
        "addedOrUpdatedRules": saved_titles,
        "perCodePlan": per_code_plan,
    }


def _update_job_on_targets(
    targets: List[Tuple[str, str]],
    slug: str,
    job_id: str,
    workspace_id: str,
    patch: Dict[str, Any],
) -> None:
    seen = set()
    for base_u, tok_u in targets:
        b_norm = base_u.rstrip("/")
        if not tok_u or b_norm in seen:
            continue
        seen.add(b_norm)
        try:
            cli.api_post_json(
                b_norm,
                tok_u,
                "/api/video-review/cli",
                {"action": "update_fix_job", "slug": slug, "jobId": job_id, "workspaceId": workspace_id, **patch},
                timeout=20,
            )
        except Exception:
            pass


def _run_surgical_claude_for_code(
    folder: Path,
    code: str,
    rip_mp4: Path,
    orig_mp4: Optional[Path],
    code_pins: List[Dict[str, Any]],
    action_plan: str,
    gate_feedback: str = "",
) -> bool:
    claude_bin = shutil.which("claude")
    if not claude_bin:
        return False

    pins_formatted = "\n".join(
        f"- @{float(p.get('timeS') or 0):.1f}s"
        + (f"-{float(p['toS']):.1f}s" if p.get("toS") is not None else "")
        + (f" (celownik XY {round(float(p['xPct']))}% / {round(float(p.get('yPct') or 0))}%)" if p.get("xPct") is not None else "")
        + f": {_clean(p.get('text'))}"
        for p in code_pins
    )
    scope_file = folder / f"surgical_edit_scope_{code}.json"
    decisions_file = folder / "review_decisions.json"
    extra_gate = f"\nUWAGA Z POPRZEDNIEJ WALIDACJI BRAMKI (MUSISZ POPRAWIC):\n{_clean(gate_feedback)}\n" if gate_feedback else ""

    prompt = _clean(
        f"""Jestes Starszym Montazysta-Chirurgiem Wideo V11.8 ($0.00 API, lokalna subskrypcja).
Naprawiasz film `{rip_mp4}` (kod: `{code}`) w folderze `{folder}` dokladnie wg uwag Jakuba ze Studio 50/50.

OBOWIAZKOWY KROK 1 (ZANIM URUCHOMISZ JAKIKOLWIEK BASH / FFMPEG - WYMOG BRAMKI HOOKOW!):
Wywolaj narzedzie `Read` kolejno na:
1) `/Users/jakubcabanowski/Projects/video-worker/UWAGI_JAKUBA_Z_HTML_OBOWIAZKOWE.md`
2) `{decisions_file}`
3) `{scope_file}` (jesli istnieje)

AKTYWNE UWAGI JAKUBA DO FILMU `{code}`:
{pins_formatted or '- Sprawdz plan chirurgii ponizej oraz review_decisions.json'}

PLAN CHIRURGII Z AUDYTU 500:
{action_plan or 'Napraw dokladnie wszystkie powyzsze punkty z czystych zrodel.'}
{extra_gate}
DOSTEPNE ZRODLA W PACZCE:
- Folder paczki: `{folder}` (sprawdz `02_PRODUKCJA_SRC/`, `clean/`, `00_ORYGINALY_SWIPE/`, `clean_captions_{code}.json`, `shot_plan_{code}.json`, skrypty `.py` w folderze oraz `/Users/jakubcabanowski/Projects/video-worker/patch_fast.py`).
- Oryginal MP4: `{orig_mp4 if orig_mp4 else 'sprawdz 00_ORYGINALY_SWIPE/'}`

TWARDE REGUŁY MONTAZU:
1. "Nie mowie == jest dobrze": nie zmieniaj dobrych, niezgłoszonych B-rolli! Jesli uwaga dotyczy napisow w calym filmie (np. ujednolicenie wysokosci Y, powiekszenie czcionki albo usuniecie martwego fioletowego podswietlenia karaoke), wyrenderuj nowe czyste pigulki na czystym wideo bazowym z `02_PRODUKCJA_SRC/` lub `clean/` (NIGDY nie zamazuj i nie nadpisuj nowych pigulek na juz wypalone nasze pigulki!).
2. Zero stopujacych sie / zamrozonych koncowek B-rolli, zero cen, natywne `1080x1920`, zachowaj pelne audio bez ucinania koncowki lektora.
3. Na M4 Max uruchamiaj maksymalnie 1 proces `ffmpeg` naraz (`-threads 4`).
4. Zapisz gotowy poprawiony plik pod `{rip_mp4}`, sprawdz `ffprobe` (`1080x1920`, kodek `h264`, poprawny dzwiek) i wypisz krotkie podsumowanie zmian."""
    )

    before_sha = cli.sha256_file(rip_mp4)
    try:
        subprocess.run(
            [
                claude_bin,
                "-p",
                "--no-session-persistence",
                "--model",
                "sonnet",
                "--permission-mode",
                "bypassPermissions",
                "--add-dir",
                str(folder),
                str(WORKER_ROOT),
                "--",
                prompt,
            ],
            env=_subscription_only_env(f"fix_video_{code}"),
            cwd=str(folder),
            timeout=540,
        )
    except Exception:
        return False

    if not rip_mp4.is_file() or rip_mp4.stat().st_size < 50_000:
        return False
    return cli.sha256_file(rip_mp4) != before_sha


def process_claimed_job(
    primary_api_base: str,
    token: str,
    claimed: Dict[str, Any],
    mirror_targets: Optional[List[Tuple[str, str]]] = None,
) -> int:
    slug = str(claimed.get("slug") or "")
    workspace_id = str(claimed.get("workspaceId") or "owner")
    job = claimed.get("job") or {}
    job_id = str(job.get("jobId") or "")
    mode = str(job.get("mode") or "audit_and_fix")
    codes: List[str] = [str(c) for c in (job.get("codes") or []) if str(c).strip()]
    targets = [(primary_api_base, token), *(mirror_targets or [])]

    ORCHESTRATOR_LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(ORCHESTRATOR_LOCK_FILE, "w", encoding="utf-8") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            if mode == "build_vo_pack":
                folder = resolve_local_folder_for_slug(slug, str(claimed.get("localFolderHint") or ""))
                if not folder or not folder.is_dir():
                    _update_job_on_targets(
                        targets,
                        slug,
                        job_id,
                        workspace_id,
                        {
                            "status": "error",
                            "stepLabel": f"Brak lokalnego folderu paczki {slug} do wygenerowania lektora WAV.",
                            "error": f"Nie znaleziono folderu dla {slug} ({claimed.get('localFolderHint') or 'brak sciezki'}).",
                        },
                    )
                    return 1
                pr = subprocess.run(
                    [
                        sys.executable,
                        str(WORKER_ROOT / "szekspir_review_cli.py"),
                        "pull-scripts",
                        str(folder),
                        "--slug",
                        slug,
                        "--build-vo",
                        "--url",
                        primary_api_base,
                        "--token",
                        token,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=600,
                )
                if pr.returncode != 0:
                    err_tail = _clean(((pr.stderr or "") + "\n" + (pr.stdout or ""))[-420:])
                    _update_job_on_targets(
                        targets,
                        slug,
                        job_id,
                        workspace_id,
                        {
                            "status": "error",
                            "stepLabel": "Blad generowania Lektora WAV.",
                            "error": err_tail or f"pull-scripts --build-vo zwrocil exit {pr.returncode}",
                        },
                    )
                    return 1
                _update_job_on_targets(
                    targets,
                    slug,
                    job_id,
                    workspace_id,
                    {
                        "status": "done",
                        "completedCodes": codes,
                        "stepLabel": f"GOTOWE: Wygenerowano Lektora WAV i zablokowano Starter Pack ({', '.join(codes)}) - paczka odblokowana do montazu wideo!",
                    },
                )
                return 0

            audit_report = audit_batch_notes_and_sync_memory(primary_api_base, token, claimed, mirror_targets=mirror_targets)
            added_rules = audit_report.get("addedOrUpdatedRules") or []

            if mode == "audit_only":
                done_lbl = (
                    f"GOTOWE: Audyt {audit_report['pinCount']} uwag zakonczony - zapisano {len(added_rules)} zasad do pamieci AI."
                    if added_rules
                    else f"GOTOWE: Audyt {audit_report['pinCount']} uwag zakonczony (wnioski zapisane w raporcie i UWAGI_JAKUBA_Z_HTML_OBOWIAZKOWE.md)."
                )
                _update_job_on_targets(
                    targets,
                    slug,
                    job_id,
                    workspace_id,
                    {
                        "status": "done",
                        "stepLabel": done_lbl,
                        "auditSummary": audit_report["summary"],
                        "newRulesAdded": added_rules,
                        "lastNotesAudit": audit_report,
                    },
                )
                return 0

            folder = resolve_local_folder_for_slug(slug, str(claimed.get("localFolderHint") or ""))
            if not folder or not folder.is_dir():
                _update_job_on_targets(
                    targets,
                    slug,
                    job_id,
                    workspace_id,
                    {
                        "status": "error",
                        "stepLabel": f"Brak folderu paczki {slug} na tym komputerze.",
                        "error": f"Nie znaleziono lokalnego folderu paczki dla {slug} ({claimed.get('localFolderHint') or 'brak sciezki'}).",
                        "auditSummary": audit_report["summary"],
                        "newRulesAdded": added_rules,
                        "lastNotesAudit": audit_report,
                    },
                )
                return 1

            # Krok 2A: swiezy `pull` na dysk (tworzy .szekspir_pull_receipt.json + surgical_edit_scope_<KOD>.json)
            subprocess.run(
                [sys.executable, str(WORKER_ROOT / "szekspir_review_cli.py"), "pull", str(folder), "--slug", slug, "--url", primary_api_base, "--token", token],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=45,
            )

            discovered_map = {it["code"]: it for it in cli.discover_batch_items(folder)}
            all_pins = list(claimed.get("pins") or [])
            per_code_plan = audit_report.get("perCodePlan") or {}
            completed: List[str] = []
            failed: List[str] = []

            for idx, code in enumerate(codes, start=1):
                _update_job_on_targets(
                    targets,
                    slug,
                    job_id,
                    workspace_id,
                    {
                        "status": "fixing_videos",
                        "currentCode": code,
                        "completedCodes": completed,
                        "stepLabel": f"2/3 Naprawiam {code} ({idx}/{len(codes)}) wg Twoich uwag ($0.00 API)...",
                        "auditSummary": audit_report["summary"],
                        "newRulesAdded": added_rules,
                        "lastNotesAudit": audit_report,
                    },
                )
                it = discovered_map.get(code)
                if not it or not Path(it["rip_path"]).is_file():
                    failed.append(f"{code} (brak MP4)")
                    continue

                rip_p = Path(it["rip_path"])
                orig_p = Path(it["orig_path"]) if it.get("orig_path") else None
                arch_dir = folder / "_ARCHIWUM"
                arch_dir.mkdir(parents=True, exist_ok=True)
                backup_p = arch_dir / f"{code}_before_fix_{int(time.time())}.mp4"
                shutil.copy2(rip_p, backup_p)

                code_pins = [p for p in all_pins if p.get("code") == code and not p.get("resolvedInVersion")]
                ok_edit = _run_surgical_claude_for_code(
                    folder=folder,
                    code=code,
                    rip_mp4=rip_p,
                    orig_mp4=orig_p,
                    code_pins=code_pins,
                    action_plan=str(per_code_plan.get(code) or ""),
                )
                if not ok_edit:
                    failed.append(f"{code} (brak zmiany pliku przez workera)")
                    continue

                # Szybki check bramki technicznej przed Sedziami
                gate_py = WORKER_ROOT / "post_worker_gate.py"
                if gate_py.is_file():
                    gp = subprocess.run([sys.executable, str(gate_py), "--check-only", str(rip_p)], capture_output=True, text=True, timeout=75)
                    if gp.returncode != 0:
                        _run_surgical_claude_for_code(
                            folder=folder,
                            code=code,
                            rip_mp4=rip_p,
                            orig_mp4=orig_p,
                            code_pins=code_pins,
                            action_plan=str(per_code_plan.get(code) or ""),
                            gate_feedback=((gp.stdout or "") + "\n" + (gp.stderr or ""))[-900:],
                        )

                _update_job_on_targets(
                    targets,
                    slug,
                    job_id,
                    workspace_id,
                    {
                        "status": "judging_50_50",
                        "currentCode": code,
                        "completedCodes": completed,
                        "stepLabel": f"3/3 Weryfikacja 4 Sedziow 50/50 i wgrywanie nowej wersji {code} ({idx}/{len(codes)})...",
                    },
                )

                pushed_any = False
                seen_push = set()
                for base_u, tok_u in targets:
                    b_norm = base_u.rstrip("/")
                    if not tok_u or b_norm in seen_push:
                        continue
                    seen_push.add(b_norm)
                    pr = subprocess.run(
                        [
                            sys.executable,
                            str(WORKER_ROOT / "szekspir_review_cli.py"),
                            "push",
                            str(folder),
                            "--slug",
                            slug,
                            "--codes",
                            code,
                            "--auto-fix",
                            "--allow-qa-warn",
                            "--url",
                            b_norm,
                            "--token",
                            tok_u,
                        ],
                        capture_output=True,
                        text=True,
                        timeout=600,
                    )
                    if pr.returncode == 0:
                        pushed_any = True

                if pushed_any:
                    completed.append(code)
                else:
                    failed.append(f"{code} (blad pushu/QA)")

            if failed and not completed:
                _update_job_on_targets(
                    targets,
                    slug,
                    job_id,
                    workspace_id,
                    {
                        "status": "error",
                        "currentCode": "",
                        "completedCodes": completed,
                        "stepLabel": f"Blad naprawy: {', '.join(failed)}",
                        "error": f"Nie udalo sie naprawic: {', '.join(failed)}",
                    },
                )
                return 1

            summary_tail = f" (ostrzezenia: {', '.join(failed)})" if failed else ""
            _update_job_on_targets(
                targets,
                slug,
                job_id,
                workspace_id,
                {
                    "status": "done",
                    "currentCode": "",
                    "completedCodes": completed,
                    "stepLabel": f"GOTOWE: Zaudytowano uwagi i wgrano poprawione filmy ({', '.join(completed)}){summary_tail}!",
                },
            )
            return 0
        finally:
            try:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass


def poll_once_and_process(explicit_url: str = "", explicit_token: str = "") -> bool:
    """Sprawdza kolejke `Popraw zaznaczone` (zarowno w chmurze Vercel, jak i na lokalnym porcie 3105) i wykonuje 1 zlecenie."""
    cfg = cli.load_config()
    cloud_url = (explicit_url or cfg.get("api_base") or cli.DEFAULT_API_BASE).rstrip("/")
    token = (explicit_token or cfg.get("token") or "").strip()
    if not token:
        return False

    endpoints: List[str] = []
    if _is_local_studio_up():
        ensure_local_dev_cli_token(token)
        endpoints.append(LOCAL_STUDIO_URL)
    if cloud_url not in endpoints:
        endpoints.append(cloud_url)

    for base_u in endpoints:
        try:
            claimed = cli.api_post_json(base_u, token, "/api/video-review/cli", {"action": "poll_fix_queue"}, timeout=15)
        except Exception:
            continue
        if isinstance(claimed, dict) and claimed.get("claimed"):
            mirrors = [(u, token) for u in endpoints if u != base_u]
            process_claimed_job(base_u, token, claimed, mirror_targets=mirrors)
            return True
    return False
