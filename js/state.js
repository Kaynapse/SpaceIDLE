// The saved game state (S), new games, save migrations, and hero stats.
'use strict';

// ================= STATE =================
const uid=()=>Math.random().toString(36).slice(2,10);
// An item: {id, kind, slot, ilvl, rar, main, sub, lines, locked, fresh, forge}. forge = Forge level 0..5 (missing = 0). main = the slot's main stat, sub = its substat (see SLOTS),
// lines = its bonus lines [{key, roll, tier}] (values: lineVal in config.js). Tier comes from the item level (tierAt).
const rollMain=(sl,ilvl,rar)=>sl.base*(sl.mainScale==='flat'?1:itemGrowth(ilvl))*RAR[rar].m*(1-MAIN_ROLL+Math.random()*2*MAIN_ROLL);
const rollSub=(sl,kind,rar)=>sl.sub==='aspdType'?WEP[kind].aps:sl.subR[rar]*(1-MAIN_ROLL+Math.random()*2*MAIN_ROLL);
function makeItem(kind,ilvl,rar){const sl=SLOT[slotOf(kind)];
 return{id:uid(),kind,slot:sl.id,ilvl,rar,main:rollMain(sl,ilvl,rar),sub:rollSub(sl,kind,rar),lines:rollLines(kind,rar,rar+(WEP[kind]?.twoHand?1:0),tierAt(ilvl)),locked:rar===3};}// Epics drop locked
// Which kind drops: a slot by its drop weight, then one of its kinds (equal odds)
function rollKind(){let r=Math.random()*SLOTS.reduce((a,s)=>a+s.drop,0);const sl=SLOTS.find(s=>(r-=s.drop)<0)||SLOTS[SLOTS.length-1];return sl.kinds[Math.random()*sl.kinds.length|0];}
const plain=it=>(it.lines=[],it);// the starter greatsword is plain Common, without the two-hander's extra line
const emptySlots=()=>Object.fromEntries(SLOTS.map(s=>[s.id,null]));
const SAVE_V=26;// the save format; older saves are backed up (save.js) and migrated in withDefaults()
function newState(){return{v:SAVE_V,build:VERSION,sound:true,volume:VOLUME_DEFAULT,fx:true,seenNotes:PATCH_NOTES[0][0],gold:0,dust:0,level:1,xp:0,chapter:1,stage:1,best:-1,autoPush:true,autoSkill:true,training:{str:0,vit:0},buyMax:false,talents:{},respecs:0,codex:{},autoSalvR:[false,false,false,false],autoSalvL:0,bagSort:'best',bagSlot:'all',bagRar:[true,true,true,true],bagRows:0,test:false,
 runStats:{playT:0,bossT:{},deaths:{}},
 mastery:{greatsword:{lvl:0,xp:0},shield:{lvl:0,xp:0},blunt:{lvl:0,xp:0}},picks:{greatsword:{},shield:{},blunt:{}},
 dm:0,dmMeter:0,anom:{depth:1,scan:null,run:false,imp:{},slots:[null,null,null]},equip:{...emptySlots(),weapon:plain(makeItem('greatsword',0,0)),offhand:makeItem('shield',0,0)},inv:[makeItem('blunt',0,0)],lastSave:Date.now()};}
