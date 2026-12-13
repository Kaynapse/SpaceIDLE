// In-game help (How to play, opened from ⚙ Settings): seven short topics, one open at a time.
'use strict';

// ================= HELP (player-facing rules of thumb; exact numbers live in the Game Data Reference) =================
// [key, title, icon (inside of a 24×24 line SVG, see SVG_LINE in ui.js), text]
const HELP_TOPICS=[
 ['fight','Fighting','<circle cx="12" cy="12" r="6"/><path d="M12 2.5v5M12 16.5v5M2.5 12h5M16.5 12h5"/>',
  `Leo fights on his own. Defeat enemies to fill the threat meter; elites drop better loot. Stage 5 has a champion, stage ${STAGES_PER_CHAPTER} a boss; past its timer (${CHAMPION.time}s, ${BOSS_TIME_S}s) it <b>enrages</b> and hits harder every ${ENRAGE.every}s. <b>Auto-push</b> moves on; a fall on a new stage sends you back one.`],
 ['map','Map','<circle cx="12" cy="12" r="5.5"/><path d="M6.8 14.3C3.2 16.4 1.5 18.3 2.1 19.3c.9 1.6 6.6-.3 12.6-3.8s10.3-7.6 9.4-9.2c-.6-1-3-.7-6.3.5"/>',
  'Tap <b>MAP</b> beside the arena to see your world and its five chapters. Tap a chapter to see its ten stages and jump to any one you have reached. Pinch, scroll or tap − to zoom out to the Solar System; tap a world to land on it.'],
 ['gear','Gear','<path d="M14.5 4l5.5 0 0 5.5-9 9-5.5-5.5z"/><path d="M4 20l4-4"/>',
  'Leo wears six items, each with a main stat and a substat; rarer ones add bonus lines. <b>Power</b> sums up your strength; ▲ marks an upgrade, NEW an item you haven\'t opened. <b>Equip best</b> wears your best; <b>Stats</b> shows every source. Lock what you keep, salvage the rest.'],
 ['train','Training','<path d="M12 20V5M5.5 11.5L12 5l6.5 6.5"/>',
  `Hero › <b>Training</b>: spend gold on Strength and Vitality; every ${BRK.every} levels a <b>Breakthrough</b> doubles the stat. Hero › <b>Talents</b>: a point at level ${TALENT_PTS.first}, then one every ${TALENT_PTS.every} levels. Each branch ends in a capstone: you choose one of two. The first reset is free.`],
 ['mastery','Mastery','<path d="M12 3l2.6 5.6 6.1.7-4.5 4.2 1.2 6L12 16.6 6.6 19.5l1.2-6L3.3 9.3l6.1-.7z"/>',
  'Each weapon path levels up as you fight with it; Shield levels up by blocking. At milestones you pick 1 of 2 mutations: Horde (left) for clearing packs, Hunter (right) for bosses. Both Shield picks defend. Resetting picks is free.'],
 ['away','While you are away','<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/>',
  `Your hero farms your best cleared stage at ${OFFLINE_EFF*100}% speed (more with Fortune talents), for up to ${OFFLINE_CAP_S/3600} hours, and earns ${CLEAR_DUST.dust} Stardust per stage cleared.`],
 ['save','Saving','<path d="M4 4h12.5L20 7.5V20H4zM8 4v5h7V4M8 20v-6h8v6"/>',
  GAME_NAME+' saves on its own, and to your Claude account when cloud save is on. <b>Copy code</b> in Settings backs up your whole save. Before an update changes your save, the old one is kept: <b>Restore previous save</b> in Settings brings it back.']];
const HELP_HTML=`<div class="shead"><h2>How to play</h2><button class="xbtn" data-a="closeModal" aria-label="Close">${uiIcon('x')}</button></div>
<div class="slist">${HELP_TOPICS.map(([k,n,ic,t])=>`<div class="htopic" data-k="${k}"><button class="srow" data-a="helpTopic" data-k="${k}" aria-expanded="false">
 <span class="sic">${lineIcon(ic)}</span><span class="sn">${n}</span><span class="chev">${uiIcon('right')}</span></button>
 <div class="hbody">${t}</div></div>`).join('')}</div>
<button class="btn hback" data-a="helpBack">${uiIcon('left')}Settings</button>`;
// Accordion: opening a topic closes the others; tapping the open one closes it
function helpTopic(k){for(const t of document.querySelectorAll('#mcard .htopic')){const on=t.dataset.k===k&&!t.classList.contains('open');
 t.classList.toggle('open',on);t.querySelector('button').setAttribute('aria-expanded',String(on));}}
