"""Google-Photos-style dashboard: multi-category drag/drop, map, mobile."""

UI_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>Sort my footage</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<link rel="stylesheet" href="https://unpkg.com/leaflet.markercluster@1.5.3/dist/MarkerCluster.css">
<link rel="stylesheet" href="https://unpkg.com/leaflet.markercluster@1.5.3/dist/MarkerCluster.Default.css">
<style>
:root{--bg:#faf9fb;--paper:#fff;--ink:#202124;--sub:#7b7b84;--line:#ece9ef;--pink:#e6a0be;--pink2:#f7dfe9;--blue:#8ab6e8;--shadow:0 3px 16px rgba(40,20,50,.08)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;-webkit-font-smoothing:antialiased}
button,input,select{font:inherit;color:inherit}
.topbar{position:sticky;top:0;z-index:25;background:#ffffffee;backdrop-filter:blur(14px);border-bottom:1px solid var(--line);padding:10px 18px;display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.brand{font-size:18px;font-weight:700;display:flex;align-items:center;gap:8px}.flower{font-size:22px;color:var(--pink)}
.source{color:var(--sub);font-size:12px;max-width:30vw;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.spacer{flex:1}
.pill{background:var(--pink2);color:#8b4b6b;border-radius:20px;padding:5px 12px;font-size:12px;font-weight:600;white-space:nowrap}
.sortbtn{background:var(--pink);color:#fff;border:0;border-radius:20px;padding:8px 18px;font-weight:700;cursor:pointer}
.modelbox{font-size:12px;color:var(--sub)}.modelbox select{border:1px solid var(--line);border-radius:14px;padding:5px 8px;background:#fff;max-width:150px}
.views{position:sticky;top:54px;z-index:24;background:#fff;border-bottom:1px solid var(--line);padding:9px 18px;display:flex;gap:6px;overflow-x:auto;scrollbar-width:none}.views::-webkit-scrollbar{display:none}
.view{border:1px solid var(--line);background:#fff;border-radius:18px;padding:6px 13px;font-size:13px;font-weight:600;color:var(--sub);cursor:pointer;white-space:nowrap}.view.on{background:var(--pink);border-color:var(--pink);color:#fff}
.layout{display:flex;gap:16px;padding:14px 18px 90px;align-items:flex-start}
.sidebar{width:210px;flex:0 0 210px;position:sticky;top:110px;max-height:calc(100vh - 130px);overflow:auto}
.side{display:flex;justify-content:space-between;align-items:center;background:#fff;border:1px solid var(--line);border-radius:12px;padding:8px 11px;margin-bottom:6px;font-size:13px;cursor:pointer;transition:.12s}
.side:hover{border-color:var(--pink)}.side.on{background:var(--pink2);border-color:var(--pink);font-weight:700}.side .n{color:var(--sub);font-size:12px}
.side.drop{border-color:var(--pink);background:#fff0f6;transform:scale(1.02)}
.side.special{color:var(--sub)}
.content{flex:1;min-width:0}
.toolbar{display:flex;gap:10px;align-items:center;margin-bottom:10px;flex-wrap:wrap}
.search{border:1px solid var(--line);border-radius:18px;padding:7px 14px;width:min(320px,100%);background:#fff;outline:none}.search:focus{border-color:var(--pink)}
.mini{border:1px solid var(--line);background:#fff;border-radius:16px;padding:6px 12px;cursor:pointer;font-size:12px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:9px}
.cell{position:relative;aspect-ratio:1;border-radius:11px;overflow:hidden;cursor:pointer;background:#e9e7ec;user-select:none;touch-action:manipulation}
.cell img{width:100%;height:100%;object-fit:cover;display:block;pointer-events:none}
.cell .badge{position:absolute;top:6px;left:6px;background:#000a;color:#fff;border-radius:10px;padding:2px 7px;font-size:10px}
.cell .pick{position:absolute;top:6px;right:6px;width:20px;height:20px;border-radius:50%;border:2px solid #fff;background:#0003}
.cell.sel{outline:3px solid var(--pink);outline-offset:-3px}.cell.sel .pick{background:var(--pink);border-color:#fff}
.cell.dragging{opacity:.35}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(205px,1fr));gap:14px}
.card{background:#fff;border:1px solid var(--line);border-radius:16px;padding:12px;cursor:pointer;box-shadow:var(--shadow);transition:.15s;overflow:hidden}
.card:hover{transform:translateY(-2px)}.card.round .stack img{border-radius:50%;width:100px;height:100px;left:50%;margin-left:-50px}
.stack{height:112px;position:relative;margin-bottom:8px}.stack img{position:absolute;top:0;left:0;width:100%;height:100px;object-fit:cover;border:3px solid #fff;border-radius:9px;box-shadow:0 2px 6px #0002;background:#f0eef2}
.stack img:nth-child(1){transform:rotate(-5deg) translate(-6px,4px);z-index:1}.stack img:nth-child(2){transform:rotate(3deg) translate(7px,0);z-index:2}.stack img:nth-child(3){transform:rotate(-1deg) translate(2px,-3px);z-index:3}.stack img:nth-child(4){transform:rotate(2deg) translate(-2px,-6px);z-index:4}.stack img:nth-child(5){transform:rotate(-2deg) translate(4px,-8px);z-index:5}.stack img:only-child{transform:none;z-index:5}
.name{font-size:13px;font-weight:650;display:flex;justify-content:space-between;gap:8px}.name span{color:var(--sub);font-weight:500;font-size:12px}.sub{color:var(--sub);font-size:11px;margin-top:2px}
.actionbar{position:fixed;bottom:0;left:0;right:0;z-index:30;background:#fff;border-top:1px solid var(--line);padding:10px 16px;display:none;gap:8px;align-items:center;flex-wrap:wrap;box-shadow:0 -6px 24px #0001}
.actionbar .chip{border:1px solid var(--line);border-radius:14px;padding:6px 11px;background:#fff;cursor:pointer;font-size:12px;white-space:nowrap}
.chip.drop{background:var(--pink2);border-color:var(--pink)}
#lightbox{position:fixed;inset:0;background:#111318ee;z-index:50;display:none;flex-direction:column;align-items:center;justify-content:center;gap:8px;padding:14px}
#lightbox .top{width:100%;display:flex;align-items:center;gap:10px;color:#fff}#lightbox .top .spacer{flex:1}
#lightbox button{background:#ffffff22;color:#fff;border:0;border-radius:50%;width:34px;height:34px;cursor:pointer;font-size:16px}
#lbimg{max-width:82vw;max-height:66vh;border-radius:8px;object-fit:contain;background:#000}#lbinfo{color:#ddd;font-size:12px;text-align:center;max-width:900px}
#lbstrip{display:flex;gap:5px;overflow-x:auto;max-width:94vw;padding:4px}#lbstrip img{width:54px;height:54px;object-fit:cover;border-radius:6px;cursor:pointer;opacity:.55;border:2px solid transparent}#lbstrip img.on{opacity:1;border-color:var(--pink)}
#map{height:calc(100vh - 150px);border-radius:14px;overflow:hidden;border:1px solid var(--line);display:none}
#toast{position:fixed;bottom:80px;left:50%;transform:translateX(-50%);background:#202124;color:#fff;padding:10px 16px;border-radius:20px;display:none;z-index:60;font-size:13px}
#busy{position:fixed;inset:0;background:#fff9;display:none;align-items:center;justify-content:center;z-index:55;backdrop-filter:blur(3px)}#busy .card{background:#fff;border-radius:20px;padding:24px 30px;text-align:center;min-width:280px;cursor:default;transform:none}
.spinner{width:32px;height:32px;border:3px solid var(--pink2);border-top-color:var(--pink);border-radius:50%;animation:spin 1s linear infinite;margin:0 auto 10px}@keyframes spin{to{transform:rotate(360deg)}}
@media(max-width:860px){
 .source,.modelbox{display:none}.topbar{padding:9px 12px;gap:8px}.brand{font-size:16px}.views{top:49px;padding:8px 12px}
 .layout{display:block;padding:10px 12px 100px}.sidebar{width:auto;position:static;max-height:none;display:flex;gap:7px;overflow-x:auto;margin-bottom:10px;padding-bottom:4px}
 .side{flex:0 0 auto;margin:0;padding:7px 11px}.side .n{display:none}.grid{grid-template-columns:repeat(auto-fill,minmax(110px,1fr));gap:6px}
 .cards{grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:9px}.search{width:100%}#lbimg{max-width:94vw;max-height:58vh}
 .actionbar{bottom:0;padding:8px 10px}.pill{display:none}
}
</style></head><body>
<header class="topbar"><div class="brand"><span class="flower">✿</span> Sort my footage</div><div class="source" id="source"></div><div class="spacer"></div>
<div class="modelbox">model <select id="model"></select></div><span class="pill" id="status">✓ sorted</span><button class="sortbtn" id="sort">✿ Sort</button></header>
<nav class="views" id="views"></nav>
<div class="layout"><aside class="sidebar" id="sidebar"></aside><section class="content">
 <div class="toolbar"><input class="search" id="q" placeholder="Search by what's in the frame…"><span class="sub" id="count"></span></div>
 <div id="grid" class="grid"></div><div id="cards" class="cards" style="display:none"></div><div id="map"></div>
</section></div>
<div class="actionbar" id="actionbar"></div>
<div id="lightbox"><div class="top"><button id="lbclose">✕</button><span id="lbname"></span><div class="spacer"></div><button id="lbprev">‹</button><button id="lbnext">›</button></div><img id="lbimg"><div id="lbinfo"></div><div id="lbstrip"></div></div>
<div id="busy"><div class="card"><div class="spinner"></div><div id="busytext">Sorting…</div></div></div><div id="toast"></div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script src="https://unpkg.com/leaflet.markercluster@1.5.3/dist/leaflet.markercluster.js"></script>
<script>
const VIEWS=[['categories','Categories'],['all','All photos'],['timeline','Timeline'],['map','Map'],['people','People'],['places','Places'],['daynight','Day/night'],['labels','Things'],['moments','Moments'],['media','Media'],['folders','Folders'],['duplicates','Duplicates']];
const $=s=>document.querySelector(s),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let stats={},view='categories',groups=[],current=[],idx=0,poll=null,selected=new Set(),dragSha=null,activeCat='',activeGroup=null,mapObj=null,catList=[];
function toast(m){const t=$('#toast');t.textContent=m;t.style.display='block';clearTimeout(toast.t);toast.t=setTimeout(()=>t.style.display='none',3000)}
function busy(on,m){$('#busy').style.display=on?'flex':'none';if(m)$('#busytext').textContent=m}
async function load(){stats=await (await fetch('/api/stats')).json();$('#source').textContent=stats.source;$('#status').textContent=`✓ ${stats.categories} categories · ${stats.duplicates} duplicates`;
 $('#views').innerHTML=VIEWS.map(([v,l])=>`<button class="view${v===view?' on':''}" data-v="${v}">${l}</button>`).join('');
 document.querySelectorAll('.view').forEach(b=>b.onclick=()=>{view=b.dataset.v;activeCat='';activeGroup=null;render()});
 catList=await (await fetch('/api/categories')).json();
 const ms=await (await fetch('/api/models')).json();const sel=$('#model');sel.innerHTML='';ms.forEach(m=>{const o=document.createElement('option');o.value=m.id;o.textContent=m.label;o.selected=m.active;sel.appendChild(o)});
 await render();}
async function render(){
 $('#map').style.display='none';$('#grid').style.display='grid';$('#cards').style.display='none';$('#sidebar').innerHTML='';$('#actionbar').style.display='none';
 if(view==='categories')return renderCategories();
 if(view==='all')return renderAll();
 if(view==='map')return renderMap();
 groups=await (await fetch('/api/views?view='+view)).json();
 if(activeGroup)return openGroupPhotos(activeGroup);
 $('#cards').style.display='grid';
 $('#cards').innerHTML=groups.map(g=>`<div class="card${view==='people'?' round':''}" data-name="${esc(g.name)}"><div class="stack">${g.covers.slice(0,5).map(x=>`<img loading="lazy" src="/thumbs/${encodeURI(x)}">`).join('')}</div><div class="name">${esc(g.name)}<span>${g.count}</span></div>${g.subtitle?`<div class="sub">${esc(g.subtitle)}</div>`:''}</div>`).join('')||'<p style="color:#888">Nothing here.</p>';
 $('#count').textContent=groups.length+' groups';$('#grid').style.display='none';
 document.querySelectorAll('#cards .card').forEach(el=>el.onclick=()=>{activeGroup=groups.find(g=>g.name===el.dataset.name);render()});
}
async function renderCategories(){
 const cats=await (await fetch('/api/categories')).json();
 $('#sidebar').innerHTML=`<div class="side${activeCat===''?' on':''}" data-cat="">All photos <span class="n">${stats.photos}</span></div>`+
  cats.filter(c=>c.count>0).map(c=>`<div class="side${activeCat===c.name?' on':''}${['Unsorted','Duplicates'].includes(c.name)?' special':''}" data-cat="${esc(c.name)}">${esc(c.name)} <span class="n">${c.count}</span></div>`).join('')+
  `<div class="side" data-newcat="1">＋ New category</div>`;
 document.querySelectorAll('.side').forEach(el=>{
  el.onclick=()=>{if(el.dataset.newcat){newCategory();return}activeCat=el.dataset.cat;render()};
  el.addEventListener('dragover',e=>{e.preventDefault();el.classList.add('drop')});
  el.addEventListener('dragleave',()=>el.classList.remove('drop'));
  el.addEventListener('drop',e=>{e.preventDefault();el.classList.remove('drop');moveSelected(el.dataset.cat)});
 });
 await loadPhotos(activeCat?{category:activeCat}:{});
}
async function renderAll(){activeCat='';await loadPhotos({});}
async function loadPhotos(params){
 params.limit=600;current=await (await fetch('/api/photos?'+new URLSearchParams(params))).json().then(d=>d.items);
 $('#count').textContent=current.length+' photos'+(activeCat?' in '+activeCat:'');
 grid(current);
}
function grid(items){
 $('#grid').innerHTML=items.map((x,i)=>`<div class="cell${selected.has(x.sha1)?' sel':''}" data-i="${i}" data-sha="${x.sha1}" draggable="true"><img loading="lazy" src="/thumbs/${encodeURI(x.thumb||'')}">${x.is_video?'<span class="badge">▶ video</span>':''}<span class="pick"></span></div>`).join('')||'<p style="color:#888">No photos here.</p>';
 document.querySelectorAll('.cell').forEach(el=>{
  const i=+el.dataset.i;
  el.onclick=e=>{if(e.shiftKey||e.metaKey||e.ctrlKey){toggleSel(el.dataset.sha)}else{idx=i;show()}};
  el.addEventListener('contextmenu',e=>{e.preventDefault();toggleSel(el.dataset.sha)});
  el.addEventListener('dragstart',e=>{dragSha=el.dataset.sha;if(!selected.has(dragSha)){selected.clear();selected.add(dragSha)}el.classList.add('dragging');e.dataTransfer.effectAllowed='copy'});
  el.addEventListener('dragend',()=>el.classList.remove('dragging'));
  el.addEventListener('pointerdown',e=>{if(e.pointerType!=='touch')return;const t=setTimeout(()=>{dragSha=el.dataset.sha;if(!selected.has(dragSha)){selected.clear();selected.add(dragSha)}el.classList.add('dragging');navigator.vibrate&&navigator.vibrate(20)},350);const cancel=()=>clearTimeout(t);el.addEventListener('pointerup',cancel,{once:true});el.addEventListener('pointercancel',cancel,{once:true});el.addEventListener('pointermove',cancel,{once:true})});
 });
 updateBar();
}
function toggleSel(sha){if(selected.has(sha))selected.delete(sha);else selected.add(sha);document.querySelectorAll('.cell').forEach(el=>el.classList.toggle('sel',selected.has(el.dataset.sha)));updateBar()}
function updateBar(){
 const b=$('#actionbar');
 if(!selected.size){b.style.display='none';return}
 b.style.display='flex';
 const chips=catList.filter(c=>c.count>0&&!['Duplicates','Unsorted'].includes(c.name)&&c.name!==activeCat).slice(0,14)
   .map(c=>`<button class="chip" data-cat="${esc(c.name)}" draggable="false">${esc(c.name)}</button>`).join('');
 b.innerHTML=`<b>${selected.size} selected</b>${chips}<button class="chip" data-unsorted="1">Unsorted</button><button class="chip" data-clear="1">✕</button>`;
 b.querySelector('[data-clear]').onclick=()=>{selected.clear();document.querySelectorAll('.cell.sel').forEach(x=>x.classList.remove('sel'));updateBar()};
 b.querySelector('[data-unsorted]').onclick=()=>moveSelected('__unsorted__');
 b.querySelectorAll('[data-cat]').forEach(ch=>{
  ch.onclick=()=>moveSelected(ch.dataset.cat);
  ch.addEventListener('dragover',e=>{e.preventDefault();ch.classList.add('drop')});
  ch.addEventListener('dragleave',()=>ch.classList.remove('drop'));
  ch.addEventListener('drop',e=>{e.preventDefault();ch.classList.remove('drop');moveSelected(ch.dataset.cat)});
 });
}
async function newCategory(){const n=prompt('New category name');if(!n)return;await fetch('/api/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sha1s:[],category:n,action:'add'})});toast('Category "'+n+'" ready');render()}
async function moveSelected(cat){
 if(!selected.size){toast('Select photos first (tap or drag)');return}
 const sha1s=[...selected];
 const action=cat==='__unsorted__'?'unsorted':'add';
 const r=await fetch('/api/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sha1s,category:cat==='__unsorted__'?'Unsorted':cat,action})});
 if(!r.ok){toast('Move failed');return}
 toast(`Moved ${sha1s.length} → ${cat==='__unsorted__'?'none':cat}`);
 selected.clear();await render();
}
async function removeFrom(cat){
 if(!selected.size)return;
 await fetch('/api/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sha1s:[...selected],category:cat,action:'remove'})});
 toast('Removed from '+cat);selected.clear();await render();
}
function show(){
 if(!current.length)return;const x=current[idx];$('#lbimg').src='/thumbs/'+encodeURI(x.thumb||'');$('#lbname').textContent=x.filename;
 let info=`${esc(x.source_type)} · ${esc((x.date||'').slice(0,16).replace('T',' '))}`;
 if(x.place)info+=`<br>📍 ${esc(x.place)} · ${esc(x.daypart||'')}`;
 if(x.categories&&x.categories.length)info+='<br>'+x.categories.map(c=>esc(c)).join(' · ');
 if(x.caption)info+='<br>'+esc(x.caption);
 $('#lbinfo').innerHTML=info;
 $('#lbstrip').innerHTML=current.slice(0,80).map((p,i)=>`<img class="${i===idx?'on':''}" src="/thumbs/${encodeURI(p.thumb||'')}" data-i="${i}">`).join('');
 document.querySelectorAll('#lbstrip img').forEach(el=>el.onclick=()=>{idx=+el.dataset.i;show()});
 $('#lightbox').style.display='flex';
}
async function openGroupPhotos(g){
 const p=paramsFor(g);p.limit=600;current=await (await fetch('/api/photos?'+new URLSearchParams(p))).json().then(d=>d.items);
 if(view==='videos')current=current.filter(x=>x.is_video||['music','sound'].includes(x.source_type));
 $('#cards').style.display='none';$('#grid').style.display='grid';$('#count').textContent=g.name+' · '+current.length;
 $('#actionbar').style.display='none';
 $('#grid').innerHTML=`<div style="grid-column:1/-1"><button class="mini" id="backbtn">← ${esc(g.name)}</button></div>`+current.map((x,i)=>`<div class="cell${selected.has(x.sha1)?' sel':''}" data-i="${i}" data-sha="${x.sha1}" draggable="true"><img loading="lazy" src="/thumbs/${encodeURI(x.thumb||'')}">${x.is_video?'<span class="badge">▶</span>':''}<span class="pick"></span></div>`).join('');
 $('#backbtn').onclick=()=>{activeGroup=null;render()};
 document.querySelectorAll('.cell').forEach(el=>{const i=+el.dataset.i;el.onclick=e=>{if(e.shiftKey||e.metaKey||e.ctrlKey)toggleSel(el.dataset.sha);else{idx=i;show()}};el.addEventListener('dragstart',e=>{dragSha=el.dataset.sha;if(!selected.has(dragSha)){selected.clear();selected.add(dragSha)}e.dataTransfer.effectAllowed='copy'});});
}
function paramsFor(g){switch(view){case 'timeline':return{date:g.name};case 'people':return{person:String(g.id)};case 'places':return{place:g.name};case 'daynight':return{daypart:g.name};case 'labels':return{label:g.name};case 'media':return{source:g.name};case 'moments':return{event:String(g.id||'')};case 'folders':case 'duplicates':return{folder:g.name};default:return{}}}
async function renderMap(){
 $('#grid').style.display='none';$('#cards').style.display='none';$('#map').style.display='block';
 if(!window.L){$('#map').innerHTML='<p style="padding:20px;color:#888">Map library failed to load (needs internet for Leaflet tiles).</p>';return}
 const pts=await (await fetch('/api/geo')).json();$('#count').textContent=pts.length+' geotagged photos';
 if(!mapObj){mapObj=L.map('map').setView([30,0],2);L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:18,attribution:'© OpenStreetMap'}).addTo(mapObj)}
 if(mapObj._cluster)mapObj.removeLayer(mapObj._cluster);
 const cl=L.markerClusterGroup?L.markerClusterGroup():L.layerGroup();
 pts.forEach(x=>{cl.addLayer(L.marker([x.lat,x.lon]).bindPopup(`<img src="/thumbs/${encodeURI(x.thumb||'')}" width="130"><br>${esc(x.filename)}<br>${esc(x.place_name||'')}`))});
 cl.addTo(mapObj);mapObj._cluster=cl;
 if(pts.length)mapObj.fitBounds(L.latLngBounds(pts.map(x=>[x.lat,x.lon])),{padding:[20,20],maxZoom:12});
 setTimeout(()=>mapObj.invalidateSize(),100);
}
$('#q').addEventListener('input',async e=>{const q=e.target.value.trim();if(!q){if(view==='categories')renderCategories();else render();return}
 current=await (await fetch('/api/photos?'+new URLSearchParams({q,limit:300}))).json().then(d=>d.items);
 $('#cards').style.display='none';$('#map').style.display='none';$('#grid').style.display='grid';$('#count').textContent=current.length+' results';grid(current);});
$('#sort').onclick=async()=>{const d=await (await fetch('/api/sort',{method:'POST'})).json();if(d.job)watch(d.job,'Sorting');else toast(d.error||'failed')};
$('#model').onchange=async e=>{const d=await (await fetch('/api/model',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({model:e.target.value})})).json();if(d.job)watch(d.job,'Switching');else toast(d.error||'failed')};
function watch(jid,label){busy(true,label+'…');poll=setInterval(async()=>{const j=await (await fetch('/api/job/'+jid)).json();if(j.state==='running'){busy(true,label+' · '+j.progress);return}clearInterval(poll);busy(false);if(j.state==='error')toast(label+' failed: '+j.error);else{toast(label+' done');await load()}},1200)}
$('#lbclose').onclick=()=>$('#lightbox').style.display='none';$('#lightbox').onclick=e=>{if(e.target.id==='lightbox')e.currentTarget.style.display='none'};
$('#lbprev').onclick=()=>{idx=(idx-1+current.length)%current.length;show()};$('#lbnext').onclick=()=>{idx=(idx+1)%current.length;show()};
document.addEventListener('keydown',e=>{if($('#lightbox').style.display!=='flex')return;if(e.key==='Escape')$('#lightbox').style.display='none';if(e.key==='ArrowLeft')$('#lbprev').click();if(e.key==='ArrowRight')$('#lbnext').click()});
load();
</script></body></html>"""