// The gear of a new game with average rolls: what "without gear" (Gear › Stats) and powerBuckets() compare against.
const starterEquip=(k='greatsword')=>({...emptySlots(),weapon:{kind:k,slot:'weapon',ilvl:0,rar:0,main:10,sub:WEP[k].aps,lines:[]},offhand:{kind:'shield',slot:'offhand',ilvl:0,rar:0,main:30,sub:0.10,lines:[]}});
// Saves before v18 kept line values ({key: value} in it.aff): old migrations roll them this way (gold, XP and drop lines are swapped out in v18)
const oldAff=(kind,rar,n=rar)=>Object.fromEntries(rollLines(kind,rar,n,1).map(l=>[l.key,lineVal({rar},l)]));
const oldAffRoll=(k,rar)=>lineVal({rar},{key:k,roll:Math.random(),tier:1});
let pickReset=false;// set by the v13 migration when it cleared picks: a toast says so once the game has loaded
let S=loadGame();
function withDefaults(x){const d=newState();for(const k in d)if(x[k]===undefined)x[k]=d[k];
 if((x.v||1)<2){// v0.3.1 rebalance: recompute every item on the new growth curve (keeps item level and rarity)
  const fix=it=>{const m=RAR[it.rar].m;it.val=(it.kind==='shield'?30:10)*itemGrowth(it.ilvl)*m;};
  fix(x.equip.weapon);fix(x.equip.shield);x.inv.forEach(fix);x.v=2;}
 if(x.v<3){x.v=3;}// v0.3.2 gave greatswords an HP stat, which v0.5.0 takes away again (see v16); new training stats start at 0 (below)
 if(x.v<4){// v0.3.4 rarity rework: existing items roll their affixes
  const fix=it=>{if(!it.aff)it.aff=oldAff(it.kind,it.rar);};fix(x.equip.weapon);fix(x.equip.shield);x.inv.forEach(fix);x.v=4;}
 if(x.v<5){// v0.3.8: extra stats re-rolled inside their item's rarity range (same stats, new values)
  const fix=it=>{for(const k in (it.aff||{}))if(AFF[k])it.aff[k]=oldAffRoll(k,it.rar);};fix(x.equip.weapon);fix(x.equip.shield);x.inv.forEach(fix);x.v=5;}
 if(x.v<6){// v0.4.6 item lock: Epics start locked, everything else unlocked
  const fix=it=>{it.locked=it.rar===3;};fix(x.equip.weapon);fix(x.equip.shield);x.inv.forEach(fix);x.v=6;}
 if(x.v<7){// v0.4.9 new-item ring: everything you already own counts as seen
  const fix=it=>{delete it.fresh;};fix(x.equip.weapon);fix(x.equip.shield);x.inv.forEach(fix);x.v=7;}
 if(x.v<8){x.v=8;}// v0.4.9.1 What's new: seenNotes is filled in above (the current build counts as read)
 if(x.v<9){x.v=9;}// v0.4.9.2 bag expansion: bagRows is filled in above (older saves start with 0 extra rows)
 if(x.v<10){x.v=10;}// v0.4.91 sound setting: filled in above (on; there is no sound yet)
 if(x.v<11){x.sound=true;x.v=11;}// v0.4.92 real sound: everyone starts with it on at the default volume (filled in above)
 if(x.v<12){x.v=12;}// v0.4.99 Screen effects setting: filled in above (on)
 if(x.v<13){// v0.4.997 mastery rebalance: picks that are gone (Swiftness, Heavy Edge, Knockback) or moved (Earthquake, now at Hammer 5) are
  // cleared, so that milestone opens for a new choice; the player is told once (see pickReset)
  for(const p in x.picks)for(const ms in x.picks[p])if(!MUT[p]?.[ms]?.some(o=>o[0]===x.picks[p][ms])){delete x.picks[p][ms];pickReset=true;}x.v=13;}
 if(x.v<14){x.v=14;}// v0.4.999 save backup: build (the game version that last saved it) is filled in above; saveGame() keeps it current
 if(x.v<15){x.test=false;x.v=15;}// v0.4.9991 test mode (Settings › Testing): off
 if(x.v<16){// v0.5.0 slots and item model: the shield slot becomes the offhand and 4 new slots open; items get slot, main and sub (from val and
  // block); two-handers lose their HP and roll one more bonus line from the weapon pool. Existing saves (not new games) get a Common item without
  // lines in each new slot at their best item level, which makes up for the two-hander HP, so nobody is weaker after the update.
  const fix=it=>{if(!it||it.slot)return;const sl=SLOT[slotOf(it.kind)];it.slot=sl.id;it.main=it.val;it.sub=it.kind==='shield'?it.block:WEP[it.kind].aps;it.aff=it.aff||{};
   if(WEP[it.kind]?.twoHand){const free=sl.pool.filter(k=>AFF[k]&&!(k in it.aff));if(free.length){const k=free[Math.random()*free.length|0];it.aff[k]=oldAffRoll(k,it.rar);}}
   delete it.val;delete it.block;delete it.hp;};
  const eq=x.equip;eq.offhand=eq.shield;delete eq.shield;fix(eq.weapon);fix(eq.offhand);x.inv.forEach(fix);
  for(const s of SLOTS)if(eq[s.id]===undefined){const it=makeItem(s.kinds[0],Math.max(0,x.best??0),0);delete it.lines;it.aff={};eq[s.id]=it;}
  x.v=16;}
 if(x.v<17){// v0.5.1 gear rework: auto-salvage becomes one switch per rarity plus an item level filter (the old "up to" level turns on the
  // rarities below it); bag sort and filters and run stats are filled in above (run stats start empty)
  const a=x.autoSalv||0;x.autoSalvR=RAR.map((r,i)=>i<a);delete x.autoSalv;x.v=17;}
 if(x.v<18){// v0.5.3 bonus lines and tiers: line values become {key, roll, tier}. Every line turns T1 with its roll worked back from the value,
  // so it shows the same number (old rolls can lie outside the new, narrower ranges). Gold, XP and drop lines are gone: each becomes a random
  // line from the slot's pool that the item doesn't have yet.
  const fix=it=>{if(!it||it.lines)return;const pool=SLOT[it.slot].pool,a=it.aff||{};it.lines=[];
   for(const k in a)if(AFF[k]){const [lo,hi]=AFF[k].r[Math.max(1,it.rar)-1];it.lines.push({key:k,roll:(a[k]-lo)/(hi-lo),tier:1});}
   for(const k in a)if(!AFF[k]){const free=pool.filter(p=>!it.lines.some(l=>l.key===p));if(free.length)it.lines.push({key:free[Math.random()*free.length|0],roll:Math.random(),tier:1});}
   delete it.aff;};
  Object.values(x.equip).forEach(fix);x.inv.forEach(fix);x.v=18;}
 if(x.v<19){x.v=19;}// v0.5.4 Forge: Stardust (dust) is filled in above (0); items without a Forge level count as +0
 if(x.v<20){// v0.5.7 hero rework: Haste, Precision and Ferocity leave Training (they are talents now) and their gold comes back. Strength and
  // Vitality take as many levels of the new curve as the gold spent on them buys; the rest comes back too. Talents start empty (filled in above).
  const T=x.training||{},spent=(k,l)=>{const [c,g]=OLD_TRAIN[k];return c*(g**l-1)/(g-1);};let back=0;
  for(const k in OLD_TRAIN){const l=T[k]||0;if(!TRAIN[k])delete T[k];if(!l)continue;let left=spent(k,l);
   if(TRAIN[k]){let n=0;while(trainCost(k,n)<=left){left-=trainCost(k,n);n++;}T[k]=n;}else delete T[k];back+=left;}
  x.gold=(x.gold||0)+back;x.training=T;x.v=20;}
 if(x.v<21){x.talents={};x.respecs=0;x.v=21;}
 if(x.v<22){x.codex={};for(const it of[...Object.values(x.equip||{}),...(x.inv||[])])if(it&&KIND_NAME[it.kind])codexAdd(it,x);x.v=22;}// v0.5.11 Collection: what you own fills it, ready to claim
 if(x.v<23){x.buyMax=false;x.v=23;}// v0.5.11.3 Training's ×1 / Max switch starts on ×1
 if(x.v<24){x.autoSkill=true;x.v=24;}// v0.5.17 skills: Auto starts on
 if(x.v<25){// v0.5.19 Dark Matter: the daily boss loot limit is gone; bosses already beaten pay what their first kill pays now
  const ch=Math.floor(((x.best??-1)+1)/STAGES_PER_CHAPTER);x.dm=ch*DARK_MATTER.boss+Math.floor(ch/CHAPTERS_PER_WORLD)*(DARK_MATTER.world-DARK_MATTER.boss);x.dmMeter=0;delete x.bossDay;x.v=25;}
 if(x.v<26){x.v=26;}// v0.5.20 anomalies: anom (Depth 1, no Imprints) is filled in above
 for(const k in d.training)if(x.training[k]===undefined)x.training[k]=0;
 return x;}
