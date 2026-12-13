"""Phone performance check: frame times of a busy fight on a slow phone (measure only; changes nothing).

    python tools/perf_check.py [--seconds 20] [--throttle 4] [--dpr 3]

Opens the game at 390x844, device pixel ratio 3, with the CPU slowed down 4x (Chrome DevTools Protocol
Emulation.setCPUThrottlingRate), on a mid-game hero at Mars 2 with an Elite pack and a Swarm burst on screen
(about 30 enemies, elite auras, bleeding enemies with their numbers). The scene is kept full: enemies don't die
and the hero doesn't either, but the hero keeps swinging, critting and making enemies bleed.
Prints the average and 95th-percentile frame time (from requestAnimationFrame) against the targets, then what
each part of a frame costs (game update, drawing: background, auras, enemies, hero, particles, damage numbers ...).
Needs Python 3 and Playwright (same as tests/run_tests.py).
"""
import argparse, asyncio, statistics, sys
from pathlib import Path
from playwright.async_api import async_playwright
REPO = Path(__file__).resolve().parent.parent
TARGET_AVG, TARGET_P95 = 16.7, 25.0
WARMUP_S = 3

# Mars 2 (chapter 7), a level-45 hero with a Rare item-level-62 greatsword and Bleed; then an Elite pack and a Swarm burst
SCENE = """()=>{S=newState();S.sound=false;S.fx=true;S.level=45;S.best=70;S.autoPush=false;S.seenNotes=VERSION;
 S.equip.weapon=makeItem('greatsword',62,2);S.training={str:20,vit:20};S.talents={swift:5,keen:5,brutal:5};S.level=Math.max(S.level,60);S.mastery.greatsword.lvl=30;S.picks.greatsword={5:'cleave',15:'bleed'};
 document.querySelectorAll('.modal.show').forEach(m=>m.classList.remove('show'));setIdx(62);R.column=true;R.elitePack=true;
 const t=DIRECTOR.target;DIRECTOR.target=()=>1e3;callEvent('elite');direct(0);callEvent('burst');direct(0);DIRECTOR.target=t;
 for(let k=0;R.enemies.length<30&&k<60;k++){const a=k*0.7;spawnEnemy(false,ARENA_W/2+Math.cos(a)*(60+k*2),ARENA_H/2+Math.sin(a)*(80+k*2),k%3?'swarmer':'grunt');}
 const bleed=enemyHp(62)*0.3;// about what a crit bleed does at this stage (the scene's huge HP would make real ones round to nothing)
 window.__keep=setInterval(()=>{R.enemies.forEach((e,k)=>{e.max=e.hp=Math.max(e.hp,1e12);e.dmg=0;if(k%2===0&&!e.bleeds.length)e.bleeds=[{dps:bleed,t:3},{dps:bleed/2,t:2}];});
  R.hero.hp=stats().hp;R.spawnT=R.eventT=1e9;},100);
 return R.enemies.length;}"""

