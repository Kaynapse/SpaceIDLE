// Map: the planet view (a world's surface with its five chapter nodes), the chapter sheet (jump to a stage), the Solar System view, test mode.
'use strict';

// ================= MAP =================
// Opened with the MAP button, over everything; the fight keeps running underneath. Built when opened or when something on it changes,
// never redrawn per frame. Two zoom levels: 'planet' (M.world's surface) and 'system' (all eight worlds; M.sel = the world whose card shows).
const M={on:false,level:'planet',world:0,sel:0,sheet:null,taps:0,origin:[0,0]};
const WORLD_STAGES=CHAPTERS_PER_WORLD*STAGES_PER_CHAPTER;
const worldIdx=i=>Math.min(WORLDS.length-1,Math.floor(Math.max(0,i)/WORLD_STAGES));// stage index → world
const reachedW=()=>worldIdx(S.best+1);// the furthest world your progress has opened
const canView=w=>!!MAP[WORLDS[w].key].surface&&(S.test||w<=reachedW());
const shortLabel=i=>`${chap(i)%CHAPTERS_PER_WORLD+1}-${i%STAGES_PER_CHAPTER+1}`;// "5-3"
const worldBossLabel=w=>`the ${WORLDS[w].name} world boss <span class="nw">(${CHAPTERS_PER_WORLD}-${STAGES_PER_CHAPTER})</span>`;
const TEST_URL=/(^|&)test(=|&|$)/.test(location.search.slice(1));
const testShown=()=>S.test||TEST_URL||M.taps>=MAP_TAPS;
const CHECK_ICON='<path d="M5 12l5 5 9-10"/>';
const mapSprite=n=>SPRITE_DIR+SPRITES.map[n].file;
// Art is drawn at a whole number of device pixels per art pixel: the largest that fits the space (never more than the screen's own ratio, rounded up)
function mapScale(w,h,aw,ah){const d=devicePixelRatio||1;for(let k=Math.ceil(d);k>1;k--)if(w*k/d<=aw&&h*k/d<=ah)return k/d;return 1/d;}
const snap=v=>Math.round(v*(devicePixelRatio||1))/(devicePixelRatio||1);// on a whole device pixel
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

// ---- progress, per chapter and world ----
function chapterState(ch0){const first=ch0*STAGES_PER_CHAPTER,done=Math.max(0,Math.min(STAGES_PER_CHAPTER,S.best+1-first));
 return{done,state:chap(stageIdx())===ch0?'here':done>=STAGES_PER_CHAPTER?'done':first>reachIdx()?'lock':'open'};}
const worldDone=w=>Math.max(0,Math.min(WORLD_STAGES,S.best+1-w*WORLD_STAGES));
function worldStatus(w){return w===worldIdx(stageIdx())?'Current':worldDone(w)>=WORLD_STAGES?'Cleared':w<=reachedW()?'Reached':'Locked';}
const chapRange=w=>`Chapters ${w*CHAPTERS_PER_WORLD+1}–${(w+1)*CHAPTERS_PER_WORLD}`;

// ---- open, close, zoom ----
function openMap(){const w=worldIdx(stageIdx());M.on=true;M.sheet=null;M.sel=w;
 if(canView(w)){M.world=w;M.level='planet';}else{M.level='system';if(!canView(M.world))M.world=0;}
 $('map').hidden=false;renderMap();}
function closeMap(){M.on=false;M.sheet=null;$('map').hidden=true;}
function mapZoom(level,w){if(level==='planet'){if(!canView(w))return;M.world=w;}else M.sel=w??M.world;
 M.level=level;M.sheet=null;renderMap();}
function mapZoomIn(){if(M.level!=='system')return;const cur=worldIdx(stageIdx()),w=canView(M.sel)?M.sel:canView(cur)?cur:-1;if(w>=0)mapZoom('planet',w);}
function mapZoomOut(){if(M.level==='planet')mapZoom('system',M.world);}

// ---- drawing ----
// The free space between the header and the foot (hint, cards), in px inside the map's column
function mapArea(){const box=$('mapin').getBoundingClientRect(),h=$('maphead').getBoundingClientRect(),f=$('mapfoot').getBoundingClientRect();
 return{w:box.width,t:h.bottom-box.top,b:f.top-box.top-8};}
