// Runtime (not saved): stages, enemy spawning, targeting, combat, mutations in action, death and stage clears.
'use strict';

// ================= RUNTIME (not saved) =================
// The fight happens on the ground only: from a little below the horizon to the bottom edge. The hero starts each stage in the middle of it.
const GROUND_TOP=ARENA_GROUND.horizon+ARENA_GROUND.gap, GROUND_MID=(GROUND_TOP+ARENA_H)/2;
const R={skills:[],skillCd:0,hpShow:1,hpTrail:1,hurtT:0,hero:{x:ARENA_W/2,y:GROUND_MID,hp:1,atkCd:0,target:null,retarget:0,attacks:0,hits:0,blocks:0,fortT:0,immune:0,swing:0,face:0,moving:false,hitT:0,hitCd:0,focusOn:null,focusT:0},
 anom:null,meteors:[],pulls:[],scorch:[],zones:[],heroBurn:0,enemies:[],dying:[],fx:[],loot:[],flash:0,threat:0,spawnT:0,queue:[],pending:null,bossSpawned:false,clear:false,death:false,newCh:0,dmgBy:{},dmgBase:0,
 tally:{champ:0,champWin:0,champFail:0,elites:0}};// tally: champion attempts, wins and fails (deaths) and elites killed since the page opened (for the balance bot)
// Bosses, elites and champions count as bosses for Giant Slayer, Executioner and the kill-based picks
const bossLike=e=>!!(e.boss||e.elite||e.champ);
// How long stuns last on it: bosses fully, elites and champions at most ELITE.stunMul, others by role
const stunMulOf=e=>e.boss?1:Math.min(roleOf(e).stunMul??1,e.elite?ELITE.stunMul:1);
function resetStage(){R.skills=[];R.meteors=[];R.pulls=[];R.scorch=[];R.zones=[];R.heroBurn=0;R.mom=0;R.momT=0;R.rage=0;R.rageT=0;R.frenzy=0;R.bossHitT=0;R.enemies=[];R.threat=0;R.spawnT=0.6;R.eventT=null;R.queue=[];R.pending=null;R.column=R.elitePack=false;R.champ=null;R.bossSpawned=false;R.bossT=BOSS_TIME_S;R.bossEnr=R.champEnr=null;R.barrier=null;R.charge=0;R.cracks=[];R.reb=0;R.rebT=0;R.lastStand=false;R.stageT=0;R.hero.target=null;R.hero.x=ARENA_W/2;R.hero.y=GROUND_MID;
 R.hold=R.clear=R.death=false;if(R.intro)endIntro();// a stage end still waiting, or a boss's entrance, is dropped
 R.hero.hp=stats().hp;R.hpShow=R.hpTrail=1;}// every stage starts at full HP
// The furthest stage you can go to: the one after your best, or any stage on the map in test mode
const reachIdx=()=>S.test?ALL_STAGES-1:S.best+1;
function setIdx(i){S.chapter=Math.floor(i/STAGES_PER_CHAPTER)+1;S.stage=i%STAGES_PER_CHAPTER+1;resetStage();}

function edgePoint(side=Math.random()*4|0){const px=20+Math.random()*(ARENA_W-40),py=GROUND_TOP+20+Math.random()*(ARENA_H-GROUND_TOP-40),m=14;
 return [[px,GROUND_TOP+m],[ARENA_W-m,py],[px,ARENA_H-m],[m,py]][side%4];}
const rollF=([lo,hi])=>lo+Math.random()*(hi-lo);
const rollN=([lo,hi])=>lo+Math.floor(Math.random()*(hi-lo+1));
// Weighted pick among the table entries unlocked at this stage (optionally limited to some keys).
function pickWeighted(T,keys=Object.keys(T),w=k=>T[k].w){const i=stageIdx(),open=keys.filter(k=>T[k].from<=i);
 let r=Math.random()*open.reduce((a,k)=>a+w(k),0);for(const k of open)if((r-=w(k))<0)return k;return open[0];}
// Enemy roles (ENEMY_ROLES in config): each pack is one role, picked by weight among the roles unlocked at this stage.
const pickRole=keys=>pickWeighted(ENEMY_ROLES,keys);
const roleOf=e=>ENEMY_ROLES[e.role]||ENEMY_ROLES.grunt;
const clampX=(v,r)=>Math.max(r,Math.min(ARENA_W-r,v)),clampY=(v,r)=>Math.max(GROUND_TOP+r,Math.min(ARENA_H-r,v));
// A pack (boss stages): one role, from one edge point, so they reach the hero bunched up. Returns spawn spots [{x,y,role}].
function rollPack(side){const role=pickRole(),ro=ENEMY_ROLES[role],[px,py]=edgePoint(side),spread=ro.pack[1]>4?50:36;
 return Array.from({length:rollN(ro.pack)},()=>({x:px+(Math.random()-0.5)*spread,y:py+(Math.random()-0.5)*spread,role}));}
function bossPack(){const spots=rollPack().slice(0,Math.max(0,BOSS.adds-R.enemies.filter(e=>!e.boss).length));// at most BOSS.adds others
 R.spawnT=BOSS.packEvery*(0.8+Math.random()*0.4);spots.forEach(placeSpot);}

