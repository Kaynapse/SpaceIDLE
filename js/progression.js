// XP, mastery, item drops and offline progress.
'use strict';

// ================= PROGRESSION =================
// Scholar adds to all XP and mastery XP (also offline). A level that brings a talent point says so.
function addXp(a){S.xp+=a*(1+talent('xp'));const l0=S.level;while(S.xp>=xpNeed(S.level)){S.xp-=xpNeed(S.level);S.level++;
 toast(talentPts()>talentPts(S.level-1)?`Player level ${S.level}: talent point!`:`Player level ${S.level}`);dirty();}if(S.level>l0)play('levelUp');}
// Stardust from stages can be fractional with talents: the part below 1 waits for the next stage (runtime only)
function gainDust(x){R.dustC=(R.dustC||0)+x;const n=Math.floor(R.dustC+1e-9);R.dustC-=n;S.dust+=n;}
function addMastery(p,a){const m=S.mastery[p];m.xp+=a*(1+talent('xp'));
 while(m.xp>=mNeed(m.lvl)){m.xp-=mNeed(m.lvl);m.lvl++;
  if(msFor(p).includes(m.lvl))toast(`${PATHS[p].n} mastery ${m.lvl}: choose a mutation!`);dirty();}}
function pendingPicks(){let n=0;for(const p in PATHS)for(const ms of msFor(p))if(S.mastery[p].lvl>=ms&&!S.picks[p][ms])n++;return n;}
function rollRarity(luck){let best=0;for(let k=0;k<(luck?2:1);k++){let r=Math.random()*100,acc=0;
 for(let j=0;j<RAR.length;j++){acc+=RAR[j].w;if(r<acc){best=Math.max(best,j);break;}}}return best;}
// Auto-salvage: a new drop of a rarity that is switched on, and (with the item level filter) at least that many levels below what you
// wear in its slot, is salvaged at once; an upgrade (▲) never is. A full bag turns drops into gold too; an Epic still goes in past the cap.
function autoSalvHit(it){if(!S.autoSalvR[it.rar])return false;const L=S.autoSalvL,cur=S.equip[it.slot];
 if(L&&!(cur&&it.ilvl<=cur.ilvl-L))return false;return compare(it).score<=UPGRADE_MIN;}
// Salvaging pays gold and Stardust (salvageDust: by rarity, plus most of what was spent forging it)
function salvage(it){S.gold+=salvageGold(it.ilvl,it.rar);S.dust+=salvageDust(it);}
// Evolve: an item's fodder (picked by hand first, then the lowest item levels, skipping ★ and forged items), its price after fodder refunds, and the step
const evoOk=(it,x)=>x.slot===it.slot&&x.rar===it.rar&&x.id!==it.id&&!x.locked&&S.inv.includes(x);
function evoFodder(it){const c=EVOLVE.cost[it.rar];if(!c)return[];
 const hand=(R.fod?.id===it.id?R.fod.ids:[]).map(findItem).filter(x=>x&&evoOk(it,x)),rest=S.inv.filter(x=>evoOk(it,x)&&!hand.includes(x)&&!x.forge&&!hasStar(x)).sort((a,b)=>a.ilvl-b.ilvl);
 return [...hand,...rest].slice(0,c[0]);}
const evoRefund=fod=>fod.reduce((a,x)=>a+Math.floor(FORGE.refund*forgeSpent(x.forge||0)),0),evoPrice=(it,fod)=>EVOLVE.cost[it.rar][1]-evoRefund(fod);
function evolve(it){const c=EVOLVE.cost[it.rar],fod=evoFodder(it);if(!c||fod.length<c[0])return false;const p=evoPrice(it,fod);if(S.dust<p)return false;
 S.dust-=p;S.inv=S.inv.filter(x=>!fod.includes(x));
 const sl=SLOT[it.slot],r=it.rar,have=new Set(it.lines.map(l=>l.key)),pool=sl.pool.filter(k=>!have.has(k));
 it.main*=RAR[r+1].m/RAR[r].m;if(sl.subR)it.sub*=sl.subR[r+1]/sl.subR[r];
 if(pool.length)it.lines.push({key:pool[Math.random()*pool.length|0],roll:Math.random()*EVOLVE.lineMax,tier:tierAt(it.ilvl)});
 it.rar=r+1;if(it.rar===RAR.length-1)it.locked=true;codexAdd(it);return true;}// an evolved Epic is locked, like a dropped one