# Times each drawing function and the game update. draw() calls them by their global names, so wrapping the globals counts every call.
PROFILE = """()=>{window.__cost={};const wrap=n=>{const f=window[n];if(typeof f!=='function')return;window[n]=function(...a){const t=performance.now();try{return f.apply(this,a);}finally{__cost[n]=(__cost[n]||0)+performance.now()-t;}};};
 for(const n of ['update','draw','arenaImage','drawAura','drawEnemy','drawHero','drawParticles','numImage','eliteTag','updateHud'])wrap(n);
 window.__frames=[];let last=0;const tick=t=>{if(last)__frames.push(t-last);last=t;requestAnimationFrame(tick);};requestAnimationFrame(tick);}"""


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seconds', type=float, default=20)
    ap.add_argument('--throttle', type=float, default=4)
    ap.add_argument('--dpr', type=float, default=3)
    ap.add_argument('--warmup', type=float, default=WARMUP_S, help='seconds the scene runs before measuring')
    ap.add_argument('--floor', type=float, default=5, help='seconds the empty page is measured')
    a = ap.parse_args()
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=a.dpr, is_mobile=True, has_touch=True)
        page = await ctx.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        await page.goto((REPO / 'index.html').as_uri())
        await page.wait_for_function("typeof R==='object'&&document.getElementById('hptxt').textContent!=='HP'")  # booted
        n = await page.evaluate(SCENE)
        cdp = await ctx.new_cdp_session(page)
        await cdp.send('Emulation.setCPUThrottlingRate', {'rate': a.throttle})
        await page.wait_for_timeout(a.warmup * 1000)
        await page.evaluate(PROFILE)
        await page.wait_for_timeout(a.seconds * 1000)
        r = await page.evaluate("({f:__frames,c:__cost,n:R.enemies.filter(e=>!e.dead).length,bleed:R.enemies.filter(e=>e.bleeds.length).length,nums:R.fx.filter(f=>f.k==='t').length,dpr:devicePixelRatio,cv:[cv.width,cv.height]})")
        # The floor: what this browser needs per frame for an empty page, so the game's share can be told apart
        blank = await ctx.new_page()
        await blank.set_content('<!DOCTYPE html><body style="background:#000"></body>')
        await (await ctx.new_cdp_session(blank)).send('Emulation.setCPUThrottlingRate', {'rate': a.throttle})
        await blank.evaluate("window.__frames=[];let last=0;const tick=t=>{if(last)__frames.push(t-last);last=t;requestAnimationFrame(tick);};requestAnimationFrame(tick);")
        await blank.wait_for_timeout(a.floor * 1000)
        bf = sorted(await blank.evaluate("__frames"))
        floor = {'avg': statistics.mean(bf), 'p95': bf[int(len(bf) * 0.95)]}
        await b.close()
    win, acc, cur = [], 0, []
    for x in r['f']:  # average per 4 s window, to see whether it gets slower over time
        cur.append(x); acc += x
        if acc >= 4000:
            win.append(statistics.mean(cur)); cur, acc = [], 0
    f = sorted(r['f'])
    if not f:
        sys.exit('no frames were drawn')
    avg, p95 = statistics.mean(f), f[min(len(f) - 1, int(len(f) * 0.95))]
    print(f"Phone check: 390x844 at dpr {r['dpr']:g} (canvas {r['cv'][0]}x{r['cv'][1]}), CPU throttled x{a.throttle:g}, {a.seconds:g} s, {len(f)} frames")
    print(f"Scene: {n} enemies at the start, {r['n']} at the end, {r['bleed']} bleeding, {r['nums']} damage numbers on screen at the end")
    print(f"Frame time: average {avg:.1f} ms (target ≤ {TARGET_AVG}) {'pass' if avg <= TARGET_AVG else 'MISS'}, "
          f"95th percentile {p95:.1f} ms (target ≤ {TARGET_P95:g}) {'pass' if p95 <= TARGET_P95 else 'MISS'}; slowest {f[-1]:.1f} ms")
    print('Average per 4 s: ' + ' · '.join(f'{w:.1f}' for w in win) + ' ms')
    if len(win) > 1 and max(win) > 1.5 * min(win):
        print('UNSTABLE: the 4 s windows differ by more than 1.5x. CPU throttling depends on what else the computer is doing; run it again, '
              'and trust the lowest of a few runs (a real phone, through remote debugging, is the final word).')
    frames = len(f)
    c = r['c']
    inner = sum(c.get(k, 0) for k in ('arenaImage', 'drawAura', 'drawEnemy', 'drawHero', 'drawParticles', 'numImage', 'eliteTag'))
    parts = [('game update', c.get('update', 0)), ('HUD', c.get('updateHud', 0)), ('draw, all of it', c.get('draw', 0)),
             ('  background', c.get('arenaImage', 0)), ('  auras', c.get('drawAura', 0)), ('  enemies (sprites)', c.get('drawEnemy', 0)),
             ('  hero', c.get('drawHero', 0)), ('  particles', c.get('drawParticles', 0)), ('  damage numbers (cache)', c.get('numImage', 0)),
             ('  ELITE tags', c.get('eliteTag', 0)), ('  the rest (shadows, marks, number blits, rings)', c.get('draw', 0) - inner)]
    print('Per frame (ms, throttled):')
    for name, ms in parts:
        print(f"  {name:<50}{ms / frames:6.2f}")
    js = (c.get('update', 0) + c.get('updateHud', 0) + c.get('draw', 0)) / frames
    print(f"Game code (update + HUD + draw): {js:.1f} ms of the {avg:.1f} ms average frame; the rest is the browser's own work "
          f"(painting and putting the canvas on screen, garbage collection). Compare with the empty-page floor below.")
    print(f"Empty page with only a frame loop, same throttle and size: average {floor['avg']:.1f} ms, 95th percentile {floor['p95']:.1f} ms")
    if errors:
        print('Page errors: ' + '; '.join(errors[:3]))

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    asyncio.run(main())
