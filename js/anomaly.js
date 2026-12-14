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
// The final wave's boss: from Depth ANOMALY.boss.depth a boss you have beaten (ch = its chapter, for its sprite and name) with a random boss twist; else null (a champion)
function anomBossPick(){const B=ANOMALY.boss,n=Math.min(WORLDS.length*CHAPTERS_PER_WORLD,Math.floor((S.best+1)/STAGES_PER_CHAPTER)),ks=Object.keys(B.twists);
 return S.anom.depth>=B.depth&&n>0?(b=>(b.ch2=anomBoss2(b.ch,n),b))({ch:1+(Math.random()*n|0),tw:ks[Math.random()*ks.length|0],grown:0,t:0}):null;}
const anomBossName=ch=>SPRITES.bosses[bossSlug(ch)].name;
// Binary's second boss: a beaten one that looks different from the first, if there is one
function anomBoss2(ch,n){for(let c=1;c<=n;c++)if(bossSlug(c)!==bossSlug(ch))return c;return ch;}
const anomBossTitle=b=>b.tw==='binary'&&b.ch2!==b.ch?anomBossName(b.ch)+' & '+anomBossName(b.ch2):anomBossName(b.ch);
// Shield (asked by hit() in combat.js while e.shield > 0): the skill breaks it and stuns the boss; Imprints and the run's twist pass; everything else is cut
function anomShield(e,dmg,src){const T=ANOMALY.boss.twists.shield;
 if(src==='skill'){e.shield=0;e.stun=Math.max(e.stun,T.stun);fxRing(e.x,e.y-e.r,e.r*2.4,T.col);if(R.live){play('block');sparks(e.x,e.y-e.r,-Math.PI/2,10,T.col);fxText(e.x,e.y-e.r*2.4,'Broken',T.col,true);}return dmg;}
 return T.pass.includes(src)?dmg:dmg*(1-T.cut);}
// Called by spawnChampion() in combat.js: in a run with a boss, the champion that walks in is that boss (still e.champ, so the champion's bar, timer and rage apply)
function anomBossify(e){const b=R.anom?.boss,i=stageIdx();if(!b)return;e.bossCh=b.ch;e.r=BOSS.r;e.hp=e.max=enemyHp(i)*BOSS.hp;e.dmg=b.dmg=enemyDmg(i)*BOSS.dmg;e.spd=BOSS.spd;R.champT=BOSS_TIME_S;
 if(b.tw==='binary'){const T=ANOMALY.boss.twists.binary;e.hp=e.max*=T.hp;const o={...e,bleeds:[],bossCh:b.ch2,x:clampX(e.x+T.off,e.r),y:clampY(e.y+T.off,e.r)};R.enemies.push(o);}}
function anomBossStep(dt){const b=R.anom.boss,e=R.champ?.e;if(!b||!e||e.dead||R.clear)return;const T=ANOMALY.boss.twists[b.tw],col=ANOMALY.twists[R.anom.tw].col;
 if(b.tw==='split'&&!b.split&&e.hp<=e.max*T.at){b.split=true;e.hp=e.max=e.hp/2;e.r*=T.size;e.z=T.art;
  const o={...e,bleeds:[],burn:e.burn&&{...e.burn},drag:null,x:clampX(e.x+T.off,e.r)};e.x=clampX(e.x-T.off,e.r);R.enemies.push(o);
  fxRing(e.x+T.off,e.y,BOSS.r*2.5,col);shake('heavy');if(R.live){play('bossLand');fxText(e.x+T.off,e.y-BOSS.r*2,T.n,col,true);if(!calmFx())R.flash=Math.max(R.flash,LOOT_FX.flash);}}
 if(b.tw==='shield'){if(e.shield>0)e.shield-=dt;else if((b.t+=dt)>=T.every){b.t=0;e.shield=T.dur;if(R.live){play('block');fxText(e.x,e.y-e.r*2.4,T.n,T.col,true);}}}
 if(b.tw==='grows'&&b.grown<T.max&&(b.t+=dt)>=T.every){b.t-=T.every;b.grown++;e.dmg=b.dmg*(1+T.dmg*b.grown);e.r=BOSS.r*(1+T.size*b.grown);e.z=1+T.size*b.grown;
  fxRing(e.x,e.y,e.r*2.5,col);if(R.live){play('bossHit');fxText(e.x,e.y-e.r*2,T.n,col,true);}}}
