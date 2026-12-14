// HUD, Hero / Mastery / Gear panels, item comparison, toasts and modals.
'use strict';

// ================= UI =================
const $=id=>document.getElementById(id);
function fmt(n){if(n<1000)return n<10&&n%1?n.toFixed(1):String(Math.floor(n));let i=-1;while(n>=1000&&i<NUM_SUFFIX.length-1){n/=1000;i++;}if(n>=1000)return (n*1000**(i+1)).toExponential(2).replace('+','');return n.toFixed(n<10?2:n<100?1:0)+NUM_SUFFIX[i];}
const bagLabel=()=>`${fmt(bagCost()).replace(/(\.\d*?)0+(?=[A-Z])/,'$1').replace(/\.(?=[A-Z])/,'')} g`;// 8.00K -> 8K
function toast(t,top,name,nc){if(R.quiet)return;const box=$(top?'ltoasts':'toasts');while(box.children.length>=3)box.firstChild.remove();const d=document.createElement('div');d.className='toast'+(top?' prize':'');if(top&&nc)d.style.setProperty('--rr',nc);
 if(name){const b=document.createElement('b');b.textContent=name;b.style.color=nc;d.append(b,t);}else d.textContent=t;box.appendChild(d);setTimeout(()=>d.remove(),3000);placeTopToasts();}
// Toasts sit at the top of the arena, under the boss banner when one shows: item-found ones first, plain ones under them (since
// v0.5.18.1; at the screen bottom they hid the Home rows). While a menu window is open on a phone, item-found ones stay at its top
// and plain ones go to the bottom, above the tabs, so the window's header and tabs stay readable.
function placeTopToasts(){const sheet=panelOpen&&!WIDE_MQ.matches,ref=$('frame').getBoundingClientRect(),w=ref.width-(sheet?16:72)+'px';// clear of the MAP button
 let y=(sheet||$('bossui').hidden?ref.top:$('bossui').getBoundingClientRect().bottom)+6;
 for(const box of [$('ltoasts'),$('toasts')]){if(!box.firstChild)continue;const low=sheet&&box.id==='toasts';
  box.style.top=(low?document.querySelector('.tabs').getBoundingClientRect().top-box.offsetHeight-8:y)+'px';box.style.left=ref.left+8+'px';box.style.width=w;
  if(!low)y+=box.offsetHeight+6;}}
// prize = the edge and glow colour of a reward moment (a rarity colour, or gold); plain cyan edge without it
function showModal(html,cls='',prize=''){const c=$('mcard'),w=c.parentNode;c.className='card '+cls;w.className='mwrap'+(prize?' prize':'');w.style.cssText=prize?'--rr:'+prize:'';c.innerHTML=html;$('modal').classList.add('show');}
let tab='hero',isDirty=true;const dirty=()=>{isDirty=true;};
// Phones: a tab opens its menu as a window over the dimmed game (the fight keeps running underneath); the same tab, Home, ✕,
// a tap on the dimmed game or a swipe down closes it. Wide screens: the menu is the right-hand panel.
const WIDE_MQ=matchMedia('(min-width:820px) and (min-aspect-ratio:1/1)');let panelOpen=false;
const GEARW_MQ=matchMedia('(min-width:900px) and (min-aspect-ratio:1/1)');// the Gear tab goes over the page, two columns (style.css)
const panelShown=()=>panelOpen||WIDE_MQ.matches;
const TAB_TITLE={hero:'Hero',mastery:'Mastery',gear:'Equipment',forge:'Forge'};
const gearTitle=()=>R.salv?'Salvage':R.gearView==='stats'?'Stats':R.gearView==='codex'?'Collection':TAB_TITLE.gear;
function showTabs(){if(tab==='mastery'){tab='hero';R.sub={...R.sub,hero:'mastery'};}// Mastery lives under Hero since v0.5.16
 const on=panelShown(),inGear=on&&(tab==='gear'||tab==='forge');
 if(R.inGear&&!inGear&&S.inv.some(it=>it.fresh)){S.inv.forEach(it=>{delete it.fresh;});saveGame();}R.inGear=inGear;// new-item dots clear when you leave Gear
 $('app').classList.toggle('sheeton',panelOpen&&!WIDE_MQ.matches);$('app').classList.toggle('gearwide',GEARW_MQ.matches&&tab==='gear');if(!(on&&tab==='gear')){R.salv=R.gearView=null;if(R.gs?.[0]?.v!=='auto')R.gs=null;}// gear sheets close with the gear tab
 $('sheettitle').textContent=tab==='gear'?gearTitle():TAB_TITLE[tab];
 const lit=tab==='forge'?'gear':tab;// the Forge opens from an item, so Gear stays lit
 for(const o of document.querySelectorAll('.tab[data-tab]'))o.classList.toggle('act',on&&o.dataset.tab===lit);
 document.querySelector('.tab.homet')?.classList.toggle('act',!on);dirty();}
function closeSheet(){if(!panelOpen)return;panelOpen=false;showTabs();}
// Seconds left on the boss's or the champion's timer, and when it turns red (the last 10 s of a boss, 5 s of a champion)
const fightLeft=()=>isBoss()?R.bossT:R.champ?.e?R.champT:0, urgentAt=()=>isBoss()?10:5;
// The stage meter flashes when an elite dies
function flashMeter(){const b=$('stwrap');b.classList.remove('flash');void b.offsetWidth;b.classList.add('flash');}
WIDE_MQ.addEventListener('change',showTabs);GEARW_MQ.addEventListener('change',showTabs);
const itemName=it=>`${RAR[it.rar].n} ${KIND_NAME[it.kind]}`;
const findItem=id=>S.inv.find(x=>x.id===id)||Object.values(S.equip).find(x=>x?.id===id);
const isEquipped=it=>Object.values(S.equip).includes(it);
// Upgrades in the bag (▲), recomputed only when the bag, equipment, level, training or picks change.
let upKey='',upIds=new Set();
function upgrades(){const k=S.inv.map(i=>i.id).join()+'|'+SLOTS.map(s=>S.equip[s.id]?.id).join()+'|'+S.level+JSON.stringify(S.training)+JSON.stringify(S.picks);
 if(k!==upKey){upKey=k;upIds=new Set(S.inv.filter(it=>compare(it).score>UPGRADE_MIN).map(it=>it.id));}return upIds;}
const isUpgrade=it=>upgrades().has(it.id);
// What gear adds: "base" is the hero with starter gear (same weapon type, Common, iLvl 0, no bonus lines, the 4 other slots empty); gear is the rest.
const baseEquip=()=>starterEquip(S.equip.weapon.kind);
// Chrome icons: thin lines in the colour of the text (index.html draws its own in the same style)
const SVG_LINE='viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="square" stroke-linejoin="miter" aria-hidden="true"';
const UI_ICON={x:'<path d="M6 6l12 12M18 6L6 18"/>',right:'<path d="M9 5l7 7-7 7"/>',left:'<path d="M15 5l-7 7 7 7"/>',sort:'<path d="M8 4v15M4.5 15.5L8 19l3.5-3.5M16 20V5M12.5 8.5L16 5l3.5 3.5"/>'};
const lineIcon=(inner,s=18)=>`<svg width="${s}" height="${s}" ${SVG_LINE}>${inner}</svg>`,uiIcon=k=>lineIcon(UI_ICON[k]);
// Content icons (items, mutations): filled shapes in currentColor with a dark outline from the outer <svg>.
const SVG_OUT='viewBox="0 0 24 24" fill="none" stroke="#14101e" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"';
const ICON={greatsword:'<path d="M14.5 3H21v6.5L9.5 21 3 14.5z" fill="currentColor"/><path d="M8 13l3 3"/>',
 blunt:'<path d="M12.5 10L4 20.5" stroke-width="5.4"/><path d="M12.5 10L4 20.5" stroke="currentColor" stroke-width="2.6"/><rect x="9" y="2.5" width="12.5" height="8" rx="1.8" fill="currentColor"/>',
 shield:'<path d="M12 2.5l8.5 3.2v6.1c0 5.3-3.7 8.5-8.5 9.7-4.8-1.2-8.5-4.4-8.5-9.7V5.7z" fill="currentColor"/>',
 armour:'<path d="M8 3l4 2 4-2 5 3-2 5-2-1v11H7V10l-2 1-2-5z" fill="currentColor"/>',
 helmet:'<path d="M4 15a8 8 0 0 1 16 0v5h-5v-5h-6v5H4z" fill="currentColor"/>',
 boots:'<path d="M7 3h7v10l7 3v5H5V13z" fill="currentColor"/>',
 ring:'<circle cx="12" cy="14.5" r="6" stroke="currentColor" stroke-width="3"/><path d="M9 6l3-3.5L15 6l-3 2.5z" fill="currentColor"/>'};
