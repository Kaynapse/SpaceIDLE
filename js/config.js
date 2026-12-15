// Tuning numbers and content data: formulas, rarities, weapons, training, extra stats, mutations. Change balance here.
'use strict';

// ================= CONFIG (all tuning numbers live here) =================
// The arena is a world of ARENA_W x ARENA_H units (about square since v0.5.15), scaled to fill the screen's arena box (letterboxed).
// The service worker (sw.js) reads this file too, so nothing here may touch the page while loading. Bump VERSION in every patch:
// the worker only offers players an update when it changes.
const GAME_NAME='Space IDLE', VERSION='0.5.26.1';
// SAVE_KEY keeps the game's old name on purpose: changing it would lose every player's progress.
const SAVE_KEY='idleRpg_v0', ARENA_W=240, ARENA_H=230, HERO_R=11;
// Floating damage numbers: at most FX_TEXT_MAX on screen (oldest goes first), each lasts FX_TEXT_LIFE seconds.
const FX_TEXT_MAX=6, FX_TEXT_LIFE=0.6, HERO_TXT_Y=27;// HERO_TXT_Y: how far above the hero his own numbers start (over his head)
// Damage-number colours (Rajdhani, dark stroke): hit, crit, damage taken, heal, block/immune.
const FX_COL={hit:'#ffffff',crit:'#ffd257',taken:'#ff4d5e',heal:'#5be37a',guard:'#6fe6ff',bleed:'#b3263a'};
// Bleed ticks: once a second each bleeding enemy shows that second's bleed damage (all stacks) as a small dark-red number (px, like hits' 11)
const BLEED_TICK={every:1,px:9};
// Loot orbs (visual only). A drop's orb flies from the kill spot to the hero in fly s (eased, arcing arc units up); a kept Rare/Epic orb first
// glows at the kill spot for hold s. Epic also flashes the arena (flash s, flashA opacity). At most max in flight;
// extras skip to the burst. A boss's second drop starts stagger s later, offset units to the side. Salvaged drops fly as a salvC orb and end as gold text.
// Dark Matter (the anomaly entry resource): first kill of a boss, of a World boss; repeat kills fill a meter (meter kills = 1), a champion's drop chance.
// Repeat kills and champions only count in the chapter you are pushing or up to `back` chapters before it. Nothing comes in offline.
const DARK_MATTER={boss:1,world:3,meter:5,champ:0.05,back:1,col:'#9a5bff'};
// Anomalies (v0.5.20): a run costs 1 Dark Matter. waves of one stage's threat each, then a champion. stars: clear within stars[0] s for 2, stars[1] s
// for 3; limit s = the run is lost. cards in a scan. Depth 1 fights at your best stage, each Depth one stage further.
// twists: well (pull px/s on enemies within r of the arena's centre), meteor (every s one lands after warn s within spread px of the hero, radius r:
// hero takes `hero` enemy hits, enemies lose `foe` of their HP, bosses, elites and champions `big`). imp = the Imprint its first 2-star clear gives.
// imprints: what each adds to the Greatsword's skill (slash) and the Hammer's (hammer).
// Polish (v0.5.21): fade s = the tint coming and going; starGap s between the result's stars; count s = its time counting up; warnS = the clock turns
// amber this long before a star's time runs out; waveR = the ring at a new wave; dust = specks spiralling into a well (crater: half), one turn in dustS s;
// scorch s = how long a meteor's mark stays; bars = damage sources on the result, grouped by src (name: hit() sources).
const ANOMALY={waves:3,stars:[150,105],limit:240,cards:3,banner:1.6,tint:'#1a0b33',tintA:0.3,dark:'#05020c',shadow:'#0008',
 fade:0.5,starGap:0.25,count:0.6,warnS:10,waveR:70,dust:12,dustS:2.2,scorch:2,bars:4,
 src:{Attacks:['main'],Skill:['skill'],Imprints:['imprint'],Mastery:['cleave','whirl','quake','shockwave','bulwark','thorns','bleed'],Talents:['combo','arc','overcharge','aftershock','echo'],Twist:['twist']},
 twists:{well:{n:'Gravity Well',d:'Enemies are pulled together',imp:'drag',r:130,pull:45,col:'#9a5bff'},
  meteor:{n:'Meteor Shower',d:'Meteors hit everyone',imp:'impact',every:4,warn:1.5,r:40,spread:60,hero:2,foe:0.2,big:0.05,streak:0.3,col:'#f0c46a',rock:'#ffe2b0'},
  // flare (v0.5.22): every s one hits after warn s; everything burns for dur s: enemies lose foe of their HP over it (bosses, elites, champions big),
  // the hero `hero` of max HP (a burn never kills him), and his skill recharges cd times as fast. glowA = the warning glow pouring down from the sky,
  // tintA = the arena's tint while things burn, flashA / flashS = the flash when it hits.
  flare:{n:'Solar Flare',d:'Flares burn everyone',imp:'ignite',every:10,warn:1.5,dur:3,foe:0.15,big:0.04,hero:0.06,cd:2,tintA:0.16,glowA:0.5,flashA:0.3,flashS:0.3,col:'#ff8a5c'},
  // eclipse: after every s of light, dur s of dark (it closes in over the last warn s): enemies move spd times as fast; when the light returns they are
  // stunned for stun s (bosses, elites, champions big). light = radius lit around the hero (px), darkA = how dark the rest is, out = s the dark takes to lift.
  eclipse:{n:'Eclipse',d:'Enemies rush in the dark',imp:'dazzle',every:12,warn:1.5,dur:4,spd:1.5,stun:1.5,big:0.5,light:90,darkA:0.85,out:0.3,ringR:170,col:'#8fc2ff'}},
 imprints:{drag:{n:'Drag',slash:{d:'Flying Slash carries enemies along with it.',px:60},hammer:{d:'The crater pulls enemies in for 2 s.',r:90,dur:2,pull:60},r2:{d:'Enemies are stunned for 0.5 s when the pull ends.',stun:0.5},r3:{d:'Enemies take 100% damage when the pull ends.',mult:1}},
  impact:{n:'Impact',slash:{d:'A meteor falls where the slash ends: 200% damage.',mult:2,r:40,fall:0.35},hammer:{d:'Two aftershock meteors fall near the crater: 150% each.',mult:1.5,r:40,n:2,gap:0.4,off:45},r2:{d:'One more meteor falls.',gap:0.4,off:45},r3:{d:'Meteor craters slow enemies by 40% for 3 s.',slow:0.4,dur:3}},
  ignite:{n:'Ignite',slash:{d:'Flying Slash sets enemies on fire: 100% damage over 3 s.',mult:1,dur:3},hammer:{d:'The crater burns for 3 s: 50% damage a second.',mult:0.5,dur:3},r2:{d:'When a burning enemy dies, the fire jumps to enemies nearby.',r:50},r3:{d:'A burning enemy that dies explodes: 150% damage nearby.',mult:1.5}},
  dazzle:{n:'Dazzle',slash:{d:'Flying Slash stuns the enemies it hits for 0.8 s.',stun:0.8},hammer:{d:'The crater flashes and stuns for 1.2 s.',stun:1.2},r2:{d:'The stun jumps to one more enemy nearby.',r:60},r3:{d:'Your hits on dazzled enemies always crit.'}}},
 rank2:10,rank3:25,// ranks II (v0.5.23) and III (v0.5.24): a 2-star clear at this Depth or deeper raises an owned Imprint by one rank, which adds its r2 / r3 effect to both skills
 // boss (v0.5.25): from Depth `depth` the final wave is a boss you have beaten (BOSS's HP, damage, speed and size at the run's stage, BOSS_TIME_S before it rages)
 // with one boss twist. split: at `at` of its HP it becomes two, each with half of what is left (size × its radius, art × its sprite, off px apart).
 // grows: every s it hits dmg harder and gets size bigger, up to max times.
 boss:{depth:5,twists:{split:{n:'Split',at:0.5,size:0.7,art:0.5,off:26},grows:{n:'Grows',every:10,max:5,dmg:0.2,size:0.1},
  // binary (v0.5.26): two bosses, each with hp of a boss's HP, off px apart; when one falls the other hits dmg harder and moves spd faster.
  // shield: every s it raises a shield for dur s; all damage but the skill's, Imprints' and the twist's is cut by `cut`; a skill hit breaks it and stuns the boss for stun s.
  binary:{n:'Binary',hp:0.6,dmg:0.3,spd:0.3,off:40,col:'#ff4d5e'},shield:{n:'Shield',every:12,dur:6,cut:0.8,stun:1,col:'#6fe6ff',pass:['skill','imprint','twist']}}},
 burnTick:0.5,flames:4,flameS:0.5,hot:'#ffd9a0'};// burn damage shows as one small number every burnTick s; flames rise from a burning unit, each over flameS s (hot = their tips)
const LOOT_FX={max:8,fly:0.45,hold:0.5,flash:0.15,flashA:0.25,arc:18,orbR:3.5,stagger:0.12,offset:10,burstR:16,salvC:'#8a8f99',goldC:'#ffd257'};
// Big-number suffixes, one per ×1000 (K = 10^3 … Vg = 10^63); past the last one numbers show as 1.23e66
const NUM_SUFFIX=['K','M','B','T','Qa','Qi','Sx','Sp','Oc','No','Dc','Ud','Dd','Td','Qad','Qid','Sxd','Spd','Ocd','Nod','Vg'];
const STAGES_PER_CHAPTER=10;
// Stage progress = threat destroyed. Each enemy's threat = its HP compared with a grunt of the same stage (ENEMY_ROLES[role].hp),
// so area and single-target builds are fair by design. The meter fills from 0 to STAGE_THREAT.
const STAGE_THREAT=30;
// Elites: any normal role can spawn as an elite (Elite pack event). Threat, HP and rewards scale together, so income per second stays the same.
// They count as bosses for Giant Slayer, Executioner and the kill-based picks; stuns on them last stunMul as long.
const ELITE={hp:6,hpLate:10,lateFrom:70,// HP and threat ×6, ×10 from stage index 70 (chapter 8)
 dmg:1.5,size:1.4,spd:0.9,// damage ×1.5, sprite and hit radius ×1.4, speed ×0.9
 rarityRolls:2,stunMul:0.5,// an elite's drop rolls rarity twice and keeps the better one
 aura:{normal:'#ffc04d',glow:'#4de8ff',void:'#ff5cd6'}};// glow under it, by enemy palette (ENEMY_PALETTE_ACTS)
const eliteMult=i=>i>=ELITE.lateFrom?ELITE.hpLate:ELITE.hp;
const threatOf=e=>ENEMY_ROLES[e.role].hp*(e.elite?eliteMult(stageIdx()):1);// grunt 1, rusher 0.75, brute 3, swarmer 0.4 (elites ×6, ×10 late)
// Champion: guards stage 5 of every chapter (stage index % 10 === 4). It walks in once the meter is full; beat it within time s or the stage
// starts over (a death falls back as usual). hp/dmg/gold/xp in grunts of that stage; atk = seconds between hits, spd px/s, size × the sprite.
const CHAMPION={hp:12,dmg:1.2,atk:1.6,spd:24,size:1.3,time:20,gold:12,xp:12,sprite:'brute',banner:1.2};// banner = seconds before it walks in
const championStage=i=>i%STAGES_PER_CHAPTER===4;
// Bag: starts at base slots; buy one grid row (+row slots) at a time, up to maxRows. Next row costs c0 * g^(rows bought).
const HOME_ROWS=4;// Home: at most this many "do this now" rows under the arena
const BRK_NEAR=2;// Home › Training shows the next Breakthrough only this many levels (or fewer) before it
const BAG={base:30,row:6,maxRows:10,c0:2000,g:4};
const invCap=()=>BAG.base+BAG.row*S.bagRows, bagCost=()=>BAG.c0*BAG.g**S.bagRows;
const OFFLINE_CAP_S=24*3600, OFFLINE_EFF=0.65, OFFLINE_MAX_TPS=0.15;// TPS: threat (grunts' worth of enemies) per second
const BOSS_TIME_S=60;// after this many seconds of game time the boss enrages (ENRAGE)
// Enrage: a boss or champion that outlasts its timer fights on with ×(1 + step × n) damage, n = 1 at once, +1 every `every` seconds
const ENRAGE={every:5,step:0.5};
const DROP_CHANCE=0.03, CLEAVE_R=50, MILESTONES=[5,15,30];
// Two-handed weapons have no Shield tree, so their path gets twice the milestones (6 picks, like weapon + shield).
const msFor=p=>p==='greatsword'?[5,10,15,20,25,30]:MILESTONES;
// c = rarity colour (tile edge and tint, icon, loot orb, reward edge); t = lighter readable version for item names
const RAR=[{n:'Common',c:'#a8a196',t:'#cfc9bf',m:1,w:70},{n:'Uncommon',c:'#4fb86c',t:'#8fdca2',m:1.3,w:22},{n:'Rare',c:'#3d8fe0',t:'#8fc0f2',m:1.7,w:7},{n:'Epic',c:'#9a63ea',t:'#c7a6f7',m:1.9,w:1}];
// Skills (v0.5.17): one per weapon type, on a timer (cd, seconds); with Auto on (S.autoSkill) it fires as soon as it is ready and
// an enemy is there. Flying Slash: a crescent flies from Leo toward his target at speed (world px/s) up to range, hitting each enemy
// within w (+ its radius) of it once for mult × damage. Falling Hammer: a giant hammer lands after fall seconds on the enemy with the
// most others within r, hitting all of them for mult × damage. Starting numbers: the big balance pass sets them.
// d = what it does (Hero › Skills). SKILL_SLOTS: the weapon Mastery levels that open its skill's upgrade slots (Imprints fill them later).
const SKILLS={greatsword:{id:'slash',n:'Flying Slash',cd:8,mult:4,speed:230,w:12,range:230,d:'A crescent of energy flies through a line of enemies, hitting each one once.'},
 blunt:{id:'hammer',n:'Falling Hammer',cd:10,mult:6,r:50,fall:0.45,d:'A giant hammer drops on the biggest group and hits everything where it lands.'}};
