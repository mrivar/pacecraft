/* The Settings dialog of server mode (docs/server.md → Settings). serve.py serves it as api/settings.js; the gear
   button that template.py's SERVER_JS adds to the header loads it, with api/settings.css, the first time it's pressed
   and calls PacecraftSettings.open(api). What it shows and may change comes from GET api/settings (build/settings.py:
   the fields, their values, hints from the athlete's own data); Save posts the changes to api/settings, follows the
   rebuild's log and reloads the page when it's done. Values are kept as config.json stores them (metric); distances,
   paces and weights are shown in the athlete's units. No libraries. */
(function(){
'use strict';
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const MONTHS=['January','February','March','April','May','June','July','August','September','October','November','December'];
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const copy=v=>v==null?v:JSON.parse(JSON.stringify(v));
const mss=s=>Math.floor(s/60)+':'+String(Math.round(s%60)).padStart(2,'0');
const unmss=t=>{const m=/^\s*(\d{1,2}):([0-5]\d)\s*$/.exec(t||'');return m?(+m[1])*60+(+m[2]):NaN};
const dayTxt=d=>{if(!d)return'';const x=new Date(d+'T12:00');return x.getDate()+' '+MONTHS[x.getMonth()].slice(0,3)+' '+x.getFullYear()};
const monTxt=d=>{if(!d)return'';const x=new Date(d+'T12:00');return MONTHS[x.getMonth()].slice(0,3)+' '+x.getFullYear()};
let API=null,S=null,F={},base={},cur={},open=null,root=null,depth=0,closing=false,running=false,PG=null;
let U=null;  // the athlete's units: what the dialog shows

function units(imp){const K=1.609344,L=2.20462;return imp?{dist:'mi',pace:'/mi',wt:'lb',
    toD:(u,v)=>u==='km'?Math.round(v/K):u==='kg'?Math.round(v*L*2)/2:u==='s/km'?Math.round(v*K):v,
    fromD:(u,x)=>u==='km'?Math.round(x*K):u==='kg'?Math.round(x/L*10)/10:u==='s/km'?Math.round(x/K):x,
    step:(f)=>f.u==='km'?25:f.u==='kg'?1:f.u==='s/km'?5:(f.step||1),paceS:s=>Math.round(s*K)}
  :{dist:'km',pace:'/km',wt:'kg',toD:(u,v)=>v,fromD:(u,x)=>x,step:f=>f.u==='s/km'?5:(f.step||1),paceS:s=>s}}
const UNIT_TXT=u=>u==='km'?U.dist:u==='kg'?U.wt:u==='s/km'?U.pace:u==='h'?'h':u||'';

// ---------- formatting ----------
function fmt(k,v){const f=F[k];if(v==null)return'not set';
  switch(f.t){case'pace':return mss(U.toD('s/km',v))+U.pace;case'slider':return Math.round(v*100)+'%';
    case'zones':return v.slice(0,4).map(z=>z[1]).join(' · ');case'paces':return v.map(p=>mss(U.paceS(unmss(p)))).join(', ');
    case'month':return MONTHS[v-1];case'hour':return v+':00';case'date':return dayTxt(v);
    case'enum':return(f.opts.find(o=>o[0]===v)||[0,v])[1];default:return U.toD(f.u,v)+(f.u?' '+UNIT_TXT(f.u):'')}}
const changed=()=>S.fields.map(f=>f.k).filter(k=>!same(cur[k],base[k]));

function problems(){const e={},v=cur;
  S.fields.forEach(f=>{const x=v[f.k];if(x==null)return;
    if(f.min!=null&&typeof x==='number'&&(isNaN(x)||x<f.min||x>f.max))e[f.k]=f.t==='slider'?`Between ${f.min*100} and ${f.max*100}%.`:`Between ${U.toD(f.u,f.min)} and ${U.toD(f.u,f.max)}.`;
    if(f.t==='pace'&&isNaN(x))e[f.k]='Write it as m:ss, e.g. 4:25.'});
  if(!e['hr.rest']&&!(v['hr.rest']<v['hr.lt1']))e['hr.rest']=`Must be below LT1 (${v['hr.lt1']}).`;
  if(!e['hr.lt1']&&!(v['hr.lt1']<v['hr.lthr']))e['hr.lt1']=`Must be below LTHR (${v['hr.lthr']}).`;
  if(!e['hr.lthr']&&!(v['hr.lthr']<=v['hr.max']))e['hr.lthr']=`Can't be above max HR (${v['hr.max']}).`;
  if(v['hr.zones'][3][1]>=v['hr.max'])e['hr.zones']=`Z4 must end below max HR (${v['hr.max']}).`;
  if(!(v['shoes.warn_km']<v['shoes.limit_km']))e['shoes.warn_km']='Must be below “Replace at”.';
  if(!v.ref_paces.length)e.ref_paces='Keep at least one pace.';
  return e}

// what a field falls back to when not set, and where the stepper starts from
function fallback(k){const d=S.data,first=d.first?d.first.slice(0,7)+'-01':null,today=new Date();
  if(k==='hr.ref')return 5*Math.floor((cur['hr.lt1']-5)/5);
  if(k==='body_weight_kg')return 70;
  if(k==='recent_from')return first;
  if(k==='drift_from')return cur.recent_from||first;
  if(k==='calendar_from'){const s=cur.season_start_month,y=today.getFullYear()-2-(today.getMonth()+1<s?1:0);const c=`${y}-${String(s).padStart(2,'0')}-01`;return first&&first>c?first:c}
  return null}

// hints from the athlete's own data: {txt, use}
function hint(k){const h=S.data.hints[k];
  if(k==='hr.lt1'){const r=Math.round(.85*cur['hr.lthr']);return{txt:`≈ 85% of LTHR ${cur['hr.lthr']}: <b>${r}</b> (rule of thumb; a steady hour with drift under 5% confirms it)`,use:r}}
  if(k==='hr.ref'){const r=5*Math.floor((cur['hr.lt1']-5)/5);return{txt:`LT1 − 5, rounded down to 5: <b>${r}</b>`,use:r}}
  if(!h)return null;
  if(h.value!=null)return{txt:`${esc(h.text)}: <b>${h.value}</b>`+(h.name?` (${esc(h.name)}, ${monTxt(h.date)})`:''),use:h.value};
  if(h.range)return{txt:`${esc(h.text)} <b>${h.range[0]}–${h.range[1]}</b>`};
  if(h.pace)return{txt:`${esc(h.text)}: <b>${mss(U.paceS(h.pace[0]))}–${mss(U.paceS(h.pace[1]))}</b>${U.pace}`};
  return null}

// ---------- the dialog ----------
const narrow=()=>matchMedia('(max-width:760px)').matches;
function frame(){root=document.createElement('div');
  root.innerHTML=`<div class="pcs-back"></div><div class="pcs" role="dialog" aria-modal="true" aria-label="Settings" tabindex="-1">
    <div class="pcs-head"><b>Settings</b><span class="pcs-sub">saved to config.json, then the pages rebuild</span><button type="button" class="pcs-x" aria-label="Close" title="Close">✕</button></div>
    <nav class="pcs-nav"></nav><div class="pcs-main"><a class="pcs-back-link">‹ Settings</a></div>
    <div class="pcs-bar"><div class="what"></div><button type="button" class="pcs-btn" data-a="discard">Discard</button><button type="button" class="pcs-btn pri" data-a="review">Review &amp; save</button></div></div>`;
  document.body.appendChild(root);document.body.classList.add('pcs-lock')}
const $=s=>root.querySelector(s),$$=s=>[...root.querySelectorAll(s)];

function navHTML(){const ch=changed(),v=cur;
  const sum={hr:()=>`LT1 ${v['hr.lt1']} · LTHR ${v['hr.lthr']} · max ${v['hr.max']}`,pace:()=>`threshold ${fmt('threshold_pace_s_per_km',v.threshold_pace_s_per_km)}`,
    body:()=>(v.body_weight_kg!=null?fmt('body_weight_kg',v.body_weight_kg)+' · ':'')+`short night ${v.short_night_h} h`,
    shoes:()=>`amber ${U.toD('km',v['shoes.warn_km'])} · replace ${U.toD('km',v['shoes.limit_km'])} ${U.dist}`,
    display:()=>`${v.units} · ${v.timezone}`,dates:()=>v.recent_from?`recent views from ${monTxt(v.recent_from)}`:'all from your first run',
    log:()=>S.log.length?`${S.log.length} change${S.log.length>1?'s':''}`:'nothing yet',hand:()=>'sources, plugins, scripts'};
  const groups=S.groups.concat([{id:'log',name:'Change log',more:1},{id:'hand',name:'Not editable here',more:1}]);
  let x='<div class="pcs-h">SETTINGS</div>',more=false;
  groups.forEach(g=>{if(g.more&&!more){more=true;x+='<div class="pcs-h more">MORE</div>'}
    const c=ch.some(k=>F[k].g===g.id);
    x+=`<a data-g="${g.id}" class="${c?'chg':''} ${open===g.id?'on':''}" href="#" role="button"><span class="n">${esc(g.name)}</span><span class="dot" title="changed"></span><span class="s">${esc(sum[g.id]())}</span><span class="chev">›</span></a>`});
  $('.pcs-nav').innerHTML=x}

function fieldHTML(f){const k=f.k,id='pcs-'+k.replace(/\W/g,'_'),v=cur[k];
  const lbl=`<label for="${id}">${esc(f.label)}</label>${!S.set.includes(k)&&'default' in f&&f.default!=null?'<span class="pcs-def">default</span>':''}`;
  const head=`<div class="pcs-fl">${lbl}<div class="pcs-fh">${esc(f.help||'')}</div>${f.uses?`<ul class="pcs-uses">${f.uses.map(u=>`<li>${esc(u)}</li>`).join('')}</ul>`:''}</div>`;
  const tail=`<div class="pcs-hint" data-hint="${k}" hidden></div><div class="pcs-unset" data-unset="${k}"></div>
    <div class="pcs-was">was ${esc(fmt(k,base[k]))} · <button type="button" class="pcs-lk" data-undo="${k}">undo</button></div>
    <button type="button" class="pcs-lk" data-reset="${k}" hidden></button><div class="pcs-fe"></div>`;
  const stp=inp=>`<div class="pcs-stp"><button type="button" data-step="-1" data-k="${k}" aria-label="less">−</button>${inp}<button type="button" data-step="1" data-k="${k}" aria-label="more">+</button></div>`;
  let c='';
  if(f.t==='int'||f.t==='num')c=stp(`<input id="${id}" type="number" inputmode="decimal" data-k="${k}">`)+(f.u?`<span class="pcs-u">${UNIT_TXT(f.u)}</span>`:'');
  else if(f.t==='pace')c=stp(`<input id="${id}" type="text" inputmode="numeric" data-k="${k}">`)+`<span class="pcs-u">${U.pace}</span>`;
  else if(f.t==='slider')c=`<div class="pcs-sld"><input id="${id}" type="range" min="${f.min*100}" max="${f.max*100}" step="${f.step*100}" data-k="${k}" list="${id}-dl"><datalist id="${id}-dl"><option value="${Math.round(f.default*100)}"></option></datalist><output data-out="${k}"></output></div>`;
  else if(f.t==='hour')c=`<div class="pcs-sld"><input id="${id}" type="range" min="${f.min}" max="${f.max}" step="1" data-k="${k}"><output data-out="${k}"></output></div>`;
  else if(f.t==='month')c=`<div class="pcs-months" id="${id}">${MONTHS.map((m,i)=>`<button type="button" data-k="${k}" data-val="${i+1}">${m.slice(0,3)}</button>`).join('')}</div>`;
  else if(f.t==='enum')c=`<div class="pcs-tg" id="${id}">${f.opts.map(([a,b])=>`<button type="button" data-k="${k}" data-val="${esc(a)}">${esc(b)}</button>`).join('')}</div>`;
  else if(f.t==='tz')c=`<select id="${id}" data-k="${k}">${S.timezones.map(z=>`<option>${esc(z)}</option>`).join('')}</select>`;
  else if(f.t==='date')c=`<div class="pcs-date" data-date="${k}"><select data-dp="d" aria-label="day">${Array.from({length:31},(_,i)=>`<option>${i+1}</option>`).join('')}</select>`
    +`<select data-dp="m" aria-label="month">${MONTHS.map((m,i)=>`<option value="${i+1}">${m.slice(0,3)}</option>`).join('')}</select><select data-dp="y" aria-label="year"></select></div>`
    +`<button type="button" class="pcs-lk" data-setdate="${k}">Set a date</button>`;
  const wide=f.t==='month'||f.t==='date';
  return `<div class="pcs-f${wide?'':''}" data-f="${k}">${head}<div class="pcs-fc"><div class="pcs-ctl">${c}</div>${tail}</div>${f.warn?`<div class="pcs-fw">⚠ ${esc(f.warn)}</div>`:''}</div>`}

function zonesHTML(f){const cmp=S.zones_compare;
  return `<div class="pcs-f wide" data-f="hr.zones"><div class="pcs-fl"><span class="pcs-lb">${esc(f.label)}</span><div class="pcs-fh">${esc(f.help)}</div></div>
  <div class="pcs-zw"><div class="pcs-zbar"></div><div class="pcs-zaxis"></div><div class="pcs-ztab"></div>
  <div class="pcs-zbtns"><button type="button" class="pcs-btn" data-a="friel"></button>${cmp?`<button type="button" class="pcs-btn" data-a="zcmp">Use ${esc(cmp.label||'the comparison')} zones</button>`:''}</div>
  <div class="pcs-lt1"></div><div class="pcs-was">was ${fmt('hr.zones',base['hr.zones'])} · <button type="button" class="pcs-lk" data-undo="hr.zones">undo</button></div><div class="pcs-fe"></div></div>
  <div class="pcs-fw">⚠ ${esc(f.warn)}</div></div>`}
function pacesHTML(f){const ps=w=>`<div class="pcs-stp sm"><button type="button" data-pg="${w}" data-dir="-5" aria-label="faster">−</button><span class="pcs-pv" data-pgv="${w}"></span><button type="button" data-pg="${w}" data-dir="5" aria-label="slower">+</button></div>`;
  return `<div class="pcs-f wide" data-f="ref_paces"><div class="pcs-fl"><span class="pcs-lb">${esc(f.label)}</span><div class="pcs-fh">${esc(f.help)}</div></div>
  <div class="pcs-pw"><div class="pcs-pgen">From ${ps('from')} to ${ps('to')} every <select data-a="pev">${[15,20,30,60].map(e=>`<option value="${e}">${mss(e)}</option>`).join('')}</select> <span class="pcs-unset" data-pcustom></span></div>
  ${S.data.hist.length?'<div class="pcs-hist"></div>':''}<div class="pcs-chips"></div><div class="pcs-pnote"></div>
  <div class="pcs-was">was ${esc(fmt('ref_paces',base.ref_paces))} · <button type="button" class="pcs-lk" data-undo="ref_paces">undo</button></div><button type="button" class="pcs-lk" data-reset="ref_paces" hidden></button><div class="pcs-fe"></div></div></div>`}
function shoesHTML(){return S.data.shoes.length?`<div class="pcs-f wide" data-f="_shoes"><div class="pcs-fl"><span class="pcs-lb">Your shoes against the limits</span><div class="pcs-fh">Drag the two dashed lines, or set them below. Retired shoes are left out.</div></div><div class="pcs-shoes"><div class="rows"></div><div class="lines"></div></div></div>`:''}
function timelineHTML(){return S.data.months.length?`<div class="pcs-f wide" data-f="_tl"><div class="pcs-fl"><span class="pcs-lb">Your running, month by month</span><div class="pcs-fh">Each marker is one of the three dates below: drag it to move where that view starts. Blue is running with heart rate, grey without: views that need heart rate read badly where it is grey.</div></div><div class="pcs-tl"></div><div class="pcs-legend"><span><i style="background:var(--s1)"></i>km with heart rate</span><span><i style="background:var(--ink-3);opacity:.5"></i>km without</span></div></div>`:''}
function logHTML(){return S.log.length?`<div style="overflow-x:auto"><table><thead><tr><th>When</th><th>Setting</th><th>Change</th><th>Why</th></tr></thead><tbody>${S.log.map(r=>{const f=F[r.key];
    return `<tr><td>${dayTxt(r.at.slice(0,10))}</td><td>${esc(f?f.label:r.key)}</td><td class="ch">${esc(f?fmt(r.key,r.from):r.from)} → ${esc(f?fmt(r.key,r.to):r.to)}</td><td class="why">${esc(r.why||'')}</td></tr>`}).join('')}</tbody></table></div>`
  :'<p class="pcs-empty">No changes made here yet.</p>'}

function build(){let x='';
  const groups=S.groups.concat([{id:'log',name:'Change log',desc:'Every change made here, with the reason if you gave one. The next review reads it, so a changed setting isn\'t mistaken for a change in fitness. Changes made by hand in config.json aren\'t listed.'},
    {id:'hand',name:'Not editable here',desc:'These run code or change how your data is read, so the pages can\'t change them: edit config.json by hand, or ask the agent.'}]);
  groups.forEach(g=>{x+=`<section class="pcs-grp" data-g="${g.id}"><h2>${esc(g.name)}</h2><p class="pcs-gd">${esc(g.desc)}</p>`;
    if(g.id==='shoes')x+=shoesHTML();if(g.id==='dates')x+=timelineHTML();
    S.fields.filter(f=>f.g===g.id).forEach(f=>{x+=f.t==='zones'?zonesHTML(f):f.t==='paces'?pacesHTML(f):fieldHTML(f)});
    if(g.id==='log')x+=logHTML();
    if(g.id==='hand')x+='<dl>'+S.hand.map(([a,b])=>`<dt>${esc(a)}</dt><dd>${esc(b)}</dd>`).join('')+'</dl>';
    x+='</section>'});
  x+='<div class="pcs-rev"></div>';
  $('.pcs-main').insertAdjacentHTML('beforeend',x);
  const ys=[];for(let y=new Date().getFullYear();y>=1990;y--)ys.push(`<option>${y}</option>`);$$('select[data-dp="y"]').forEach(s=>s.innerHTML=ys.join(''));
  wire()}

// ---------- events ----------
function setVal(k,v){cur[k]=v;update(true)}
function wire(){
  root.addEventListener('click',e=>{const a=e.target.closest('a[data-g]');if(a){e.preventDefault();go(a.dataset.g);return}
    if(e.target.closest('.pcs-back-link')){e.preventDefault();history.back();return}
    if(e.target.closest('.pcs-x')){close();return}
    const b=e.target.closest('button');if(!b)return;const d=b.dataset;
    if(d.val!==undefined){const f=F[d.k];setVal(d.k,f.t==='month'?+d.val:d.val)}
    else if(d.step){const f=F[d.k];let x=cur[d.k];if(x==null||isNaN(x))x=fallback(d.k)||f.min;
      let y=U.toD(f.u,x)+(+d.step)*U.step(f);y=U.fromD(f.u,y);y=Math.max(f.min,Math.min(f.max,y));setVal(d.k,f.t==='num'?Math.round(y*10)/10:Math.round(y))}
    else if(d.use){setVal(d.use,+d.v)}
    else if(d.undo){if(d.undo==='ref_paces')PG=null;setVal(d.undo,copy(base[d.undo]))}
    else if(d.reset){if(d.reset==='ref_paces')PG=null;setVal(d.reset,copy(F[d.reset].default))}
    else if(d.setdate){setVal(d.setdate,cur[d.setdate]?null:fallback(d.setdate))}
    else if(d.pg){pgStep(d.pg,+d.dir)}
    else if(d.prm!==undefined){cur.ref_paces=cur.ref_paces.filter((x,i)=>i!==+d.prm);PG=null;update(true)}
    else if(d.a==='padd')addPace();
    else if(d.a==='friel'){const l=cur['hr.lthr'],b=[.85,.9,.95].map(f=>Math.round(f*l)).concat([l]);setZ(b.map(x=>x-1))}
    else if(d.a==='zcmp')setZ(S.zones_compare.zones.slice(0,4).map(z=>z[1]));
    else if(d.a==='zmatch'){const u=cur['hr.zones'].slice(0,4).map(z=>z[1]);u[0]=cur['hr.lt1'];fixUps(u);setZ(u)}
    else if(d.a==='discard'){S.fields.forEach(f=>cur[f.k]=copy(base[f.k]));PG=null;update(true)}
    else if(d.a==='review')review();
    else if(d.a==='back'){$('.pcs-rev').classList.remove('on');$('.pcs').classList.remove('reviewing')}
    else if(d.a==='save')save();
    else if(d.a==='reload')location.reload()});
  root.addEventListener('input',e=>{const el=e.target,k=el.dataset.k;
    if(el.closest('[data-date]')){const w=el.closest('[data-date]'),dk=w.dataset.date,g=p=>w.querySelector(`[data-dp="${p}"]`).value;
      const y=+g('y'),m=+g('m'),dd=Math.min(+g('d'),new Date(y,m,0).getDate());cur[dk]=`${y}-${String(m).padStart(2,'0')}-${String(dd).padStart(2,'0')}`;update(true);return}
    if(el.dataset.zi!==undefined)return;
    if(!k)return;const f=F[k];let v=el.value;
    if(f.t==='int'||f.t==='hour')v=v===''?(f.default===null?null:NaN):U.fromD(f.u,parseFloat(v));
    else if(f.t==='num')v=v===''?(f.default===null?null:NaN):U.fromD(f.u,parseFloat(v));
    else if(f.t==='slider')v=Math.round(parseFloat(v))/100;
    else if(f.t==='pace'){const s=unmss(v);v=isNaN(s)?NaN:U.fromD('s/km',s)}
    if(f.t==='int'&&typeof v==='number'&&!isNaN(v))v=Math.round(v);
    cur[k]=v;update(el.type==='range'||el.tagName==='SELECT')});
  root.addEventListener('change',e=>{const el=e.target;
    if(el.dataset.zi!==undefined){const u=cur['hr.zones'].slice(0,4).map(z=>z[1]);u[+el.dataset.zi]=parseInt(el.value,10)||u[+el.dataset.zi];fixUps(u);setZ(u)}
    if(el.dataset.a==='pev'){pg().every=+el.value;pgMake()}});
  root.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();if($('.pcs-rev.on')&&!running){$('.pcs-rev').classList.remove('on');$('.pcs').classList.remove('reviewing')}else if(!$('.pcs-rev.on'))close()}
    if(e.key==='Enter'&&e.target.dataset.a==='paddin'){e.preventDefault();addPace()}});
  drag('.pcs-zbar','.hd',(el,f)=>{const lo=ZLO(),hi=ZHI(),i=+el.dataset.i,u=cur['hr.zones'].slice(0,4).map(z=>z[1]);
    let b=Math.round(lo+f*(hi-lo)-.5);b=Math.max(i?u[i-1]+1:lo+1,Math.min(i<3?u[i+1]-1:cur['hr.max']-1,b));if(b!==u[i]){u[i]=b;setZ(u)}});
  drag('.pcs-shoes .lines','.mk',(el,f)=>{const k=el.dataset.dk,M=SMAX(),st=U.step(F[k]);let v=U.fromD('km',Math.round(U.toD('km',f*M)/st)*st);
    v=k==='shoes.warn_km'?Math.min(v,cur['shoes.limit_km']-10):Math.max(v,cur['shoes.warn_km']+10);if(v!==cur[k])setVal(k,v)});
  drag('.pcs-tl','.mk',(el,f)=>{const ms=months(),i=Math.min(ms.length-1,Math.floor(f*ms.length)),k=el.dataset.dk,d=ms[i][0]+'-01';
    if((cur[k]||'').slice(0,7)!==d.slice(0,7))setVal(k,d)})}