// Item icons are pixel art (32×32, shown at whole multiples); a kind without one, or one that failed to load, keeps the drawn icon.
const svgIcon=(k,s=30)=>`<svg width="${s}" height="${s}" ${SVG_OUT}>${ICON[k]}</svg>`;
const icon=(k,s=32)=>{const f=iconFile(k);return f?`<img class="pxi" src="${SPRITE_DIR+f}" width="${s}" height="${s}" alt="" draggable="false">`:svgIcon(k,s);};
// Padlock: closed = locked, open shackle = unlocked
const lockSvg=(on,s=14)=>lineIcon(`<rect x="6" y="11" width="12" height="9"/><path d="${on?'M8.5 11V8a3.5 3.5 0 0 1 7 0v3':'M8.5 11V6.5a3.5 3.5 0 0 1 7 0'}"/>`,s);
const handText=it=>WEP[it.kind]?(WEP[it.kind].twoHand?'Two-handed':'One-handed'):KIND_NAME[it.kind];
// Item tiles (bag, slots, slot panel rows, Compare cards) share one look, .tile in style.css: 1px rarity edge fading down, cut corners,
// dark fill with a soft rarity glow. Marks: item level bottom left, ▲ upgrade top left, NEW bottom right, padlock.
// A gold ★ (top right, left of the padlock) when one of its lines is a top roll.
const hasStar=it=>(it.lines||[]).some(l=>l.roll>=STAR_ROLL);
const tileIn=(it,up,s=32)=>`${icon(it.kind,s)}<span class="til">iL ${it.ilvl}</span>${up?'<span class="tup">▲</span>':''}${it.fresh?'<span class="tnew"></span>':it.locked?`<span class="tlk">${lockSvg(true)}</span>`:''}${it.forge?`<span class="tfg">+${it.forge}</span>`:''}`;
const tileBox=(it,cls='',s=32)=>`<span class="tile ${cls}" style="--rc:${RAR[it.rar].c}" aria-hidden="true">${tileIn(it,false,s)}</span>`;
// A bag tile: tap opens Compare (in salvage mode: select it)
function tile(it,salv){const up=isUpgrade(it),sel=salv&&R.salv.has(it.id),off=salv&&it.locked;
 const lab=`${itemName(it)}, iLvl ${it.ilvl}${up?', upgrade':''}${it.locked?', locked':''}${it.fresh?', new':''}${sel?', selected':''}`;
 return `<button class="tile${sel?' sel':''}" style="--rc:${RAR[it.rar].c}" data-a="${salv?'salvSel':'cmp'}" data-id="${it.id}" aria-label="${lab}"${off?' disabled':''}${salv?` aria-pressed="${sel}"`:''}>
  ${tileIn(it,up)}${sel?'<span class="tck"><svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="4" aria-hidden="true"><path d="M4 12l5 5L20 6"/></svg></span>':''}</button>`;}
// Item stat values as shown (weapon damage includes the weapon type's multiplier)
const pct1=x=>trim1(x*100)+'%';
const STAT_ROW={dmg:['Damage',it=>mainOf(it)*WEP[it.kind].mult,x=>'+'+fmt(x),'Dmg'],hpFlat:['Max HP',it=>mainOf(it),x=>'+'+fmt(x),'HP'],cdmg:['Crit damage',it=>mainOf(it),x=>'+'+pct1(x),'Crit dmg'],
 aspdType:['Attack speed',it=>it.sub,x=>+x.toFixed(2)+'/s'],block:['Block',it=>it.sub,pct1],armour:['Armour',it=>it.sub,pct1],
 crit:['Crit chance',it=>it.sub,pct1],regen:['Regen',it=>it.sub,x=>trim1(x*100)+'%/s']};
const LINE_N={dmg:'Damage',aspd:'Speed',crit:'Crit',cdmg:'Crit dmg',hp:'HP',armour:'Armour',block:'Block',regen:'Regen'};
// A bonus line: "+4.3% Crit ★ T2" (one decimal; the tier tag from T2, in its world's colour, filled from T5). cls: 'only' = the other item
// lacks this line (Compare); d = the change shown after it (Compare's New card)
const v1=x=>(Math.round(x*1000)/10).toFixed(1),lineStar=l=>l.roll>=STAR_ROLL?'<i class="lst" aria-label="top roll">★</i>':'';
const tierTag=t=>t>=2?`<i class="ltt${t>=5?' hot':''}" style="--tc:var(--t${t})">T${t}</i>`:'';
const lineHtml=(it,l,cls='',d='')=>`<span class="ln ${cls}"><b>+${v1(lineVal(it,l))}%</b><span class="nm">${LINE_N[l.key]}</span>${lineStar(l)}${tierTag(l.tier)}${d}</span>`;
// A change in Compare: green ▲ or red ▼ with the amount (nothing when it rounds to no change)
const dl=(d,f)=>{if(f(Math.abs(d))===f(0))return '';return `<span class="dl ${d>0?'up':'dn'}"><i>${d>0?'▲':'▼'}</i>${f(Math.abs(d))}</span>`;};
const noPlus=f=>x=>f(x).replace(/^\+/,'');
// Main stat big, substat small under it; with o (the worn item) each shows its change
function mainHtml(it,o){const sl=SLOT[it.slot],[n,v,f,sh]=STAT_ROW[sl.main],[sn,sv,sf]=STAT_ROW[sl.sub];
 return `<div class="mst"><span class="mv">${f(v(it))}<small>${sh==='HP'?'HP':sh==='Dmg'?'Damage':n}</small>${o?dl(v(it)-v(o),noPlus(f)):''}</span>`
  +`<span class="sv"><b>${sf(sv(it))}</b> ${sn==='Attack speed'?'speed':sn.toLowerCase()}${o?dl(sv(it)-sv(o),noPlus(sf)):''}</span></div>`;}
const itemLines=it=>mainHtml(it)+`<div class="lns">${(it.lines||[]).map(l=>lineHtml(it,l)).join('')}</div>`;
// One short line for a slot panel row: the main stat, how many lines, ★ when one is a top roll
const itemSummary=it=>{const [,v,f,sh]=STAT_ROW[SLOT[it.slot].main],n=(it.lines||[]).length;
 return `<span class="rsum"><b>${f(v(it))}</b> ${sh}${n?` · ${n} line${n>1?'s':''}`:''}${hasStar(it)?' <i class="lst">★</i>':''}</span>`;};
const itemTitle=it=>`${RAR[it.rar].n} ${KIND_NAME[it.kind].toLowerCase()}${it.forge?`<span class="fplus">+${it.forge}</span>`:''}`;
// Upgrade (Forge tab): a Stardust icon, and the button (Upgrade screen and Compare): "Upgrade +3 → +4 · 200 ✦" over the main stat's gain
const dustIcon=(s=14)=>lineIcon('<path d="M12 2.5l2.2 7.3 7.3 2.2-7.3 2.2L12 21.5l-2.2-7.3L2.5 12l7.3-2.2z"/>',s).replace('<svg ','<svg class="dsi" ');
// The main stat after one more Upgrade level / after Evolve (null at the top)
const forgeNext=it=>{const f=it.forge||0,[,v]=STAT_ROW[SLOT[it.slot].main];return f<FORGE.max?v(it)/(1+FORGE.step*f)*(1+FORGE.step*(f+1)):null;};
const evoNext=it=>{const [,v]=STAT_ROW[SLOT[it.slot].main];return it.rar<RAR.length-1?v(it)*RAR[it.rar+1].m/RAR[it.rar].m:null;};
const evoLine=it=>it.rar<RAR.length-1&&SLOT[it.slot].pool.some(k=>!it.lines.some(l=>l.key===k));
function forgeBtn(it,cls=''){const f=it.forge||0;if(f>=FORGE.max)return `<button class="btn fbtn max ${cls}" disabled><span class="f1">Upgraded +${FORGE.max}</span></button>`;
 const c=FORGE.cost[f],poor=S.dust<c,[,v,fm,sh]=STAT_ROW[SLOT[it.slot].main],a=v(it),b=forgeNext(it);
 return `<button class="btn fbtn${poor?' poor':''} ${cls}" data-a="forge" data-id="${it.id}"${poor?' disabled':''}><span class="f1">Upgrade +${f+1}</span><span class="fcost"><span class="fc">${fmt(c)} ${dustIcon(14)}</span></span>`
  +(cls==='fgo'?'':`<span class="f2">${fm(a)} <span class="ar">→</span> ${fm(b)} ${sh==='Dmg'?'damage':sh}</span>`)+'</button>';}
