// Build generator for tools/build_sweep.py (and the tests), run inside the game's page: which builds to test, at which points, and one test fight.
'use strict';

// Everything is read from config.js, so new weapons, mastery picks, lines and training stats join on their own.
const buildRnd=s=>()=>{s=(s+0x6D2B79F5)>>>0;let t=Math.imul(s^s>>>15,1|s);t=(t+Math.imul(t^t>>>7,61|t))^t;return((t^t>>>14)>>>0)/4294967296;};
function withRandom(rnd,f){const real=Math.random;Math.random=rnd;try{return f();}finally{Math.random=real;}}
const pathsOf=w=>WEP[w].twoHand?[w]:[w,'shield'];// a one-handed weapon also uses the shield path
// The item kinds a build of weapon w wears: its weapon, a shield with a one-hander, and one of each other slot (all 6 filled)
const slotsFor=w=>SLOTS.filter(s=>s.id!=='offhand'||!WEP[w].twoHand).map(s=>s.id==='weapon'?w:s.kinds[0]);

// ================= BUILDS =================
const PICK_COMBOS=64;// per weapon: every combination of picks up to this many, otherwise this many different random ones
const MAIN_RAR=2;// every item's main stat counts as Rare, so a build's rarity only changes its lines
const BUILD_RAR=[[1,0.4],[2,0.4],[3,0.2]];// Commons have no lines, so they would test nothing
const ALL_TRAINING=Object.keys(TRAIN);
// Each profile spends the training gold on the cheapest stat of its first group, then (when nothing there fits any more) of the next
const TRAIN_PROFILES={even:[ALL_TRAINING],offence:[['str'],ALL_TRAINING],defence:[['vit'],ALL_TRAINING]};
function pickCombos(w){const slots=pathsOf(w).flatMap(p=>msFor(p).map(ms=>({p,ms,opts:MUT[p][ms].map(o=>o[0])})));
 const total=slots.reduce((a,s)=>a*s.opts.length,1),rnd=buildRnd(1+Object.keys(WEP).indexOf(w)),seen=new Set(),out=[];
 const add=choose=>{const picks={},ids=slots.map(s=>(picks[s.p]??={},picks[s.p][s.ms]=choose(s.opts)));const key=ids.join();if(!seen.has(key)){seen.add(key);out.push(picks);}};
 if(total<=PICK_COMBOS)for(let n=0;n<total;n++){let k=n;add(o=>{const id=o[k%o.length];k=Math.floor(k/o.length);return id;});}
 else while(out.length<PICK_COMBOS)add(o=>o[Math.floor(rnd()*o.length)]);
 return out;}
// per builds whose picks can be told apart: milestone j takes the parity of (k AND j+1), a balanced design in which every
// milestone's two picks are each in half the builds and no two milestones pick together. Needs two picks per milestone and fewer
// milestones than per (a power of 2); otherwise null.
function balancedPicks(w,per){const slots=pathsOf(w).flatMap(p=>msFor(p).map(ms=>({p,ms,opts:MUT[p][ms].map(o=>o[0])})));
 if(per&(per-1)||slots.length>=per||slots.some(s=>s.opts.length!==2))return null;
 const par=x=>{let n=0;for(;x;x&=x-1)n++;return n&1;};
 return Array.from({length:per},(_,k)=>{const picks={};slots.forEach((s,j)=>{(picks[s.p]??={})[s.ms]=s.opts[par(k&(j+1))];});return picks;});}
// All builds: {id, seed, weapon, picks:{path:{milestone:id}}, gear:[{kind,rar,lines}], train}. Every pick combination plays with every training
// profile, each time with its own gear. per = only this many builds per weapon: balanced picks (above) when possible, else spread evenly over the combinations.
function makeBuilds(per){const out=[],profiles=Object.keys(TRAIN_PROFILES);
 Object.keys(WEP).forEach((w,wi)=>{const bal=per&&balancedPicks(w,per),combos=bal||pickCombos(w),list=per?Array.from({length:per},(_,k)=>[bal?k:Math.round(k*(combos.length-1)/Math.max(1,per-1)),profiles[k%profiles.length]])
   :combos.flatMap((_,c)=>profiles.map(t=>[c,t]));
  for(const [c,train] of list){const seed=(wi+1)*10000+c*10+profiles.indexOf(train),rnd=buildRnd(seed);
   const gear=withRandom(rnd,()=>slotsFor(w).map(kind=>{let r=Math.random(),rar=BUILD_RAR[0][0];for(const [x,p] of BUILD_RAR){rar=x;if((r-=p)<0)break;}return{kind,rar,lines:rollLines(kind,rar,rar+(WEP[kind]?.twoHand?1:0),1)};}));
   out.push({id:`${w}-${c}-${train}`,seed,weapon:w,picks:combos[c],gear,train});}});
 return out;}
