"""Local preview dashboard: filter, search and switch embedding backends.

Read-only by design: every route reads SQLite / thumbnails under data/.
The only writes are to data/ (config, index, job status).
"""
from __future__ import annotations

import json
import threading
import traceback
import uuid
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_file, render_template_string

from .config import MODEL_REGISTRY, ROOT, Config
from .db import Index
from . import pipeline
from .scan import scan as scan_source
from .ui import UI_HTML
from .views import build_view

JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()


def create_app(cfg: Config) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["JSON_SORT_KEYS"] = False

    # ---------- helpers ----------
    def idx() -> Index:
        return Index(cfg.db_path)

    def run_job(fn, label: str) -> str:
        jid = uuid.uuid4().hex[:12]
        with JOBS_LOCK:
            JOBS[jid] = {"id": jid, "label": label, "state": "running",
                         "progress": "", "result": None, "error": None}
        def worker():
            try:
                def progress(msg: str):
                    with JOBS_LOCK:
                        JOBS[jid]["progress"] = msg
                result = fn(progress)
                with JOBS_LOCK:
                    JOBS[jid].update(state="done", progress="finished",
                                     result=result)
            except Exception as exc:
                with JOBS_LOCK:
                    JOBS[jid].update(state="error", error=str(exc),
                                     progress=traceback.format_exc(limit=3))
        threading.Thread(target=worker, daemon=True).start()
        return jid

    # ---------- pages ----------
    @app.route("/")
    def home():
        return render_template_string(UI_HTML, active=cfg.model)

    # ---------- data ----------
    @app.route("/api/stats")
    def api_stats():
        i = idx()
        models = {m: i.embedding_count(m) for m in MODEL_REGISTRY}
        with i.connect() as con:
            videos = con.execute("SELECT COUNT(*) FROM photos WHERE is_video=1").fetchone()[0]
            stills = con.execute(
                "SELECT COUNT(*) FROM photos WHERE is_video=0 "
                "AND source_type NOT IN ('music','sound')").fetchone()[0]
            audio = con.execute(
                "SELECT COUNT(*) FROM photos WHERE source_type IN ('music','sound')").fetchone()[0]
            folders = con.execute("SELECT COUNT(*) FROM folders").fetchone()[0]
        dups = len(i.get_meta("near_duplicates", {}) or {})
        return jsonify({
            "photos": i.photo_count(),
            "stills": stills,
            "videos": videos,
            "audio": audio,
            "duplicates": dups,
            "embeddings": models,
            "persons": len(i.persons()),
            "events": len(i.events()),
            "folders": folders,
            "categories": len(i.category_defs()),
            "faces": len(i.all_faces()),
            "source": i.get_meta("source_dir", cfg.source_dir),
            "source_read_only": True,
            "active_model": i.get_meta("active_model", cfg.model),
            "gemma_fallback": bool(i.get_meta("gemma_fallback", False)),
        })

    @app.route("/api/models")
    def api_models():
        i = idx()
        out = []
        for key, meta in MODEL_REGISTRY.items():
            out.append({
                "id": key, "label": meta["label"], "note": meta["note"],
                "kind": meta["kind"], "count": i.embedding_count(key),
                "active": key == cfg.model,
            })
        return jsonify(out)

    @app.route("/api/filters")
    def api_filters():
        i = idx()
        sources = sorted({p["source_type"] for p in i.all_photos() if p["source_type"]})
        labels = sorted({l["label"] for s in i.all_photos()
                         for l in i.labels_for(s["sha1"], cfg.model)})
        return jsonify({
            "sources": sources, "labels": labels,
            "persons": i.persons(), "events": i.events(),
        })

    @app.route("/api/folders")
    def api_folders():
        i = idx()
        preferred = i.get_meta("folder_covers", {}) or {}
        with i.connect() as con:
            defs = {r["name"]: r["kind"] for r in con.execute("SELECT * FROM folders")}
            rows = con.execute(
                "SELECT pf.folder AS folder, p.sha1, p.thumb, p.source_type, p.is_video "
                "FROM photo_folders pf JOIN photos p ON p.sha1=pf.sha1").fetchall()
        groups: dict[str, dict] = {}
        for r in rows:
            g = groups.setdefault(r["folder"], {
                "name": r["folder"], "kind": defs.get(r["folder"], "photo"),
                "count": 0, "covers": [], "items": [],
            })
            g["count"] += 1
            g["items"].append(r["sha1"])
        for g in groups.values():
            g["covers"] = preferred.get(g["name"], g["covers"])
        order = ["Selfies & talking", "Outfits", "Food & cafés", "Nature",
                 "Travel & vibes", "Aesthetic spaces", "Sport & wellness",
                 "Music & hobby", "Work from home", "Text & captions",
                 "Screenshots", "People & friends", "Lectures & study",
                 "Events & moments", "Other photos", "Talking head", "B-roll",
                 "Screen recordings", "Music video", "Music", "Sounds",
                 "Duplicates"]
        out = [g for g in groups.values()]
        out.sort(key=lambda g: (0 if g["kind"] == "photo" else 1 if g["kind"] == "video"
                                else 2, order.index(g["name"]) if g["name"] in order else 99,
                                -g["count"]))
        return jsonify(out)

    @app.route("/api/categories")
    def api_categories():
        i = idx()
        counts = i.category_counts()
        out = []
        for d in i.category_defs():
            out.append({**d, "count": counts.get(d["name"], 0)})
        return jsonify(out)

    @app.route("/api/move", methods=["POST"])
    def api_move():
        body = request.get_json(force=True) or {}
        sha1s = [str(s) for s in body.get("sha1s", []) if s]
        category = (body.get("category") or "").strip()
        action = body.get("action", "add")
        if not sha1s:
            return jsonify({"error": "no photos"}), 400
        i = idx()
        if action == "remove" and category:
            n = i.remove_manual(sha1s, category)
        elif action == "unsorted":
            n = i.set_unsorted(sha1s)
        elif category:
            n = i.add_manual(sha1s, category)
        else:
            return jsonify({"error": "no category"}), 400
        return jsonify({"ok": True, "moved": n})

    @app.route("/api/geo")
    def api_geo():
        with idx().connect() as con:
            rows = con.execute(
                "SELECT sha1, filename, lat, lon, place_name, thumb FROM photos "
                "WHERE lat IS NOT NULL LIMIT 12000").fetchall()
        return jsonify([dict(r) for r in rows])

    @app.route("/api/views")
    def api_views():
        view = request.args.get("view", "folders")
        try:
            return jsonify(build_view(cfg, idx(), view))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.route("/api/photos")
    def api_photos():
        i = idx()
        source = request.args.get("source", "")
        label = request.args.get("label", "")
        category = request.args.get("category", "")
        person = request.args.get("person", "")
        event = request.args.get("event", "")
        folder = request.args.get("folder", "")
        place = request.args.get("place", "")
        daypart = request.args.get("daypart", "")
        date = request.args.get("date", "")
        q = request.args.get("q", "").strip()
        limit = min(int(request.args.get("limit", 120)), 600)
        offset = int(request.args.get("offset", 0))

        score_by_sha: dict[str, float] = {}
        if q:
            hits = pipeline.search(cfg, q, cfg.model, top_k=max(limit + offset, 200))
            score_by_sha = {h["sha1"]: h["score"] for h in hits}
            sha_order = [h["sha1"] for h in hits]
        photos = i.all_photos()
        folder_map = {}
        cats_map: dict[str, list[str]] = {}
        with i.connect() as con:
            folder_map = {r["sha1"]: r["folder"] for r in
                          con.execute("SELECT sha1,folder FROM photo_folders")}
            for r in con.execute("SELECT sha1,category FROM photo_categories"):
                cats_map.setdefault(r["sha1"], []).append(r["category"])
        cat_set = {s for s, cs in cats_map.items() if category in cs} if category else None
        out = []
        for p in photos:
            s = p["sha1"]
            if source and p["source_type"] != source:
                continue
            if folder and folder_map.get(s) != folder:
                continue
            if cat_set is not None and s not in cat_set:
                continue
            if place and p.get("place_name") != place:
                continue
            if daypart and p.get("time_of_day") != daypart:
                continue
            if person and not any(str(f["person_id"]) == person
                                  for f in i.faces_by_sha1(s)):
                continue
            if date and not (p["exif_dt"] or "").startswith(date):
                continue
            labs = i.labels_for(s, cfg.model)
            if label and not any(l["label"] == label for l in labs):
                continue
            ev = i.event_for(s)
            if event and (not ev or str(ev["id"]) != event):
                continue
            if q and s not in score_by_sha:
                continue
            out.append({
                "sha1": s, "filename": p["filename"], "relpath": p["relpath"],
                "thumb": p["thumb"], "date": p["exif_dt"],
                "source_type": p["source_type"], "caption": p["caption"],
                "labels": labs[:6], "event": ev["name"] if ev else None,
                "event_kind": ev["kind"] if ev else None,
                "persons": sorted({f["name"] for f in i.faces_by_sha1(s) if f["name"]}),
                "score": round(score_by_sha.get(s, 0), 3),
                "width": p["width"], "height": p["height"],
                "duration": round(p["duration"] or 0, 1) if p["duration"] else 0,
                "folder": folder_map.get(s),
                "categories": cats_map.get(s, []),
                "place": p.get("place_name"), "daypart": p.get("time_of_day"),
                "lat": p.get("lat"), "lon": p.get("lon"),
                "is_video": p.get("is_video"),
            })
        if q:
            out.sort(key=lambda x: -x["score"])
        return jsonify({"total": len(out), "items": out[offset:offset + limit]})

    @app.route("/api/photo/<sha1>")
    def api_photo(sha1):
        i = idx()
        p = i.get_photo(sha1)
        if not p:
            return jsonify({"error": "not found"}), 404
        return jsonify({
            **p,
            "labels": {m: i.labels_for(sha1, m) for m in i.label_models()},
            "faces": i.faces_by_sha1(sha1),
            "event": i.event_for(sha1),
            "categories": i.categories_for(sha1),
            "near_duplicate_of": (i.get_meta("near_duplicates", {}) or {}).get(sha1),
        })

    @app.route("/thumbs/<path:name>")
    def thumbs(name):
        base = cfg.data_path.resolve()
        leaf = Path(name).name
        for candidate in (base / name, cfg.thumb_dir / leaf, cfg.frames_dir / leaf):
            path = candidate.resolve()
            if base in path.parents and path.is_file():
                return send_file(path, mimetype="image/jpeg")
        return Response(status=404)

    # ---------- actions ----------
    @app.route("/api/model", methods=["POST"])
    def api_model():
        data = request.get_json(force=True) or {}
        model = data.get("model", "")
        if model not in MODEL_REGISTRY:
            return jsonify({"error": f"unknown model {model}"}), 400
        cfg.model = model
        cfg.save()

        def job(progress):
            i = idx()
            progress("labeling photos…")
            # progress prints from the pipeline land in the job log too
            res_label = pipeline.relabel(cfg, model)
            progress("computing embeddings…")
            res_embed = pipeline.embed(cfg, model, force=True)
            progress("regrouping events…")
            res_groups = pipeline.groups(cfg)
            progress("annotating places and day/night…")
            res_context = pipeline.context(cfg)
            progress("rebuilding folders…")
            res_folders = pipeline.folders(cfg)
            progress("exporting JSON…")
            res_export = pipeline.export(cfg)
            return {"labels": res_label, "embeddings": res_embed,
                    "groups": res_groups, "context": res_context,
                    "folders": res_folders, "export": res_export}
        return jsonify({"job": run_job(job, f"Switch to {model}")})

    @app.route("/api/sort", methods=["POST"])
    def api_sort():
        def job(progress):
            progress("scanning read-only source…")
            res_scan = scan_source(cfg)
            progress("naming what's in every frame…")
            res_labels = pipeline.relabel(cfg)
            progress("computing image + video-frame embeddings…")
            res_embed = pipeline.embed(cfg)
            progress("grouping by time and similarity…")
            res_groups = pipeline.groups(cfg)
            progress("annotating places and day/night…")
            res_context = pipeline.context(cfg)
            progress("building folders…")
            res_folders = pipeline.folders(cfg)
            progress("exporting JSON…")
            res_export = pipeline.export(cfg)
            return {"scan": res_scan, "labels": res_labels, "embeddings": res_embed,
                    "groups": res_groups, "context": res_context,
                    "folders": res_folders, "export": res_export}
        return jsonify({"job": run_job(job, "Sort")})

    @app.route("/api/job/<jid>")
    def api_job(jid):
        with JOBS_LOCK:
            job = JOBS.get(jid)
        if not job:
            return jsonify({"error": "unknown job"}), 404
        return jsonify(job)

    @app.route("/api/person/<int:pid>", methods=["POST"])
    def api_person(pid):
        name = (request.get_json(force=True) or {}).get("name", "").strip()
        if not name:
            return jsonify({"error": "empty name"}), 400
        idx().rename_person(pid, name)
        return jsonify({"ok": True})

    @app.route("/api/export.json")
    def api_export():
        path = cfg.export_path
        if not path.exists():
            pipeline.export(cfg)
        return send_file(path, mimetype="application/json", as_attachment=True,
                         download_name="photo-sort-export.json")

    return app