S=S?withDefaults(S):newState();
function adoptState(x){S=withDefaults(x);R.anom=null;R.hero.hp=stats().hp;resetStage();applyOffline((Date.now()-S.lastSave)/1000);dirty();pickResetToast();anomLostToast();}
function pickResetToast(){if(!pickReset)return;pickReset=false;toast('Mastery changed: choose your picks again at the highlighted milestones.');}

// Dark Matter: repeat boss kills and champions only pay in the chapter being pushed (the one after your best stage) or DARK_MATTER.back before it
const dmCounts=(ch=S.chapter)=>ch>=Math.floor((S.best+1)/STAGES_PER_CHAPTER)+1-DARK_MATTER.back;
// Inside an anomaly run (R.anom, anomaly.js) the fight is built from the run's own stage index and is never a boss stage
const stageIdx=()=>R.anom?R.anom.i:(S.chapter-1)*STAGES_PER_CHAPTER+(S.stage-1);
const isBoss=()=>!R.anom&&S.stage===STAGES_PER_CHAPTER;
// Imprints: how many of the skill's upgrade slots the equipped weapon's Mastery has opened, and whether an Imprint sits in one of them
const skillSlotsOpen=()=>SKILL_SLOTS.filter(m=>S.mastery[S.equip.weapon.kind].lvl>=m).length, imprintOn=id=>S.anom.slots.slice(0,skillSlotsOpen()).includes(id);
const picked=(p,id)=>Object.values(S.picks[p]).includes(id);
// Shield mutations are always active; weapon mutations only with that weapon equipped
const act=(p,id)=>picked(p,id)&&(p==='shield'?!twoHanded():S.equip.weapon.kind===p);
// stats(eq) can evaluate any equipment set, which the Gear tab uses to compare items fairly (DPS and toughness).
// off (see BUCKETS) leaves out whole power buckets: off.base = level 1 with starter gear, off.train = no training,
// off.gear = no bonus lines, off.mastery = no picks, off.talents = no talents.
const NO_TRAINING=Object.fromEntries(Object.keys(TRAIN).map(k=>[k,0]));
// Talents: what all ranks add up to for one fx key (see TALENTS), points earned and spent, and whether a rank can be bought now
const talent=k=>{let t=0;for(const x of TALENTS){const r=S.talents[x.id];if(r&&x.fx[k])t+=r*x.fx[k];}return t;};
const talentPts=(l=S.level)=>l<TALENT_PTS.first?0:1+Math.floor((l-TALENT_PTS.first)/TALENT_PTS.every);
const talentSpent=b=>TALENTS.reduce((a,x)=>a+(!b||x.b===b?S.talents[x.id]||0:0),0);
// Collection (CODEX): cards are 'kind:rarity' → {b: best tier found, c: tier claimed}
function codexAdd(it,s=S){const k=it.kind+':'+it.rar,t=tierAt(it.ilvl),c=s.codex[k];if(!c)s.codex[k]={b:t,c:0};else if(t>c.b)c.b=t;}
const codexLvl=()=>Object.values(S.codex).reduce((a,c)=>a+c.c,0), codexNew=()=>Object.values(S.codex).reduce((a,c)=>a+c.b-c.c,0);
const trophy=k=>RAR.every((_,r)=>S.codex[k+':'+r]?.c>0);
function codexClaim(){for(const c of Object.values(S.codex))c.c=c.b;}
const talentFree=()=>talentPts()-talentSpent();
const talentOpen=x=>talentSpent(x.b)>=TALENT_GATE[x.t]&&!(x.t===4&&TALENTS.some(y=>y.b===x.b&&y.t===4&&y.id!==x.id&&S.talents[y.id]));
const canRank=x=>talentFree()>0&&(S.talents[x.id]||0)<x.max&&talentOpen(x);
const respecCost=()=>S.respecs?Math.round(RESPEC.grunts*goldFor(Math.max(0,S.best))*(1+RESPEC.grow*(S.respecs-1))):0;
// Equipped items that count: all of them, except the offhand under a two-handed weapon. Main stats and substats add up per stat (Base bucket),
// bonus lines per line (Gear lines bucket). Block only counts with a shield, as all block does.
const worn=eq=>{const two=!!WEP[eq.weapon.kind].twoHand;return SLOTS.map(s=>eq[s.id]).filter(it=>it&&!(two&&it.slot==='offhand'));};
// An item's main stat with its Forge level
const mainOf=it=>it.main*(1+FORGE.step*(it.forge||0));
function stats(eq=S.equip,off={}){const base=off.base?starterEquip():eq,w=base.weapon,wd=WEP[w.kind],lvl=off.base?1:S.level,T=off.train?NO_TRAINING:S.training,two=!!wd.twoHand;
 const a=(p,id)=>!off.mastery&&picked(p,id)&&(p==='shield'?!two:w.kind===p),items=worn(base),shield=!two&&!!base.offhand,tl=k=>off.talents?0:talent(k);
 const A={};if(!off.gear)for(const it of items)for(const l of it.lines||[])A[l.key]=(A[l.key]||0)+lineVal(it,l);const f=k=>A[k]||0;
 const M=k=>items.reduce((t,it)=>t+(SLOT[it.slot].main===k?mainOf(it):0),0),U=k=>items.reduce((t,it)=>t+(SLOT[it.slot].sub===k?it.sub:0),0);
 const block=shield?Math.min(CAPS.block,U('block')+(a('shield','shBlock')?PICK.shBlock.block:0)+f('block')+tl('block')):0,armour=Math.min(CAPS.armour,U('armour')+f('armour')+tl('armour'));
 const cx=off.gear?1:1+CODEX.per*codexLvl();
 return{dmg:mainOf(w)*wd.mult*(1+0.05*(lvl-1))*trainMult('str',T.str)*cx*(1+f('dmg'))*(1+tl('jugg')*(block+armour)),
  aps:Math.min(wd.aps*(1+CAPS.aspd),wd.aps*(1+tl('aspd'))*(1+f('aspd'))),range:wd.range*(w.kind==='greatsword'&&!off.gear&&trophy('greatsword')?1+TROPHY.greatsword.range:1),two,
  hp:(100+M('hpFlat'))*(1+HERO_HP_PER_LVL*(lvl-1))*trainMult('vit',T.vit)*(a('shield','shHp')?1+PICK.shHp.hp:1)*(1+f('hp'))*(1+tl('hp'))*cx,
  block,armour,crit:Math.min(CAPS.crit,0.05+tl('crit')+U('crit')+f('crit')),critMult:2+tl('cdmg')+M('cdmg')+f('cdmg'),
  regen:0.02+U('regen')+f('regen')};}