// ===== SPAWN DIRECTOR (normal stages; DIRECTOR and EVENTS in config) =====
// R.spawnT = time to the next group, R.eventT = to the next event, R.queue = events waiting for room, R.pending = the event that is still
// walking in (a Column, one by one), R.column / R.elitePack = this stage had (or has queued) its Column / Elite pack.
// While a champion is called (R.champ) the director rests.
// What is on screen, with the enemies an event still has to bring
function onScreen(){const a=[...R.enemies.filter(e=>!e.dead),...(R.pending?R.pending.spots:[])];return {n:a.length,threat:a.reduce((s,e)=>s+threatOf(e),0)};}
const threatTarget=()=>DIRECTOR.target(S.chapter)*(1+DIRECTOR.ramp*Math.min(1,R.threat/STAGE_THREAT));
const pickEvent=()=>pickWeighted(EVENTS,undefined,k=>EVENTS[k].w*(k===DIRECTOR.tilt[(S.chapter-1)%DIRECTOR.tilt.length]?2:1));
function callEvent(key){R.queue.push({key,budget:rollF(DIRECTOR.budget),wait:0});if(key==='column')R.column=true;if(key==='elite')R.elitePack=true;}
// Places what an event brings: everyone at once, or one by one (gap); with warn > 0 they would wait that long first
function bringIn(P,dt){P.t-=dt;
 while(P.spots.length&&P.t<=1e-9){P.started=true;if(P.gap){placeSpot(P.spots.shift());P.t+=P.gap;}else P.spots.splice(0).forEach(placeSpot);}
 if(!P.spots.length)R.pending=null;}
function direct(dt){const D=DIRECTOR,i=stageIdx();
 if(R.pending)bringIn(R.pending,dt);
 if((R.eventT=(R.eventT??rollF(D.firstEvent))-dt)<=0){R.eventT+=rollF(D.eventEvery);const key=pickEvent();if(key)callEvent(key);}
 if(!R.column&&R.threat>=STAGE_THREAT*D.columnAt&&EVENTS.column.from<=i)callEvent('column');
 if(!R.elitePack&&R.threat>=STAGE_THREAT*D.eliteAt&&EVENTS.elite.from<=i)callEvent('elite');
 const now=onScreen(),target=threatTarget(),q=R.queue[0];
 if(q&&!R.pending){q.wait+=dt;R.pending=rollEvent(q,target*(1+D.over)-now.threat,D.maxEnemies-now.n,q.wait>=D.wait);if(R.pending){R.queue.shift();bringIn(R.pending,0);return;}}
 if((R.spawnT-=dt)<=0&&!R.queue.length&&now.threat<target)spawnGroup(now,target);}
// One role from one edge point, until the target is reached: so at most one enemy over it
function spawnGroup(now,target){const role=pickRole(),[x,y]=edgePoint(),max=DIRECTOR.maxEnemies;
 for(let k=rollN(DIRECTOR.group),th=now.threat,n=now.n;k>0&&th<target&&n<max;k--,n++,th+=threatOf({role}))placeSpot({x:x+(Math.random()-0.5)*36,y:y+(Math.random()-0.5)*36,role});
 R.spawnT=rollF(DIRECTOR.groupGap);}
// An event's enemies, trimmed to its budget (not below its usual minimum) and to the free room. null = doesn't fit; late = then as many as fit.
function rollEvent({key,budget},room,free,late){if(key==='elite')return rollElites(room,free,late);
 const P=EVENTS[key],h=R.hero,alt=P.role&&ENEMY_ROLES[P.role].from>stageIdx();
 const role=alt?P.alt.role:P.role||pickRole(P.roles),[lo,hi]=alt?P.alt.count:P.count,th=threatOf({role}),r=ENEMY_ROLES[role].r;
 const fit=Math.min(free,Math.floor(room/th+1e-9));if(free<1||fit<lo&&!late)return null;
 const n=Math.max(1,Math.min(fit,Math.max(lo,Math.min(rollN([lo,hi]),Math.floor(budget/th+1e-9))))),each=f=>Array.from({length:n},(_,k)=>({role,...f(k)}));
 const ev=spots=>({key,role,t:P.warn,gap:P.gap?.[role],spots});
 if(key==='ring'){const a0=Math.random()*Math.PI*2;return ev(each(k=>{const a=a0+k/n*Math.PI*2;return{x:clampX(h.x+Math.cos(a)*P.radius,r),y:clampY(h.y+Math.sin(a)*P.radius,r),a};}));}
 if(key==='burst'){const cx=Math.random()<0.5?40:ARENA_W-40,cy=Math.random()<0.5?GROUND_TOP+40:ARENA_H-40;
  return ev(each(()=>({x:clampX(cx+(Math.random()-0.5)*56,r),y:clampY(cy+(Math.random()-0.5)*56,r)})));}
 const side=Math.random()*4|0,[x,y]=edgePoint(side);return {...ev(each(()=>({x,y}))),side};}
// Elite pack: elites of one role (how many by chapter, EVENTS.elite.count) and escorts of that role, together from one edge. It ignores the budget
// but not the room: escorts go first, then elites; it waits if not even the fewest elites fit, and comes late with at least one elite.
function rollElites(room,free,late){const P=EVENTS.elite,i=stageIdx(),ch=chap(i)+1,role=pickRole();
 const cnt=Object.entries(P.count).filter(([c])=>+c<=ch).pop()[1],te=threatOf({role,elite:true}),tn=threatOf({role});
 let ne=rollN(cnt),nx=rollN(P.escort);const over=()=>ne*te+nx*tn>room+1e-9||ne+nx>free;
 while(over()&&nx>0)nx--;while(over()&&ne>cnt[0])ne--;
 if(free<1||over()&&!late)return null;
 while(over()&&ne>1)ne--;
 const side=Math.random()*4|0,[x,y]=edgePoint(side),r=ENEMY_ROLES[role].r*ELITE.size;
 const spots=Array.from({length:ne+nx},(_,k)=>({role,elite:k<ne,x:clampX(x+(Math.random()-0.5)*44,r),y:clampY(y+(Math.random()-0.5)*44,r)}));
 return{key:'elite',role,t:P.warn,spots,side};}
