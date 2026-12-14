// Game feel: freeze frames, screen shake, particles, red arena edges, the boss's entrance and the chapter banner. Looks and timing only.
'use strict';

// ================= GAME FEEL (numbers in GAME_FEEL, config.js) =================
// Nothing here changes how a fight plays out. The effects start only from the game loop (R.live), so the balance bot and offline
// progress run without them, and they roll their own random numbers, so a fight is the same with effects on or off.
const GF=GAME_FEEL,TAU=Math.PI*2,fxRnd=arenaRng(Date.now()),fxSpan=r=>r[0]+fxRnd()*(r[1]-r[0]);
Object.assign(R,{live:false,realT:0,stopT:0,stopLen:0,stopAt:-9,stopSpd:1,debt:0,hold:false,intro:null,fxT:0,trauma:0,shakePh:0,edgeT:0,lowHp:false});
const calmFx=()=>REDUCED_MQ.matches||!S.fx;// the phone asks for less motion, or Screen effects is off
const arenaSeen=()=>!(panelOpen&&!WIDE_MQ.matches)&&!document.querySelector('.modal.show')&&!M.on;// M.on: the map covers it

// ---- time: dt real seconds pass ----
// Freezes and the boss's entrance pause the fight (no update() at all); after a freeze it runs a little faster until it has caught up.
function advance(dt){R.live=true;
 while(dt>1e-9){let s=Math.min(dt,0.05);
  if(R.intro)stepIntro(s);
  else if(R.stopT>0){s=Math.min(s,R.stopT);R.stopT=R.stopT-s<1e-9?0:R.stopT-s;R.debt+=s;stepFx(s*R.stopSpd);}
  else{const more=Math.min(R.debt,s*GF.stop.catchUp);R.debt-=more;update(s+more);}
  dt-=s;R.realT+=s;stepBanner(s);}
 R.live=false;}

// ---- freeze frames ----
const killAt=new Float64Array(GF.stop.maxKps+1).fill(-9);let killN=0;// when the last kills happened; killN points at the oldest
const tooFast=()=>R.realT-killAt[killN]<1;
// Freeze for GF.stop[name] seconds. A running freeze is only replaced by a longer one; a new one needs a gap after the last start
// (a boss kill always freezes). Returns true if it started.
function freeze(name){const len=GF.stop[name],boss=name==='bossKill';
 if(!R.live||calmFx()||!arenaSeen()||tooFast())return false;
 if(R.stopT>0?len<=R.stopLen:!boss&&R.realT-R.stopAt<GF.stop.gap)return false;
 R.stopT=R.stopLen=len;R.stopAt=R.realT;R.stopSpd=boss?1:GF.stop.slow;return true;}

// ---- screen shake ----
function shake(name){if(!R.live||calmFx())return;if(!R.trauma)R.shakePh=fxRnd()*TAU;R.trauma=Math.min(1,R.trauma+GF.shake[name]);}
const shakeXY=[0,0];
// How far the arena is shifted now, in whole art pixels
function shakeOffset(){const P=GF.shake,a=R.trauma*P.max;
 shakeXY[0]=Math.round(a*Math.sin(R.fxT*P.hz[0]*TAU+R.shakePh));shakeXY[1]=Math.round(a*Math.sin(R.fxT*P.hz[1]*TAU+R.shakePh*2));return shakeXY;}

// ---- particles: a fixed pool; when it is full the oldest one is reused ----
const POOL=Array.from({length:GF.pool},()=>({life:0,born:0,x:0,y:0,vx:0,vy:0,g:0,size:2,c:'',tail:''}));let bornN=0;
function particle(x,y,ang,spd,life,g,size,c,tail){let p=POOL[0];
 for(let i=0;i<POOL.length;i++){const q=POOL[i];if(q.life<=0){p=q;break;}if(q.born<p.born)p=q;}
 p.born=++bornN;p.x=x;p.y=y;p.vx=Math.cos(ang)*spd;p.vy=Math.sin(ang)*spd;p.life=life;p.g=g;p.size=size;p.c=c;p.tail=tail;}
