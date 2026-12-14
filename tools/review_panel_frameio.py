#!/usr/bin/env python3
"""Wbudowany panel recenzji wideo a'la Frame.io dla podgladow 50/50 index.html (V11.8 Hardened po Audycie 500).

Zabezpieczenia z Podwojnego Audytu 500:
1. Lokalny token bezpieczenstwa (`review_hub_token.txt`) wstrzykiwany do HTML (obce strony w Chrome nie maja dostepu do 127.0.0.1:8799).
2. Per-item delta sync (`mode: "delta"`, `delta_code`) + `init_merge` na starcie i `visibilitychange`/`storage` - starsza otwarta karta
   w Chrome nigdy nie nadpisze pusta tablica uwag dodanych w innych filmach!
3. Ochrona zatwierdzen: zmiana `?v=<mtime>` resetuje tylko `fx` (`Do poprawki`), a ZACHOWUJE `ok` (`Zatwierdzone - NIE RUSZAC`).
4. Limit `prev_pins <= 20` i brak `keepalive: true` na zwyklych zapisach (brak limitu 64 KB w Chrome + automatyczny retry).
"""
import json as _json
import secrets
import sys
from pathlib import Path

MARKER_START = "<!-- AGY_FRAMEIO_REVIEW_START -->"
MARKER_END = "<!-- AGY_FRAMEIO_REVIEW_END -->"
TOKEN_FILE = Path.home() / ".local/share/video_engine_v10/review_hub_token.txt"


def _load_or_create_token() -> str:
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    if TOKEN_FILE.is_file():
        t = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if len(t) >= 32:
            return t
    t = secrets.token_hex(24)
    TOKEN_FILE.write_text(t + "\n", encoding="utf-8")
    TOKEN_FILE.chmod(0o600)
    return t