const SKILL_SLOTS=[10,20,30];
const SKILL_HOLD=0.4;// seconds: holding the skill button this long shows its tip instead of casting
const WEP={greatsword:{n:'Greatsword',aps:1.2,mult:1.25,range:30,twoHand:true},blunt:{n:'Hammer',aps:0.8,mult:1.6,range:26}};
const twoHanded=()=>!!WEP[S.equip.weapon.kind].twoHand;
// Bonus lines: each rarity adds one random line (Common none, Epic three); two-handed weapons roll one more. An item stores each line as
// {key, roll, tier}: its value = (min + roll × (max − min)) × tierMult(tier), worked out when needed (Upgrade, v0.5.4, multiplies main stats only).
// mid = [Uncommon, Rare] middle value at T1; each range is mid ± LINE_SPREAD; Epic = Rare × EPIC_LINE (Epic substats too, see SLOTS).
const LINE_SPREAD=0.05, EPIC_LINE=1.1;
const AFF_MID={dmg:['damage',.06,.09],aspd:['attack speed',.04,.06],crit:['crit chance',.02,.03],cdmg:['crit damage',.15,.225],
 hp:['max HP',.05,.075],block:['block chance',.02,.03],armour:['armour',.03,.045],regen:['HP regen/s',.0045,.0075]};
const lineRange=m=>[m*(1-LINE_SPREAD),m*(1+LINE_SPREAD)];
const AFF=Object.fromEntries(Object.entries(AFF_MID).map(([k,[n,u,r]])=>[k,{n,r:[lineRange(u),lineRange(r),lineRange(r).map(v=>v*EPIC_LINE)]}]));
// Tier = the world an item dropped in (its item level): T1 on Earth, T2 on Mars ..., at most TIER.max. Line values grow linearly from ×1 (T1) to ×TIER.top.
// A line rolled at STAR_ROLL or more shows a gold ★ (any tier).
const TIER={max:10,top:1.35}, STAR_ROLL=0.9;
const tierAt=ilvl=>Math.min(TIER.max,Math.floor(Math.max(0,ilvl)/(CHAPTERS_PER_WORLD*STAGES_PER_CHAPTER))+1);
const tierMult=t=>1+(TIER.top-1)*(t-1)/(TIER.max-1);
const lineVal=(it,l)=>{const [lo,hi]=AFF[l.key].r[Math.max(1,it.rar)-1];return (lo+l.roll*(hi-lo))*tierMult(l.tier);};
// Main stats and substats roll within ± MAIN_ROLL of their value
const MAIN_ROLL=0.03;
// Item slots: the item kinds that fit, the main stat (grows with item level, except mainScale:'flat') and its base at item level 0 and rarity ×1,
// the substat by rarity (subR, Epic = Rare × EPIC_LINE; aspdType = the weapon type's attack speed, no roll), the bonus-line pool and the drop weight (kinds in a slot share it).
// Main stats: dmg = weapon damage, hpFlat = max HP added to the hero's 100, cdmg = crit damage. Substats: block, armour, crit, regen.
const SLOTS=[
 {id:'weapon', n:'Weapon', kinds:['greatsword','blunt'],main:'dmg',   base:10,  sub:'aspdType',                          pool:['dmg','aspd','crit','cdmg'],          drop:25},
 {id:'offhand',n:'Offhand',kinds:['shield'],            main:'hpFlat',base:30,  sub:'block', subR:[0.10,0.12,0.14,0.154],  pool:['hp','armour','block','regen'],drop:15},
 {id:'armour', n:'Armour', kinds:['armour'],            main:'hpFlat',base:30,  sub:'armour',subR:[0.03,0.04,0.05,0.055],  pool:['hp','armour','regen'],               drop:15},
 {id:'helmet', n:'Helmet', kinds:['helmet'],            main:'hpFlat',base:15,  sub:'crit',  subR:[0.02,0.025,0.03,0.033], pool:['crit','cdmg','armour'],       drop:15},
 {id:'boots',  n:'Boots',  kinds:['boots'],             main:'hpFlat',base:15,  sub:'regen', subR:[0.003,0.004,0.005,0.0055],pool:['aspd','hp','armour','regen'],drop:15},
 {id:'ring',   n:'Ring',   kinds:['ring'],              main:'cdmg',  base:0.10,sub:'crit',  subR:[0.015,0.02,0.025,0.0275],pool:['dmg','aspd','crit','cdmg'],  drop:15,mainScale:'flat'}];
const SLOT=Object.fromEntries(SLOTS.map(s=>[s.id,s])),slotOf=kind=>WEP[kind]?'weapon':SLOTS.find(s=>s.kinds.includes(kind)).id;// any weapon type goes in the weapon slot
// A bag item counts as an upgrade (▲) when it would raise Power by more than this (0.005 = 0.5%)
const UPGRADE_MIN=1.005;
// n random lines from the item's slot pool, each with a fresh roll, at the given tier
function rollLines(kind,rar,n,tier){const pool=[...SLOT[slotOf(kind)].pool],a=[];
 for(let k=0;k<n&&pool.length;k++)a.push({key:pool.splice(Math.random()*pool.length|0,1)[0],roll:Math.random(),tier});
 return a;}
// An item's lines as {key: value}
const lineVals=it=>Object.fromEntries((it.lines||[]).map(l=>[l.key,lineVal(it,l)]));
const KIND_NAME={greatsword:'Greatsword',blunt:'Hammer',shield:'Shield',armour:'Armour',helmet:'Helmet',boots:'Boots',ring:'Ring'};
// src = where mastery XP comes from (Mastery tab header)
const PATHS={greatsword:{n:'Greatsword',src:'From greatsword damage'},shield:{n:'Shield',src:'From blocked damage (one-handed weapons only)'},blunt:{n:'Blunt',src:'From hammer damage'}};// nebula colours: --neb-<path>-a/-b, line colour --mp-<path> (style.css)
// What every mastery pick does: all its numbers (fractions: 0.3 = 30%). The pick texts below are built from them.
// Kill-based picks (Momentum, Bloodthirst, Blood Frenzy) also count boss hits: every BOSS_HIT_KILL_S seconds of hitting a boss counts as one kill.
const PICK={cleave:{pct:.15},focus:{after:.5,dmg:.8},momentum:{aspd:.03,dur:4,max:5},giant:{boss:.4,high:.7,at:.5},lifeKill:{heal:.03},bleed:{pct:1,dur:3,max:3},
 ironwill:{cut:.2,near:3},secondwind:{below:.3,heal:.2,cd:30},frenzy:{dmg:.04,max:.5},guardbreak:{every:5,mult:4,stun:.3},whirl:{every:10,pct:1.5,r:90},exec:{below:.25,boss:.5,dmg:1.5},
 quake:{pct:.4,r:60},sunder:{dmg:.35,dur:3},stun:{chance:.2,dur:1},punish:{every:4,stun:.5,dmg:.6},shockwave:{every:4,pct:.75},crusher:{every:4,mult:4},
 shBlock:{block:.1},shHp:{hp:.25},bash:{stun:1.5,dmg:.2},thorns:{pct:.4},bulwark:{every:5,pct:1,r:90},fortress:{every:10,dur:2}};