// a pointer drag on a handle inside box: onfrac(handle, 0–1 across box). The box keeps the capture, its insides are redrawn.
function drag(boxSel,handleSel,onfrac){const box=$(boxSel);if(!box)return;let which=null;
  box.addEventListener('pointerdown',e=>{const h=e.target.closest(handleSel);if(!h)return;
    which=h.dataset.i!=null?`${handleSel}[data-i="${h.dataset.i}"]`:`${handleSel}[data-dk="${h.dataset.dk}"]`;box.setPointerCapture(e.pointerId);e.preventDefault()});
  box.addEventListener('pointermove',e=>{if(!which)return;const r=box.getBoundingClientRect(),h=box.querySelector(which);
    if(h)onfrac(h,Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)))});
  const end=()=>which=null;box.addEventListener('pointerup',end);box.addEventListener('pointercancel',end)}

// ---------- zones ----------
function fixUps(u){for(let i=1;i<4;i++)if(u[i]<=u[i-1])u[i]=u[i-1]+1}
function setZ(u){cur['hr.zones']=[[0,u[0]],[u[0]+1,u[1]],[u[1]+1,u[2]],[u[2]+1,u[3]],[u[3]+1,999]];update(true)}
const ZLO=()=>Math.min(110,base['hr.zones'][0][1]-30,cur['hr.zones'][0][1]-5),ZHI=()=>Math.max(cur['hr.max'],cur['hr.zones'][3][1]+5)+2,zx=b=>(b-ZLO())/(ZHI()-ZLO())*100;
function zones(){const z=cur['hr.zones'],u=z.slice(0,4).map(r=>r[1]),lo=ZLO(),hi=ZHI(),bz=base['hr.zones'],ed=[lo].concat(u.map(x=>x+.5)).concat([hi]);
  let s='';for(let i=0;i<5;i++){const a=zx(ed[i]),b=zx(ed[i+1]);s+=`<div class="seg${i?'':' first'}${i===4?' last':''}" style="left:${a}%;width:${b-a}%;background:var(--z${i+1})"></div><span class="zl" style="left:${(a+b)/2}%">Z${i+1}</span>`}
  s+=`<div class="lt1m" style="left:${zx(cur['hr.lt1']+.5)}%"><span>LT1 ${cur['hr.lt1']}</span></div>`;
  u.forEach((x,i)=>s+=`<div class="hd" data-i="${i}" style="left:${zx(x+.5)}%" title="Top of Z${i+1}: ${x} bpm" role="slider" aria-label="Top of Z${i+1}" aria-valuenow="${x}"><i></i></div>`);
  $('.pcs-zbar').innerHTML=s;
  let ax='';for(let t=Math.ceil(lo/10)*10;t<=hi;t+=10)if(zx(t)>3&&zx(t)<97)ax+=`<span style="left:${zx(t)}%">${t}</span>`;$('.pcs-zaxis').innerHTML=ax;
  const nm=['easy','steady','tempo','threshold','hard'],ztab=$('.pcs-ztab'),foc=document.activeElement&&ztab.contains(document.activeElement)?document.activeElement.dataset.zi:null;
  if(foc==null){let t='';for(let i=0;i<5;i++)t+=`<div class="zn"><i style="background:var(--z${i+1})"></i>Z${i+1}</div><div class="zr ${i<4&&u[i]!==bz[i][1]?'c':''}">${i?z[i][0]+' –':'up to'} ${i<4?`<input type="number" inputmode="numeric" value="${u[i]}" data-zi="${i}" aria-label="Top of Z${i+1}">`:'and up'}</div><div class="zd">${nm[i]}</div>`;ztab.innerHTML=t}
  $('[data-a="friel"]').textContent=`From LTHR ${cur['hr.lthr']} (Friel)`;
  const l1=cur['hr.lt1'],zi=z.findIndex(r=>l1>=r[0]&&l1<=r[1]);
  $('.pcs-lt1').innerHTML=l1===u[0]?`The top of Z1 is your LT1 (${l1} bpm), so “Z1” and “easy” mean the same here.`
    :`LT1 (${l1} bpm) falls in Z${zi+1}; the top of Z1 is ${u[0]}, so “Z1” and “easy” differ by ${Math.abs(l1-u[0])} bpm. That's fine with zones from your watch. <button type="button" class="pcs-lk" data-a="zmatch">Make Z1 end at LT1</button>`}

