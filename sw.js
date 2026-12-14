// Service worker: keeps a copy of the whole game so it opens offline, and fetches new versions in the background. Runs apart from the page.
'use strict';
importScripts('js/config.js');// for VERSION
const CACHE='space-idle-'+VERSION;
// Every file the game needs; a test checks this list against the files on disk.
const PRECACHE=['./','index.html',
 'manifest.webmanifest','css/style.css','js/anomaly.js','js/arena.js','js/audio.js','js/combat.js','js/config.js','js/feel.js','js/help.js',
 'js/input.js','js/main.js','js/map.js','js/progression.js','js/pwa.js','js/render.js','js/save.js','js/spriteload.js','js/sprites.js',
 'js/state.js','js/ui.js','assets/sprites/basalt_titan_glow.png','assets/sprites/basalt_titan_normal.png',
 'assets/sprites/basalt_titan_void.png','assets/sprites/boss_olympus_wyrm_glow.png','assets/sprites/boss_olympus_wyrm_normal.png',
 'assets/sprites/boss_olympus_wyrm_void.png','assets/sprites/boss_overseer_glow.png','assets/sprites/boss_overseer_normal.png',
 'assets/sprites/boss_overseer_void.png','assets/sprites/bruiser_glow.png','assets/sprites/bruiser_normal.png',
 'assets/sprites/bruiser_void.png','assets/sprites/crag_crab_glow.png','assets/sprites/crag_crab_normal.png',
 'assets/sprites/crag_crab_void.png','assets/sprites/dune_skitter_glow.png','assets/sprites/dune_skitter_normal.png',
 'assets/sprites/dune_skitter_void.png','assets/sprites/fx_hammer.png','assets/sprites/fx_impact.png','assets/sprites/fx_slash.png','assets/sprites/goo_pup_glow.png','assets/sprites/goo_pup_normal.png',
 'assets/sprites/goo_pup_void.png','assets/sprites/icon_greatsword.png','assets/sprites/icon_hammer.png',
 'assets/sprites/icon_shield.png','assets/sprites/icon_armour.png','assets/sprites/icon_helmet.png',
 'assets/sprites/icon_boots.png','assets/sprites/icon_ring.png','assets/sprites/leo_greatsword.png','assets/sprites/leo_hammer.png',
 'assets/sprites/saucerling_glow.png','assets/sprites/saucerling_normal.png','assets/sprites/saucerling_void.png',
 'assets/sprites/spore_puff_glow.png','assets/sprites/spore_puff_normal.png','assets/sprites/spore_puff_void.png',
 'assets/sprites/sprites.json','assets/sprites/map/earth_surface.png','assets/sprites/map/mars_surface.png','assets/sprites/map/stars.png',
 'assets/sprites/map/sun.png','assets/sprites/map/icon_belt.png','assets/sprites/map/icon_earth.png','assets/sprites/map/icon_jupiter.png',
 'assets/sprites/map/icon_mars.png','assets/sprites/map/icon_neptune.png','assets/sprites/map/icon_pluto.png','assets/sprites/map/icon_saturn.png',
 'assets/sprites/map/icon_uranus.png','assets/sprites/map/planet_belt.png','assets/sprites/map/planet_earth.png','assets/sprites/map/planet_jupiter.png',
 'assets/sprites/map/planet_mars.png','assets/sprites/map/planet_neptune.png','assets/sprites/map/planet_pluto.png','assets/sprites/map/planet_saturn.png',
 'assets/sprites/map/planet_uranus.png','assets/sprites/zapper_glow.png','assets/sprites/zapper_normal.png','assets/sprites/zapper_void.png',
 'assets/fonts/barlow-condensed-500.woff2','assets/fonts/barlow-condensed-600.woff2','assets/fonts/barlow-condensed-700.woff2',
 'assets/fonts/OFL.txt','assets/fonts/rajdhani-600.woff2','assets/fonts/rajdhani-700.woff2','assets/icons/apple-touch-icon.png',
 'assets/icons/favicon-32.png','assets/icons/icon-192.png','assets/icons/icon-512.png','assets/icons/icon-maskable-512.png'];
// 'reload' skips the browser's own cache, so an update never mixes old and new files. No skipWaiting here: the player taps "Update ready".
addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(PRECACHE.map(u=>new Request(u,{cache:'reload'}))))));
addEventListener('activate',e=>e.waitUntil(caches.keys()
 .then(ks=>Promise.all(ks.filter(k=>k.startsWith('space-idle-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>clients.claim())));
addEventListener('message',e=>{if(e.data==='skipWaiting')skipWaiting();});
// Our own files come from the copy, then the network; a page that can't be reached opens the game.
addEventListener('fetch',e=>{const r=e.request,nav=r.mode==='navigate';
 if(r.method!=='GET'||new URL(r.url).origin!==location.origin)return;
 e.respondWith(caches.open(CACHE).then(async c=>{const hit=await c.match(r,{ignoreSearch:nav});if(hit)return hit;
  try{return await fetch(r);}catch(err){const page=nav&&await c.match('index.html');if(page)return page;throw err;}}));});
