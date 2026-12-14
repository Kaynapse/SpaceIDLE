// Drawing the arena on the canvas.
'use strict';

// ================= RENDER (arena) =================
const cv=document.getElementById('cv'),cx=cv.getContext('2d');
// The canvas fills the arena box; the ARENA_W x ARENA_H world is scaled to fit it (k canvas pixels per unit), centred (ox, oy).
// The background continues into any leftover space (letterbox), so no black bars. s = canvas pixels per art pixel (a whole number).
let VIEW={k:1,ox:0,oy:0,s:1};
const DPR_MAX=2;// canvas sharpness limit (2 keeps phones fast); denser screens scale it up in hard pixels
// box = the arena's size in real screen pixels where the browser reports it; it only settles the rounding at zoom levels like 150%,
// so it is ignored unless it is within 2 pixels of the expected size (some browsers report it without the screen density)
function sizeCanvas(box){const real=window.devicePixelRatio||1,dpr=Math.min(real,DPR_MAX),w=(cv.clientWidth||ARENA_W)*real,h=(cv.clientHeight||ARENA_H)*real;
 const fit=(v,b)=>Math.round((b&&Math.abs(b-v)<=2?b:v)*dpr/real);
 cv.width=fit(w,box?.inlineSize);cv.height=fit(h,box?.blockSize);cv.style.imageRendering=real>DPR_MAX?'pixelated':'';
 const k=Math.min(cv.width/ARENA_W,cv.height/ARENA_H);VIEW={k,ox:(cv.width-ARENA_W*k)/2,oy:(cv.height-ARENA_H*k)/2,s:artScale(dpr)};}
const sizeObs=new ResizeObserver(es=>sizeCanvas(es[0].devicePixelContentBoxSize?.[0]));
try{sizeObs.observe(cv,{box:'device-pixel-content-box'});}catch{sizeObs.observe(cv);}

// Sprites are drawn in whole canvas pixels, outside the world scale; worldView() goes back to world units.
const screenView=()=>cx.setTransform(1,0,0,1,0,0),worldView=()=>cx.setTransform(VIEW.k,0,0,VIEW.k,VIEW.ox,VIEW.oy);
// One w×h frame at (fx,fy) of an image into rect r, mirrored when flip
function blit(img,fx,fy,w,h,r,flip){cx.setTransform(flip?-1:1,0,0,1,flip?2*r.x+r.w:0,0);cx.drawImage(img,fx,fy,w,h,r.x,r.y,r.w,r.h);}
const feetY=e=>e.y+e.r;// sprites stand on the bottom of the hitbox circle

// Canvas pixels per art pixel for this enemy: elites and champions are drawn bigger (ELITE.size, CHAMPION.size), still in whole pixels
// and always at least one step up, so they stand out at every screen density
const artS=e=>{const z=e.elite?ELITE.size:e.bossCh?e.z||1:e.champ?CHAMPION.size:1,s=VIEW.s;return z===1?s:z<1?Math.max(1,Math.round(s*z)):Math.max(s+1,Math.round(s*z));};// e.z: a split (smaller) or grown boss in a run
// One enemy or boss. a = opacity (death fade)
function drawEnemy(e,ch,now,a=1){ch=e.bossCh||ch;const c=cx,h=R.hero,V={...VIEW,s:artS(e)},d=enemyArt(e,ch),o=SPR[d.files[paletteFor(ch)]];
 if(o.bad){c.globalAlpha=a;worldView();enemyCircle(e);c.globalAlpha=1;return;}
 if(!o.white)return;// still loading
 if(flashLost(o))flashCopy(o);
 const L=e.look||(e.look={ph:fxRnd()*7,per:fxSpan(SPRITE_FX.bob),left:d.faces==='left',hit:false});
 if(d.faces!=='none'&&Math.abs(h.x-e.x)>SPRITE_FX.turn&&!e.dead)L.left=h.x<e.x;
 const flip=d.faces!=='none'&&L.left!==(d.faces==='left'),[w,hh]=d.size,r=spriteRect(e.x,feetY(e),w,hh,d.anchor[0],d.anchor[1],flip,V);
 if(!e.dead&&!REDUCED_MQ.matches){
  if(!(e.stun>0))r.y+=Math.round(Math.sin(now/L.per*Math.PI*2+L.ph))*V.s;// bob
  if(e.role==='rusher'&&!e.boss&&e.moving)r.x+=Math.sign(h.x-e.x)*V.s;// lean into the charge
  if(e.flash>0&&!L.hit){r.y+=V.s;r.h-=V.s;r.w+=V.s;}}// squash for one frame on a hit
 L.hit=e.flash>0;
 const up=introLift(e);if(up===1)return;r.y-=Math.round((feetY(e)*V.k+V.oy)*up/V.s)*V.s;// a boss dropping in
 c.globalAlpha=a;blit(o.img,0,0,w,hh,r,flip);
 if(e.flash>0){c.globalAlpha=a*(e.flashCrit?HIT_FLASH.critA:HIT_FLASH.hitA);blit(o.white,0,0,w,hh,r,flip);}
 c.globalAlpha=1;}