// ---------- paces ----------
const PEV=[15,20,30,60];
function pg(){if(PG)return PG;const s=cur.ref_paces.map(p=>U.paceS(unmss(p))).filter(x=>!isNaN(x)).sort((a,b)=>b-a),d=s.length>1?s[0]-s[1]:30;
  const reg=s.length>1&&s.every((x,i)=>!i||s[i-1]-x===d)&&PEV.includes(d);return PG={from:s[0]||420,to:s[s.length-1]||240,every:reg?d:30,custom:!reg}}
function pgStep(w,dir){const p=pg();p[w]+=dir;if(p.from<p.to+p.every||p.to<120||p.from>900)p[w]-=dir;else pgMake()}
function pgMake(){const p=pg(),o=[];for(let x=p.from;x>=p.to&&o.length<12;x-=p.every)o.push(mss(U.fromD('s/km',x)));p.custom=false;cur.ref_paces=o;update(true)}
function addPace(){const el=$('[data-a="paddin"]'),s=unmss(el.value);if(isNaN(s)){el.focus();return}
  const v=U.fromD('s/km',s),all=[...new Set(cur.ref_paces.map(unmss).concat([v]))].sort((a,b)=>b-a);cur.ref_paces=all.map(mss);PG=null;update(true)}
function near(skm){return S.data.hist.reduce((a,[b,n])=>a+(b+5>=skm-10&&b+5<skm+10?n:0),0)}
function paces(){const p=pg();$('[data-pgv="from"]').textContent=mss(p.from);$('[data-pgv="to"]').textContent=mss(p.to);$('[data-a="pev"]').value=p.every;
  $('[data-pcustom]').textContent=p.custom?'(a custom list: changing these replaces it)':'';
  const list=cur.ref_paces.map(t=>[t,unmss(t)]).filter(x=>!isNaN(x[1])),h=S.data.hist,hist=$('.pcs-hist');
  if(hist){const lo=Math.min(230,...list.map(x=>x[1]-20)),hi=Math.max(500,...list.map(x=>x[1]+20)),px=s=>(hi-s)/(hi-lo)*100,mx=Math.max(...h.map(x=>x[1]));let x='';
    h.filter(([b])=>b>=lo&&b+10<=hi).forEach(([b,n])=>{const l=px(b+10),w=px(b)-l;x+=`<i style="left:${l}%;width:${w}%;height:${n/mx*100}%" title="${mss(U.paceS(b))}–${mss(U.paceS(b+10))}${U.pace}: ${n} km"></i>`});
    list.forEach(([t,v])=>x+=`<b class="${near(v)<15?'thin':''}" style="left:${px(v)}%"><span>${mss(U.paceS(v))}</span></b>`);
    for(let m=Math.ceil(U.paceS(lo)/60)*60;m<=U.paceS(hi);m+=60){const s=m/(U.paceS(1000)/1000);if(px(s)>2&&px(s)<98)x+=`<em style="left:${px(s)}%">${mss(m)}</em>`}
    hist.innerHTML=x}
  const chips=$('.pcs-chips'),foc=document.activeElement&&document.activeElement.dataset.a==='paddin',typed=foc?document.activeElement.value:'';
  chips.innerHTML=cur.ref_paces.map((t,i)=>{const v=unmss(t),n=h.length?near(v):99;return `<span class="pcs-pc ${n<15?'thin':''}" title="${h.length?n+' km near it in the last 12 months':''}">${mss(U.paceS(v))}<button type="button" data-prm="${i}" aria-label="remove ${esc(t)}">×</button></span>`}).join('')
    +`<span class="pcs-padd"><input type="text" inputmode="numeric" placeholder="m:ss" data-a="paddin" aria-label="add a pace"><button type="button" class="pcs-lk" data-a="padd">+ add</button></span>`;
  if(foc){const el=$('[data-a="paddin"]');el.value=typed;el.focus()}
  const thin=h.length?list.filter(([t,v])=>near(v)<15):[];
  $('.pcs-pnote').innerHTML=!h.length?'':thin.length?`<span class="pcs-tdot"></span> ${thin.map(x=>mss(U.paceS(x[1]))).join(', ')}: under 15 km of running near ${thin.length>1?'each':'it'} in the last 12 months, so ${thin.length>1?'those lines':'that line'} will be thin.`:'Every pace has plenty of running near it.'}