// Upgrade (Compare and the slot panel): opens the Forge on this item: Upgrade | Evolve | Recalibrate
const upBtn=it=>`<button class="btn upb" data-a="toForge" data-id="${it.id}">Upgrade</button>`;
// Power change as shown: +184 ▲ (green), −3 ▼ (red), 0 (muted)
function powDelta(d){d=Math.round(d);return d>0?`<b class="up">+${fmt(d)} ▲</b>`:d<0?`<b class="down">−${fmt(-d)} ▼</b>`:'<b class="zero">0</b>';}
// A slot on the Gear tab's doll: the worn item (▲ when the bag holds an upgrade for this slot), an empty slot (dim icon) or "2H held"
// for a shield next to a two-handed weapon. Tapping it opens the slot panel; the open slot glows.
function slotTile(sid){const it=S.equip[sid],lab=SLOT[sid].n,up=S.inv.some(x=>x.slot===sid&&isUpgrade(x)),on=R.gs?.some(v=>v.v==='slot'&&v.k===sid);
 let t;
 if(!it)t=`<button class="tile slot0" data-a="slot" data-k="${sid}" aria-label="${lab}: empty">${svgIcon(SLOT[sid].kinds[0],26)}</button>`;
 else if(sid==='offhand'&&twoHanded())t=`<button class="tile held" data-a="slot" data-k="${sid}" aria-label="${lab}: ${itemName(it)}, unused with a two-handed weapon">${icon(it.kind)}<span>2H held</span></button>`;
 else t=`<button class="tile" style="--rc:${RAR[it.rar].c}" data-a="slot" data-k="${sid}" aria-label="${lab}: ${itemName(it)}, iLvl ${it.ilvl}${up?', upgrade in bag':''}">${tileIn(it,up)}</button>`;
 return `<div class="dslot${on?' glow':''}" data-slot="${sid}">${t}</div>`;}
// ===== Gear sheets: slot panel, Compare, Sort & filter, Auto-salvage =====
// R.gs is a stack of views ({v:'slot',k} / {v:'cmp',id,from} / {v:'sort'} / {v:'auto'}); ‹ goes back one, ✕ closes them all.
// Phones: a sheet over the gear tab; from 900px wide: a centred dialog.
const SORTS=[['best','Upgrades first'],['rarity','Rarity'],['ilvl','Item level'],['slot','Slot']];
function sortItems(list){const sc=new Map(list.map(it=>[it.id,compare(it).score])),si=it=>SLOTS.findIndex(s=>s.id===it.slot),k=S.bagSort;
 return [...list].sort((a,b)=>k==='rarity'?b.rar-a.rar||b.ilvl-a.ilvl:k==='ilvl'?b.ilvl-a.ilvl||b.rar-a.rar:k==='slot'?si(a)-si(b)||sc.get(b.id)-sc.get(a.id):sc.get(b.id)-sc.get(a.id));}
const gsHead=(title,back='')=>`<div class="gsh">${back?`<button class="gback" data-a="gsBack">${uiIcon('left')}${back}</button>`:''}<h2>${title}</h2><button class="xbtn" data-a="gsClose" aria-label="Close">${uiIcon('x')}</button></div>`;
const chipB=(on,a,k,t)=>`<button class="chip${on?' on':''}" data-a="${a}" data-k="${k}" aria-pressed="${on}"><span>${t}</span></button>`;
function slotView(sid){const it=S.equip[sid],sl=SLOT[sid];
 const list=S.inv.filter(x=>x.slot===sid),d=new Map(list.map(x=>[x.id,compare(x).dPower]));
 const rows=(S.bagSort==='best'?[...list].sort((a,b)=>d.get(b.id)-d.get(a.id)):sortItems(list)).map(x=>`<button class="irowb" data-a="cmp" data-id="${x.id}" data-from="slot" aria-label="${itemName(x)}, iLvl ${x.ilvl}">
   ${tileBox(x)}<span class="rn"><span><b style="color:${RAR[x.rar].t}">${itemTitle(x)}</b> <span class="small">iL ${x.ilvl}</span></span><span class="small">${itemSummary(x)}</span></span>
   <span class="rp">${powDelta(d.get(x.id))}<small>Power</small></span></button>`).join('');
 return gsHead(sl.n)+`<div class="gsc"><div class="eqcard">${it?`${tileBox(it)}<div class="eqi"><span class="lab">Equipped</span><b style="color:${RAR[it.rar].t}">${itemTitle(it)}</b>${itemLines(it)}</div>`:'<p class="small">Nothing equipped</p>'}</div>${it?`<div class="cfrow">${upBtn(it)}</div>`:''}
  <div class="gsrow"><span class="sgrp">In your bag · ${list.length}</span><button class="chip" data-a="gsSort"><span>${uiIcon('sort')}${SORTS.find(x=>x[0]===S.bagSort)[1]}</span></button></div>
  <div class="ilist">${rows||'<p class="small">Nothing in your bag fits this slot.</p>'}</div></div>`;}
// Compare: two cards (lines the other item lacks are marked; the New card shows the change of each stat, and the lines it loses crossed out)
// and one small Power line: the new total and the change.
function cmpCard(it,o,lab,cls){if(!it)return `<div class="ccard ${cls}"><span class="lab">${lab}</span><span class="cempty">Empty</span></div>`;
 const nw=cls==='nw',ok=new Set((o?.lines||[]).map(l=>l.key)),mine=new Set((it.lines||[]).map(l=>l.key)),ov=o?lineVals(o):{};
 const rows=(it.lines||[]).map(l=>lineHtml(it,l,o&&!ok.has(l.key)?'only':'',nw?dl(lineVal(it,l)-(ov[l.key]||0),v1)||'<span class="dl"></span>':'')).join('')
  +(nw&&o?(o.lines||[]).filter(l=>!mine.has(l.key)).map(l=>`<span class="ln lost"><b>—</b><span class="nm">${LINE_N[l.key]}</span>${dl(-ov[l.key],v1)}</span>`).join(''):'');
 return `<div class="ccard ${cls}"><span class="lab">${lab}</span>${tileBox(it,'big',48)}<b style="color:${RAR[it.rar].t}">${itemTitle(it)}</b>${nw?mainHtml(it,o):mainHtml(it)}<div class="lns">${rows}</div></div>`;}
function cmpView(v){const it=findItem(v.id),cur=S.equip[it.slot],p0=powerOf(stats()),p1=powerOf(stats({...S.equip,[it.slot]:it})),d=Math.round(p1-p0);
 return gsHead('Compare',v.from==='slot'?SLOT[it.slot].n:'Bag')+`<div class="gsc"><div class="cmpc">${cmpCard(cur,it,'Equipped','eq')}<i class="vs">VS</i>${cmpCard(it,cur,'New','nw')}</div>
  <p class="cpow">Power <b>${fmt(Math.round(p1))}</b>${d?`<span class="${d>0?'up':'down'}">${d>0?'▲ +':'▼ −'}${fmt(Math.abs(d))}</span>`:''}</p></div>
  <div class="cfrow">${upBtn(it)}</div>
  <div class="gsbtns"><button class="btn gold" data-a="equip" data-id="${it.id}">Equip</button>
  <button class="btn lockb" data-a="lock" data-id="${it.id}" aria-pressed="${!!it.locked}" aria-label="${it.locked?'Unlock item':'Lock item'}">${lockSvg(it.locked,18)}</button>
  <button class="btn sbtn2" data-a="salv" data-id="${it.id}"${it.locked?' disabled':''}>Salvage<small><span class="g">+${fmt(salvageGold(it.ilvl,it.rar))} g</span><span class="d">+${fmt(salvageDust(it))} ${dustIcon(12)}</span></small></button></div>`;}
function sortView(back){return gsHead('Sort & filter',back)+`<div class="gsc"><p class="sgrp">Sort by</p><div class="chips">${SORTS.map(([k,n])=>chipB(S.bagSort===k,'bagSort',k,n)).join('')}</div>
  <p class="sgrp">Show slot</p><div class="chips">${chipB(S.bagSlot==='all','bagSlot','all','All')}${SLOTS.map(s=>chipB(S.bagSlot===s.id,'bagSlot',s.id,s.n)).join('')}</div>
  <p class="sgrp">Show rarity</p><div class="chips">${RAR.map((r,i)=>chipB(S.bagRar[i],'bagRar',i,r.n)).join('')}</div></div>
  <div class="gsbtns"><button class="btn gold" data-a="gsBack">Done</button></div>`;}
const AUTO_L=[[0,'Any level'],[5,'5+ below mine'],[10,'10+ below']];
function autoView(){return gsHead('Auto-salvage')+`<div class="gsc"><p class="small">New drops that match are salvaged for gold at once. Never touches equipped or locked items.</p>
  <div class="aslist">${RAR.map((r,i)=>`<button class="srow" data-a="asR" data-k="${i}" role="switch" aria-checked="${!!S.autoSalvR[i]}"><i class="rsq" style="background:${r.c}"></i><span class="sn">${r.n}</span><span class="sw" aria-hidden="true"><i></i></span></button>`).join('')}</div>
  <p class="sgrp">Only items with item level</p><div class="chips">${AUTO_L.map(([k,n])=>chipB(S.autoSalvL===k,'asL',k,n)).join('')}</div>
  <p class="small">Upgrades (green ▲) are always kept, whatever the filter says. "Mine" is the item you wear in that slot.</p></div>`;}