REVIEW_SNIPPET = r"""<!-- AGY_FRAMEIO_REVIEW_START -->
<style>
.agy-rv-top{position:sticky;top:0;z-index:999;background:rgba(13,17,23,.96);backdrop-filter:blur(8px);border-bottom:1px solid #30363d;padding:10px 14px;margin:0 auto 16px;max-width:1180px;border-radius:0 0 12px 12px;display:flex;flex-wrap:wrap;gap:8px;align-items:center;font-size:13px;color:#e6edf3}
.agy-rv-stat{font-weight:700;margin-right:4px;font-variant-numeric:tabular-nums}
.agy-rv-stat .ok{color:#3fb950}.agy-rv-stat .fx{color:#d29922}.agy-rv-stat .rj{color:#f85149}
.agy-rv-sync{font-size:11.5px;padding:3px 8px;border-radius:999px;background:#16291d;color:#3fb950;border:1px solid #2ea043;font-weight:600}
.agy-rv-sync.off{background:#2d1f14;color:#d29922;border-color:#9e6a03}
.agy-rv-top button,.agy-rv-box button{background:#21262d;color:#e6edf3;border:1px solid #30363d;border-radius:7px;padding:6px 10px;font-size:12.5px;font-weight:600;cursor:pointer}
.agy-rv-top button:hover,.agy-rv-box button:hover{filter:brightness(1.12)}
.agy-rv-top .b-fix{background:#9e6a03;border-color:#bb8009;color:#fff}
.agy-rv-top .b-meta{background:#1f883d;border-color:#2ea043;color:#fff}
.agy-rv-top .flt.on{background:#1f6feb;border-color:#388bfd;color:#fff}
.agy-rv-box{margin-top:10px;padding:10px 12px;background:#0d1117;border:1px solid #30363d;border-radius:10px}
.agy-rv-row{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.agy-rv-box .st-ok.on{background:#1f883d;border-color:#2ea043;color:#fff}
.agy-rv-box .st-fx.on{background:#9e6a03;border-color:#bb8009;color:#fff}
.agy-rv-box .st-rj.on{background:#b62324;border-color:#da3633;color:#fff}
.agy-rv-in{background:#161b22;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:6px 8px;font-size:13px}
.agy-rv-t{width:68px;font-variant-numeric:tabular-nums}
.agy-rv-note{flex:1 1 220px}
.agy-rv-pins{margin-top:8px;display:flex;flex-direction:column;gap:5px}
.agy-rv-pin{display:flex;gap:8px;align-items:center;background:#161b22;border:1px solid #262c36;border-radius:7px;padding:5px 8px;font-size:13px}
.agy-rv-pin .jump{background:#1f6feb;border:0;color:#fff;padding:3px 8px;border-radius:5px;font-variant-numeric:tabular-nums}
.agy-rv-pin .del{margin-left:auto;background:transparent;border:0;color:#8b949e;padding:2px 6px}
.card.agy-st-ok{outline:2px solid #2ea043}
.card.agy-st-fx{outline:2px solid #d29922}
.card.agy-st-rj{opacity:.48;outline:1px dashed #da3633}
.agy-toast{position:fixed;bottom:18px;right:18px;z-index:9999;background:#1f883d;color:#fff;padding:10px 16px;border-radius:8px;font-weight:700;font-size:13px;display:none;box-shadow:0 6px 20px rgba(0,0,0,.45)}
</style>
<div class="agy-toast" id="agyToast"></div>
<script>
(function(){
 if(window.__AGY_FRAMEIO_INIT__)return;window.__AGY_FRAMEIO_INIT__=true;
 const FOLDER_ID=__AGY_FOLDER_ID__||((document.title||"")+"::"+location.host+location.pathname);
 const HUB_TOKEN=__AGY_HUB_TOKEN__||"";
 const HUB_URL="http://127.0.0.1:8799";
 const KEY="agy_rv_v2::"+FOLDER_ID;
 let DB={};try{DB=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){DB={}}
 const setSyncBadge=(ok,txt)=>{
  const b=document.getElementById("agySyncBadge");
  if(!b)return;
  b.classList.toggle("off",!ok);
  b.textContent=txt;
 };
 const fmtS=t=>{const x=Math.max(0,Number(t)||0),m=Math.floor(x/60),s=(x-60*m).toFixed(1);return m+":"+(s<10?"0":"")+s};
 const parseS=v=>{const s=String(v||"").trim().replace(",",".");if(!s)return null;if(s.includes(":")){const p=s.split(":");return Math.max(0,(parseFloat(p[0])||0)*60+(parseFloat(p[1])||0))}const n=parseFloat(s);return isNaN(n)?null:Math.max(0,n)};
 const toast=msg=>{const el=document.getElementById("agyToast");if(!el)return;el.textContent=msg;el.style.display="block";clearTimeout(el._t);el._t=setTimeout(()=>{el.style.display="none"},2600)};
 const copyTxt=async(txt,okMsg)=>{try{await navigator.clipboard.writeText(txt);toast(okMsg)}catch(e){const ta=document.createElement("textarea");ta.value=txt;document.body.appendChild(ta);ta.select();document.execCommand("copy");ta.remove();toast(okMsg)}};

 const cards=[...document.querySelectorAll(".card")];
 if(!cards.length)return;

 const topBar=document.createElement("div");
 topBar.className="agy-rv-top";
 topBar.innerHTML=`
  <span class="agy-rv-stat" id="agyStat"></span>
  <span class="agy-rv-sync" id="agySyncBadge" title="Kazda uwaga od razu zapisuje sie na dysku dla Claude i Gemini">Pamiec AI: laczenie...</span>
  <button type="button" class="flt on" data-f="all">Wszystkie</button>
  <button type="button" class="flt" data-f="fx">Do poprawki</button>
  <button type="button" class="flt" data-f="ok">Zatwierdzone</button>
  <button type="button" class="b-fix" id="agyCopyFix">Kopiuj poprawki (sekundy)</button>
  <button type="button" class="b-meta" id="agyCopyMeta">Kopiuj zatwierdzone na Mete (wylaczone)</button>
  <button type="button" id="agyExportJson">Pobierz JSON</button>
  <button type="button" id="agyResetAll" title="Wyczysc decyzje w tej paczce">Reset</button>`;
 document.body.insertBefore(topBar,document.body.firstChild);

 let curFilter="all";
 const items=[];
 let oldV1={};try{oldV1=JSON.parse(localStorage.getItem("agy_rv_v1::/index.html")||"{}")}catch(e){oldV1={}}

 const applyServerSnapshot=(svItems)=>{
  if(!svItems||typeof svItems!=="object")return;
  let changed=false;
  items.forEach(it=>{
   const sv=svItems[it.code];
   if(!sv||typeof sv!=="object")return;
   const cur=DB[it.code]||{};
   const svVer=sv.ver||"";
   if(!it.ver||!svVer||svVer===it.ver){
    if(JSON.stringify(cur.pins||[])!==JSON.stringify(sv.pins||[])||(cur.status||"")!==(sv.status||"")){
     DB[it.code]={...cur,...sv,ver:it.ver||svVer,prev_pins:(sv.prev_pins||cur.prev_pins||[]).slice(-20)};
     changed=true;
    }
   }else if(sv.status==="ok"&&cur.status!=="fx"){
    DB[it.code]={...cur,status:"ok",approved_ver:sv.approved_ver||svVer};
    changed=true;
   }
  });
  if(changed){
   try{localStorage.setItem(KEY,JSON.stringify(DB))}catch(e){}
   refreshTop();
  }
 };

 const syncWithHub=(mode,deltaCode,explicitClear,attempt)=>{
  const tryNum=attempt||0;
  const sendItems=(mode==="delta"&&deltaCode&&DB[deltaCode])?{[deltaCode]:DB[deltaCode]}:DB;
  const body=JSON.stringify({
   token:HUB_TOKEN,
   folder:FOLDER_ID,
   url:location.href,
   mode:mode||"delta",
   delta_code:deltaCode||"",
   explicit_clear:!!explicitClear,
   items:sendItems
  });
  fetch(HUB_URL+"/__agy_save_review",{method:"POST",headers:{"Content-Type":"application/json","X-AGY-Token":HUB_TOKEN},body})
   .then(r=>r.ok?r.json():Promise.reject(r.status))
   .then(d=>{
    if(d&&d.ok){
     if(d.items)applyServerSnapshot(d.items);
     setSyncBadge(true,"Zapisano w pamieci Claude/Gemini");
    }else{
     throw new Error("not ok");
    }
   })
   .catch(()=>{
    if(tryNum<2){
     setTimeout(()=>syncWithHub(mode,deltaCode,explicitClear,tryNum+1),tryNum===0?450:1500);
    }else{
     setSyncBadge(false,"Zapis lokalny (hub offline)");
    }
   });
 };

 const saveDelta=(code,explicitClear)=>{
  if(DB[code]&&Array.isArray(DB[code].prev_pins)&&DB[code].prev_pins.length>20){
   DB[code].prev_pins=DB[code].prev_pins.slice(-20);
  }
  try{localStorage.setItem(KEY,JSON.stringify(DB))}catch(e){}
  syncWithHub("delta",code,!!explicitClear,0);
 };

 cards.forEach((c,idx)=>{
  const vids=[...c.querySelectorAll("video")];
  const rVid=c.querySelector("video.r,video.R")||vids[1]||vids[0];
  const oVid=c.querySelector("video.o,video.L")||(vids.length>1?vids[0]:null);
  if(!rVid)return;
  const fullSrc=rVid.getAttribute("src")||rVid.querySelector("source")?.getAttribute("src")||"";
  const srcRaw=fullSrc.split("?")[0];
  const vTag=fullSrc.split("?")[1]||"";
  const fileName=decodeURIComponent(srcRaw.split("/").pop()||("VID_"+(idx+1)+".mp4"));
  const hTxt=(c.querySelector("h2,h3")?.textContent||"").trim();
  const mCode=fileName.replace(/\.mp4$/i,"")||(hTxt.match(/\b([A-Z]{2,4}-\d{2,5})\b/)||[])[1]||("AD_"+(idx+1));
  if(!DB[mCode])DB[mCode]={status:"",file:fileName,ver:vTag,pins:[],prev_pins:[]};
  if(oldV1[mCode]&&(oldV1[mCode].pins||[]).length&&!(DB[mCode].prev_pins||[]).length&&!(DB[mCode].pins||[]).length){
   DB[mCode].prev_pins=(oldV1[mCode].pins||[]).slice(-20);
  }
  if(vTag&&DB[mCode].ver&&DB[mCode].ver!==vTag){
   DB[mCode].prev_pins=[...(DB[mCode].prev_pins||[]),...(DB[mCode].pins||[])].slice(-20);
   DB[mCode].pins=[];
   // CRITICAL FIX (Audyt 500 #3): keep `ok` approval across ?v= refreshes; only clear `fx`!
   if(DB[mCode].status==="fx")DB[mCode].status="";
  }
  DB[mCode].file=fileName;
  if(vTag)DB[mCode].ver=vTag;

  const seekBoth=sec=>{
   const t=Math.max(0,Math.min(rVid.duration||1e9,sec));
   rVid.currentTime=t;
   const rng=c.querySelector('input[type="range"]');
   if(rng){rng.value=t;rng.dispatchEvent(new Event("input",{bubbles:true}))}
   else if(oVid&&c.dataset.knots){
    try{const k=JSON.parse(c.dataset.knots);let ot=t;if(k.length){if(t<=k[0][1])ot=k[0][0];else{ot=k[k.length-1][0];for(let i=0;i<k.length-1;i++){const[a0,b0]=k[i],[a1,b1]=k[i+1];if(t<=b1){ot=a0+(a1-a0)*(t-b0)/Math.max(1e-6,b1-b0);break}}}}oVid.currentTime=ot}catch(e){}
   }
  };

  const box=document.createElement("div");
  box.className="agy-rv-box";
  box.innerHTML=`
   <div class="agy-rv-row">
    <button type="button" class="st-ok" data-st="ok">Zatwierdz</button>
    <button type="button" class="st-fx" data-st="fx">Do poprawki</button>
    <button type="button" class="st-rj" data-st="rj">Odrzuc</button>
    <button type="button" class="grab">Zlap sekunde</button>
    <input type="text" class="agy-rv-in agy-rv-t t0" placeholder="Od (s)">
    <input type="text" class="agy-rv-in agy-rv-t t1" placeholder="Do (opcj.)">
    <input type="text" class="agy-rv-in agy-rv-note" placeholder="Wpisz co poprawic w tej sekundzie i wcisnij Enter...">
    <button type="button" class="add-pin">+ Dodaj uwage</button>
   </div>
   <div class="agy-rv-pins"></div>`;
  const scrubEl=c.querySelector('input[type="range"],.ctl,.bar');
  if(scrubEl&&scrubEl.parentNode===c)scrubEl.insertAdjacentElement("afterend",box);
  else c.appendChild(box);

  const t0In=box.querySelector(".t0"),t1In=box.querySelector(".t1"),noteIn=box.querySelector(".agy-rv-note"),pinsEl=box.querySelector(".agy-rv-pins");

  const renderCard=()=>{
   const st=DB[mCode].status||"";
   c.classList.toggle("agy-st-ok",st==="ok");
   c.classList.toggle("agy-st-fx",st==="fx");
   c.classList.toggle("agy-st-rj",st==="rj");
   box.querySelectorAll("[data-st]").forEach(b=>b.classList.toggle("on",b.dataset.st===st));
   pinsEl.innerHTML="";
   (DB[mCode].pins||[]).forEach((p,pi)=>{
    const row=document.createElement("div");
    row.className="agy-rv-pin";
    const spanLbl=p.t1!=null&&p.t1>p.t0?`${fmtS(p.t0)} - ${fmtS(p.t1)}`:fmtS(p.t0);
    row.innerHTML=`<button type="button" class="jump" title="Przewin do tej sekundy">&#9654; ${spanLbl}</button><span></span><button type="button" class="del" title="Usun uwage">&#10005;</button>`;
    row.querySelector("span").textContent=p.note;
    row.querySelector(".jump").onclick=()=>{rVid.pause();if(oVid)oVid.pause();seekBoth(p.t0)};
    row.querySelector(".del").onclick=()=>{
     DB[mCode].pins.splice(pi,1);
     if(!DB[mCode].pins.length&&DB[mCode].status==="fx")DB[mCode].status="";
     saveDelta(mCode,true);renderCard();refreshTop();
    };
    pinsEl.appendChild(row);
   });
   if(curFilter==="all")c.style.display="";
   else c.style.display=(st===curFilter)?"":"none";
  };

  box.querySelectorAll("[data-st]").forEach(b=>b.onclick=()=>{
   DB[mCode].status=(DB[mCode].status===b.dataset.st)?"":b.dataset.st;
   saveDelta(mCode,false);renderCard();refreshTop();
  });
  box.querySelector(".grab").onclick=()=>{
   rVid.pause();if(oVid)oVid.pause();
   const cur=Number((rVid.currentTime||0).toFixed(1));
   if(!t0In.value)t0In.value=cur;
   else if(!t1In.value&&cur>parseFloat(t0In.value))t1In.value=cur;
   else{t0In.value=cur;t1In.value=""}
   noteIn.focus();
  };
  noteIn.addEventListener("focus",()=>{
   if(!rVid.paused){rVid.pause();if(oVid)oVid.pause()}
   if(!t0In.value)t0In.value=Number((rVid.currentTime||0).toFixed(1));
  });
  const addPin=()=>{
   const txt=noteIn.value.trim();
   if(!txt){toast("Wpisz tresc uwagi");return}
   const s0=parseS(t0In.value)!=null?parseS(t0In.value):Number((rVid.currentTime||0).toFixed(1));
   const s1=parseS(t1In.value);
   DB[mCode].pins.push({t0:Number(s0.toFixed(2)),t1:(s1!=null&&s1>s0)?Number(s1.toFixed(2)):null,note:txt});
   DB[mCode].status="fx";
   t0In.value="";t1In.value="";noteIn.value="";
   saveDelta(mCode,false);renderCard();refreshTop();
  };
  box.querySelector(".add-pin").onclick=addPin;
  noteIn.addEventListener("keydown",ev=>{if(ev.key==="Enter"){ev.preventDefault();addPin()}});

  items.push({code:mCode,file:fileName,ver:vTag,render:renderCard});
 });

 function refreshTop(){
  let nOk=0,nFx=0,nRj=0,nPins=0;
  items.forEach(it=>{
   const d=DB[it.code]||{};
   if(d.status==="ok")nOk++;else if(d.status==="fx")nFx++;else if(d.status==="rj")nRj++;
   nPins+=(d.pins||[]).length;
  });
  document.getElementById("agyStat").innerHTML=
   `Paczka (${items.length} szt.): <span class="ok">Zatwierdzone ${nOk}</span> | <span class="fx">Do poprawki ${nFx}</span> | <span class="rj">Odrzucone ${nRj}</span> | Uwagi: ${nPins}`;
  items.forEach(it=>it.render());
 }

 topBar.querySelectorAll(".flt").forEach(b=>b.onclick=()=>{
  curFilter=b.dataset.f;
  topBar.querySelectorAll(".flt").forEach(x=>x.classList.toggle("on",x===b));
  refreshTop();
 });

 document.getElementById("agyCopyFix").onclick=()=>{
  const fxItems=items.filter(it=>(DB[it.code]?.status==="fx")||((DB[it.code]?.pins||[]).length>0));
  if(!fxItems.length){toast("Brak filmow oznaczonych do poprawki");return}
  const lines=["Popraw wylacznie wskazane sekundy (reszta filmu 1:1 bez zmian):"];
  fxItems.forEach(it=>{
   const ps=DB[it.code].pins||[];
   if(!ps.length)lines.push(`- ${it.code} (${DB[it.code].file}): do poprawki`);
   ps.forEach(p=>{
    const rng=p.t1!=null?`${p.t0.toFixed(1)}s-${p.t1.toFixed(1)}s`:`${p.t0.toFixed(1)}s`;
    lines.push(`- ${it.code} [${rng}]: ${p.note}`);
   });
  });
  copyTxt(lines.join("\n"),`Skopiowano poprawki dla ${fxItems.length} filmow!`);
 };

 document.getElementById("agyCopyMeta").onclick=()=>{
  const okItems=items.filter(it=>DB[it.code]?.status==="ok");
  if(!okItems.length){toast("Najpierw kliknij Zatwierdz przy wybranych filmach");return}
  const codes=okItems.map(it=>it.code).join(", ");
  const skip=items.filter(it=>DB[it.code]?.status!=="ok").map(it=>it.code);
  let msg=`Wgraj na konto Meta jako WYLACZONE (PAUSED) zatwierdzone filmy (${okItems.length}/${items.length}): ${codes}`;
  if(skip.length)msg+=`\nPomin na razie: ${skip.join(", ")}`;
  msg+=`\nFolder paczki: ${FOLDER_ID}`;
  copyTxt(msg,`Skopiowano liste ${okItems.length} zatwierdzonych reklam!`);
 };

 document.getElementById("agyExportJson").onclick=()=>{
  const out={folder:FOLDER_ID,updated_at:new Date().toISOString(),items:DB};
  const blob=new Blob([JSON.stringify(out,null,2)],{type:"application/json"});
  const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download="review_decisions.json";a.click();
 };

 document.getElementById("agyResetAll").onclick=()=>{
  if(!confirm("Wyczyscic wszystkie zatwierdzenia i uwagi w tej karcie? (Historia lekcji na dysku pozostanie zachowana)"))return;
  items.forEach(it=>{DB[it.code]={status:"",file:it.file,ver:it.ver,pins:[],prev_pins:(DB[it.code]?.prev_pins||[]).slice(-20)}});
  try{localStorage.setItem(KEY,JSON.stringify(DB))}catch(e){}
  syncWithHub("reset_card","",true,0);
  refreshTop();
 };

 // Keep duplicate open tabs in sync instantly via storage event + tab focus refresh
 window.addEventListener("storage",ev=>{
  if(ev.key===KEY&&ev.newValue){
   try{DB=JSON.parse(ev.newValue);refreshTop()}catch(e){}
  }
 });
 document.addEventListener("visibilitychange",()=>{
  if(document.visibilityState==="visible"){
   fetch(HUB_URL+"/__agy_get_review?token="+encodeURIComponent(HUB_TOKEN)+"&folder="+encodeURIComponent(FOLDER_ID)+"&url="+encodeURIComponent(location.href))
    .then(r=>r.ok?r.json():null)
    .then(d=>{if(d&&d.ok&&d.items)applyServerSnapshot(d.items)})
    .catch(()=>{});
  }
 });

 refreshTop();
 syncWithHub("init_merge","",false,0);
})();
</script>
<!-- AGY_FRAMEIO_REVIEW_END -->"""