function drawHero(now){const h=R.hero,d=SPRITES.hero[heroSheet(S.equip.weapon.kind)],o=SPR[d.file],t=h.target;
 if(o.bad){worldView();heroCircle();return;}
 if(!o.white)return;
 if(flashLost(o))flashCopy(o);
 if(t&&Math.abs(t.x-h.x)>SPRITE_FX.turn)h.left=t.x<h.x;
 const near=t&&!t.dead&&dist(t)<=stats().range+t.r+2,[name,f]=heroFrame(d,h,near?h.atkCd:0,now),[w,hh]=d.cell,flip=!!h.left;
 const r=spriteRect(h.x,h.y+HERO_R,w,hh,d.anchor[0],d.anchor[1],flip),fwd=(flip?-1:1)*VIEW.s;
 if(!REDUCED_MQ.matches)r.x+=name==='attack'&&f===d.attack_hit_frame?fwd*GF.leo.lunge:name==='hit'&&f===0?-fwd*GF.leo.pain:0;// lunge into a hit, flinch back
 blit(o.img,f*w,d.anims[name].row*hh,w,hh,r,flip);}
// Skills (v0.5.17), drawn over the fight in whole art pixels: the Flying Slash crescent with two fading after-images; the Falling
// Hammer (drawn at 2 screen pixels per art pixel: it is giant) drops with a shrinking shadow where it will land, then its impact (flash ring, dust, debris, cracks). A sheet that failed
// to load is skipped (the skill still hits).
const fxFrame=(d,t)=>{const n=Math.floor(t*1000/d.ms);return n<d.frames?n:d.loop_from+(n-d.loop_from)%(d.frames-d.loop_from);};
function drawSkills(){if(!R.skills.length)return;const c=cx,big={...VIEW,s:VIEW.s*2},ok=d=>{const o=SPR[d.file];return o&&!o.bad&&o.img.complete&&o.img.naturalWidth?o:null;};
 worldView();c.fillStyle='#0007';for(const f of R.skills)if(f.k==='hammer'&&!f.done){const k=Math.min(1,f.t/SKILLS.blunt.fall);c.beginPath();c.ellipse(f.x,f.y,6+12*k,(6+12*k)*.4,0,0,7);c.fill();}
 for(const f of R.skills){let d,o,fr,x=f.x,y=f.y;
  if(f.k==='slash'){d=SPRITES.fx.slash;o=ok(d);if(!o)continue;fr=fxFrame(d,f.t);const flip=f.vx<0,[w,h]=d.cell;
   for(const [b,al] of [[0.07,0.25],[0.035,0.5],[0,1]]){c.globalAlpha=al;blit(o.img,fr*w,0,w,h,spriteRect(x-f.vx*b,y-f.vy*b-8,w,h,d.anchor[0],d.anchor[1],flip),flip);}c.globalAlpha=1;continue;}
  const F=SKILLS.blunt.fall;
  if(!f.done){d=SPRITES.fx.hammer;o=ok(d);if(!o)continue;y-=(1-(f.t/F)**2)*170;fr=Math.floor(f.t*1000/d.ms)%d.frames;}
  else{d=SPRITES.fx.impact;o=ok(d);if(!o)continue;fr=Math.min(d.frames-1,Math.floor((f.t-F)*1000/d.ms));}
  blit(o.img,fr*d.cell[0],0,d.cell[0],d.cell[1],spriteRect(x,y,d.cell[0],d.cell[1],d.anchor[0],d.anchor[1],false,big),false);}
 worldView();}