const darkOf={},darker=c=>darkOf[c]||(darkOf[c]='#'+[1,3,5].map(i=>(parseInt(c.slice(i,i+2),16)>>1).toString(16).padStart(2,'0')).join(''));
const fewer=n=>calmFx()?Math.max(1,Math.round(n/3)):n;
function sparks(x,y,ang,n,c){const P=GF.spark;for(let k=fewer(n);k>0;k--)particle(x,y,ang+(fxRnd()-0.5)*P.cone*TAU/360,fxSpan(P.v),P.life,P.g,2,c,darker(c));}
// Pixel shards in the sprite's two main colours, thrown up and outward
function shards(e,n){const P=GF.shard,d=enemyArt(e,S.chapter),cols=d.burst[paletteFor(e.bossCh||S.chapter)],y=feetY(e)-d.size[1]/2*VIEW.s/VIEW.k;
 for(let k=fewer(n);k>0;k--)particle(e.x+(fxRnd()-0.5)*e.r,y,-TAU/4+(fxRnd()-0.5)*P.spread*TAU/360,fxSpan(P.v),fxSpan(P.life),P.g,P.size[k%2],cols[(k>>1)%2],'');
 return{y,c:cols[0],w:d.size[0]*VIEW.s/VIEW.k};}

// ---- hooks, called from combat ----
const star={x:0,y:0,on:false};// the crit flash: drawn for one frame
function feelHit(e,crit){if(!R.live)return;const h=R.hero,a=Math.atan2(e.y-h.y,e.x-h.x),x=e.x-Math.cos(a)*e.r,y=e.y-Math.sin(a)*e.r-GF.spark.up;
 sparks(x,y,a,crit?GF.spark.crit:GF.spark.n,crit?FX_COL.crit:FX_COL.hit);
 if(crit){star.x=x;star.y=y;star.on=true;freeze(e.boss?'bossCrit':'crit');shake(e.boss?'bossCrit':'crit');}}
function feelBlock(){if(!R.live)return;const h=R.hero,d=h.left?-1:1;sparks(h.x+d*HERO_R,h.y-GF.spark.up,d<0?Math.PI:0,GF.spark.block,FX_COL.guard);}
function feelHurt(e,part){if(!R.live)return;if(e.boss)shake('bossHit');
 if(part>GF.heavy){freeze('heavy');shake('heavy');if(!calmFx())R.edgeT=GF.edge.flash;}}
function feelKill(e){if(!R.live)return;killAt[killN]=R.realT;killN=(killN+1)%killAt.length;
 const P=GF.shard,b=shards(e,e.boss?P.n.boss:P.n[e.role]||P.n.grunt);
 for(let k=0;k<(e.boss?P.rings:1);k++)fxRing(e.x,b.y,b.w*P.ring,b.c,k*P.ringGap);
 if(e.boss){if(!calmFx())R.flash=Math.max(R.flash,P.white);shake('bossKill');
  if(freeze('bossKill'))R.hold=true;}// the next stage waits until the freeze is over (see update)
 else if(e.role==='brute'){freeze('brute');shake('brute');}
 else freeze('kill');}

// ---- effects clock: everything that only looks, dt seconds further ----
function stepFx(dt){R.fxT+=dt;R.trauma=Math.max(0,R.trauma-GF.shake.decay*dt);R.edgeT=Math.max(0,R.edgeT-dt);R.flash=Math.max(0,R.flash-dt);
 for(let i=0;i<R.dying.length;i++)if((R.dying[i].t-=dt)<=0)R.dying.splice(i--,1);// enemies fading out (they outlive a stage reset)
 for(let i=0;i<R.loot.length;i++){const l=R.loot[i];if((l.t+=dt)>=l.hold+LOOT_FX.fly){R.loot.splice(i--,1);l.end();}}
 for(let i=0;i<R.fx.length;i++){const f=R.fx[i];
  if((f.life-=dt)<=0){R.fx.splice(i--,1);continue;}
  if(f.k==='t'&&!calmFx()){f.y-=f.v*dt;f.v=Math.max(0,f.v-GF.num.g*dt);}}
 for(let i=0;i<POOL.length;i++){const p=POOL[i];if(p.life>0){p.life-=dt;p.x+=p.vx*dt;p.y+=p.vy*dt;p.vy+=p.g*dt;}}}

// ---- drawing (screen view, whole art pixels) ----
function drawParticles(c,V){const s=V.s,at=(v,o)=>Math.round((v*V.k+o)/s)*s;
 for(let i=0;i<POOL.length;i++){const p=POOL[i];if(p.life<=0)continue;const x=at(p.x,V.ox),y=at(p.y,V.oy);
  if(p.tail){c.fillStyle=p.tail;c.fillRect(x+(p.vx<0?2*s:-s),y+(p.vy<0?2*s:-s),s,s);}
  c.fillStyle=p.c;c.fillRect(x,y,p.size*s,p.size*s);}
 if(star.on){star.on=false;const x=at(star.x,V.ox),y=at(star.y,V.oy),n=GF.spark.star,m=(n>>1)*s;c.fillStyle='#fff';c.fillRect(x-m,y,n*s,s);c.fillRect(x,y-m,s,n*s);}}