const placeSpot=s=>spawnEnemy(false,s.x,s.y,s.role,s.elite);
// elite: HP ×6 (×10 late), damage, size and speed by ELITE
function spawnEnemy(boss,sx,sy,role='grunt',elite=false){const i=stageIdx(),[ex,ey]=edgePoint(),x=sx??ex,y=sy??ey,ro=ENEMY_ROLES[role],E=elite?ELITE:null;
 const hp=enemyHp(i)*(boss?BOSS.hp:ro.hp)*(0.9+Math.random()*0.2)*(E?eliteMult(i):1);
 const spd=boss?BOSS.spd:ro.spd[0]+Math.random()*(ro.spd[1]-ro.spd[0]);
 R.enemies.push({x,y,r:boss?BOSS.r:ro.r*(E?E.size:1),hp,max:hp,dmg:enemyDmg(i)*(boss?BOSS.dmg:ro.dmg)*(E?E.dmg:1),spd:spd*(E?E.spd:1),boss,role,...(E?{elite:true}:{}),
  atkCd:1,stun:0,sunder:0,bashT:0,bleeds:[],hue:boss?285:Math.random()*30,dead:false});}
// The champion of stage 5: a big brute that walks in from the edge farthest from the hero
function spawnChampion(){const i=stageIdx(),C=CHAMPION,h=R.hero,r=ENEMY_ROLES[C.sprite].r*C.size,hp=enemyHp(i)*C.hp;
 const far=[[h.x,GROUND_TOP+r],[ARENA_W-r,h.y],[h.x,ARENA_H-r],[r,h.y]].reduce((a,p)=>Math.hypot(p[0]-h.x,p[1]-h.y)>Math.hypot(a[0]-h.x,a[1]-h.y)?p:a);
 const e={x:far[0],y:far[1],r,hp,max:hp,dmg:enemyDmg(i)*C.dmg,spd:C.spd,boss:false,champ:true,role:C.sprite,atkCd:1,stun:0,sunder:0,bashT:0,bleeds:[],hue:0,dead:false};
 R.enemies.push(e);R.champ.e=e;R.champT=C.time;R.tally.champ++;anomBossify(e);}
// Enrage: once the boss's or the champion's timer runs out it fights on, its damage ×(1 + ENRAGE.step × n), n = 1 at once and +1 every ENRAGE.every seconds.
// Unbreakable caps that at TALENT_FX.unbreak.cap for the hero (enrageMult(e,true)) and gives him +dmg per step against it.
const enrageOf=t=>t==null?0:Math.floor(t/ENRAGE.every)+1, enrageN=e=>enrageOf(e.boss?R.bossEnr:R.champ?.e===e?R.champEnr:null);
const enrageMult=(e,hero)=>{const m=1+ENRAGE.step*enrageN(e);return hero&&talent('unbreak')?Math.min(m,TALENT_FX.unbreak.cap):m;};
// Talents on the hero's main hits: Pressure, Rampage, Expose (stacks on the target), Unbreakable
const talentHit=t=>(1+(bossLike(t)?talent('bossDmg'):0))*(1+RAMPAGE.dmg*(R.rage||0))*(1+TALENT_FX.expose.per*(t.expose||0))*(talent('unbreak')?1+TALENT_FX.unbreak.dmg*enrageN(t):1);
const atkOf=e=>e.boss?BOSS.atk:e.champ?CHAMPION.atk:roleOf(e).atk;
// All enemy stuns go through here so resistance (stunMulOf) applies everywhere.
function stunEnemy(e,s){e.stun=Math.max(e.stun,s*stunMulOf(e));}

// Targeting: 1) enemies already within reach come first, so the hero never walks away from enemies hitting him;
// 2) among the candidates the weapon decides: greatsword prefers enemies with others close around them,
//    hammer prefers the toughest (bosses first); distance always counts so he doesn't cross the arena for a small gain.
const dist=e=>Math.hypot(e.x-R.hero.x,e.y-R.hero.y), inReach=(e,st)=>dist(e)<=st.range+e.r+4;
function pickTarget(st){const a=R.enemies.filter(e=>!e.dead);if(!a.length)return null;
 const near=a.filter(e=>inReach(e,st)),pool=near.length?near:a,blunt=S.equip.weapon.kind==='blunt';
 const top=Math.max(...pool.map(e=>e.max));let best=null,bs=-1e9;
 for(const e of pool){let s;
  if(blunt)s=(e.max/top)*100+(e.boss?100:0)-dist(e)*0.6;
  else{let n=0;for(const o of a)if(o!==e&&Math.hypot(o.x-e.x,o.y-e.y)<40)n++;s=n*25-dist(e)*0.6;}
  if(s>bs){bs=s;best=e;}}
 return best;}

// ================= COMBAT =================
const dmgTxt=n=>fmt(n<10?Math.round(n*10)/10:n);// one decimal under 10, and only when it isn't .0
function fxText(x,y,t,c,big,small){const T=R.fx.filter(f=>f.k==='t'),N=GAME_FEEL.num,life=big?N.critLife:FX_TEXT_LIFE;
 x+=(fxRnd()*2-1)*N.dx;for(let k=0;k<N.steps&&T.some(f=>Math.hypot(f.x-x,f.y-y)<N.near);k++)y-=N.up;// not on top of another number
 if(T.length>=FX_TEXT_MAX)R.fx.splice(R.fx.indexOf(T[0]),1);// oldest number goes first
 R.fx.push({k:'t',x,y,t,c,big,small:!!small,life,max:life,v:N.v});}