// Fallback looks, only for a sprite that failed to load
function enemyCircle(e){const c=cx,ro=roleOf(e);c.fillStyle=e.boss?'#6d3fa0':ro.fill||`hsl(${e.hue},45%,38%)`;c.strokeStyle=e.boss?'#d8b25a':ro.line;c.lineWidth=e.boss?2.5:ro.lw;
 c.beginPath();c.arc(e.x,e.y,e.r,0,7);c.fill();c.stroke();
 if(e.flash>0){const a=c.globalAlpha;c.globalAlpha=a*(e.flashCrit?HIT_FLASH.critA:HIT_FLASH.hitA);c.fillStyle='#fff';c.fill();c.globalAlpha=a;}}
function heroCircle(){const c=cx,h=R.hero;c.fillStyle='#b8923f';c.strokeStyle='#3a2c12';c.lineWidth=2;c.beginPath();c.arc(h.x,h.y,HERO_R,0,7);c.fill();c.stroke();
 const wa=h.swing>0?h.face+1.3-h.swing/SWING_S*2.6:h.face+0.7;c.strokeStyle='#dfe3ea';c.lineWidth=3.5;c.beginPath();c.moveTo(h.x+Math.cos(wa)*8,h.y+Math.sin(wa)*8);c.lineTo(h.x+Math.cos(wa)*30,h.y+Math.sin(wa)*30);c.stroke();}

// Each damage number is drawn once, onto a small canvas of its own, and then copied (outlined text is slow to draw every frame).
// There are a few more canvases than numbers on screen, so the one used longest ago is always free.
// A canvas the browser has thrown away (see repaintCaches) counts as empty, so its number is drawn again.
const NUM_CV=Array.from({length:FX_TEXT_MAX+3},()=>{const b={cv:document.createElement('canvas'),f:null,k:0,base:0};
 for(const ev of['contextlost','contextrestored'])b.cv.addEventListener(ev,()=>{b.f=null;});return b;});let numN=0;
function numImage(f,V){for(const b of NUM_CV)if(b.f===f&&b.k===V.k){if(!b.cv.getContext('2d').isContextLost?.())return b;b.f=null;}
 const b=NUM_CV[numN++%NUM_CV.length],g=b.cv.getContext('2d'),px=(f.big?15:f.small?BLEED_TICK.px:11)*V.k,font=`700 ${px}px 'Rajdhani','Barlow Condensed',sans-serif`,edge=2.5*V.k,crit=f.c===FX_COL.crit,pad=edge+(crit?2*V.s:0);
 g.font=font;b.cv.width=Math.ceil(g.measureText(f.t).width+pad*2);b.cv.height=Math.ceil(px*1.3+pad*2);b.f=f;b.k=V.k;b.base=px+pad;
 const x=b.cv.width/2;g.font=font;g.textAlign='center';g.lineJoin='round';
 if(crit){g.strokeStyle='#000';g.lineWidth=edge+2*V.s;g.strokeText(f.t,x,b.base);}
 g.strokeStyle='#14101e';g.lineWidth=edge;g.strokeText(f.t,x,b.base);g.fillStyle=f.c;g.fillText(f.t,x,b.base);return b;}

// Phones (Android) can throw away the pictures kept in off-screen canvases while the app is in the background; they come back blank.
// Coming back to the page redraws all of them: the arena, the sprites' flash copies and the damage numbers.
function repaintCaches(){arenaKey='';for(const o of Object.values(SPR))if(o.white)flashCopy(o);for(const b of NUM_CV)b.f=null;for(const k in TAGS)delete TAGS[k];}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)repaintCaches();});
addEventListener('pageshow',repaintCaches);

// The "ELITE" tag above an elite's HP bar: Barlow Condensed in the elite's aura colour, drawn once per colour and size, then copied
const TAGS={};
function eliteTag(col,V){const key=col+V.k;let t=TAGS[key];if(t&&!t.getContext('2d').isContextLost?.())return t;
 t=TAGS[key]=document.createElement('canvas');const g=t.getContext('2d'),px=Math.round(8*V.k),font=`600 ${px}px 'Barlow Condensed',sans-serif`,edge=Math.max(2,Math.round(2*V.k));
 g.font=font;t.width=Math.ceil(g.measureText('ELITE').width+edge*2+px*0.4);t.height=Math.ceil(px*1.2+edge*2);
 g.font=font;g.textAlign='center';g.textBaseline='middle';g.lineJoin='round';g.letterSpacing=Math.round(px*0.1)+'px';
 g.strokeStyle='#14101e';g.lineWidth=edge;g.strokeText('ELITE',t.width/2,t.height/2);g.fillStyle=col;g.fillText('ELITE',t.width/2,t.height/2);return t;}