const BOSS_HIT_KILL_S=1.5;
const pctTxt=v=>Math.round(v*100)+'%',TIMES=m=>({2:'double',3:'triple',4:'quadruple'})[m]||`×${m}`,ORDINAL=n=>n+(n===2?'nd':n===3?'rd':'th');
// Mutations per path and milestone: [id, name, description, icon]. Weapon milestones list their Horde pick (clearing packs) first and their
// Hunter pick (bosses, single target) second; both Shield picks are defensive. The Mastery tree shows the first on the left.
// icon = the inside of a 24×24 filled SVG: shapes use
// fill="currentColor" (the node's state colour) and get the dark outline from the outer <svg>; a thick line is drawn twice
// (dark and wide, then coloured and narrow) so it gets the same outline.
const KILL_OR_BOSS=`Each kill (or ${BOSS_HIT_KILL_S}s of hitting a boss)`;
const MUT={
 greatsword:{5:[['cleave','Cleave',`Hits also strike enemies near the target for ${pctTxt(PICK.cleave.pct)}.`,'<path d="M2.5 18c2.5-8.5 9.5-13 17-11.5-6.5 1.5-11 5.5-13 12.5z" fill="currentColor"/><path d="M15.5 3.5l6 3-4.5 5z" fill="currentColor"/>'],
   ['focus','Focus',`+${pctTxt(PICK.focus.dmg)} damage once you have hit the same target for ${PICK.focus.after}s.`,'<circle cx="12" cy="12" r="8.5" fill="none" stroke-width="5"/><circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" stroke-width="2.4"/><circle cx="12" cy="12" r="3" fill="currentColor"/><path d="M12 1.5v5M12 17.5v5M1.5 12h5M17.5 12h5" fill="none" stroke-width="4.6"/><path d="M12 1.5v5M12 17.5v5M1.5 12h5M17.5 12h5" fill="none" stroke="currentColor" stroke-width="2.2"/>']],
  10:[['momentum','Momentum',`${KILL_OR_BOSS}: +${pctTxt(PICK.momentum.aspd)} attack speed for ${PICK.momentum.dur}s, stacks ${PICK.momentum.max} times.`,'<path d="M19 12a7 7 0 1 1-2.6-5.4" fill="none" stroke-width="5.4"/><path d="M19 12a7 7 0 1 1-2.6-5.4" fill="none" stroke="currentColor" stroke-width="2.6"/><path d="M21 3v7.2h-7.2z" fill="currentColor"/>'],
   ['giant','Giant Slayer',`+${pctTxt(PICK.giant.boss)} damage to bosses, +${pctTxt(PICK.giant.high)} while they are above ${pctTxt(PICK.giant.at)} HP.`,'<path d="M12 2.5c4.7 0 8 3.2 8 7.6 0 2.6-1.2 4.4-3 5.4v3.5h-10v-3.5c-1.8-1-3-2.8-3-5.4 0-4.4 3.3-7.6 8-7.6z" fill="currentColor"/><circle cx="9" cy="10.5" r="1.8" fill="#14101e"/><circle cx="15" cy="10.5" r="1.8" fill="#14101e"/><path d="M10 19v3M14 19v3" fill="none"/><path d="M3 22.5L21.5 4" fill="none" stroke-width="4.6"/><path d="M3 22.5L21.5 4" fill="none" stroke="currentColor" stroke-width="2"/>']],
  15:[['lifeKill','Bloodthirst',`${KILL_OR_BOSS} heals ${pctTxt(PICK.lifeKill.heal)} max HP.`,'<path d="M12 21s-8.2-5-8.2-11A4.5 4.5 0 0 1 12 7.2 4.5 4.5 0 0 1 20.2 10c0 6-8.2 11-8.2 11z" fill="currentColor"/><path d="M12 10.5v6M9 13.5h6" fill="none"/>'],
   ['bleed','Bleed',`Crits make the enemy bleed for ${pctTxt(PICK.bleed.pct)} of the hit over ${PICK.bleed.dur}s, stacking up to ${PICK.bleed.max} times.`,'<path d="M12 2.5c3.5 5 6.5 8.3 6.5 12a6.5 6.5 0 0 1-13 0c0-3.7 3-7 6.5-12z" fill="currentColor"/><path d="M9 14.5a3 3 0 0 0 2.5 3" fill="none"/>']],
  20:[['ironwill','Iron Will',`Take ${pctTxt(PICK.ironwill.cut)} less damage while ${PICK.ironwill.near}+ enemies are in reach.`,'<path d="M12 2.5l8.5 3.2v6.1c0 5.3-3.7 8.5-8.5 9.7-4.8-1.2-8.5-4.4-8.5-9.7V5.7z" fill="currentColor"/><path d="M8.5 10l3.5 3.5 3.5-3.5" fill="none"/>'],
   ['secondwind','Second Wind',`Dropping below ${pctTxt(PICK.secondwind.below)} HP heals ${pctTxt(PICK.secondwind.heal)} max HP (every ${PICK.secondwind.cd}s).`,'<path d="M3 9h11a3 3 0 1 0-3-3M3 15h15a3 3 0 1 1-3 3" fill="none" stroke-width="5"/><path d="M3 9h11a3 3 0 1 0-3-3M3 15h15a3 3 0 1 1-3 3" fill="none" stroke="currentColor" stroke-width="2.4"/>']],
  25:[['frenzy','Blood Frenzy',`${KILL_OR_BOSS}: +${pctTxt(PICK.frenzy.dmg)} damage until the stage ends, up to +${pctTxt(PICK.frenzy.max)}.`,'<path d="M12 22.5c4.3 0 7.5-3.2 7.5-7.5 0-5.3-4.3-6.4-4.3-11.8-3.2 2.1-4.3 5.3-4.3 7.5-1-1-2.1-2.1-2.1-4.3-2.1 2.1-4.3 5.3-4.3 8.6 0 4.3 3.2 7.5 7.5 7.5z" fill="currentColor"/>'],
   ['guardbreak','Guardbreaker',`Every ${ORDINAL(PICK.guardbreak.every)} attack deals ${TIMES(PICK.guardbreak.mult)} damage and stuns ${PICK.guardbreak.stun}s.`,'<path d="M12 2.5l8.5 3.2v6.1c0 5.3-3.7 8.5-8.5 9.7-4.8-1.2-8.5-4.4-8.5-9.7V5.7z" fill="currentColor"/><path d="M13.5 5l-3 6.5h4l-3 7" fill="none"/>']],
  30:[['whirl','Whirlwind',`Every ${ORDINAL(PICK.whirl.every)} attack hits all nearby enemies for ${pctTxt(PICK.whirl.pct)}.`,'<path d="M2.5 3.5h19l-3 4.5h-13z" fill="currentColor"/><path d="M6.5 9.5h12l-2.5 4h-7.5z" fill="currentColor"/><path d="M9.5 15h7l-2 3.5h-3.5z" fill="currentColor"/><path d="M11.5 20h3l-1 2.3h-1.4z" fill="currentColor"/>'],
   ['exec','Executioner',`Hits kill normal enemies under ${pctTxt(PICK.exec.below)} HP; bosses and elites under ${pctTxt(PICK.exec.boss)} HP take +${pctTxt(PICK.exec.dmg)}.`,'<rect x="10" y="2.5" width="3.2" height="19.5" rx="1" fill="currentColor"/><path d="M13.2 3.5c4.3.3 7.3 3 7.3 6.8s-3 6.5-7.3 6.8z" fill="currentColor"/>']]},
 shield:{5:[['shBlock','Guard',`+${pctTxt(PICK.shBlock.block)} block chance.`,'<path d="M12 2.5l8.5 3.2v6.1c0 5.3-3.7 8.5-8.5 9.7-4.8-1.2-8.5-4.4-8.5-9.7V5.7z" fill="currentColor"/><path d="M8.5 12l2.5 2.5 4.5-5" fill="none"/>'],
   ['shHp','Stalwart',`+${pctTxt(PICK.shHp.hp)} max HP.`,'<path d="M12 21s-8.2-5-8.2-11A4.5 4.5 0 0 1 12 7.2 4.5 4.5 0 0 1 20.2 10c0 6-8.2 11-8.2 11z" fill="currentColor"/><path d="M12 10v7M8.5 13.5h7" fill="none" stroke-width="2.2"/>']],
  15:[['bash','Shield Bash',`Blocking stuns the attacker for ${PICK.bash.stun}s; it takes +${pctTxt(PICK.bash.dmg)} damage while stunned.`,'<path d="M9.5 3.5l6.5 2.4v5.2c0 4.2-2.9 6.7-6.5 7.7-3.6-1-6.5-3.5-6.5-7.7V5.9z" fill="currentColor"/><path d="M19 7l3-1.5M19.5 11.5H23M19 16l3 1.5" fill="none" stroke-width="4.6"/><path d="M19 7l3-1.5M19.5 11.5H23M19 16l3 1.5" fill="none" stroke="currentColor" stroke-width="2"/>'],
   ['thorns','Thorns',`Blocking hits the attacker for ${pctTxt(PICK.thorns.pct)} of your damage.`,'<path d="M12 2L14.1 6.8L19.1 4.9L17.2 9.9L22 12L17.2 14.1L19.1 19.1L14.1 17.2L12 22L9.9 17.2L4.9 19.1L6.8 14.1L2 12L6.8 9.9L4.9 4.9L9.9 6.8z" fill="currentColor"/><circle cx="12" cy="12" r="2.4" fill="none"/>']],
  30:[['bulwark','Bulwark',`Every ${ORDINAL(PICK.bulwark.every)} block releases a ${pctTxt(PICK.bulwark.pct)} shockwave.`,'<path d="M3 21.5V6h3.5v2.5H10V6h4v2.5h3.5V6H21v15.5z" fill="currentColor"/><path d="M3 12.5h18M3 17h18M8 12.5V17M16 12.5V17M12 17v4.5" fill="none"/>'],
   ['fortress','Fortress',`Immune to damage for ${PICK.fortress.dur}s every ${PICK.fortress.every}s.`,'<path d="M3.5 21.5V8h3.5v3h3V8h4v3h3V8h3.5v13.5z" fill="currentColor"/><path d="M10 21.5v-4a2 2 0 0 1 4 0v4z" fill="#14101e"/>']]},
 blunt:{5:[['quake','Earthquake',`Kills send out a ${pctTxt(PICK.quake.pct)} shockwave.`,'<path d="M2 14.5l5-2 3 2 4-3 4 2 4-1v9H2z" fill="currentColor"/><path d="M11 15l1.5 2.8-1 3.7" fill="none"/><path d="M6 9l1-3.5M12 8V3.5M18 9l-1-3.5" fill="none" stroke-width="4.6"/><path d="M6 9l1-3.5M12 8V3.5M18 9l-1-3.5" fill="none" stroke="currentColor" stroke-width="2"/>'],
   ['sunder','Sunder',`Hit enemies take +${pctTxt(PICK.sunder.dmg)} damage for ${PICK.sunder.dur}s.`,'<rect x="3.5" y="3.5" width="17" height="17" rx="2.5" fill="currentColor"/><path d="M12.5 3.5l-2.5 5 4 3-3 4 1 5" fill="none"/>']],
  15:[['stun','Concussion',`Hits have a ${pctTxt(PICK.stun.chance)} chance to stun for ${PICK.stun.dur}s.`,'<path d="M12 2.5l2.4 4.9 5.4.7-4 3.7 1 5.3L12 14.5l-4.8 2.6 1-5.3-4-3.7 5.4-.7z" fill="currentColor"/><circle cx="5" cy="20.2" r="1.7" fill="currentColor"/><circle cx="12" cy="21" r="1.7" fill="currentColor"/><circle cx="19" cy="20.2" r="1.7" fill="currentColor"/>'],
   ['punish','Punish',`Every ${ORDINAL(PICK.punish.every)} hit stuns ${PICK.punish.stun}s; stunned enemies take +${pctTxt(PICK.punish.dmg)}.`,'<circle cx="12" cy="12" r="9.5" fill="currentColor"/><circle cx="12" cy="12" r="5.5" fill="#14101e"/><circle cx="12" cy="12" r="2.5" fill="currentColor"/>']],
  30:[['shockwave','Shockwave',`Every ${ORDINAL(PICK.shockwave.every)} hit also strikes enemies near the target for ${pctTxt(PICK.shockwave.pct)}.`,'<rect x="7" y="2.5" width="10" height="7" rx="1.6" fill="currentColor"/><rect x="10.5" y="9.5" width="3" height="6" rx="1" fill="currentColor"/><path d="M3 21c2.5-3.5 5.5-5 9-5s6.5 1.5 9 5M6.5 21.5c1.6-1.8 3.4-2.6 5.5-2.6s3.9.8 5.5 2.6" fill="none" stroke-width="4.6"/><path d="M3 21c2.5-3.5 5.5-5 9-5s6.5 1.5 9 5M6.5 21.5c1.6-1.8 3.4-2.6 5.5-2.6s3.9.8 5.5 2.6" fill="none" stroke="currentColor" stroke-width="2.2"/>'],
   ['crusher','Crusher',`Every ${ORDINAL(PICK.crusher.every)} hit deals ${TIMES(PICK.crusher.mult)} damage.`,'<rect x="3.5" y="2.5" width="17" height="8" rx="1.8" fill="currentColor"/><rect x="10.3" y="10.5" width="3.4" height="11.5" rx="1.2" fill="currentColor"/>']]}};
// Enemy roles. hp/dmg/loot(gold+XP)/drop are multipliers on the base enemy (grunt). spd = [min,max] px/s, atk = seconds between hits,
// r = size, pack = [min,max] per pack (boss stages), from = first stage index (one new role per chapter for now),
// w = spawn weight among unlocked roles. stunMul: crowd-control resistance (stuns last this much as long).
// Look: sprites in ENEMY_SPRITES; fill, line, lw and speedLines only draw the fallback circle when a sprite fails to load.
const ENEMY_ROLES={
 grunt:  {hp:1,   dmg:1,   spd:[36,48],atk:1.2,r:9, pack:[2,4],loot:1,   drop:1,  from:0, w:50,fill:null,     line:'#000',   lw:1.5},
 rusher: {hp:0.75,dmg:0.7, spd:[70,80],atk:0.8,r:7, pack:[2,3],loot:0.8, drop:0.8,from:10,w:25,fill:'#d9532b',line:'#000',   lw:1.5,speedLines:true},
 brute:  {hp:3,   dmg:2,   spd:[20,24],atk:1.8,r:14,pack:[1,1],loot:2.5, drop:2,  from:20,w:10,fill:'#4a4038',line:'#120d09',lw:3.5,stunMul:0.5},
 swarmer:{hp:0.4, dmg:0.35,spd:[44,52],atk:1.0,r:6, pack:[5,8],loot:0.35,drop:0.3,from:30,w:15,fill:'#8fae3a',line:'#000',   lw:1.2}};
// Spawn director: keeps on-screen threat at a target, sends a group whenever it drops below, and spends a budget on an event
// every 15-20 s. Boss stages don't use it (they spawn packs on a timer, see BOSS).
const DIRECTOR={
 target:ch=>Math.min(3+ch,8),// on-screen threat it keeps; ch = chapter (1-based)
 ramp:0.3,// the target rises by 30% from an empty meter to a full one
 group:[2,4],groupGap:[0.5,1],// base flow: groups of 2-4 every 0.5-1 s while below target, and none while an event waits for room
 eventEvery:[15,20],firstEvent:[6,9],// seconds between events; the first comes 6-9 s into a stage
 budget:[4,8],over:0.5,// each event spends 4-8 threat and may push the screen up to 50% over the target
 wait:3,// an event that doesn't fit waits this long at most, then comes with as many enemies as fit (at least one)
 columnAt:0.4,// no Column yet when the meter is this full: one comes now, so every stage gets one (the event clock doesn't change)
 eliteAt:0.6,// the same for the Elite pack
 maxEnemies:30,// phone performance
 tilt:['column','ring','burst','elite']};// chapter n doubles the weight of tilt[(n-1) % 4]