// Bleed ticks: every BLEED_TICK.every seconds (and when the bleeding stops) the bleed damage since the last one, as one small number; none with effects off
function bleedTick(e){if(e.bleedT<BLEED_TICK.every-1e-9&&e.bleeds.length&&!e.dead)return;
 const d=+e.bleedSum.toFixed(6);// sums of 0.05 s steps drift a hair below the true value
 if(d>=0.05&&S.fx)fxText(e.x,e.y-e.r,dmgTxt(d),FX_COL.bleed,false,true);e.bleedSum=e.bleedT=0;}
function fxRing(x,y,r,c,wait=0){R.fx.push({k:'r',x,y,r,c,life:0.35+wait});}// wait = seconds until it shows
// Loot orb for a drop at (x,y): kept items end in a rarity-coloured burst on the hero, salvaged ones in "+X g" (see LOOT_FX)
const REDUCED_MQ=matchMedia('(prefers-reduced-motion: reduce)');
function lootFx(it,kept,x,y,n=0){const L=LOOT_FX,c=kept?RAR[it.rar].c:L.salvC;
 const end=()=>{play(kept?'loot'+it.rar:'coin');kept?fxRing(R.hero.x,R.hero.y,L.burstR,c):fxText(R.hero.x,R.hero.y-HERO_TXT_Y,`+${fmt(salvageGold(it.ilvl,it.rar))} g`,L.goldC);};
 if(REDUCED_MQ.matches){play(kept?'loot'+it.rar:'coin');fxRing(R.hero.x,R.hero.y,L.burstR,c);return;}// no flying or flash: just a ring on the hero
 if(kept&&it.rar===3){if(!calmFx())R.flash=L.flash;shake('epic');}
 if(R.loot.length>=L.max){end();return;}
 R.loot.push({x:x+n*L.offset,y,c,t:-n*L.stagger,hold:kept&&it.rar>=2?L.hold:0,end});}
// Damage counter, for the balance bot only: damage dealt per source (R.dmgBy) and what the main attacks alone would have dealt
// without mastery picks (R.dmgBase). Not measured yet: defensive combat picks (Iron Will, Second Wind, Fortress, Bash, Concussion).
// one = against a single enemy (a boss): without the area picks.
const AREA_SRC=['cleave','whirl','quake','shockwave','bulwark'];
const TALENT_SRC=['combo','arc','overcharge','aftershock','echo','skill','twist','imprint'];// talent, trophy and skill damage, not a mastery pick's
const combatMult=one=>R.dmgBase?Object.entries(R.dmgBy).reduce((a,[k,d])=>a+(one&&AREA_SRC.includes(k)||TALENT_SRC.includes(k)?0:d),0)/R.dmgBase:1;
const shieldHit=o=>o.src==='thorns'||o.src==='bulwark';
// Damage taken: Sunder, Giant Slayer (weapon hits on a boss), Punish (any stun), Shield Bash (only while its own stun lasts: e.bashT)
function hit(e,dmg,o={}){if(e.dead)return;const src=o.src||'main',P=PICK;if(e.shield>0)dmg=anomShield(e,dmg,src);
 if(e.sunder>0)dmg*=1+P.sunder.dmg;
 if(!shieldHit(o)&&bossLike(e)&&act('greatsword','giant'))dmg*=1+(e.hp>e.max*P.giant.at?P.giant.high:P.giant.boss);
 if(e.stun>0&&act('blunt','punish'))dmg*=1+P.punish.dmg;
 if(e.bashT>0)dmg*=1+P.bash.dmg;
 R.dmgBy[src]=(R.dmgBy[src]||0)+dmg;
 const real=Math.min(dmg,e.hp);e.hp-=dmg;e.flash=Math.max(e.flash||0,o.crit?HIT_FLASH.crit:HIT_FLASH.hit);e.flashCrit=!!(o.crit||e.flashCrit&&e.flash>HIT_FLASH.hit);
 if(!shieldHit(o)&&!R.anom)addMastery(S.equip.weapon.kind,real/enemyHp(stageIdx())*4);
 if(!o.quiet){fxText(e.x,e.y-e.r,dmgTxt(dmg),o.crit?FX_COL.crit:FX_COL.hit,o.crit);feelHit(e,o.crit);}
 if(e.hp<=0)kill(e,o);}