// Recalibrate: the level an item would reach, the cost, the item as it would be after, and the step
const recalGap=it=>Math.max(0,Math.max(0,S.best)-it.ilvl),recalCost=it=>{const g=recalGap(it),t=it.ilvl+g;return{d:Math.ceil(RECAL.dust*g*(1-RECAL.forgeOff*(it.forge||0))),g:Math.round(RECAL.gold*g*salvageGold(t,it.rar))};};
function recalTo(it){const sl=SLOT[it.slot],g=recalGap(it),t=it.ilvl+g;if(!g)return{...it};
 return{...it,ilvl:t,main:sl.mainScale==='flat'?it.main:it.main*itemGrowth(t)/itemGrowth(it.ilvl),
  sub:sl.subR?Math.max(it.sub,Math.min(it.sub*(1+RECAL.subStep*g),sl.subR[it.rar]*(1+MAIN_ROLL)*(1+RECAL.subCap))):it.sub};}
function recalibrate(it){const g=recalGap(it),c=recalCost(it);if(!g||S.dust<c.d||S.gold<c.g)return false;
 S.dust-=c.d;S.gold-=c.g;R.spent=(R.spent||0)+c.g;const n=recalTo(it);it.ilvl=n.ilvl;it.main=n.main;it.sub=n.sub;return true;}
function giveItem(it){if(autoSalvHit(it)||(S.inv.length>=invCap()&&it.rar<3)){salvage(it);return false;}it.fresh=true;S.inv.push(it);return true;}// fresh = new, until its card is opened
function dropItem(i,boss,x,y,n){const it=makeItem(rollKind(),i,rollRarity(boss));codexAdd(it);
 const kept=giveItem(it);if(kept&&it.rar>=2)toast(' found!',true,`${RAR[it.rar].n} ${KIND_NAME[it.kind]}`,RAR[it.rar].t);lootFx(it,kept,x,y,n);if(panelShown()&&tab==='gear')dirty();}

// ================= OFFLINE =================
function applyOffline(sec){sec=Math.min(sec,OFFLINE_CAP_S);if(sec<60)return;
 const i=Math.max(0,S.best),st=stats(),eff=Math.min(1,OFFLINE_EFF+talent('offline')),dps=st.dmg*st.aps*(1+st.crit*(st.critMult-1))*eff,away=1+talent('away');
 const threat=Math.floor(Math.min(dps/enemyHp(i),OFFLINE_MAX_TPS*eff/OFFLINE_EFF)*sec);// offline talents raise the cap too, which most heroes reachif(threat<1)return;// each threat pays what one grunt does
 const g=threat*goldFor(i)*(1+talent('gold'))*away,lv0=S.level,wk=S.equip.weapon.kind,m0={...Object.fromEntries(Object.keys(PATHS).map(p=>[p,S.mastery[p].lvl]))};
 const dust=Math.floor(Math.floor(threat/STAGE_THREAT)*CLEAR_DUST.dust*(1+talent('dust'))*away);R.quiet=true;S.gold+=g;S.dust+=dust;addXp(threat*xpFor(i));addMastery(wk,threat*4);if(!twoHanded())addMastery('shield',threat*0.5);
 const kept=RAR.map(()=>0);let salv=0,salvG=0,salvD=0;const n=Math.min(Math.round(threat*DROP_CHANCE),60);
 for(let k=0;k<n;k++){const it=makeItem(rollKind(),i,rollRarity(false));if(giveItem(it))kept[it.rar]++;else{salv++;salvG+=salvageGold(it.ilvl,it.rar);salvD+=salvageDust(it);}}
 R.quiet=false;const h=Math.floor(sec/3600),mn=Math.floor(sec%3600/60),mg=p=>S.mastery[p].lvl-m0[p];
 const tile=(v,l,c='')=>`<div class="stile plain${c}"><span class="sv">${v}</span><span class="sl">${l}</span></div>`;
 const chips=kept.map((c,r)=>c?`<span class="rchip" style="--rc:${RAR[r].c};color:${RAR[r].t}">${c} ${RAR[r].n}</span>`:'').reverse().join('')
  +(salv?`<span class="rchip">${salv} salvaged · +${fmt(salvG)} g · +${fmt(salvD)} ✦</span>`:'');
 showModal(`<div class="offh"><p class="sgrp">While you were away</p><h2 class="offt">${h}h ${mn}m</h2>
   <p class="small">Farming ${stageLabel(i)} at ${Math.round(eff*100)}%${sec>=OFFLINE_CAP_S?` · ${OFFLINE_CAP_S/3600}h cap reached`:''}</p></div>
  <div class="sgrid">${tile('+'+fmt(g),'Gold',' gold')}${tile('+'+fmt(dust)+' ✦','Stardust',' dust')}${tile('+'+(S.level-lv0),`Levels (now ${S.level})`)}${tile(fmt(threat),'Enemies defeated')}
   ${tile('+'+mg(wk),`${PATHS[wk].n} mastery (now ${S.mastery[wk].lvl})${wk!=='shield'&&mg('shield')?` · Shield +${mg('shield')}`:''}`,' wide')}</div>
  <div class="offitems"><p class="sgrp">Items found · ${n}</p>${n?`<div class="rchips">${chips}</div>`:''}</div>
  <button class="btn gold collect" data-a="closeModal">Collect</button>`,'scard offline','var(--gold)');
 R.hero.hp=stats().hp;resetStage();dirty();}


