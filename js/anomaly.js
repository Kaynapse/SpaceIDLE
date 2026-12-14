// Anomalies: the scan, a run (waves, twists, stars, Depth), Imprint effects on skills, and the run's screens.
'use strict';

// ================= THE RUN =================
// S.anom (saved): depth, scan (the twists on offer, fixed until a run ends), imp (Imprints owned: id → rank), slots (Imprints in the
// skill's upgrade slots). R.anom (not saved): the run in progress {tw, wave, t, depth, i (stage index its enemies are built from), next}.
// Closing the game mid-run loses it: the Dark Matter was paid on Enter. S.anom.run is saved while a run is open, so the next start can say so.
// Up to ANOMALY.cards different twists, in a random order (two cards while there are only two twists)
function anomScan(){if(!S.anom.scan){const a=Object.keys(ANOMALY.twists);
  for(let k=a.length-1;k>0;k--){const j=Math.random()*(k+1)|0;[a[k],a[j]]=[a[j],a[k]];}S.anom.scan=a.slice(0,ANOMALY.cards);}
 return S.anom.scan;}
function anomEnter(k){const tw=anomScan()[k],T=ANOMALY.twists[tw];if(R.anom||S.dm<1||!T)return false;S.dm--;
 R.anom={tw,wave:1,t:0,depth:S.anom.depth,i:Math.min(ALL_STAGES-1,Math.max(0,S.best)+S.anom.depth-1),next:ANOMALY.twists.meteor.every,ban:ANOMALY.banner,dmg0:{...R.dmgBy}};
 resetStage();if(tw==='well')R.pulls.push({x:ARENA_W/2,y:GROUND_MID,r:T.r,pull:T.pull,t:Infinity,well:true});
 S.anom.run=true;anomBanner();play('bossLand');saveGame();dirty();return true;}
// A save loaded with a run still open: the game was closed during it. The run is lost and a new scan comes up.
function anomLostToast(){if(!S.anom.run)return;S.anom.run=false;S.anom.scan=null;toast('Anomaly run lost: the game was closed during it.');}
// Kills inside a run: each wave is one stage's worth of threat; the last one calls a champion, and its death clears the run
function anomKill(e){const A=R.anom;if(e.champ){R.clear=true;return;}
 if((R.threat+=threatOf(e))<STAGE_THREAT-1e-9||R.champ)return;
 if(A.wave<ANOMALY.waves){A.wave++;R.threat=0;if(R.live){const h=R.hero,c=ANOMALY.twists[A.tw].col;fxText(h.x,h.y-HERO_TXT_Y-14,'Wave '+A.wave,c,true);fxRing(h.x,h.y,ANOMALY.waveR,c);play('swoosh');}}
 else callChampion();}
// The run's damage by group (ANOMALY.src), biggest first, as shares of the whole: [[name, 0-1], ...]
function anomBars(d0){const g=Object.entries(ANOMALY.src).map(([n,ks])=>[n,ks.reduce((a,k)=>a+(R.dmgBy[k]||0)-(d0[k]||0),0)]).filter(x=>x[1]>0).sort((a,b)=>b[1]-a[1]),all=g.reduce((a,x)=>a+x[1],0);
 return g.slice(0,ANOMALY.bars).map(([n,d])=>[n,d/all]);}