function aoe(x,y,rad,dmg,o){fxRing(x,y,rad,shieldHit(o)?'#6fb2ff':'#d8b25a');for(const e of R.enemies)if(!e.dead&&Math.hypot(e.x-x,e.y-y)<rad+e.r)hit(e,dmg,o);}
// Enemies near (x,y) other than t, for Cleave and Shockwave
const nearTarget=(t,x,y)=>R.enemies.filter(e=>e!==t&&!e.dead&&Math.hypot(e.x-x,e.y-y)<CLEAVE_R);
function attack(t,st){const h=R.hero,P=PICK;h.swing=SWING_S;h.attacks++;const wk=S.equip.weapon.kind;
 if(h.focusOn!==t){h.focusOn=t;h.focusT=0;}// Focus: time on this target counts from the first attack on it
 let dmg=st.dmg*(act('greatsword','frenzy')?1+P.frenzy.dmg*R.frenzy:1)*(1+TROPHY.shield.dmg*(R.reb||0));const crit=Math.random()<st.crit||!t.seen&&trophy('helmet')||dazzleCrit(t);t.seen=true;if(crit)dmg*=st.critMult;
 if(act('greatsword','focus')&&h.focusT>=P.focus.after-1e-9)dmg*=1+P.focus.dmg;
 if(act('greatsword','guardbreak')&&h.attacks%P.guardbreak.every===0){dmg*=P.guardbreak.mult;stunEnemy(t,P.guardbreak.stun);}
 if(wk==='blunt'){h.hits++;if(act('blunt','crusher')&&h.hits%P.crusher.every===0)dmg*=P.crusher.mult;}
 if(act('greatsword','exec')){const big=bossLike(t);if(!big&&t.hp/t.max<P.exec.below)dmg=Math.max(dmg,t.hp+1);else if(big&&t.hp/t.max<P.exec.boss)dmg*=1+P.exec.dmg;}
 dmg*=talentHit(t);const tx=t.x,ty=t.y;play(crit?'crit':t.boss?'bossHit':'hit');
 {const s0=stats(S.equip,{mastery:true});R.dmgBase+=s0.dmg*(crit?s0.critMult:1)*talentHit(t)/(1+P.momentum.aspd*(R.mom||0));}// Momentum adds attacks, not damage: its extra ones are taken out
 hit(t,dmg,{crit,src:'main'});
 if(crit&&trophy('ring')&&!t.dead&&Math.random()<TROPHY.ring.chance)hit(t,dmg,{crit,src:'echo'});
 if(wk==='blunt'&&trophy('blunt')&&h.hits%TROPHY.blunt.every===0)R.cracks.push({x:tx,y:ty,t:TROPHY.blunt.delay,d:dmg*TROPHY.blunt.pct});
 if(talent('expose')&&bossLike(t))t.expose=Math.min(TALENT_FX.expose.max,(t.expose||0)+1);
 if(talent('combo')&&h.attacks%TALENT_FX.combo.every===0){fxText(h.x,h.y-HERO_TXT_Y,'Combo',FX_COL.crit);for(let k=0;k<TALENT_FX.combo.hits&&!t.dead;k++)hit(t,dmg*TALENT_FX.combo.pct,{src:'combo'});}
 if(crit&&talent('arc')){const A=TALENT_FX.arc,ns=R.enemies.filter(e=>e!==t&&!e.dead&&Math.hypot(e.x-tx,e.y-ty)<A.r).sort((a,b)=>Math.hypot(a.x-tx,a.y-ty)-Math.hypot(b.x-tx,b.y-ty)).slice(0,A.n);
  for(const e of ns){R.fx.push({k:'l',x:tx,y:ty,x2:e.x,y2:e.y,c:'#9fe8ff',life:0.25});hit(e,dmg*A.pct,{src:'arc'});}}
 if(crit&&act('greatsword','bleed')&&!t.dead){if(t.bleeds.length>=P.bleed.max)t.bleeds.shift();t.bleeds.push({dps:dmg*P.bleed.pct/P.bleed.dur,t:P.bleed.dur});}// a new one replaces the oldest
 if(wk==='blunt'){
  if(!t.dead){if(act('blunt','sunder'))t.sunder=P.sunder.dur;
   if(act('blunt','stun')&&Math.random()<P.stun.chance)stunEnemy(t,P.stun.dur);
   if(act('blunt','punish')&&h.hits%P.punish.every===0)stunEnemy(t,P.punish.stun);}
  if(act('blunt','shockwave')&&h.hits%P.shockwave.every===0){fxRing(tx,ty,CLEAVE_R,'#d8b25a');for(const e of nearTarget(t,tx,ty))hit(e,dmg*P.shockwave.pct,{src:'shockwave'});}}
 if(act('greatsword','cleave'))for(const e of nearTarget(t,tx,ty))hit(e,dmg*P.cleave.pct,{src:'cleave'});
 if(act('greatsword','whirl')&&h.attacks%P.whirl.every===0)aoe(h.x,h.y,P.whirl.r,st.dmg*P.whirl.pct,{src:'whirl'});}
// What Bloodthirst, Momentum and Blood Frenzy do on a kill, and for every BOSS_HIT_KILL_S seconds of hitting a boss, elite or champion (see update)
function killPerks(st){const P=PICK;
 if(talent('rampage')){R.rage=Math.min(RAMPAGE.max,(R.rage||0)+1);R.rageT=RAMPAGE.dur;}
 if(act('greatsword','lifeKill'))R.hero.hp=Math.min(st.hp,R.hero.hp+st.hp*P.lifeKill.heal);
 if(act('greatsword','momentum')){R.mom=Math.min(P.momentum.max,R.mom+1);R.momT=P.momentum.dur;}
 if(act('greatsword','frenzy'))R.frenzy=Math.min(Math.round(P.frenzy.max/P.frenzy.dmg),R.frenzy+1);}