const autoLabel=()=>{const on=RAR.filter((r,i)=>S.autoSalvR[i]).map(r=>r.n);return on.length?on.join(', ')+(S.autoSalvL?` · ${S.autoSalvL}+ below`:''):'Off';};
function renderGs(){const box=$('gsheet');
 while(R.gs?.length){const v=R.gs[R.gs.length-1];if(v.v!=='cmp'||S.inv.some(x=>x.id===v.id))break;R.gs.pop();}// an item that was salvaged or put on
 if(!R.gs?.length){R.gs=null;if(!box.hidden)box.hidden=true;return;}
 const v=R.gs[R.gs.length-1],prev=R.gs[R.gs.length-2],sc=$('gsbox').querySelector('.gsc'),key=JSON.stringify(v);if(sc&&R.gsKey===key)R.gsTop=sc.scrollTop;else R.gsTop=0;
 $('gsbox').innerHTML=v.v==='slot'?slotView(v.k):v.v==='cmp'?cmpView(v):v.v==='sort'?sortView(prev?.v==='slot'?SLOT[prev.k].n:''):autoView();
 $('gsbox').dataset.v=v.v;R.gsKey=key;const n=$('gsbox').querySelector('.gsc');if(n)n.scrollTop=R.gsTop;box.hidden=false;}
// What's new: patch notes, newest first; opening them clears the gold dot on ⚙.
const notesUnread=()=>S.seenNotes!==PATCH_NOTES[0][0];
function showNotes(){S.seenNotes=PATCH_NOTES[0][0];saveGame();
 showModal(`<h2>What's new in ${GAME_NAME}</h2><div class="notes">${PATCH_NOTES.map(([v,l])=>`<section><h3>v${v}</h3><ul>${l.map(x=>`<li>${x}</li>`).join('')}</ul></section>`).join('')}</div>
  <button class="btn gold" style="width:100%;margin-top:12px" data-a="closeModal">Close</button>`,'notesc');}
// Salvage mode quick chips: each adds or removes its group; none ever picks a locked item or an upgrade.
const SALV_CHIPS=[['c','Commons',it=>it.rar===0],['u','Uncommons',it=>it.rar===1],['r','Rares',it=>it.rar===2],['n','Not upgrades',()=>true]];
const salvGroup=k=>{const f=SALV_CHIPS.find(c=>c[0]===k)[2];return S.inv.filter(it=>!it.locked&&!isUpgrade(it)&&f(it));};
const salvChipOn=k=>{const g=salvGroup(k);return g.length>0&&g.every(it=>R.salv.has(it.id));};
function salvPicked(){const list=S.inv.filter(it=>R.salv.has(it.id)&&!it.locked);return{list,gold:list.reduce((a,it)=>a+salvageGold(it.ilvl,it.rar),0),dust:list.reduce((a,it)=>a+salvageDust(it),0)};}
// Sub-tabs (chips at the top of a panel); which one is open per tab is remembered while the page is open (not saved).
const SUBS={mastery:Object.keys(PATHS).map(p=>[p,PATHS[p].n]),hero:[['talents','Talents'],['mastery','Mastery'],['skills','Skills']]};
const activePath=()=>S.equip.weapon.kind;
const subOf=t=>R.sub?.[t]||(t==='mastery'?activePath():SUBS[t]?.[0][0]);
const pathPending=p=>msFor(p).some(ms=>S.mastery[p].lvl>=ms&&!S.picks[p][ms]);
const segHtml=t=>`<div class="seg">${SUBS[t].map(([k,n])=>`<button class="${subOf(t)===k?'on':''}" data-a="sub" data-t="${t}" data-k="${k}">${n}${t==='mastery'?' '+S.mastery[k].lvl:''}${t==='mastery'&&pathPending(k)||k==='talents'&&talentFree()>0||k==='mastery'&&t==='hero'&&pendingPicks()?`<i class="dot" aria-label="${k==='talents'?'talent point to spend':'mutation to pick'}"></i>`:''}</button>`).join('')}</div>`;
const pc=x=>Math.round(x*100)+'%',sgn=(x,f)=>(x<-1e-9?'−':'+')+f(Math.abs(x)),trim1=x=>+x.toFixed(1);
// Gear › Stats: Power on top, then rows in two groups (value and a one-line note). Tap a row to open its breakdown: sources
// that add up to the total. Only "Without gear" and "From gear" for now (without gear = starter gear, see baseEquip); training,
// mastery and similar can be added later as more entries in statSources() without changing the layout.
// v: value from a stats() result · f: shown total · d: shown part (sign added) · note: the line under the name
const wornMain=k=>worn(S.equip).reduce((t,it)=>t+(SLOT[it.slot].main===k?mainOf(it):0),0);
const STAT_T={
 dmg:{n:'Damage',f:fmt,note:()=>{const w=S.equip.weapon;return `×${multTxt(trainMult('str',S.training.str))} from training, ×${WEP[w.kind].mult} ${WEP[w.kind].n}`;}},
 aps:{n:'Attack speed',f:x=>x.toFixed(2)+'/s',note:()=>`${WEP[S.equip.weapon.kind].n} ${WEP[S.equip.weapon.kind].aps}/s, +${pc(talent('aspd'))} Swift Strikes`},
 crit:{n:'Crit chance',f:pc,note:()=>`cap ${pc(CAPS.crit)}`},
 critMult:{n:'Crit damage',v:st=>st.critMult-1,f:x=>'+'+pc(x),d:pc,note:()=>'extra damage on a crit'},
 hp:{n:'Max HP',f:fmt,note:()=>`100 + ${fmt(wornMain('hpFlat'))} from items, then bonuses`},
 block:{n:'Block',f:pc,note:()=>twoHanded()?'your shield is unused with this weapon':`cap ${pc(CAPS.block)}`},
 armour:{n:'Armour',f:pc,note:()=>`less damage from each hit · cap ${pc(CAPS.armour)}`},
 regen:{n:'Regen',f:x=>trim1(x*100)+'%/s',note:()=>'of max HP'}};
const STAT_GROUPS=[['Offence',['dmg','aps','crit','critMult']],['Defence',['hp','block','armour','regen']]];
const statVal=(k,st)=>(STAT_T[k].v||(x=>x[k]))(st);
function statSources(k){const t=statVal(k,stats()),b=statVal(k,stats(baseEquip()));return[{n:'Without gear',v:b},{n:'From gear',v:t-b,gear:true}];}
function statRow(k){const s=STAT_T[k],t=statVal(k,stats()),open=R.statOpen===k;
 const parts=open?`<span class="sbd">${statSources(k).map(p=>`<span class="${p.gear?'gear':''}"><span>${p.n}</span><b data-v="${p.v}">${p.gear?sgn(p.v,s.d||s.f):s.f(p.v)}</b></span>`).join('')}</span>`:'';
 return `<button class="statrow${open?' open':''}" data-a="stat" data-k="${k}" data-total="${t}" aria-expanded="${open}"><span class="shd"><span class="stn"><b>${s.n}</b><span class="small">${s.note()}</span></span><span class="sv">${s.f(t)}</span></span>${parts}</button>`;}
const powerHtml=()=>`<div class="powcard"><span class="pwl">Power</span><b class="pwv" id="power">${fmt(powerOf(stats()))}</b></div>`;
// Gear › Collection: the Codex level and its bonus, a row of four rarity cards per item kind (best tier found, NEW until claimed) with its trophy,
// the trophies' effects, and Claim when there is something new.
const TROPHY_ICON='<path d="M7 4h10v5a5 5 0 0 1-10 0z"/><path d="M7 6H4v2a3 3 0 0 0 3 3M17 6h3v2a3 3 0 0 1-3 3M12 14v4M8 21h8"/>';
function codexHtml(){const lv=codexLvl(),n=codexNew(),ks=Object.keys(TROPHY),won=ks.filter(trophy);
 const card=(k,r)=>{const c=S.codex[k+':'+r],t=c?.b||0,nw=c&&c.b>c.c;return `<div class="colc${t?'':' off'}${nw?' new':''}" style="--rc:${RAR[r].c}" aria-label="${RAR[r].n} ${KIND_NAME[k]}${t?' T'+t:': not found'}">${icon(k,30)}${t?`<span class="t" style="color:${t>1?`var(--t${t})`:'var(--ink)'}">T${t}</span>`:''}${nw?'<span class="n">NEW</span>':''}</div>`;};
 const rows=ks.map(k=>`<div class="crow" data-k="${k}"><span class="k">${KIND_NAME[k]}</span>${RAR.map((_,r)=>card(k,r)).join('')}<span class="tro${trophy(k)?' on':''}" aria-label="${TROPHY[k].n}${trophy(k)?'':' (locked)'}">${lineIcon(TROPHY_ICON,20)}</span></div>`).join('');
 const tro=ks.map(k=>`<div class="trow${trophy(k)?' on':''}"><b>${TROPHY[k].n}</b><span class="small">${TROPHY[k].d}</span></div>`).join('');
 return `<div class="gtop"><button class="btn back" data-a="gearView" data-k="">${uiIcon('left')}Equipment</button></div>
  <div class="chead"><div class="lv">${lv}<small>Codex</small></div><div class="bn"><b>+${trim1(lv*CODEX.per*100)}%</b> damage and HP<br><span class="small">${won.length}/${ks.length} trophies</span></div></div>
  <div class="scroll"><div class="cgrid">${rows}</div><p class="sgrp">Trophies</p><div class="grp">${tro}</div></div>
  ${n?`<button class="btn gold cost cclaim" data-a="claim">${costIn(`Claim ${n} new`,'+'+n+' Codex')}</button>`:''}`;}