// Events: w = weight among unlocked events, from = first stage index, warn = seconds before they arrive (0: at once).
const EVENTS={
 column:{w:40,from:4, warn:0,count:[5,8],roles:['grunt','rusher'],gap:{grunt:0.45,rusher:0.25}},// single file from one edge, one every gap s (so they don't overlap)
 ring:  {w:35,from:10,warn:0,count:[6,8],roles:['grunt','rusher'],radius:70},// evenly around the hero (fits the 240x230 arena)
 burst: {w:25,from:20,warn:0,count:[10,14],role:'swarmer',alt:{role:'rusher',count:[4,5]}},// swarm from a corner (alt until swarmers unlock)
 // Elites (count by first chapter) of one role with escorts (normal enemies of that role) from one edge. Ignores the budget, not the room.
 elite: {w:30,from:10,warn:0,count:{2:[1,1],4:[1,2],7:[2,3]},escort:[2,3]}};
// Sprites (files and animation data in js/sprites.js). Each role and the boss: [Earth sprite, Mars sprite] (later worlds: odd, even chapters).
// A new role must map to an existing sprite here until it has its own art.
const ENEMY_SPRITES={grunt:['zapper','crag_crab'],rusher:['saucerling','dune_skitter'],brute:['bruiser','basalt_titan'],swarmer:['goo_pup','spore_puff']};
const BOSS_SPRITES=['overseer','olympus_wyrm'];
// Alien colours by act: [from this chapter, palette]
const ENEMY_PALETTE_ACTS=[[1,'normal'],[11,'glow'],[26,'void']];
// Hero swing length (s); the attack animation fits inside it
const SWING_S=0.18;
// Sprite movement (visual only): bob = [min,max] ms per cycle, fade = death fade (s), hitGap = least time between two flinches (s),
// frameMin = shortest attack frame (ms), turn = how far sideways (units) the other side must be before a sprite turns around
const SPRITE_FX={bob:[600,900],fade:0.15,hitGap:0.5,frameMin:40,turn:3,aura:'#9a5bff',bleed:'#ff4d5e'};
// Game feel (js/feel.js): looks and timing only, never the fight's outcome. Distances are arena units unless noted; times are seconds.
const GAME_FEEL={
 // Freeze frames: how long each event pauses the fight. gap = least time between two starts, maxKps = none above this many kills a second,
 // slow = effects speed during one (a boss kill keeps full speed), catchUp = how much faster the fight runs after it until the time is made up
 stop:{crit:0.035,kill:0.025,brute:0.05,bossCrit:0.045,heavy:0.06,bossKill:0.5,gap:0.12,maxKps:12,slow:0.25,catchUp:0.1},
 // Shake: each event adds trauma (0-1), which fades by decay a second; the arena moves by up to trauma × max art pixels, on two waves (hz: x, y)
 shake:{max:4,decay:2.2,hz:[37,23],crit:0.25,bossCrit:0.25,brute:0.18,heavy:0.3,bossHit:0.35,epic:0.2,land:0.45,bossKill:0.75},
 heavy:0.05,// a heavy hit takes more than this part of Leo's max HP
 // Damage numbers: start pop × too big and shrink in popS; dx = random side step; hop up at v, slowed by g; crits live critLife; fade over the last
 // part of their life; one closer than near to a live number starts up higher, at most steps times
 num:{pop:1.4,popS:0.08,critPop:1.7,critPopS:0.12,dx:6,v:46,g:60,critLife:0.85,fade:0.4,near:8,up:10,steps:3},
 pool:96,// most particles at once
 // Sparks per hit, crit and block: v = speed, cone = degrees, up = start this far above the hitbox edge, star = crit star size (art pixels)
 spark:{n:4,crit:8,block:5,v:[60,120],cone:70,life:0.18,g:240,up:6,star:9},
 // Shards per kill: size = art pixels, two kinds in turn; spread = degrees around straight up; ring = radius × sprite width; a boss gets rings rings, ringGap apart, and a white flash
 shard:{size:[2,1],n:{swarmer:6,grunt:10,rusher:10,brute:16,boss:40},v:[50,130],spread:200,life:[0.35,0.55],g:300,ring:0.6,rings:3,ringGap:0.08,white:0.1},
 leo:{lunge:2,pain:1},// art pixels: forward on the hit frame, back when hurt
 // Red edges: a heavy hit flashes them; below on (part of max HP) they pulse between low[0] and low[1] every lowS until above off; still = no motion
 edge:{flash:0.1,flashA:0.35,on:0.3,off:0.35,low:[0.25,0.45],lowS:0.9,still:0.3},
 // Boss entrance: its length (calm = with effects off), when the drop starts and lands, how much the arena dims, shards on landing
 intro:{len:1.2,calm:0.8,drop:[0.3,0.8],dim:0.3,shards:16},
 // Chapter banner: seconds on screen when a new chapter is reached, and for the first chapter of a new world
 chapter:{len:1.6,world:2.2}};
// Where the fight happens, in arena units: horizon = where the sky ends; gap = ground kept free below it, so sprites don't stick up into the sky.
const ARENA_GROUND={horizon:38,gap:20};
// Chapters whose place has no scene yet use these two in turn (odd, even chapters), each with a small colour shift (hue, degrees, in a
// repeating cycle); in the void act it is night (saturation and lightness multipliers).
const ARENA_FALLBACK={scenes:['earth_city','mars_dunes'],hue:[8,-8,-14,5],night:[0.75,0.5]};
// Arena scenes: one entry per place, built from the layers in js/arena.js (what each field means is explained there).
// ground = 4 tones, dark to light: at least 15% darker than every enemy of that world, or the enemies get lost (a test checks).
// n = how many of a thing, per = one per so many pixels of ground.
// seed = fixed random numbers (else the chapter's own).
const SOFT=[{per:1500,rx:[9,26],ry:[2,6],tone:0,rough:3},{per:5200,rx:[5,12],ry:[1,2],tone:2,rough:3}], SPECKS={per:260,w:[1,2]};
const MARS_PATCHES=[{per:2600,rx:[10,30],ry:[1,4],tone:[0,2,0.65],rough:4}], MARS_RIPPLES={per:300,w:[2,6]};
const MARS_GROUND=['#3e2c27','#52382d','#664534','#7d5740'], BASALT=['#29262e','#433c48','#5f5665'];
const ARENA_SCENES={
 earth_city:{sky:{c:['#2a2546','#5b4a6e','#a3656b','#d89a6e'],stars:{per:16,h:0.35,c:'#b5afa0'}},
  disc:[{x:-30,y:0.3,min:9,r:7,c:'#d9d4c7',c2:'#b5afa0',craters:[[-2,-2,2,1],[3,3,1,1]]}],
  horizon:[{type:'city',c:'#1f1b33',light:'#e8c170'}],hedge:true,ground:['#2f4a35','#3e6143','#557d4f','#7aa05e'],patches:SOFT,noise:SPECKS,
  path:{c:['#6b5038','#85664a','#a3825e'],w:[6,20]},
  features:[{type:'tufts',per:900},{type:'pod',c:['#3a3f4f','#5a6275','#8a93a6'],dark:'#1f1b33',glow:'#5fd3c9'}]},
 earth_forest:{sky:{c:['#0d1326','#141c34','#1b2540','#25304f'],stars:{per:5,h:0.75,c:'#8f9ab5'}},
  disc:[{x:0.2,y:0.3,min:8,r:5,c:'#d9d4c7',c2:'#b5afa0',craters:[[-1,-1,1,1],[2,2,1,0]]}],
  horizon:[{type:'treeline',c:['#101d1c','#0a1414'],h:[[0.3,0.45],[0.2,0.32]]}],hedge:true,ground:['#1c2e22','#243a2b','#2f4a35','#3e6143'],patches:SOFT,noise:SPECKS,
  path:{c:['#3d3024','#4e3d2d','#614c38'],w:[5,16],bend:2.2},
  features:[{type:'tufts',per:700},{type:'logs',n:4,c:['#3a2a1e','#4e3a2a']},{type:'mushrooms',n:6,c:['#a3656b','#d9d4c7']},{type:'fireflies',n:14,c:['#d8f07a','#6f7f3a']}]},
 earth_desert:{sky:{c:['#3b5b86','#5677a0','#8aa3bd','#d9b98a']},disc:[{x:0.2,y:0.62,r:9,c:'#f2d79a'}],
  horizon:[{type:'buttes',n:4,c:'#7a4e33',h:[0.28,0.5]},{type:'ridge',c:['#a8724a','#b8825a'],h:[0.06,0.22]}],ground:['#4d3923','#5a432a','#6b5135','#7c623f'],
  patches:[{per:2400,rx:[14,34],ry:[2,5],tone:[0,2,0.5],rough:4}],noise:{per:120,w:[3,8]},
  features:[{type:'rocks',n:6,c:['#4a3c30','#6e5a48','#8a745e']},{type:'cacti',n:4,c:['#3f5a3a','#55784c']}]},
 earth_tundra:{sky:{c:['#1c2b44','#2c3f5e','#4a6488','#8fb0cf']},horizon:[{type:'ridge',c:['#6f86a3','#9fb6cc'],h:[0.12,0.42],jag:4}],
  ground:['#2d3744','#364251','#445161','#546272'],patches:[{per:2000,rx:[12,30],ry:[2,5],tone:[0,2,0.5],rough:4}],noise:{per:330,w:[1,4]},
  features:[{type:'drifts',n:9,c:['#4d5b6b','#8a9db2']},{type:'pond',n:1,c:['#41607d','#7fa0c0']},{type:'cracks',n:8,c:['#1f2936']},{type:'stumps',n:4,c:['#1d2530']}]},
 earth_launch:{sky:{c:['#0b1020','#121a30','#1a2236','#262f47'],stars:{per:9,h:0.7,c:'#8f9ab5'}},
  horizon:[{type:'tower',c:'#141a26',light:'#e8c170',rocket:['#c8ccd4','#8a93a6'],beam:'#1e2840'}],ground:['#2f323a','#3a3d45','#4a4e58','#5c616c'],
  patches:[{per:3600,rx:[12,30],ry:[2,6],tone:0,rough:4}],noise:SPECKS,
  features:[{type:'seams',every:24,c:['#2a2c33']},{type:'scorch',n:3,c:['#25262b']},{type:'stripes',c:['#c8a24a','#25262b']}]},
 mars_dunes:{seed:2,sky:{c:['#3b2433','#6b3a35','#9a5a3e']},
  disc:[{x:0.74,y:0.28,min:7,r:4,c:'#8a7a6e',bits:[[3,-3,2,2,'#3b2433'],[-2,0,2,1,'#5f5665']]},{x:0.2,y:0.28,min:7,dy:6,r:2,c:'#8a7a6e'}],
  horizon:[{type:'mesas',c:'#3e2c27'}],ground:MARS_GROUND,patches:MARS_PATCHES,noise:MARS_RIPPLES,
  features:[{type:'ridges',at:[0.16,0.44,0.74]},{type:'craters',n:5,c:['#29262e']},{type:'rocks',n:9,c:BASALT}]},
 mars_canyon:{sky:{c:['#2a1a22','#3a2228','#4a2a2e','#6b3a35']},horizon:[{type:'cliffs',c:'#4d2f27',line:'#3f2721'}],
  ground:MARS_GROUND,patches:MARS_PATCHES,noise:MARS_RIPPLES,path:{c:['#33241f','#44302a','#57402f'],w:[9,30],bend:2.6},
  features:[{type:'walls',c:['#3a2420','#4d2f27','#633b2f'],line:'#2e1c19'},{type:'rocks',n:8,size:[6,12],c:BASALT}]},
 mars_polar:{sky:{c:['#2b2433','#3d3040','#5a4a58','#7a6a72']},horizon:[{type:'ridge',c:['#5c6273','#787f92'],h:[0.12,0.4],stripes:true}],
  ground:['#2e303c','#373a46','#454957','#555a6a'],patches:[{per:2200,rx:[12,32],ry:[1,4],tone:[0,2,0.5],rough:4}],noise:{per:320,w:[1,4]},
  features:[{type:'troughs',n:3,c:['#262833']},{type:'streaks',n:10,c:['#523729','#634633']},{type:'spots',n:26,c:['#878ea2']}]},
 mars_olympus:{sky:{c:['#120e1c','#1d1628','#2e2033','#46303a'],stars:{per:10,h:0.6,c:'#8f86a0'}},horizon:[{type:'volcano',c:['#4a2c26','#5e382f']}],
  ground:['#26232b','#2e2a33','#3d3742','#4a4350'],patches:[{per:2000,rx:[10,28],ry:[2,5],tone:[0,2,0.6],rough:4}],noise:{per:300,w:[1,3]},
  features:[{type:'flows',n:4,c:['#1f1c24']},{type:'cracks',n:7,c:['#1a171f','#6b3a2a']},{type:'rocks',n:9,c:BASALT}]},
 mars_phobos:{sky:{c:['#05070d'],stars:{per:3,h:0.95,c:'#a9aebb'}},
  disc:[{planet:true,x:0.88,y:0.82,r:0.45,c:['#6b3a35','#8c5535','#a86d44'],band:'#52382d',dark:'#2b1917'}],horizon:[],ground:['#2f2d2d','#3a3838','#4a4746','#5b5755'],
  patches:[{per:2200,rx:[8,24],ry:[2,5],tone:[0,2,0.6],rough:4}],noise:SPECKS,
  features:[{type:'grooves',n:6,c:['#2a2828']},{type:'craters',n:8,c:['#252323']},{type:'motes',n:24,c:['#6d6966']}]}};