function gainDm(e,n){S.dm+=n;dirty();fxText(e.x,e.y-e.r-22,`+${n} Dark Matter`,DARK_MATTER.col,true);}
// Rewards: bosses and champions by their tables; elites pay ×eliteMult in gold, XP and drop chance, and roll rarity twice (dropItem luck)
function kill(e,o){e.dead=true;igniteJump(e);R.dying.push({e,ch:S.chapter,t:SPRITE_FX.fade});feelKill(e);play(e.boss?'bossDown':'kill');const i=stageIdx(),st=stats(),ro=roleOf(e),m=e.elite?eliteMult(i):1,live=1+talent('live');
 if(!R.anom){// an anomaly run pays no gold, XP, items or Dark Matter: its reward comes at the end
 S.gold+=goldFor(i)*(e.boss?BOSS.gold:e.champ?CHAMPION.gold:ro.loot*m)*(1+talent('gold'))*live;addXp(xpFor(i)*(e.boss?BOSS.xp:e.champ?CHAMPION.xp:ro.loot*m)*live);
 if(e.boss){// first kill: full loot and Dark Matter; repeat kills drop no items and fill the Dark Matter meter
  if(i>S.best){dropItem(i,true,e.x,e.y);if(Math.random()<0.5)dropItem(i,true,e.x,e.y,1);gainDm(e,worldBossAt(S.chapter)?DARK_MATTER.world:DARK_MATTER.boss);}
  else if(dmCounts()&&++S.dmMeter>=DARK_MATTER.meter){S.dmMeter=0;gainDm(e,1);}}
 else if(e.champ){dropItem(i,true,e.x,e.y);if(dmCounts()&&Math.random()<DARK_MATTER.champ)gainDm(e,1);}// exactly one item, rarity rolled twice
 else if(Math.random()<DROP_CHANCE*ro.drop*m)dropItem(i,!!e.elite,e.x,e.y);
 if(e.elite){R.tally.elites++;if(R.live)flashMeter();}
 }
 killPerks(st);
 if(talent('lucky')&&!e.boss&&!R.anom&&Math.random()<TALENT_FX.lucky.chance){const g=goldFor(i)*TALENT_FX.lucky.kills*(1+talent('gold'))*live;S.gold+=g;fxText(e.x,e.y-e.r-8,`+${fmt(g)} g`,LOOT_FX.goldC,true);if(R.live)play('coin');}
 if(act('blunt','quake')&&o.src!=='quake')aoe(e.x,e.y,PICK.quake.r,st.dmg*PICK.quake.pct,{src:'quake'});
 if(R.clear)return;
 if(R.anom){anomKill(e);return;}
 if(isBoss()){if(e.boss)R.clear=true;}
 else if(e.champ){R.clear=true;R.tally.champWin++;}
 else if((R.threat+=threatOf(e))>=STAGE_THREAT-1e-9&&!R.champ){if(championStage(i))callChampion();else R.clear=true;}}
// Stage 5's meter is full: the director rests, the banner shows, then the champion walks in (update)
function callChampion(){R.champ={t:CHAMPION.banner,e:null};R.queue=[];R.pending=null;if(R.live)championBanner();}
function damageHero(e,noBlock){const h=R.hero,st=stats(),P=PICK;// noBlock: a meteor (anomaly.js), which has no attacker to block
 if(h.immune>0){fxText(h.x,h.y-HERO_TXT_Y,'Immune',FX_COL.guard);return;}
 if(!noBlock&&Math.random()<st.block){play('block');if(!R.anom)addMastery('shield',e.dmg/enemyDmg(stageIdx())*4);fxText(h.x,h.y-HERO_TXT_Y,'Block',FX_COL.guard);feelBlock();
  if(trophy('shield')){R.reb=Math.min(TROPHY.shield.max,(R.reb||0)+1);R.rebT=TROPHY.shield.dur;}
  if(act('shield','bash')){stunEnemy(e,P.bash.stun);e.bashT=P.bash.stun*stunMulOf(e);}// its +damage lasts as long as its own stun
  if(act('shield','thorns'))hit(e,st.dmg*P.thorns.pct,{src:'thorns'});
  if(act('shield','bulwark')&&++h.blocks%P.bulwark.every===0)aoe(h.x,h.y,P.bulwark.r,st.dmg*P.bulwark.pct,{src:'bulwark'});
  return;}
 let dmg=e.dmg*enrageMult(e,true)*(1-st.armour)*(bossLike(e)?1-talent('bossCut'):1);// armour: less damage from every hit that gets past block; Stand Firm
 if(act('greatsword','ironwill')&&R.enemies.filter(o=>!o.dead&&Math.hypot(o.x-h.x,o.y-h.y)<=st.range+o.r+4).length>=P.ironwill.near)dmg*=1-P.ironwill.cut;
 R.barT=0;if(R.barrier>0){const a=Math.min(R.barrier,dmg);R.barrier-=a;dmg-=a;if(!dmg){fxText(h.x,h.y-HERO_TXT_Y,'Barrier',FX_COL.guard);return;}}
 if(talent('overcharge')&&(R.charge=(R.charge||0)+dmg)>=st.hp){R.charge=0;fxText(h.x,h.y-HERO_TXT_Y-10,'Overcharge',FX_COL.guard,true);aoe(h.x,h.y,TALENT_FX.overcharge.r,st.dmg*TALENT_FX.overcharge.pct,{src:'overcharge'});}
 h.hp-=dmg;R.hurtT=0.45;feelHurt(e,dmg/st.hp);if(h.hitCd<=0){h.hitT=HERO_HIT_S;h.hitCd=SPRITE_FX.hitGap;}play('hurt');fxText(h.x,h.y-HERO_TXT_Y,'-'+dmgTxt(dmg),FX_COL.taken);
 if(h.hp>0&&h.hp<st.hp*P.secondwind.below&&act('greatsword','secondwind')&&(R.swCd||0)<=0){h.hp+=st.hp*P.secondwind.heal;R.swCd=P.secondwind.cd;fxText(h.x,h.y-HERO_TXT_Y-10,'Second Wind',FX_COL.heal,true);}
 if(h.hp<=0&&!R.lastStand&&trophy('armour')){R.lastStand=true;h.hp=1;h.immune=TROPHY.armour.immune;fxText(h.x,h.y-HERO_TXT_Y-10,'Last Stand',FX_COL.guard,true);}
 if(h.hp<=0)R.death=true;}