// The rift: runs are fought where your best stage is, so that chapter (0-based) carries the Map's marker while a run can be started
const riftCh0=()=>Math.floor(Math.max(0,S.best)/STAGES_PER_CHAPTER), riftShown=()=>S.dm>=1&&!R.anom;
const anomStars=t=>t<=ANOMALY.stars[1]?3:t<=ANOMALY.stars[0]?2:1;
// How a run ends. 2 or 3 stars at your own Depth: one Depth deeper, the Dark Matter back, and the twist's Imprint if you don't own it
// (it goes straight into a free open slot). Anything else pays nothing; Depth never drops.
function anomEnd(win){const A=R.anom,T=ANOMALY.twists[A.tw],stars=win?anomStars(A.t):0,deep=stars>=2&&A.depth===S.anom.depth;let got=null;
 if(deep){S.anom.depth++;S.dm++;
  if(!S.anom.imp[T.imp]){S.anom.imp[T.imp]=1;got=T.imp;const s=S.anom.slots.indexOf(null);if(s>=0&&s<skillSlotsOpen())S.anom.slots[s]=got;}}
 R.anomRes={win,stars,t:A.t,tw:A.tw,depth:A.depth,got,deep,bars:anomBars(A.dmg0)};R.anom=null;R.anomFade=ANOMALY.fade;S.anom.run=false;S.anom.scan=null;R.death=R.clear=R.hold=false;$('anin').hidden=true;
 resetStage();play(win?'clear':'fall');anomResult();saveGame();dirty();}

// ================= TWISTS AND IMPRINTS =================
// R.pulls: gravity wells {x,y,r,pull,t} that drag enemies in (the Gravity Well twist, and the Hammer's Drag crater).
// R.meteors: {x,y,t,warn,r} about to land. tw = the twist's own (hits enemies for a share of their HP, and the hero); otherwise d = damage to enemies.
// Imprints work in every fight, not only inside anomalies.
function meteorLand(m){const T=ANOMALY.twists.meteor,h=R.hero;fxRing(m.x,m.y,m.r,T.col);R.scorch.push({x:m.x,y:m.y,r:m.r,t:ANOMALY.scorch});shake('heavy');if(R.live){play('bossLand');sparks(m.x,m.y,-Math.PI/2,8,T.col);}
 for(const e of R.enemies)if(!e.dead&&Math.hypot(e.x-m.x,e.y-m.y)<m.r+e.r)hit(e,m.tw?e.max*(bossLike(e)?T.big:T.foe):m.d,{src:m.tw?'twist':'imprint'});
 if(m.tw&&Math.hypot(h.x-m.x,h.y-m.y)<m.r+HERO_R)damageHero({dmg:enemyDmg(stageIdx())*T.hero},true);}
function anomStep(dt){const A=R.anom;if(R.anomFade>0)R.anomFade-=dt;
 if(R.scorch.length){for(const s of R.scorch)s.t-=dt;R.scorch=R.scorch.filter(s=>s.t>0);}
 if(A){A.t+=dt;if(A.t>=ANOMALY.limit&&!R.clear)R.death=true;if(A.ban>0&&(A.ban-=dt)<=0)$('anin').hidden=true;
  if(A.tw==='meteor'&&(A.next-=dt)<=0){const T=ANOMALY.twists.meteor,h=R.hero;A.next+=T.every;
   R.meteors.push({x:clampX(h.x+(Math.random()*2-1)*T.spread,10),y:clampY(h.y+(Math.random()*2-1)*T.spread,10),t:T.warn,warn:T.warn,r:T.r,tw:true});}}
 for(const p of R.pulls){p.t-=dt;for(const e of R.enemies){if(e.dead||e.boss)continue;const dx=p.x-e.x,dy=p.y-e.y,d=Math.hypot(dx,dy);
  if(d<p.r&&d>e.r){const mv=Math.min(p.pull*dt,d-e.r);e.x+=dx/d*mv;e.y+=dy/d*mv;}}}
 if(R.pulls.length)R.pulls=R.pulls.filter(p=>p.t>0);
 for(const m of R.meteors)if((m.t-=dt)<=0)meteorLand(m);
 if(R.meteors.length)R.meteors=R.meteors.filter(m=>m.t>0);
 for(const e of R.enemies)if(e.drag){const s=Math.min(dt,e.drag.t);if(R.live&&!calmFx())particle(e.x,e.y,0,0,0.25,0,2,ANOMALY.twists.well.col,'');// a short trail
  e.x=clampX(e.x+e.drag.vx*s,e.r);e.y=clampY(e.y+e.drag.vy*s,e.r);if((e.drag.t-=dt)<=0)e.drag=null;}}