// ---------- shoes ----------
// the scale follows the saved limit, not the one being dragged (else the line runs away from the pointer)
const SMAX=()=>Math.max(base['shoes.limit_km']*1.4,1000,...S.data.shoes.map(s=>s.km*1.05));
function shoes(){const box=$('.pcs-shoes');if(!box)return;const w=cur['shoes.warn_km'],l=cur['shoes.limit_km'],M=SMAX(),x=v=>v/M*100;
  const st=km=>km>=l?'bad':km>=w?'warn':'good';
  box.querySelector('.rows').innerHTML=S.data.shoes.slice().sort((a,b)=>b.km-a.km).map(s=>`<div class="row"><span class="nm" title="${esc(s.name)}">${esc(s.name)}</span><span class="bar"><i class="${st(s.km)}" style="width:${x(s.km)}%"></i></span><span class="v">${U.toD('km',s.km)} ${U.dist}</span></div>`).join('');
  let h=[['shoes.warn_km','w','amber',w],['shoes.limit_km','l','replace',l]].map(([k,c,n,v])=>`<div class="mk ${c}" data-dk="${k}" style="left:${Math.min(100,x(v))}%" role="slider" aria-label="${n}"><span>${n} ${U.toD('km',v)}</span><i></i></div>`).join('');
  const step=M>1500?500:200;for(let t=0;t<=M;t+=step)if(x(t)<95)h+=`<em style="left:${x(t)}%">${U.toD('km',t)}</em>`;
  box.querySelector('.lines').innerHTML=h}