function statsHtml(){return `<div class="gtop"><button class="btn back" data-a="gearView" data-k="">${uiIcon('left')}Equipment</button></div>${powerHtml()}
  <div class="scroll">${STAT_GROUPS.map(([g,ks])=>`<p class="sgrp">${g}</p><div class="stlist grp">${ks.map(statRow).join('')}</div>`).join('')}</div>`;}
const multTxt=x=>x<1000?trim1(x):fmt(x);
// A cost button's inside: the headline, the cost under it
const costIn=(h,c)=>`<span class="ch">${h}</span><span class="cc">${c}</span>`;
// Hero tab › Training: the ×1 / Max switch (saved), then one card per training: icon, name and level, the total bonus as the lead
// number, the bar to the next Breakthrough, one Train button (Breakthrough on the level that brings one).
const trainSwitch=()=>`<div class="tsw">Buy<span class="tseg">${[['1','×1'],['max','Max']].map(([k,n])=>`<button class="${(k==='max')===!!S.buyMax?'on':''}" data-a="buyMode" data-k="${k}" aria-pressed="${(k==='max')===!!S.buyMax}">${n}</button>`).join('')}</span></div>`;
// Home › Training: one cell per stat (multiplier and level on one line, the next Breakthrough only when it's BRK_NEAR levels away or less) with its Train button
function trainCell(k){const t=TRAIN[k],l=S.training[k],c=trainCost(k,l),brk=(l+1)%BRK.every===0,nx=(Math.floor(l/BRK.every)+1)*BRK.every;
 return `<div class="tcl" data-k="${k}"><span class="tcn"><b>${t.n} ×${multTxt(trainMult(k,l))}</b><small>Lv ${l}${nx-l<=BRK_NEAR?` · ×${BRK.mult} at ${nx}`:''}</small></span>
  <button class="btn buy tbuy cost${brk?' brk':''}" data-a="train" data-k="${k}" data-cost="${c}" data-label="${fmt(c)} g">${costIn(brk?'Breakthrough':S.buyMax?'Train max':'Train',fmt(c)+' g')}</button></div>`;}
// Hero tab › Talents: one line (free points, the level of the next one) and a Reset link, the branch bar (each branch has its colour),
// then the branch along a spine that fills as points go in; its diamonds are the tier gates. Stat talents sit in pairs of small cards
// (rank diamonds), effect talents and the capstone pair (one of the two) get wide cards; a small gold + where a point can go now.
const talentNext=()=>Math.max(TALENT_PTS.first,TALENT_PTS.first+TALENT_PTS.every*Math.ceil((S.level-TALENT_PTS.first+1)/TALENT_PTS.every));
const TAL_TAGS={horde:'Horde · clears packs',hunter:'Hunter · bosses',race:'Race the timer',time:'Outlast Enrage',active:'Active play',offline:'Time away'};
function talentRow(x){const r=S.talents[x.id]||0,open=talentOpen(x),can=canRank(x),cap=x.t===4,tot=x.max>1&&r?x.d.replace(/[\d.]+/,m=>trim1(+m*r)):x.d;
 const lost=cap&&!r&&TALENTS.some(y=>y.b===x.b&&y.t===4&&S.talents[y.id]),wide=x.eff||cap;
 const cls=`tcard tal${r?' on':''}${open?'':' locked'}${lost?' lost':''}${wide?' feat':''}`,plus=can?`<button class="btn tplus" data-a="talent" data-id="${x.id}" aria-label="${cap?'Choose':'Learn'} ${x.n}">+</button>`:'';
 const pips=x.max>1?`<span class="pips" aria-label="${r} of ${x.max}">${Array.from({length:x.max},(_,i)=>`<i${i<r?' class="on"':''}></i>`).join('')}</span>`:'';
 if(wide)return `<div class="${cls}" data-id="${x.id}"><span class="tdi">${lineIcon(x.ic,20)}</span><div class="tinfo"><span class="tk">${cap?TAL_TAGS[x.tag]:'Effect'}</span><b>${x.n}</b><span class="small">${x.d}</span></div>${plus}</div>`;
 return `<div class="${cls}" data-id="${x.id}"><span class="tname">${lineIcon(x.ic,18)}<b>${x.n}</b></span><span class="small">${tot}</span>${pips}${plus}</div>`;}
// Hero › Skills (v0.5.18): the equipped weapon's skill (what it does, damage, cooldown, its share of the damage counted since the page
// opened, R.dmgBy), the Auto switch (same setting as the arena tag), then its upgrade slots, open from weapon Mastery SKILL_SLOTS.
function skillsHtml(){const K=skillOf(),lv=S.mastery[S.equip.weapon.kind].lvl,all=Object.values(R.dmgBy).reduce((a,d)=>a+d,0);
 const tile=(v,l)=>`<div class="stile plain"><span class="sv">${v}</span><span class="sl">${l}</span></div>`;
 const own=Object.keys(S.anom.imp).length,slots=SKILL_SLOTS.map((m,k)=>{const id=S.anom.slots[k],I=id&&ANOMALY.imprints[id];
  return lv>=m?I?`<button class="tcard feat skslot open on" data-a="imprint" data-k="${k}" aria-label="Imprint ${imprintName(id)}: tap to change"><span class="anico">${lineIcon(AN_ICON.imprint,20)}</span><div class="tinfo"><b>${imprintName(id)}</b><span class="small">${I[K.id].d}</span>${[2,3].map(n=>S.anom.imp[id]>=n?`<span class="small r2">${I['r'+n].d}</span>`:'').join('')}</div></button>`
   :own?`<button class="tcard skslot open" data-a="imprint" data-k="${k}"><span class="small">Empty · tap to add an Imprint</span></button>`:`<div class="tcard skslot open"><span class="small">Empty</span></div>`
  :`<div class="tcard skslot">${lockSvg(true)}<span class="small">Mastery ${m}</span></div>`;}).join('');
 return `<div class="scroll"><div class="tcard skcard"><div class="tname"><span class="skico">${SKILL_ICON[K.id]}</span><b>${K.n}</b></div>
  <span class="small">${K.d}</span><div class="sgrid c3">${tile(Math.round(K.mult*100)+'%','Damage')}${tile(K.cd+' s','Cooldown')}${tile(all>0?pc((R.dmgBy.skill||0)/all):'–','Of damage')}</div></div>
  <div class="slist skauto2"><button class="srow" data-a="autoSkill" role="switch" aria-checked="${!!S.autoSkill}"><span class="sn">Auto</span><span class="sw" aria-hidden="true"><i></i></span></button></div>
  <p class="sgrp">Upgrades</p><div class="skslots">${slots}</div></div>`;}
function talentsHtml(){const b=R.tb||'fury',free=talentFree(),c=respecCost(),sp=talentSpent(),bs=talentSpent(b);
 const head=`<div class="thead"><span class="tl">${free>0?`<b class="tpts">${free}</b> point${free===1?'':'s'} · `:''}next at Lv ${talentNext()}</span>
  ${sp?`<button class="treset" data-a="respec"${S.gold<c?' disabled':''}>Reset${c?' · '+fmt(c)+' g':''}</button>`:''}</div>`;
 const bseg=`<div class="seg bseg">${Object.entries(BRANCHES).map(([k,v])=>`<button class="${k===b?'on ':''}${k}" data-a="tbranch" data-k="${k}">${v.n}${talentSpent(k)?`<i>${talentSpent(k)}</i>`:''}</button>`).join('')}</div>`;
 const fill=[0,18,45,72,100][[1,2,3,4].filter(t=>bs>=TALENT_GATE[t]).length];
 const tiers=[1,2,3,4].map(t=>{const L=TALENTS.filter(x=>x.b===b&&x.t===t),st=L.filter(x=>!x.eff&&t<4),ef=L.filter(x=>x.eff||t===4),open=bs>=TALENT_GATE[t];
  return `<div class="ttier"><span class="tgate${open?' open':''}" aria-label="${open?'Tier '+t+' open':'needs '+TALENT_GATE[t]+' in '+BRANCHES[b].n}"><b>${TALENT_GATE[t]||'·'}</b></span>`
   +(t===4?`<div class="tpair">${L.map(talentRow).join('')}</div>`:`${st.length>1?`<div class="tpair">${st.map(talentRow).join('')}</div>`:st.map(talentRow).join('')}${ef.map(talentRow).join('')}`)+'</div>';}).join('');
 return `${head}${bseg}<div class="scroll"><div class="tspine b-${b}" style="--fillh:${fill}%">${tiers}</div></div>`;}