function anomEnter(k){const tw=anomScan()[k],T=ANOMALY.twists[tw];if(R.anom||S.dm<1||!T)return false;S.dm--;
 R.anom={tw,wave:1,t:0,depth:S.anom.depth,i:Math.min(ALL_STAGES-1,Math.max(0,S.best)+S.anom.depth-1),next:T.every,warnT:0,dark:0,ban:ANOMALY.banner,dmg0:{...R.dmgBy},boss:anomBossPick()};
 resetStage();if(tw==='well')R.pulls.push({x:ARENA_W/2,y:GROUND_MID,r:T.r,pull:T.pull,t:Infinity,well:true});
 S.anom.run=true;anomBanner();play('bossLand');saveGame();dirty();return true;}
// A save loaded with a run still open: the game was closed during it. The run is lost and a new scan comes up.
function anomLostToast(){if(!S.anom.run)return;S.anom.run=false;S.anom.scan=null;toast('Anomaly run lost: the game was closed during it.');}
// Kills inside a run: each wave is one stage's worth of threat; the last one calls a champion (or a boss, anomBossify), and its death clears the run
function anomKill(e){const A=R.anom;if(e.champ){const o=R.enemies.find(o=>o.champ&&!o.dead);if(!o){R.clear=true;return;}R.champ.e=o;// Split and Binary: both must fall
  const b=A.boss,T=ANOMALY.boss.twists.binary;if(b?.tw==='binary'&&!b.raged){b.raged=true;o.dmg*=1+T.dmg;o.spd*=1+T.spd;fxRing(o.x,o.y,o.r*2.5,T.col);if(R.live){play('bossLand');fxText(o.x,o.y-o.r*2.4,'Rage',T.col,true);}}return;}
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
// (it goes straight into a free open slot), or its next rank if you own it and the run was at Depth ANOMALY.rank2 / rank3 or deeper. Anything else pays nothing; Depth never drops.
function anomEnd(win){const A=R.anom,T=ANOMALY.twists[A.tw],stars=win?anomStars(A.t):0,deep=stars>=2&&A.depth===S.anom.depth;let got=null;
 if(deep){S.anom.depth++;S.dm++;
  if(!S.anom.imp[T.imp]){S.anom.imp[T.imp]=1;got=T.imp;const s=S.anom.slots.indexOf(null);if(s>=0&&s<skillSlotsOpen())S.anom.slots[s]=got;}
  else{const rk=S.anom.imp[T.imp],need=ANOMALY['rank'+(rk+1)];if(need&&A.depth>=need){S.anom.imp[T.imp]=rk+1;got=T.imp;}}}
 R.anomRes={win,stars,t:A.t,tw:A.tw,depth:A.depth,boss:A.boss&&R.champ?.e?anomBossTitle(A.boss):null,got,rank:got&&S.anom.imp[got],deep,bars:anomBars(A.dmg0)};R.anom=null;R.anomFade=ANOMALY.fade;S.anom.run=false;S.anom.scan=null;R.death=R.clear=R.hold=false;$('anin').hidden=true;
 resetStage();play(win?'clear':'fall');anomResult();saveGame();dirty();}

// ================= TWISTS AND IMPRINTS =================
// R.pulls: gravity wells {x,y,r,pull,t} that drag enemies in (the Gravity Well twist, and the Hammer's Drag crater).
// R.meteors: {x,y,t,warn,r} about to land. tw = the twist's own (hits enemies for a share of their HP, and the hero); otherwise d = damage to enemies.
// Imprints work in every fight, not only inside anomalies.
function meteorLand(m){const T=ANOMALY.twists.meteor,h=R.hero;fxRing(m.x,m.y,m.r,T.col);R.scorch.push({x:m.x,y:m.y,r:m.r,t:m.slow?m.slow.dur:ANOMALY.scorch,slow:m.slow?.slow});shake('heavy');if(R.live){play('bossLand');sparks(m.x,m.y,-Math.PI/2,8,T.col);}
 for(const e of R.enemies)if(!e.dead&&Math.hypot(e.x-m.x,e.y-m.y)<m.r+e.r)hit(e,m.tw?e.max*(bossLike(e)?T.big:T.foe):m.d,{src:m.tw?'twist':'imprint'});
 if(m.tw&&Math.hypot(h.x-m.x,h.y-m.y)<m.r+HERO_R)damageHero({dmg:enemyDmg(stageIdx())*T.hero},true);}
// Burn damage (Solar Flare, Ignite): quiet hits, shown as one small number every ANOMALY.burnTick s; drawAnomSky() draws the flames
function burnHit(e,dps,dt,src){const d=dps*dt;hit(e,d,{quiet:true,src});if(e.dead)return;e.burnSum=(e.burnSum||0)+d;
 if((e.burnT=(e.burnT||0)+dt)>=ANOMALY.burnTick){if(S.fx)fxText(e.x,e.y-e.r,dmgTxt(e.burnSum),ANOMALY.twists.flare.col,false,true);e.burnSum=e.burnT=0;}}
function flareHit(){const T=ANOMALY.twists.flare;R.anom.flash=T.flashS;shake('heavy');if(R.live)play('bossLand');if(!(R.hero.immune>0))R.heroBurn=T.dur;
 for(const e of R.enemies)if(!e.dead)e.burn={dps:e.max*(bossLike(e)?T.big:T.foe)/T.dur,t:T.dur,src:'twist'};}
function eclipseEnd(){const T=ANOMALY.twists.eclipse,h=R.hero;R.anom.lift=T.out;fxRing(h.x,h.y,T.ringR,T.col);if(R.live)play('loot1');
 for(const e of R.enemies)if(!e.dead)e.stun=Math.max(e.stun,bossLike(e)?T.big:T.stun);}
// How fast an enemy moves: faster in the Eclipse's dark. And how much of the dark shows (it closes in before, and lifts after)
const anomSpd=e=>(R.anom?.dark>0?ANOMALY.twists.eclipse.spd:1)*(e&&R.scorch.length?1-(R.scorch.find(s=>s.slow&&Math.hypot(e.x-s.x,e.y-s.y)<s.r+e.r)?.slow||0):1);// and slower in an Impact III crater
function anomDark(){const A=R.anom,T=ANOMALY.twists.eclipse;if(!A||A.tw!=='eclipse')return 0;return A.dark>0?1:A.lift>0?A.lift/T.out:A.next<T.warn?1-A.next/T.warn:0;}
function anomStep(dt){const A=R.anom;if(R.anomFade>0)R.anomFade-=dt;
 if(R.scorch.length){for(const s of R.scorch)s.t-=dt;R.scorch=R.scorch.filter(s=>s.t>0);}
 if(A){A.t+=dt;if(A.t>=ANOMALY.limit&&!R.clear)R.death=true;if(A.ban>0&&(A.ban-=dt)<=0)$('anin').hidden=true;
  if(A.flash>0)A.flash-=dt;if(A.lift>0)A.lift-=dt;anomBossStep(dt);
  if(A.tw==='flare'){const T=ANOMALY.twists.flare;if(A.warnT>0){if((A.warnT-=dt)<=0)flareHit();}else if((A.next-=dt)<=0){A.next+=T.every;A.warnT=T.warn;}}
  if(A.tw==='eclipse'){const T=ANOMALY.twists.eclipse;if(A.dark>0){if((A.dark-=dt)<=0){A.dark=0;eclipseEnd();}}else if((A.next-=dt)<=0){A.next+=T.every;A.dark=T.dur;if(R.live)play('swoosh');}}
  if(A.tw==='meteor'&&(A.next-=dt)<=0){const T=ANOMALY.twists.meteor,h=R.hero;A.next+=T.every;
   R.meteors.push({x:clampX(h.x+(Math.random()*2-1)*T.spread,10),y:clampY(h.y+(Math.random()*2-1)*T.spread,10),t:T.warn,warn:T.warn,r:T.r,tw:true});}}
 for(const p of R.pulls){p.t-=dt;for(const e of R.enemies){if(e.dead||e.boss||e.bossCh)continue;const dx=p.x-e.x,dy=p.y-e.y,d=Math.hypot(dx,dy);
  if(d<p.r&&d>e.r){const mv=Math.min(p.pull*dt,d-e.r);e.x+=dx/d*mv;e.y+=dy/d*mv;}}}
 for(const p of R.pulls)if(p.t<=0&&p.stun){fxRing(p.x,p.y,p.r*.5,ANOMALY.twists.well.col);for(const e of R.enemies)if(!e.dead&&Math.hypot(e.x-p.x,e.y-p.y)<p.r){stunEnemy(e,p.stun);if(p.slam)hit(e,p.slam,{src:'imprint'});}}// Drag II, III
 if(R.pulls.length)R.pulls=R.pulls.filter(p=>p.t>0);
 for(const e of R.enemies)if(e.burn&&!e.dead){const b=e.burn;burnHit(e,b.dps,Math.min(dt,b.t),b.src);if((b.t-=dt)<=0)e.burn=null;}
 for(const z of R.zones){z.t-=dt;for(const e of R.enemies)if(!e.dead&&Math.hypot(e.x-z.x,e.y-z.y)<z.r+e.r)burnHit(e,z.dps,dt,'imprint');}
 if(R.zones.length)R.zones=R.zones.filter(z=>z.t>0);
 if(R.heroBurn>0){const T=ANOMALY.twists.flare,h=R.hero,s=Math.min(dt,R.heroBurn);h.hp=Math.max(Math.min(h.hp,1),h.hp-stats().hp*T.hero/T.dur*s);R.heroBurn-=dt;// never deadly, and never a heal for a hero at 0
  if(R.skillCd>0)R.skillCd-=s*(T.cd-1);}
 for(const m of R.meteors)if((m.t-=dt)<=0)meteorLand(m);
 if(R.meteors.length)R.meteors=R.meteors.filter(m=>m.t>0);
 for(const e of R.enemies)if(e.drag){const s=Math.min(dt,e.drag.t);if(R.live&&!calmFx())particle(e.x,e.y,0,0,0.25,0,2,ANOMALY.twists.well.col,'');// a short trail
  e.x=clampX(e.x+e.drag.vx*s,e.r);e.y=clampY(e.y+e.drag.vy*s,e.r);if((e.drag.t-=dt)<=0){const g=e.drag;e.drag=null;if(g.stun&&!e.dead)stunEnemy(e,g.stun);if(g.slam&&!e.dead){fxRing(e.x,e.y,e.r*2,ANOMALY.twists.well.col);hit(e,g.slam,{src:'imprint'});}}}}
// What the Imprints in open slots add to a skill (called from stepSkills in combat.js). base = the hero's damage without the skill's multiplier.
const imprintOf=K=>id=>imprintOn(id)?ANOMALY.imprints[id][K.id]:null;
// Ranks II and III: one more effect each per Imprint (ANOMALY.imprints[id].r2 / r3), the same for both skills
const ROMAN=['','',' II',' III'],imprintName=id=>ANOMALY.imprints[id].n+ROMAN[S.anom.imp[id]||0],rankFx=n=>id=>imprintOn(id)&&S.anom.imp[id]>=n?ANOMALY.imprints[id]['r'+n]:null,rank2=rankFx(2),rank3=rankFx(3);
// A Dazzle stun; at rank III the hero's hits on the enemy crit while it lasts (dazzleCrit, asked by the attack in combat.js, which clears e.daz once the stun is over)
function dazzle(e,s){stunEnemy(e,s);if(rank3('dazzle'))e.daz=true;}
const dazzleCrit=e=>!!e.daz&&e.stun>0;
// Dazzle II: the stun jumps to the nearest enemy within r of (x,y) that is not stunned yet
function dazzleJump(x,y,s,r){let best=null,bd=r;for(const o of R.enemies){if(o.dead||o.stun>0)continue;const d=Math.hypot(o.x-x,o.y-y)-o.r;if(d<bd){bd=d;best=o;}}
 if(best){dazzle(best,s);fxRing(best.x,best.y,best.r*1.5,ANOMALY.twists.eclipse.col);}}
// Ignite II (called from kill() in combat.js): an enemy that dies burning from Ignite, or in a burning crater, sets the enemies around it on fire.
// Ignite III: it also explodes (boom = the damage); the fire it spreads carries the explosion on, so a pack can go up in a chain.
function igniteJump(e){const G=ANOMALY.imprints.ignite,b=e.burn?.jump?e.burn:R.zones.find(z=>z.jump&&Math.hypot(e.x-z.x,e.y-z.y)<z.r+e.r);if(!b)return;
 fxRing(e.x,e.y,G.r2.r,ANOMALY.twists.flare.col);if(b.boom&&R.live){sparks(e.x,e.y,-Math.PI/2,10,ANOMALY.twists.flare.col);shake('light');}
 for(const o of R.enemies)if(!o.dead&&o!==e&&Math.hypot(o.x-e.x,o.y-e.y)<G.r2.r+o.r){o.burn={dps:b.dps,t:G.slash.dur,src:'imprint',jump:true,boom:b.boom};if(b.boom)hit(o,b.boom,{src:'imprint'});}}
function imprintSlashHit(f,e){if(e.dead)return;const K=SKILLS.greatsword,of=imprintOf(K),D=of('drag'),G=of('ignite'),Z=of('dazzle');
 if(D&&!e.boss&&!e.bossCh)e.drag={vx:f.vx,vy:f.vy,t:D.px/K.speed,stun:rank2('drag')?.stun,slam:rank3('drag')&&f.d/K.mult*ANOMALY.imprints.drag.r3.mult};
 if(G)e.burn={dps:f.d/K.mult*G.mult/G.dur,t:G.dur,src:'imprint',jump:!!rank2('ignite'),boom:(rank3('ignite')?.mult||0)*f.d/K.mult};
 if(Z){const J=rank2('dazzle');dazzle(e,Z.stun);if(J)dazzleJump(e.x,e.y,Z.stun,J.r+e.r);}}// stunned first, so the jump goes to another enemy
function imprintSlashEnd(f){const I=imprintOf(SKILLS.greatsword)('impact'),J=rank2('impact');if(!I)return;const d=f.d/SKILLS.greatsword.mult*I.mult;
 const slow=rank3('impact');R.meteors.push({x:clampX(f.x,10),y:clampY(f.y,10),t:I.fall,warn:I.fall,r:I.r,d,slow});
 if(J){const a=Math.random()*Math.PI*2;R.meteors.push({x:clampX(f.x+Math.cos(a)*J.off,10),y:clampY(f.y+Math.sin(a)*J.off,10),t:I.fall+J.gap,warn:I.fall+J.gap,r:I.r,d,slow});}}
function imprintHammer(f){const K=SKILLS.blunt,of=imprintOf(K),D=of('drag'),I=of('impact'),G=of('ignite'),Z=of('dazzle');
 if(G)R.zones.push({x:f.x,y:f.y,r:K.r,t:G.dur,dps:f.d/K.mult*G.mult,jump:!!rank2('ignite'),boom:(rank3('ignite')?.mult||0)*f.d/K.mult});
 if(Z){const J=rank2('dazzle');fxRing(f.x,f.y,K.r,ANOMALY.twists.eclipse.col);for(const e of R.enemies)if(!e.dead&&Math.hypot(e.x-f.x,e.y-f.y)<K.r+e.r)dazzle(e,Z.stun);
  if(J)dazzleJump(f.x,f.y,Z.stun,K.r+J.r);}
 if(D)R.pulls.push({x:f.x,y:f.y,r:D.r,pull:D.pull,t:D.dur,max:D.dur,stun:rank2('drag')?.stun,slam:rank3('drag')&&f.d/K.mult*ANOMALY.imprints.drag.r3.mult});
 if(I)for(let k=1;k<=I.n+(rank2('impact')?1:0);k++){const a=Math.random()*Math.PI*2;
  R.meteors.push({x:clampX(f.x+Math.cos(a)*I.off,10),y:clampY(f.y+Math.sin(a)*I.off,10),t:I.gap*k,warn:I.gap*k,r:I.r,d:f.d/SKILLS.blunt.mult*I.mult,slow:rank3('impact')});}}

// ================= DRAWING (called from draw() in render.js, in world coordinates) =================
const flat=(c,x,y,r)=>{c.beginPath();c.ellipse(x,y,r,r*.45,0,0,7);};// a circle lying on the ground
// How dark the arena is: the tint fades in when a run starts and out when it ends
const anomTint=()=>ANOMALY.tintA*(R.anom?Math.min(1,R.anom.t/ANOMALY.fade):Math.max(0,R.anomFade||0)/ANOMALY.fade);
function drawAnomGround(c,now){
 for(const z of R.zones){const T=ANOMALY.twists.flare,a=Math.min(1,z.t/0.4);c.fillStyle=c.strokeStyle=T.col;c.globalAlpha=a*(0.22+0.08*Math.sin(now/90));flat(c,z.x,z.y,z.r);c.fill();c.globalAlpha=a*.7;c.lineWidth=1.5;c.stroke();c.globalAlpha=1;}
 for(const s of R.scorch){c.globalAlpha=0.5*Math.min(1,s.t);c.fillStyle=ANOMALY.dark;flat(c,s.x,s.y,s.r*0.7);c.fill();if(s.slow){c.strokeStyle=ANOMALY.twists.meteor.col;c.lineWidth=1.5;c.setLineDash([4,4]);flat(c,s.x,s.y,s.r);c.stroke();c.setLineDash([]);}c.globalAlpha=1;}
 for(const p of R.pulls){const T=ANOMALY.twists.well,a=p.well?1:Math.min(1,p.t/0.4),core=p.well?20:12;c.globalAlpha=a;c.fillStyle=ANOMALY.dark;flat(c,p.x,p.y,core);c.fill();
  c.strokeStyle=T.col;c.lineWidth=1.5;for(let j=0;j<3;j++){const k=(now/1400+j/3)%1;c.globalAlpha=a*k*0.7;flat(c,p.x,p.y,core+(p.r-core)*(1-k));c.stroke();}
  c.fillStyle=T.col;for(let j=fewer(p.well?ANOMALY.dust:ANOMALY.dust/2);j>0;j--){const k=(now/1000/ANOMALY.dustS+j*0.37)%1,rad=core+(p.r-core)*(1-k),an=j*2.4+k*4;// specks spiralling in
   c.globalAlpha=a*Math.min(1,k*3);c.fillRect(Math.round(p.x+Math.cos(an)*rad),Math.round(p.y+Math.sin(an)*rad*.45),2,2);}c.globalAlpha=1;}
 for(const m of R.meteors){const T=ANOMALY.twists.meteor,k=1-m.t/m.warn;c.fillStyle=ANOMALY.shadow;flat(c,m.x,m.y,m.r*(0.3+0.7*k));c.fill();
  c.globalAlpha=0.35+0.5*k;c.strokeStyle=T.col;c.lineWidth=1.5;flat(c,m.x,m.y,m.r);c.stroke();c.globalAlpha=1;}}
// Over the fight, under the damage numbers (screen pixels): the flare's warning glow, tint and flash, flames on whatever burns, and the Eclipse's dark
// with the hero's circle of light (a ready-made picture of the hole, with plain dark around it: a full-screen gradient each frame is slow on phones)
let holeCv=null,holeR=0;
function darkHole(r){if(r!==holeR){holeR=r;const R2=Math.ceil(r*1.2),cvs=holeCv=document.createElement('canvas'),g=cvs.getContext('2d');cvs.width=cvs.height=R2*2;
  const gr=g.createRadialGradient(R2,R2,r*.55,R2,R2,R2);gr.addColorStop(0,'#0000');gr.addColorStop(1,ANOMALY.dark);g.fillStyle=gr;g.fillRect(0,0,R2*2,R2*2);}return holeCv;}
function flames(c,V,x,y,r,now){const n=ANOMALY.flames,s=V.s;for(let j=0;j<n;j++){const k=(now/1000/ANOMALY.flameS+j/n)%1;c.fillStyle=k>.6?ANOMALY.hot:ANOMALY.twists.flare.col;
  c.fillRect(Math.round((x+((j*.618)%1-.5)*r*1.6)*V.k+V.ox),Math.round((y-k*r*1.4)*V.k+V.oy),3*s,(k>.6?3:5)*s);}}
function drawAnomSky(c,V,now){const A=R.anom,h=R.hero,W=cv.width,H=cv.height;
 for(const e of R.enemies)if(e.burn&&!e.dead)flames(c,V,e.x,e.y,e.r,now);
 if(R.heroBurn>0)flames(c,V,h.x,h.y,HERO_R,now);
 if(!A)return;
 if(A.tw==='flare'){const T=ANOMALY.twists.flare,a=(R.heroBurn>0?T.tintA:0)+(A.flash>0&&!calmFx()?T.flashA*A.flash/T.flashS:0);
  if(a>0){c.globalAlpha=a;c.fillStyle=T.col;c.fillRect(0,0,W,H);c.globalAlpha=1;}
  if(A.warnT>0){const k=1-A.warnT/T.warn,g=c.createLinearGradient(0,0,0,H*(.25+.75*k));g.addColorStop(0,T.col);g.addColorStop(1,'#0000');c.globalAlpha=T.glowA*k;c.fillStyle=g;c.fillRect(0,0,W,H);c.globalAlpha=1;}}
 const k=anomDark();if(k>0){const T=ANOMALY.twists.eclipse,r=Math.round(T.light*V.k),img=darkHole(r),D=img.width,x=Math.round(h.x*V.k+V.ox-D/2),y=Math.round((h.y-8)*V.k+V.oy-D/2);
  c.globalAlpha=k*T.darkA;c.fillStyle=ANOMALY.dark;c.drawImage(img,x,y);
  if(y>0)c.fillRect(0,0,W,y);if(y+D<H)c.fillRect(0,y+D,W,H-y-D);if(x>0)c.fillRect(0,y,x,D);if(x+D<W)c.fillRect(x+D,y,W-x-D,D);c.globalAlpha=1;}}
function drawAnomAir(c){const T=ANOMALY.twists.meteor,SH=ANOMALY.boss.twists.shield;
 for(const e of R.enemies)if(e.shield>0&&!e.dead){const a=Math.min(1,e.shield),y=e.y-e.r,r=e.r*2;c.fillStyle=c.strokeStyle=SH.col;c.beginPath();c.arc(e.x,y,r,0,7);c.globalAlpha=0.12*a;c.fill();c.globalAlpha=0.7*a;c.lineWidth=2;c.stroke();c.globalAlpha=1;}// a boss's shield
 for(const m of R.meteors){const q=m.t/T.streak;if(q>1)continue;const x=m.x+36*q,y=m.y-170*q;
  c.strokeStyle=T.col;c.lineWidth=3;c.globalAlpha=0.6;c.beginPath();c.moveTo(x+9,y-42);c.lineTo(x,y);c.stroke();c.globalAlpha=1;c.fillStyle=T.rock;c.fillRect(Math.round(x)-4,Math.round(y)-4,8,8);}}

// ================= SCREENS =================
const AN_ICON={well:'<circle cx="12" cy="12" r="2.5"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="9.5"/>',
 meteor:'<circle cx="8" cy="16" r="4.5"/><path d="M12.5 11.5l8-8M15 15.5l5-5M8.5 9l5-5"/>',
 imprint:'<path d="M12 2.5l8.2 4.75v9.5L12 21.5l-8.2-4.75v-9.5z"/><circle cx="12" cy="12" r="3"/>',
 flare:'<circle cx="12" cy="12" r="4.5"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M18.7 5.3l-2.1 2.1M7.4 16.6l-2.1 2.1"/>',
 eclipse:'<circle cx="12" cy="12" r="8.5"/><path d="M15.5 4.3a8.5 8.5 0 0 0 0 15.4"/>',
 rift:'<path d="M12 3a9 9 0 0 1 8 5M21 12a9 9 0 0 1-5 8M12 21a9 9 0 0 1-8-5M3 12a9 9 0 0 1 5-8"/><path d="M12 7.5l2.5 4.5-2.5 4.5-2.5-4.5z"/>',
 check:'<path d="M5 12.5l4.5 4.5L19 7.5"/>',
 star:'<path d="M12 3l2.7 5.8 6.3.8-4.6 4.4 1.2 6.3L12 17.2 6.4 20.3l1.2-6.3L3 9.6l6.3-.8z"/>'};
const mss=t=>{t=Math.max(0,Math.floor(t));return Math.floor(t/60)+':'+String(t%60).padStart(2,'0');};
// The run's clock: time so far, and the time to beat for the best star count still possible (3 stars, then 2, then the limit)
const anomCut=t=>t<=ANOMALY.stars[1]?ANOMALY.stars[1]:t<=ANOMALY.stars[0]?ANOMALY.stars[0]:ANOMALY.limit, anomClock=t=>mss(t)+' / '+mss(anomCut(t));
const closeX=()=>`<button class="xbtn" data-a="closeModal" aria-label="Close">${uiIcon('x')}</button>`;
function anomBanner(){const A=R.anom,b=$('anin');$('aninsub').textContent='Anomaly · Depth '+A.depth;$('aninname').textContent=ANOMALY.twists[A.tw].n;
 b.style.animationDuration=ANOMALY.banner+'s';b.classList.toggle('calm',calmFx());b.hidden=true;void b.offsetWidth;b.hidden=false;}
// The scan: one card per twist on offer (twist, what it does, and the Imprint or rank it gives, else "Owned" or where the next rank waits), one picked; Enter costs 1 Dark Matter
function anomOpen(){const sc=anomScan(),pick=Math.min(R.anomPick||0,sc.length-1),I=ANOMALY.imprints;
 const cards=sc.map((tw,k)=>{const T=ANOMALY.twists[tw],rk=S.anom.imp[T.imp]||0,need=ANOMALY['rank'+(rk+1)],up=rk>0&&need&&S.anom.depth>=need,own=rk>0&&!up;
  return `<button class="tcard feat ancard tw-${tw}${k===pick?' on':''}" data-a="anomPick" data-k="${k}" aria-pressed="${k===pick}"><span class="anico">${lineIcon(AN_ICON[tw],22)}</span>
   <div class="tinfo"><b>${T.n}</b><span class="small">${T.d}</span></div><span class="anrew${own?' own':''}">${own?lineIcon(AN_ICON.check,20):lineIcon(AN_ICON.imprint,20)}<small>${up?I[T.imp].n+ROMAN[rk+1]:own?need?ROMAN[rk+1].trim()+' at Depth '+need:'Owned':I[T.imp].n}</small></span></button>`;}).join('');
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
 showModal(`<div class="shead"><h2>${T.n}</h2><span class="small">Depth ${r.depth}${r.boss?' · '+r.boss:''}</span></div>
  <div class="anstars${calm?' calm':''}" style="--gap:${ANOMALY.starGap}s" role="img" aria-label="${r.stars} of 3 stars">${stars}</div>
  <p class="antime" id="antime">${r.win?'Cleared in '+mss(r.t):'Run lost'}</p>${hint?`<p class="small anhint2">${hint}</p>`:''}
  ${I?`<div class="tcard feat anwon"><span class="anico">${lineIcon(AN_ICON.imprint,22)}</span><div class="tinfo"><span class="tk">${r.rank>1?'Imprint upgraded':'New Imprint'}</span><b>${imprintName(r.got)}</b><span class="small">${r.rank>1?I['r'+r.rank].d:I[skillOf().id].d}</span></div></div>`:''}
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