// ---------- the date timeline ----------
let MS=null;
function months(){if(MS)return MS;const mm=Object.fromEntries(S.data.months.map(([m,a,b])=>[m,[a,b]])),n=new Date();MS=[];
  let y=+S.data.months[0][0].slice(0,4),m=+S.data.months[0][0].slice(5,7);const end=`${n.getFullYear()}-${String(n.getMonth()+1).padStart(2,'0')}`;
  for(;;){const k=y+'-'+String(m).padStart(2,'0');MS.push([k,...(mm[k]||[0,0])]);if(k>=end||MS.length>600)break;if(++m>12){m=1;y++}}return MS}
function timeline(){const box=$('.pcs-tl');if(!box)return;const ms=months(),mx=Math.max(...ms.map(r=>r[1]+r[2]))||1,W=100/ms.length;
  const tx=d=>{const i=ms.findIndex(r=>r[0]===d.slice(0,7));return(i<0?(d<ms[0][0]?0:ms.length):i+(+d.slice(8,10)-1)/31)/ms.length*100};
  let h='<div class="bars">'+ms.map(([k,a,b],i)=>`<i style="left:${i*W}%;width:${W}%" title="${monTxt(k+'-01')}: ${U.toD('km',a+b)} ${U.dist}"><b style="height:${a/mx*100}%"></b><s style="height:${b/mx*100}%"></s></i>`).join('')+'</div>';
  S.fields.filter(f=>f.t==='date').forEach((f,r)=>{const set=cur[f.k]!=null,d=set?cur[f.k]:fallback(f.k);if(!d)return;const x=tx(d);
    h+=`<div class="mk ${same(cur[f.k],base[f.k])?'':'c'} ${set?'':'d'}" data-dk="${f.k}" style="left:${x}%;--row:${r}" role="slider" aria-label="${esc(f.label)}"><span class="${x>55?'fl':''}">${esc(f.label)} · ${set?monTxt(d):'not set'}</span><i></i></div>`});
  const span=ms.length>84?2:1;ms.forEach(([k],i)=>{if(k.endsWith('-01')&&(+k.slice(0,4))%span===0)h+=`<em style="left:${i*W}%">${k.slice(0,4)}</em>`});
  box.innerHTML=h}