const dpsOf=st=>st.dmg*st.aps*(1+st.crit*(st.critMult-1)), toughOf=st=>st.hp/((1-st.block)*(1-st.armour)), powerOf=st=>dpsOf(st)*Math.sqrt(toughOf(st));
// How much each power bucket multiplies the hero, switched on one at a time in BUCKETS order, starting from a new hero (anchor).
// The product of all mult is exactly power / anchor. Combat picks (Cleave, Bleed ...) aren't in here: see combatMult() in combat.js.
function powerBuckets(){const live=BUCKETS.filter(b=>!b.later),off=Object.fromEntries(live.map(b=>[b.id,true]));let p=stats(S.equip,off);
 const anchor=powerOf(p),buckets=live.map(({id})=>{off[id]=false;const q=stats(S.equip,off),o=dpsOf(q)/dpsOf(p),d=toughOf(q)/toughOf(p);p=q;return{id,off:o,def:d,mult:o*Math.sqrt(d)};});
 return{power:powerOf(p),anchor,buckets};}
// A hero (a stats() result) against the boss fight of stage index i: 1 = exactly what it is tuned for (PAR). boost = damage from combat picks
// (combatMult). regen = it heals more than the boss deals. Only the balance tools use this.
const parRatio=(st,i,boost=1)=>{const off=dpsOf(st)*boost/parOff(i),def=toughOf(st)/parDef(i);
 return{off,def,power:off*Math.sqrt(def),regen:st.hp*st.regen>=enemyDmg(i)*BOSS.dmg/BOSS.atk*(1-st.block)*(1-st.armour)};};