// Run stats: play time counts fight time while the game runs (never offline time)
// ---- Skills (v0.5.17) ----
const skillOf=()=>SKILLS[S.equip.weapon.kind],impactS=()=>SPRITES.fx.impact.frames*SPRITES.fx.impact.ms/1000;
// Fires the weapon's skill if it is ready and an enemy is there; true when it fired
function castSkill(){const K=skillOf(),h=R.hero,a=R.enemies.filter(e=>!e.dead);if(!K||R.skillCd>0||!a.length)return false;
 const d=stats().dmg*K.mult;R.skillCd=K.cd;R.skillN=(R.skillN||0)+1;
 if(K.id==='slash'){const t=h.target&&!h.target.dead?h.target:a.reduce((b,e)=>dist(e)<dist(b)?e:b),ang=Math.atan2(t.y-h.y,t.x-h.x);
  R.skills.push({k:'slash',x:h.x,y:h.y,vx:Math.cos(ang)*K.speed,vy:Math.sin(ang)*K.speed,go:0,d,hit:[],t:0});if(R.live)play('swoosh');}
 else{let best=a[0],n=-1;for(const e of a){const c=a.filter(o=>Math.hypot(o.x-e.x,o.y-e.y)<K.r).length;if(c>n||c===n&&dist(e)<dist(best)){best=e;n=c;}}
  R.skills.push({k:'hammer',x:best.x,y:best.y,d,t:0,done:false});}
 return true;}
function stepSkills(dt){if(R.skillCd>0)R.skillCd-=dt;if(S.autoSkill&&!(R.skillCd>0))castSkill();
 for(const f of R.skills){f.t+=dt;
  if(f.k==='slash'){const K=SKILLS.greatsword;f.x+=f.vx*dt;f.y+=f.vy*dt;f.go+=K.speed*dt;
   for(const e of R.enemies)if(!e.dead&&!f.hit.includes(e)&&Math.hypot(e.x-f.x,e.y-f.y)<K.w+e.r){f.hit.push(e);hit(e,f.d,{src:'skill'});imprintSlashHit(f,e);}
   if(f.go>=K.range||f.x<-20||f.x>ARENA_W+20||f.y<GROUND_TOP-30||f.y>ARENA_H+20){f.end=true;imprintSlashEnd(f);}}
  else{const K=SKILLS.blunt;if(!f.done&&f.t>=K.fall){f.done=true;for(const e of R.enemies)if(!e.dead&&Math.hypot(e.x-f.x,e.y-f.y)<K.r+e.r)hit(e,f.d,{src:'skill'});
    imprintHammer(f);if(R.live){shake('bossHit');play('bossLand');}}
   else if(f.done&&f.t>=K.fall+impactS())f.end=true;}}
 if(R.skills.length)R.skills=R.skills.filter(f=>!f.end);}