// ---------- paint everything from cur ----------
function update(sync){const ch=changed(),er=problems();
  $$('.pcs-f[data-f]').forEach(n=>{const k=n.dataset.f;n.classList.toggle('chg',ch.includes(k));n.classList.toggle('err',!!er[k]);const fe=n.querySelector('.pcs-fe');if(fe)fe.textContent=er[k]||''});
  S.fields.forEach(f=>{const n=$(`.pcs-f[data-f="${f.k}"]`);if(!n)return;const v=cur[f.k];
    if(sync){if(f.t==='enum'||f.t==='month')n.querySelectorAll('button[data-val]').forEach(b=>b.classList.toggle('on',String(v)===b.dataset.val));
      else if(f.t==='date'){const w=n.querySelector('[data-date]');w.hidden=v==null;if(v){w.querySelector('[data-dp="d"]').value=+v.slice(8,10);w.querySelector('[data-dp="m"]').value=+v.slice(5,7);w.querySelector('[data-dp="y"]').value=+v.slice(0,4)}
        n.querySelector('[data-setdate]').textContent=v==null?'Set a date':'Clear (use the default)';n.querySelector('[data-setdate]').hidden=f.default!==null}
      else{const el=n.querySelector('input[data-k],select[data-k]');if(el&&document.activeElement!==el)
        el.value=v==null?'':f.t==='slider'?Math.round(v*100):f.t==='pace'?(isNaN(v)?'':mss(U.toD('s/km',v))):(typeof v==='number'?(isNaN(v)?'':U.toD(f.u,v)):v);
        if(el&&v==null&&f.k==='hr.ref')el.placeholder=fallback('hr.ref')}}
    const un=n.querySelector('[data-unset]');if(un)un.textContent=v==null&&f.unset?f.unset.replace(/^not set: /,'Not set: '):'';
    const hn=n.querySelector('[data-hint]');if(hn){const h=hint(f.k);hn.hidden=!h;
      if(h)hn.innerHTML=h.txt+(h.use!=null?(h.use===v?' <span class="ok">✓</span>':` <button type="button" class="pcs-lk" data-use="${f.k}" data-v="${h.use}">Use ${h.use}</button>`):'')}
    const rs=n.querySelector('[data-reset]');if(rs){const d=f.default;rs.hidden=d==null||same(v,d);if(d!=null)rs.textContent='Reset to the default ('+fmt(f.k,d)+')'}});
  $$('output[data-out]').forEach(o=>{const k=o.dataset.out,v=cur[k];o.textContent=k==='easy_share'?Math.round(v*100)+'%':v===0?'midnight':v+':00'});
  zones();paces();shoes();timeline();navHTML();
  const n=ch.length,ne=Object.keys(er).length;$('.pcs-bar').classList.toggle('show',n>0||ne>0);
  $('.pcs-bar .what').innerHTML=ne?`<b class="bad">${ne} ${ne>1?'problems':'problem'} to fix</b><span class="w">${esc(F[Object.keys(er)[0]].label+': '+Object.values(er)[0])}</span>`
    :`<b>${n} change${n>1?'s':''}</b><span class="w">${esc(ch.map(k=>F[k].label+' '+fmt(k,cur[k])).join(' · '))}</span>`;
  $('[data-a="review"]').disabled=ne>0||n===0}