// What the Imprints in open slots add to a skill (called from stepSkills in combat.js). base = the hero's damage without the skill's multiplier.
const imprintOf=K=>id=>imprintOn(id)?ANOMALY.imprints[id][K.id]:null;
function imprintSlashHit(f,e){const D=imprintOf(SKILLS.greatsword)('drag');if(D&&!e.boss&&!e.dead)e.drag={vx:f.vx,vy:f.vy,t:D.px/SKILLS.greatsword.speed};}
function imprintSlashEnd(f){const I=imprintOf(SKILLS.greatsword)('impact');
 if(I)R.meteors.push({x:clampX(f.x,10),y:clampY(f.y,10),t:I.fall,warn:I.fall,r:I.r,d:f.d/SKILLS.greatsword.mult*I.mult});}
function imprintHammer(f){const of=imprintOf(SKILLS.blunt),D=of('drag'),I=of('impact');
 if(D)R.pulls.push({x:f.x,y:f.y,r:D.r,pull:D.pull,t:D.dur,max:D.dur});
 if(I)for(let k=1;k<=I.n;k++){const a=Math.random()*Math.PI*2;
  R.meteors.push({x:clampX(f.x+Math.cos(a)*I.off,10),y:clampY(f.y+Math.sin(a)*I.off,10),t:I.gap*k,warn:I.gap*k,r:I.r,d:f.d/SKILLS.blunt.mult*I.mult});}}

// ================= DRAWING (called from draw() in render.js, in world coordinates) =================
const flat=(c,x,y,r)=>{c.beginPath();c.ellipse(x,y,r,r*.45,0,0,7);};// a circle lying on the ground
// How dark the arena is: the tint fades in when a run starts and out when it ends
const anomTint=()=>ANOMALY.tintA*(R.anom?Math.min(1,R.anom.t/ANOMALY.fade):Math.max(0,R.anomFade||0)/ANOMALY.fade);
function drawAnomGround(c,now){
 for(const s of R.scorch){c.globalAlpha=0.5*Math.min(1,s.t);c.fillStyle=ANOMALY.dark;flat(c,s.x,s.y,s.r*0.7);c.fill();c.globalAlpha=1;}
 for(const p of R.pulls){const T=ANOMALY.twists.well,a=p.well?1:Math.min(1,p.t/0.4),core=p.well?20:12;c.globalAlpha=a;c.fillStyle=ANOMALY.dark;flat(c,p.x,p.y,core);c.fill();
  c.strokeStyle=T.col;c.lineWidth=1.5;for(let j=0;j<3;j++){const k=(now/1400+j/3)%1;c.globalAlpha=a*k*0.7;flat(c,p.x,p.y,core+(p.r-core)*(1-k));c.stroke();}
  c.fillStyle=T.col;for(let j=fewer(p.well?ANOMALY.dust:ANOMALY.dust/2);j>0;j--){const k=(now/1000/ANOMALY.dustS+j*0.37)%1,rad=core+(p.r-core)*(1-k),an=j*2.4+k*4;// specks spiralling in
   c.globalAlpha=a*Math.min(1,k*3);c.fillRect(Math.round(p.x+Math.cos(an)*rad),Math.round(p.y+Math.sin(an)*rad*.45),2,2);}c.globalAlpha=1;}
 for(const m of R.meteors){const T=ANOMALY.twists.meteor,k=1-m.t/m.warn;c.fillStyle=ANOMALY.shadow;flat(c,m.x,m.y,m.r*(0.3+0.7*k));c.fill();
  c.globalAlpha=0.35+0.5*k;c.strokeStyle=T.col;c.lineWidth=1.5;flat(c,m.x,m.y,m.r);c.stroke();c.globalAlpha=1;}}
