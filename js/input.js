// Buttons and taps: training, talents, mutation picks, gear actions, settings.
'use strict';
// One Training level, if there is the gold for it; a level that brings a Breakthrough says so
function buyTrain(k){const l=S.training[k],c=trainCost(k,l);if(S.gold<c)return false;S.gold-=c;R.spent=(R.spent||0)+c;S.training[k]=l+1;
 if((l+1)%BRK.every===0)toast(`${TRAIN[k].n} Breakthrough ${(l+1)/BRK.every}: ${TRAIN[k].stat} ×${BRK.mult}`);return true;}

// ================= INPUT =================
let wipeArmed=0;
function onAction(el){const a=el.dataset.a;
 if(a.startsWith('map')){mapAction(el);return;}// map.js
 if(a.startsWith('anom')||a==='imprint'){anomAction(el);return;}// anomaly.js
 if(a==='test'){toggleTest();saveGame();return;}
 if(a==='train'){let n=0;while(n<(S.buyMax?1000:1)&&buyTrain(el.dataset.k))n++;if(n)play('buy');}// ×1 or Max (the switch on top)
 else if(a==='cast'){if(R.skHeld){R.skHeld=false;return;}castSkill();return;}// a hold showed the tip instead
 else if(a==='autoSkill'){S.autoSkill=!S.autoSkill;saveGame();dirty();return;}
 else if(a==='buyMode'){S.buyMax=el.dataset.k==='max';dirty();return;}
 else if(a==='talent'){const x=TALENTS.find(y=>y.id===el.dataset.id);if(!x||!canRank(x))return;S.talents[x.id]=(S.talents[x.id]||0)+1;play('mutation');if(x.t===4)toast(`Capstone chosen: ${x.n}`);}
 else if(a==='tbranch'){R.tb=el.dataset.k;dirty();return;}
 else if(a==='respec'){const c=respecCost();if(!talentSpent()||S.gold<c)return;S.gold-=c;R.spent=(R.spent||0)+c;S.talents={};S.respecs++;toast(`Talents reset: ${talentPts()} points to spend`);}
 else if(a==='pick'){const {p,ms,id}=el.dataset;if(mutState(p,+ms,id)!=='avail')return;S.picks[p][ms]=id;play('mutation');toast('Mutation chosen: '+MUT[p][ms].find(x=>x[0]===id)[1]);}
 else if(a==='mut'){R.mutSel={p:el.dataset.p,ms:+el.dataset.ms,id:el.dataset.id};dirty();return;}
 else if(a==='resetPicks'){S.picks[el.dataset.p]={};R.mutSel=null;toast(PATHS[el.dataset.p].n+' picks reset');}
 else if(a==='equip'){const it=S.inv.find(x=>x.id===el.dataset.id);if(!it)return;wear(it);R.gs=[{v:'slot',k:it.slot}];}// swapping never heals; back to the slot panel
 else if(a==='equipBest'){const r=equipBest();toast(r.n?`Equipped ${r.n} item${r.n>1?'s':''} (+${fmt(Math.round(r.gain))} Power)`:'Already wearing your best');}
 else if(a==='gearView'){if(el.closest('#frame')){tab='gear';if(!WIDE_MQ.matches)panelOpen=true;}R.gearView=el.dataset.k||null;showTabs();return;}// Stats / Cards on the arena edge open them in Gear
 else if(a==='openTab'){tab=el.dataset.k;if(el.dataset.sub)R.sub={...R.sub,[tab]:el.dataset.sub};if(!WIDE_MQ.matches)panelOpen=true;showTabs();return;}// a Home row
 else if(a==='claim'){const n=codexNew();if(!n)return;const t0=Object.keys(TROPHY).filter(trophy);codexClaim();play('buy');
  const t1=Object.keys(TROPHY).filter(k=>trophy(k)&&!t0.includes(k));toast(t1.length?`Trophy: ${t1.map(k=>TROPHY[k].n).join(', ')}`:`Codex +${n}`);}
 else if(a==='salv'){const i=S.inv.findIndex(x=>x.id===el.dataset.id);if(i>=0&&!S.inv[i].locked){salvage(S.inv[i]);S.inv.splice(i,1);}}
 else if(a==='forge'){const it=findItem(el.dataset.id),f=it?.forge||0;if(!it||f>=FORGE.max||S.dust<FORGE.cost[f])return;S.dust-=FORGE.cost[f];it.forge=f+1;play('buy');}
 else if(a==='fsel'){R.fsel=el.dataset.id;R.fswap=null;dirty();return;}
 else if(a==='toForge'){R.fsel=el.dataset.id;R.fmode='forge';R.fswap=null;R.gs=null;tab='forge';showTabs();return;}// an item's Upgrade button
 else if(a==='toGear'){tab='gear';showTabs();return;}
 else if(a==='fmode'){R.fmode=el.dataset.k;R.fswap=null;dirty();return;}
 else if(a==='fswap'){const i=+el.dataset.i;R.fswap=R.fswap===i?null:i;dirty();return;}// tap a fodder tile, then a bag item to swap it in
 else if(a==='fpick'){const it=findItem(R.fsel)||S.equip.weapon,x=findItem(el.dataset.id),ids=evoFodder(it).map(y=>y.id);
  if(!x||R.fswap==null||!evoOk(it,x)||ids.includes(x.id))return;ids[R.fswap]=x.id;R.fod={id:it.id,ids:ids.filter(Boolean)};R.fswap=null;dirty();return;}
 else if(a==='recal'){const it=findItem(el.dataset.id);if(!it||!recalibrate(it))return;play('buy');toast(`Recalibrated: ${itemName(it)} iL ${it.ilvl}`);}
 else if(a==='evolve'){const it=findItem(el.dataset.id);if(!it||!evolve(it))return;R.fod=null;R.fswap=null;play('buy');toast(`Evolved: ${itemName(it)}`);}// Compare closes itself once its item is gone (renderGs)
 else if(a==='lock'){const it=findItem(el.dataset.id);if(it){it.locked=!it.locked;if(R.salv)R.salv.delete(it.id);}}
 else if(a==='buyBag'){const c=bagCost();if(S.bagRows>=BAG.maxRows||S.gold<c)return;S.gold-=c;R.spent=(R.spent||0)+c;S.bagRows++;play('buy');toast(`Bag expanded to ${invCap()} slots`);}
 // Gear sheets (ui.js renderGs): slot panel, Compare, Sort & filter, Auto-salvage
 else if(a==='gearClose'){tab='hero';showTabs();return;}// wide screens: back to the fight
 else if(a==='slot'){R.gs=[{v:'slot',k:el.dataset.k}];dirty();return;}
 else if(a==='cmp'){const it=findItem(el.dataset.id);if(!it)return;if(it.fresh){delete it.fresh;saveGame();}const v={v:'cmp',id:it.id,from:el.dataset.from||'bag'};
  R.gs=v.from==='slot'&&R.gs?[...R.gs,v]:[v];dirty();return;}
 else if(a==='gsBack'){R.gs?.pop();dirty();return;}
 else if(a==='gsClose'){R.gs=null;dirty();return;}
 else if(a==='gsSort'){R.gs=[...(R.gs||[]),{v:'sort'}];dirty();return;}
 else if(a==='gsAuto'){$('settings').classList.remove('show');R.gs=[{v:'auto'}];dirty();return;}
 else if(a==='bagSort'){S.bagSort=el.dataset.k;}
 else if(a==='bagSlot'){S.bagSlot=el.dataset.k;}
 else if(a==='bagRar'){const i=+el.dataset.k;S.bagRar[i]=!S.bagRar[i];}
 else if(a==='asR'){const i=+el.dataset.k;S.autoSalvR[i]=!S.autoSalvR[i];toast(S.autoSalvR.some(Boolean)?'Auto-salvage: '+autoLabel():'Auto-salvage off');}
 else if(a==='asL'){S.autoSalvL=+el.dataset.k;}
 else if(a==='runStats'){copyRunStats();return;}
 else if(a==='stat'){R.statOpen=R.statOpen===el.dataset.k?null:el.dataset.k;dirty();return;}// one breakdown open at a time
 // Salvage mode: tap tiles or quick chips to select, then the red button salvages right away (it is the confirmation)
 else if(a==='salvMode'){R.salv=new Set();showTabs();return;}
 else if(a==='salvCancel'){R.salv=null;showTabs();return;}
 else if(a==='salvSel'){const it=findItem(el.dataset.id);if(!R.salv||!it||it.locked)return;R.salv.has(it.id)?R.salv.delete(it.id):R.salv.add(it.id);dirty();return;}
 else if(a==='salvChip'){if(!R.salv)return;const k=el.dataset.k;if(k==='x')R.salv.clear();
  else{const g=salvGroup(k),on=salvChipOn(k);for(const it of g)on?R.salv.delete(it.id):R.salv.add(it.id);}dirty();return;}
 else if(a==='salvDo'){if(!R.salv)return;const {list,gold,dust}=salvPicked();if(!list.length)return;const ids=new Set(list.map(it=>it.id));
  list.forEach(salvage);S.inv=S.inv.filter(it=>!ids.has(it.id));R.salv=null;showTabs();toast(`Salvaged ${list.length} item${list.length>1?'s':''} for ${fmt(gold)} g · ${fmt(dust)} ✦`);}
 else if(a==='wipe'){if(Date.now()-wipeArmed<3000){wipeGame();S=newState();R.anom=null;R.hero.hp=stats().hp;resetStage();saveGame();cloudSave(true);toast('Save reset');}
  else{wipeArmed=Date.now();toast('Tap Reset save again within 3s to confirm');return;}}
 else if(a==='closeSheet'){closeSheet();return;}
 else if(a==='help'){$('settings').classList.remove('show');showModal(HELP_HTML,'scard help');return;}
 else if(a==='helpTopic'){helpTopic(el.dataset.k);return;}
 else if(a==='helpBack'){$('modal').classList.remove('show');syncSettings();$('settings').classList.add('show');return;}
 else if(a==='sub'){R.sub={...R.sub,[el.dataset.t||tab]:el.dataset.k};dirty();return;}
 else if(a==='settings'){syncSettings();$('settings').classList.add('show');return;}
 else if(a==='sound'){S.sound=!S.sound;syncSettings();}// stored only: there is no sound yet
 else if(a==='fx'){S.fx=!S.fx;syncSettings();}
 else if(a==='notes'){$('settings').classList.remove('show');showNotes();return;}
 else if(a==='closeSettings'){$('settings').classList.remove('show');return;}
 else if(a==='pickSave'){$('modal').classList.remove('show');const r=R.pickRes;R.pickRes=null;if(r)r(el.dataset.k);return;}
 else if(a==='save'){manualSave();return;}
 else if(a==='codeCopy'){$('settings').classList.remove('show');copySaveCode();return;}
 else if(a==='codeLoad'){$('settings').classList.remove('show');askSaveCode();return;}
 else if(a==='codeRead'){checkSaveCode();return;}
 else if(a==='codeDo'){loadSaveCode();return;}
 else if(a==='restoreAsk'){$('settings').classList.remove('show');askRestore();return;}
 else if(a==='restoreDo'){restoreBackup();return;}
 else if(a==='deviceOk'){deviceOnlySeen();$('modal').classList.remove('show');return;}
 else if(a==='update'){applyUpdate();return;}
 else if(a==='install'){installApp();return;}
 else if(a==='closeModal'){R.codeSave=null;$('modal').classList.remove('show');return;}
 saveGame();dirty();}