// Mastery tab: header (level, bar, next milestone, Reset link), then the path as a star chart over its weapon's nebula: one row per
// milestone, a star on a centre line that lights up as mastery grows, the two mutations left and right as round orbs with their names
// (Horde / Hunter under weapon picks), then a slim card for the selected mutation. Node states: chosen / lost (the other option of a
// chosen pick) / avail (can be picked now) / locked. With no node tapped yet, a waiting pick's first option is selected.
const mutIcon=(m,sz=30)=>`<svg width="${sz}" height="${sz}" ${SVG_OUT}>${m[3]}</svg>`;
const MSTAR='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 1.5l2.6 7.9 7.9 2.6-7.9 2.6L12 22.5l-2.6-7.9L1.5 12l7.9-2.6z" fill="currentColor"/></svg>';
function mutState(p,ms,id){const pk=S.picks[p][ms];return pk===id?'chosen':pk?'lost':S.mastery[p].lvl>=ms?'avail':'locked';}
function mutSel(p){if(R.mutSel?.p===p)return R.mutSel;const ms=msFor(p).find(ms=>S.mastery[p].lvl>=ms&&!S.picks[p][ms]);
 return ms?{p,ms,id:MUT[p][ms][0][0]}:null;}
function masteryHtml(p){const m=S.mastery[p],on=p==='shield'?!twoHanded():S.equip.weapon.kind===p,list=msFor(p),next=list.find(ms=>ms>m.lvl),sel=mutSel(p),any=Object.keys(S.picks[p]).length;
 const node=(ms,mu,side)=>{const st=mutState(p,ms,mu[0]),isSel=sel&&sel.ms===ms&&sel.id===mu[0],tag=WEP[p]&&st!=='lost'?['Horde','Hunter'][side]:'';
  return `<button class="mnode ${st}${isSel?' sel':''}" data-a="mut" data-p="${p}" data-ms="${ms}" data-id="${mu[0]}" aria-label="${mu[1]} (${st})" aria-pressed="${!!isSel}"><span class="morb">${mutIcon(mu,24)}</span><span class="mnm">${mu[1]}</span>${tag?`<span class="mtg">${tag}</span>`:''}</button>`;};
 const rows=list.map((ms,i)=>{const [L,Rt]=MUT[p][ms],rs=S.picks[p][ms]?'done':m.lvl>=ms?'ready':'locked',nx=list[i+1],part=m.lvl>=ms&&nx&&m.lvl<nx?` style="--pp:${Math.round((m.lvl-ms)/(nx-ms)*100)}%"`:'';
  return `<div class="mrow ${rs}" data-ms="${ms}"${part}>${node(ms,L,0)}<span class="mlvl">${MSTAR}<b>${ms}</b></span>${node(ms,Rt,1)}</div>`;}).join('');
 let card='';
 if(sel){const mu=MUT[p][sel.ms].find(x=>x[0]===sel.id),st=mutState(p,sel.ms,sel.id);
  card=`<div class="mcard ${st}"><div class="mtx"><div class="mct"><b>${mu[1]}</b><span class="small">Mastery ${sel.ms} · ${{avail:'pick 1 of 2',chosen:'chosen',lost:'not chosen',locked:'locked'}[st]}</span></div>
   <div class="mcd">${mu[2]}</div></div>${st==='avail'?`<button class="btn gold" data-a="pick" data-p="${p}" data-ms="${sel.ms}" data-id="${sel.id}">Choose</button>`:''}</div>`;}
 return `<div class="mhead"><b class="mlv">${m.lvl}</b><div class="mprog"><div class="bar"><i data-mbar="${p}"></i></div>
   <div class="mmeta">${on?'':'Inactive · '}${next?'Next at '+next:'All unlocked'}</div></div>${any?`<button class="mreset" data-a="resetPicks" data-p="${p}">Reset</button>`:''}</div>
  <div class="scroll mtree n-${p}">${rows}</div>${card}`;}
// Forge (opened by an item's Upgrade button in Compare or the slot panel; ‹ Gear goes back), with the bar
// Upgrade | Evolve | Recalibrate: the picked item with its Upgrade pips, "Rare → Epic" and its fodder, or "iL 40 → 70", and the button;
// the bag shows only on Evolve, for fodder. Evolve: tap a fodder tile, then a bag item to swap it in.
const ftile=(it,on,cls='',a=`data-a="fsel" data-id="${it.id}"`)=>`<button class="tile${on?' fon':''}${cls}" style="--rc:${RAR[it.rar].c}" ${a} aria-label="${itemName(it)}${it.forge?' +'+it.forge:''}" aria-pressed="${on}">${tileIn(it,false)}</button>`;
const rarName=r=>`<span style="color:${RAR[r].t}">${RAR[r].n}</span>`;
function evoBtn(it,fod){const top=RAR.length-1;if(it.rar>=top)return `<button class="btn fbtn fgo max" disabled><span class="f1">${RAR[top].n} · max</span></button>`;
 const [n,d]=EVOLVE.cost[it.rar],p=evoPrice(it,fod),poor=S.dust<p;
 return `<button class="btn fbtn fgo${poor?' poor':''}" data-a="evolve" data-id="${it.id}"${poor||fod.length<n?' disabled':''}><span class="f1">Evolve</span><span class="fcost"><span class="fc">${p<d?`${fmt(d)} − ${fmt(d-p)}`:fmt(d)} ${dustIcon(14)}</span></span></button>`;}
const coinIcon=(s=14)=>lineIcon('<circle cx="12" cy="12" r="9"/><path d="M12 8l4 4-4 4-4-4z"/>',s);
function recalBtn(it){if(!recalGap(it))return '<button class="btn fbtn fgo max" disabled><span class="f1">Calibrated</span></button>';
 const c=recalCost(it),pd=S.dust<c.d,pg=S.gold<c.g;
 return `<button class="btn fbtn fgo${pd||pg?' poor':''}" data-a="recal" data-id="${it.id}"${pd||pg?' disabled':''}><span class="f1">Recalibrate</span><span class="fcost"><span class="fc${pd?'':' ok'}">${fmt(c.d)} ${dustIcon(14)}</span><span class="fg${pg?' no':''}">${fmt(c.g)} ${coinIcon(14)}</span></span></button>`;}