function renderMap(){if(!M.on)return;const map=$('map'),sys=M.level==='system';
 map.classList.toggle('sys',sys);map.classList.toggle('calm',calmFx());map.style.setProperty('--zoom',MAP_ZOOM_MS+'ms');
 const k=Math.ceil(devicePixelRatio||1)/(devicePixelRatio||1),st=SPRITES.map.stars.size;// the starfield tile, sharp at any screen ratio
 map.style.backgroundSize=`${st[0]*k}px ${st[1]*k}px`;
 const w=M.world,done=sys?S.best+1:worldDone(w);
 $('maptitle').textContent=sys?'Solar System':WORLDS[w].name;
 $('mapsub').textContent=sys?(done>=ALL_STAGES?`All ${ALL_STAGES} stages cleared`:`Stage ${done+1} of ${ALL_STAGES} · ${ALL_STAGES-done-1} to go`)
  :`${chapRange(w)} · ${done} of ${WORLD_STAGES} stages`;
 $('mapbar').style.width=Math.min(100,done/(sys?ALL_STAGES:WORLD_STAGES)*100)+'%';
 $('mapsysb').hidden=sys;
 $('mapfoot').innerHTML=sys?worldCard(M.sel)+'<p class="maphint">Tap a world to land on it · pinch to zoom</p>'
  :'<p class="maphint">Tap a chapter to pick a stage · pinch or scroll to zoom out</p>'+nextCard();
 $('mapin-btn').disabled=sys?!(canView(M.sel)||canView(worldIdx(stageIdx()))):true;$('mapout-btn').disabled=sys;
 const A=mapArea();
 $('mplanet').innerHTML=canView(w)?planetHTML(w,A):'';
 $('msystem').innerHTML=systemHTML(A);
 $('msystem').style.transformOrigin=`${M.origin[0]}px ${M.origin[1]}px`;// zooming in dives into the world you're going to
 renderSheet();}

function planetHTML(w,A){const m=MAP[WORLDS[w].key],sp=SPRITES.map[m.surface],[W,H]=sp.size,s=mapScale(W,H,A.w,A.b-A.t);
 // a little above the middle: the labels hang below the nodes
 const left=snap((A.w-W*s)/2),top=snap(A.t+Math.max(0,(A.b-A.t-H*s)*.4)),pts=m.nodes.map(([x,y])=>[left+(x+.5)*s,top+(y+.5)*s]);
 let h=`<img class="mart" src="${mapSprite(m.surface)}" alt="${esc(WORLDS[w].name)}" style="left:${left}px;top:${top}px;width:${W*s}px;height:${H*s}px">`
  +`<svg class="mroute" width="${A.w}" height="${A.b+40}" aria-hidden="true"><polyline points="${pts.map(p=>p.join(',')).join(' ')}"/></svg>`;
 pts.forEach(([x,y],c)=>{const ch0=w*CHAPTERS_PER_WORLD+c,{done,state}=chapterState(ch0),place=WORLDS[w].places[c],n=c+1;
  h+=`<button class="mnod ${state}" data-a="mapChapter" data-c="${ch0}" style="left:${x-22}px;top:${y-22}px"`
   +` aria-label="Chapter ${n}, ${esc(place)}, ${done} of ${STAGES_PER_CHAPTER} cleared${state==='lock'?', locked':state==='here'?', you are here':''}">`
   +`${state==='done'?lineIcon(CHECK_ICON):`<b>${n}</b>`}</button>`
   +`<div class="mlab" style="left:${Math.max(4,Math.min(A.w-124,x-60))}px;top:${y+25}px"><span>${n} · ${esc(place)}</span>`
   +`<i>${done}/${STAGES_PER_CHAPTER}${state==='here'?' · you':''}</i></div>`;});
 // The anomaly rift beside its chapter's node: the first spot that stays on the map and clear of the other nodes and of every label
 const rc=riftCh0()-w*CHAPTERS_PER_WORLD;
 if(riftShown()&&pts[rc]){const [px,py]=pts[rc],ok=([dx,dy])=>{const x=px+dx,y=py+dy;return x>=26&&x<=A.w-26&&y>=A.t+22&&y<=A.b-22
    &&pts.every(([qx,qy],c)=>(c===rc||Math.hypot(qx-x,qy-y)>=48)&&!(x>qx-84&&x<qx+134&&y>qy&&y<qy+90));},[dx,dy]=MAP_RIFT.spots.find(ok)||MAP_RIFT.spots[0];
  h+=`<button class="mrift" data-a="mapRift" style="left:${px+dx-22}px;top:${py+dy-22}px;--pulse:${MAP_RIFT.pulse}s" aria-label="Anomaly rift: open the scan">${lineIcon(AN_ICON.rift,24)}</button>`;}
 return h;}