def inject_into_html_text(html: str, folder_id: str = "", hub_token: str = "") -> str:
    assert "\u2014" not in REVIEW_SNIPPET and "\u2013" not in REVIEW_SNIPPET
    tok = hub_token or _load_or_create_token()
    snippet = (
        REVIEW_SNIPPET
        .replace("__AGY_FOLDER_ID__", _json.dumps(folder_id or ""))
        .replace("__AGY_HUB_TOKEN__", _json.dumps(tok))
    )
    if MARKER_START in html and MARKER_END in html:
        i0 = html.index(MARKER_START)
        i1 = html.index(MARKER_END) + len(MARKER_END)
        html = html[:i0] + html[i1:]
    if "</body>" in html:
        return html.replace("</body>", snippet + "\n</body>", 1)
    return html + "\n" + snippet


def inject_file(path: Path) -> None:
    raw = path.read_text(encoding="utf-8")
    folder_root = path.resolve().parent
    if folder_root.name.upper().startswith("01_GOTOWE"):
        folder_root = folder_root.parent
    updated = inject_into_html_text(raw, folder_id=str(folder_root))
    updated = updated.replace("\u2014", "-").replace("\u2013", "-")
    assert "\u2014" not in updated and "\u2013" not in updated, f"Long dash in {path}"
    path.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        p = Path(arg)
        if p.is_file():
            inject_file(p)
            print(f"[OK] Wstrzyknieto zabezpieczony panel recenzji Frame.io V11.8 do {p}")