function update(dt){S.runStats.playT+=dt;sampleGold();if(R.hold){R.hold=false;endStage();}const h=R.hero,st=stats();
 if(isBoss()&&!R.bossSpawned){spawnEnemy(true);R.bossSpawned=true;R.bossT=BOSS_TIME_S;bossArrives(R.enemies[R.enemies.length-1]);}
 // Boss timer runs on game time; past 0 with the boss alive it is enraged (R.bossEnr counts the seconds since).
 else if(R.bossSpawned&&!R.clear&&R.enemies.some(e=>e.boss&&!e.dead)&&(R.bossT-=dt)<=0){R.bossEnr=(R.bossEnr??-R.bossT-dt)+dt;R.bossT=0;}
 // Champion: the banner first, then it walks in; its timer runs on game time like the boss's and it enrages the same way
 if(R.champ){const C=R.champ;if(!C.e){if((C.t-=dt)<=0)spawnChampion();}else if(!R.clear&&!C.e.dead&&(R.champT-=dt)<=0){R.champEnr=(R.champEnr??-R.champT-dt)+dt;R.champT=0;}}
 else if(!isBoss())direct(dt);
 else{R.spawnT-=dt;if(R.enemies.length<=BOSS.packLow)R.spawnT=Math.min(R.spawnT,BOSS.packSoon);if(R.spawnT<=0)bossPack();}// few left: the next pack comes soon
 h.hp=Math.min(st.hp,h.hp+st.hp*st.regen*dt);
 stepSkills(dt);anomStep(dt);
 // HP bar animation: the red bar glides to the real value; the pale trail holds briefly after a hit, then drains to it
 {const pct=Math.max(0,h.hp/st.hp);R.hpShow+=(pct-R.hpShow)*Math.min(1,dt*14);R.hurtT-=dt;
  if(pct>=R.hpTrail)R.hpTrail=R.hpShow;else if(R.hurtT<=0)R.hpTrail=Math.max(R.hpShow,R.hpTrail-dt*0.9);}
 if(h.immune>0)h.immune-=dt;
 h.hitT-=dt;h.hitCd-=dt;// flinch timers (looks only)
 if(talent('barrier')){const m=st.hp*TALENT_FX.barrier.hp;R.barT=(R.barT||0)+dt;if(R.barrier==null||R.barT>=TALENT_FX.barrier.wait&&R.barrier<m){if(R.barrier!=null&&R.live)fxRing(h.x,h.y,HERO_R+10,FX_COL.guard);R.barrier=m;R.barT=0;}}
 R.stageT=(R.stageT||0)+dt;if(R.rebT>0&&(R.rebT-=dt)<=0)R.reb=0;
 for(const c of R.cracks||[])if((c.t-=dt)<=0)aoe(c.x,c.y,TROPHY.blunt.r,c.d,{src:'aftershock'});if(R.cracks?.length)R.cracks=R.cracks.filter(c=>c.t>0);
 if(R.swCd>0)R.swCd-=dt;if(R.rageT>0&&(R.rageT-=dt)<=0)R.rage=0;if(R.momT>0&&(R.momT-=dt)<=0)R.mom=0;
 if(act('shield','fortress')&&(h.fortT+=dt)>=PICK.fortress.every){h.fortT=0;h.immune=PICK.fortress.dur;}
 // Commit to a target until it dies; switch early only if it drifted out of reach while another enemy is in reach.
 if(!h.target||h.target.dead){h.target=pickTarget(st);h.retarget=0.4;}
 else if((h.retarget-=dt)<=0){h.retarget=0.4;if(!inReach(h.target,st)){const c=pickTarget(st);if(c&&inReach(c,st))h.target=c;}}
 if(h.atkCd>0)h.atkCd-=dt;if(h.swing>0)h.swing-=dt;if(h.target===h.focusOn)h.focusT+=dt;
 const t=h.target;h.moving=false;
 if(t){const dx=t.x-h.x,dy=t.y-h.y,d=Math.hypot(dx,dy)||1,reach=st.range+t.r;h.face=Math.atan2(dy,dx);
  if(d>reach-4){const mv=Math.min(90*dt,d-reach+4);h.x+=dx/d*mv;h.y+=dy/d*mv;h.moving=true;}
  if(d<=reach+2&&bossLike(t)&&(R.bossHitT+=dt)>=BOSS_HIT_KILL_S){R.bossHitT-=BOSS_HIT_KILL_S;killPerks(st);}// fighting a boss, elite or champion counts as kills
  if(d<=reach+2&&h.atkCd<=0){attack(t,st);h.atkCd=1/(st.aps*(1+PICK.momentum.aspd*(R.mom||0))*(R.stageT<TROPHY.boots.dur&&trophy('boots')?1+TROPHY.boots.aspd:1));}}
 h.x=clampX(h.x,HERO_R);h.y=clampY(h.y,HERO_R);
 for(const e of R.enemies){if(e.dead)continue;
  if(e.sunder>0)e.sunder-=dt;if(e.bashT>0)e.bashT-=dt;
  if(e.flash>0)e.flash-=dt;
  if(e.bleeds.length){let d=0;for(const b of e.bleeds){d+=b.dps*Math.min(dt,b.t);b.t-=dt;}e.bleeds=e.bleeds.filter(b=>b.t>0);
   e.bleedSum=(e.bleedSum||0)+d;e.bleedT=(e.bleedT||0)+dt;hit(e,d,{quiet:true,src:'bleed'});bleedTick(e);if(e.dead)continue;}
  e.moving=false;if(e.stun>0){e.stun-=dt;continue;}e.daz=false;
  const dx=h.x-e.x,dy=h.y-e.y,d=Math.hypot(dx,dy)||1,md=e.r+HERO_R;
  if(d>md){const v=e.spd*anomSpd(e)*dt;e.x+=dx/d*v;e.y+=dy/d*v;e.moving=true;}
  if((e.atkCd-=dt)<=0&&d<=md+3){e.atkCd=atkOf(e);damageHero(e);}}
 const L=R.enemies;// keep enemies from stacking
 for(let a=0;a<L.length;a++)for(let b=a+1;b<L.length;b++){const p=L[a],q=L[b],dx=q.x-p.x,dy=q.y-p.y,d=Math.hypot(dx,dy)||1,o=p.r+q.r-d;
  if(o>0){const k=o/d/2;p.x-=dx*k;p.y-=dy*k;q.x+=dx*k;q.y+=dy*k;}}
 for(const e of L){e.x=clampX(e.x,e.r);e.y=clampY(e.y,e.r);}
 R.enemies=L.filter(e=>!e.dead);
 stepFx(dt);
 // After a boss kill the stage ends once the freeze is over (see feelKill), so the kill is seen in its own arena; the clear counts right away.
 if(R.hold){if(!R.death){cleared(stageIdx());return;}R.hold=false;}
 endStage();}
// Stage i is beaten: remember the best one; a new chapter just opened gets its banner on arrival (see feel.js).
// Only the next stage in line counts: a stage reached by a test-mode jump never raises your best.
function cleared(i){if(R.anom||i!==S.best+1)return;S.best=i;if((i+1)%STAGES_PER_CHAPTER===0){R.newCh=chap(i)+2;S.runStats.bossT[chap(i)+1]=Math.round(S.runStats.playT);}}// run stats: play time at each chapter boss's first kill
// How the stage ends, if it does: checked after every tick.
function endStage(){
 if(R.anom&&!(R.death||R.clear))return;
 if(R.anom){anomEnd(R.clear);return;}// an anomaly run ends in its own way (anomaly.js)
 // A death fails the attempt (a boss or champion past its timer is enraged, not a fail).
 if(R.death&&R.champ?.e&&!R.champ.e.dead)R.tally.champFail++;
 if(R.death){play('fall');const d=S.runStats.deaths;d[S.chapter]=(d[S.chapter]||0)+1;R.fails=(R.fails||0)+1;R.death=R.clear=false;const i=stageIdx();
  // a fall on a new stage steps back one; a test-mode jump past it just restarts
  if(i>S.best&&!(S.test&&i>S.best+1)){const back=Math.max(0,i-1);toast(`You fell at ${stageLabel(i)}. Back to ${stageLabel(back)}, farming until you push again.`);S.autoPush=false;setIdx(back);}
  else{toast(`You fell at ${stageLabel(i)}. Restarting the stage.`);resetStage();}// already-cleared stage: no step back
  dirty();}
 else if(R.clear){R.clear=false;const i=stageIdx();if(i>=S.best-CLEAR_DUST.range)gainDust(CLEAR_DUST.dust*(1+talent('dust'))*(1+talent('live')));cleared(i);if(!isBoss())play('clear');// the boss has its own sound on the kill
  if(isBoss())toast(`${chapterLabel(S.chapter)} boss defeated!`);
  if(S.autoPush&&i+1<=reachIdx())setIdx(i+1);else resetStage();dirty();}}

