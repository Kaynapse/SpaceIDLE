// Game loop and boot. Loaded last.
'use strict';

// ================= LOOP =================
let last=Date.now(),saveT=0,uiT=0;
function frame(){const now=Date.now();let dt=(now-last)/1000;last=now;
 if(dt>30){applyOffline(dt);dt=0;}// tab was in the background: treat as offline time
 dt=Math.min(dt,0.25);advance(dt);
 draw();
 if((uiT+=1)%2===0)updateHud();
 if(isDirty)renderPanel();
 if(now-saveT>10000){saveT=now;saveGame();}
 requestAnimationFrame(frame);}
document.addEventListener('visibilitychange',()=>{if(document.hidden){saveGame();cloudSave(true);}else{last=Date.now()-Math.max(0,Date.now()-S.lastSave);if(DB)cloudCheck();}});
addEventListener('pagehide',()=>{saveGame();cloudSave(true);});

// ================= BOOT =================
// Fetch the fonts now, so the arena's first numbers already use them; without them the fallback fonts stay
for(const f of ['700 16px Rajdhani','500 16px "Barlow Condensed"','600 16px "Barlow Condensed"','700 16px "Barlow Condensed"'])document.fonts?.load(f).catch(()=>{});
const away=(Date.now()-S.lastSave)/1000;
R.hero.hp=stats().hp;resetStage();applyOffline(away);sizeCanvas();showTabs();updateHud();renderPanel();pickResetToast();anomLostToast();requestAnimationFrame(frame);initCloud();
requestAnimationFrame(()=>setTimeout(startWorker));// after the first frame, so it never slows the start