// An item against what's in its slot (or the empty slot): DPS and toughness ratios, score = the Power ratio, dPower = the Power change
function compare(it){const s0=stats(),s1=stats({...S.equip,[it.slot]:it});
 const d=dpsOf(s1)/dpsOf(s0),t=toughOf(s1)/toughOf(s0);return{d,t,score:d*Math.sqrt(t),dPower:powerOf(s1)-powerOf(s0)};}
// Puts a bag item on; what was in its slot goes into the bag in its place. Swapping never heals.
function wear(it){const i=S.inv.indexOf(it);if(i<0)return;delete it.fresh;const old=S.equip[it.slot];if(old)S.inv[i]=old;else S.inv.splice(i,1);S.equip[it.slot]=it;
 R.hero.hp=Math.min(R.hero.hp,stats().hp);R.hero.target=null;}
// Equip best: slot by slot, the bag item with the highest Power gain (above UPGRADE_MIN), never another weapon type (your mastery path),
// and nothing in the offhand while a two-hander is held. Returns how many items went on and the Power gained.
function equipBest(){const p0=powerOf(stats());let n=0;
 for(const s of SLOTS){if(s.id==='offhand'&&twoHanded())continue;let best=null,top=UPGRADE_MIN;
  for(const it of S.inv)if(it.slot===s.id&&(s.id!=='weapon'||it.kind===S.equip.weapon.kind)){const sc=compare(it).score;if(sc>top){top=sc;best=it;}}
  if(best){wear(best);n++;}}
 return{n,gain:powerOf(stats())-p0};}