// ---------- groups, phone list, back button ----------
function go(id,push=true){open=id;const pcs=$('.pcs');pcs.classList.toggle('list',!id);pcs.classList.toggle('grpv',!!id);
  $$('.pcs-grp').forEach(s=>s.classList.toggle('on',s.dataset.g===id));$('.pcs-main').scrollTop=0;navHTML();
  if(id&&narrow()&&push){history.pushState({pcs:2},'');depth++}}
addEventListener('popstate',()=>{if(!root)return;
  if(closing){if(depth<=0)finish();return}
  depth=Math.max(0,depth-1);
  if(narrow()&&open&&depth>=1){go(null,false);return}
  if(changed().length&&!confirmClose()){history.pushState({pcs:1},'');depth++;return}
  finish()});
function confirmClose(){if($('.pcs-bar').dataset.sure)return true;$('.pcs-bar').dataset.sure=1;$('.pcs-bar').classList.add('show');
  $('.pcs-bar .what').innerHTML='<b>Close without saving?</b><span class="w">Close again to drop the changes, or save them.</span>';
  setTimeout(()=>{if(root){delete $('.pcs-bar').dataset.sure;update(false)}},4000);return false}
function close(){if(running)return;if(changed().length&&!confirmClose())return;if(depth>0){closing=true;const d=depth;depth=0;history.go(-d)}else finish()}
function finish(){if(!root)return;root.remove();root=null;closing=false;depth=0;document.body.classList.remove('pcs-lock');
  const g=document.querySelector('header.top .srv.set');if(g){g.setAttribute('aria-expanded','false');g.focus()}}