function spendTraining(profile,gold){const T=Object.fromEntries(ALL_TRAINING.map(k=>[k,0]));
 for(const group of TRAIN_PROFILES[profile])for(;;){const open=group.filter(k=>!(TRAIN[k].max&&T[k]>=TRAIN[k].max)).sort((a,b)=>trainCost(a,T[a])-trainCost(b,T[b]));
  const k=open[0];if(!k||trainCost(k,T[k])>gold)break;gold-=trainCost(k,T[k]);T[k]++;}
 return T;}

// ================= CHECKPOINTS =================
// Where builds are tested, worked out from the config and from calibration runs: runs = [{weapon, at:{stage index: {level, ilvl, gold, mastery:{path:level}}}}]
// (the hero when the bot first got there, playing that weapon only). One point at the second chapter of each world, one where each mastery
// milestone opens, one per entry in UNLOCKS; points within a chapter of each other merge into the last of them.
const median=v=>{const s=[...v].sort((a,b)=>a-b),m=s.length>>1;return s.length%2?s[m]:(s[m-1]+s[m])/2;};
const pathName=p=>KIND_NAME[p]||PATHS[p].n;
const placeName=i=>chapterLabel(chap(i)+1);
function makeCheckpoints(runs){
 const got=(list,i)=>{const at=list.filter(r=>r.at[i]).map(r=>r.at[i]);return at.length*2>=list.length?at:null;};// at least half of these runs got there
 const reach=list=>{let i=0;while(got(list,i+1))i++;return i;};
 const end=Math.max(...Object.keys(WEP).map(w=>reach(runs.filter(r=>r.weapon===w)))),users=p=>runs.filter(r=>pathsOf(r.weapon).includes(p));
 const masteryAt=(p,i)=>median(got(users(p),Math.min(i,reach(users(p)))).map(a=>a.mastery[p]));
 const pooled=(i,k)=>median(runs.filter(r=>r.at[i]).map(r=>r.at[i][k]));
 const first=f=>{for(let i=0;i<=end;i++)if(f(i))return i;return null;};
 const pts=[],late={},paths=[...new Set(Object.keys(WEP).flatMap(pathsOf))];
 const add=(i,why)=>{if(i!==null&&i<=end)pts.push({i,why:[why]});};
 WORLDS.forEach((w,k)=>add((k*CHAPTERS_PER_WORLD+1)*STAGES_PER_CHAPTER,'world start'));
 for(const p of paths)for(const ms of msFor(p)){const i=first(i=>masteryAt(p,i)>=ms),why=`${pathName(p)} milestone ${ms}`;if(i===null)(late[p]??=[]).push(ms);else add(i,why);}
 for(const u of UNLOCKS)add(u.stage??first(i=>pooled(i,'level')>=u.level),`${u.n} unlock`);
 pts.sort((a,b)=>a.i-b.i);
 const out=pts.map(p=>({...p,from:p.i}));// merge the closest two, then the next closest, as long as everything merged fits in one chapter
 for(;;){let k=0,gap=Infinity;for(let j=1;j<out.length;j++)if(out[j].i-out[j-1].from<=STAGES_PER_CHAPTER&&out[j].i-out[j-1].i<gap){k=j;gap=out[j].i-out[j-1].i;}
  if(!k)break;out[k].from=out[k-1].from;out[k].why=[...out[k-1].why,...out[k].why];out.splice(k-1,1);}
 // by = each weapon's own hero there, from its own bots only (at their furthest point if they didn't get that far): builds play as their weapon's hero
 const own=(w,i)=>{const list=runs.filter(r=>r.weapon===w),at=got(list,Math.min(i,reach(list))),m=k=>median(at.map(a=>a[k]));
  return{level:Math.round(m('level')),ilvl:Math.round(m('ilvl')),gold:Math.round(m('gold')),mastery:Object.fromEntries(pathsOf(w).map(p=>[p,Math.floor(median(at.map(a=>a.mastery[p])))]))};};
 const weps=Object.keys(WEP).filter(w=>runs.some(r=>r.weapon===w&&r.at[0]));
 const hero=(i,why)=>({idx:i,place:placeName(i),why:[...new Set(why)],level:Math.round(pooled(i,'level')),ilvl:Math.round(pooled(i,'ilvl')),gold:Math.round(pooled(i,'gold')),
  mastery:Object.fromEntries(paths.map(p=>[p,Math.floor(masteryAt(p,i))])),by:Object.fromEntries(weps.map(w=>[w,own(w,i)]))});
 const cps=out.map(c=>hero(c.i,c.why));
 for(const c of cps)if(cps.filter(o=>o.place===placeName(c.idx)||o.place===c.place).length>1)c.place=stageLabel(c.idx);// two in one chapter: say which stage
 // Milestones the runs never reached still get tested: at the last point, as if they had been
 if(Object.keys(late).length){const c=hero(cps.length?cps[cps.length-1].idx:end,[]);c.place+=' +';
  for(const p in late){c.mastery[p]=Math.max(...late[p]);for(const w in c.by)if(p in c.by[w].mastery)c.by[w].mastery[p]=c.mastery[p];}c.why=['not reached by the bot yet: '+Object.keys(late).flatMap(p=>late[p].map(ms=>`${pathName(p)} milestone ${ms}`)).join(', ')];cps.push({...c,extra:true});}
 return cps;}