function drawAnomAir(c){const T=ANOMALY.twists.meteor;
 for(const m of R.meteors){const q=m.t/T.streak;if(q>1)continue;const x=m.x+36*q,y=m.y-170*q;
  c.strokeStyle=T.col;c.lineWidth=3;c.globalAlpha=0.6;c.beginPath();c.moveTo(x+9,y-42);c.lineTo(x,y);c.stroke();c.globalAlpha=1;c.fillStyle=T.rock;c.fillRect(Math.round(x)-4,Math.round(y)-4,8,8);}}

// ================= SCREENS =================
const AN_ICON={well:'<circle cx="12" cy="12" r="2.5"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="9.5"/>',
 meteor:'<circle cx="8" cy="16" r="4.5"/><path d="M12.5 11.5l8-8M15 15.5l5-5M8.5 9l5-5"/>',
 imprint:'<path d="M12 2.5l8.2 4.75v9.5L12 21.5l-8.2-4.75v-9.5z"/><circle cx="12" cy="12" r="3"/>',
 rift:'<path d="M12 3a9 9 0 0 1 8 5M21 12a9 9 0 0 1-5 8M12 21a9 9 0 0 1-8-5M3 12a9 9 0 0 1 5-8"/><path d="M12 7.5l2.5 4.5-2.5 4.5-2.5-4.5z"/>',
 check:'<path d="M5 12.5l4.5 4.5L19 7.5"/>',
 star:'<path d="M12 3l2.7 5.8 6.3.8-4.6 4.4 1.2 6.3L12 17.2 6.4 20.3l1.2-6.3L3 9.6l6.3-.8z"/>'};
const mss=t=>{t=Math.max(0,Math.floor(t));return Math.floor(t/60)+':'+String(t%60).padStart(2,'0');};
// The run's clock: time so far, and the time to beat for the best star count still possible (3 stars, then 2, then the limit)
const anomCut=t=>t<=ANOMALY.stars[1]?ANOMALY.stars[1]:t<=ANOMALY.stars[0]?ANOMALY.stars[0]:ANOMALY.limit, anomClock=t=>mss(t)+' / '+mss(anomCut(t));
const closeX=()=>`<button class="xbtn" data-a="closeModal" aria-label="Close">${uiIcon('x')}</button>`;
function anomBanner(){const A=R.anom,b=$('anin');$('aninsub').textContent='Anomaly · Depth '+A.depth;$('aninname').textContent=ANOMALY.twists[A.tw].n;
 b.style.animationDuration=ANOMALY.banner+'s';b.classList.toggle('calm',calmFx());b.hidden=true;void b.offsetWidth;b.hidden=false;}
// The scan: one card per twist on offer (twist, what it does, the Imprint it gives or "Owned"), one picked; Enter costs 1 Dark Matter
function anomOpen(){const sc=anomScan(),pick=Math.min(R.anomPick||0,sc.length-1),I=ANOMALY.imprints;
 const cards=sc.map((tw,k)=>{const T=ANOMALY.twists[tw],own=!!S.anom.imp[T.imp];
  return `<button class="tcard feat ancard tw-${tw}${k===pick?' on':''}" data-a="anomPick" data-k="${k}" aria-pressed="${k===pick}"><span class="anico">${lineIcon(AN_ICON[tw],22)}</span>
   <div class="tinfo"><b>${T.n}</b><span class="small">${T.d}</span></div><span class="anrew${own?' own':''}">${own?lineIcon(AN_ICON.check,20):lineIcon(AN_ICON.imprint,20)}<small>${own?'Owned':I[T.imp].n}</small></span></button>`;}).join('');
 showModal(`<div class="shead"><h2>Anomaly scan</h2>${closeX()}</div>
  <p class="small anhint">${WORLDS[Math.floor(riftCh0()/CHAPTERS_PER_WORLD)].places[riftCh0()%CHAPTERS_PER_WORLD]} · Depth ${S.anom.depth} · clear in ${mss(ANOMALY.stars[0])} for 2 stars</p><div class="anlist">${cards}</div>
  <button class="btn gold cost anenter" data-a="anomEnter"${S.dm<1?' disabled':''}>${costIn('Enter','1 Dark Matter')}</button>`,'scard anomc');}
