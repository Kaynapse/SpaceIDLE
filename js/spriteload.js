// Sprites: loads every image listed in sprites.js, picks the right one for an enemy, boss or the hero, and works out where it is drawn.
'use strict';

// ================= SPRITES =================
// file → {img, white (the hit-flash copy, made on load and again whenever its canvas is lost), bad (failed to load: that thing is drawn as a circle instead)}
const SPRITE_DIR='assets/sprites/',SPR={};
const SPRITE_FILES=[...Object.values(SPRITES.hero),...Object.values(SPRITES.icons)].map(d=>d.file)
 .concat([...Object.values(SPRITES.enemies),...Object.values(SPRITES.bosses)].flatMap(d=>Object.values(d.files)),Object.values(SPRITES.fx).map(d=>d.file));
function loadSprite(file){const o=SPR[file]={img:new Image(),white:null,bad:false},im=o.img;
 im.onload=()=>flashCopy(o);
 im.onerror=()=>{o.bad=true;console.warn('Sprite failed to load: '+file);if(typeof dirty==='function')dirty();};
 im.src=SPRITE_DIR+file;}
// The white copy is a canvas, which a phone can throw away while the app is in the background: it is made again from the loaded image
// (on load, when its canvas comes back, from repaintCaches() in render.js, and when drawn while lost; see flashLost)
function flashCopy(o){const im=o.img,w=document.createElement('canvas'),g=w.getContext('2d');w.width=im.width;w.height=im.height;g.drawImage(im,0,0);
 g.globalCompositeOperation='source-atop';g.fillStyle='rgba(255,255,255,0.85)';g.fillRect(0,0,w.width,w.height);
 for(const ev of['contextlost','contextrestored'])w.addEventListener(ev,()=>{if(o.white===w)flashCopy(o);});o.white=w;}
const flashLost=o=>o.white.getContext('2d').isContextLost?.();
SPRITE_FILES.forEach(loadSprite);

// ---- which sprite ----
// [Earth sprite, Mars sprite]: each in its own world; from world 3 on they take turns (odd, even chapters) until those worlds have their own
const bySet=(pair,ch)=>pair[ch<=2*CHAPTERS_PER_WORLD?+(ch>CHAPTERS_PER_WORLD):(ch+1)%2];
const paletteFor=ch=>ENEMY_PALETTE_ACTS.reduce((p,[from,n])=>ch>=from?n:p,ENEMY_PALETTE_ACTS[0][1]);
const enemySlug=(role,ch)=>bySet(ENEMY_SPRITES[role]||ENEMY_SPRITES.grunt,ch),bossSlug=ch=>bySet(BOSS_SPRITES,ch);
const enemyArt=(e,ch)=>e.boss||e.bossCh?SPRITES.bosses[bossSlug(e.bossCh||ch)]:SPRITES.enemies[enemySlug(e.role,ch)];// bossCh: a boss back in an anomaly run, from its own chapter
const heroSheet=kind=>WEP[kind].twoHand?'leo_greatsword':'leo_hammer';
const ICON_SPRITE={greatsword:'greatsword',blunt:'hammer',shield:'shield',armour:'armour',helmet:'helmet',boots:'boots',ring:'ring'};// item kind → SPRITES.icons name
const iconFile=kind=>{const f=SPRITES.icons[ICON_SPRITE[kind]]?.file;return f&&!SPR[f].bad?f:null;};

// ---- where it is drawn ----
// Art pixels are drawn as s×s screen pixels (s = whole number), so sprites stay sharp. Returns the whole-pixel rectangle on the canvas
// for a w×h sprite whose anchor (ax,ay: the feet) stands at world point (x,y); flip mirrors it around the anchor.
function spriteRect(x,y,w,h,ax,ay,flip,V=VIEW){const sx=Math.round(x*V.k+V.ox),sy=Math.round(y*V.k+V.oy);
 return{x:sx-(flip?w-ax:ax)*V.s,y:sy-ay*V.s,w:w*V.s,h:h*V.s};}
const artScale=dpr=>Math.max(1,Math.round(dpr));

// ---- Leo's animation ----
// Attack frame time: all frames fit inside the swing. The damage lands when the swing starts, so the wind-up frames play just before it
// (while the next attack is about to be ready and the target is in reach) and the hit frame shows on the hit.
const HERO_HIT_S=SPRITES.hero.leo_greatsword.anims.hit.frames*SPRITES.hero.leo_greatsword.timing_ms.hit/1000;
const atkFrameS=d=>Math.max(SPRITE_FX.frameMin,Math.min(d.timing_ms.attack,SWING_S*1000/d.anims.attack.frames))/1000;
function heroFrame(d,h,windup,now){const A=d.anims,T=d.timing_ms,F=atkFrameS(d),hitF=d.attack_hit_frame;
 if(h.swing>0){const f=hitF+Math.floor((SWING_S-h.swing)/F+1e-6);if(f<A.attack.frames)return['attack',f];}
 if(windup>0&&windup<=F*hitF)return['attack',hitF-Math.ceil(windup/F-1e-6)];
 if(h.hitT>0)return['hit',Math.min(A.hit.frames-1,Math.max(0,Math.floor((HERO_HIT_S-h.hitT)*1000/T.hit)))];
 const n=h.moving?'walk':'idle';return[n,Math.floor(now/T[n])%A[n].frames];}