function systemHTML(A){const cx=A.w/2,cy=A.t+(A.b-A.t)/2,cur=worldIdx(stageIdx()),reach=reachedW(),k=Math.ceil(devicePixelRatio||1)/(devicePixelRatio||1);
 const sun=SPRITES.map.sun.size[0]*k;
 let orbits='',h='';
 WORLDS.forEach((wd,w)=>{const o=MAP[wd.key].orbit;
  orbits+=`<ellipse class="${w===cur?'cur':''}${wd.key==='belt'||wd.key==='pluto'?' belt':''}" cx="${cx}" cy="${cy}" rx="${o.r}" ry="${o.r*MAP_ORBIT_Y}"/>`;});
 h+=`<svg class="morbits" width="${A.w}" height="${A.b+40}" aria-hidden="true">${orbits}</svg>`
  +`<img class="mart" src="${mapSprite('sun')}" alt="The Sun" style="left:${snap(cx-sun/2)}px;top:${snap(cy-sun/2)}px;width:${sun}px;height:${sun}px">`;
 WORLDS.forEach((wd,w)=>{const o=MAP[wd.key].orbit,a=o.a*Math.PI/180,x=cx+o.r*Math.cos(a),y=cy+o.r*MAP_ORBIT_Y*Math.sin(a);
  const [sw,sh]=SPRITES.map['planet_'+wd.key].size.map(v=>v*k),gap=sw/2+(w===cur?18:6),est=(wd.name.length+(w===cur?6:0))*7.5;
  const right=Math.cos(a)>=0?x+gap+est<=A.w-4:x-gap-est<4;// beside the planet, away from the sun, unless that runs off the screen
  if(w===M.world)M.origin=[x,y];const rift=riftShown()&&w===Math.floor(riftCh0()/CHAPTERS_PER_WORLD);
  h+=`<button class="mwld${w>reach&&!S.test?' far':''}${w===M.sel?' sel':''}" data-a="mapWorld" data-w="${w}" style="left:${x-22}px;top:${y-22}px"`
   +` aria-label="${esc(wd.name)}, ${worldStatus(w).toLowerCase()}${rift?', anomaly rift':''}"><img src="${mapSprite('planet_'+wd.key)}" alt="" style="width:${sw}px;height:${sh}px"></button>`
   +(w===cur?`<i class="mring" style="left:${x}px;top:${y}px;--r:${Math.max(sw,sh)/2+5}px"></i><i class="mring two" style="left:${x}px;top:${y}px;--r:${Math.max(sw,sh)/2+11}px"></i>`:'')
   +(rift?`<i class="mriftdot" style="left:${x+sw/2-2}px;top:${y-sh/2-6}px"></i>`:'')
   +`<span class="mwlab${w===cur?' cur':''}" style="${right?'left':'right'}:${right?x+gap:A.w-x+gap}px;top:${y-9}px">${esc(wd.name)}${w===cur?' · you':''}</span>`;});
 return h;}

// "Next: Mars · beat the Earth world boss (5-10)": the first world your progress hasn't opened yet; none once every world is open
function nextCard(){const n=reachedW()+1;if(n>=WORLDS.length||S.best+1>=ALL_STAGES)return'';
 return`<button class="mapcard next" data-a="mapNext" data-w="${n}"><img src="${mapSprite('icon_'+WORLDS[n].key)}" alt="">`
  +`<span class="mtx"><b>Next: ${esc(WORLDS[n].name)}</b> · beat ${worldBossLabel(n-1)}</span><span class="mstat">Locked</span></button>`;}
function worldCard(w){const wd=WORLDS[w],st=worldStatus(w),surface=!!MAP[wd.key].surface;
 return`<div class="mapcard world"><div class="mcrow"><img src="${mapSprite('icon_'+wd.key)}" alt=""><div class="mtx"><b>${esc(wd.long||wd.name)}</b>`
  +`<span>${chapRange(w)} · ${wd.places.map(esc).join(', ')}</span></div><span class="mstat ${st.toLowerCase()}">${st}</span></div>`
  +(st==='Locked'?`<p class="mlock">Beat ${worldBossLabel(w-1)} to land here.</p>`:'')
  +(!surface?'<p class="msoon">Surface map arrives with its chapters</p>':canView(w)?`<button class="btn" data-a="mapView" data-w="${w}">View</button>`:'')+'</div>';}