// The result: stars pop in one by one (a tick each) while the time counts up, then what it means, the run's damage by source, and what you got.
// With Screen effects off (or less motion asked for) everything is simply there.
function anomResult(){const r=R.anomRes,T=ANOMALY.twists[r.tw],I=r.got&&ANOMALY.imprints[r.got],calm=calmFx();
 const stars=[1,2,3].map(n=>`<i class="${n<=r.stars?'on':''}" style="--n:${n-1}">${lineIcon(AN_ICON.star,34)}</i>`).join('');
 const hint=r.win&&r.stars<3?`${Math.ceil(r.t-ANOMALY.stars[r.stars-1])} s faster for ${r.stars+1} stars`:'';
 const note=!r.win?'The anomaly collapsed. Depth stays where it was.':r.deep?`Dark Matter refunded · Depth ${r.depth+1} is open`:'2 stars or more open the next Depth';
 const bars=r.bars.map(([n,p])=>`<span>${n}</span><i><b style="width:${Math.max(2,Math.round(p*100))}%"></b></i><span>${Math.round(p*100)}%</span>`).join('');
 showModal(`<div class="shead"><h2>${T.n}</h2><span class="small">Depth ${r.depth}</span></div>
  <div class="anstars${calm?' calm':''}" style="--gap:${ANOMALY.starGap}s" role="img" aria-label="${r.stars} of 3 stars">${stars}</div>
  <p class="antime" id="antime">${r.win?'Cleared in '+mss(r.t):'Run lost'}</p>${hint?`<p class="small anhint2">${hint}</p>`:''}
  ${I?`<div class="tcard feat anwon"><span class="anico">${lineIcon(AN_ICON.imprint,22)}</span><div class="tinfo"><span class="tk">New Imprint</span><b>${I.n}</b><span class="small">${I[skillOf().id].d}</span></div></div>`:''}
  ${bars?`<div class="anbars" aria-label="Damage by source">${bars}</div>`:''}
  <p class="small annote">${note}</p>
  <div class="btnrow"><button class="btn" data-a="closeModal">Close</button><button class="btn gold" data-a="anomScan"${S.dm<1?' disabled':''}>Scan again</button></div>`,'scard anomc');
 if(!r.win||calm)return;const el=$('antime'),t0=performance.now();
 for(let n=0;n<r.stars;n++)setTimeout(()=>{if(el.isConnected)play('loot0');},ANOMALY.starGap*1000*n);
 (function tick(){if(!el.isConnected)return;const k=Math.min(1,(performance.now()-t0)/1000/ANOMALY.count);el.textContent='Cleared in '+mss(r.t*k);if(k<1)requestAnimationFrame(tick);})();}
// Hero › Skills: tapping an open upgrade slot steps through the Imprints you own that aren't in another slot, then back to empty
function imprintCycle(k){const cur=S.anom.slots[k]||null,free=[null,...Object.keys(S.anom.imp).filter(id=>id===cur||!S.anom.slots.includes(id))];
 S.anom.slots[k]=free[(free.indexOf(cur)+1)%free.length];}
function anomAction(el){const a=el.dataset.a;
 if(a==='anomScan'){if(R.anom)return;R.anomPick=0;anomOpen();}
 else if(a==='anomPick'){R.anomPick=+el.dataset.k;anomOpen();}
 else if(a==='anomEnter'){if(anomEnter(R.anomPick||0)){$('modal').classList.remove('show');if(panelOpen)closeSheet();}}
 else if(a==='anomLeave'){if(!R.anom)return;const now=performance.now();if(R.leaveT>now-3000){R.leaveT=0;anomEnd(false);}else{R.leaveT=now;toast('Tap again to leave. The run will count as lost.');}}
 else if(a==='imprint'){imprintCycle(+el.dataset.k);play('tap');saveGame();dirty();}}