// Worlds: five chapters each, every one a place. The single list of world and place names. name = what players see in labels; long = the full name;
// scenes = the place's entry in ARENA_SCENES (worlds without them use ARENA_FALLBACK until their art is drawn).
const CHAPTERS_PER_WORLD=5;
const WORLDS=[
 {key:'earth',name:'Earth',places:['City at dusk','Night forest','Desert','Frozen tundra','Launch site'],scenes:['earth_city','earth_forest','earth_desert','earth_tundra','earth_launch']},
 {key:'mars',name:'Mars',places:['Red dunes','Valles Marineris','Polar ice cap','Olympus Mons','Phobos'],scenes:['mars_dunes','mars_canyon','mars_polar','mars_olympus','mars_phobos']},
 {key:'belt',name:'Ceres',long:'Ceres and the Belt',places:['Crater plains',"Occator's bright salt",'Drifting asteroids','Mining station','Vesta']},
 {key:'jupiter',name:'Jupiter',places:["Io's volcanoes","Europa's ice",'Ganymede','Cloud station','The Great Red Spot']},
 {key:'saturn',name:'Saturn',places:['The rings','Enceladus geysers',"Titan's methane lakes",'Mimas','The polar hexagon']},
 {key:'uranus',name:'Uranus',places:['Aurora skies',"Miranda's cliffs","Ariel's canyons",'Diamond-rain station','Titania']},
 {key:'neptune',name:'Neptune',places:["Triton's geysers",'Wind station','The Great Dark Spot','The deep','Nereid']},
 {key:'pluto',name:'Pluto',long:'Pluto and the Kuiper Belt',places:['The heart plain','Charon','Ice mountains','Kuiper drift','The edge of sunlight']}];
// Map: surface sprite and chapter node positions (in the surface sprite's pixels, 0-355) per world; orbit for the Solar System view
// (r = distance from the sun in px, a = angle in degrees, clockwise from the right; orbits are drawn MAP_ORBIT_Y times as tall as wide).
// The anomaly rift on the Map (v0.5.21.1): where it sits from its chapter's node (px; the first spot clear of other nodes and labels wins), and its glow's pulse (s)
const MAP_RIFT={spots:[[40,-40],[-40,-40],[52,-6],[-52,-6]],pulse:2};
const MAP={
 earth:{surface:'earth_surface',nodes:[[96,92],[240,54],[278,190],[118,244],[214,340]],orbit:{r:46,a:200}},
 mars:{surface:'mars_surface',nodes:[[70,250],[170,262],[120,118],[226,160],[320,36]],orbit:{r:66,a:320}},
 belt:{orbit:{r:85,a:60}},jupiter:{orbit:{r:105,a:150}},saturn:{orbit:{r:124,a:255}},
 uranus:{orbit:{r:144,a:20}},neptune:{orbit:{r:163,a:115}},pluto:{orbit:{r:183,a:290}}};
// MAP_ZOOM_MS: the planet ⇄ Solar System change; MAP_TAPS: taps on the version line in Settings that show the Testing group
const MAP_ORBIT_Y=0.92,MAP_ZOOM_MS=400,MAP_TAPS=5;
// Chapter 1 = Earth 1, 6 = Mars 1, 40 = Pluto 5; later chapters stay on Pluto 5 for now. own = the place has its own scene.
function worldOf(ch){const i=Math.min(ch,WORLDS.length*CHAPTERS_PER_WORLD)-1,world=WORLDS[Math.floor(i/CHAPTERS_PER_WORLD)],n=i%CHAPTERS_PER_WORLD+1,scene=world.scenes?.[n-1];
 return{world,n,place:world.places[n-1],own:!!scene,scene:scene||ARENA_FALLBACK.scenes[(ch+1)%2]};}
const chapterLabel=ch=>{const w=worldOf(ch);return w.world.name+' '+w.n;}, chapterLong=ch=>chapterLabel(ch)+' · '+worldOf(ch).place;// "Earth 3", "Earth 3 · Desert"
const stageLabel=i=>chapterLabel(chap(i)+1)+'-'+(i%STAGES_PER_CHAPTER+1);// stage index → "Earth 3-7"
const ALL_STAGES=WORLDS.length*CHAPTERS_PER_WORLD*STAGES_PER_CHAPTER;// 400: every stage on the map (test mode reaches all of them)
const newWorldAt=ch=>ch>1&&ch<=WORLDS.length*CHAPTERS_PER_WORLD&&ch%CHAPTERS_PER_WORLD===1, worldBossAt=ch=>ch%CHAPTERS_PER_WORLD===0;
// Chapter boss, relative to a normal enemy of the stage. atk = seconds between hits, spd px/s, r size, gold/xp loot multipliers,
// adds = most other enemies on screen during a boss fight; they come in packs every packEvery s, or packSoon s once at most packLow enemies are left.
const BOSS={hp:38,dmg:1,atk:2,spd:28,r:20,gold:15,xp:10,adds:3,packEvery:3.5,packSoon:0.8,packLow:2};
const HERO_HP_PER_LVL=0.05;// +5% max HP per player level
// Scaling formulas
// Enemies grow faster than gear, with a jump every chapter: power from levels, training and mastery fills the gap.
const chap=i=>Math.floor(i/STAGES_PER_CHAPTER);
const enemyHp=i=>12*1.11**i*1.4**chap(i), enemyDmg=i=>1.6*1.08**i*1.35**chap(i), goldFor=i=>1.10**i, xpFor=i=>1.10**i;
// Salvage gold follows the same curve as kill gold, so it stays about 15% of income at every stage (measured with every drop
// salvaged: 18% at stage index 10, 14% at 50, 13% at 100; later roles drop fewer items per gold). SALVAGE_RAR: × by rarity.
const SALVAGE_K=5, SALVAGE_RAR=[1,1.3,1.7,2.3], salvageGold=(ilvl,rar)=>SALVAGE_K*1.10**ilvl*SALVAGE_RAR[rar];
// Upgrade (the Forge, v0.5.4; opened from an item since v0.5.14): each level (+1..+5) adds step to the item's main stat; it never fails. Stardust comes from salvaging (dust by rarity),
// and salvaging an upgraded item gives back refund of the Stardust spent on it (rounded down).
const FORGE={step:0.04,max:5,cost:[20,40,80,160,320],refund:0.7,dust:[1,2,5,15]};
const forgeSpent=f=>FORGE.cost.slice(0,f).reduce((a,b)=>a+b,0), salvageDust=it=>FORGE.dust[it.rar]+Math.floor(FORGE.refund*forgeSpent(it.forge||0));
// Evolve (v0.5.5): raise an item one rarity, up to Epic. cost[r] = [fodder items, Stardust] from rarity r; fodder = bag items of the same slot and rarity, used up.
// The item keeps its rolls, Upgrade level and tier, takes the new rarity's values and one new bonus line rolled at most lineMax (never ★).
// Upgraded fodder takes FORGE.refund of its Upgrade Stardust off the price (any rest is paid back).
const EVOLVE={cost:[[1,15],[2,80],[3,400]],lineMax:0.7};
// Recalibrate (v0.5.6): raise an item's level to your best stage (gap = iL gained). The main stat grows like a drop's (itemGrowth; flat main stats
// stay), the substat by subStep per iL gained, at most subCap over its rarity's top roll (the weapon's attack speed stays). Rolls, ★ lines, tiers,
// Upgrade level and rarity stay. Cost: dust ✦ per iL of gap + gold × gap × the item's salvage gold at the new level. Repeatable; no Stardust back.
// forgeOff: the Stardust part costs this much less per Upgrade level of the item (+5: 1 − 5 × 0.15 = 25%), so keeping upgraded gear current pays.
const RECAL={dust:7,gold:2,subStep:0.005,subCap:0.25,forgeOff:0.15};
// Stardust per stage cleared (v0.5.6.1): first clears and farm repeats alike, but only on stages at most range below your best.
// Offline pays the same per stage: enemies defeated (threat) ÷ STAGE_THREAT stages at your best stage.
const CLEAR_DUST={dust:2,range:10};
const itemGrowth=il=>1.08**il, xpNeed=l=>30*1.25**(l-1), mNeed=l=>100*1.15**l;
// Training (v0.5.7): p = effect per level (0.1 = +10%); every BRK.every levels a Breakthrough multiplies the stat by BRK.mult.
// Level l costs c0 × g^l gold; a level that brings a Breakthrough (10, 20 ...) costs BRK.cost times that. No cap.
// ic = the inside of a 24×24 line icon on its card
const TRAIN={str:{n:'Strength',stat:'damage',p:0.1,c0:15,g:1.7,ic:'<path d="M5 19L15 9M14 4l6 6-3 1-4-4zM4 16l4 4"/>'},
 vit:{n:'Vitality',stat:'max HP',p:0.1,c0:15,g:1.7,ic:'<path d="M12 20s-7-4.5-7-10a4 4 0 017-2.5A4 4 0 0119 10c0 5.5-7 10-7 10z"/>'}};