// ================= RUN STATS =================
// Settings › Copy run stats: a plain-text summary of this run for sharing balance feedback. Reading it changes nothing in the save.
// Gold per minute comes from a sample of gold earned (gold + what was spent) taken once a minute while the page is open.
function sampleGold(){const t=S.runStats.playT;if(t-(R.gT??-60)<60)return;R.gT=t;(R.gl=R.gl||[]).push([t,S.gold+(R.spent||0)]);if(R.gl.length>11)R.gl.shift();}
const hm=s=>`${Math.floor(s/3600)}h${String(Math.floor(s%3600/60)).padStart(2,'0')}m`;
function runStatsText(){const rs=S.runStats,st=stats(),w=S.equip.weapon,best=Math.max(0,S.best),top=chap(best)+1,chs=[...Array(top)].map((_,i)=>i+1);
 const picks=p=>msFor(p).filter(ms=>S.picks[p][ms]).map(ms=>MUT[p][ms].find(o=>o[0]===S.picks[p][ms])[1]);
 const mut=[...picks(w.kind),...(twoHanded()?[]:picks('shield'))];
 const pb=powerBuckets(),lg=pb.buckets.map(b=>Math.max(0,Math.log(b.mult))),sum=lg.reduce((a,b)=>a+b,0)||1;
 const RS=['Com','Unc','Rare','Epic'],gear=SLOTS.map(s=>{const it=S.equip[s.id],n=it?(it.lines||[]).length:0;
  return `${s.n[0]} ${it?`${RS[it.rar]} iL${it.ilvl}${n?'+'+n:''}`:'empty'}`;}).join(' · ');
 const g=R.gl||[],gm=g.length>1?(g[g.length-1][1]-g[0][1])/((g[g.length-1][0]-g[0][0])/60):null;
 return [`${GAME_NAME} v${VERSION} · save v${S.v} · played ${hm(rs.playT)}`,
  `Best: ${stageLabel(best)} (idx ${best}) · Now: ${stageLabel(stageIdx())}`,
  `Weapon: ${WEP[w.kind].n}${twoHanded()?'':' + shield'} · Mastery: ${mut.join(', ')||'none'}`,
  `Power ${Math.round(powerOf(st)).toLocaleString('en-US')} · ${pb.buckets.map((b,i)=>`${BUCKETS.find(x=>x.id===b.id).n.toLowerCase()} ${Math.round(lg[i]/sum*100)}%`).join(' / ')}`,
  `Gear: ${gear}`,
  `Boss times (min): ${chs.filter(c=>rs.bossT[c]!=null).map(c=>`${c}:${Math.round(rs.bossT[c]/60)}`).join(' ')||'none yet'}`,
  `Deaths: total ${Object.values(rs.deaths).reduce((a,b)=>a+b,0)} · per chapter ${chs.map(c=>`${c}:${rs.deaths[c]||0}`).join(' ')}`,
  `Gold/min last 10 min: ${gm==null?'n/a':fmt(Math.max(0,gm))} · Screen ${innerWidth}x${innerHeight} @${+devicePixelRatio.toFixed(2)}x`].join('\n').slice(0,2000);}