// The Forge's three ways to improve the picked item
const HUB=[['forge','Upgrade'],['evolve','Evolve'],['recal','Recalibrate']];
function forgeHtml(){if(!['forge','evolve','recal'].includes(R.fmode))R.fmode='forge';
 const it=findItem(R.fsel)||S.equip.weapon,f=it.forge||0,evo=R.fmode==='evolve',rc=R.fmode==='recal';
 const seg=`<button class="chip back" data-a="toGear"><span>‹ Gear</span></button><div class="seg">${HUB.map(([k,n])=>`<button${R.fmode===k?' class="on"':''} data-a="fmode" data-k="${k}">${n}</button>`).join('')}</div>`;
 const sl=SLOT[it.slot],[,mv,mf]=STAT_ROW[sl.main],[,sv,sf]=STAT_ROW[sl.sub],rn=rc?recalTo(it):null,nx=rc?mv(rn):evo?evoNext(it):forgeNext(it);
 const tag=(a,b,fm,c='')=>b==null||fm(b-a)===fm(0)?'':`<span class="fgain${c}">▲ ${fm(b-a)}</span>`,gain=tag(mv(it),nx,mf);
 let card=mainHtml(it).replace('</small>','</small>'+gain);
 if(rc)card=card.replace(/(<span class="sv">[\s\S]*?)(<\/span><\/div>)$/,`$1${tag(sv(it),sv(rn),sf,' sb')}$2`);
 const g=rc&&recalGap(it),ilRow=`<div class="eva${g?'':' up'}">iL ${it.ilvl}${g?`<span class="ar">→</span><span class="up">${rn.ilvl}</span>`:''}</div>`;
 const fod=evo?evoFodder(it):[],ids=new Set(fod.map(x=>x.id)),n=EVOLVE.cost[it.rar]?.[0]||0,sw=evo&&R.fswap!=null&&R.fswap<n;
 const fodRow=evo&&n?`<p class="sgrp fodh">Fodder <b${fod.length<n?' class="poor"':''}>${fod.length}/${n}</b></p><div class="fod">`
  +fod.map((x,i)=>ftile(x,sw&&R.fswap===i,'',`data-a="fswap" data-i="${i}"`)).join('')
  +Array.from({length:n-fod.length},(_,k)=>`<button class="gap${sw&&R.fswap===fod.length+k?' fon':''}" data-a="fswap" data-i="${fod.length+k}" aria-label="Empty fodder slot"></button>`).join('')+'</div>':'';
 const bagTile=x=>!evo?ftile(x,x.id===it.id):sw&&evoOk(it,x)&&!ids.has(x.id)?ftile(x,false,' fcan',`data-a="fpick" data-id="${x.id}"`):ftile(x,x.id===it.id,sw||ids.has(x.id)?' ffod':'');
 return `${seg}<div class="scroll fall">
 <div class="fsel">${tileBox(it,'',40)}<div class="eqi"><b style="color:${RAR[it.rar].t}">${itemTitle(it)}</b>${card}
  ${rc?ilRow:evo?`<div class="eva">${it.rar<RAR.length-1?`${rarName(it.rar)}<span class="ar">→</span>${rarName(it.rar+1)}`:rarName(it.rar)}${evoLine(it)?'<span class="fgain ln">+1 line</span>':''}</div>`
   :`<div class="fpips" role="img" aria-label="Upgrade level ${f} of ${FORGE.max}">${Array.from({length:FORGE.max},(_,i)=>`<i${i<f?' class="on"':''}></i>`).join('')}</div>`}</div></div>
 ${fodRow}${rc?recalBtn(it):evo?evoBtn(it,fod):forgeBtn(it,'fgo')}
 ${evo?`<p class="sgrp">Bag</p><div class="fgrid">${S.inv.map(bagTile).join('')}</div>`:''}</div>`;}
// ===== Home: up to HOME_ROWS "do this now" rows under the arena; always at least one (the cheapest Training, as the next goal) =====
const hrow=(title,sub,btn,cls='')=>`<div class="hrow${cls}"><span class="hn"><b>${title}</b><small>${sub}</small></span>${btn}</div>`;
const goBtn=(k,t,sub='')=>`<button class="btn hgo" data-a="openTab" data-k="${k}"${sub?` data-sub="${sub}"`:''}>${t} ›</button>`;
function homeRows(){const rows=[],ups=upgrades().size,pp=pendingPicks(),tf=talentFree();
 if(S.dm>=1&&!R.anom)rows.push(hrow('Anomaly detected',`${fmt(S.dm)} Dark Matter`,`<button class="btn hgo" data-a="anomScan">Scan ›</button>`,' an'));
 if(ups)rows.push(hrow('Gear upgrade ready',`${ups} better item${ups>1?'s':''} in your bag`,goBtn('gear','Gear'),' up'));
 const fx=worn(S.equip).filter(it=>(it.forge||0)<FORGE.max&&S.dust>=FORGE.cost[it.forge||0]).sort((a,b)=>FORGE.cost[a.forge||0]-FORGE.cost[b.forge||0])[0];
 if(fx){const f=fx.forge||0;rows.push(hrow(`Upgrade ${KIND_NAME[fx.kind].toLowerCase()}`,`+${f} → +${f+1} · ${SLOT[fx.slot].n}`,
  `<button class="btn hbuy cost" data-a="forge" data-id="${fx.id}">${costIn('Upgrade',fmt(FORGE.cost[f])+' ✦')}</button>`));}
 if(pp)rows.push(hrow('Mastery pick ready',`${pp} waiting`,goBtn('hero','Pick','mastery')));
 if(tf>0)rows.push(hrow('Talent points',`${tf} to spend`,goBtn('hero','Talents','talents')));
 return `<div class="tst">${Object.keys(TRAIN).map(trainCell).join('')}</div>`+rows.slice(0,HOME_ROWS).join('');}
let homeKey='';
let swKey='';// the ×1/Max switch sits beside the HP bar (v0.5.18.1)
function renderHome(){const h=homeRows(),w=trainSwitch();if(h!==homeKey){homeKey=h;$('home').innerHTML=h;}if(w!==swKey){swKey=w;$('tswbox').innerHTML=w;}}
function renderPanel(){renderGs();renderHome();if(!panelShown()){isDirty=false;return;}const P=$('panel'),st=stats(),scEl=()=>P.querySelector(GEARW_MQ.matches&&tab==='gear'&&!R.salv&&R.gearView!=='stats'?'.gbag':'.scroll'),old=scEl();
 R.scrollPos=R.scrollPos||{};if(old&&R.panelKey)R.scrollPos[R.panelKey]=old.scrollTop;// keep each list's scroll position across redraws
 const sub=subOf(tab);let html='';
 if(tab==='hero')html=segHtml('hero')+(sub==='mastery'?segHtml('mastery')+masteryHtml(subOf('mastery')):sub==='skills'?skillsHtml():talentsHtml());
 else if(tab==='forge')html=forgeHtml();
 else if(R.gearView==='stats'&&!R.salv)html=statsHtml();
 else if(R.gearView==='codex'&&!R.salv)html=codexHtml();
 else{const salv=!!R.salv,chip=(on,a,k,t,lab='')=>`<button class="chip${on?' on':''}" data-a="${a}" data-k="${k}"${lab?` aria-label="${lab}"`:''}><span>${t}</span></button>`;
  // the bag: Sort & filter (saved), the buy-slots tile last
  const shown=S.inv.filter(it=>S.bagRar[it.rar]&&(S.bagSlot==='all'||it.slot===S.bagSlot)),inv=salv?S.inv:sortItems(shown),hid=S.inv.length-inv.length;
  const buy=!salv&&S.bagRows<BAG.maxRows?`<button class="tile buyt" data-a="buyBag" data-cost="${bagCost()}" data-label="${bagLabel()}" aria-label="Buy ${BAG.row} bag slots">${costIn('+'+BAG.row,bagLabel())}</button>`:'';
  const grid=inv.length||buy?`<div class="grid">${inv.map(it=>tile(it,salv)).join('')}${buy}</div>`:'';
  const empty=S.inv.length?'':'<p class="small">Bag is empty</p>';
  if(salv){const {list,gold,dust}=salvPicked(),n=list.length;
   html=`<p class="small hint">Tap items to select. Locked items can't be salvaged.</p>
   <div class="chips">${SALV_CHIPS.map(([k,t])=>chip(salvChipOn(k),'salvChip',k,(salvChipOn(k)?'✓ ':'')+t)).join('')}${chip(false,'salvChip','x','Clear')}<button class="chip asel" data-a="gsAuto"><span>Auto-salvage</span></button></div>
   <div class="scroll">${empty}${grid}</div>
   <div class="bagbar"><button class="btn" data-a="salvCancel">Cancel</button><button class="btn red" data-a="salvDo" ${n?'':'disabled'}>${n?`Salvage ${n} · ${fmt(gold)} g · ${fmt(dust)} ${dustIcon(13)}`:'Select items'}</button></div>`;}
  else{const full=S.inv.length>=invCap(),col=ids=>`<div class="dcol">${ids.map(slotTile).join('')}</div>`;
   // phones: one column (header, doll, Equip best + Stats and Collection icons, bag header, bag); from 900px wide: doll left, bag right (style.css)
   html=`<div class="scroll gall"><div class="gleft"><div class="ghead"><h2>Equipment</h2><span class="pwl">Power <b>${fmt(powerOf(st))}</b></span><button class="xbtn" data-a="gearClose" aria-label="Close equipment">${uiIcon('x')}</button></div>
    <div class="doll grp">${col(['helmet','armour','boots'])}
    <div class="dmid"><i class="leo" style="background-image:url(${SPRITE_DIR+SPRITES.hero[heroSheet(S.equip.weapon.kind)].file})" aria-hidden="true"></i></div>
    ${col(['weapon','offhand','ring'])}</div>
   <div class="gbtns"><button class="btn eb${S.inv.some(isUpgrade)?'':' none'}" data-a="equipBest">${lineIcon('<path d="M12 3v12M6 9l6 6 6-6M5 20h14"/>')}Equip best</button></div></div>
   <div class="gright"><div class="baghead"><span class="bagn${full?' full':''}">Bag <b>${S.inv.length} / ${invCap()}</b></span>
    <button class="chip sort" data-a="gsSort" aria-label="Sort and filter: ${SORTS.find(x=>x[0]===S.bagSort)[1]}"><span>${uiIcon('sort')}</span></button>
    <button class="btn salvb" data-a="salvMode">Salvage</button></div>
   <div class="gbag">${empty}${grid}${hid?`<p class="small">${hid} item${hid>1?'s':''} hidden by Sort &amp; filter</p>`:''}</div></div></div>`;}}
 if(tab==='gear')$('sheettitle').textContent=gearTitle();
 const pw=$('shpow'),pon=tab==='gear'&&!R.salv&&!R.gearView;pw.hidden=!pon;if(pon)pw.innerHTML=`Power <b>${fmt(powerOf(st))}</b>`;
 P.innerHTML=html;R.panelKey=tab+'/'+sub+(R.salv?'/salv':R.gearView?'/'+R.gearView:'');const sc=scEl();if(sc)sc.scrollTop=R.scrollPos[R.panelKey]||0;
 isDirty=false;}