// Glow under a boss (purple), an elite or a champion (the aura colour of the world's enemy palette): a soft ring on the ground
function drawAura(c,e,col,a){const y=feetY(e),r=e.r*(e.boss?2.4:2.1),g=c.createRadialGradient(e.x,y,e.r*(e.boss?.3:.5),e.x,y,r);
 if(e.boss){g.addColorStop(0,col+'99');g.addColorStop(1,col+'00');}else{g.addColorStop(0,col+'00');g.addColorStop(.55,col+'88');g.addColorStop(1,col+'00');}
 c.save();c.globalAlpha=a;c.translate(0,y*.45);c.scale(1,.55);c.fillStyle=g;c.beginPath();c.arc(e.x,y,r,0,7);c.fill();c.restore();}
const auraCol=(e,ch)=>e.boss?SPRITE_FX.aura:ELITE.aura[paletteFor(ch)];
// Back to front: ground, auras, shadows, enemies (nearest last), hero on top, effects, damage numbers, loot
function draw(){const c=cx,h=R.hero,V=VIEW,now=performance.now(),ch=S.chapter;
 c.imageSmoothingEnabled=false;screenView();
 // Screen shake: the whole world moves by whole art pixels; strips of the unshifted background fill the edges it leaves open
 const bg=arenaImage(),s=V.s,bw=bg.width,bh=bg.height,ox0=V.ox,oy0=V.oy,q=shakeOffset(),ax=q[0],ay=q[1],nx=Math.abs(ax),ny=Math.abs(ay);
 c.fillStyle=arenaFill;c.fillRect(0,0,cv.width,cv.height);// wipes the last frame even if the background picture was lost
 c.drawImage(bg,ax*s,ay*s,bw*s,bh*s);V.ox+=ax*s;V.oy+=ay*s;
 if(nx){const x=ax>0?0:bw-nx;c.drawImage(bg,x,0,nx,bh,x*s,0,nx*s,bh*s);}
 if(ny){const y=ay>0?0:bh-ny;c.drawImage(bg,0,y,bw,ny,0,y*s,bw*s,ny*s);}
 const dim=introDim();if(dim>0){c.fillStyle='#000';c.globalAlpha=dim;c.fillRect(0,0,cv.width,cv.height);c.globalAlpha=1;}
 {const ta=anomTint();if(ta>0){c.fillStyle=ANOMALY.tint;c.globalAlpha=ta;c.fillRect(0,0,cv.width,cv.height);c.globalAlpha=1;}}// an anomaly darkens the place it happens in
 worldView();drawAnomGround(c,now);
 const E=R.enemies.filter(e=>!e.dead),all=[...E.map(e=>({e,ch})),...R.dying].sort((p,q)=>feetY(p.e)-feetY(q.e));
 for(const e of E)if(bossLike(e))drawAura(c,e,auraCol(e,ch),e.boss?introAura():1);
 c.fillStyle='#0006';for(const e of E){if(introLift(e)>0)continue;c.beginPath();c.ellipse(e.x,feetY(e)-e.r*.1,e.r,e.r*.4,0,0,7);c.fill();}
 c.beginPath();c.ellipse(h.x,h.y+HERO_R-1,11,4,0,0,7);c.fill();
 for(const q of all){const k=q.t===undefined?1:q.t/SPRITE_FX.fade;drawEnemy(q.e,q.ch,now,k>.67?1:k>.34?.66:.33);}
 drawHero(now);drawSkills();worldView();drawAnomAir(c);
 // Marks on enemies, in whole art pixels above the sprite: HP bar, stun stars, bleeding drips
 screenView();
 for(const e of E){const d=enemyArt(e,e.bossCh||ch),sx=Math.round(e.x*V.k+V.ox),fy=Math.round(feetY(e)*V.k+V.oy),top=fy-d.anchor[1]*artS(e);
  if(e.elite){const t=eliteTag(ELITE.aura[paletteFor(ch)],V);c.drawImage(t,sx-(t.width>>1),top-2*V.s-t.height);}
  if(e.hp<e.max&&!e.boss&&!e.champ){const w=Math.round(e.r*2.2*V.k/V.s),x=sx-(w>>1)*V.s;c.fillStyle='#000a';c.fillRect(x-V.s,top-V.s,(w+2)*V.s,5*V.s);c.fillStyle=FX_COL.taken;c.fillRect(x,top,Math.round(w*Math.max(0,e.hp/e.max))*V.s,3*V.s);}
  if(e.stun>0){c.fillStyle=FX_COL.crit;for(let k=0;k<3;k++){const a=now/200+k*2.1;c.fillRect(sx+Math.round(Math.cos(a)*e.r*V.k/V.s)*V.s,top+(Math.round(Math.sin(a)*3)+4)*V.s,3*V.s,3*V.s);}}
  if(e.bleeds.length){c.fillStyle=SPRITE_FX.bleed;for(const s of[-1,1]){const k=(now/500+(s>0?.5:0))%1;c.fillRect(sx+Math.round(s*e.r*.5*V.k/V.s)*V.s,fy-Math.round((1-k)*e.r*V.k/V.s)*V.s,2*V.s,2*V.s);}}}
 worldView();
 if(h.immune>0){c.strokeStyle=FX_COL.guard;c.lineWidth=2;c.beginPath();c.arc(h.x,h.y-6,22,0,7);c.stroke();}
 if(R.barrier>0){c.globalAlpha=0.55;c.strokeStyle=FX_COL.guard;c.lineWidth=1.5;c.beginPath();c.arc(h.x,h.y-6,19,0,7);c.stroke();c.globalAlpha=1;}// Barrier talent
 // Arc talent: a zigzag bolt from the crit to each enemy it jumps to
 for(const f of R.fx)if(f.k==='l'){const dx=f.x2-f.x,dy=f.y2-f.y,L=Math.hypot(dx,dy)||1,nx=-dy/L*4,ny=dx/L*4;c.globalAlpha=Math.min(1,f.life/0.15);c.strokeStyle=f.c;c.lineWidth=2;c.beginPath();c.moveTo(f.x,f.y);
  for(let k=1;k<4;k++){const s=k%2?1:-1;c.lineTo(f.x+dx*k/4+nx*s,f.y+dy*k/4+ny*s);}c.lineTo(f.x2,f.y2);c.stroke();c.globalAlpha=1;}
 for(const f of R.fx)if(f.k==='r'&&f.life<=0.35){c.globalAlpha=f.life/0.35;c.strokeStyle=f.c;c.lineWidth=3;c.beginPath();c.arc(f.x,f.y,f.r*(1.2-f.life),0,7);c.stroke();c.globalAlpha=1;}
 screenView();drawParticles(c,V);drawAnomSky(c,V,now);worldView();
 // damage numbers (colours in FX_COL): small white hits, bigger yellow crits (with a dark outline), red for damage to the hero; they pop in and fade out
 screenView();for(const f of R.fx)if(f.k==='t'){const b=numImage(f,V),z=numScale(f);c.globalAlpha=Math.min(1,f.life/(f.max*GF.num.fade));c.imageSmoothingEnabled=z!==1;
  c.drawImage(b.cv,Math.round(f.x*V.k+V.ox-b.cv.width*z/2),Math.round(f.y*V.k+V.oy-b.base*z),Math.round(b.cv.width*z),Math.round(b.cv.height*z));c.globalAlpha=1;}
 c.imageSmoothingEnabled=false;worldView();
 // loot orbs: a glowing orb (Rare/Epic first wait at the drop spot) that arcs to the hero; Epic flashes the arena
 const L=LOOT_FX;for(const l of R.loot){if(l.t<0)continue;
  const k=Math.max(0,Math.min(1,(l.t-l.hold)/L.fly)),e=k<0.5?2*k*k:1-2*(1-k)**2,ox=l.x+(h.x-l.x)*e,oy=l.y+(h.y-l.y)*e-Math.sin(Math.PI*k)*L.arc;
  c.fillStyle=l.c;c.globalAlpha=0.3;c.beginPath();c.arc(ox,oy,L.orbR*2.2,0,7);c.fill();c.globalAlpha=1;c.beginPath();c.arc(ox,oy,L.orbR,0,7);c.fill();
  c.fillStyle='#fff';c.beginPath();c.arc(ox,oy,L.orbR*0.45,0,7);c.fill();}
 if(R.flash>0){c.globalAlpha=L.flashA*R.flash/L.flash;c.fillStyle='#fff';screenView();c.fillRect(0,0,cv.width,cv.height);c.globalAlpha=1;}
 V.ox=ox0;V.oy=oy0;drawEdges();}