// At most n of them: the closest two in a row become one (the later), until they fit. The extra one at the end always stays.
function capCheckpoints(cps,n){const l=cps.map(c=>({...c}));
 while(l.length>n){const own=l.filter(c=>!c.extra);let k=1;for(let j=2;j<own.length;j++)if(own[j].idx-own[j-1].idx<own[k].idx-own[k-1].idx)k=j;
  if(own.length<2)break;own[k].why=[...own[k-1].why,...own[k].why];l.splice(l.indexOf(own[k-1]),1);}
 return l;}
// Changes when the numbers behind the checkpoints change: then they have to be calibrated again
function progressionHash(){const at=[0,1,9,10,25,50,99],v=[[enemyHp,enemyDmg,goldFor,xpNeed,mNeed].map(f=>at.map(i=>f(i+1).toPrecision(6))),Object.entries(TRAIN).map(([k,t])=>[k,t.p,t.c0,t.g,t.max]),
  BOSS,WORLDS.map(w=>[w.name,w.places.length]),CHAPTERS_PER_WORLD,STAGES_PER_CHAPTER,STAGE_THREAT,Object.keys(PATHS).map(p=>[p,msFor(p)]),UNLOCKS,
  typeof ELITE==='object'?[ELITE,CHAMPION]:null,typeof SLOTS==='object'?SLOTS:null];
 let h=0x811c9dc5;for(const c of JSON.stringify(v))h=Math.imul(h^c.charCodeAt(0),0x01000193)>>>0;return h.toString(16).padStart(8,'0');}

// ================= ONE TEST FIGHT =================
// The hero a build of weapon w plays at a checkpoint: its weapon's own (cp.by, from that weapon's bots), else the pooled one
function heroAt(cp,w){const h=cp.by?.[w];return h?{...cp,...h,mastery:{...cp.mastery,...h.mastery}}:cp;}
// Puts the build at a checkpoint: a fresh save with the checkpoint's hero, the build's gear, training and the picks that are open there.
function setBuild(b,cp){const h=heroAt(cp,b.weapon);S=newState();S.sound=false;S.level=h.level;S.training=spendTraining(b.train,h.gold);S.autoSalvR=[true,true,true,false];S.inv=[];
 for(const g of b.gear){const it=withRandom(()=>0.5,()=>makeItem(g.kind,h.ilvl,MAIN_RAR));it.rar=g.rar;it.lines=g.lines.map(l=>({...l,tier:tierAt(h.ilvl)}));S.equip[it.slot]=it;}
 for(const p in b.picks){S.mastery[p].lvl=h.mastery[p];for(const ms in b.picks[p])if(+ms<=h.mastery[p])S.picks[p][ms]=b.picks[p][ms];}
 S.best=cp.idx-1;S.autoPush=true;R.swCd=0;R.skillCd=0;R.skills=[];Object.assign(R.hero,{attacks:0,hits:0,blocks:0,fortT:0,immune:0,atkCd:0,swing:0});R.newCh=0;R.fx=[];R.loot=[];R.dying=[];R.fails=0;R.dmgBy={};R.dmgBase=0;setIdx(cp.idx);}