// Settings rows that show saved values (opened, or after a change)
function syncSettings(){$('autosalvv').textContent=autoLabel();
 $('soundsw').setAttribute('aria-checked',String(!!S.sound));$('fxsw').setAttribute('aria-checked',String(!!S.fx));const v=Math.round(S.volume*100);$('volume').value=v;$('volv').textContent=v+'%';
 $('volume').disabled=!S.sound;$('volrow').classList.toggle('off',!S.sound);saveAgo();
 const b=getBackup();$('restorerow').hidden=!b;if(b)$('restorelab').textContent=`Restore previous save (${backupLabel(b)})`;
 $('version').textContent=`${GAME_NAME} v${VERSION} · Warrior only`;
 $('testgrp').hidden=!testShown();$('testsw').setAttribute('aria-checked',String(!!S.test));}
// Skill button icons (line style, like the nav)
const SKILL_ICON={slash:'<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="square" stroke-linejoin="miter" aria-hidden="true"><path d="M8 3a10 10 0 0 1 0 18a7.5 7.5 0 0 0 0-18z"/><path d="M2 9h4M3 13h3M2 17h3"/></svg>',
 hammer:'<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="square" stroke-linejoin="miter" aria-hidden="true"><path d="M12 2v11M5 13h14v6H5z"/><path d="M3 22h18"/></svg>'};
function skillHud(){const K=skillOf(),b=$('skb');if(!K)return;if(b.dataset.k!==K.id){b.dataset.k=K.id;$('skic').innerHTML=SKILL_ICON[K.id];b.setAttribute('aria-label',K.n);b.title=K.n;}
 const left=Math.max(0,R.skillCd||0),rd=left<=0,tx=rd?'':String(Math.ceil(left));b.classList.toggle('ready',rd);b.style.setProperty('--cd',rd?0:(left/K.cd*100).toFixed(1));
 if($('sktm').textContent!==tx)$('sktm').textContent=tx;
 const au=$('skauto'),on=!!S.autoSkill;if(au.classList.contains('on')!==on){au.classList.toggle('on',on);au.setAttribute('aria-pressed',String(on));}}
// Home rows follow gold and Stardust, so updateHud refreshes them twice a second.
function updateHud(){const st=stats(),h=R.hero;skillHud();const now=performance.now();if(!(R.homeT>now-500)){R.homeT=now;renderHome();$('codexdot').hidden=!codexNew();}placeTopToasts();$('update').hidden=!R.update||!!R.intro;if($('settings').classList.contains('show'))saveAgo();
 $('lvl').textContent='Lv '+S.level;$('xpbar').style.width=(S.xp/xpNeed(S.level)*100)+'%';$('gold').textContent=fmt(S.gold)+' g';$('dust').textContent=fmt(S.dust);$('dmpill').hidden=!S.dm;$('dm').textContent=fmt(S.dm);
 // Boss stages: boss banner over the arena (name, purple HP bar, timer) and loot left instead of the stage bar. A champion gets the same banner
 // (gold edge) above the full stage bar.
 const bs=isBoss(),i=stageIdx(),ce=!bs&&R.champ?.e,cs=!!ce&&!R.clear,big=bs?R.enemies.find(e=>e.boss):ce;
 const A=R.anom;// an anomaly run shows its twist, Depth, wave and time in the stage header
 $('stagelbl').textContent=A?`${ANOMALY.twists[A.tw].n} · Depth ${A.depth}`:chapterLong(S.chapter);$('stnum').textContent=A?`Wave ${A.wave}/${ANOMALY.waves}`:`${bs?'Boss':'Stage'} ${S.stage}/${STAGES_PER_CHAPTER}`;$('bossui').hidden=!(bs||cs)||!!R.intro;$('bossui').classList.toggle('champ',cs);$('stwrap').hidden=bs;
 if(bs||cs){const hp=big?Math.max(0,big.hp):0,left=fightLeft(),t=Math.ceil(left);
  $('bossname').textContent=cs?ce.bossCh?anomBossName(ce.bossCh):'Champion':SPRITES.bosses[bossSlug(S.chapter)].name;
  $('bossbar').style.width=(big?hp/big.max*100:R.bossSpawned?0:100)+'%';$('bosshp').textContent=big?`${fmt(hp)} / ${fmt(big.max)}`:'';
  const en=enrageOf(bs?R.bossEnr:R.champEnr);$('bosstime').textContent=en?`Rage ×${trim1(1+ENRAGE.step*en)}`:`${Math.floor(t/60)}:${String(t%60).padStart(2,'0')}`;$('bosstime').classList.toggle('urgent',left<urgentAt());}
 if(bs)$('sttxt').textContent=i>S.best?`First kill: ${worldBossAt(S.chapter)?DARK_MATTER.world:DARK_MATTER.boss} Dark Matter`:dmCounts()?`Dark Matter ${S.dmMeter} / ${DARK_MATTER.meter}`:'';
 else{const p=Math.min(1,R.threat/STAGE_THREAT+1e-9)*100;$('stbar').style.width=p+'%';$('sttxt').textContent=A?anomClock(A.t):Math.floor(p)+'%';}
 if($('anleave').hidden===!!A){$('anleave').hidden=!A;$('push').hidden=!!A;$('stagerow').classList.toggle('anom',!!A);}
 $('sttxt').classList.toggle('warn',!!A&&anomCut(A.t)-A.t<=ANOMALY.warnS);// a star's time is about to run out
 $('hpbar').style.width=R.hpShow*100+'%';$('hptrail').style.width=R.hpTrail*100+'%';$('hpwrap').classList.toggle('low',h.hp/st.hp<0.3);$('hptxt').textContent=`${fmt(Math.max(0,h.hp))} / ${fmt(st.hp)} HP`;
 if($('push').classList.contains('on')!==S.autoPush){const b=$('push'),t=S.autoPush?'Auto-push: on':'Auto-push: off (farming this stage)';// the stage panel's toggle: cyan on, dim off
  b.classList.toggle('on',S.autoPush);b.setAttribute('aria-pressed',String(S.autoPush));b.setAttribute('aria-label',t);b.title=t;}
 if($('testb').hidden===!!S.test)$('testb').hidden=!S.test;
  $('ndot').hidden=$('ndot2').hidden=!notesUnread();
 // Gear badge: green count of upgrades; with none, a gold ▲ when a bag row is affordable
 const ups=upgrades().size,bagOk=S.bagRows<BAG.maxRows&&S.gold>=bagCost(),gb=$('gbadge');gb.hidden=!ups&&!bagOk;
 gb.textContent=ups||'▲';gb.classList.toggle('okb',!!ups);gb.classList.toggle('goldb',!ups);gb.setAttribute('aria-label',ups?'upgrades in your bag':'more bag space affordable');
 const tm=talentFree()>0||pendingPicks()>0;$('hbadge').hidden=!tm;
 for(const b of document.querySelectorAll('[data-cost]')){const ok=S.gold>=+b.dataset.cost;b.disabled=!ok;b.classList.toggle('afford',ok);
  const c=b.querySelector('.cc'),el=c||b,t=(ok&&!c?'▲ ':'')+b.dataset.label;if(el.textContent!==t)el.textContent=t;}
 for(const b of document.querySelectorAll('[data-mbar]')){const m=S.mastery[b.dataset.mbar];b.style.width=(m.xp/mNeed(m.lvl)*100)+'%';}}
// Settings › Copy run stats: to the clipboard; where that isn't allowed, a sheet with the text selected to copy by hand
function copyRunStats(){const t=runStatsText(),hand=()=>{$('settings').classList.remove('show');
  showModal(`<h2>Run stats</h2><p class="small">Copy this text by hand:</p><textarea class="codebox" id="runout" readonly>${t.replace(/&/g,'&amp;').replace(/</g,'&lt;')}</textarea>
   <button class="btn gold" style="width:100%;margin-top:12px" data-a="closeModal">Close</button>`,'runc');const a=$('runout');a.focus();a.select();};
 try{navigator.clipboard.writeText(t).then(()=>toast('Run stats copied'),hand);}catch(e){hand();}}