def run_server(cfg: Config) -> None:
    cfg.ensure_dirs()
    app = create_app(cfg)
    print(f"Photo sorter → http://{cfg.host}:{cfg.port}")
    print(f"Source (read-only): {cfg.source_dir}")
    print(f"Data (writable):    {cfg.data_dir}")
    app.run(host=cfg.host, port=cfg.port, threaded=True, debug=False)


HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Photo Sorter · local GPU index</title>
<style>
:root{--bg:#0d1117;--panel:#161b22;--line:#30363d;--fg:#e6edf3;--mut:#8b949e;--accent:#58a6ff;--ok:#3fb950;--warn:#d29922}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif}
header{position:sticky;top:0;z-index:10;background:#0d1117ee;backdrop-filter:blur(8px);border-bottom:1px solid var(--line);padding:12px 18px}
h1{font-size:17px;margin:0 0 10px;display:flex;gap:10px;align-items:center}
h1 small{color:var(--mut);font-weight:400;font-size:12px}
.bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
input,select,button{background:var(--panel);color:var(--fg);border:1px solid var(--line);border-radius:7px;padding:7px 10px;font:inherit}
input[type=search]{min-width:230px}button{cursor:pointer;border-color:#3d444d}button:hover{border-color:var(--accent)}
button.primary{background:#1f6feb;border-color:#1f6feb;color:#fff}
.badge{display:inline-block;padding:1px 7px;border-radius:20px;background:#21262d;border:1px solid var(--line);font-size:11px;color:var(--mut)}
.badge.camera{color:#7ee787}.badge.screenshot{color:#d2a8ff}.badge.instagram{color:#ff7b72}.badge.lecture{color:#79c0ff}
.badge.person{color:#ffa657}.badge.dup{color:#f85149}
#stats{color:var(--mut);font-size:12px;margin-top:8px}
#grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:12px;padding:16px 18px 60px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;overflow:hidden;cursor:zoom-in}
.card img{width:100%;height:140px;object-fit:cover;display:block;background:#000}
.card .meta{padding:8px 10px;font-size:12px}
.fname{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:600}
.tags{display:flex;flex-wrap:wrap;gap:4px;margin-top:6px}
.card .date{color:var(--mut);font-size:11px;margin-top:3px}
#dialog{position:fixed;inset:0;background:#000c;display:none;align-items:center;justify-content:center;z-index:30;padding:24px}
#dialog .box{background:var(--panel);border:1px solid var(--line);border-radius:12px;max-width:900px;max-height:90vh;overflow:auto;padding:18px;display:flex;gap:18px;flex-wrap:wrap}
#dialog img{max-width:60vw;max-height:75vh;border-radius:8px}
#dialog .info{min-width:260px;max-width:340px}
#toast{position:fixed;bottom:18px;right:18px;background:#1f6feb;color:#fff;padding:10px 14px;border-radius:8px;display:none;z-index:50}
.spin{animation:p 1s linear infinite}@keyframes p{to{transform:rotate(360deg)}}
</style></head><body>
<header>
<h1>📷 Photo Sorter <small>local embeddings · originals read-only</small></h1>
<div class="bar">
<input id="q" type="search" placeholder="Search: blue whale, selfie, lecture…">
<select id="source"><option value="">All sources</option></select>
<select id="label"><option value="">All labels</option></select>
<select id="person"><option value="">All people</option></select>
<select id="event"><option value="">All events</option></select>
<input id="date" type="text" placeholder="YYYY-MM-DD" style="width:120px">
<select id="model" title="Embedding backend"></select>
<button id="switch" class="primary">Apply model</button>
<button id="sort">↻ Re-sort</button>
<button id="export">↓ JSON</button>
</div>
<div id="stats">loading…</div>
</header>
<div id="grid"></div>
<div id="dialog"><div class="box"><img id="dimg"><div class="info" id="dinfo"></div></div></div>
<div id="toast"></div>
<script>
const $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
let stats={}, jobs={};
function toast(m){const t=$('#toast');t.textContent=m;t.style.display='block';clearTimeout(toast.t);toast.t=setTimeout(()=>t.style.display='none',3500)}
async function load(){
  stats=await (await fetch('/api/stats')).json();
  $('#stats').textContent=`${stats.photos} photos · ${stats.embeddings[stats.active_model]||0} vectors (${stats.active_model}) · ${stats.persons} people · ${stats.events} events · source: ${stats.source}`;
  const models=await (await fetch('/api/models')).json();
  const sel=$('#model'); sel.innerHTML='';
  models.forEach(m=>{const o=document.createElement('option');o.value=m.id;o.textContent=`${m.label} (${m.count} vectors)${m.id==='gemma'&&!m.count?' — needs HF login':''}`;o.selected=m.active;sel.appendChild(o)});
  const f=await (await fetch('/api/filters')).json();
  fill($('#source'),f.sources); fill($('#label'),f.labels);
  fill($('#person'),f.persons.map(p=>[p.id,p.name]));
  fill($('#event'),f.events.map(e=>[e.id,`${e.name} [${e.count}]`]));
  await grid();
}
function fill(sel,items){
  const cur=sel.value;
  sel.innerHTML=`<option value="">${sel.options[0].textContent}</option>`;
  (Array.isArray(items)?items:[]).forEach(it=>{
    const o=document.createElement('option');
    if(Array.isArray(it)){o.value=it[0];o.textContent=it[1]}else{o.value=it;o.textContent=it}
    sel.appendChild(o)});
  sel.value=cur;
}
async function grid(){
  const p=new URLSearchParams({q:$('#q').value,source:$('#source').value,label:$('#label').value,person:$('#person').value,event:$('#event').value,date:$('#date').value,limit:300});
  const d=await (await fetch('/api/photos?'+p)).json();
  $('#grid').innerHTML=d.items.map(x=>`<div class="card" data-s="${x.sha1}">
    <img loading="lazy" src="/thumbs/${esc(x.thumb||'')}" alt="">
    <div class="meta"><div class="fname" title="${esc(x.relpath)}">${esc(x.filename)}</div>
    <div class="date">${esc((x.date||'').slice(0,16).replace('T',' '))} ${x.score?` · ${Math.round(x.score*100)}%`:''}</div>
    <div class="tags"><span class="badge ${esc(x.source_type)}">${esc(x.source_type)}</span>
    ${x.event?`<span class="badge lecture">${esc(x.event)}</span>`:''}
    ${x.persons.map(p=>`<span class="badge person">${esc(p)}</span>`).join('')}
    ${x.labels.slice(0,3).map(l=>`<span class="badge">${esc(l.label)}</span>`).join('')}</div></div></div>`).join('')||'<p style="padding:20px;color:#8b949e">No photos match. Point config.json at your photos and run <code>python -m photo_sorter all</code>.</p>';
  document.querySelectorAll('.card').forEach(c=>c.onclick=()=>detail(c.dataset.s));
}
async function detail(s){
  const d=await (await fetch('/api/photo/'+s)).json();
  $('#dimg').src='/thumbs/'+(d.thumb||'');
  let h=`<h3>${esc(d.filename)}</h3><p class="badge">${esc(d.source_type)}</p><p>${esc(d.caption||'')}</p>
   <p><b>Date:</b> ${esc(d.date)} (${esc(d.dt_source)})<br><b>Path:</b> <code>${esc(d.relpath)}</code></p>`;
  if(d.event)h+=`<p><b>Event:</b> ${esc(d.event.name)}</p>`;
  if(d.near_duplicate_of)h+=`<p><span class="badge dup">near-duplicate</span></p>`;
  Object.entries(d.labels||{}).forEach(([m,ls])=>{h+=`<p><b>${esc(m)}</b>: `+ls.slice(0,8).map(l=>esc(l.label)).join(', ')+'</p>'});
  if(d.faces?.length)h+=`<p><b>Faces:</b> `+d.faces.map(f=>esc(f.name||'unnamed')).join(', ')+'</p>';
  h+=`<button onclick="document.getElementById('dialog').style.display='none'">Close</button>`;
  $('#dinfo').innerHTML=h;$('#dialog').style.display='flex';
}
async function watch(jid,label){
  toast(label+' started');
  const t=setInterval(async()=>{
    const j=await (await fetch('/api/job/'+jid)).json();
    if(j.state==='running'){toast(label+': '+j.progress);return}
    clearInterval(t);
    if(j.state==='error'){toast(label+' failed: '+j.error);console.error(j.progress)}
    else{toast(label+' done');await load()}
  },1500);
}
['q','source','label','person','event','date'].forEach(id=>{
  const el=$('#'+id);el.addEventListener(id==='q'?'input':'change',()=>grid());
});
$('#switch').onclick=async()=>{
  const r=await fetch('/api/model',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({model:$('#model').value})});
  const d=await r.json(); if(d.job)watch(d.job,'Re-index '+$('#model').value); else toast(d.error||'failed');
};
$('#sort').onclick=async()=>{
  const r=await fetch('/api/sort',{method:'POST'});const d=await r.json();if(d.job)watch(d.job,'Re-sort');
};
$('#export').onclick=()=>location.href='/api/export.json';
$('#dialog').onclick=e=>{if(e.target.id==='dialog')e.currentTarget.style.display='none'};
load();
</script></body></html>"""