// ---- chapter sheet ----
function renderSheet(){const box=$('mapsheet'),ch0=M.sheet;$('map').classList.toggle('sheeton',ch0!==null);box.hidden=ch0===null;if(ch0===null){box.innerHTML='';return;}
 const w=Math.floor(ch0/CHAPTERS_PER_WORLD),n=ch0%CHAPTERS_PER_WORLD+1,{done}=chapterState(ch0),last=worldBossAt(ch0+1),reach=reachIdx(),here=stageIdx();
 let rows='';
 for(let s=0;s<STAGES_PER_CHAPTER;s++){const i=ch0*STAGES_PER_CHAPTER+s,boss=s===STAGES_PER_CHAPTER-1,champ=championStage(i);
  const kind=boss?'boss':champ?'champ':'norm',what=boss?(last?'World boss · ':'Boss · ')+esc(SPRITES.bosses[bossSlug(ch0+1)].name):champ?'Champion':'';
  const right=i===here?'<span class="mhere">You are here</span>':i<=reach?`<button class="btn mgo" data-a="mapGo" data-i="${i}">Go</button>`
   :`<span class="mlocked">clear ${worldIdx(reach)===w?shortLabel(reach):stageLabel(reach)} first</span>`;
  rows+=`<li class="${i>reach?'off':''}"><i class="mk ${kind}${i<=S.best?' done':''}" aria-hidden="true"></i><b>${shortLabel(i)}</b><span class="mwhat">${what}</span>${right}</li>`;}
 box.innerHTML=`<div class="mshead"><div><span class="mskick">Chapter ${n} of ${CHAPTERS_PER_WORLD}${last?' · World boss chapter':''}</span>`
  +`<h3>${esc(WORLDS[w].places[n-1])}</h3><span class="msdone">${done} / ${STAGES_PER_CHAPTER} cleared</span></div>`
  +`<button class="xbtn" data-a="mapSheetClose" aria-label="Close chapter">${uiIcon('x')}</button></div><ul class="mslist">${rows}</ul>`;}

// ---- taps ----
function mapAction(el){const a=el.dataset.a;
 if(a==='mapOpen')openMap();
 else if(a==='mapClose')closeMap();
 else if(a==='mapSystem'||a==='mapOut')mapZoomOut();
 else if(a==='mapIn')mapZoomIn();
 else if(a==='mapRift'){closeMap();R.anomPick=0;anomOpen();}
 else if(a==='mapChapter'){M.sheet=+el.dataset.c;renderSheet();}
 else if(a==='mapSheetClose'){M.sheet=null;renderSheet();}
 else if(a==='mapNext')mapZoom('system',+el.dataset.w);
 else if(a==='mapView')mapZoom('planet',+el.dataset.w);
 else if(a==='mapWorld'){const w=+el.dataset.w;
  if(canView(w)){mapZoom('planet',w);return;}// one tap dives into the world, centred on it
  M.sel=w;renderMap();// the card says how to get there
  if(w>reachedW()&&!S.test){document.querySelector(`.mwld[data-w="${w}"]`).classList.add('shake');toast(`Reach ${WORLDS[w].name} first`);}}
 else if(a==='mapGo'){const i=+el.dataset.i;if(i>reachIdx())return;if(R.anom){toast('Leave the anomaly first.');return;}setIdx(i);closeMap();toast(`Moved to ${stageLabel(i)}`);saveGame();dirty();}}

// Pinch (two pointers), mouse wheel or trackpad switch zoom levels; the page itself never zooms (touch-action:none on the map)
{const el=$('map'),P=new Map();let d0=0,fired=false,wheel=0,wheelT=0,lastW=0;
 const gap=()=>{const[a,b]=[...P.values()];return Math.hypot(a.x-b.x,a.y-b.y);};
 el.addEventListener('pointerdown',e=>{P.set(e.pointerId,{x:e.clientX,y:e.clientY});if(P.size===2){d0=gap();fired=false;}});
 el.addEventListener('pointermove',e=>{if(!P.has(e.pointerId))return;P.set(e.pointerId,{x:e.clientX,y:e.clientY});
  if(P.size===2&&d0&&!fired){const r=gap()/d0;if(r<0.75){fired=true;mapZoomOut();}else if(r>1.33){fired=true;mapZoomIn();}}});
 const up=e=>{P.delete(e.pointerId);if(P.size<2)d0=0;};
 el.addEventListener('pointerup',up);el.addEventListener('pointercancel',up);
 el.addEventListener('wheel',e=>{if(!e.ctrlKey&&e.target.closest('.mslist'))return;// the stage list scrolls
  e.preventDefault();const now=performance.now();if(now-lastW>250)wheel=0;lastW=now;if(now-wheelT<MAP_ZOOM_MS+150)return;
  wheel+=e.deltaY;if(Math.abs(wheel)>=30){wheelT=now;wheel>0?mapZoomOut():mapZoomIn();wheel=0;}},{passive:false});
 el.addEventListener('gesturestart',e=>e.preventDefault());}// Safari's own pinch-zoom
addEventListener('resize',()=>{if(M.on)renderMap();});

// ---- test mode ----
// Settings › Testing (shown with ?test in the address, or after MAP_TAPS taps on the version line): every stage and world can be reached.
$('version').addEventListener('click',()=>{if(++M.taps===MAP_TAPS){syncSettings();toast('Testing options shown in Settings');}});
function toggleTest(){S.test=!S.test;syncSettings();toast(S.test?'Test mode on: every stage and boss unlocked':'Test mode off');if(M.on)renderMap();}