document.addEventListener('click',e=>{if(e.target.id==='gsheet'){R.gs=null;dirty();return;}// a tap outside a gear sheet closes it
 const el=e.target.closest('[data-a]');if(el){if(!['train','talent','buyBag','pick'].includes(el.dataset.a))play('tap');onAction(el);}});// those three have their own sound
for(const t of document.querySelectorAll('.tab[data-tab]'))t.addEventListener('click',()=>{play('tap');
 const k=t.dataset.tab;
 if(!WIDE_MQ.matches)panelOpen=!(panelOpen&&tab===k);tab=k;showTabs();});
// Volume slider: live while dragging, with a short preview sound (rate-limited); saved when let go
$('volume').addEventListener('input',e=>{S.volume=+e.target.value/100;$('volv').textContent=e.target.value+'%';play('clear');});
$('volume').addEventListener('change',()=>saveGame());
$('push').addEventListener('click',()=>{play('tap');S.autoPush=!S.autoPush;saveGame();});

// Menu window: a tap on the dimmed game around it returns to the fight; swipe down to close.
$('game').addEventListener('click',e=>{if(e.target===$('game')&&panelOpen&&!WIDE_MQ.matches)closeSheet();});
// A swipe may start on the handle, the header, or the list once it is scrolled to the top (so scrolling a long list never closes it by accident).
{const sh=$('sheet');let y0=0,ok=false,drag=false,dy=0;
 sh.addEventListener('touchstart',e=>{const sc=e.target.closest('.scroll');y0=e.touches[0].clientY;dy=0;drag=false;
  ok=panelOpen&&!WIDE_MQ.matches&&(!sc||sc.scrollTop<=0);},{passive:true});
 sh.addEventListener('touchmove',e=>{if(!ok)return;dy=e.touches[0].clientY-y0;
  if(!drag){if(dy<-4){ok=false;return;}if(dy>8){drag=true;sh.style.transition='none';}}
  if(drag){e.preventDefault();sh.style.transform=`translateY(${Math.max(0,dy)}px)`;}},{passive:false});
 sh.addEventListener('touchend',()=>{if(!drag)return;drag=false;sh.style.transition=sh.style.transform='';if(dy>70)closeSheet();});
 sh.addEventListener('touchcancel',()=>{drag=false;sh.style.transition=sh.style.transform='';});}
// Skill button (v0.5.18.2): hold it SKILL_HOLD s for a tip (name, what it does, damage) instead of casting; letting go or sliding off hides it
{const b=$('skb'),tip=$('sktip');let t=0;const off=()=>{clearTimeout(t);tip.hidden=true;};
 b.addEventListener('pointerdown',()=>{R.skHeld=false;clearTimeout(t);t=setTimeout(()=>{const K=skillOf();if(!K)return;R.skHeld=true;
  tip.innerHTML=`<b>${K.n}</b><span>${K.d}</span><small>${Math.round(K.mult*100)}% damage</small>`;tip.hidden=false;},SKILL_HOLD*1000);});
 for(const ev of ['pointerup','pointercancel','pointerleave'])b.addEventListener(ev,off);
 b.addEventListener('contextmenu',e=>e.preventDefault());}// no long-press menu on phones