// ---------- review & save ----------
function review(){const ch=changed();
  $('.pcs-rev').innerHTML=`<h2>Save ${ch.length} change${ch.length>1?'s':''}?</h2><ul class="pcs-chl">${ch.map(k=>{const f=F[k];return `<li><div class="g">${esc((S.groups.find(g=>g.id===f.g)||{}).name)}</div><div><b>${esc(f.label)}</b> <span class="v"><s>${esc(fmt(k,base[k]))}</s> → <b>${esc(fmt(k,cur[k]))}</b></span></div>${f.warn?`<div class="pcs-fw">⚠ ${esc(f.warn)}</div>`:''}</li>`}).join('')}</ul>
    <label for="pcs-why">Why? <span class="pcs-unset">(optional: it goes in the change log, and the next review reads it)</span></label><input type="text" class="why" id="pcs-why" maxlength="500" placeholder="e.g. a new lab test, the watch's zones">
    <p class="then">Then config.json is written, your runs are measured again and the pages rebuilt from the data you already have (nothing is pulled from your apps)${S.git_sync?', and the change is committed and pushed':''}. It takes about a minute; this page reloads when it's done.</p>
    <div class="acts"><button type="button" class="pcs-btn" data-a="back">Back</button><button type="button" class="pcs-btn pri" data-a="save">Save &amp; rebuild</button></div><div class="pcs-out"></div>`;
  $('.pcs-rev').classList.add('on');$('.pcs').classList.add('reviewing');$('#pcs-why').focus()}
async function save(){const ch=changed(),body={set:{},was:{},why:$('#pcs-why').value};ch.forEach(k=>{body.set[k]=cur[k];body.was[k]=base[k]});
  const out=$('.pcs-out'),btn=$('[data-a="save"]');btn.disabled=true;$('[data-a="back"]').disabled=true;
  let r,j={};try{r=await fetch(API('settings'),{method:'POST',headers:{'X-Pacecraft':'1','Content-Type':'application/json'},body:JSON.stringify(body)});j=await r.json().catch(()=>({}))}
  catch(e){out.innerHTML='<p class="bad">The server didn\'t answer.</p>';btn.disabled=false;$('[data-a="back"]').disabled=false;return}
  if(r.status!==202){btn.disabled=false;$('[data-a="back"]').disabled=false;
    out.innerHTML=j.errors?'<p class="bad">Not saved:</p><ul class="bad">'+Object.entries(j.errors).map(([k,e])=>`<li>${esc((F[k]||{}).label||k)}: ${esc(e)}</li>`).join('')+'</ul>'
      :`<p class="bad">Not saved: ${esc(j.error||'error '+r.status)}</p>`+(r.status===409&&j.keys?'<button type="button" class="pcs-btn" data-a="reload">Reload the page</button>':'');return}
  running=true;$('.pcs-rev h2').textContent='Saving and rebuilding…';out.innerHTML='<pre>Saving…</pre>';poll()}
async function poll(){let st=null,log='';
  try{st=await(await fetch(API('status'),{cache:'no-store'})).json()}catch(e){}
  try{const r=await fetch(API('log?mode=settings'),{cache:'no-store'});if(r.ok)log=await r.text()}catch(e){}
  const pre=$('.pcs-out pre');if(pre){pre.textContent=log||'Saving…';pre.scrollTop=pre.scrollHeight}
  if(!st||(st.running&&st.running.mode==='settings')){setTimeout(poll,2000);return}
  running=false;const l=(st.last||{}).settings||{};
  if(l.exit===0){$('.pcs-rev h2').textContent='Saved. Reloading…';setTimeout(()=>location.reload(),700);return}
  $('.pcs-rev h2').innerHTML='<span class="bad">It didn\'t go through</span>';
  $('.pcs-out').insertAdjacentHTML('afterbegin','<p class="bad">The log below says why. If config.json was written, the change log has it; otherwise nothing changed.</p><button type="button" class="pcs-btn" data-a="reload">Reload the page</button>')}

// ---------- open ----------
async function openDialog(api){if(root)return;API=api;const want=(/^#settings-(\w+)/.exec(location.hash)||[])[1];frame();
  $('.pcs-main').insertAdjacentHTML('beforeend','<p class="pcs-empty" data-loading>Loading…</p>');
  try{const r=await fetch(API('settings'),{cache:'no-store'});if(!r.ok)throw 0;S=await r.json()}
  catch(e){$('[data-loading]').textContent='The settings couldn\'t be loaded from the server.';return}
  $('[data-loading]').remove();
  F=Object.fromEntries(S.fields.map(f=>[f.k,f]));base={};S.fields.forEach(f=>base[f.k]=copy(S.values[f.k]));cur=copy(base);PG=null;MS=null;
  U=units(S.units==='imperial');build();
  if(/^#settings/.test(location.hash))history.replaceState(history.state,'',location.pathname+location.search);  // a reload doesn't open it again
  history.pushState({pcs:1},'');depth=1;
  const first=S.groups.some(g=>g.id===want)||want==='log'||want==='hand'?want:null;  // #settings-shoes opens on that group
  go(first||(narrow()?null:'hr'),false);if(first&&narrow()){history.pushState({pcs:2},'');depth++}update(true);$('.pcs').focus();
  root.querySelector('.pcs-back').onclick=close}
window.PacecraftSettings={open:openDialog};
})();