const BRK={every:10,mult:2,cost:5};
const trainCost=(k,l)=>TRAIN[k].c0*TRAIN[k].g**l*((l+1)%BRK.every?1:BRK.cost);
const trainMult=(k,l)=>(1+TRAIN[k].p*l)*BRK.mult**Math.floor(l/BRK.every);
// Before v0.5.7 Training had five cards, each level costing c0 × g^l: the save migration refunds that gold (state.js)
const OLD_TRAIN={str:[15,1.6],vit:[15,1.6],haste:[40,1.9],prec:[30,1.75],fer:[30,1.7]};
// Talents (v0.5.10): a point at player level TALENT_PTS.first, then one every TALENT_PTS.every levels. Each rank costs one point. Tier t opens
// after TALENT_GATE[t] points in its branch; tier 4 is the capstone pair: one of the two. ic = its 24×24 line icon. fx = what one rank adds:
// aspd, crit, cdmg, hp, armour, block (stats), bossDmg (main hits on bosses, champions, elites), bossCut (less damage from them),
// rampage (RAMPAGE), jugg (+1% damage per 1% block + armour), combo, arc, expose, barrier, overcharge, unbreak, lucky (TALENT_FX), gold, dust, xp (also mastery XP),
// offline (offline efficiency, added; the offline kill cap grows by the same factor), away (gold and Stardust from time away), live (gold, XP and Stardust while the game is open).
const TALENT_PTS={first:10,every:10}, TALENT_GATE=[0,0,3,6,8];
const BRANCHES={fury:{n:'Fury'},aegis:{n:'Aegis'},fortune:{n:'Fortune'}};// colours: --fury, --aegis, --fortune (style.css)
// eff marks an effect talent: a new attack or behaviour instead of a stat.
const TALENTS=[
 {id:'swift',b:'fury',t:1,max:3,n:'Swift Strikes',fx:{aspd:0.08},d:'+8% attack speed',ic:'<path d="M4 18L14 8M10 6h6v6M4 12l4-4"/>'},
 {id:'keen',b:'fury',t:1,max:3,n:'Keen Eye',fx:{crit:0.03},d:'+3% crit chance',ic:'<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/>'},
 {id:'combo',b:'fury',t:2,max:1,n:'Combo',fx:{combo:1},d:'Every 5th attack strikes twice more, at half damage',eff:true,ic:'<path d="M5 19L15 9M9 19L19 9M13 19l6-6"/>'},
 {id:'brutal',b:'fury',t:2,max:3,n:'Brutality',fx:{cdmg:0.2},d:'+20% crit damage',ic:'<path d="M12 3l3 6 6 1-4 4 1 7-6-3-6 3 1-7-4-4 6-1z"/>'},
 {id:'arc',b:'fury',t:3,max:1,n:'Arc',fx:{arc:1},d:'Crits arc lightning to 2 nearby enemies for 40%',eff:true,ic:'<path d="M13 2L5 14h6l-2 8 8-12h-6z"/>'},
 {id:'pressure',b:'fury',t:3,max:2,n:'Pressure',fx:{bossDmg:0.1},d:'+10% damage to bosses, champions and elites',ic:'<path d="M12 3v18M5 10l7-7 7 7"/>'},
 {id:'rampage',b:'fury',t:4,max:1,n:'Rampage',fx:{rampage:1},d:'Each kill: +2% damage for 8 s, up to 25 times',tag:'horde',ic:'<path d="M4 20c4-2 4-8 8-10s4-6 8-6"/><path d="M14 4h6v6"/>'},
 {id:'expose',b:'fury',t:4,max:1,n:'Expose',fx:{expose:1},d:'Each hit on a boss, champion or elite: it takes +1% damage, up to +60%',tag:'hunter',ic:'<circle cx="12" cy="12" r="8"/><path d="M12 8v4l3 2"/>'},
 {id:'tough',b:'aegis',t:1,max:3,n:'Toughness',fx:{hp:0.12},d:'+12% max HP',ic:'<path d="M12 21s-8-5-8-11a4 4 0 018-1 4 4 0 018 1c0 6-8 11-8 11z"/>'},
 {id:'plating',b:'aegis',t:1,max:3,n:'Plating',fx:{armour:0.03},d:'+3% armour',ic:'<path d="M4 6h16v6H4zM6 12v6h12v-6"/>'},
 {id:'barrier',b:'aegis',t:2,max:1,n:'Barrier',fx:{barrier:1},d:'A shield of 25% max HP, back after 6 s without being hit',eff:true,ic:'<path d="M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6z"/>'},
 {id:'wall',b:'aegis',t:2,max:3,n:'Shield Wall',fx:{block:0.03},d:'+3% block (with a shield)',ic:'<path d="M3 8h18M3 14h18M8 8v6M16 8v6M12 14v6M3 20h18M3 4h18"/>'},
 {id:'overcharge',b:'aegis',t:3,max:1,n:'Overcharge',fx:{overcharge:1},d:'Damage taken charges a nova; at your max HP it blasts all nearby for 300%',eff:true,ic:'<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="8" stroke-dasharray="3 3"/>'},
 {id:'firm',b:'aegis',t:3,max:2,n:'Stand Firm',fx:{bossCut:0.08},d:'8% less damage from bosses, champions and elites',ic:'<path d="M6 21V9l6-6 6 6v12M10 21v-6h4v6"/>'},
 {id:'jugg',b:'aegis',t:4,max:1,n:'Juggernaut',fx:{jugg:1},d:'+1% damage per 1% of your block plus armour',tag:'race',ic:'<path d="M4 12h4l2-6 4 12 2-6h4"/>'},
 {id:'unbreak',b:'aegis',t:4,max:1,n:'Unbreakable',fx:{unbreak:1},d:'Enrage hits you no harder than ×1.5, and each Enrage step gives you +20% damage',tag:'time',ic:'<path d="M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>'},
 {id:'prospect',b:'fortune',t:1,max:3,n:'Prospector',fx:{gold:0.12},d:'+12% gold',ic:'<circle cx="12" cy="12" r="8"/><path d="M12 7v10M9 9.5h4.5a1.5 1.5 0 010 3h-3a1.5 1.5 0 000 3H15"/>'},
 {id:'stargaze',b:'fortune',t:1,max:3,n:'Stargazer',fx:{dust:0.15},d:'+15% Stardust from stages',ic:'<path d="M12 2.5l2.2 7.3 7.3 2.2-7.3 2.2L12 21.5l-2.2-7.3L2.5 12l7.3-2.2z"/>'},
 {id:'lucky',b:'fortune',t:2,max:1,n:'Lucky Find',fx:{lucky:1},d:'3% of kills drop a gold cache worth 25 kills',eff:true,ic:'<path d="M4 10h16v10H4zM2 6h20v4H2zM12 6v14"/>'},
 {id:'scholar',b:'fortune',t:2,max:3,n:'Scholar',fx:{xp:0.1},d:'+10% XP and mastery XP',ic:'<path d="M2 9l10-5 10 5-10 5zM6 11v5c3 2 9 2 12 0v-5"/>'},
 {id:'night',b:'fortune',t:3,max:2,n:'Night Shift',fx:{offline:0.06},d:'+6 points offline speed',ic:'<path d="M20 14A8 8 0 0110 4a8 8 0 1010 10z"/>'},
 {id:'owl',b:'fortune',t:3,max:2,n:'Night Owl',fx:{away:0.15},d:'+15% gold and Stardust from time away',ic:'<circle cx="8" cy="11" r="3"/><circle cx="16" cy="11" r="3"/><path d="M5 5l3 3M19 5l-3 3M12 15v3"/>'},
 {id:'daylight',b:'fortune',t:4,max:1,n:'Daylight',fx:{live:0.4},d:'+40% gold, XP and Stardust while the game is open',tag:'active',ic:'<circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2"/>'},
 {id:'moonlight',b:'fortune',t:4,max:1,n:'Moonlight',fx:{offline:0.15},d:'+15 points offline speed',tag:'offline',ic:'<path d="M20 14A8 8 0 0110 4a8 8 0 1010 10z"/><path d="M17 3v4M15 5h4"/>'}];
// Effect talents: Combo (every nth attack, extra hits at pct), Arc (n nearest enemies within r, pct of the crit), Expose (per hit, max stacks),
// Barrier (hp share, refills after wait s without a hit), Overcharge (nova radius and damage), Unbreakable (Enrage cap, damage per step), Lucky Find
const TALENT_FX={combo:{every:5,hits:2,pct:0.5},arc:{n:2,pct:0.4,r:90},expose:{per:0.01,max:60},barrier:{hp:0.25,wait:6},overcharge:{r:90,pct:3},
 unbreak:{cap:1.5,dmg:0.2},lucky:{chance:0.03,kills:25}};
// Collection: one card per item kind and rarity, its tier = the best item tier found (drops and Evolve). Claimed tiers add up to the Codex level;
// each level adds `per` to damage and max HP (Gear lines bucket). A kind's four rarities claimed unlock its trophy (TROPHY).
const CODEX={per:0.005};
const TROPHY={greatsword:{n:'Wide Arc',d:'Greatsword reach +20%',range:0.2},
 blunt:{n:'Aftershock',d:'Every 3rd Hammer hit cracks the ground; 1 s later it hits everything near for 60%',every:3,delay:1,pct:0.6,r:50},
 shield:{n:'Rebound',d:'Each block: +10% damage for 3 s, up to 5 times',dmg:0.1,dur:3,max:5},
 armour:{n:'Last Stand',d:'Once a stage, a killing blow leaves you at 1 HP, immune for 2 s',immune:2},
 helmet:{n:'Clear Sight',d:'Your first hit on each enemy is always a crit'},
 boots:{n:'Quick Start',d:'+50% attack speed for the first 5 s of each stage',aspd:0.5,dur:5},
 ring:{n:'Echo',d:'Crits have a 25% chance to strike again',chance:0.25}};
const RAMPAGE={dmg:0.02,dur:8,max:25};
// Talent reset: the first is free, then each costs grunts × the gold of one grunt at your best stage × (1 + grow × earlier paid resets)
const RESPEC={grunts:600,grow:0.5};

// Balance tooling (measured by tools/boss_bot.py; only the caps touch the game)
// Benchmarks: the targets every balance change is checked against. docs/benchmarks.md is written from BENCH and the
// constants after it (python tools/data_reference.py). Martin decides them: change a number only with a dated line in docs/decisions.md.
// players: how much each kind of player plays a day (activeH, hours in the game) in how many equal sessions, spread evenly over the day; the rest is offline.
// Their pace: days to finish each world = the engaged player's times pace. worldDays: days the engaged player spends in each world (WORLDS order).
// pace (built below): one target per player and world, the day that world's last stage is beaten, ±paceTol of it (at least ±paceMin days).
// The whole Solar System for the engaged player must stay inside 14-28 days (decided 14 Dec). runs: the tools play `seeds` runs and read the median and the slowest `slow` share.
// offlineRate: offline gold per hour away (up to the offline cap) as a share of active gold per hour played, ±offlineTol; offlineCapH: the cap it assumes.
// itemsH: items found per hour played (offline finds apart), wornH: items put on per hour played; [low, high], the same at every point of the game.
// trainMin: minutes of play the cheapest next Training level costs; [low, high], the same at every point of the game.
// trainShare: Training's share of all gold spent; everything else that costs gold shares the rest (a new sink takes from that rest, never from Training).
// runsH: anomaly runs per hour played, which is how fast Dark Matter comes in; the same at every point of the game.
// forgeH: Forge purchases (Upgrade, Evolve or Recalibrate) per hour played, which is how fast Stardust comes in against Forge prices.
// bossTries: average tries per new boss, one number per world (later bosses take a bit more; anomalies and talents are the way past a wall); ± bossTriesTol.
// bossTriesMax: no single boss takes the median run more tries than this.
// depthTries: anomaly runs it takes to beat each new Depth; for the planned fixed Depths (docs/systems/anomalies.md), not checked until they are built.
// bossFirstTry: seconds a first attempt at a chapter boss should take.
// setH: hours played until all 7 item kinds of a rarity are in the Collection (Common, Uncommon, Rare, Epic), engaged player.
const BENCH={
 players:{engaged:{n:'Engaged',activeH:3,sessions:3,pace:1},light:{n:'Light',activeH:1,sessions:2,pace:1.25},idle:{n:'Idle',activeH:1/3,sessions:2,pace:1.75}},
 worldDays:[0.5,1,1.5,2,3,3.5,4.5,5],paceTol:0.25,paceMin:0.5,
 runs:{seeds:10,slow:0.1},
 offlineRate:0.15,offlineTol:0.05,offlineCapH:12,
 itemsH:[9,15],wornH:[0.5,1.5],trainMin:[7,13],trainShare:[0.55,0.75],runsH:[1.5,2.5],forgeH:[3,5],
 bossTries:[1,2,2,2,2.5,2.5,3,3],bossTriesTol:0.5,bossTriesMax:5,depthTries:[2,3],
 bossFirstTry:[25,45],
 setH:[[1,3],[5,10],[15,30],[45,70]]};
BENCH.pace=Object.entries(BENCH.players).flatMap(([id,p])=>{let at=0;return WORLDS.map((w,k)=>{at+=BENCH.worldDays[k]*p.pace;
 const tol=Math.max(at*BENCH.paceTol,BENCH.paceMin),r=x=>Math.round(x*100)/100;
 return {n:w.name+' done',idx:(k+1)*CHAPTERS_PER_WORLD*STAGES_PER_CHAPTER-1,player:id,days:[r(Math.max(0,at-tol)),r(at+tol)]};});});