// Plays it for some minutes of game time by the bot's rules (push, and farm 120 s after a defeat), without buying, equipping or picking anything.
// progress = stages gained: the furthest point reached, with the part of that stage that was done (threat meter, or the boss's HP).
// stageT = the average time from the start of a normal stage (not boss, not champion) to its clear (farmed ones too), for the sweep's chapter time. A build that cleared none
// gets the time a whole stage would take at its pace (run time ÷ the part of the stage it did), like the boss benchmark; null only if it did none.
function playBuild(b,cp,minutes){return withRandom(buildRnd(b.seed*31+cp.idx),()=>{setBuild(b,cp);
 const st=stats(),p=powerBuckets(),boss=chap(cp.idx)*STAGES_PER_CHAPTER+STAGES_PER_CHAPTER-1;let far=cp.idx,farm=0,now=0,t0=0;const took=[];
 const look=()=>{const i=stageIdx();far=Math.max(far,S.best+1);if(i>S.best){const e=R.enemies.find(e=>e.boss);far=Math.max(far,i+Math.min(0.99,isBoss()?(e?1-e.hp/e.max:0):R.threat/STAGE_THREAT));}};
 const rs=resetStage,cl=cleared;resetStage=()=>{t0=now;rs();};cleared=i=>{if((i+1)%STAGES_PER_CHAPTER&&!championStage(i))took.push(now-t0);cl(i);};
 try{for(let t=1;t<=minutes*1200;t++){now=t*0.05;update(0.05);if(t%20)continue;// 0.05 s steps; the rules run once a second
  look();S.gold=0;S.inv.length=0;R.fx.length=0;R.loot.length=0;R.dying.length=0;if(!S.autoPush&&++farm>=120){S.autoPush=true;farm=0;}}}
 finally{resetStage=rs;cleared=cl;}
 const cm=combatMult(),par=parRatio(st,boss,combatMult(true)),mult=p.buckets.map(x=>x.id==='mastery'?x.mult*cm:x.mult),power=mult.reduce((a,m)=>a*m,1);
 const hit=enemyDmg(boss)*BOSS.dmg/BOSS.atk*(1-st.block)*(1-st.armour),net=hit-st.hp*st.regen;
 return{id:b.id,progress:far-cp.idx,stageT:took.length?took.reduce((a,x)=>a+x,0)/took.length:far>cp.idx?now/(far-cp.idx):null,deaths:R.fails,power:par.power,off:par.off,def:par.def,ttk:enemyHp(boss)*BOSS.hp/dpsOf(st),ttd:net>0?st.hp/net:null,
  shares:Object.fromEntries(p.buckets.map((x,k)=>[x.id,power>1?Math.log(mult[k])/Math.log(power):0]))};});}
// Boss benchmark: the build against its checkpoint chapter's boss, alone (no adds), for at most BOSS_BENCH_S seconds. HP is refilled every tick,
// so this measures damage only (blocks still happen: Thorns and Bulwark count). Returns the kill time in seconds; a boss still alive at the end
// gives the time it would take at the same pace (from the HP removed).
function bossBench(b,cp){return withRandom(buildRnd(b.seed*37+cp.idx+1),()=>{setBuild(b,cp);const i=chap(cp.idx)*STAGES_PER_CHAPTER+STAGES_PER_CHAPTER-1,st=stats();
 S.autoPush=false;S.best=i;setIdx(i);let boss=null;
 for(let t=1;t<=BOSS_BENCH_S*20;t++){R.hero.hp=st.hp;R.spawnT=R.bossT=1e9;update(0.05);R.enemies=R.enemies.filter(e=>e.boss);
  boss=boss||R.enemies.find(e=>e.boss);if(boss?.dead)return t*0.05;}
 return BOSS_BENCH_S/Math.max(1e-6,boss?1-boss.hp/boss.max:0);});}
// Champion benchmark: the same for the champion of the checkpoint's chapter (stage 5), alone, without its timer, for at most BOSS_BENCH_S seconds.
// Over CHAMPION.time it would have won (a wall for the sweep).
function champBench(b,cp){return withRandom(buildRnd(b.seed*41+cp.idx+2),()=>{setBuild(b,cp);const i=chap(cp.idx)*STAGES_PER_CHAPTER+4,st=stats();
 S.autoPush=false;S.best=i;setIdx(i);R.champ={t:0,e:null};let c=null;// its own hold on the champion: a win clears R.champ and ends the stage
 for(let t=1;t<=BOSS_BENCH_S*20;t++){R.hero.hp=st.hp;R.spawnT=1e9;if(R.champ)R.champT=1e9;update(0.05);R.enemies=R.enemies.filter(e=>e.champ);
  c=c||R.champ?.e;if(c?.dead)return t*0.05;}
 return BOSS_BENCH_S/Math.max(1e-6,c?1-c.hp/c.max:0);});}