// Damage number size: pops in big and shrinks back to 1
function numScale(f){const P=GF.num,t=f.max-f.life,d=f.big?P.critPopS:P.popS;return calmFx()||t>=d?1:1+((f.big?P.critPop:P.pop)-1)*(1-t/d)**2;}
// Red edges around the arena: a short flash on a heavy hit, a slow pulse while Leo is low on HP
let edgeA=0;
function drawEdges(){const P=GF.edge;if(R.hpShow<P.on)R.lowHp=true;else if(R.hpShow>P.off)R.lowHp=false;
 const low=!R.lowHp?0:calmFx()?P.still:P.low[0]+(P.low[1]-P.low[0])*(0.5-0.5*Math.cos(R.fxT/P.lowS*TAU)),a=Math.round(100*Math.max(low,R.edgeT>0?P.flashA:0))/100;
 if(a!==edgeA)$('redge').style.opacity=edgeA=a;}

// ---- the boss's entrance: the fight waits while its name slides in and it drops from above ----
// Only for a boss not beaten yet, so farming one stays fast. A tap anywhere skips it.
function bossArrives(e){if(!R.live||stageIdx()<=S.best||!arenaSeen())return;const calm=calmFx(),len=calm?GF.intro.calm:GF.intro.len,b=$('bossin');
 R.intro={e,t:0,calm,len,landed:false};
 $('bossinkind').textContent=worldBossAt(S.chapter)?'World boss':'Boss';$('bossinname').textContent=SPRITES.bosses[bossSlug(S.chapter)].name;b.style.animationDuration=len+'s';b.classList.toggle('calm',calm);b.hidden=false;}
function stepIntro(dt){const I=R.intro;I.t+=dt;stepFx(dt);
 if(!I.landed&&(I.calm||I.t>=GF.intro.drop[1])){I.landed=true;play('bossLand');if(!I.calm){shake('land');shards(I.e,GF.intro.shards);}}
 if(I.t>=I.len)endIntro();}
function endIntro(){R.intro=null;$('bossin').hidden=true;}
addEventListener('pointerdown',()=>{if(R.intro)endIntro();endBanner();},true);

// ---- the chapter banner: names a chapter the first time it is reached (R.newCh, set in combat.js). The fight goes on; a tap hides it. ----
let banner=null;
function stepBanner(dt){
 if(R.newCh&&S.chapter===R.newCh&&!isBoss()&&arenaSeen()){const world=newWorldAt(S.chapter),calm=calmFx(),len=world?GF.chapter.world:GF.chapter.len,b=$('chin');
  banner={ch:S.chapter,t:len};R.newCh=0;$('chnew').hidden=!world;$('chname').textContent=chapterLabel(S.chapter);$('chplace').textContent=worldOf(S.chapter).place;
  b.style.animationDuration=len+'s';b.classList.toggle('calm',calm);b.hidden=false;}
 else if(banner&&((banner.t-=dt)<=0||S.chapter!==banner.ch))endBanner();
 if(champBanner&&((champBanner.t-=dt)<=0||!R.champ))endChampBanner();}
function endBanner(){if(!banner)return;banner=null;$('chin').hidden=true;}
// ---- the champion banner: shows while the champion is on its way (CHAMPION.banner s, on game time in combat.js); the fight goes on ----
let champBanner=null;
function championBanner(){const calm=calmFx(),b=$('champin');endBanner();champBanner={t:CHAMPION.banner};const ab=R.anom?.boss;$('champsub').textContent=ab?'Final wave · '+ANOMALY.boss.twists[ab.tw].n:R.anom?'Final wave':'Guardian of stage 5';$('champname').textContent=ab?anomBossTitle(ab):'Champion';b.classList.toggle('two',!!ab&&ab.tw==='binary');b.style.animationDuration=CHAMPION.banner+'s';b.classList.toggle('calm',calm);
 b.hidden=true;void b.offsetWidth;b.hidden=false;}
function endChampBanner(){champBanner=null;$('champin').hidden=true;}
// How far the boss still is above its spot (0 = landed, 1 = above the arena), and how much of its aura and of the dimming shows
const introLift=e=>{const I=R.intro,[a,b]=GF.intro.drop;return!I||I.calm||I.e!==e?0:1-Math.max(0,Math.min(1,(I.t-a)/(b-a)))**2;};
const introAura=()=>{const I=R.intro;return!I||I.calm?1:Math.max(0,Math.min(1,(I.t-GF.intro.drop[1])/(I.len-GF.intro.drop[1])));};
const introDim=()=>{const I=R.intro;return!I||I.calm?0:GF.intro.dim*Math.min(1,I.t/GF.intro.drop[0])*(1-introAura());};