// Power buckets: each system is one bucket. Inside a bucket bonuses add; buckets multiply.
// plan = planned share of the hero's power growth (log scale) from a new game to now. Shares of live buckets sum to 1.
// The order is the order they are measured in (powerBuckets in state.js): don't change it.
const BUCKETS=[
 {id:'base',n:'Base',plan:0.57,d:'hero level, weapon type, item main stats and substats'},
 {id:'train',n:'Training',plan:0.15,d:'gold upgrades (Strength, Vitality, Breakthroughs)'},
 {id:'gear',n:'Gear lines',plan:0.08,d:'bonus lines on items'},
 {id:'mastery',n:'Mastery',plan:0.10,d:'mutation picks (stat picks and combat picks)'},
 {id:'talents',n:'Talents',plan:0.10,d:'talent tree (stat talents and Juggernaut; boss damage and Rampage work in combat, see combatMult)'},
 {id:'skills',n:'Skills',plan:0,later:true},
 {id:'artifacts',n:'Artifacts',plan:0,later:true},
 {id:'rebirth',n:'Rebirth',plan:0,later:true}];
const BUCKET_LOW=0.5, BUCKET_HIGH=1.3;// the bot flags a bucket whose share is below half its plan, or above 1.3 times it
const GAP_STAGES=5;// the best stage of any two weapons should be at most this far apart (tools/build_compare.py)
// Build sweep (tools/build_sweep.py): a build is DOMINANT above 1.3 times and DEAD below 0.7 times the median progress, if it's also SWEEP_MIN stages away from it
const SWEEP_HIGH=1.3, SWEEP_LOW=0.7, SWEEP_MIN=0.5;
// Mastery pairs: each weapon milestone lists its Horde pick (packs) first and its Hunter pick (bosses) second. The sweep checks, wherever both are open:
// Horde progress >= horde x Hunter's; Hunter boss kill speed >= 1/boss x Horde's, champion kill speed >= 1/champ x; Hunter chapter time (8 normal stages + the champion + the boss,
// median) <= chapter x Horde's, and no more walled builds (boss not dead within BOSS_BENCH_S, or champion not within CHAMPION.time) than Horde.
// Defensive pairs (all of Shield, and the milestones in PAIR_DEFENCE) only need their progress within defence of each other.
// BOSS_BENCH_S: the sweep's boss and champion benchmarks fight it alone for at most this long.
const PAIR_TARGETS={horde:1, boss:0.8, champ:0.8, chapter:1.33, defence:[0.75,1.33]}, PAIR_DEFENCE={greatsword:[20],blunt:[15]}, BOSS_BENCH_S=60;
// Systems that open later list their unlock here, so the sweep tests builds at that point: {n:'Forge',stage:30} (stage index) or {n:'Skills',level:20} (player level)
const UNLOCKS=[];
// Par: the hero a boss fight at stage index i is tuned for. 1.0 = kills the boss alone in PAR.killS
// and survives it alone (without regen) for PAR.surviveS. Target since v0.4.3: 25-45 s each.
const PAR={killS:35,surviveS:35};
const parOff=i=>enemyHp(i)*BOSS.hp/PAR.killS;// dps needed
const parDef=i=>enemyDmg(i)*BOSS.dmg/BOSS.atk*PAR.surviveS;// toughness (toughOf) needed
// Caps on percentage stats so stacking never breaks the game. Armour = less damage taken (after block). Lifesteal, cdr and range are data only until those stats exist.
const CAPS={crit:0.75,block:0.75,aspd:3.0,armour:0.60,lifesteal:0.20,cdr:0.50,range:0.50};

// Sounds: name → synth recipe, or an audio file ("audio/hit.ogg", or {file:'audio/hit.ogg',v:0.5,gap:60}) to swap in later.
// Recipe: w = wave (sine, triangle, square, sawtooth or noise), f = start pitch (Hz), to = end pitch, d = length (s),
// a = attack (s), v = volume (0-1, × the master volume), lp / hp = low- / high-pass filter (Hz), notes = pitch ratios played
// one after another every step s (chimes), gap = minimum ms between two plays, crowd = quieter when it repeats quickly.
// Every play gets a random pitch of ±SND_PITCH. Cartoony and short; only rare moments (level up, boss, Epic) are loud.
// Hit flash: an enemy turns white for this long when hit (about 2 frames; crits 4 frames and fully white), a = white strength
const HIT_FLASH={hit:0.035,crit:0.07,hitA:0.55,critA:1};
const SND_PITCH=0.06, VOLUME_DEFAULT=0.6;
const SOUNDS={
 hit:     {w:'triangle',f:520,to:780,d:0.07,v:0.12,gap:60},
 crit:    {w:'triangle',f:660,to:1100,d:0.1,v:0.22,notes:[1,2],step:0.03,gap:80},
 bossHit: {w:'triangle',f:240,to:330,d:0.1,v:0.18,lp:1800,gap:60},
 kill:    {w:'sine',f:420,to:170,d:0.12,v:0.18,gap:80,crowd:true},
 hurt:    {w:'noise',d:0.12,v:0.22,lp:650,gap:250},
 block:   {w:'square',f:1400,to:1250,d:0.05,v:0.06,hp:900,gap:150},
 bossDown:{w:'triangle',f:330,to:440,d:0.4,v:0.4,notes:[1,1.25,1.5,2],step:0.09},
 bossLand:{w:'triangle',f:130,to:38,d:0.4,v:0.28,lp:700},
 swoosh:  {w:'noise',d:0.18,v:0.2,lp:2600,gap:200},
 fall:    {w:'sine',f:440,to:110,d:0.6,v:0.3},
 clear:   {w:'sine',f:660,to:990,d:0.12,v:0.22,notes:[1,1.5],step:0.07,gap:150},
 levelUp: {w:'sine',f:523,d:0.22,v:0.4,notes:[1,1.26,1.5,2],step:0.08,gap:300},
 loot0:   {w:'triangle',f:1200,d:0.04,v:0.08},
 loot1:   {w:'sine',f:880,d:0.12,v:0.15,notes:[1,1.5],step:0.05},
 loot2:   {w:'sine',f:988,d:0.25,v:0.25,notes:[1,1.26,1.5],step:0.06},
 loot3:   {w:'sine',f:784,d:0.45,v:0.4,notes:[1,1.26,1.5,2,2.52],step:0.07},
 coin:    {w:'square',f:1568,d:0.05,v:0.06,notes:[1,1.33],step:0.05,lp:5000},
 buy:     {w:'triangle',f:660,d:0.1,v:0.2,notes:[1,1.5],step:0.06},
 mutation:{w:'sine',f:392,d:0.35,v:0.32,notes:[1,1.5,2,3],step:0.06},
 tap:     {w:'sine',f:1000,to:800,d:0.025,v:0.05,gap:30}};

// What's new (⚙ Settings): newest first, one short line per change. Every patch adds its entry here.
const PATCH_NOTES=[
 ['0.5.26.1',["Fixed: the skill info closes again when you let go of the button","Fixed: Settings no longer shows an empty Restore row when there is no earlier save"]],
 ['0.5.26',["Two more boss twists in anomalies","Binary: two bosses at once; when one falls, the other rages","Shield: the boss raises a shield that weakens your attacks","Your skill breaks the shield and stuns the boss"]],
 ['0.5.25',["From Depth 5, the final wave of an anomaly is a boss you have already beaten","The boss comes with a twist of its own, shown on its banner","Split: at half health it becomes two smaller bosses","Grows: every 10 s it gets bigger and hits harder"]],
 ['0.5.24',["Imprints can reach rank III: clear their anomaly with 2 stars at Depth 25 or deeper","Drag III: enemies take damage when the pull ends","Impact III: meteor craters slow enemies","Ignite III: a burning enemy that dies explodes","Dazzle III: your hits on dazzled enemies always crit"]],
 ['0.5.23',["Imprints can reach rank II: clear their anomaly with 2 stars at Depth 10 or deeper","Drag II stuns enemies when the pull ends","Impact II drops one more meteor","Ignite II: a burning enemy that dies sets its neighbours on fire","Dazzle II: the stun jumps to one more enemy"]],
 ['0.5.22',["Two new anomalies: Solar Flare and Eclipse","Solar Flare: flares burn everyone, and your skill recharges twice as fast while you burn","Eclipse: enemies rush you in the dark, then the returning light stuns them","Two new Imprints: Ignite sets enemies on fire, Dazzle stuns them","The scan now offers 3 of the 4 anomalies, and you have 4 Imprints for 3 slots"]],
 ['0.5.21.1',["The Map shows an anomaly rift beside the chapter of your best stage: tap it to open the scan","The Solar System view marks the world that holds the rift","The scan names the place the anomaly is in"]],
 ['0.5.21',["Anomaly results: stars pop in one by one and the time counts up","The result shows where your damage came from and how much faster the next star needs","The run clock turns amber 10 seconds before a star is lost","Gravity Wells pull in drifting specks, meteors leave a mark, Drag leaves a trail","The arena darkens smoothly when a run starts and clears when it ends"]],
 ['0.5.20',["Anomalies are open: spend 1 Dark Matter on a short run with a twist","Pick an anomaly on the scan, then fight 3 waves and a champion","Two twists: Gravity Well pulls enemies together, Meteor Shower hits everyone","Clear it fast for 2 or 3 stars: you go one Depth deeper and get the Dark Matter back","Each twist gives an Imprint that changes your skill. It goes into the slots on Hero › Skills","A run pays no gold or items, and losing one costs only the Dark Matter"]],
 ['0.5.19',["New resource: Dark Matter. It will open anomalies in the next update","The first kill of a boss gives 1 Dark Matter, a World boss 3","Beating a boss again drops no items now: every 5 kills give 1 Dark Matter instead","Champions have a small chance to drop Dark Matter","The daily boss loot limit is gone","Bosses you already beat have paid out their Dark Matter"]],
 ['0.5.18.2',["Hold the skill button to see what your skill does; a quick tap still fires it"]],
 ['0.5.18.1',["Messages now pop up over the fight instead of over the buttons below it","Home fits more: up to 3 action rows on most phones","The ×1 / Max switch sits next to your HP bar","Training shows the next Breakthrough only when it's close"]],
 ['0.5.18',["Hero › Skills: see what your skill does, its damage and cooldown, and how much of your damage it deals","Turn Auto on or off right on the Skills page","Three upgrade slots for your skill, opening at weapon Mastery 10, 20 and 30"]],
 ['0.5.17.3',["The Map icon's planet ring is no longer cut off"]],
 ['0.5.17.2',["Map, Stats and Cards icons are bigger, with a dark edge and a soft glow under them"]],
 ['0.5.17.1',["On cooldown the skill button greys out, with the seconds left in the middle and a ring that empties","Smaller skill button and Auto tag","Map, Stats and Cards float on the arena as plain icons"]],
 ['0.5.17',["Skills! Greatsword: Flying Slash, a crescent of energy that cuts through a line of enemies","Hammer: Falling Hammer, a giant hammer drops from the sky onto the biggest group","Skills fire on a timer; tap the skill button (bottom left of the arena) to use it when ready","Auto beside it fires the skill by itself as soon as it is ready (on by default)"]],
 ['0.5.16',["Three tabs: Home, Gear, Hero","Hero holds Talents and Mastery","Training moved to Home: Strength and Vitality right under the fight"]],
 ['0.5.15.1',["New items get a small dot instead of a NEW label, so the item stays readable","All new-item dots clear when you leave Gear"]],
 ['0.5.15',["Home screen: a smaller, busier arena with things to do right under it","Home rows show a gear upgrade, Forge, Mastery, Talents or Training you can do now","Stats and Cards (Collection) moved to the arena edge","Ring events are a bit tighter to fit the arena"]],
 ['0.5.14',["Menus open as a window over the game; tap the dimmed game or Home to go back","New tabs: Home, Gear, Hero, Mastery","The Forge moved into Gear: tap Upgrade on an item to Upgrade, Evolve or Recalibrate it"]],
 ['0.5.13.2',["Cost labels on buttons (Train, Forge, bag +6) no longer have a dark box behind them"]],
 ['0.5.13.1',["Each bag upgrade adds 6 slots, one full row (rows you already bought count as 6 too)","The bag buy tile just shows +6 and its cost","The NEW tag sits in the top corner, so the item level stays readable"]],
 ['0.5.13',["Mastery is now a star chart: each weapon's path is a constellation over its own nebula","Milestones are stars that light up as your mastery grows","Picks are round orbs with their names, so you can see your build at a glance","The pick card is smaller; Reset is a link at the top"]],
 ['0.5.12',["Talents have a new look: each branch has its colour (Fury orange, Aegis cyan, Fortune gold)","Every talent has an icon; effect talents and capstones get bigger cards","A line down the side fills up as you spend points in a branch","A small gold + shows where your points can go"]],
 ['0.5.11.3',["Calmer Training: one Train button per stat, with a ×1 / Max switch on top (saved)","Your total bonus is the big number on each card"]],
 ['0.5.11.2',["Calmer Forge: slimmer Upgrade, Evolve and Recalibrate buttons","Quieter Equipped and Bag labels, 6 items a row"]],
 ['0.5.11.1',["Calmer Gear tab: no slot labels, a smaller bag header, 6 items a row","Equip best leads; Stats and Collection are icon buttons beside it","Auto-salvage is now in the Salvage screen","★ shows on an item's lines, not on its tile"]],
 ['0.5.11',["New: Collection (Gear › Collection), a card for every item type and rarity","Every item you find lights up its card; better tiers raise it","Claim new cards for Codex levels: +0.5% damage and HP each","Complete a row to win its trophy, a new effect like Aftershock or Echo"]],
 ['0.5.10',["Talents rebuilt: fewer points (one every 10 levels), each one worth more","New effect talents: Combo, Arc lightning, Barrier, Overcharge and Lucky Find","New capstones: Expose (hunter) and Unbreakable (outlast Enrage)","Your talent points come back, and your next reset is free"]],
 ['0.5.9',["Bosses and champions no longer win when their timer runs out","Instead they enrage: +50% damage at once, and +50% more every 5 seconds","Tough heroes (Hammer and shield) can now outlast a boss they used to lose to"]],
 ['0.5.8',["Cleaner screens: less text, one clear number where there were two","Buttons that cost something show the action, with the cost under it","Talents show how many points you have to spend","Very big numbers keep their short form past Qi (Sx, Sp, Oc and on)"]],
 ['0.5.7',["Training is now Strength and Vitality, with no cap and cheaper levels","Every 10 levels a Breakthrough doubles that stat; Max buys as many levels as you can afford","New Talents in the Hero tab: a point at level 10, then one every 5 levels","Three branches (Fury, Aegis, Fortune), each ending in a choice of two capstones","Haste, Precision and Ferocity became talents; the gold you spent on them comes back","Resetting talents is free the first time, then costs gold"]],
 ['0.5.6.1',["Every stage you clear gives 2 Stardust ✦, on stages up to 10 below your best","Time away gives Stardust too: 2 ✦ per stage cleared, shown in the summary","Recalibrate costs 15% less Stardust per Upgrade level of the item"]],
 ['0.5.6',["Recalibrate: raise an item to your best stage's item level, in the Forge tab","Its main stat and substat grow; rolls, ★ lines, tiers, Upgrade level and rarity stay","Recalibrating costs Stardust and gold, more for a bigger level gap","The Forge tab opens on a hub: Upgrade, Evolve or Recalibrate; tap the tab again to go back","The Forge's +1..+5 step is now called Upgrade"]],
 ['0.5.5.2',["Compare: each line's change sits on its own row, in smaller text","Forge, Evolve and Gear now scroll as one list, so the bag is always reachable"]],
 ['0.5.5.1',["Clearer sections and headers in every menu","Forge and Evolve show the gain next to the item, in green"]],
 ['0.5.5',["Evolve: raise an item one rarity, up to Epic, in the Forge tab","Evolving costs Stardust and items of the same slot and rarity","An evolved item keeps its rolls and Forge level and gains a new line","Tap a fodder item to swap it; forged fodder gives Stardust back","Forge and Evolve buttons are now solid purple"]],
 ['0.5.4',["New Forge tab: spend Stardust to raise an item's main stat, up to +5","Salvaging gives Stardust ✦; a forged item gives most of its Stardust back","Forge right from Compare too","Compare shows Power in one small line"]],
 ['0.5.3',["Items now have tiers: gear from each new world is stronger (T2 on Mars, and so on)","A gold ★ marks a top roll on a bonus line","Bonus lines show one decimal, like +4.3% Crit","Compare shows how each stat changes, with one Power number","Gold, XP and drop chance lines are gone; Epics and rolls are tuned to match","Avg item level shows under your hero"]],
 ['0.5.2',["A bigger arena: the empty skills row and the stage arrows are gone; use the Map to change stage","Auto-push is now a small toggle on the stage panel (cyan when on)","Salvage: selected items get a red edge and a ✓ inside the tile"]],
 ['0.5.1',["Gear tab redone: a bigger bag, and tapping a slot lists every item that fits, best first","Tap an item to compare it side by side with what you wear, with your new stats","New Sort & filter and Auto-salvage sheets; Auto-salvage can now skip items close to your level","On a PC the gear tab opens wide, with the bag next to Leo","Map: tap a planet to land on it. Settings: Copy run stats, to share your run"]],
 ['0.5.0',["Equipment update, part 1: six slots. Leo can now wear armour, a helmet, boots and a ring","Every item has a main stat and a substat; armour reduces the damage you take","A Power number sums up how strong you are, and every item shows how much it would change it","Equip best puts on your strongest items in one tap","Stats moved to Gear › Stats","Two-handed weapons now roll an extra bonus line instead of extra HP"]],
 ['0.4.9991',["New: a map of the Solar System. Tap MAP to see your world, its chapters and every stage","Jump to any stage you've reached from the map","Zoom out to see all eight worlds and how far you've come"]],
 ['0.4.999',["Salvaging gear now pays as well late in the game as early on","Sunder, Guardbreaker and Executioner hit bosses harder","Your previous save is kept as a backup before each update (Settings → Restore previous save)"]],
 ['0.4.998',["New: elite enemies: bigger, tougher, glowing, and they drop better loot","New: a champion guards stage 5 of every chapter. Beat it within 20 seconds","Bleed damage now shows as numbers","Stages take a bit longer to fill","Enemies no longer flash red markers before they arrive"]],
 ['0.4.997',["Every mastery milestone is now a real choice: one pick for clearing packs, one for bosses","New picks: Focus, Giant Slayer (Greatsword) and Shockwave (Hammer); Earthquake now comes at Hammer level 5","Bleed stacks up to 3 times; Guardbreaker and Executioner hit bosses harder","The Hammer hits 14% harder","Changed picks were reset: choose again at the highlighted milestones"]],
 ['0.4.996',["Fixed: the arena could turn black with smeared trails on phones after switching apps"]],
 ['0.4.995',["Stages now fill a threat meter: tougher enemies fill it more","Enemies keep coming in a steady stream instead of waves with pauses","New: enemies charge in a column from one side"]],
 ['0.4.992',["Each world now spans 5 chapters, every one a new place","Earth goes from the city to a night forest, desert, frozen tundra and a launch site","Mars goes from red dunes to Valles Marineris, the polar cap, Olympus Mons and Phobos","Stages have new names: chapter 7 is now Mars 2","A banner greets you in each new chapter, and every fifth boss is a World Boss"]],
 ['0.4.991',["New name: Space IDLE!","Install it: add the game to your home screen and play offline","New home: kaynapse.github.io/SpaceIDLE","Moving to the new address? Bring your progress with ⚙ Settings › Copy code","Leo holds his greatsword in both hands"]],
 ['0.4.99',["Hits feel heavier: impact sparks, screen shake and freeze frames on big hits","Bosses you haven't beaten get an entrance (tap to skip)","Enemies burst into pixels; the arena's edges glow red when Leo is low on HP","New Screen effects switch in ⚙ Settings"]],
 ['0.4.98',["Enemies appear and walk on the ground, not on the skyline"]],
 ['0.4.97',["New holo look: sci-fi panels, condensed fonts, cleaner icons","Mars ground is darker, so its enemies stand out","Gameplay is unchanged"]],
 ['0.4.96',["Pixel art: Leo the lion is your hero, with his greatsword or hammer and shield","Ten aliens replace the circles; their colours change in chapters 5 and 8","Fight on Earth and Mars, in turn each chapter","Bosses have names: The Overseer and the Olympus Wyrm","Pixel icons for your gear","Gameplay is unchanged"]],
 ['0.4.95',["New look: the game now takes place in space, with a starry background, glass panels, new fonts and chunky filled icons","Rare and Epic finds, and the While you were away summary, get a carved gold frame","Brighter rarity colours and damage numbers","Gameplay is unchanged"]],
 ['0.4.94',["Later chapters are gentler: enemies and bosses gain less HP and damage from one chapter to the next","The chapter 7 boss can now be beaten after normal play instead of many retries"]],
 ['0.4.92',["Sound! Hits, crits, kills, loot, level ups, bosses and buttons all make cheerful little noises","Volume slider in ⚙ Settings (starts at 60%)","Enemies flash white when you hit them, brighter on crits","Blocking makes a soft shield clink"]],
 ['0.4.91',["Mastery is a tree of icons: tap one to read it, then choose it","How to play is six short topics, one open at a time","Settings is cleaner: Sound switch (for later), Auto-salvage, save status with how long ago it saved","The While you were away summary shows gold, levels, enemies, mastery and the items you found by rarity"]],
 ['0.4.9.9',["Hero › Stats is grouped into Offense, Defense and Bonuses, with one big tile per stat","Tap a stat to see how much comes from your gear","Damage per second now counts crits (same number as on item cards)","Training: each upgrade is a card showing its level and total bonus; gold button when you can afford it"]],
 ['0.4.9.8',["A one-time warning when your progress is only saved in this browser, plus a ⚠ Device only tag in ⚙ Settings","Copy code in ⚙ Settings gives you your whole save as text to keep as a backup","Load code brings a save back, in this or another browser"]],
 ['0.4.9.7',["Calmer rarity colours on items, cards, messages and loot orbs","Item tiles: dark with a rarity strip; NEW tag on items you haven't opened","Item card closes with a round ✕ (or tap outside)","How to play moved into ⚙ Settings; new cog icon"]],
 ['0.4.9.6',["Rare and Epic orbs glow where they dropped for a moment before flying to you","Epic drops flash the arena again"]],
 ['0.4.9.5',["Loot beams and the Epic flash are gone: drops are just orbs now","Item found messages now show at the top of the arena, under the boss bar"]],
 ['0.4.9.4',["Loot beams are softer: a dimmer cone that widens upward","Rare and Epic beams are now the same height"]],
 ['0.4.9.3',["Drops now fly to your hero as a glowing orb in the item's rarity colour","Rare and Epic drops light a pillar first; Epics also flash the arena","Auto-salvaged drops turn into gold on landing","Reduced motion setting: just a ring on the hero"]],
 ['0.4.9.2',["Buy more bag space: +5 slots at a time, up to 80, from the Gear tab","Bag count turns red when full (new drops get salvaged)","Gold ▲ on the Gear tab when you can afford more bag space"]],
 ['0.4.9.1',["What's new panel in ⚙ Settings (this one)","A gold dot on ⚙ means there are notes you haven't read"]],
 ['0.4.9',['Gear is a grid now; tap any item for its card','Salvage mode: select items, salvage with one tap','New items have a ring until you open them','Stats show what is base and what comes from gear','Swapping gear no longer heals you','Auto-salvage moved to ⚙ Settings']],
 ['0.4.8',['Menus slide up over the arena; the fight keeps running','Combat strip on top of menus: HP, progress, boss HP and timer','Close a menu with its tab, ✕, a tap on the strip or a swipe down']],
 ['0.4.7',['Full-screen arena, everything about 1.5× bigger','New HUD: big HP bar, action row, icon nav','Boss banner with name, HP and timer','Fewer, cleaner damage numbers']],
 ['0.4.6',['Gold ▲ when a training upgrade becomes affordable','Lock items to protect them from salvage','Epics drop locked and always fit in the bag']],
 ['0.4.5',['Nothing scrolls sideways on phones']],
 ['0.4.4',['One-screen layout: the page never scrolls']],
 ['0.4.3',['Boss fights last longer; the timer matters','Bosses bring at most 3 other enemies','Waves overlap, so the arena never empties']],
 ['0.4.2',['New wave patterns: pincers, rings and swarm bursts','Red markers warn before rings and swarms']],
 ['0.4.1',['New enemies: rushers, brutes and swarmers']],
 ['0.4.0',['Offline progress counts up to 24 hours','Bosses must be beaten within 60 seconds']]];
