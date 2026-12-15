"""Browser tests for the game. Run before every commit:

    python tests/run_tests.py              all tests
    python tests/run_tests.py sheet boss   only tests whose name contains "sheet" or "boss"
    python tests/run_tests.py --times      also list the slowest tests

Needs Python 3 and Playwright, once:  pip install playwright  &&  python -m playwright install chromium
Tests run side by side (up to 8 at once; TEST_PARALLEL=n sets another number), each in its own browser context; output is printed
in a fixed order. The slowest tests (by the last run's times, kept in tests/.timings.json) start first.
Exits with code 1 if any test fails. Takes about 25 seconds.
"""
import asyncio, collections, contextvars, functools, hashlib, http.server, inspect, json, math, os, re, shutil, struct, sys, tempfile, threading, time, urllib.parse, zlib
sys.stdout.reconfigure(errors='backslashreplace')  # Windows consoles can't print every symbol
from pathlib import Path
from playwright.async_api import async_playwright

GAME = (Path(__file__).resolve().parent.parent / 'index.html').as_uri()
KEY = 'idleRpg_v0'
now = lambda: int(time.time() * 1000)  # for a save's lastSave: one from over a minute ago opens the offline summary, which covers the buttons
SAVE_V = 26  # current save format: migration tests expect old saves to end up here
results = []
_out = contextvars.ContextVar('out', default=None)  # each running test collects its own lines, printed in order


def check(name, ok, detail=''):
    results.append(ok)
    line = ('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  ({detail})')
    buf = _out.get()
    buf.append(line) if buf is not None else print(line)


async def tok(page, *names):
    """Computed colours of CSS tokens on :root, as 'rgb(r, g, b)' strings (tests follow the tokens, so a colour retune never breaks them)."""
    return await page.evaluate("""ns=>{const d=document.createElement('i');document.body.append(d);const o={};
      for(const n of ns){d.style.color=`var(--${n})`;o[n]=getComputedStyle(d).color;}d.remove();return o}""", list(names))


async def settle(page, js, timeout=2000):
    """Wait until js is true (instead of a fixed sleep that a busy machine can outrun); if it never is, go on and let the check report it."""
    try:
        await page.wait_for_function(js, timeout=timeout)
    except Exception:
        pass


async def booted(page):
    """Wait until the game has booted and drawn its HUD once (replaces fixed sleeps after loading)."""
    await page.wait_for_function("typeof R==='object'&&document.getElementById('hptxt').textContent!=='HP'")


# A made-up web address the tests serve the game's files on, straight from this folder (no server, nothing leaves the machine).
# Tests that reload need it: a page opened from disk (file://) can come back from a reload with its storage empty (about 1 in 2 under
# load), which the game would read as a new player. The game treats this address like a file on disk (SITE is false), not as its own site.
WEB = 'http://spaceidle.test/'


async def serve_file(route):
    path = ROOT / urllib.parse.unquote(route.request.url[len(WEB):].split('?')[0].split('#')[0])
    await (route.fulfill(path=path) if path.is_file() else route.fulfill(status=404))


async def open_game(browser, init_script='', web=False):
    """Open the game in a fresh browser context; returns (page, list of page errors). web=True: from WEB, for tests that reload."""
    ctx = await browser.new_context(viewport={'width': 400, 'height': 900})
    if web:
        await ctx.route(WEB + '**', serve_file)  # added after the offline block, so it answers first
    page = await ctx.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    if init_script:
        await page.add_init_script(init_script)
    await page.goto(WEB + 'index.html' if web else GAME)
    await booted(page)
    return page, errors


async def reload(page):
    """Reload the game and wait until it has booted. Only for a page opened with open_game(..., web=True) or served()."""
    assert not page.url.startswith('file:'), 'reloading a page opened from disk can lose its storage: open it with web=True'
    await page.reload()
    await booted(page)


def seed(save):
    """Init script that puts a save on the device once (not again on reload)."""
    return ("if(!sessionStorage.getItem('seeded')){sessionStorage.setItem('seeded','1');"
            f"localStorage.setItem('{KEY}',JSON.stringify({json.dumps(save)}));}}")


def save_v5(best, level, last_save, gold=0):
    item = lambda i, kind, extra: {'id': i, 'kind': kind, 'ilvl': 0, 'rar': 0, 'aff': {}, **extra}
    return {'v': 5, 'gold': gold, 'level': level, 'xp': 0, 'chapter': 1, 'stage': 1, 'best': best, 'autoPush': True,
            'training': {'str': 0, 'vit': 0, 'haste': 0, 'prec': 0, 'fer': 0}, 'autoSalv': 0,
            'mastery': {p: {'lvl': 0, 'xp': 0} for p in ('greatsword', 'shield', 'blunt')},
            'picks': {'greatsword': {}, 'shield': {}, 'blunt': {}}, 'bossDay': {'d': '', 'c': {}},
            'equip': {'weapon': item('a', 'greatsword', {'val': 10, 'hp': 18}),
                      'shield': item('b', 'shield', {'val': 30, 'block': 0.1})},
            'inv': [], 'lastSave': last_save}


def to_v16(it):
    # An item of an older save as the v16 migration leaves it: slot, main (was val) and substat (shield block, weapon attack speed); no hp
    n = {k: v for k, v in it.items() if k not in ('val', 'block', 'hp')}
    n.update(slot='offhand' if it['kind'] == 'shield' else 'weapon', main=it['val'],
             sub=it['block'] if it['kind'] == 'shield' else {'greatsword': 1.2, 'blunt': 0.8}[it['kind']])
    return n


def as_v16(save):
    # A copy of an older save in the current format (v16): items converted, the shield in the offhand, the 4 new slots empty
    eq = save['equip']
    return dict(save, v=16, equip={'weapon': to_v16(eq['weapon']), 'offhand': to_v16(eq['shield']), 'armour': None, 'helmet': None, 'boots': None, 'ring': None},
                inv=[to_v16(i) for i in save['inv']])


def same_item(got, old):
    # got (from the game) is old after the v16 and v18 migrations: its old lines kept (as T1 lines), a two-hander gains exactly one line from
    # the weapon pool (v16), and a gold, XP or drop line becomes another line (v18)
    want, got = to_v16(old), dict(got)
    aff, lines = want.pop('aff', {}), got.pop('lines')
    keys, kept = [l['key'] for l in lines], [k for k in aff if k not in ('gold', 'xp', 'drop')]
    extra = set(keys) - set(kept)
    if len(set(keys)) != len(keys) or not set(kept) <= set(keys) or any(l['tier'] != 1 for l in lines):
        return False
    if len(extra) != len(aff) - len(kept) + (old['kind'] == 'greatsword') or (old['kind'] == 'greatsword' and not extra <= {'dmg', 'aspd', 'crit', 'cdmg'}):
        return False
    return got == want


def same_items(got, old):
    return len(got) == len(old) and all(same_item(g, o) for g, o in zip(got, old))


def same_equip(got, old):
    # weapon and offhand (the old "shield") as before; each of the 4 new slots holds a plain Common item (the v16 filler)
    return (set(got) == {'weapon', 'offhand', 'armour', 'helmet', 'boots', 'ring'} and same_item(got['weapon'], old['weapon'])
            and same_item(got['offhand'], old['shield']) and all(got[s]['rar'] == 0 and got[s]['lines'] == [] for s in ('armour', 'helmet', 'boots', 'ring')))


async def test_boot_and_fight(browser):
    page, errors = await open_game(browser)
    try:
        await page.wait_for_function('R.threat>0||S.best>=0', timeout=20000)
        kills_or_cleared = True
    except Exception:
        kills_or_cleared = False
    check('boots and the hero kills enemies', kills_or_cleared and not errors, errors or 'no kills after 20s')
    for tab in ('hero', 'mastery', 'gear'):
        await (open_mastery(page) if tab == 'mastery' else page.click(f'[data-tab={tab}]'))
        await page.wait_for_timeout(200)
        text = await page.inner_text('#panel')
        check(f'{tab} tab renders', len(text) > 20 and not errors, errors or 'empty panel')
    await page.click('[data-a=settings]')
    await page.click('#settings [data-a=help]')
    shown = await page.is_visible('#modal.show')
    await page.click('[data-a=closeModal]')
    check('help opens and closes', shown and not await page.is_visible('#modal.show') and not errors, errors)
    await page.context.close()


async def test_old_save_migrates(browser):
    # A v2 save: no extra stats, greatsword without HP, missing training stats.
    it = lambda i, k, il, r: {'id': i, 'kind': k, 'ilvl': il, 'rar': r,
                              'val': (30 if k == 'shield' else 10) * 1.08 ** il * [1, 1.3, 1.7, 2.3][r],
                              **({'block': 0.1 + 0.02 * r} if k == 'shield' else {})}
    old = {'v': 2, 'gold': 5000, 'level': 5, 'xp': 0, 'chapter': 1, 'stage': 5, 'best': 8, 'autoPush': True,
           'training': {'str': 2, 'vit': 1},
           'mastery': {'greatsword': {'lvl': 3, 'xp': 0}, 'shield': {'lvl': 1, 'xp': 0}, 'blunt': {'lvl': 0, 'xp': 0}},
           'picks': {'greatsword': {}, 'shield': {}, 'blunt': {}},
           'equip': {'weapon': it('w', 'greatsword', 3, 0), 'shield': it('s', 'shield', 3, 1)},
           'inv': [it('i1', 'blunt', 8, 2), it('i2', 'greatsword', 9, 1)], 'lastSave': now()}
    page, errors = await open_game(browser, seed(old))
    st = await page.evaluate('({v:S.v,level:S.level,best:S.best,gold:S.gold,haste:S.training.haste,'
                             'gsMain:S.equip.weapon.main,gsHp:S.equip.weapon.hp,affs:S.inv.every(i=>i.lines&&i.lines.length===i.rar+(WEP[i.kind].twoHand?1:0))})')
    ok = (st['v'] >= 5 and st['level'] == 5 and st['best'] == 8 and st['gold'] >= 5000
          and st.get('haste') is None and st['gsMain'] > 0 and st.get('gsHp') is None and st['affs'])
    check('old save (v2) migrates and keeps progress', ok and not errors, errors or st)
    await page.click('[data-tab=gear]')
    await page.click('#panel .grid .tile >> nth=0')
    await page.click('#gsbox [data-a=equip]')
    await page.wait_for_timeout(1000)
    check('equipping from the bag works', not errors, errors)
    await page.context.close()


async def test_offline(browser):
    page, errors = await open_game(browser, seed(save_v5(4, 3, now() - 3 * 3600 * 1000)))
    modal = await page.inner_text('#mcard') if await page.is_visible('#modal.show') else ''
    gold = await page.evaluate('S.gold')
    check('offline progress after 3h away', 'while you were away' in modal.lower() and gold > 0 and not errors,
          errors or f'modal={modal[:40]!r} gold={gold}')
    await page.context.close()


async def test_offline_cap(browser):
    # 30h away: only 24h counts. The hero easily out-kills stage 1-5, so kills sit at the kill-rate cap: 0.15/s * 24h.
    page, errors = await open_game(browser, seed(save_v5(4, 3, now() - 30 * 3600 * 1000)))
    modal = await page.inner_text('#mcard') if await page.is_visible('#modal.show') else ''
    kills24, kills30, cap = await page.evaluate(
        '[fmt(Math.floor(OFFLINE_MAX_TPS*24*3600)),fmt(Math.floor(OFFLINE_MAX_TPS*30*3600)),OFFLINE_CAP_S]')
    ok = (cap == 24 * 3600 and '24h 0m' in modal and '24h cap reached' in modal
          and kills24 in modal and kills30 not in modal)
    check('offline: 30h away gives exactly 24h of progress, modal shows the 24h cap', ok and not errors,
          errors or f'modal={modal[:120]!r} expected kills {kills24}')
    help_ = await page.evaluate('HELP_HTML')
    check('offline: How to play names the 24h cap', 'up to 24 hours' in help_, help_[-300:])
    await page.context.close()


# Weak, unkillable hero: the boss can never die and neither can he, so only the timer can end the fight.
BOSS_SETUP = 'S.equip.weapon.main=1e-6;R.hero.immune=1e9;'
STEP = '(s)=>{for(let k=0;k<s*20;k++)update(0.05);}'


async def boss_case(browser, best):
    save = save_v5(best, 3, now())
    save.update(stage=10, autoPush=True)
    page, errors = await open_game(browser, seed(save))
    r = await page.evaluate(f'''()=>{{const step={STEP};{BOSS_SETUP}resetStage();R.hero.immune=1e9;
      step(59);const at59={{stage:S.stage,t:R.bossT}};
      step(2);const boss=R.enemies.find(e=>e.boss),m1=enrageMult(boss);updateHud();const txt=document.getElementById('bosstime').textContent;step(5);
      return {{at59,stage:S.chapter+'-'+S.stage,push:S.autoPush,t:R.bossT,m1,m2:enrageMult(boss),txt,alive:!boss.dead,
        bossFull:!boss||boss.hp>boss.max*0.999,toast:document.getElementById('toasts').innerText}};}}''')
    await page.context.close()
    return r, errors


async def test_boss_timer(browser):
    r, err = await boss_case(browser, 8)  # boss 1-10 never cleared; the hero is immune, so only the timer matters
    ok = (r['at59']['stage'] == 10 and r['stage'] == '1-10' and r['push'] is True and r['t'] == 0 and r['alive']
          and r['m1'] == 1.5 and r['m2'] == 2 and r['txt'] == 'Rage ×1.5' and "Time's up" not in r['toast'])
    check('boss timer: past 60 s the boss enrages (damage ×1.5 at once, ×2 five seconds later, "Rage ×1.5" on the banner) and the fight goes on', ok and not err, err or r)


async def test_boss_banner(browser):
    save = save_v5(68, 30, now())
    save.update(chapter=7, stage=10, autoPush=False)
    page, errors = await open_game(browser, seed(save))
    # Freeze the fight with the boss on the field, so the weak hero can't fall back to 7-9.
    await page.evaluate('update=()=>{};setIdx(69);spawnEnemy(true);')
    await page.wait_for_timeout(300)
    vis = lambda s: page.is_visible(s)
    shown = await vis('#bossui') and not await vis('#stwrap')
    name, t, hp = [await page.inner_text(s) for s in ('#bossname', '#bosstime', '#bosshp')]
    label, loot = await page.inner_text('#stagelbl') + ' ' + await page.inner_text('#stnum'), await page.inner_text('#sttxt')
    purple = await page.evaluate("getComputedStyle(document.getElementById('bossbar')).backgroundImage")
    urgent = await page.evaluate("R.bossT=8;updateHud();document.getElementById('bosstime').classList.contains('urgent')")
    B = (await tok(page, 'boss'))['boss']
    ok = (shown and name == 'Olympus Wyrm' and re.fullmatch(r'\d:\d\d', t) and ' / ' in hp
          and label == 'MARS 2 · VALLES MARINERIS Boss 10/10' and 'Dark Matter' in loot and B in purple and urgent)
    check('boss banner: name, purple HP bar and timer (red under 10s) on a boss stage; Dark Matter line, no stage bar',
          ok and not errors, errors or dict(shown=shown, name=name, t=t, hp=hp, label=label, loot=loot, purple=purple, urgent=urgent))
    await page.evaluate('setIdx(0)')
    await page.wait_for_timeout(300)
    hidden = not await vis('#bossui') and await vis('#stwrap') and await vis('#sttxt')
    check('boss banner: hidden on a normal stage, stage bar back', hidden and not errors, errors or hidden)
    await page.context.close()


async def test_hud(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("""()=>{const f=document.getElementById('frame').getBoundingClientRect(),hp=document.getElementById('hpwrap').getBoundingClientRect(),b=document.getElementById('push').getBoundingClientRect(),st=document.getElementById('stagerow').getBoundingClientRect();
      return {gone:document.querySelectorAll('#ctlrow,.slot,.skill,#prev,#next,.btn.arrow').length,gap:hp.top-f.bottom,
      tabs:[...document.querySelectorAll('.tab')].map(e=>[...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('').trim()),
      tabH:Math.min(...[...document.querySelectorAll('.tab')].map(e=>e.getBoundingClientRect().height)),
      push:document.getElementById('push').classList.contains('on'),pushIn:b.left>=st.left&&b.right<=st.right&&b.top>=st.top&&b.bottom<=st.bottom,pushH:b.height,pushW:b.width}}""")
    closed = not await page.is_visible('#panel')
    await page.click('[data-tab=gear]')
    await page.wait_for_timeout(400)
    opened = await page.is_visible('#panel') and await page.evaluate("document.querySelector('[data-tab=gear]').classList.contains('act')")
    await page.click('[data-tab=gear]')
    await page.wait_for_timeout(400)
    shut = not await page.is_visible('#panel')
    # damage numbers: never more than FX_TEXT_MAX at once, each gone after FX_TEXT_LIFE
    fx = await page.evaluate("""()=>{update=()=>{};R.fx=[];for(let k=0;k<20;k++)fxText(100,100,String(k),'#fff');
      const T=R.fx.filter(f=>f.k==='t');return {n:T.length,last:T[T.length-1].t,life:T[0].life,max:FX_TEXT_MAX,cfg:FX_TEXT_LIFE};}""")
    ok = (r['gone'] == 0 and r['gap'] < 12 and r['tabs'] == ['Home', 'Gear', 'Hero'] and r['tabH'] >= 44
          and r['push'] and r['pushIn'] and r['pushH'] >= 44 and r['pushW'] >= 44 and closed and opened and shut and fx['n'] == fx['max'] == 6 and fx['last'] == '19' and fx['life'] == fx['cfg'] == 0.6)
    check('HUD: no skills row and no stage arrows (the arena reaches down to the HP bar); the Auto-push toggle sits on the stage panel; the nav is Home, Gear, Hero; tabs open and close the panel; max 6 damage numbers',
          ok and not errors, errors or dict(r=r, closed=closed, opened=opened, shut=shut, fx=fx))
    await page.context.close()


SWIPE = """([dy,sel='#sheethead'])=>{const el=document.querySelector(sel),y=300,
  t=v=>new Touch({identifier:1,target:el,clientX:100,clientY:v}),
  ev=(type,v)=>el.dispatchEvent(new TouchEvent(type,{bubbles:true,cancelable:true,
    touches:v==null?[]:[t(v)],changedTouches:[t(v??y+dy)]}));
  ev('touchstart',y);for(let k=1;k<=6;k++)ev('touchmove',y+dy*k/6);ev('touchend',null);}"""


async def test_sheet(browser):
    ctx = await browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True)
    page = await ctx.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    await page.goto(GAME)
    await booted(page)
    open_ = lambda: page.evaluate("document.getElementById('app').classList.contains('sheeton')")
    res = {}
    for tab, close in (('hero', 'tab'), ('hero', 'x'), ('gear', 'outside'), ('hero', 'home'), ('hero', 'swipe'), ('gear', 'short')):
        await page.click(f'[data-tab={tab}]')
        want = {'gear': 'equipment'}.get(tab, tab)  # the Gear tab's sheet is called Equipment
        await settle(page, f"document.getElementById('app').classList.contains('sheeton')&&document.getElementById('sheettitle').textContent.toLowerCase()==='{want}'")
        title = await page.inner_text('#sheettitle')
        shown = await open_() and await page.is_visible('#panel') and title.lower() == want
        if close == 'tab':
            await page.click(f'[data-tab={tab}]')
        elif close == 'x':
            await page.click('[data-a=closeSheet]')
        elif close == 'outside':  # the dimmed game in the margin beside the window
            await page.mouse.click(4, 420)
        elif close == 'home':
            await page.click('.tab.homet')
        else:
            await page.evaluate(SWIPE, [120 if close == 'swipe' else 30])
        if close == 'short':  # it must stay open: give it the time it would take to close
            await page.wait_for_timeout(350)
        else:
            await settle(page, "!document.getElementById('app').classList.contains('sheeton')")
        res[f'{tab}/{close}'] = (shown, await open_())
    # Swiping down inside a list that is scrolled down scrolls it; it never closes the sheet.
    await page.evaluate("S.bagRows=BAG.maxRows;for(let k=0;k<60;k++)S.inv.push(makeItem('blunt',k,0));dirty();")
    await page.wait_for_timeout(200)
    await page.evaluate("document.querySelector('#panel .scroll').scrollTop=300")
    await page.evaluate(SWIPE, [150, '#panel .scroll .tile'])
    await page.wait_for_timeout(350)
    res['gear/scrolled-list'] = (True, not await open_())
    ok_close = all(sh and not still for k, (sh, still) in res.items() if not k.endswith('short'))
    short_stays = res['gear/short'] == (True, True)
    check('sheet: each tab opens its window; same tab, ✕, a tap on the dimmed game, Home and swipe down close it; a short drag snaps back',
          ok_close and short_stays and not errors, errors or res)
    # A window over the dimmed game, between the top strip and the nav with a margin; the game keeps running underneath.
    await page.click('[data-tab=hero]')
    await settle(page, "document.getElementById('app').classList.contains('sheeton')")
    await page.wait_for_timeout(350)  # the slide-up
    rects = {k: await page.evaluate(RECT, k) for k in ('#sheet', '#toprow', '#tabs', '#frame')}
    sh, fr = rects['#sheet'], rects['#frame']
    covers = (sh['t'] >= rects['#toprow']['b'] + 4 and sh['b'] <= rects['#tabs']['t'] - 4
              and sh['l'] >= 4 and sh['r'] <= 390 - 4 and sh['t'] <= fr['t'] + 20 and sh['b'] >= fr['b'])
    dim = await page.evaluate("getComputedStyle(document.getElementById('game'),'::after').backgroundColor")
    await page.evaluate('S.best=69;setIdx(69);R.hero.immune=1e9;')
    await settle(page, "R.enemies.some(e=>e.boss)&&R.bossT<BOSS_TIME_S-0.2", 5000)  # the boss is in and its clock runs
    a = await page.evaluate('({t:R.bossT,pos:R.enemies.map(e=>[e.x,e.y])})')
    await page.wait_for_timeout(800)
    b = await page.evaluate('({t:R.bossT,pos:R.enemies.map(e=>[e.x,e.y])})')
    running = b['t'] < a['t'] - 0.4 and a['pos'] and a['pos'] != b['pos']
    check('sheet: a window over the dimmed game, inside the top strip and the nav with a margin; the fight keeps running',
          covers and dim != 'rgba(0, 0, 0, 0)' and running and not errors, errors or dict(rects=rects, dim=dim, a=a, b=b))
    # Settings in the top strip still works with the menu open; modals show above the window.
    await page.click('[data-a=settings]')
    await page.click('#settings [data-a=help]')
    top = await page.evaluate("""()=>{const m=document.getElementById('mcard').getBoundingClientRect();
      return document.getElementById('modal').contains(document.elementFromPoint(m.left+m.width/2,m.top+20));}""")
    check('sheet: Settings works with the menu open; the help modal shows above the window', top and not errors,
          errors or dict(top=top))
    await ctx.close()


async def test_enemy_roles(browser):
    page, errors = await open_game(browser)
    # Which roles can roll at each stage index (400 rolls each); also spawn real packs and check each is one role.
    seen = await page.evaluate('''()=>{const out={};for(const i of [5,9,10,19,20,29,30,45]){setIdx(i);const s=new Set();
        for(let k=0;k<400;k++)s.add(pickRole());out[i]=[...s].sort().join(',');}
      setIdx(30);let mixed=0;for(let k=0;k<100;k++){if(new Set(rollPack().map(s=>s.role)).size!==1)mixed++;}
      out.mixed=mixed;return out;}''')
    exp = {'5': 'grunt', '9': 'grunt', '10': 'grunt,rusher', '19': 'grunt,rusher', '20': 'brute,grunt,rusher',
           '29': 'brute,grunt,rusher', '30': 'brute,grunt,rusher,swarmer', '45': 'brute,grunt,rusher,swarmer'}
    check('roles: none spawn before their first stage, one role per pack',
          all(seen[k] == v for k, v in exp.items()) and seen['mixed'] == 0 and not errors, errors or seen)
    kb = await page.evaluate('''()=>{setIdx(30);R.enemies=[];spawnEnemy(false,150,180,'grunt');spawnEnemy(false,150,180,'brute');const [g,b]=R.enemies;
        stunEnemy(b,1);stunEnemy(g,1);return {bs:b.stun,gs:g.stun};}''')
    check('roles: brute stuns last half as long', kb == {'bs': 0.5, 'gs': 1} and not errors, errors or kb)
    # Balance guard: gold and XP per threat, averaged over the roles by spawn weight, within ±10% of grunts only.
    avg = await page.evaluate('''()=>{const out={};for(const i of [0,10,20,30]){const open=Object.values(ENEMY_ROLES).filter(r=>r.from<=i);
        let th=0,loot=0;for(const r of open){th+=r.hp*r.w;loot+=r.loot*r.w;}
        out[i]=+(loot/th).toFixed(3);}return out;}''')
    print('     Gold per threat by first stage index:', avg)
    check('roles: gold and XP per threat stay within +/-10% of grunts', all(0.9 <= v <= 1.1 for v in avg.values()), avg)
    await page.context.close()


async def test_threat(browser):
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("""()=>{const o={},txt=()=>document.getElementById('sttxt').textContent,wipe=()=>{R.enemies=[];R.threat=0;R.clear=false;},
       kill1=role=>{spawnEnemy(false,100,100,role);const was=R.threat;kill(R.enemies.at(-1),{});return +(R.threat-was).toFixed(9);};
      o.of=Object.keys(ENEMY_ROLES).every(k=>threatOf({role:k})===ENEMY_ROLES[k].hp);
      S.autoPush=false;setIdx(30);o.kills=['grunt','rusher','brute','swarmer'].map(kill1);
      wipe();for(let k=0;k<74;k++)kill1('swarmer');o.before=R.clear;kill1('swarmer');o.after=R.clear;// 75 × 0.4 adds up to just under 30 in floating point
      wipe();for(const [v,x] of [[0,'0%'],[19.305,'64%'],[19.5,'65%'],[29.99,'99%'],[30,'100%'],[33.6,'100%']]){R.threat=v;updateHud();if(txt()!==x)o.bad=[v,txt()];}
      R.threat=18;updateHud();o.width=document.getElementById('stbar').style.width;
      R.death=true;S.best=60;endStage();o.death=[R.threat,stageIdx()];R.threat=12;S.best=25;S.autoPush=true;R.death=true;endStage();o.fall=[R.threat,stageIdx(),S.autoPush];
      wipe();S.best=60;S.autoPush=true;setIdx(30);R.threat=29.5;kill1('grunt');endStage();o.clear=[stageIdx(),R.threat];
      o.help=HELP_HTML.includes('Defeat enemies to fill the threat meter; elites drop better loot. Stage 5 has a champion, stage 10 a boss; past its timer (20s, 60s) it <b>enrages</b> and hits harder every 5s.');
      // elites: ×6 threat, ×10 from stage index 70 (a grunt 6 and a brute 18; 10 and 30 late), in the meter too; the meter flashes on an elite kill
      S.autoPush=false;const el=(i,role)=>{setIdx(i);R.threat=0;spawnEnemy(false,100,100,role,true);const e=R.enemies.at(-1);R.live=true;
        document.getElementById('stwrap').classList.remove('flash');kill(e,{});R.live=false;return [threatOf(e),+R.threat.toFixed(9),document.getElementById('stwrap').classList.contains('flash')]};
      o.elite=[el(30,'grunt'),el(30,'brute'),el(68,'grunt'),el(70,'grunt'),el(75,'brute')];
      setIdx(30);R.threat=0;document.getElementById('stwrap').classList.remove('flash');R.live=true;kill1('grunt');R.live=false;o.noFlash=document.getElementById('stwrap').classList.contains('flash');return o}""")
    check("threat: each enemy adds its role's HP; the stage clears at STAGE_THREAT (30), the bar shows a whole percentage, a death empties it; the help says so",
          r['of'] and r['kills'] == [1, 0.75, 3, 0.4] and not r['before'] and r['after'] and 'bad' not in r and r['width'] == '60%' and r['death'] == [0, 30]
          and r['fall'] == [0, 29, False] and r['clear'] == [31, 0] and r['help'] and not errors, (r, errors))
    check('meter: an elite grunt fills 6 and an elite brute 18 (×10 from stage index 70: 10 and 30); the meter flashes when an elite dies, not for others',
          r['elite'] == [[6, 6, True], [18, 18, True], [6, 6, True], [10, 10, True], [30, 30, True]] and not r['noFlash'], r)
    await page.context.close()


async def test_director(browser):
    page, errors = await open_game(browser, STILL)
    # 120 s on chapters 1, 4 and 8 with a hero who needs about one hit per grunt; the first 3 s of each stage don't count
    r = await page.evaluate("""()=>[2,32,72].map((i,k)=>{S.autoPush=false;S.best=99;setIdx(i);seedRnd(k+1);S.equip.weapon.main*=enemyHp(i)/stats().dmg;
      let n=0,low=0,over=0,most=0,stages=0,t=0;const clear=endStage;endStage=()=>{if(R.clear||R.death){t=0;stages++;}clear();};
      for(let s=0;s<2400;s++){R.hero.immune=9;update(.05);t+=.05;const T=threatTarget(),now=onScreen(),top=Math.max(0,...R.enemies.map(threatOf));
        most=Math.max(most,now.n);if(now.threat>T*1.5+top+1e-9)over++;if(t>3){n++;if(now.threat<T*.7)low++;}}
      endStage=clear;return {low:low/n,over,most,stages}})""")
    check('director: the arena stays busy (below 70% of the target less than 10% of the time), never more than half over it plus one enemy, never above 30 enemies',
          all(x['low'] < .1 and not x['over'] and 4 < x['most'] <= 30 and x['stages'] >= 2 for x in r) and not errors, (r, errors))
    r = await page.evaluate("""()=>{const o={};S.autoPush=false;setIdx(72);R.threat=0;const a=threatTarget();R.threat=.9*STAGE_THREAT;o.ramp=threatTarget()/a;
      o.targets=[1,2,4,5,8,20].map(DIRECTOR.target);
      seedRnd(4);o.group=0;for(let k=0;k<300;k++){setIdx(45);const T=threatTarget(),th=T*Math.random();spawnGroup({n:0,threat:th},T);const roles=new Set(R.enemies.map(e=>e.role)),sum=R.enemies.reduce((a,e)=>a+threatOf(e),0);
        if(roles.size!==1||R.enemies.length>4||th+sum-threatOf(R.enemies[0])>=T)o.group++;}
      S.equip.weapon.main=1e-9;const was=DIRECTOR.target;DIRECTOR.target=()=>200;setIdx(45);o.most=0;for(let k=0;k<1200;k++){R.hero.immune=9;update(.05);o.most=Math.max(o.most,onScreen().n);}DIRECTOR.target=was;
      setIdx(45);R.eventT=99;callEvent('ring');for(const role of ['brute','brute','swarmer','swarmer','grunt'])spawnEnemy(false,9,99,role);R.spawnT=0;/* 7.8 of 8 threat: a group would come, the ring doesn't fit */let t=0;while(R.queue.length&&t<9){R.hero.immune=9;update(.05);t+=.05;}o.waited=[+t.toFixed(2),R.enemies.length];return o}""")
    check('director: the target rises by 30% over a stage (1.27× at 90%); groups are one role and pass it by at most one enemy; 30 enemies is the limit even for a huge target; no groups while an event waits (3 s at most)',
          abs(r['ramp'] - 1.27) < 1e-9 and r['targets'] == [4, 5, 7, 8, 8, 8] and not r['group'] and r['most'] == 30 and 2.95 <= r['waited'][0] <= 3.05 and 9 <= r['waited'][1] <= 10
          and not errors, (r, errors))
    await page.context.close()


async def test_events(browser):
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("""()=>{const o={};S.autoPush=false;S.best=99;seedRnd(6);
      o.seen=[3,4,9,10,19,20,45].map(i=>{setIdx(i);const s=new Set();for(let k=0;k<400;k++)s.add(pickEvent());return [...s].sort().join()});
      o.tilt=[10,20,30,40,50].map(i=>{setIdx(i);const n={column:0,ring:0,burst:0,elite:0};for(let k=0;k<6000;k++)n[pickEvent()]++;return Object.values(n).map(x=>x/6000)});
      S.equip.weapon.main=1e-9;o.first=[];o.gaps=[];for(let s=0;s<8;s++){setIdx(5+s*6);if(isBoss())continue;let last=0;for(let t=0;t<1800;t++){R.hero.immune=9;const was=R.eventT;update(.05);
        if(was!==null&&R.eventT>was){(last?o.gaps:o.first).push(+((t-last)*.05).toFixed(2));last=t;}}}
      o.col=[4,12,25,47].flatMap(i=>{seedRnd(i);setIdx(i);S.equip.weapon.main=10;S.equip.weapon.main*=enemyHp(i)*1.5/stats().dmg;return [...Array(6)].map(()=>{let n=0;resetStage();const own=new Set();for(let t=0;t<4000&&!R.clear;t++){R.hero.immune=9;update(.05);
         if(R.pending&&R.pending.key==='column'&&R.pending.started)own.add(R.pending);}R.clear=false;return own.size;});});
      setIdx(45);R.eventT=99;R.threat=11.9;direct(.05);o.notYet=R.column;R.threat=12;direct(.05);o.forced=[R.column,R.eventT>98];setIdx(45);R.eventT=99;callEvent('column');R.queue=[];R.threat=15;direct(.05);o.twice=R.queue.length+!!R.pending;
      setIdx(2);R.eventT=99;R.threat=15;direct(.05);o.early=R.column;return o}""")
    want = [(40, 70, 0, 30), (40, 35, 50, 30), (40, 35, 25, 60), (80, 35, 25, 30), (40, 70, 25, 30)]
    check('events: only unlocked ones come, each chapter favours its own',
          r['seen'] == ['', 'column', 'column', 'column,elite,ring', 'column,elite,ring', 'burst,column,elite,ring', 'burst,column,elite,ring']
          and all(abs(x - y / sum(w)) < .03 for row, w in zip(r['tilt'], want) for x, y in zip(row, w)) and not errors, (r, errors))
    check('events: the first 6-9 s into a stage, then every 15-20 s; from stage 5 every stage gets a Column (at 40% of the meter at the latest, without touching the clock)',
          len(r['first']) >= 6 and len(r['gaps']) >= 24 and all(5.9 <= x <= 9.1 for x in r['first']) and all(14.9 <= x <= 20.1 for x in r['gaps']) and min(r['col']) >= 1
          and not r['notYet'] and r['forced'] == [True, True] and r['twice'] == 0 and not r['early'], r)
    r = await page.evaluate("""()=>{const o={bad:[],sides:new Set(),roles:new Set(),trim:[]};seedRnd(2);S.autoPush=false;S.equip.weapon.main=1e-9;
      for(let k=0;k<40;k++){setIdx(45);R.spawnT=R.eventT=999;R.column=true;const at=[],was=spawnEnemy,roll=rollEvent;let t=0,P=null,n=0;
        rollEvent=(...a)=>{const p=roll(...a);if(p){P=p;n=p.spots.length;}return p;};spawnEnemy=(...a)=>{was(...a);at.push([t,R.enemies.at(-1).x,R.enemies.at(-1).y,R.enemies.at(-1).role]);};
        callEvent('column');while((R.queue.length||R.pending)&&t<9){R.hero.immune=9;update(.05);t+=.05;}spawnEnemy=was;rollEvent=roll;
        const side=P.side,[sx,sy]=[at[0][1],at[0][2]],edge=[sy===GROUND_TOP+14,sx===ARENA_W-14,sy===ARENA_H-14,sx===14][side];o.sides.add(side);o.roles.add(P.role);
        if(n<5||n>8||at.length!==n||!edge||at.some(a=>a[1]!==sx||a[2]!==sy||a[3]!==P.role)||at.some((a,j)=>Math.abs(a[0]-j*EVENTS.column.gap[P.role])>.051))o.bad.push([P.role,side,n,at.map(a=>+a[0].toFixed(2)),edge]);}
      o.sides=o.sides.size;o.roles=o.roles.size;setIdx(45);
      for(let k=0;k<60;k++){const a=rollEvent({key:'column',budget:4},99,30,false),b=rollEvent({key:'burst',budget:4.5},99,30,false),c=rollEvent({key:'ring',budget:8},99,30,false);if(a.spots.length<5||b.spots.length<10||b.spots.length>11||c.spots.length>8)o.trim.push([a.spots.length,b.spots.length,c.spots.length]);}
      const R2=(room,free,late)=>rollEvent({key:'burst',budget:8},room,free,late)?.spots.length??null;o.fit=[R2(3.9,30,false),R2(99,9,false),R2(2,30,true),R2(-1,30,true),R2(99,3,true),R2(99,0,true)];
      // no markers: every event arrives in the tick it is rolled (rings and bursts whole, a Column's first enemy), and a pending event draws nothing
      const tg=DIRECTOR.target;DIRECTOR.target=()=>100;// room for everything
      o.warn=['ring','burst','column','elite'].map(key=>{setIdx(45);R.spawnT=R.eventT=999;R.column=R.elitePack=true;callEvent(key);update(.05);return [EVENTS[key].warn,R.enemies.length,R.pending?R.pending.spots.length:0]});
      DIRECTOR.target=tg;
      o.marks=typeof columnMarks;o.drawn=/pending/.test(draw.toString());setIdx(45);R.pending={key:'ring',t:.3,spots:[{x:120,y:200,role:'grunt'}]};draw();R.pending=null;
      R.hero.y=GROUND_MID;R.hero.x=ARENA_W/2;const sp=rollEvent({key:'ring',budget:8},99,30).spots,n=sp.length;o.even=sp.every((s,k)=>Math.abs(Math.hypot(s.x-R.hero.x,s.y-R.hero.y)-EVENTS.ring.radius)<.01&&Math.abs(((sp[(k+1)%n].a-s.a)%(2*Math.PI)+2*Math.PI)%(2*Math.PI)-2*Math.PI/n)<1e-6);
      o.inside=true;for(const [x,y] of [[15,70],[ARENA_W-15,70],[ARENA_W/2,ARENA_H-15]]){R.hero.x=x;R.hero.y=y;for(const key of ['ring','burst'])for(const s of rollEvent({key,budget:8},99,30).spots){const r=ENEMY_ROLES[s.role].r;if(s.x<r||s.x>ARENA_W-r||s.y<GROUND_TOP+r||s.y>ARENA_H-r)o.inside=false;}}return o}""")
    check('column: 5-8 enemies of one role enter at one spot on an edge straight away, one after another: rushers every 0.25 s and grunts every 0.45 s',
          not r['bad'] and r['sides'] == 4 and r['roles'] == 2 and not errors, (r['bad'][:3], r, errors))
    check('events: trimmed to their budget but not below their minimum; without room they come late and smaller, never at 30 enemies; rings are even and stay inside the arena',
          not r['trim'] and r['fit'] == [None, None, 5, 1, 3, None] and r['even'] and r['inside'], r)
    w = r['warn']
    check('no markers: no event waits or marks the ground; rings, bursts and Elite packs appear at once, a Column starts at once; nothing is drawn for a pending event',
          all(x[0] == 0 for x in w) and w[0][1] >= 6 and w[0][2] == 0 and w[1][1] >= 4 and w[1][2] == 0 and w[2][1] == 1 and w[2][2] >= 4 and w[3][1] >= 1 and w[3][2] == 0
          and r['marks'] == 'undefined' and not r['drawn'] and not errors, (w, r['marks'], r['drawn'], errors))
    await page.context.close()


async def test_clear_dust(browser):
    """v0.5.6.1: each stage clear pays CLEAR_DUST.dust ✦ (first clears and farm repeats) on stages at most CLEAR_DUST.range below the best; lower stages pay none."""
    page, errors = await open_game(browser)
    r = await page.evaluate("""(()=>{update=()=>{};S.best=30;S.autoPush=false;const pay=i=>{setIdx(i);const d=S.dust;R.clear=true;endStage();return S.dust-d;};
      return {cfg:[CLEAR_DUST.dust,CLEAR_DUST.range],first:pay(31),best:S.best,farm:pay(25),edge:pay(21),low:pay(20),old:pay(5)};})()""")
    check('Stardust per clear: +2 ✦ on a first clear and on farm repeats up to 10 below best, none further down',
          r == {'cfg': [2, 10], 'first': 2, 'best': 31, 'farm': 2, 'edge': 2, 'low': 0, 'old': 0} and not errors, (r, errors))
    await page.context.close()


# Recorded in v0.5.15 (240x230 arena; first recorded in v0.4.994) at the same seed: [second, who, x, y] of everything that spawned in 30 s on the Earth 4 boss stage
BOSS_SPAWNS = [[0.05, "boss", 175, 216], [0.65, "rusher", 122, 225], [0.65, "rusher", 117, 198], [4.15, "grunt", 216, 127], [5.85, "grunt", 238, 103], [5.85, "grunt", 244, 93], [9.15, "rusher", 7, 150], [10.85, "swarmer", 240, 198], [10.85, "swarmer", 231, 157], [10.85, "swarmer", 219, 171], [15.85, "brute", 94, 205], [16.7, "grunt", 157, 78], [16.7, "grunt", 150, 74], [20.05, "grunt", 31, 217], [20.05, "grunt", 42, 203], [20.05, "grunt", 35, 233], [25.85, "grunt", 226, 128], [25.85, "grunt", 243, 115], [25.85, "grunt", 231, 100]]


async def test_boss_spawns(browser):
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("""()=>{S.autoPush=false;S.best=60;S.equip.weapon.main=1e-9;seedRnd(5);setIdx(39);const out=[],was=spawnEnemy;let t=0;spawnEnemy=(...a)=>{was(...a);const e=R.enemies.at(-1);out.push([+t.toFixed(2),e.boss?'boss':e.role,Math.round(e.x),Math.round(e.y)]);};
      for(let k=0;k<600;k++){t+=.05;R.hero.immune=9;R.bossT=60;update(.05);if(k%100===99){for(const e of R.enemies)if(!e.boss)e.dead=true;R.enemies=R.enemies.filter(e=>!e.dead);}}return out}""")
    check('boss stages spawn exactly as recorded in v0.5.15 (same seed, same list)', r == BOSS_SPAWNS and not errors, (r, errors))
    await page.context.close()


async def test_ground(browser):
    # Nothing stands on the skyline: enemies, bosses and the hero stay below the horizon, also when pushed up into it
    page, errors = await open_game(browser)
    r = await page.evaluate('''()=>{const H=GROUND_TOP;let top=1e9,n=0,upper=0;const look=()=>{for(const e of [...R.enemies,{...R.hero,r:HERO_R}]){n++;top=Math.min(top,e.y-e.r-H);if(e.y<H+60)upper++;}};
        S.autoPush=false;S.equip.weapon.main=1e-9;for(const i of [3,9,14,19,34,39,75]){setIdx(i);for(let k=0;k<1200;k++){R.hero.immune=1e9;R.bossT=1e9;
            if(k%40===0){for(const e of R.enemies)e.y=H-40;R.hero.y=H;}if(k%200===0)R.enemies=R.enemies.filter(e=>e.boss);update(0.05);look();}}
        setIdx(5);return {top,n,upper,mid:R.hero.y===(H+ARENA_H)/2};}''')
    check('arena: enemies, bosses and the hero stay on the ground, never on the skyline; stages start in the middle of the ground',
          r['top'] >= -1e-9 and r['n'] > 5000 and r['upper'] > 100 and r['mid'] and not errors, errors or r)
    # At the top edge, whole sprites fit below the horizon on a normal phone (bosses tower above it, feet on the ground)
    ctx = await browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    phone = await ctx.new_page()
    await phone.goto(GAME)
    await booted(phone)
    heads = await phone.evaluate('''()=>{const V=VIEW,sky=ARENA_GROUND.horizon*V.k+V.oy,out=[],look=(n,d,size,r)=>{const q=spriteRect(120,GROUND_TOP+r*2,size[0],size[1],d.anchor[0],d.anchor[1],false);if(q.y<sky-1)out.push([n,Math.round(sky-q.y)]);};
        for(const r in ENEMY_SPRITES)for(const s of ENEMY_SPRITES[r])look(s,SPRITES.enemies[s],SPRITES.enemies[s].size,ENEMY_ROLES[r].r);
        for(const s in SPRITES.hero)look(s,SPRITES.hero[s],SPRITES.hero[s].cell,HERO_R);return out;}''')
    check('arena: at the top edge of the ground, no enemy or hero sprite reaches into the skyline', not heads, heads)
    await ctx.close()
    await page.context.close()


async def test_boss_balance(browser):
    page, errors = await open_game(browser)
    b = await page.evaluate('''()=>{S.autoPush=false;setIdx(39);update(0.05);const b=R.enemies.find(e=>e.boss),i=stageIdx();
        const r={hpOk:b.max>=enemyHp(i)*BOSS.hp*0.9&&b.max<=enemyHp(i)*BOSS.hp*1.1,dmgOk:b.dmg===enemyDmg(i)*BOSS.dmg,
          spd:b.spd===BOSS.spd,r:b.r===BOSS.r};
        R.hero.immune=1e9;b.x=R.hero.x+5;b.y=R.hero.y;b.atkCd=0;b.stun=0;update(0.05);r.atk=Math.abs(b.atkCd-BOSS.atk)<0.06;
        const old=BOSS.hp;BOSS.hp=2;setIdx(39);update(0.05);const b2=R.enemies.find(e=>e.boss);r.edit=b2.max<=enemyHp(i)*2.2;BOSS.hp=old;
        return r;}''')
    check('boss: stats come from the BOSS table', all(b.values()) and not errors, errors or b)
    adds = await page.evaluate('''()=>{S.autoPush=false;setIdx(39);S.equip.weapon.main=1e-9;let most=0,seen=0;
        for(let k=0;k<6000;k++){R.hero.immune=1e9;R.bossT=1e9;update(0.05);const n=R.enemies.filter(e=>!e.boss).length;
          most=Math.max(most,n);seen+=n;}return {most,seen,stage:S.stage};}''')
    check('boss: never more than 3 adds on a boss stage', adds['most'] <= 3 and adds['seen'] > 0 and adds['stage'] == 10
          and not errors, errors or adds)
    await page.context.close()


LAYOUT_FILL = '''()=>{S.level=24;S.gold=5e4;S.best=33;setIdx(33);S.mastery.greatsword.lvl=12;S.mastery.shield.lvl=6;
  for(let k=0;k<30;k++)S.inv.push(makeItem(['greatsword','blunt','shield'][k%3],20+k%10,k%4));S.inv.length=30;dirty();}'''
RECT = '''sel=>{const b=document.querySelector(sel).getBoundingClientRect();return {l:b.left,t:b.top,r:b.right,b:b.bottom,w:b.width,h:b.height};}'''


async def test_layout(browser):
    async def one(w, h):  # the three sizes run side by side; their checks are reported in order afterwards
        found = []
        chk = lambda *a: found.append(a)
        phone = w < 820
        ctx = await browser.new_context(viewport={'width': w, 'height': h})
        page = await ctx.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        await page.goto(GAME)
        await booted(page)
        await page.evaluate(LAYOUT_FILL)
        await page.wait_for_timeout(150)
        full = await page.evaluate(RECT, '#cv')  # phone: no panel open yet, the arena gets the space
        scrolls, sideways, hero_fit = [], [], []
        inside = lambda b: b['l'] >= 0 and b['t'] >= 0 and b['r'] <= w + 0.5 and b['b'] <= h + 0.5
        bag_room = None
        for tab, subs in (('hero', (None,)), ('mastery', ('greatsword', 'shield', 'blunt')), ('gear', (None, 'stats', 'salv'))):
            await (open_mastery(page) if tab == 'mastery' else page.click(f'[data-tab={tab}]'))
            for sub in subs:
                if sub == 'salv':  # salvage mode with everything selectable selected
                    await page.click('[data-a=gearView][data-k=""]')
                    await page.click('[data-a=salvMode]')
                    await page.click('[data-a=salvChip][data-k=n]')
                elif sub == 'stats':
                    await edge_view(page, 'stats')
                elif sub:
                    await page.click(f'.seg [data-k={sub}]')
                await page.wait_for_timeout(150)
                if await page.evaluate('document.documentElement.scrollHeight>innerHeight||document.body.scrollHeight>innerHeight'):
                    scrolls.append(f'{tab}/{sub}')
                # Nothing may scroll sideways: not the page, and no element inside it.
                side = await page.evaluate('''()=>{const bad=[];if(document.documentElement.scrollWidth>innerWidth)bad.push('page');
                    for(const el of document.querySelectorAll('#app *')){const o=getComputedStyle(el).overflowX;
                      if((o==='auto'||o==='scroll')&&el.scrollWidth>el.clientWidth+1)bad.push(el.className||el.tagName);}return bad;}''')
                if side:
                    sideways.append(f'{tab}/{sub}: {side}')
                if tab == 'gear' and sub is None:  # the bag keeps room for at least one row of tiles under the doll
                    bag_room = await page.evaluate("[document.querySelector('#panel .scroll').getBoundingClientRect().height,document.querySelector('#panel .grid .tile').getBoundingClientRect().height]")
                if tab == 'hero' or sub == 'stats':  # stat rows and buy buttons: touch-sized and inside the panel (with a breakdown open too)
                    if sub == 'stats':
                        await page.click('[data-a=stat][data-k=aps]')
                        await page.wait_for_timeout(100)
                    hero_fit.append(await page.evaluate('''(h=>{const p=document.querySelector(h?'#home':'#panel .scroll').getBoundingClientRect();
                      const els=[...document.querySelectorAll(h?'#home .tbuy':'#panel .statrow')];
                      return {n:els.length,minh:Math.min(...els.map(e=>e.getBoundingClientRect().height)),
                        out:els.filter(e=>{const r=e.getBoundingClientRect();return r.left<p.left-0.5||r.right>p.right+0.5}).length}})''', tab == 'hero'))
        chk(f'layout {w}x{h}: Home Training buttons and Gear › Stats rows fit their box, all at least 44px tall; the bag shows at least one row of tiles under the doll',
              len(hero_fit) == 2 and all(x['n'] >= 2 and x['minh'] >= 44 - 1e-3 and not x['out'] for x in hero_fit) and bag_room and bag_room[0] >= bag_room[1] + 8, (hero_fit, bag_room))
        bar = await page.evaluate(RECT, '.bagbar')
        tiles = await page.evaluate("[...document.querySelectorAll('#panel .grid .tile')].map(t=>t.getBoundingClientRect().width)")
        cols = await page.evaluate("getComputedStyle(document.querySelector('.grid')).gridTemplateColumns.split(' ').length")
        chk(f'layout {w}x{h}: gear grid has {7 if not phone else 6} tiles per row, each at least 44px; the bag bar is on screen',
              len(tiles) == 30 and min(tiles) >= 44 and cols == (6 if phone else 7) and inside(bar) and bar['h'] >= 44, dict(tiles=tiles[:5], cols=cols, bar=bar))
        # Bag header: count, auto-salvage, sort and Salvage fit on one line (longest auto-salvage label too); the buy tile is last in the bag
        # while a row can be bought (affordable, too dear), gone when maxed
        fits = []
        await page.click('[data-a=salvCancel]')
        for rows, gold, auto in ((0, 5e4, 3), (6, 0, 2), (10, 0, 0)):
            await page.evaluate(f'S.bagRows={rows};S.gold={gold};S.autoSalvR=RAR.map((r,i)=>i<{auto});dirty();')
            await page.wait_for_timeout(120)
            fits.append(await page.evaluate('''()=>{const b=document.querySelector('.baghead'),r=b.getBoundingClientRect();
              return [...b.children].every(c=>{const q=c.getBoundingClientRect();return q.left>=r.left-.5&&q.right<=r.right+.5&&q.height<=48&&c.scrollWidth<=c.clientWidth+1;})
                &&!!document.querySelector('#panel .grid>.buyt:last-child')===(S.bagRows<BAG.maxRows);}'''))
        await page.evaluate('S.bagRows=0;S.gold=5e4;S.autoSalvR=[false,false,false,false];dirty();')
        chk(f'layout {w}x{h}: the bag header fits on one line; the buy tile comes last (affordable, too dear, maxed)', all(fits), fits)
        await page.click('[data-tab=hero]')  # from 900px wide the gear tab is a dialog over the arena
        arena = await page.evaluate(RECT, '#cv')
        panel = await page.evaluate(RECT, '#panel')
        nav = await page.evaluate(RECT, '#tabs')
        chk(f'layout {w}x{h}: the page never scrolls, on every tab and sub-tab', not scrolls and not errors, errors or scrolls)
        chk(f'layout {w}x{h}: nothing scrolls sideways', not sideways, sideways)
        if phone:
            sheet = await page.evaluate(RECT, '#sheet')
            ok = (inside(full) and full['w'] >= w - 20 and full['h'] >= h * 0.38 and inside(sheet) and panel['h'] >= 150
                  and inside(nav) and nav['b'] >= h - 1 and sheet['b'] <= nav['t'] + 0.5)
            chk(f'layout {w}x{h}: arena fills the top of the screen; the menu sheet fits above the nav',
                  ok, dict(full=full, sheet=sheet, panel=panel, nav=nav))
        else:
            side = arena['r'] <= panel['l'] and arena['t'] < panel['b'] and panel['t'] < arena['b']
            chk(f'layout {w}x{h}: arena fully visible, arena and panel side by side', inside(arena) and side and arena['h'] >= 400,
                  (arena, panel))
        await ctx.close()
        return found
    for found in await asyncio.gather(*(one(w, h) for w, h in ((390, 844), (360, 640), (1280, 800)))):
        for a in found:
            check(*a)


async def test_settings(browser):
    page, errors = await open_game(browser, seed(save_v5(12, 6, now())))
    await page.click('[data-a=settings]')
    shown = await page.is_visible('#settings.show')
    text = await page.inner_text('#settings')
    # the Auto-salvage row opens the Auto-salvage sheet over the gear tab; its label in Settings follows the switches
    await tap(page, '#settings [data-a=gsAuto]')
    await tap(page, '#gsbox [data-a=asR][data-k="1"]')
    auto = await page.evaluate(f"[S.autoSalvR[1],{GS},document.getElementById('settings').classList.contains('show')]")
    await tap(page, '#gsbox [data-a=gsClose]')
    await tap(page, '[data-a=settings]')
    auto.append(await page.inner_text('#autosalvv'))
    await page.click('#settings [data-a=save]')
    await page.wait_for_timeout(300)
    saved = 'Saved' in await page.inner_text('#toasts')
    await page.click('#settings [data-a=wipe]')
    await page.click('#settings [data-a=wipe]')
    await page.wait_for_timeout(300)
    st = await page.evaluate('({best:S.best,level:S.level,toast:document.getElementById("toasts").innerText})')
    await page.click('[data-a=closeSettings]')
    closed = not await page.is_visible('#settings.show')
    ok = (shown and 'Space IDLE v' in text and saved and st['best'] == -1 and st['level'] == 1
          and 'Save reset' in st['toast'] and closed and auto == [True, 'auto', False, 'Uncommon'])
    check('settings: opens from the gear button; auto-salvage, Save now and Reset save work', ok and not errors,
          errors or (shown, text[:60], auto, saved, st, closed))
    await page.context.close()


async def test_v5_migrates_to_v6(browser):
    save = save_v5(15, 7, now(), gold=1234)
    it = lambda i, kind, rar: {'id': i, 'kind': kind, 'ilvl': 5, 'rar': rar, 'aff': {}, 'val': 20,
                               **({'block': 0.1} if kind == 'shield' else {})}
    save['inv'] = [it('c', 'blunt', 0), it('r', 'shield', 2), it('e', 'blunt', 3), it('e2', 'shield', 3)]
    page, errors = await open_game(browser, seed(save))
    st = await page.evaluate('({v:S.v,best:S.best,level:S.level,equip:S.equip,inv:S.inv,training:S.training,picks:S.picks})')
    locks = {i['id']: i.get('locked') for i in st['inv']}
    strip = lambda items: [{k: v for k, v in i.items() if k != 'locked'} for i in items]
    ok = (st['v'] >= 8 and locks == {'c': False, 'r': False, 'e': True, 'e2': True}
          and st['equip']['weapon'].get('locked') is False and st['equip']['offhand'].get('locked') is False
          and same_items(strip(st['inv']), save['inv']) and same_equip({k: strip([v])[0] for k, v in st['equip'].items()}, save['equip'])
          and st['best'] == 15 and st['level'] == 7 and st['training'] == {k: save['training'][k] for k in ('str', 'vit')} and st['picks'] == save['picks'])
    check('v5 save migrates: Epics locked, others unlocked, nothing else changed', ok and not errors, errors or st)
    await page.context.close()


async def test_training_marker(browser):
    """v0.5.16: Hero is Talents | Mastery; Training sits on Home (gold buttons when affordable, no tab marker);
    the Hero badge shows for a free talent point or a waiting Mastery pick."""
    page, errors = await open_game(browser)
    await page.evaluate('update=()=>{};S.gold=0;')
    await page.click('[data-tab=hero]')
    await page.wait_for_timeout(150)
    seg = await page.evaluate("[...document.querySelectorAll('#panel .seg[data-x],#panel>.seg button')].map(b=>b.textContent.trim())")
    await page.click('[data-tab=hero]')
    badge = lambda: page.is_visible('#hbadge')

    async def gold(g):
        await page.evaluate(f'S.gold={g};R.homeT=0;renderHome()')
        await page.wait_for_timeout(250)
    await gold(0)
    none = not await badge() and await page.evaluate("document.querySelectorAll('#home .tcl').length") == 2
    await gold(16)  # Strength and Vitality (15 g) become affordable: gold buttons on Home, no badge
    gold_btns = await page.evaluate("document.querySelectorAll('#home .tcl .buy.afford').length")
    quiet = not await badge()
    await page.evaluate("S.level=TALENT_PTS.first")
    await page.wait_for_timeout(250)
    talent = await badge()
    await page.evaluate("S.level=1;S.mastery.greatsword.lvl=5;S.equip.weapon=makeItem('greatsword',0,0);dirty()")
    await page.wait_for_timeout(250)
    pick = await badge()
    ok = seg[:2] == ['Talents', 'Mastery'] and none and gold_btns == 2 and quiet and talent and pick
    check('Hero tab: Talents | Mastery; Training on Home shows gold buttons when affordable and no badge; the Hero badge marks a free talent point or a Mastery pick',
          ok and not errors, errors or dict(seg=seg, none=none, gold_btns=gold_btns, quiet=quiet, talent=talent, pick=pick))
    await page.context.close()


# Gear setup: frozen fight; Rare iLvl-40 hammer + shield equipped; a bag with one clear upgrade (UP), locked items
# (LOCK, Epic E1), Commons C1-C3, Uncommons U1-U2, a Rare R1. Nothing is "new" except where a test says so.
GEAR_SETUP = """()=>{update=()=>{};S.gold=0;S.equip.weapon=makeItem('blunt',40,2);S.equip.offhand=makeItem('shield',40,2);
  const mk=(id,kind,il,rar,lock)=>{const it=makeItem(kind,il,rar);it.id=id;it.locked=!!lock;return it;};
  S.inv=[mk('LOCK','blunt',1,0,true),mk('UP','greatsword',90,2),mk('C1','blunt',2,0),mk('C2','shield',3,0),mk('C3','greatsword',1,0),
   mk('U1','blunt',4,1),mk('U2','shield',2,1),mk('R1','shield',5,2),mk('E1','blunt',6,3,true)];dirty();}"""
UNLOCKED_NOT_UP = ['C1', 'C2', 'C3', 'R1', 'U1', 'U2']


async def gear_page(browser, web=False):
    page, errors = await open_game(browser, web=web)
    await page.evaluate(GEAR_SETUP)
    await page.click('[data-tab=gear]')
    await page.wait_for_timeout(100)
    return page, errors


async def card(page, item_id):  # a bag tile opens Compare
    await tap(page, f'#panel .tile[data-id="{item_id}"]')
    await page.wait_for_selector('#gsbox[data-v=cmp]')


async def tap(page, sel):  # a click, then the next frame's redraw
    await page.click(sel)
    await page.wait_for_timeout(80)


GS = "(()=>{const b=document.getElementById('gsbox');return document.getElementById('gsheet').hidden?null:b.dataset.v})()"


LOCK_SETUP = """()=>{S.inv=[makeItem('blunt',5,1)];const epicDrop=makeItem('shield',5,3);giveItem(epicDrop);
  const full=[];for(let k=0;k<invCap();k++)full.push(makeItem('blunt',1,0));const keep=S.inv;S.inv=full;
  const e2=makeItem('blunt',1,3);giveItem(e2);const overCap=S.inv.length===invCap()+1&&S.inv.includes(e2);
  S.inv=keep;dirty();return {epicLocked:epicDrop.locked===true,commonLocked:S.inv[0].locked,overCap};}"""


async def test_item_lock(browser):
    page, errors = await open_game(browser, web=True)
    r = await page.evaluate(LOCK_SETUP)
    await page.click('[data-tab=gear]')
    first = await page.evaluate('S.inv[0].id')
    await card(page, first)
    await tap(page, '#gsbox [data-a=lock]')
    await page.wait_for_timeout(100)
    disabled = await page.is_disabled('#gsbox [data-a=salv]')  # Compare stays open and updates
    padlock = await page.evaluate(f'!!document.querySelector(\'#panel .tile[data-id="{first}"] .tlk\')')
    await tap(page, '#gsbox [data-a=gsClose]')
    await page.evaluate('saveGame()')
    await reload(page)
    after = await page.evaluate(f'(S.inv.find(i=>i.id==="{first}")||{{}}).locked')
    await page.click('[data-tab=gear]')
    await card(page, first)
    disabled2 = await page.is_disabled('#gsbox [data-a=salv]')
    # equip, then equip the old weapon back: the lock stays with the item
    await tap(page, '#gsbox [data-a=equip]')
    eq = await page.evaluate('S.equip.weapon.locked')
    await tap(page, '#gsbox [data-a=gsClose]')
    back = await page.evaluate(f'S.inv.find(i=>i.kind!=="shield"&&i.id!=="{first}").id')
    await card(page, back)
    await tap(page, '#gsbox [data-a=equip]')
    kept = await page.evaluate(f'S.inv.find(i=>i.id==="{first}").locked')
    ok = (r['epicLocked'] and r['commonLocked'] is False and r['overCap'] and disabled and padlock and after is True
          and disabled2 and eq is True and kept is True)
    check('item lock: toggles in Compare, survives reload, blocks salvage, kept through equip; Epics drop locked and fit a full bag',
          ok and not errors, errors or dict(r=r, disabled=disabled, padlock=padlock, after=after, disabled2=disabled2, eq=eq, kept=kept))
    await page.context.close()


async def test_gear_grid(browser):
    page, errors = await gear_page(browser)
    r = await page.evaluate("""()=>[...document.querySelectorAll('#panel .grid .tile[data-id]')].map(t=>{const it=findItem(t.dataset.id);
      return {id:t.dataset.id,up:!!t.querySelector('.tup'),lock:!!t.querySelector('.tlk'),il:t.querySelector('.til').textContent,
       ilOk:t.querySelector('.til').textContent==='iL '+it.ilvl,rc:t.style.getPropertyValue('--rc')===RAR[it.rar].c,a:t.dataset.a,fresh:!!t.querySelector('.tnew')};})""")
    ids = sorted(t['id'] for t in r)
    markers = {t['id']: (t['up'], t['lock']) for t in r}
    want = {i: (i == 'UP', i in ('LOCK', 'E1')) for i in ids}
    tiles_ok = (ids == sorted(['LOCK', 'UP', 'C1', 'C2', 'C3', 'U1', 'U2', 'R1', 'E1']) and markers == want
                and all(t['ilOk'] and t['rc'] and t['a'] == 'cmp' and not t['fresh'] for t in r))
    # The doll: Helmet, Armour, Boots left of Leo; Weapon, Offhand, Ring right; empty slots show a dim icon; ▲ where the bag holds an upgrade
    top = await page.evaluate("""()=>{const box=e=>e.getBoundingClientRect(),leo=box(document.querySelector('.leo')),T=s=>document.querySelector(`.dslot[data-slot=${s}]`);
      const st=stats(),y=s=>box(document.querySelector(s)).top;
      return {left:['helmet','armour','boots'].map(s=>box(T(s)).right<=leo.left&&T(s).closest('.dcol')===document.querySelectorAll('.dcol')[0]),
       right:['weapon','offhand','ring'].map(s=>box(T(s)).left>=leo.right&&T(s).closest('.dcol')===document.querySelectorAll('.dcol')[1]),
       labels:[...document.querySelectorAll('.dlab')].map(l=>l.textContent),
       empty:['armour','helmet','boots','ring'].map(s=>{const t=T(s).querySelector('.tile.slot0');return !!t&&!!t.querySelector('svg')&&t.dataset.a==='slot'}),
       slots:SLOTS.every(s=>T(s.id).querySelector('.tile').dataset.a==='slot'),
       il:T('weapon').querySelector('.til').textContent,ups:SLOTS.filter(s=>T(s.id).querySelector('.tup')).map(s=>s.id),
       power:document.getElementById('shpow').innerText,wantPower:'Power '+fmt(powerOf(st)),strip:!!document.querySelector('.gstrip'),
       order:[y('.doll'),y('.gbtns'),y('.baghead'),y('#panel .grid')],
       bag:document.querySelector('.baghead').innerText.replace(/\\s+/g,' '),auto:!!document.querySelector('.baghead [data-a=gsAuto]'),
       sort:!!document.querySelector('.baghead [data-a=gsSort]'),salv:!!document.querySelector('.baghead [data-a=salvMode]'),
       best:!!document.querySelector('.gbtns [data-a=equipBest]:not(.none)'),stats:!document.querySelector('#panel [data-a=gearView][data-k=stats]')&&!!document.querySelector('#frame [data-a=gearView][data-k=stats][aria-label=Stats]')&&!!document.querySelector('#frame [data-k=codex][aria-label=Collection]'),
       last:document.querySelector('#panel .grid>:last-child').className,first:document.querySelector('#panel .grid .tile').dataset.id,
       badge:document.getElementById('gbadge').textContent,green:document.getElementById('gbadge').classList.contains('okb'),badgeOn:!document.getElementById('gbadge').hidden}}""")
    top_ok = (all(top['left']) and all(top['right']) and top['labels'] == []
              and all(top['empty']) and top['slots'] and top['il'] == 'iL 40' and top['ups'] == ['weapon']
              and top['power'] == top['wantPower'] and not top['strip'] and top['order'] == sorted(top['order'])
              and top['bag'].startswith('BAG 9 / 30') and not top['auto'] and top['sort'] and top['salv'] and top['best'] and top['stats']
              and 'buyt' in top['last'] and top['first'] == 'UP' and top['badge'] == '1' and top['green'] and top['badgeOn'])
    # Sort & filter sheet: Item level sorts the bag; a slot filter and a rarity filter hide items ("n hidden"); all kept in the save
    await tap(page, '.baghead [data-a=gsSort]')
    await tap(page, '#gsbox [data-a=bagSort][data-k=ilvl]')
    order = await page.evaluate("[...document.querySelectorAll('#panel .grid .tile[data-id]')].map(t=>findItem(t.dataset.id).ilvl)")
    await tap(page, '#gsbox [data-a=bagSlot][data-k=offhand]')
    await tap(page, '#gsbox [data-a=bagRar][data-k="0"]')
    filt = await page.evaluate("""({ids:[...document.querySelectorAll('#panel .grid .tile[data-id]')].map(t=>t.dataset.id),note:document.querySelector('#panel .gbag>p.small')?.textContent,
      saved:[S.bagSort,S.bagSlot,S.bagRar.join()]})""")
    await tap(page, '#gsbox [data-a=bagSlot][data-k=all]')
    await tap(page, '#gsbox [data-a=bagRar][data-k="0"]')
    await tap(page, '#gsbox [data-a=gsBack]')
    closed = await page.evaluate(GS)
    # Auto-salvage sheet (from the Salvage screen): rarity switches and the item level filter, also reached from Settings
    await tap(page, '.baghead [data-a=salvMode]')
    await tap(page, '.chips [data-a=gsAuto]')
    await tap(page, '#gsbox [data-a=asR][data-k="0"]')
    await tap(page, '#gsbox [data-a=asL][data-k="5"]')
    auto = await page.evaluate("[S.autoSalvR,S.autoSalvL,autoLabel(),document.querySelector('#gsbox [data-a=asR][data-k=\"0\"]').getAttribute('aria-checked')]")
    await tap(page, '#gsbox [data-a=gsClose]')
    await tap(page, '[data-a=salvCancel]')
    # Two-handed weapon: the shield stays in the offhand, dimmed, "2H held"; no upgrades in the bag: no badge
    await page.evaluate("S.equip.weapon=makeItem('greatsword',95,3);S.inv=S.inv.filter(i=>i.id!=='UP');dirty();")
    await page.wait_for_timeout(250)
    held = await page.evaluate("(t=>t&&[t.innerText,getComputedStyle(t.querySelector('.pxi,svg')).filter])(document.querySelector('.dslot[data-slot=offhand] .tile.held'))")
    no_badge = not await page.is_visible('#gbadge') and await page.evaluate("document.querySelector('.gbtns .eb').classList.contains('none')")
    filt_ok = (sorted(filt['ids']) == ['R1', 'U2'] and filt['note'] == '7 items hidden by Sort & filter' and filt['saved'] == ['ilvl', 'offhand', 'false,true,true,true'])
    ok = (tiles_ok and top_ok and order == sorted(order, reverse=True) and filt_ok and closed is None
          and auto == [[True, False, False, False], 5, 'Common · 5+ below', 'true'] and held and held[0] == '2H HELD' and 'grayscale' in held[1] and no_badge)
    check('gear tab: no stat strip, Power in the header; doll (no slot labels), Equip best (hidden with nothing better; Stats and Collection sit on the arena edge), bag header (Auto-salvage in the Salvage screen), bag in that order; slots open the slot panel, tiles open Compare; '
          'Sort & filter (Item level, slot and rarity filters, "n hidden") and Auto-salvage sheets work and save; "2H held" with a two-hander',
          ok and not errors, errors or dict(top={k:v for k,v in top.items() if k!='left' and k!='right'}, order=order, filt=filt, closed=closed, auto=auto, held=held, no_badge=no_badge))
    await page.context.close()


async def test_slot_panel(browser):
    page, errors = await gear_page(browser)
    await page.evaluate("S.inv.push(Object.assign(makeItem('helmet',40,2),{id:'HEL'}));S.bagSort='best';dirty();")
    await tap(page, '.dslot[data-slot=weapon] .tile')
    await page.wait_for_selector('#gsbox[data-v=slot]')
    w = await page.evaluate("""(()=>{const rows=[...document.querySelectorAll('#gsbox .irowb')];
      const want=S.inv.filter(i=>i.slot==='weapon').map(i=>[i.id,compare(i).dPower]).sort((a,b)=>b[1]-a[1]);
      return {ids:rows.map(r=>r.dataset.id),want:want.map(x=>x[0]),d:rows.map(r=>[r.querySelector('.rp b').className,r.querySelector('.rp b').textContent]),
       wantD:want.map(([,d])=>{d=Math.round(d);return d>0?['up','+'+fmt(d)+' ▲']:d<0?['down','−'+fmt(-d)+' ▼']:['zero','0']}),
       eq:document.querySelector('#gsbox .eqcard').innerText,head:document.querySelector('#gsbox .gsh h2').textContent,
       cnt:document.querySelector('#gsbox .gsrow .sgrp').textContent,glow:!!document.querySelector('.dslot[data-slot=weapon].glow'),
       title:document.querySelector('#gsbox .irowb[data-id=UP] .rn').innerText.replace(/\\s+/g,' ')}})()""")
    await tap(page, '#gsbox [data-a=gsClose]')
    await tap(page, '.dslot[data-slot=helmet] .tile')
    await page.wait_for_selector('#gsbox[data-v=slot]')
    h = await page.evaluate("({eq:document.querySelector('#gsbox .eqcard').innerText,ids:[...document.querySelectorAll('#gsbox .irowb')].map(r=>r.dataset.id)})")
    # a row opens Compare with "‹ Helmet"; Equip goes back to the slot panel, list refreshed
    await tap(page, '#gsbox .irowb[data-id=HEL]')
    back = await page.evaluate("document.querySelector('#gsbox .gback').innerText.trim()")
    await tap(page, '#gsbox [data-a=equip]')
    after = await page.evaluate(f"({{v:{GS},eq:S.equip.helmet?.id,ids:[...document.querySelectorAll('#gsbox .irowb')].map(r=>r.dataset.id),eqc:document.querySelector('#gsbox .eqcard').innerText}})")
    ok = (w['ids'] == w['want'] and len(w['ids']) == 6 and w['d'] == w['wantD'] and 'equipped' in w['eq'].lower() and 'Rare hammer' in w['eq'] and w['head'] == 'Weapon'
          and w['cnt'] == 'In your bag · 6' and w['glow'] and w['title'].startswith('Rare greatsword iL 90')
          and 'Nothing equipped' in h['eq'] and h['ids'] == ['HEL'] and back.lower() == 'helmet'
          and after['v'] == 'slot' and after['eq'] == 'HEL' and after['ids'] == [] and 'Rare helmet' in after['eqc'])
    check('slot panel: the slot glows; Equipped card (or "Nothing equipped"); "In your bag · n" lists exactly the items for that slot (both weapon types), '
          'sorted by Power change with +N ▲ / −N ▼ / 0; a row opens Compare ("‹ Helmet"), Equip returns to the refreshed panel', ok and not errors, errors or dict(w=w, h=h, back=back, after=after))
    await page.context.close()


async def test_compare(browser):
    page, errors = await gear_page(browser)
    await card(page, 'UP')
    c = await page.evaluate("""(()=>{const it=findItem('UP'),s0=stats(),s1=stats({...S.equip,weapon:it}),p0=Math.round(powerOf(s0)),p1=Math.round(powerOf(s1)),q=s=>document.querySelector('#gsbox '+s);
      const cur=S.equip.weapon,nk=it.lines.map(l=>l.key),lost=cur.lines.filter(l=>!nk.includes(l.key)).map(l=>LINE_N[l.key]),only=it.lines.filter(l=>!cur.lines.some(c=>c.key===l.key)).length;
      const nw=q('.ccard.nw'),ls=[...nw.querySelectorAll('.ln')];
      return {head:q('.gsh h2').textContent,back:q('.gback').innerText.trim(),cards:[...document.querySelectorAll('#gsbox .ccard')].map(x=>x.innerText.replace(/\\s+/g,' ')),
       pow:[q('.cpow b').textContent,q('.cpow .up')?.textContent],want:[fmt(p1),'▲ +'+fmt(p1-p0)],up:!q('.cpow .down')&&!q('div.cpow'),
       mainUp:!!nw.querySelector('.mst .mv .dl.up'),lines:ls.filter(x=>!x.matches('.lost')).length,nLines:it.lines.length,
       lost:ls.filter(x=>x.matches('.lost')).map(x=>x.querySelector('.nm').textContent),wantLost:lost,strike:ls.filter(x=>x.matches('.lost')).every(x=>getComputedStyle(x.querySelector('.nm')).textDecorationLine==='line-through'),
       only:nw.querySelectorAll('.ln.only').length,wantOnly:only,deltas:nw.querySelectorAll('.ln .dl').length,tier:nw.innerText.includes('T2'),
       table:document.querySelectorAll('#gsbox .crow').length,txt:document.getElementById('gsbox').innerText}})()""")
    ok1 = (c['head'] == 'Compare' and c['back'].lower() == 'bag' and c['cards'][0].startswith('EQUIPPED') and 'Rare hammer' in c['cards'][0] and c['cards'][1].startswith('NEW')
           and 'Rare greatsword' in c['cards'][1] and c['pow'] == c['want'] and c['up'] and c['mainUp'] and c['lines'] == c['nLines'] == 3 and c['lost'] == c['wantLost']
           and c['strike'] and c['only'] == c['wantOnly'] and c['deltas'] >= 1 and c['tier'] and c['table'] == 0 and 'if you equip' not in c['txt'] and 'DPS' not in c['txt'])
    # Salvage: +gold, the item is gone, the sheet closes (opened from the bag)
    gold0, val, dust0, dv = await page.evaluate("[S.gold,(it=>salvageGold(it.ilvl,it.rar))(findItem('UP')),S.dust,salvageDust(findItem('UP'))]")
    salv_txt = await page.inner_text('#gsbox [data-a=salv]')
    await tap(page, '#gsbox [data-a=salv]')
    await page.wait_for_timeout(100)
    salv = await page.evaluate(f"({{gone:!findItem('UP'),gold:S.gold,dust:S.dust,v:{GS}}})")
    salv_ok = salv['gone'] and abs(salv['gold'] - gold0 - val) < 1e-9 and salv['v'] is None and salv['dust'] - dust0 == dv > 0 and salv_txt.split() == ['SALVAGE', f"+{await page.evaluate(f'fmt({val})')}", 'g', f'+{dv}']
    # An empty slot: "Empty" on the left; ✕ closes everything
    await page.evaluate("S.inv.push(Object.assign(makeItem('helmet',40,2),{id:'HEL'}));dirty();")
    await card(page, 'HEL')
    empty = await page.evaluate("document.querySelector('#gsbox .ccard.eq').innerText.replace(/\\s+/g,' ')")
    await tap(page, '#gsbox [data-a=gsClose]')
    shut = await page.evaluate(GS)
    # Equip from the bag: worn, the old one back in the bag, the weapon slot panel is shown
    await card(page, 'U1')
    await tap(page, '#gsbox [data-a=equip]')
    eq = await page.evaluate(f"({{w:S.equip.weapon.id,v:{GS},old:S.inv.some(i=>i.kind==='blunt'&&i.ilvl===40)}})")
    gone = await page.evaluate("""(()=>{const t=document.body.innerText+document.getElementById('gsbox').innerText;
      return ['Scroll line','vs equipped','comes back into use','is unused with this weapon'].filter(x=>t.includes(x))})()""")
    ok = ok1 and salv_ok and 'empty' in empty.lower() and shut is None and eq['w'] == 'U1' and eq['v'] == 'slot' and eq['old'] and not gone
    check('Compare: Equipped and New side by side ("Empty" for an empty slot), one small Power line = the new total and ▲ +change (powerOf before/after), no box; New card: green ▲ on '
          'the main stat, ▲/▼ per line, T2 tag, lines the other lacks marked, lost lines crossed out; no stats table, no DPS; '
          'Salvage +gold +Stardust and Equip work; ✕ closes; no scroll line, "vs equipped" or shield notes', ok and not errors,
          errors or dict(c=c, salv=salv, salv_txt=salv_txt, empty=empty, shut=shut, eq=eq, gone=gone))
    await page.context.close()


async def test_no_select(browser):
    page, errors = await gear_page(browser)
    nsel = "document.querySelectorAll('select,option').length"
    found = [await page.evaluate(nsel)]
    for open_, close in (('[data-a=settings]', '[data-a=closeSettings]'), ('.baghead [data-a=gsSort]', '#gsbox [data-a=gsClose]'), ('.chips [data-a=gsAuto]', '#gsbox [data-a=gsClose]')):
        if 'gsAuto' in open_:
            await tap(page, '.baghead [data-a=salvMode]')
        await tap(page, open_)
        found.append(await page.evaluate(nsel))
        await tap(page, close)
    t = await page.evaluate("""(()=>{const t=document.querySelector('#panel .grid .tile[data-id=R1]'),cs=getComputedStyle(t),b=getComputedStyle(t,'::before'),a=getComputedStyle(t,'::after');
      return {ew:cs.getPropertyValue('--ew').trim(),cut:cs.getPropertyValue('--cut').trim(),fill:a.backgroundImage,bg:cs.backgroundColor,edge:b.backgroundImage}})()""")
    ok = (found == [0, 0, 0, 0] and t['ew'] == '1px' and t['cut'] == '7px' and 'radial-gradient' in t['fill']
          and t['bg'] in ('rgba(0, 0, 0, 0)', 'transparent') and 'linear-gradient' in t['edge'])
    check('no <select> anywhere (gear tab, Settings, Sort & filter, Auto-salvage); tiles: 1px rarity edge fading out, 7px cut corners, a radial rarity glow on a dark fill, no solid rarity fill',
          ok and not errors, errors or dict(found=found, t=t))
    await page.context.close()


async def test_gear_sizes(browser):
    # phone 390x844: at least 4.5 rows of bag tiles visible under the doll; PC 1280x800: two columns, 7 tiles per row at 62px, the panel at most 900px wide
    res = {}
    for w, h in ((390, 844), (1280, 800)):
        ctx = await browser.new_context(viewport={'width': w, 'height': h})
        page = await ctx.new_page()
        errs = []
        page.on('pageerror', lambda e: errs.append(str(e)))
        await page.goto(GAME)
        await booted(page)
        await page.evaluate(LAYOUT_FILL)
        await page.evaluate("S.inv.length=0;for(let k=0;k<40;k++)S.inv.push(makeItem(['greatsword','blunt','shield'][k%3],20,k%4));S.bagRows=BAG.maxRows;dirty();")
        await tap(page, '[data-tab=gear]')
        await page.wait_for_timeout(150)
        res[w] = await page.evaluate("""(()=>{const sc=document.querySelector('#panel .scroll').getBoundingClientRect(),t=[...document.querySelectorAll('#panel .grid .tile')],
          g=getComputedStyle(document.querySelector('#panel .grid')),side=document.querySelector('.side').getBoundingClientRect(),
          L=document.querySelector('.gleft').getBoundingClientRect(),Rr=document.querySelector('.gright').getBoundingClientRect();
          return {rows:sc.height/(t[0].getBoundingClientRect().height+parseFloat(g.rowGap)),cols:g.gridTemplateColumns.split(' ').length,tw:t[0].getBoundingClientRect().width,
           side:side.width,two:L.right<=Rr.left,x:!!document.querySelector('.ghead [data-a=gearClose]')&&getComputedStyle(document.querySelector('.ghead')).display!=='none'}})()""")
        res[w]['errs'] = errs
        await ctx.close()
    p, d = res[390], res[1280]
    check('gear sizes: 390x844 shows at least 4.5 rows of 6 bag tiles (46-60px; the menu window has a margin); 1280x800 has the doll left and the bag right, 7 tiles per row at 62px, the panel at most 900px with an ✕',
          p['rows'] >= 4.5 and p['cols'] == 6 and 46 <= p['tw'] <= 60 and not p['x'] and d['cols'] == 7 and d['tw'] == 62 and d['side'] <= 900 and d['two'] and d['x']
          and not p['errs'] and not d['errs'], res)


async def test_auto_salvage_rules(browser):
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("""(()=>{S.inv=[];S.gold=0;S.equip.boots=makeItem('boots',30,1);S.autoSalvR=[true,true,false,false];S.autoSalvL=0;
      const mk=(il,rar)=>makeItem('boots',il,rar),o={};
      o.low=!giveItem(mk(5,0));o.rare=giveItem(mk(5,2));o.up=giveItem(mk(60,1));// a Rare is not switched on; an upgrade is always kept
      S.autoSalvL=10;o.near=giveItem(mk(25,0));o.far=!giveItem(mk(15,0));// only 10+ levels below the boots you wear
      S.equip.ring=null;o.empty=giveItem(makeItem('ring',1,0));// nothing worn in that slot: kept
      S.autoSalvR=[false,false,false,true];o.epic=!giveItem(Object.assign(mk(1,3)));o.gold=S.gold>0;return o;})()""")
    check('auto-salvage: only the rarities switched on; the level filter compares with the item you wear in that slot (empty slot: kept); upgrades are never salvaged',
          all(r.values()) and not errors, (r, errors))
    await page.context.close()


async def test_save_v17_and_run_stats(browser):
    old = as_v16(save_v5(20, 12, now()))
    old['autoSalv'] = 2
    page, errors = await open_game(browser, seed(old) + STILL)
    m = await page.evaluate(f"({{v:S.v,r:S.autoSalvR,a:'autoSalv' in S,l:S.autoSalvL,sort:S.bagSort,slot:S.bagSlot,rar:S.bagRar,rs:S.runStats,best:S.best,b:JSON.parse(localStorage.getItem('{BACKUP}'))}})")
    check('v16 → v17: Auto-salvage "Commons and Uncommons" becomes the Common and Uncommon switches; Sort & filter defaults; run stats start empty; progress kept, the v16 save backed up',
          m['v'] == SAVE_V and m['r'] == [True, True, False, False] and not m['a'] and m['l'] == 0 and m['sort'] == 'best' and m['slot'] == 'all' and m['rar'] == [True] * 4
          and m['rs']['bossT'] == {} and m['rs']['deaths'] == {} and m['best'] == 20 and m['b'] and m['b']['v'] == 16 and not errors, (m, errors))
    # a first boss kill records the play time; a death counts for its chapter (a boss timeout is not a death)
    t = await page.evaluate("""(()=>{S.runStats.playT=1234.4;cleared(S.best+1);const first=S.runStats.bossT[3];S.runStats.playT=2000.4;S.best=28;cleared(29);
      S.runStats.playT=3000;cleared(29);const o={first,b3:S.runStats.bossT[3],b4:S.runStats.bossT[4]};S.chapter=3;R.death=true;endStage();R.timeUp=true;endStage();o.d=JSON.parse(JSON.stringify(S.runStats.deaths));return o;})()""")
    # the run stats text
    txt = await page.evaluate("""(()=>{S.equip.helmet=makeItem('helmet',20,2);return runStatsText()})()""")
    lines = txt.split('\n')
    v = await page.evaluate('VERSION')
    ok = (t['first'] is None and t['b3'] == 2000 and t['b4'] is None and t['d'] == {'3': 1} and len(txt) < 2000 and len(lines) == 8
          and lines[0].startswith(f'Space IDLE v{v} · save v{SAVE_V} · played ') and lines[1].startswith('Best: ') and 'Weapon: ' in lines[2] and lines[3].startswith('Power ')
          and lines[4].startswith('Gear: ') and lines[4].count(' · ') == 5 and 'H Rare iL20' in lines[4] and lines[5] == 'Boss times (min): 3:33'
          and lines[6].startswith('Deaths: total 1') and 'Gold/min last 10 min: ' in lines[7])
    check('run stats: the first kill of a chapter boss records the play time, deaths count per chapter; the text has version, save, best, weapon, Power, 6 gear slots, boss times, deaths and gold/min in under 2,000 characters',
          ok and not errors, (t, txt, errors))
    # Settings › Copy run stats: copied with a toast; without a clipboard, a sheet with the text selected
    await page.evaluate("navigator.clipboard.writeText=t=>{window.__clip=t;return Promise.resolve()};copyRunStats()")
    await page.wait_for_timeout(50)
    c = await page.evaluate("({clip:window.__clip,toast:document.getElementById('toasts').innerText})")
    await page.evaluate("navigator.clipboard.writeText=()=>Promise.reject(new Error('no'));copyRunStats()")
    await page.wait_for_timeout(50)
    f = await page.evaluate("(()=>{const a=document.getElementById('runout');return {shown:document.getElementById('modal').classList.contains('show'),text:a&&a.value,sel:a&&a.selectionEnd-a.selectionStart}})()")
    check('run stats: Copy run stats puts the text on the clipboard and toasts "Run stats copied"; if copying fails, a sheet shows the text, selected',
          c['clip'] == txt and 'Run stats copied' in c['toast'] and f['shown'] and f['text'] == txt and f['sel'] == len(txt), (c, f))
    await page.context.close()


async def test_autopush_toggle(browser):
    page, errors = await open_game(browser, web=True)
    st = lambda: page.evaluate("(b=>({on:S.autoPush,cls:b.classList.contains('on'),pressed:b.getAttribute('aria-pressed'),label:b.getAttribute('aria-label'),c:getComputedStyle(b).color}))(document.getElementById('push'))")
    await page.wait_for_timeout(150)
    a = await st()
    await page.click('#push')
    await page.wait_for_timeout(150)
    b = await st()
    await reload(page)
    await page.wait_for_timeout(150)
    c = await st()
    accent = (await tok(page, 'accent'))['accent']
    ok = (a['on'] and a['cls'] and a['pressed'] == 'true' and a['label'] == 'Auto-push: on' and a['c'] == accent
          and not b['on'] and not b['cls'] and b['pressed'] == 'false' and b['label'].startswith('Auto-push: off') and b['c'] != accent and c == b)
    check('auto-push: the stage panel toggle is cyan when on, dim when off; a tap flips it and it is saved across a reload', ok and not errors, errors or (a, b, c))
    await page.context.close()


async def test_salvage_selection(browser):
    page, errors = await gear_page(browser)
    await tap(page, '[data-a=salvMode]')
    await tap(page, '#panel .tile[data-id=C1]')
    r = await page.evaluate("""(()=>{const t=document.querySelector('#panel .tile[data-id=C1]'),b=t.getBoundingClientRect(),cs=getComputedStyle(t),out=[...t.querySelectorAll('*')].filter(e=>{const q=e.getBoundingClientRect();
      return q.left<b.left-.5||q.right>b.right+.5||q.top<b.top-.5||q.bottom>b.bottom+.5}).length;
      return {sel:t.classList.contains('sel'),tck:!!t.querySelector('.tck'),out,outline:cs.outlineStyle,ew:cs.getPropertyValue('--ew').trim(),edge:cs.getPropertyValue('--edge-c').trim(),
       shadow:cs.boxShadow,tint:getComputedStyle(t,'::after').backgroundImage,blood:getComputedStyle(document.documentElement).getPropertyValue('--blood').trim()}})()""")
    ok = (r['sel'] and r['tck'] and r['out'] == 0 and r['outline'] == 'none' and r['ew'] == '1px' and r['edge'] == r['blood'])
    ok = ok and r['shadow'] == 'none' and 'linear-gradient' in r['tint']
    check('salvage: a selected tile keeps its own box (✓ inside the top-right corner, nothing outside), a 1px red edge and a dark red tint, no outline',
          ok and not errors, errors or r)
    await page.context.close()


async def test_salvage_mode(browser):
    page, errors = await gear_page(browser)
    before = await page.evaluate("({ids:S.inv.map(i=>i.id),g:S.gold})")
    sel = lambda: page.evaluate('[...R.salv].sort()')
    await page.click('[data-a=salvMode]')
    await page.wait_for_timeout(100)
    title = await page.inner_text('#sheettitle')
    hint = 'Locked items can' in await page.inner_text('#panel')
    empty_btn = await page.inner_text('[data-a=salvDo]'), await page.is_disabled('[data-a=salvDo]')
    locked_off = await page.is_disabled('#panel .tile[data-id="LOCK"]') and await page.is_disabled('#panel .tile[data-id="E1"]')
    chips = {}
    for k in ('c', 'u', 'r', 'n'):
        await page.click(f'[data-a=salvChip][data-k={k}]')
        chips[k] = await sel()
        await page.click('[data-a=salvChip][data-k=x]')  # Clear
        await page.wait_for_timeout(50)
    cleared = await sel()
    # A chip toggles its group off again; upgrades only by hand
    await page.click('[data-a=salvChip][data-k=c]')
    await page.wait_for_timeout(100)
    on = await page.evaluate("document.querySelector('[data-a=salvChip][data-k=c]').classList.contains('on')")
    await page.click('[data-a=salvChip][data-k=c]')
    toggled = await sel()
    await page.click('#panel .tile[data-id="UP"]')
    await page.click('[data-a=salvChip][data-k=u]')
    await page.wait_for_timeout(100)
    picked = await sel()
    look = await page.evaluate('''()=>{const t=document.querySelector('#panel .tile[data-id="UP"]'),cs=getComputedStyle(t);
      return {sel:t.classList.contains('sel'),bw:cs.outlineWidth,check:!!t.querySelector('.tck')};}''')
    want = await page.evaluate("()=>{const l=S.inv.filter(i=>R.salv.has(i.id));return {n:l.length,g:l.reduce((a,i)=>a+salvageGold(i.ilvl,i.rar),0)}}")
    want_txt = await page.evaluate(f"fmt({want['g']})")
    btn = await page.inner_text('[data-a=salvDo]')
    # Cancel changes nothing
    await page.click('[data-a=salvCancel]')
    await page.wait_for_timeout(100)
    cancel = await page.evaluate("({ids:S.inv.map(i=>i.id),g:S.gold,mode:!!R.salv})")
    cancel_ok = cancel == {'ids': before['ids'], 'g': before['g'], 'mode': False} and await page.inner_text('#sheettitle') == 'Equipment'
    # Salvage: removes exactly the selection, adds exactly its gold, no extra modal
    await page.click('[data-a=salvMode]')
    await page.wait_for_timeout(100)
    await page.click('#panel .tile[data-id="UP"]')
    await page.click('[data-a=salvChip][data-k=u]')
    await page.click('[data-a=salvDo]')
    await page.wait_for_timeout(100)
    after = await page.evaluate("({ids:S.inv.map(i=>i.id).sort(),g:S.gold,modal:document.getElementById('modal').classList.contains('show'),"
                                "mode:!!R.salv,toast:document.getElementById('toasts').innerText})")
    ok = (title == 'Salvage' and hint and empty_btn == ('SELECT ITEMS', True) and locked_off
          and chips == {'c': ['C1', 'C2', 'C3'], 'u': ['U1', 'U2'], 'r': ['R1'], 'n': UNLOCKED_NOT_UP} and cleared == []
          and on and toggled == [] and picked == ['U1', 'U2', 'UP'] and look == {'sel': True, 'bw': '3px', 'check': True}
          and btn.startswith(f"SALVAGE 3 · {want_txt} G · ") and want['n'] == 3 and cancel_ok
          and after['ids'] == sorted(set(before['ids']) - {'U1', 'U2', 'UP'}) and abs(after['g'] - before['g'] - want['g']) < 1e-9
          and not after['modal'] and not after['mode'] and f'Salvaged 3 items for {want_txt} g' in after['toast'])
    check('salvage mode: chips pick the right groups (never locked or ▲), exact count and gold on the button, '
          'salvages exactly the selection, Cancel changes nothing', ok and not errors,
          errors or dict(title=title, empty_btn=empty_btn, locked_off=locked_off, chips=chips, on=on, toggled=toggled,
                         picked=picked, look=look, btn=btn, want=want, cancel=cancel, after=after))
    await page.context.close()


def _num(t):
    t = t.strip().replace('−', '-').lstrip('+×')
    m = re.match(r'-?[\d.]+', t)
    mult = {'K': 1e3, 'M': 1e6}.get(t[m.end():m.end() + 1], 1)
    return float(m.group()) * mult


# setL(it, {key: value}): gives an item T1 lines with exactly these values (the roll worked back, as the v18 migration does)
SET_L = """var setL=(it,a)=>{it.lines=Object.entries(a).map(([key,v])=>{const[lo,hi]=AFF[key].r[Math.max(1,it.rar)-1];return{key,roll:(v-lo)/(hi-lo),tier:1};});return it;};"""
STATS_SETUP = SET_L + """update=()=>{};S.level=1;const w=makeItem('blunt',40,2);setL(w,{crit:0.05,dmg:0.1});S.equip.weapon=w;
  const s=makeItem('shield',40,2);setL(s,{hp:0.08});S.equip.offhand=s;dirty();"""
OPEN_TILES = "[...document.querySelectorAll('#panel .statrow.open')].map(t=>t.dataset.k)"


async def test_stats_tiles(browser):
    page, errors = await open_game(browser)
    await page.evaluate(STATS_SETUP)
    await page.click('[data-tab=hero]')
    await page.wait_for_timeout(150)
    hero_stats = await page.evaluate("document.querySelectorAll('#panel [data-k=stats],#panel .statrow').length")
    await open_stats(page)
    lay = await page.evaluate("""(()=>{const g=[...document.querySelectorAll('#panel .sgrp')].map(e=>e.textContent);
      const rows=[...document.querySelectorAll('#panel .statrow')].map(t=>({k:t.dataset.k||null,n:t.querySelector('.stn b').textContent,note:t.querySelector('.stn .small').textContent,
        v:t.querySelector('.sv').textContent,tag:t.tagName}));
      return {g,rows,title:document.getElementById('sheettitle').textContent,power:document.getElementById('power').textContent,want:fmt(powerOf(stats())),
        line:document.querySelector('.powcard .small'),hint:document.querySelector('#panel .shint'),head:!document.getElementById('shpow').hidden}})()""")
    names = [t['n'] for t in lay['rows']]
    by = {t['n']: t for t in lay['rows']}
    ok = (hero_stats == 0 and lay['title'] == 'Stats' and lay['power'] == lay['want'] and lay['line'] is None and not lay['head']
          and lay['g'] == ['Offence', 'Defence']
          and names == ['Damage', 'Attack speed', 'Crit chance', 'Crit damage', 'Max HP', 'Block', 'Armour', 'Regen']
          and all(t['note'] for t in lay['rows']) and by['Crit chance']['note'] == 'cap 75%' and by['Block']['note'] == 'cap 75%' and 'cap 60%' in by['Armour']['note']
          and by['Crit chance']['v'] == '10%' and by['Armour']['v'] == '0%'
          and lay['hint'] is None and 'DPS' not in await page.inner_text('#panel') and 'oughness' not in await page.inner_text('#panel'))
    check('stats sheet: opens from Gear › Stats (Hero has no Stats); Power alone (no note, no DPS or toughness); Offence / Defence rows, '
          'each with a value and a note (caps), Armour; no Utility group or Lifesteal row', ok and not errors, (hero_stats, lay, errors))

    bad, seen = [], []
    T = await tok(page, 'ok')
    for k in ('dmg', 'aps', 'crit', 'critMult', 'hp', 'block', 'armour', 'regen'):
        # a click event on the row as it is now: a real mouse click can land on a row the panel just re-rendered
        await page.dispatch_event(f'[data-a=stat][data-k={k}]', 'click')
        await settle(page, f"{OPEN_TILES}.join()==='{k}'")
        r = await page.evaluate(f"""(()=>{{const t=document.querySelector('.statrow[data-k={k}]');return {{open:{OPEN_TILES},
          total:+t.dataset.total,parts:[...t.querySelectorAll('.sbd>span')].map(p=>({{n:p.children[0].textContent,v:+p.querySelector('b').dataset.v,
          t:p.querySelector('b').textContent,c:getComputedStyle(p.querySelector('b')).color}})),
          border:getComputedStyle(t).getPropertyValue('--edge-c').trim()}}}})()""")
        seen.append(r['open'])
        names = [p['n'] for p in r['parts']]
        if (r['open'] != [k] or names != ['Without gear', 'From gear'] or abs(sum(p['v'] for p in r['parts']) - r['total']) > 1e-9 * max(1, r['total'])
                or r['parts'][1]['c'] != T['ok'] or not r['parts'][1]['t'].startswith(('+', '−')) or r['border'] != '#6fe6ff'):
            bad.append((k, r))
    check('stats sheet: tapping a row opens "Without gear" + "From gear" adding up to the total; one open at a time',
          not bad, bad[:2])
    await page.dispatch_event('[data-a=stat][data-k=regen]', 'click')
    await settle(page, f"!{OPEN_TILES}.length")
    closed = await page.evaluate(OPEN_TILES)
    gear_part = await page.evaluate("statSources('crit')[1].v")
    check('stats sheet: tapping the open row again closes it; crit gear part is the +5% from the weapon',
          closed == [] and abs(gear_part - 0.05) < 1e-9, (closed, gear_part))
    await page.evaluate("S.equip.weapon=makeItem('greatsword',40,1);dirty();")
    await page.wait_for_timeout(150)
    blk = await page.evaluate("(t=>[t.querySelector('.sv').textContent,t.querySelector('.stn .small').textContent])(document.querySelector('.statrow[data-k=block]'))")
    await page.click('#panel [data-a=gearView][data-k=""]')
    await page.wait_for_timeout(150)
    back = await page.evaluate("[document.getElementById('sheettitle').textContent,!!document.querySelector('#panel .doll')]")
    check('stats sheet: with a two-hander Block is 0% and says the shield is unused; the back button returns to Equipment',
          blk == ['0%', 'your shield is unused with this weapon'] and back == ['Equipment', True] and not errors, (blk, back, errors))
    await page.context.close()


async def test_training_cards(browser):
    page, errors = await open_game(browser)
    await page.evaluate("update=()=>{};S.training={str:22,vit:9};"
                        "S.gold=trainCost('str',22)+1;dirty();")  # Strength affordable; Vitality's next level is a Breakthrough, not affordable
    await page.wait_for_timeout(700)  # Home redraws twice a second
    cards = await page.evaluate("""[...document.querySelectorAll('#home .tcl')].map(c=>{const b=c.querySelector('.tbuy'),m=c.querySelector('.maxp');
      return {k:c.dataset.k,lv:c.querySelector('.tcn small').textContent.split(' · ')[0],line:c.querySelector('.tcn b').textContent,icon:true,
        btn:b?{t:b.textContent,dis:b.disabled,bg:getComputedStyle(b,'::after').backgroundImage}:null,max:m?m.textContent:null}})""")
    by = {c['k']: c for c in cards}
    gold = 'linear-gradient(rgb(255, 224, 138), rgb(242, 185, 59))'
    ok = ([c['k'] for c in cards] == ['str', 'vit']
          and by['str']['lv'] == 'Lv 22' and by['str']['line'] == 'Strength ×12.8' and by['str']['icon']
          and by['vit']['line'] == 'Vitality ×1.9'
          and by['str']['btn']['t'] == 'Train'+await page.evaluate("fmt(trainCost('str',22))")+' g' and not by['str']['btn']['dis'] and by['str']['btn']['bg'] == gold
          and by['vit']['btn']['t'].startswith('Breakthrough') and by['str']['max'] is None)
    check('training on Home: two cells with the stat ×X, the level, a gold Train button with its cost under it and Breakthrough on a Breakthrough level (v0.5.16)', ok, cards)
    await page.click('#home [data-a=train][data-k=str]')
    await page.wait_for_timeout(700)
    after = await page.evaluate("({l:S.training.str,lv:document.querySelector('.tcl[data-k=str] .tcn small').textContent.split(' · ')[0]})")
    check('training: buying from a card levels up and redraws it', after == {'l': 23, 'lv': 'Lv 23'} and not errors, (after, errors))
    # The ×1 / Max switch: one Train button per card; on Max it buys every level you can afford; the choice is saved
    await page.evaluate("S.gold=trainCost('str',23)+trainCost('str',24)+trainCost('str',25)+1;dirty();")
    await page.wait_for_timeout(150)
    await page.click('.hprow .tsw [data-a=buyMode][data-k=max]')
    await page.wait_for_timeout(700)
    mx = await page.evaluate("({on:document.querySelector('.tsw [data-k=max]').classList.contains('on'),save:S.buyMax,head:document.querySelector('.tcl[data-k=str] .tbuy .ch').textContent,n:document.querySelectorAll('.tcl .tbuy').length})")
    await page.click('#home [data-a=train][data-k=str]')
    await page.wait_for_timeout(150)
    mx['l'] = await page.evaluate('S.training.str')
    check('training: a ×1 / Max switch on top (saved); on Max one Train button buys every level you can afford',
          mx == {'on': True, 'save': True, 'head': 'Train max', 'n': 2, 'l': 26} and not errors, (mx, errors))
    await page.context.close()
    old = {'v': 22, 'build': '0.5.11', 'gold': 100, 'dust': 5, 'level': 30, 'xp': 0, 'chapter': 1, 'stage': 1, 'best': 5, 'autoPush': True,
           'training': {'str': 4, 'vit': 2}, 'talents': {}, 'respecs': 0, 'codex': {}, 'lastSave': now(), 'inv': []}
    page, errors = await open_game(browser, seed(old))
    m = await page.evaluate("({v:S.v,max:S.buyMax,str:S.training.str,gold:S.gold})")
    check('v22 -> v23: Training\'s switch starts on ×1, nothing else changes', m == {'v': SAVE_V, 'max': False, 'str': 4, 'gold': 100} and not errors, (m, errors))
    await page.context.close()


async def test_equip_hp(browser):
    page, errors = await gear_page(browser)
    await page.evaluate("S.inv.push(Object.assign(makeItem('armour',90,3),{id:'BIG',locked:false}),Object.assign(makeItem('armour',1,0),{id:'SMALL'}));R.hero.hp=50;dirty();")
    max0 = await page.evaluate('stats().hp')
    await card(page, 'BIG')
    await tap(page, '#gsbox [data-a=equip]')
    await tap(page, '#gsbox [data-a=gsClose]')
    up = await page.evaluate('({hp:R.hero.hp,max:stats().hp})')
    # Full HP with the big armour, then an armour with far less HP: current HP is capped at the new max
    await page.evaluate('R.hero.hp=stats().hp')
    await card(page, 'SMALL')
    await tap(page, '#gsbox [data-a=equip]')
    down = await page.evaluate('({hp:R.hero.hp,max:stats().hp})')
    ok = up['hp'] == 50 and up['max'] > max0 and down['max'] < up['max'] and abs(down['hp'] - down['max']) < 1e-9
    check('equipping keeps current HP (no heal from a higher-HP item) and caps it at a lower max',
          ok and not errors, errors or dict(max0=max0, up=up, down=down))
    await page.context.close()


async def test_new_ring(browser):
    page, errors = await gear_page(browser, web=True)
    await page.evaluate("for(const id of ['N1','N2']){const it=makeItem('blunt',3,1);it.id=id;giveItem(it);}dirty();")
    await page.wait_for_timeout(100)
    rings = await page.evaluate("[...document.querySelectorAll('#panel .tile .tnew')].map(t=>t.closest('.tile').dataset.id).sort()")
    await card(page, 'N1')
    await tap(page, '#gsbox [data-a=gsClose]')
    await page.wait_for_timeout(100)
    rings2 = await page.evaluate("[...document.querySelectorAll('#panel .tile .tnew')].map(t=>t.closest('.tile').dataset.id)")
    await page.evaluate('saveGame()')
    await reload(page)
    saved = await page.evaluate("({n1:findItem('N1').fresh,n2:findItem('N2').fresh})")
    await page.click('[data-tab=gear]')
    await page.wait_for_timeout(150)
    rings3 = await page.evaluate("[...document.querySelectorAll('#panel .tile .tnew')].map(t=>t.closest('.tile').dataset.id)")
    await page.click('[data-tab=hero]')
    await page.wait_for_timeout(100)
    left = await page.evaluate("findItem('N2').fresh")
    ok = rings == ['N1', 'N2'] and rings2 == ['N2'] and saved == {'n1': None, 'n2': True} and rings3 == ['N2'] and left is None
    check('new items: a dot on new drops only, cleared by opening it in Compare, kept across a reload, all cleared when you leave Gear (v0.5.15.1)',
          ok and not errors, errors or dict(rings=rings, rings2=rings2, saved=saved, rings3=rings3, left=left))
    await page.context.close()


async def test_v6_migrates_to_v7(browser):
    save = save_v5(15, 7, now(), gold=1234)
    save['v'] = 6
    it = lambda i, kind, rar: {'id': i, 'kind': kind, 'ilvl': 5, 'rar': rar, 'aff': {}, 'val': 20, 'locked': rar == 3,
                               **({'block': 0.1} if kind == 'shield' else {})}
    save['inv'] = [it('c', 'blunt', 0), it('r', 'shield', 2), it('e', 'blunt', 3)]
    save['equip'] = {k: {**v, 'locked': False} for k, v in save['equip'].items()}
    save['inv'][0]['fresh'] = True  # even a stray flag is cleared: everything you owned counts as seen
    page, errors = await open_game(browser, seed(save))
    st = await page.evaluate('({v:S.v,best:S.best,level:S.level,gold:S.gold,equip:S.equip,inv:S.inv,training:S.training})')
    await page.click('[data-tab=gear]')
    await page.wait_for_timeout(150)
    rings = await page.locator('#panel .tile .tnew').count()
    want_inv = [{k: v for k, v in i.items() if k != 'fresh'} for i in save['inv']]
    ok = (st['v'] >= 8 and same_items(st['inv'], want_inv) and same_equip(st['equip'], save['equip'])
          and st['best'] == 15 and st['level'] == 7 and st['gold'] >= 1234 and st['training'] == {k: save['training'][k] for k in ('str', 'vit')} and rings == 0)
    check('v6 save migrates: no item counts as new, nothing else changed', ok and not errors, errors or dict(st=st, rings=rings))
    await page.context.close()


async def test_whats_new(browser):
    page, errors = await open_game(browser, web=True)
    first = await page.evaluate('PATCH_NOTES[0][0]')
    fresh_dot = await page.is_visible('#ndot')  # a new player has nothing unread
    await page.evaluate("S.seenNotes='0.4.0'")
    await page.wait_for_timeout(250)
    dot = await page.is_visible('#ndot')
    await page.click('[data-a=settings]')
    version = await page.inner_text('#version')
    dot2 = await page.is_visible('#ndot2')
    await page.click('[data-a=notes]')
    await page.wait_for_selector('#modal.show')
    heads = await page.evaluate("[...document.querySelectorAll('.notes h3')].map(h=>h.textContent)")
    lines = await page.evaluate("[...document.querySelectorAll('.notes section')].map(s=>s.querySelectorAll('li').length)")
    fits = await page.evaluate("(()=>{const c=document.getElementById('mcard').getBoundingClientRect(),n=document.querySelector('.notes');"
                               "return c.top>=0&&c.bottom<=innerHeight&&n.scrollHeight>n.clientHeight})()")
    settings_closed = not await page.is_visible('#settings.show')
    await page.click('#mcard [data-a=closeModal]')
    await page.wait_for_timeout(250)
    cleared = not await page.is_visible('#ndot')
    await reload(page)
    stays = not await page.is_visible('#ndot') and await page.evaluate('S.seenNotes') == first
    # The top entry may be older than the build (a patch with nothing for players adds no note), never newer
    vt = lambda s: tuple(int(x) for x in s.split('.'))
    build = re.search(r'Space IDLE v([\d.]+) ', version)
    ok = (not fresh_dot and dot and dot2 and build and vt(first) <= vt(build.group(1)) and heads[0] == f'v{first}'
          and heads[-1] == 'v0.4.0' and all(0 < n <= 6 for n in lines) and fits and settings_closed and cleared and stays)
    check("what's new: opens from Settings, newest patch first and not newer than the build, gold dot until read (saved)",
          ok and not errors, errors or dict(fresh_dot=fresh_dot, dot=dot, dot2=dot2, version=version, heads=heads,
                                            lines=lines, fits=fits, cleared=cleared, stays=stays))
    await page.context.close()


async def test_v7_migrates_to_v8(browser):
    save = save_v5(15, 7, now(), gold=1234)
    save['v'] = 7
    save['equip'] = {k: {**v, 'locked': False} for k, v in save['equip'].items()}
    save['inv'] = [{'id': 'n', 'kind': 'blunt', 'ilvl': 5, 'rar': 1, 'aff': {}, 'val': 20, 'locked': False, 'fresh': True}]
    page, errors = await open_game(browser, seed(save))
    st = await page.evaluate('({v:S.v,seen:S.seenNotes,cur:PATCH_NOTES[0][0],inv:S.inv,best:S.best,level:S.level,equip:S.equip})')
    dot = await page.is_visible('#ndot')
    ok = (st['v'] >= 8 and st['seen'] == st['cur'] and not dot and same_items(st['inv'], save['inv']) and st['best'] == 15
          and st['level'] == 7 and same_equip(st['equip'], save['equip']))
    check("v7 save migrates to v8: current patch notes count as read, new-item flags kept, nothing else changed",
          ok and not errors, errors or dict(st=st, dot=dot))
    await page.context.close()


async def test_bag_expand(browser):
    page, errors = await gear_page(browser)
    r = await page.evaluate('''()=>{S.gold=1e4;return {cap:invCap(),cost:bagCost(),costs:Array.from({length:10},(_,i)=>BAG.c0*BAG.g**i)};}''')
    await page.wait_for_timeout(250)
    badge = await page.evaluate("({t:gbadge.textContent,gold:gbadge.classList.contains('goldb')})")
    await page.click('[data-a=buyBag]')
    await page.wait_for_timeout(150)
    a = await page.evaluate("({gold:S.gold,rows:S.bagRows,cap:invCap(),bar:document.querySelector('.baghead .bagn').innerText,buy:document.querySelector('.grid .buyt').innerText,toast:document.getElementById('toasts').textContent})")
    bought = (r['cap'] == 30 and r['cost'] == 2000 and a['gold'] == 8000 and a['rows'] == 1 and a['cap'] == 36
              and a['bar'] == 'BAG 9 / 36' and a['buy'] == '+6\n8K g' and 'Bag expanded to 36 slots' in a['toast'])
    check('bag: buying takes the exact cost and adds 6 slots (one phone row); next row costs 4x',
          bought and r['costs'][-1] == 2000 * 4 ** 9, dict(r=r, a=a))
    # Gear badge: upgrades win (green count); with none, a gold ▲ while a row is affordable; hidden when it isn't
    bd = "({t:gbadge.textContent,on:!gbadge.hidden,gold:gbadge.classList.contains('goldb'),green:gbadge.classList.contains('okb')})"
    await page.evaluate("S.inv=S.inv.filter(i=>i.id!=='UP');S.gold=1e5;")
    await page.wait_for_timeout(250)
    b1 = await page.evaluate(bd)
    await page.evaluate('S.gold=0;')
    await page.wait_for_timeout(250)
    b2 = await page.evaluate(bd)
    check('bag: Gear badge is green upgrades first, else a gold ▲ when a bag row is affordable',
          badge['t'] == '1' and not badge['gold'] and b1 == {'t': '▲', 'on': True, 'gold': True, 'green': False} and not b2['on'],
          dict(badge=badge, b1=b1, b2=b2))
    # Not enough gold: the button is disabled and a direct action does nothing
    await page.evaluate('S.gold=7999;dirty();')
    await page.wait_for_timeout(150)
    dis = await page.is_disabled('[data-a=buyBag]')
    poor = await page.evaluate("onAction(document.querySelector('[data-a=buyBag]'));({gold:S.gold,rows:S.bagRows})")
    # Max rows: no button, "max" shown, buying past it does nothing
    await page.evaluate('S.bagRows=10;S.gold=1e12;dirty();')
    await page.wait_for_timeout(150)
    mx = await page.evaluate("({btn:!!document.querySelector('[data-a=buyBag]'),bar:document.querySelector('.baghead .bagn').innerText,cap:invCap()})")
    past = await page.evaluate("const e=document.createElement('b');e.dataset.a='buyBag';onAction(e);({gold:S.gold,rows:S.bagRows})")
    check("bag: can't buy without the gold or past 90 slots", dis and poor == {'gold': 7999, 'rows': 1} and not mx['btn']
          and mx['bar'] == 'BAG 8 / 90' and mx['cap'] == 90 and past == {'gold': 1e12, 'rows': 10}, dict(dis=dis, poor=poor, mx=mx, past=past))
    # Full bag at the new size: the 37th non-Epic drop is salvaged, the 36th fits; full count turns red
    f = await page.evaluate('''()=>{S.bagRows=1;S.autoSalvR=[false,false,false,false];S.inv=[];for(let k=0;k<35;k++)S.inv.push(makeItem('blunt',1,0));
      const a=giveItem(makeItem('blunt',1,1)),g=S.gold,b=giveItem(makeItem('blunt',1,1));dirty();return {a,b,n:S.inv.length,paid:S.gold>g};}''')
    await page.wait_for_timeout(150)
    red = await page.is_visible('.baghead .bagn.full')
    check('bag: full-bag auto-salvage uses the bought size; a full count shows red',
          f == {'a': True, 'b': False, 'n': 36, 'paid': True} and red, dict(f=f, red=red))
    check('bag: no page errors', not errors, errors)
    await page.context.close()


async def test_v8_migrates_to_v9(browser):
    save = save_v5(15, 7, now(), gold=1234)
    save.update(v=8, seenNotes='0.4.9.1')
    save['equip'] = {k: {**v, 'locked': False} for k, v in save['equip'].items()}
    save['inv'] = [{'id': 'n', 'kind': 'blunt', 'ilvl': 5, 'rar': 1, 'aff': {}, 'val': 20, 'locked': False}]
    page, errors = await open_game(browser, seed(save))
    st = await page.evaluate('({v:S.v,rows:S.bagRows,cap:invCap(),inv:S.inv,best:S.best,level:S.level,seen:S.seenNotes})')
    ok = (st['v'] == SAVE_V and st['rows'] == 0 and st['cap'] == 30 and same_items(st['inv'], save['inv']) and st['best'] == 15
          and st['level'] == 7 and st['seen'] == '0.4.9.1')
    check('v8 save migrates to v9: starts with 0 extra bag rows (30 slots), nothing else changed', ok and not errors, errors or st)
    await page.context.close()


# Loot beams: stop the game loop's own updates (no random kills or drops), then step update() by hand
LOOT_SETUP = """()=>{window.U=update;update=()=>{};R.enemies=[];R.spawnT=999;R.pending=null;R.loot=[];R.fx=[];
  S.autoSalvR=[false,false,false,false];S.inv=[];window.step=s=>{for(let t=0;t<s-1e-9;t+=0.05)U(0.05);};
  window.drop=(rar,n)=>{rollRarity=()=>rar;dropItem(5,false,40,60,n);};}"""


async def test_loot_beams(browser):
    page, errors = await open_game(browser)
    await page.evaluate(LOOT_SETUP)
    RAR_C = await page.evaluate('RAR.map(r=>r.c)')
    c = await page.evaluate("""()=>{drop(0);const l=R.loot.map(l=>({c:l.c,hold:l.hold}));step(0.5);
      return {l,left:R.loot.length,ring:R.fx.some(f=>f.k==='r'&&f.c===RAR[0].c),inv:S.inv.length};}""")
    check('loot: a drop flies an orb in its rarity colour that ends in a burst on the hero within 1s',
          c == {'l': [{'c': RAR_C[0], 'hold': 0}], 'left': 0, 'ring': True, 'inv': 1}, c)
    e = await page.evaluate("""()=>{R.fx=[];drop(3);const o={c:R.loot[0].c,hold:R.loot[0].hold,flash:R.flash>0};step(0.2);o.flashGone=R.flash===0;
      step(0.5);o.still=R.loot.length;step(0.3);o.left=R.loot.length;o.ring=R.fx.some(f=>f.k==='r'&&f.c===RAR[3].c);
      o.top=document.getElementById('ltoasts').textContent;o.bottom=document.getElementById('toasts').textContent;return o;}""")
    check('loot: an Epic orb waits at the drop spot, flashes the arena, lands, and its toast shows at the top',
          e['c'] == RAR_C[3] and e['hold'] == 0.5 and e['flash'] and e['flashGone'] and e['still'] == 1 and e['left'] == 0 and e['ring'] and 'Epic' in e['top'] and 'found!' in e['top']
          and 'found!' not in e['bottom'], e)
    r = await page.evaluate("()=>{drop(2);const o={hold:R.loot[0].hold,flash:R.flash};step(1.2);R.fx=[];return o;}")
    check('loot: a Rare orb also waits at the drop spot, without a flash', r == {'hold': 0.5, 'flash': 0}, r)
    # Item-found toasts: under the stage bar, under the boss banner when it shows, at the arena top over the menu window
    gap = """()=>{placeTopToasts();const t=document.getElementById('ltoasts').getBoundingClientRect().top,a=document.getElementById(ANCHOR).getBoundingClientRect();return Math.round(t-ANCHOR_EDGE);}"""
    g1 = await page.evaluate(gap.replace('ANCHOR_EDGE', 'a.top').replace('ANCHOR', "'frame'"))
    g2 = await page.evaluate(gap.replace('()=>{', "()=>{document.getElementById('bossui').hidden=false;").replace('ANCHOR_EDGE', 'a.bottom').replace('ANCHOR', "'bossui'"))
    await page.click('[data-tab=hero]')
    await page.wait_for_timeout(350)
    g3 = await page.evaluate(gap.replace('ANCHOR_EDGE', 'a.top').replace('ANCHOR', "'frame'"))
    await page.click('[data-a=closeSheet]')
    await page.evaluate("document.getElementById('bossui').hidden=true")
    check('loot: found toasts sit at the top of the arena, below the boss banner; over the menu window when it is open',
          (g1, g2, g3) == (6, 6, 6), dict(g1=g1, g2=g2, g3=g3))
    await page.evaluate('step(1.2);R.fx=[];')
    sv = await page.evaluate("""()=>{for(const s of SLOTS)S.equip[s.id]=makeItem(SLOT[s.id].kinds[0],90,3);S.autoSalvR=[true,true,false,false];const g=S.gold,n=S.inv.length;drop(1);const l=R.loot[0],o={c:l.c,paid:S.gold>g,kept:S.inv.length>n};
      step(0.5);const t=R.fx.find(f=>f.k==='t');o.text=t&&t.t;o.tc=t&&t.c;o.ring=R.fx.some(f=>f.k==='r');S.autoSalvR=[false,false,false,false];return o;}""")
    check('loot: an auto-salvaged drop flies a grey orb that turns into gold "+X g" text',
          sv['c'] == '#8a8f99' and sv['paid'] and not sv['kept'] and (sv['text'] or '').startswith('+') and sv['text'].endswith(' g')
          and sv['tc'] == '#ffd257' and not sv['ring'], sv)
    cap = await page.evaluate("""()=>{R.fx=[];for(let k=0;k<12;k++)drop(0);return {loot:R.loot.length,rings:R.fx.filter(f=>f.k==='r').length};}""")
    two = await page.evaluate("()=>{step(1);R.loot=[];drop(0);drop(0,1);return R.loot.map(l=>[l.x,+l.t.toFixed(2)]);}")
    check('loot: at most 8 in flight, extras burst at once; a boss second drop starts later and to the side',
          cap == {'loot': 8, 'rings': 4} and two == [[40, 0], [50, -0.12]], dict(cap=cap, two=two))
    off = await page.evaluate("()=>{step(1);R.loot=[];R.fx=[];S.lastSave=Date.now()-3*3600e3;applyOffline(3*3600);return {loot:R.loot.length,flash:R.flash};}")
    check('loot: offline drops show nothing in the arena', off == {'loot': 0, 'flash': 0}, off)
    check('loot: no page errors', not errors, errors)
    await page.context.close()
    # Reduced motion: no flying and no flash, just a ring on the hero
    ctx = await browser.new_context(viewport={'width': 400, 'height': 900}, reduced_motion='reduce')
    page = await ctx.new_page()
    errs = []
    page.on('pageerror', lambda e: errs.append(str(e)))
    await page.goto(GAME)
    await booted(page)
    await page.evaluate(LOOT_SETUP)
    rm = await page.evaluate("()=>{drop(3);return {loot:R.loot.length,flash:R.flash,ring:R.fx.some(f=>f.k==='r'&&f.c===RAR[3].c)};}")
    check('loot: with reduced motion, only a rarity ring on the hero (no flight, no flash)',
          rm == {'loot': 0, 'flash': 0, 'ring': True} and not errs, errs or rm)
    await ctx.close()


async def test_cleanup1(browser):
    page, errors = await gear_page(browser)
    await page.evaluate("findItem('R1').fresh=true;dirty();")
    await page.wait_for_timeout(150)
    t = await page.evaluate("""()=>{const q=(t,s)=>t.querySelector(s),cs=e=>e&&getComputedStyle(e),tiles=[...document.querySelectorAll('#panel .grid .tile')];
      const one=id=>tiles.find(t=>t.dataset.id===id);const r=one('R1'),up=one('UP'),lk=one('LOCK');
      return {pal:RAR.map(r=>[r.c,r.t]),bg:cs(r).getPropertyValue('--fill').trim(),border:cs(r).getPropertyValue('--edge-c').trim(),strip:!!q(r,'.tstrip'),icon:cs(r).color,
        il:cs(q(r,'.til')).color,upPos:[cs(q(up,'.tup')).left,cs(q(up,'.tup')).top,cs(q(up,'.tup')).color],ilPos:[cs(q(r,'.til')).left,cs(q(r,'.til')).bottom],lock:cs(q(lk,'.tlk')).color,
        nw:!!q(r,'.tnew'),nwText:q(r,'.tnew')&&q(r,'.tnew').textContent,nwBR:q(r,'.tnew')&&(p=>{const b=r.getBoundingClientRect();return p.right>=b.right-12&&p.top<=b.top+12})(q(r,'.tnew').getBoundingClientRect()),
        others:tiles.filter(t=>t!==r&&q(t,'.tnew')).length};}""")
    T = await tok(page, 'ink', 'ok')
    rgb = lambda h: 'rgb(%d, %d, %d)' % tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
    check('reskin: rarity colours (frame / readable name) from the UI kit',
          t['pal'] == [['#a8a196', '#cfc9bf'], ['#4fb86c', '#8fdca2'], ['#3d8fe0', '#8fc0f2'], ['#9a63ea', '#c7a6f7']], t['pal'])
    check('reskin: tiles with a rarity edge (65% fading to 15%) and a radial rarity glow, no bottom strip; light "iL n" bottom-left and padlock, green ▲ top-left (v0.5.0 mockup)',
          t['bg'].startswith('radial-gradient(circle,color-mix(in srgb,#3d8fe0 20%') and t['border'].startswith('linear-gradient(180deg,color-mix(in srgb,#3d8fe0 65%,transparent),color-mix(in srgb,#3d8fe0 15%') and not t['strip'] and t['icon'] == rgb('#3d8fe0')
          and t['il'] == T['ink'] and t['upPos'][:2] == ['5px', '3px'] and t['ilPos'] == ['5px', '3px'] and t['upPos'][2] == T['ok'] and t['lock'] == T['ink'], (t, T))
    check('cleanup: a small gold dot in the top-right corner of an unseen tile (iL stays visible), only there', t['nw'] and t['nwText'] == '' and t['nwBR'] and t['others'] == 0, t)
    await card(page, 'R1')
    c = await page.evaluate("""()=>{const x=document.querySelector('#gsbox .gsh .xbtn[data-a=gsClose]').getBoundingClientRect(),b=document.getElementById('gsbox').getBoundingClientRect();
      return {name:getComputedStyle(document.querySelector('#gsbox .ccard.nw b')).color,xr:x.right,cr:b.right,xh:x.height}}""")
    await tap(page, '#gsbox [data-a=gsClose]')
    closed = await page.evaluate(GS) is None
    gone = await page.evaluate("!document.querySelector('#panel .tile[data-id=R1] .tnew')")
    await card(page, 'C1')
    await page.mouse.click(5, 5)  # tap outside the sheet
    await page.wait_for_timeout(100)
    outside = await page.evaluate(GS) is None
    check('cleanup: Compare has an ✕ top-right, the item name in its light rarity colour; ✕ and a tap outside close it; NEW goes once opened',
          c['name'] == 'rgb(143, 192, 242)' and c['cr'] - c['xr'] < 20 and c['xh'] >= 40 and closed and outside and gone, dict(c=c, closed=closed, outside=outside, gone=gone))
    # Toast: item name in its light rarity colour
    tc = await page.evaluate("""()=>{rollRarity=()=>3;dropItem(5,false,40,60);const b=document.querySelector('#ltoasts .toast:last-child b');
      return {name:b&&b.textContent,color:b&&getComputedStyle(b).color,text:document.querySelector('#ltoasts .toast:last-child').textContent};}""")
    check('cleanup: found toasts show the item name in its light rarity colour',
          tc['color'] == 'rgb(199, 166, 247)' and tc['text'] == tc['name'] + ' found!' and tc['name'].startswith('Epic'), tc)
    # "?" is gone from the top strip; How to play is the first row in Settings and opens help
    q = await page.evaluate("({top:!!document.querySelector('#toprow [data-a=help]'),cog:document.querySelectorAll('#toprow [data-a=settings] svg path').length})")
    await page.click('[data-a=settings]')
    first = await page.evaluate("document.querySelector('#settings .slist [data-a]').dataset.a")
    await page.click('#settings [data-a=help]')
    await page.wait_for_timeout(100)
    h = await page.evaluate("({help:document.getElementById('mcard').classList.contains('help'),modal:document.getElementById('modal').classList.contains('show'),settings:document.getElementById('settings').classList.contains('show')})")
    check('cleanup: no "?" in the top strip; the cog opens Settings, whose first row How to play opens help',
          not q['top'] and q['cog'] == 1 and first == 'help' and h == {'help': True, 'modal': True, 'settings': False}, dict(q=q, first=first, h=h))
    check('cleanup: no page errors', not errors, errors)
    await page.context.close()


CLOUD_MOCK = ("window.__sets=[];window.claude={use:async n=>n==='user'?{id:async()=>'u1'}:n==='db'?"
              "{doc:p=>({get:async()=>({exists:true,data:()=>window.__cloud}),set:async d=>{window.__sets.push(d)}})}:null};")


async def cloud_case(browser, local, cloud, click):
    """Returns (prompt shown?, best stage of the save uploaded to the cloud, page errors)."""
    init = CLOUD_MOCK + f"window.__cloud={{json:{json.dumps(json.dumps(cloud))},lastSave:{cloud['lastSave']}}};"
    if local:
        init += f"localStorage.setItem('{KEY}',JSON.stringify({json.dumps(local)}));"
    page, errors = await open_game(browser, init)
    await page.wait_for_function("window.__sets.length||document.querySelector('[data-a=pickSave]')", timeout=5000)
    await page.wait_for_timeout(300)  # let any follow-up save land
    shown = await page.is_visible('[data-a=pickSave]')
    if shown and click:
        await page.click(f'[data-a=pickSave][data-k={click}]')
        await page.wait_for_function('window.__sets.length', timeout=5000)
        await page.wait_for_timeout(300)
    # Only best stage is compared: offline progress on load can add levels.
    up = await page.evaluate("()=>{const s=window.__sets.at(-1);if(!s)return 'none';return String(JSON.parse(s.json).best)}")
    await page.context.close()
    return shown, up, errors


async def test_cloud_save(browser):
    shown, up, err = await cloud_case(browser, save_v5(25, 18, now() - 3600e3), save_v5(-1, 1, now() - 60e3), 'local')
    check('cloud: newer but empty cloud save asks, and keeping this device uploads it', shown and up == '25' and not err, (shown, up, err))
    shown, up, err = await cloud_case(browser, None, save_v5(25, 18, now() - 60e3), None)
    check('cloud: fresh device loads the cloud save without asking', not shown and up == '25' and not err, (shown, up, err))
    shown, up, err = await cloud_case(browser, save_v5(-1, 1, now() - 30e3), save_v5(25, 18, now() - 600e3), None)
    check('cloud: newer fresh-device save never overwrites cloud progress', not shown and up == '25' and not err, (shown, up, err))

REFUSE_MOCK = ("window.__sets=[];window.claude={use:async n=>n==='user'?{id:async()=>'u1'}:n==='db'?"
               "{doc:p=>({get:async()=>({exists:false}),set:async d=>{throw {code:'not_granted'}}})}:null};")
SIGNED_OUT_MOCK = "window.claude={use:async n=>n==='user'?{id:async()=>null}:{doc:()=>({})}};"
WARN_STATE = ("({warn:!!document.querySelector('#mcard.devwarn')&&document.getElementById('modal').classList.contains('show'),"
              "chip:!document.getElementById('devonly').hidden,sync:document.getElementById('sync').textContent})")


async def test_device_only_warning(browser):
    page, errors = await open_game(browser, REFUSE_MOCK, web=True)
    await page.wait_for_function("document.querySelector('#mcard.devwarn')", timeout=5000)
    w = await page.evaluate(WARN_STATE)
    text = await page.inner_text('#mcard')
    await page.click('[data-a=deviceOk]')
    closed = not await page.is_visible('#modal.show')
    await reload(page)
    await page.wait_for_timeout(1500)
    w2 = await page.evaluate(WARN_STATE)
    check('device only: cloud refused shows the warning once with the chip; dismissed it stays gone after a reload',
          w['warn'] and w['chip'] and 'may be lost' in text and 'Contributor access' in text and closed
          and not w2['warn'] and w2['chip'], (w, closed, w2))
    check('device only: no page errors (refused)', not errors, errors)
    await page.context.close()

    page, errors = await open_game(browser, SIGNED_OUT_MOCK)
    await page.wait_for_function("document.querySelector('#mcard.devwarn')", timeout=5000)
    w = await page.evaluate(WARN_STATE)
    check('device only: signed out of Claude shows the warning and chip', w['warn'] and w['chip'] and not errors, (w, errors))
    await page.context.close()

    page, errors = await open_game(browser, CLOUD_MOCK + f"window.__cloud=null;localStorage.setItem('{KEY}_deviceOnlySeen','1');")
    await page.wait_for_function('window.__sets.length', timeout=5000)
    await page.wait_for_timeout(800)
    w = await page.evaluate(WARN_STATE)
    rearmed = await page.evaluate(f"localStorage.getItem('{KEY}_deviceOnlySeen')===null")
    check('device only: no warning and no chip when cloud save works; a working cloud re-arms the warning',
          not w['warn'] and not w['chip'] and 'Cloud save on' in w['sync'] and rearmed and not errors, (w, rearmed, errors))
    await page.context.close()

    page, errors = await open_game(browser)  # opened as a plain file: chip only, no popup
    await page.wait_for_timeout(1000)
    w = await page.evaluate(WARN_STATE)
    check('device only: no Claude runtime gets the chip but no popup', not w['warn'] and w['chip'] and not errors, (w, errors))
    await page.context.close()


FREEZE = "update=()=>{};"  # stop the fight so the save stays still while it is compared
SNAP = "(()=>{const x=JSON.parse(JSON.stringify(S));delete x.lastSave;return JSON.stringify(x)})()"


async def load_code(page, code):
    await page.click('[data-a=settings]')
    await page.click('#settings [data-a=codeLoad]')
    await page.fill('#codein', code)
    await page.click('[data-a=codeRead]')
    await page.wait_for_timeout(200)


async def test_save_code(browser):
    page, errors = await open_game(browser, seed(save_v5(12, 6, now(), gold=777)))
    await page.evaluate(FREEZE)
    await page.wait_for_timeout(200)
    before = await page.evaluate(SNAP)
    code = await page.evaluate('saveCode()')
    await page.evaluate('S.gold=1;S.best=-1;S.level=1;S.inv=[]')
    await load_code(page, code)
    confirm = await page.inner_text('#mcard')
    await page.click('[data-a=codeDo]')
    after = await page.evaluate(SNAP)
    check('save code: export then import gives back the same save, after a confirm that names what it replaces',
          code.startswith('IR1:') and before == after and 'replaces your current progress' in confirm and 'Best stage Earth 2-3' in confirm,
          (code[:12], confirm[:120], before[:200], after[:200]))

    cancelled = await page.evaluate("(async()=>{const s=JSON.stringify(S);await new Promise(r=>setTimeout(r,0));return s})()")
    await load_code(page, code)
    await page.click('#mcard [data-a=closeModal]')
    check('save code: Cancel on the confirm changes nothing', await page.evaluate('JSON.stringify(S)') == cancelled
          and await page.evaluate('R.codeSave') is None)

    plain = 'IR0:' + __import__('base64').b64encode(json.dumps(json.loads(await page.evaluate('JSON.stringify(S)'))).encode()).decode()
    ok_plain = await page.evaluate(f"readCode({json.dumps(plain)}).then(x=>!!x&&x.best===S.best)")
    ok_wrap = await page.evaluate("saveCode().then(c=>readCode(c.replace(/(.{40})/g,'$1\\n '))).then(x=>!!x)")
    check('save code: uncompressed codes and codes with line breaks read fine', ok_plain and ok_wrap, (ok_plain, ok_wrap))

    b = lambda t: __import__('base64').b64encode(t.encode()).decode()
    bad = ['', 'hello', 'IR1:@@@@', 'IR1:' + code[4:40], code[:-12], 'IR0:' + b('not json'), 'IR0:' + b('{"v":9}'),
           'IR0:' + b('[1,2]'), 'IR0:' + b(json.dumps({**save_v5(5, 3, now()), 'v': 99})), 'IR2:' + code[4:]]
    held = await page.evaluate(SNAP)
    res = await page.evaluate(f"Promise.all({json.dumps(bad)}.map(c=>readCode(c))).then(a=>a.map(x=>x===null))")
    await load_code(page, 'IR1:garbage==')
    ui = await page.evaluate("({toast:document.getElementById('toasts').innerText,box:!!document.getElementById('codein'),codeSave:R.codeSave})")
    check('save code: broken codes are rejected and nothing changes', all(res) and "isn't valid" in ui['toast'] and ui['box']
          and ui['codeSave'] is None and await page.evaluate(SNAP) == held, (res, ui))

    old = save_v5(25, 18, now() - 86400e3, gold=4321)
    old['inv'] = [{'id': 'c', 'kind': 'blunt', 'ilvl': 3, 'rar': 3, 'aff': {}, 'val': 20}]
    await page.click('#mcard [data-a=closeModal]')
    await load_code(page, 'IR0:' + b(json.dumps(old)))
    await page.click('[data-a=codeDo]')
    m = await page.evaluate("({v:S.v,best:S.best,gold:S.gold,locked:S.inv[0].locked,bagRows:S.bagRows,seen:S.seenNotes,"
                            "fresh:Date.now()-S.lastSave<5000,toast:document.getElementById('toasts').innerText})")
    check('save code: an older (v5) code migrates to the current save with no offline reward',
          m['v'] == SAVE_V and m['best'] == 25 and m['gold'] == 4321 and m['locked'] is True and m['bagRows'] == 0 and m['fresh']
          and 'Save code loaded' in m['toast'], m)

    await page.click('[data-a=settings]')
    await page.click('#settings [data-a=codeCopy]')
    await page.wait_for_timeout(2500)
    shown = await page.evaluate("(()=>{const t=document.getElementById('codeout');return t?t.value:null})()")
    copied = 'copied' in await page.inner_text('#toasts')
    valid = shown is None or await page.evaluate(f"readCode({json.dumps(shown)}).then(x=>!!x)")
    check('save code: Copy code copies, or shows the code to copy by hand when the clipboard is blocked', (copied or shown) and valid,
          (copied, (shown or '')[:20]))
    check('save code: no page errors', not errors, errors)
    await page.context.close()

    ctx = await browser.new_context(viewport={'width': 360, 'height': 640})
    page = await ctx.new_page()
    await page.goto(GAME)
    await booted(page)
    await page.click('[data-a=settings]')
    box = await page.evaluate("(()=>{const r=document.querySelector('#settings .card').getBoundingClientRect();"
                              "const b=[...document.querySelectorAll('#settings [data-a^=code]')].map(e=>e.getBoundingClientRect());"
                              "return {top:r.top,bottom:r.bottom,right:r.right,sw:document.documentElement.scrollWidth,"
                              "h:Math.min(...b.map(x=>x.height)),inside:b.every(x=>x.right<=r.right&&x.left>=r.left)}})()")
    check('save code: Settings with the backup row fits a 360x640 phone', box['top'] >= 0 and box['bottom'] <= 640
          and box['right'] <= 360 and box['sw'] <= 360 and box['h'] >= 44 and box['inside'], box)
    await ctx.close()

TREE = """(()=>{const rows=[...document.querySelectorAll('#panel .mrow')].map(r=>({ms:+r.dataset.ms,row:r.className.replace('mrow ',''),
  lvl:r.querySelector('.mlvl').textContent,nodes:[...r.querySelectorAll('.mnode')].map(n=>({id:n.dataset.id,st:n.className.replace('mnode ','')}))}));
  const c=document.querySelector('#panel .mcard');return {rows,card:{cls:c.className,name:c.querySelector('.mct b')?.textContent,
  sub:c.querySelector('.mct .small')?.textContent,desc:c.querySelector('.mcd')?.textContent,
  btns:[...c.querySelectorAll('button')].map(b=>b.dataset.a+':'+b.textContent)},
  chips:[...document.querySelectorAll('.seg [data-t=mastery]')].map(b=>({t:b.textContent,dot:!!b.querySelector('.dot')})),
  meta:document.querySelector('.mmeta').textContent,lv:document.querySelector('.mlv').textContent,reset:!!document.querySelector('.mhead [data-a=resetPicks]'),
  names:[...document.querySelectorAll('#panel .mnode .mnm')].length,neb:getComputedStyle(document.querySelector('.mtree')).getPropertyValue('--neb-a').trim()}})()"""


async def test_mastery_tree(browser):
    page, errors = await open_game(browser)
    await page.evaluate("update=()=>{};S.mastery.greatsword={lvl:17,xp:0};S.mastery.shield={lvl:3,xp:0};S.picks.greatsword={5:'cleave'};dirty();")
    await open_mastery(page)
    await page.wait_for_timeout(150)
    t = await page.evaluate(TREE)
    st = {r['ms']: (r['row'], [n['st'] for n in r['nodes']]) for r in t['rows']}
    desc = await page.evaluate("MUT.greatsword[10][0][2]")
    ok = (st == {5: ('done', ['chosen', 'lost']), 10: ('ready', ['avail sel', 'avail']), 15: ('ready', ['avail', 'avail']),
                 20: ('locked', ['locked', 'locked']), 25: ('locked', ['locked', 'locked']), 30: ('locked', ['locked', 'locked'])}
          and [r['lvl'] for r in t['rows']] == ['5', '10', '15', '20', '25', '30']
          and t['chips'] == [{'t': 'Greatsword 17', 'dot': True}, {'t': 'Shield 3', 'dot': False}, {'t': 'Blunt 0', 'dot': False}]
          and t['lv'] == '17' and t['meta'] == 'Next at 20' and t['reset'] and t['names'] == 12 and t['neb'] != ''
          and t['card']['name'] == 'Momentum' and t['card']['sub'] == 'Mastery 10 · pick 1 of 2' and t['card']['desc'] == desc
          and t['card']['btns'] == ['pick:Choose'] and 'avail' in t['card']['cls'])
    check('mastery tree: a star chart (nebula per path) with chosen / not chosen / available / locked per milestone and every pick named; a waiting pick is preselected with Choose; Reset in the header', ok, t)

    await page.click('.mnode[data-id=secondwind]')
    await page.wait_for_timeout(80)
    lk = (await page.evaluate(TREE))['card']
    full = await page.evaluate("MUT.greatsword[20][1][2]")
    await page.click('.mnode[data-id=focus]')
    await page.wait_for_timeout(80)
    lost = (await page.evaluate(TREE))['card']
    check('mastery tree: tapping any node shows its full description; locked and not-chosen ones have no Choose',
          lk['desc'] == full and lk['sub'] == 'Mastery 20 · locked' and lk['btns'] == []
          and lost['sub'] == 'Mastery 5 · not chosen' and not any(b.startswith('pick') for b in lost['btns']), (lk, lost))

    await page.click('.mnode[data-id=giant]')
    await page.click('.mcard [data-a=pick]')
    await page.wait_for_timeout(100)
    t = await page.evaluate(TREE)
    row10 = [r for r in t['rows'] if r['ms'] == 10][0]
    picked = await page.evaluate("({p:S.picks.greatsword,toast:document.getElementById('toasts').innerText})")
    # A locked or already-picked milestone can't be picked, even by a forged tap
    await page.evaluate("(()=>{const b=document.createElement('b');Object.assign(b.dataset,{a:'pick',p:'greatsword',ms:'20',id:'ironwill'});onAction(b)})()")
    forged = await page.evaluate("S.picks.greatsword[20]===undefined")
    check('mastery tree: Choose picks the mutation and the tree updates; locked picks are refused',
          picked['p'] == {'5': 'cleave', '10': 'giant'} and 'Mutation chosen: Giant Slayer' in picked['toast'] and forged
          and row10['row'] == 'done' and [n['st'] for n in row10['nodes']] == ['lost', 'chosen sel']
          and t['card']['sub'] == 'Mastery 10 · chosen' and t['chips'][0]['dot'], (picked, row10, t['card']))
    await page.click('.mhead [data-a=resetPicks]')
    await page.wait_for_timeout(100)
    reset = await page.evaluate("JSON.stringify(S.picks.greatsword)")
    check('mastery tree: Reset picks clears the path', reset == '{}', reset)

    icons = await page.evaluate("""Object.entries(MUT).flatMap(([p,ms])=>Object.values(ms).flat().map(m=>({id:m[0],ok:typeof m[3]==='string'&&/currentColor/.test(m[3])})))""")
    ids = [i['id'] for i in icons]
    drawn = []
    for p in ('greatsword', 'shield', 'blunt'):
        await page.click(f'.seg [data-k={p}]')
        await page.wait_for_timeout(80)
        drawn.append(await page.evaluate("[...document.querySelectorAll('#panel .mnode')].every(n=>n.querySelector('svg [fill=currentColor],svg [stroke=currentColor]'))&&document.querySelectorAll('#panel .mnode').length"))
    check('mastery tree: every mutation has its own filled icon, drawn on every path',
          all(i['ok'] for i in icons) and len(ids) == 24 and len(set(ids)) == 24 and drawn == [12, 6, 6] and not errors, (drawn, errors))
    await page.context.close()


async def test_settings_and_help(browser):
    page, errors = await open_game(browser, web=True)
    await page.evaluate("update=()=>{};")
    await page.click('[data-a=settings]')
    rows = await page.evaluate("[...document.querySelectorAll('#settings .slist .srow')].filter(r=>!r.closest('[hidden]')).map(r=>r.querySelector('.sn').textContent+(r.querySelector('.sic svg')?'*':''))")
    sav = await page.evaluate("({s:document.getElementById('sync').textContent,a:document.getElementById('syncago').textContent,"
                              "dev:!document.getElementById('devonly').hidden,sw:document.getElementById('soundsw').getAttribute('aria-checked')})")
    check('settings: icon rows How to play / What\'s new / Sound / Volume / Screen effects / Auto-salvage / Copy run stats, then the save status card',
          rows == ['How to play*', "What's new*", 'Sound*', 'Volume*', 'Screen effects*', 'Auto-salvage*', 'Copy run stats*'] and sav['s'] == 'Saved on this device only'
          and sav['a'].startswith('Saved ') and sav['a'].endswith(('ago', 'just now')) and sav['dev'] and sav['sw'] == 'true', (rows, sav))

    auto = await page.evaluate("S.autoSalvR=[true,false,false,false];syncSettings();({v:S.autoSalvR[0],t:document.getElementById('autosalvv').textContent})")
    await page.click('#soundsw')
    snd = await page.evaluate("({s:S.sound,a:document.getElementById('soundsw').getAttribute('aria-checked')})")
    await reload(page)
    await page.click('[data-a=settings]')
    kept = await page.evaluate("({s:S.sound,a:document.getElementById('soundsw').getAttribute('aria-checked'),t:document.getElementById('autosalvv').textContent})")
    check('settings: Auto-salvage shows and changes its value; the Sound switch is saved across a reload',
          auto == {'v': True, 't': 'Common'} and snd == {'s': False, 'a': 'false'} and kept == {'s': False, 'a': 'false', 't': 'Common'}, (auto, snd, kept))

    await page.click('#settings [data-a=help]')
    await page.wait_for_timeout(80)
    topics = await page.evaluate("[...document.querySelectorAll('#mcard .htopic')].map(t=>t.querySelector('.sn').textContent+(t.querySelector('svg')?'*':''))")
    bad = []
    for k in ('fight', 'map', 'gear', 'train', 'mastery', 'away', 'save'):
        await page.click(f'[data-a=helpTopic][data-k={k}]')
        r = await page.evaluate("""[...document.querySelectorAll('#mcard .htopic')].filter(t=>t.querySelector('.hbody').offsetHeight>0).map(t=>[t.dataset.k,t.querySelector('.hbody').textContent.length,t.querySelector('button').getAttribute('aria-expanded')])""")
        if len(r) != 1 or r[0][0] != k or not (20 < r[0][1] < 260) or r[0][2] != 'true':
            bad.append((k, r))
    await page.click('[data-a=helpTopic][data-k=save]')
    none_open = await page.evaluate("document.querySelectorAll('#mcard .htopic.open').length")
    away = await page.evaluate("document.querySelector('.htopic[data-k=away] .hbody').textContent")
    gear = await page.evaluate("document.querySelector('.htopic[data-k=gear] .hbody').textContent")
    check('how to play: seven topics with icons from Settings (Map among them); one open at a time, short text, tap again to close',
          topics == ['Fighting*', 'Map*', 'Gear*', 'Training*', 'Mastery*', 'While you are away*', 'Saving*'] and not bad and none_open == 0
          and '65%' in away and 'up to 24 hours' in away and 'a dot' in gear and 'ring' not in gear, (topics, bad, none_open))
    await page.click('[data-a=helpBack]')
    back = await page.evaluate("({m:document.getElementById('modal').classList.contains('show'),s:document.getElementById('settings').classList.contains('show')})")
    await page.click('#settings [data-a=closeSettings]')
    shut = await page.evaluate("document.getElementById('settings').classList.contains('show')")
    check('how to play: ‹ Settings goes back; the ✕ closes Settings', back == {'m': False, 's': True} and not shut and not errors, (back, shut, errors))
    await page.context.close()


OFFLINE_RUN = """([rar,salvOn])=>{update=()=>{};S.best=14;S.level=10;S.xp=0;S.autoSalvR=[0,1,2,3].map(i=>salvOn&&i<3);S.inv=[];S.bagRows=BAG.maxRows;rollRarity=()=>rar;
  if(salvOn)for(const s of SLOTS)S.equip[s.id]=makeItem(SLOT[s.id].kinds[0],90,3);// worn gear far above the drops: none is an upgrade
  const i=S.best,st=stats(),sec=5*3600,dps=st.dmg*st.aps*(1+st.crit*(st.critMult-1))*OFFLINE_EFF;
  const kills=Math.floor(Math.min(dps/enemyHp(i),OFFLINE_MAX_TPS)*sec),n=Math.min(Math.round(kills*DROP_CHANCE),60);
  const d0=S.dust,g0=S.gold,lv0=S.level,m0=S.mastery[S.equip.weapon.kind].lvl,sv=n*salvageGold(i,rar);
  applyOffline(sec);const tiles=[...document.querySelectorAll('#mcard .stile')].map(t=>[t.querySelector('.sv').textContent,t.querySelector('.sl').textContent]);
  return {tiles,chips:[...document.querySelectorAll('#mcard .rchip')].map(c=>c.textContent),head:document.querySelector('#mcard .offt').textContent,
   line:document.querySelector('#mcard .offh .small').textContent,items:document.querySelector('#mcard .offitems .sgrp').textContent,
   exp:{gold:'+'+fmt(S.gold-g0-(salvOn?sv:0)),lv:'+'+(S.level-lv0),now:S.level,kills:fmt(kills),m:'+'+(S.mastery[S.equip.weapon.kind].lvl-m0),
    ml:S.mastery[S.equip.weapon.kind].lvl,n,sv:fmt(sv),dust:'+'+fmt(Math.floor(kills/STAGE_THREAT)*2)+' ✦',dd:S.dust-d0,dw:Math.floor(kills/STAGE_THREAT)*2}}}"""


async def test_offline_summary(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate(OFFLINE_RUN, [2, False])
    e = r['exp']
    ok = (r['head'] == '5h 0m' and r['line'] == 'Farming Earth 2-5 at 65%' and e['n'] > 0
          and e['dd'] == e['dw'] > 0 and r['tiles'] == [[e['gold'], 'Gold'], [e['dust'], 'Stardust'], [e['lv'], f"Levels (now {e['now']})"], [e['kills'], 'Enemies defeated'],
                             [e['m'], f"Greatsword mastery (now {e['ml']})"]]
          and r['items'] == f"Items found · {e['n']}" and r['chips'] == [f"{e['n']} Rare"])
    check('offline summary: time, stage, Gold / Stardust (2 ✦ per 30 enemies) / Levels / Enemies / Mastery tiles and rarity chips match what was given', ok, r)
    await page.click('#mcard [data-a=closeModal]')
    r = await page.evaluate(OFFLINE_RUN, [1, True])
    e = r['exp']
    check('offline summary: auto-salvaged drops show as "N salvaged · +X g · +Y ✦", kept out of the Gold tile',
          len(r['chips']) == 1 and r['chips'][0].startswith(f"{e['n']} salvaged · +{e['sv']} g · +") and r['chips'][0].endswith(' ✦') and r['tiles'][0][0] == e['gold'] and not errors, (r, errors))
    await page.context.close()


# Recorded in v0.4.994 at the same seed: gold, level, XP, mastery level and XP, items kept (kind and rarity), their total value;
# once held back by the offline cap (5 h) and once by the hero's damage (9 h). v0.5.0 rolls the item kind by the slot weights (SLOTS drop),
# so kinds and values were recorded again then, and again in v0.5.3 (no Utility lines, ±3% main rolls: other dice); gold, XP, mastery and the
# number of items must not change.
OFFLINE_BEFORE = [[10401, 21, 2176, 14, 174, 32, "b0 a0 b0 h0 b0 s0 r0 s0 g1 g0 b0 a0 b0 h2 a1 b0 h2 b0 s0 b0 g1 a0 h0 b0 g0 g0 g0 r0 h1 g0 s0 b0", 3515], [374, 14, 374, 1, 52, 1, "b0", 64]]


async def test_offline_same(browser):
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("""()=>[[10,5],[0.2,9]].map(([val,h])=>{S=newState();update=()=>{};S.best=24;S.level=14;S.autoSalvR=[false,false,false,false];S.bagRows=BAG.maxRows;S.inv=[];S.equip.weapon.main=val;seedRnd(8);applyOffline(h*3600);
      return [Math.round(S.gold),S.level,Math.round(S.xp),S.mastery.greatsword.lvl,Math.round(S.mastery.greatsword.xp),S.inv.length,S.inv.map(i=>i.kind[0]+i.rar).join(' '),Math.round(S.inv.reduce((a,i)=>a+i.main,0))]})""")
    check('offline: the same save and time away gives exactly the gold, XP and drop count of v0.4.994 (kinds by slot weight since v0.5.0)', r == OFFLINE_BEFORE and not errors, (r, errors))
    await page.context.close()


async def test_cleanup3_layout(browser):
    for w, h in ((390, 844), (360, 640), (1280, 800)):
        ctx = await browser.new_context(viewport={'width': w, 'height': h})
        page = await ctx.new_page()
        await page.goto(GAME)
        await booted(page)
        await page.evaluate("update=()=>{};S.mastery.greatsword={lvl:17,xp:0};S.mastery.shield={lvl:12,xp:0};S.mastery.blunt={lvl:3,xp:0};dirty();")
        fit = """(sel)=>{const vw=innerWidth,vh=innerHeight,c=document.querySelector(sel).getBoundingClientRect();
          const small=[...document.querySelectorAll(sel+' button,'+sel+' label.srow')].filter(b=>b.offsetParent&&b.getBoundingClientRect().height<43.5).map(b=>b.textContent.trim().slice(0,20));
          return {in:c.left>=0&&c.top>=0&&c.right<=vw+0.5&&c.bottom<=vh+0.5,page:document.documentElement.scrollWidth<=vw&&document.documentElement.scrollHeight<=vh,small}}"""
        res = {}
        await open_mastery(page)
        await page.wait_for_timeout(100)
        res['mastery'] = await page.evaluate("""(()=>({chips:[...document.querySelectorAll('.seg button')].every(b=>b.scrollWidth<=b.clientWidth+1),
          nodes:[...document.querySelectorAll('.mnode')].every(n=>n.getBoundingClientRect().width>=52),
          card:(()=>{const c=document.querySelector('.mcard').getBoundingClientRect(),p=document.getElementById('panel').getBoundingClientRect();return c.bottom<=p.bottom+0.5&&c.right<=p.right+0.5})(),
          page:document.documentElement.scrollWidth<=innerWidth&&document.documentElement.scrollHeight<=innerHeight}))()""")
        await page.click('[data-a=settings]')
        res['settings'] = await page.evaluate(fit, '#settings .card')
        await page.click('#settings [data-a=help]')
        await page.click('[data-a=helpTopic][data-k=fight]')
        res['help'] = await page.evaluate(fit, '#mcard')
        await page.click('[data-a=closeModal]')
        await page.evaluate("S.best=14;applyOffline(5*3600)")
        res['offline'] = await page.evaluate(fit, '#mcard')
        ok = all(res['mastery'].values()) and all(v['in'] and v['page'] and not v['small'] for k, v in res.items() if k != 'mastery')
        check(f'layout {w}x{h}: mastery tree, Settings, How to play and the offline summary fit, buttons at least 44px', ok, res)
        await ctx.close()


async def test_v9_migrates_to_v10(browser):
    save = save_v5(15, 7, now(), gold=50)
    save.update({'v': 9, 'seenNotes': '0.4.9.9', 'bagRows': 2})
    page, errors = await open_game(browser, seed(save))
    st = await page.evaluate("({v:S.v,sound:S.sound,rows:S.bagRows,best:S.best,level:S.level})")
    check('v9 save migrates to v10: sound on, nothing else changed', st == {'v': SAVE_V, 'sound': True, 'rows': 2, 'best': 15, 'level': 7}
          and not errors, (st, errors))
    await page.context.close()

FAKE_AUDIO = """window.__snd=[];window.__gains=[];class FP{constructor(){this.value=0;this.peak=0}setValueAtTime(v){this.value=v}linearRampToValueAtTime(v){this.peak=Math.max(this.peak,v)}exponentialRampToValueAtTime(){}}
class FN{constructor(){this.gain=new FP();this.frequency=new FP();this.playbackRate=new FP()}connect(){}start(){window.__snd.push(this)}stop(){}}
window.AudioContext=class{constructor(){this.currentTime=0;this.sampleRate=8000;this.destination={}}resume(){}createGain(){const g=new FN();__gains.push(g);return g}
 createOscillator(){return new FN()}createBufferSource(){return new FN()}createBiquadFilter(){return new FN()}createBuffer(c,n){return{getChannelData:()=>new Float32Array(n)}}
 decodeAudioData(){return Promise.resolve({})}};"""
SOUND_EVENTS = ['hit', 'crit', 'bossHit', 'kill', 'hurt', 'block', 'bossDown', 'fall', 'clear', 'levelUp',
                'loot0', 'loot1', 'loot2', 'loot3', 'coin', 'buy', 'mutation', 'tap']


async def test_sound_play(browser):
    page, errors = await open_game(browser, FAKE_AUDIO)
    await page.evaluate("update=()=>{};")
    locked = await page.evaluate("play('levelUp')")
    await page.mouse.click(5, 5)  # first tap unlocks audio
    r = await page.evaluate("""(()=>{const out={};const reset=()=>{for(const k in sndLast)delete sndLast[k];};
      S.sound=true;S.volume=0.5;reset();out.on=play('levelUp');
      reset();S.sound=false;out.off=play('levelUp');S.sound=true;
      reset();S.volume=0;out.zero=play('levelUp');S.volume=0.5;
      reset();R.quiet=true;out.quiet=play('levelUp');R.quiet=false;
      reset();const n0=__snd.length;play('loot3');out.nodes=__snd.length-n0;out.peak=__gains.at(-1).gain.peak;
      reset();const ks=[];for(let i=0;i<8;i++){delete sndLast.kill;ks.push(play('kill').vol);}out.kills=ks;
      reset();out.h1=!!play('hit');out.h2=!!play('hit');out.u1=!!play('hurt');out.u2=!!play('hurt');
      return out;})()""")
    # time passes by moving the last-played stamps back (real waits overshoot on a busy machine)
    later = await page.evaluate("sndLast.hit-=70;sndLast.hurt-=70;({hit:!!play('hit'),hurt:!!play('hurt')})")
    hurt_ok = await page.evaluate("sndLast.hurt-=200;!!play('hurt')")
    await page.evaluate("Object.defineProperty(document,'hidden',{get:()=>true,configurable:true});for(const k in sndLast)delete sndLast[k];")
    hidden = await page.evaluate("play('levelUp')")
    on = r['on']
    ok = (locked is False and on and abs(on['vol'] - 0.5 * 0.4) < 1e-9 and 0.94 <= on['rate'] <= 1.06
          and r['off'] is False and r['zero'] is False and r['quiet'] is False and hidden is False
          and r['nodes'] == 5 and abs(r['peak'] - 0.5 * 0.4) < 1e-9)
    check('sound: play() waits for the first tap, then applies volume × sound volume and ±6% pitch; silent when off, at 0%, offline or hidden',
          ok, dict(locked=locked, r=r, hidden=hidden))
    ks = r['kills']
    check('sound: rate limits (hit 60ms, hurt 250ms) and kills get quieter when they repeat quickly',
          r['h1'] and not r['h2'] and later['hit'] and r['u1'] and not r['u2'] and not later['hurt'] and hurt_ok
          and all(a >= b for a, b in zip(ks, ks[1:])) and ks[0] > ks[-1] and ks[-1] >= 0.4 * ks[0] - 1e-9 and not errors,
          dict(r=r, later=later, hurt_ok=hurt_ok, errors=errors))
    await page.context.close()


async def test_sound_table(browser):
    page, errors = await open_game(browser, FAKE_AUDIO)
    t = await page.evaluate("SOUNDS")
    bad = [k for k in SOUND_EVENTS if k not in t]
    shape = [k for k, s in t.items() if not (s['w'] in ('sine', 'triangle', 'square', 'sawtooth', 'noise') and 0 < s['d'] <= 0.7
             and 0 < s['v'] <= 0.5 and (s['w'] == 'noise' or s['f'] > 0))]
    gaps = {k: t[k].get('gap') for k in ('hit', 'crit', 'kill', 'hurt', 'block')}
    loud = sorted(t, key=lambda k: -t[k]['v'])[:4]
    check('sound: every game event has a SOUNDS entry; recipes are short and soft, loud only for level up / boss / Epic',
          not bad and not shape and t['hit']['d'] < 0.15 and gaps == {'hit': 60, 'crit': 80, 'kill': 80, 'hurt': 250, 'block': 150}
          and set(loud) <= {'levelUp', 'bossDown', 'loot3', 'mutation'} and t['tap']['v'] <= 0.05, dict(bad=bad, shape=shape, gaps=gaps, loud=loud))
    await page.mouse.click(5, 5)
    f = await page.evaluate("""(async()=>{const urls=[];window.fetch=u=>{urls.push(u);return Promise.resolve({arrayBuffer:()=>Promise.resolve(new ArrayBuffer(8))})};
      SOUNDS.test='audio/test.ogg';SOUNDS.test2={file:'audio/t2.ogg',v:0.5};const a=play('test');await new Promise(r=>setTimeout(r,60));
      delete sndLast.test;const n0=__snd.length;const b=play('test');const c=play('test2');return {a:!!a,b:!!b,c:c&&c.vol,urls,started:__snd.length-n0}})()""")
    check('sound: an entry can be an audio file path instead of a recipe (loaded once, then played)',
          f['a'] and f['b'] and f['urls'] == ['audio/test.ogg', 'audio/t2.ogg'] and f['started'] == 1 and abs(f['c'] - 0.3) < 1e-9 and not errors, f)
    await page.context.close()


async def test_sound_hooks(browser):
    page, errors = await open_game(browser, FAKE_AUDIO + "window.__played=[];")
    await page.evaluate("const p0=play;play=n=>{__played.push(n);return p0(n)};")
    await page.wait_for_function("__played.includes('hit')&&__played.includes('kill')", timeout=15000)
    await page.evaluate("__played.length=0;update=()=>{};S.gold=1e9")
    await page.wait_for_timeout(700)
    await page.click('#home [data-a=train][data-k=str]')
    await page.evaluate("S.mastery.greatsword.lvl=5;S.equip.weapon=makeItem('greatsword',0,0);dirty();")
    await open_mastery(page)
    await page.click('.mcard [data-a=pick]')
    await page.evaluate("addXp(xpNeed(S.level)*3);const e={x:50,y:50,r:9,hp:1e9,max:1e9,boss:false,role:'grunt'};hit(e,5);const h1=[e.flash,e.flashCrit];hit(e,5,{crit:true});__fl=[h1,[e.flash,e.flashCrit]]")
    got = await page.evaluate("__played")
    fl = await page.evaluate("[__fl,HIT_FLASH]")
    check('sound: fighting plays hit and kill; tabs tap; training buys and mutation picks play their own sound (not tap); level up once',
          got.count('tap') == 2 and got.count('buy') == 1 and got.count('mutation') == 1 and got.count('levelUp') == 1, got)
    check('hit flash: enemies flash white briefly when hit, longer and fully white on crits',
          fl[0][0] == [fl[1]['hit'], False] and fl[0][1] == [fl[1]['crit'], True] and fl[1]['crit'] > fl[1]['hit'] and not errors, (fl, errors))
    await page.context.close()


async def test_sound_missing(browser):
    page, errors = await open_game(browser, "delete window.AudioContext;delete window.webkitAudioContext;")
    await page.mouse.click(5, 5)
    await page.wait_for_function('R.threat>0||S.best>=0', timeout=15000)
    r = await page.evaluate("[play('hit'),play('levelUp'),AC]")
    check('sound: without Web Audio the game runs silently with no errors', r == [False, False, None] and not errors, (r, errors))
    await page.context.close()


async def test_volume_setting(browser):
    page, errors = await open_game(browser, FAKE_AUDIO + "window.__played=[];", web=True)
    await page.evaluate("const p0=play;play=n=>{__played.push(n);return p0(n)};update=()=>{};")
    await page.click('[data-a=settings]')
    start = await page.evaluate("({v:document.getElementById('volume').value,t:document.getElementById('volv').textContent,s:S.volume})")
    await page.fill('#volume', '30')
    await page.dispatch_event('#volume', 'change')
    mid = await page.evaluate("({s:S.volume,t:document.getElementById('volv').textContent,prev:__played.includes('clear')})")
    await page.click('#soundsw')
    off = await page.evaluate("({d:document.getElementById('volume').disabled,dim:document.getElementById('volrow').classList.contains('off')})")
    await page.click('#soundsw')
    await reload(page)
    await page.click('[data-a=settings]')
    kept = await page.evaluate("({s:S.volume,v:document.getElementById('volume').value,t:document.getElementById('volv').textContent})")
    check('volume: starts at 60%, the slider sets it with a preview sound, is greyed out while Sound is off, and is saved',
          start == {'v': '60', 't': '60%', 's': 0.6} and mid == {'s': 0.3, 't': '30%', 'prev': True} and off == {'d': True, 'dim': True}
          and kept == {'s': 0.3, 'v': '30', 't': '30%'} and not errors, dict(start=start, mid=mid, off=off, kept=kept, errors=errors))
    await page.context.close()


async def test_v10_migrates_to_v11(browser):
    save = save_v5(15, 7, now(), gold=50)
    save.update({'v': 10, 'seenNotes': '0.4.91', 'bagRows': 1, 'sound': False})
    page, errors = await open_game(browser, seed(save))
    st = await page.evaluate("({v:S.v,sound:S.sound,volume:S.volume,rows:S.bagRows,best:S.best})")
    check('v10 save migrates to v11: sound on at 60%, nothing else changed',
          st == {'v': SAVE_V, 'sound': True, 'volume': 0.6, 'rows': 1, 'best': 15} and not errors, (st, errors))
    await page.context.close()


async def test_data_reference(browser):
    # docs/DATA.md is generated from config.js: it must match what tools/data_reference.py writes now
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
    import data_reference
    fresh = await data_reference.build(browser)
    on_disk = data_reference.OUT.read_text(encoding='utf-8') if data_reference.OUT.exists() else ''
    diff = next((f'line {n + 1}: {a!r} vs {b!r}' for n, (a, b) in
                 enumerate(zip(on_disk.splitlines() + [''] * 999, fresh.splitlines() + [''] * 999)) if a != b), '')
    check('data reference: docs/DATA.md matches config.js (run python tools/data_reference.py)', not diff, diff)


async def test_benchmarks_doc(browser):
    # docs/benchmarks.md is generated from BENCH and the balance targets in config.js; the pace target covers the whole game
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
    import data_reference
    fresh = await data_reference.build_bench(browser)
    on_disk = data_reference.BENCH_OUT.read_text(encoding='utf-8') if data_reference.BENCH_OUT.exists() else ''
    diff = next((f'line {n + 1}: {a!r} vs {b!r}' for n, (a, b) in
                 enumerate(zip(on_disk.splitlines() + [''] * 999, fresh.splitlines() + [''] * 999)) if a != b), '')
    check('benchmarks: docs/benchmarks.md matches config.js (run python tools/data_reference.py)', not diff, diff)
    page = await browser.new_page()
    await page.add_init_script('window.requestAnimationFrame=()=>0;')
    await page.goto(GAME)
    b = await page.evaluate("({b:BENCH,last:STAGES_PER_CHAPTER*CHAPTERS_PER_WORLD*WORLDS.length-1})")
    await page.context.close()
    bench = b['b']
    ok = (bench['pace'] and all(p['player'] in bench['players'] and p['days'][0] < p['days'][1] for p in bench['pace'])
          and any(p['idx'] == b['last'] for p in bench['pace']) and bench['bossFirstTry'][0] < bench['bossFirstTry'][1])
    ok = ok and len(bench['pace']) == len(bench['players']) * len(bench['worldDays']) and next(p['days'] for p in bench['pace'] if p['player'] == 'engaged' and p['idx'] == b['last'])[0] >= 14 \
        and next(p['days'] for p in bench['pace'] if p['player'] == 'engaged' and p['idx'] == b['last'])[1] <= 28
    check('benchmarks: a pace target per player and world, each with a known player and a range; the engaged player\'s Solar System inside 14-28 days', ok, bench['pace'])


# Colours and tokens set by the holo spec (v0.4.97)
HOLO = {'bg': '#05080f', 'panel': 'rgba(7,14,26,.86)', 'panel-solid': '#070e1a', 'ink': '#e6f6ff', 'dim': '#8fb3c7', 'accent': '#6fe6ff',
        'line': 'rgba(111,230,255,.35)', 'gold': '#ffd257', 'ok': '#5be37a', 'sky': '#4da3ff', 'blood': '#ff4d5e', 'cut': '8px',
        'edge': 'linear-gradient(180deg,rgba(111,230,255,.55),rgba(111,230,255,.18))', 'gold-fill': 'linear-gradient(180deg,#ffe08a,#f2b93b)',
        'scan': 'repeating-linear-gradient(0deg,rgba(111,230,255,.035) 0 1px,transparent 1px 3px)'}


async def test_reskin(browser):
    # Holo UI: Rajdhani + Barlow Condensed, colour tokens on :root only, line icons in the chrome, cut-corner panels, reward edges
    root = Path(__file__).resolve().parent.parent
    files = {str(x.relative_to(root)): x.read_text(encoding='utf-8') for x in [root / 'index.html', root / 'css/style.css', *sorted((root / 'js').glob('*.js'))]}
    css = re.sub(r'/\*.*?\*/', '', (root / 'css/style.css').read_text(encoding='utf-8'), flags=re.S)
    old = [n for n, x in files.items() if re.search(r'Lilita|Nunito|Cinzel|\bInter\b', x)]
    html = files['index.html']
    tokens = dict(re.findall(r'--([\w-]+):([^;}]+)', re.search(r':root\{(.*?)\}', css, flags=re.S).group(1)))
    check('holo: Rajdhani and Barlow Condensed are loaded and lead the font tokens; no Lilita One, Nunito, Cinzel or Inter left',
          not old and css.count('@font-face') == 5 and 'googleapis' not in html
          and tokens['f-title'].startswith("'Rajdhani'") and tokens['f-body'].startswith("'Barlow Condensed'"), (old, tokens['f-title'], tokens['f-body']))
    flat = lambda v: re.sub(r'\s+', '', v)
    wrong = {k: tokens.get(k) for k, v in HOLO.items() if flat(tokens.get(k, '')) != flat(v)}
    outside = re.sub(r':root\{.*?\}', '', css, count=1, flags=re.S)
    stray = sorted(set(c for c in re.findall(r'#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(', outside) if c.lower() not in ('#fff', '#000')))
    check('holo: :root has the holo colours; no colour outside :root except #fff / #000', not wrong and not stray, (wrong, stray))
    gone = [x for x in ('--frame', '--stud', '--reward-top', '--reward-bot', '.reward', '.stud', '-webkit-text-stroke')
            if any(re.search(re.escape(x) + r'(?![\w-])', f) for f in files.values())]
    small = [x for x in re.findall(r'font(?:-size)?:[^;}]*?([\d.]+)px', css) if float(x) < 12]
    glow = [x for x in re.findall(r'box-shadow:([^;}]+)', css) if re.match(r'(?!inset)\s*0 0 [1-9]', x)]
    check('holo: the carved gold frame and text outlines are gone, no text under 12px, no box-shadow glows', not gone and not small and not glow, (gone, small, glow))
    js = files[str(Path('js/render.js'))]
    check('holo: damage numbers are Rajdhani 700 at 11px, big ones 15px, bleed ticks smaller (BLEED_TICK.px); the ELITE tag is Barlow Condensed',
          "px=(f.big?15:f.small?BLEED_TICK.px:11)*V.k,font=`700 ${px}px 'Rajdhani'" in js and "'Barlow Condensed',sans-serif`" in js.split('function eliteTag')[1][:500]
          and 0 < float(re.search(r'BLEED_TICK=\{[^}]*px:([\d.]+)', read('js/config.js')).group(1)) < 11)

    page, errors = await open_game(browser)
    await page.click('[data-tab=gear]')
    await page.wait_for_timeout(300)
    f = await page.evaluate("""(()=>{const F=s=>getComputedStyle(document.querySelector(s)).fontFamily.split(',')[0].replace(/"/g,'');
      return {title:F('#sheettitle'),lvl:F('#lvl'),btn:F('.btn'),body:F('body'),live:['#gold','#hptxt','#bosshp','#bosstime','#sttxt'].map(s=>[F(s),getComputedStyle(document.querySelector(s)).fontVariantNumeric].join())}})()""")
    check('holo: Rajdhani for titles and buttons, Barlow Condensed for text and for numbers that change live (its digits are equally wide)',
          f['title'] == f['lvl'] == f['btn'] == 'Rajdhani' and f['body'] == 'Barlow Condensed' and set(f['live']) == {'Barlow Condensed,tabular-nums'}, f)
    icons = await page.evaluate("""[...document.querySelectorAll('#app svg,#settings svg')].filter(s=>!s.closest('.tile,.mnode,.mct'))
      .map(s=>[s.getAttribute('stroke'),s.getAttribute('fill'),s.getAttribute('stroke-width'),s.getAttribute('stroke-linecap'),s.getAttribute('width'),!!s.closest('.tab'),
        s.innerHTML.includes('fill=')||/[◀▶✕]/.test(s.parentNode.textContent)].join())""")
    odd = [i for i in icons if not re.fullmatch(r'currentColor,none,1\.6,square,(20,true|18,false|14,false),false', i)]
    check('holo: chrome icons are thin lines in the text colour, 20px in tabs', len(icons) >= 18 and not odd, (len(icons), odd))
    cut = await page.evaluate("""(()=>{const C=(e,p)=>getComputedStyle(e,p).clipPath,list=[...document.querySelectorAll('.pill,.stage,.sheetbox,.btn,.slot,.chip>span,.tile,.xbtn')];
      return {n:list.length,whole:list.every(e=>C(e)==='none'),layers:list.every(e=>C(e,'::before').startsWith('polygon')&&C(e,'::after').startsWith('polygon')),
        frame:C(document.getElementById('frame')).startsWith('polygon')}})()""")
    check('holo: panels have cut corners on their background layers only, so badges and glows are not cut off; the arena itself is cut',
          cut['n'] > 15 and cut['whole'] and cut['layers'] and cut['frame'], cut)
    LOOK = """(()=>{const w=document.querySelector('#modal .mwrap'),c=getComputedStyle(w);return {prize:w.classList.contains('prize'),rr:c.getPropertyValue('--rr').trim(),
      glow:c.filter.includes('drop-shadow'),sweep:getComputedStyle(w,'::after').animationName}})()"""
    cards = {}
    await page.evaluate("S.lastSave=Date.now();applyOffline(3600)")
    cards['offline'] = await page.evaluate(LOOK)
    await page.evaluate("toast(' found!',true,'Epic Shield',RAR[3].t)")
    found = await page.evaluate("document.querySelector('#ltoasts .toast').classList.contains('prize')")
    await page.evaluate("toast('Hello')")
    plain = await page.evaluate("!document.querySelector('#toasts .toast:last-child').classList.contains('prize')")
    check('holo: the offline summary glows in gold with a scan sweep; found toasts glow, others stay plain',
          cards['offline'] == {'prize': True, 'rr': '#ffd257', 'glow': True, 'sweep': 'sweep'} and found and plain and not errors, (cards, found, plain, errors))
    await page.context.close()


async def test_layout_without_fonts(browser):
    # If the font files don't load, the fallback fonts must keep the one-screen layout intact
    bad = {}
    for w, h in ((360, 640), (390, 844)):
        ctx = await browser.new_context(viewport={'width': w, 'height': h})
        await ctx.route('**/*.woff2', lambda r: r.abort())
        page = await ctx.new_page()
        await page.goto(GAME)
        await booted(page)
        for step in ('main', 'gear', 'mastery'):
            if step != 'main':
                await (open_mastery(page) if step == 'mastery' else page.click(f'[data-tab={step}]'))
                await page.wait_for_timeout(350)
            r = await page.evaluate("""(()=>{const s=document.scrollingElement;return {sh:s.scrollHeight<=innerHeight,sw:s.scrollWidth<=innerWidth,
              frame:document.getElementById('frame').getBoundingClientRect().height,font:document.fonts.check('700 15px Rajdhani')}})()""")
            if not (r['sh'] and r['sw'] and r['frame'] >= 150 and not r['font']):
                bad[f'{w}x{h} {step}'] = r
        await ctx.close()
    check('layout: one screen with no sideways scroll at 360x640 and 390x844 when the fonts don\'t load', not bad, bad)


async def test_sprite_files(browser):
    # Reskin 2: every sprite in js/sprites.js exists, has the size the game expects, and loads
    root = Path(__file__).resolve().parent.parent
    page, errors = await open_game(browser)
    S = await page.evaluate('SPRITES')
    want = {d['file']: [d['cell'][0] * max(a['frames'] for a in d['anims'].values()), d['cell'][1] * len(d['anims'])] for d in S['hero'].values()}
    want.update({d['file']: d['size'] for d in S['icons'].values()})
    for d in [*S['enemies'].values(), *S['bosses'].values()]:
        want.update({f: d['size'] for f in d['files'].values()})
    want.update({d['file']: [d['cell'][0] * d['frames'], d['cell'][1]] for d in S['fx'].values()})  # skill effects (v0.5.17)
    bad = {}
    for f, size in want.items():
        path = root / 'assets/sprites' / f
        head = path.read_bytes()[:24] if path.exists() else b''
        got = [int.from_bytes(head[16:20], 'big'), int.from_bytes(head[20:24], 'big')] if head[:8] == b'\x89PNG\r\n\x1a\n' else None
        if got != size:
            bad[f] = (got, size)
    check(f'sprites: all {len(want)} images exist with the size in sprites.js', len(want) == 42 and not bad, bad)
    anims = [n for n, d in S['hero'].items() if not (0 <= d['attack_hit_frame'] < d['anims']['attack']['frames']
             and set(d['timing_ms']) == set(d['anims']) and all(v > 0 for v in d['timing_ms'].values()))]
    check("sprites: Leo's attack hit frame is inside the attack, all timings positive", not anims, anims)
    await page.wait_for_function('SPRITE_FILES.every(f=>SPR[f].white||SPR[f].bad)')
    r = await page.evaluate("({n:SPRITE_FILES.length,bad:SPRITE_FILES.filter(f=>SPR[f].bad)})")
    check('sprites: the game loads them all, each with a white hit-flash copy', r == {'n': 42, 'bad': []} and not errors, (r, errors))
    await page.context.close()


async def test_sprite_choice(browser):
    page, errors = await open_game(browser)
    bad = await page.evaluate("""Object.keys(ENEMY_ROLES).flatMap(r=>(ENEMY_SPRITES[r]||['MISSING']).map(s=>[r,s])).filter(([r,s])=>!SPRITES.enemies[s]||['normal','glow','void'].some(p=>!SPRITES.enemies[s].files[p]))
      .concat(BOSS_SPRITES.filter(s=>!SPRITES.bosses[s]))""")
    two = await page.evaluate("Object.values(ENEMY_SPRITES).concat([BOSS_SPRITES]).every(l=>l.length===2)")
    check('sprites: every enemy role and boss maps to sprites with all 3 palettes', not bad and two, bad)
    r = await page.evaluate("""({pal:[1,10,11,25,26,40].map(paletteFor),boss:[1,5,6,10,11,12].map(bossSlug),grunt:[2,7,11,12].map(c=>enemySlug('grunt',c)),
      sheet:['greatsword','blunt'].map(heroSheet)})""")
    check('sprites: palette by world (normal, glow from chapter 11, void from 26), Earth aliens on Earth and Mars aliens on Mars, then in turn; sheet by weapon',
          r == {'pal': ['normal', 'normal', 'glow', 'glow', 'void', 'void'], 'boss': ['overseer', 'overseer', 'olympus_wyrm', 'olympus_wyrm', 'overseer', 'olympus_wyrm'],
                'grunt': ['zapper', 'crag_crab', 'zapper', 'crag_crab'], 'sheet': ['leo_greatsword', 'leo_hammer']} and not errors, (r, errors))
    await page.context.close()


async def test_sprite_drawing(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("""()=>{const bad=[];for(const dpr of [1,1.5,2,2.625,3])for(const flip of [false,true])for(const [x,y] of [[10.37,99.81],[120.5,0.2],[-3.3,379.99]]){
       const q=spriteRect(x,y,48,50,28,49,flip,{k:1.55*dpr,ox:3.7,oy:11.2,s:artScale(dpr)});
       if(!Object.values(q).every(Number.isInteger)||q.w!==48*artScale(dpr)||q.h!==50*artScale(dpr))bad.push([dpr,flip,q]);}
      const V={k:2,ox:0,oy:0,s:2},a=spriteRect(50,60,48,50,28,49,false,V),b=spriteRect(50,60,48,50,28,49,true,V);
      return {bad,left:100-a.x,right:b.x+b.w-100,feet:a.y+49*2};}""")
    check('sprites: drawn on whole pixels at every screen density; mirrored around the feet; feet on the spot',
          r == {'bad': [], 'left': 56, 'right': 56, 'feet': 120}, r)
    r = await page.evaluate("""()=>{const d=SPRITES.hero.leo_greatsword,h=o=>({swing:0,hitT:0,moving:false,...o}),f=(o,w=0,now=0)=>heroFrame(d,h(o),w,now).join(' ');
      const sw=[];for(let s=SWING_S;s>0;s-=.015){const v=f({swing:s});if(v!==sw[sw.length-1])sw.push(v);}
      return {wind:f({},.03),early:f({},.2),hit:f({swing:SWING_S}),sw,hurt:f({hitT:HERO_HIT_S}),hurtAtk:f({hitT:HERO_HIT_S,swing:SWING_S}),walk:f({moving:true},0,330),idle:f({},0,510)};}""")
    check('Leo: wind-up just before the hit, hit frame on the hit; attack beats flinch beats walk beats idle',
          r == {'wind': 'attack 0', 'early': 'idle 0', 'hit': 'attack 1', 'sw': ['attack 1', 'attack 2', 'attack 3', 'idle 0'], 'hurt': 'hit 0',
                'hurtAtk': 'attack 1', 'walk': 'walk 2', 'idle': 'idle 1'}, r)
    r = await page.evaluate("""()=>{const run=update;update=()=>{};resetStage();R.hero.immune=0;R.dying=[];const st0=stats;stats=e=>({...st0(e),block:0,hp:1e9});R.hero.hp=1e9;
      spawnEnemy(false,60,60,'grunt');const e=R.enemies[0];
      R.hero.hitCd=0;damageHero(e);const first=R.hero.hitT;R.hero.hitT=0;damageHero(e);const second=R.hero.hitT;
      hit(e,1e12);const died=R.dying.length;resetStage();const kept=R.dying.length;run(.05);const mid=R.dying.length;run(.05);run(.06);return {first:first>0,second,died,kept,mid,end:R.dying.length};}""")
    check('Leo flinches at most twice a second; a killed enemy fades out over 150 ms, even through a stage reset',
          r == {'first': True, 'second': 0, 'died': 1, 'kept': 1, 'mid': 1, 'end': 0} and not errors, (r, errors))
    await page.context.close()


async def test_sprite_missing(browser):
    # A sprite that fails to load must not stop the game: that thing is drawn as a circle, icons fall back to the drawn ones
    ctx = await browser.new_context(viewport={'width': 400, 'height': 900})
    await ctx.route(re.compile(r'\.png$'), lambda r: r.abort())
    page = await ctx.new_page()
    errors, warns = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda m: warns.append(m.text) if m.type == 'warning' else None)
    await page.goto(GAME)
    await booted(page)
    await page.wait_for_function('SPRITE_FILES.every(f=>SPR[f].bad)')
    await page.evaluate("for(let k=0;k<60;k++)update(.05);S.chapter=1;S.stage=10;resetStage();update(.05);hit(R.enemies[0],1);")
    await page.wait_for_timeout(200)
    await page.click('[data-tab=gear]')
    await page.wait_for_timeout(400)
    r = await page.evaluate("({svg:!!document.querySelector('#panel .tile svg'),img:!!document.querySelector('#panel .tile img')})")
    check('sprites: with every image blocked the game still runs, warns once per file, and item icons fall back',
          not errors and len(warns) == 42 and len(set(warns)) == 42 and r == {'svg': True, 'img': False}, (errors, len(warns), r))
    await ctx.close()


async def test_pixel_icons(browser):
    page, errors = await gear_page(browser)
    await page.evaluate("for(const k of ['armour','helmet','boots','ring'])S.inv.push(makeItem(k,5,1));dirty();")
    await page.wait_for_timeout(150)
    r = await page.evaluate("""[...document.querySelectorAll('#panel .tile[data-id] img')].map(i=>[i.getAttribute('src').split('icon_')[1],i.width,i.height,getComputedStyle(i).imageRendering,
      findItem(i.closest('.tile').dataset.id).kind])""")
    name = {'greatsword': 'greatsword.png', 'blunt': 'hammer.png', 'shield': 'shield.png', 'armour': 'armour.png', 'helmet': 'helmet.png', 'boots': 'boots.png', 'ring': 'ring.png'}
    ok = len(r) >= 13 and {x[4] for x in r} == set(name) and all(x[0] == name[x[4]] and x[1] == x[2] == 32 and x[3] == 'pixelated' for x in r)
    await card(page, 'E1')
    big = await page.evaluate("(()=>{const i=document.querySelector('#gsbox .ccard.nw .tile img'),a=i.getBoundingClientRect(),b=i.parentNode.getBoundingClientRect();return [a.width,a.height,a.left>=b.left&&a.right<=b.right]})()")
    check('icons: pixel icons for all 7 kinds at 32px in tiles and 48px in Compare, inside their frames', ok and big == [48, 48, True] and not errors, (r, big, errors))
    await page.context.close()


def png_pixels(path):
    """Colours of a PNG's opaque pixels, decoded with the standard library (8-bit RGB, RGBA or palette)."""
    data, pos, idat, plte, trns = path.read_bytes(), 8, b'', b'', b''
    while pos < len(data):
        n, kind = int.from_bytes(data[pos:pos + 4], 'big'), data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + n]
        if kind == b'IHDR':
            w, h, depth, ctype = int.from_bytes(body[:4], 'big'), int.from_bytes(body[4:8], 'big'), body[8], body[9]
        elif kind == b'PLTE':
            plte = body
        elif kind == b'tRNS':
            trns = body
        elif kind == b'IDAT':
            idat += body
        pos += 12 + n
    assert depth == 8 and ctype in (2, 3, 6), (path, depth, ctype)
    bpp = {2: 3, 3: 1, 6: 4}[ctype]
    raw, prev, out = zlib.decompress(idat), bytearray(w * bpp), []
    for y in range(h):
        mode, row = raw[y * (w * bpp + 1)], bytearray(raw[y * (w * bpp + 1) + 1:(y + 1) * (w * bpp + 1)])
        for i in range(len(row)):
            a, b, c = row[i - bpp] if i >= bpp else 0, prev[i], prev[i - bpp] if i >= bpp else 0
            pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
            row[i] = (row[i] + (0, a, b, (a + b) // 2, a if pa <= pb and pa <= pc else b if pb <= pc else c)[mode]) & 255
        prev = row
        for x in range(w):
            p = row[x * bpp:x * bpp + bpp]
            if ctype == 3:
                alpha, p = trns[p[0]] if p[0] < len(trns) else 255, plte[p[0] * 3:p[0] * 3 + 3]
            else:
                alpha = p[3] if ctype == 6 else 255
            if alpha == 255:
                out.append(tuple(p[:3]))
    return out


def png_lightness(path):
    """Average HSL lightness (0-100) of a PNG's opaque pixels."""
    px = png_pixels(path)
    return sum((max(p) + min(p)) / 510 * 100 for p in px) / len(px)


async def test_mars_contrast(browser):
    # Mars enemies must stand out: the ground is at least 15% darker than the two that are close to its colour
    root = Path(__file__).resolve().parent.parent
    page, errors = await open_game(browser)
    ground = await page.evaluate("""(()=>{const k=document.createElement('canvas');k.width=372;k.height=600;const g=k.getContext('2d');paintArena(g,372,600,64,6);
      const d=g.getImageData(0,72,372,528).data;let s=0,n=0;for(let i=0;i<d.length;i+=4){n++;s+=(Math.max(d[i],d[i+1],d[i+2])+Math.min(d[i],d[i+1],d[i+2]))/510*100;}return s/n})()""")
    light = {n: png_lightness(root / f'assets/sprites/{n}.png') for n in ('dune_skitter_normal', 'crag_crab_normal')}
    check('arenas: the Mars ground is at least 15% darker than the Dune Skitter and the Crag Crab',
          all(ground <= v * .85 for v in light.values()) and not errors, (ground, light, errors))
    await page.context.close()


async def test_arenas(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("""()=>{const ten=c=>{const f=arenaRng(c);return Array.from({length:10},f);},same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
      const pic=c=>{const k=document.createElement('canvas');k.width=372;k.height=600;paintArena(k.getContext('2d'),372,600,64,c);return k.toDataURL();};
      const P=[1,2,3,4].map(pic);return {rng:same(ten(3),ten(3)),range:ten(3).every(v=>v>=0&&v<1),diff:!same(ten(3),ten(4)),pic:P[0]===pic(1)&&P[1]===pic(2),uniq:new Set(P).size,
       kind:[1,6,11,12,26].map(c=>worldOf(c).scene),day:pic(11)!==pic(26)&&pic(11)!==pic(13)};}""")
    check('arenas: the same chapter always gives the same picture; chapters without a scene use the Earth and Mars ones in turn, recoloured',
          r == {'rng': True, 'range': True, 'diff': True, 'pic': True, 'uniq': 4, 'kind': ['earth_city', 'mars_dunes', 'earth_city', 'mars_dunes', 'mars_dunes'], 'day': True}, r)
    cover = {}
    for w, h in ((360, 640), (390, 844), (1280, 800)):
        await page.set_viewport_size({'width': w, 'height': h})
        await page.wait_for_timeout(250)
        cover[w] = await page.evaluate("(()=>{const a=arenaImage();return a.width*VIEW.s>=cv.width&&a.height*VIEW.s>=cv.height&&Number.isInteger(VIEW.s)&&Math.abs(cv.width-cv.clientWidth*devicePixelRatio)<=2})()")
    check('arenas: the background fills the arena box at phone and desktop sizes', all(cover.values()) and not errors, (cover, errors))
    dens = {}
    for dpr, s in ((1, 1), (1.5, 2), (2, 2), (3, 2)):  # the canvas stops at DPR_MAX (2): a 3x phone draws at 2x
        ctx = await browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=dpr)
        pg = await ctx.new_page()
        await pg.goto(GAME)
        await booted(pg)
        await pg.wait_for_timeout(200)
        v = await pg.evaluate("({s:VIEW.s,off:Math.abs(cv.width-cv.clientWidth*Math.min(devicePixelRatio,DPR_MAX))})")
        dens[dpr] = v['s'] == s and v['off'] <= 2
        await ctx.close()
    check('arenas: sharp on every screen (canvas at full density up to 2x, 2x on a 3x phone; whole pixels per art pixel)', all(dens.values()), dens)
    await page.context.close()


# A page whose game loop never runs, so a test drives the fight and the effects itself; seedRnd(n) makes every roll repeatable
STILL = """window.requestAnimationFrame=()=>0;window.seedRnd=s=>{Math.random=()=>{s=(s+0x6D2B79F5)>>>0;let t=Math.imul(s^s>>>15,1|s);t=(t+Math.imul(t^t>>>7,61|t))^t;return((t^t>>>14)>>>0)/4294967296}};"""
CLEAN = "R.fx=[];R.dying=[];R.enemies=[];R.trauma=R.stopT=R.debt=0;for(const p of POOL)p.life=0;"


async def test_feel_same_fight(browser):
    # Effects never change the fight: 60 s at a fixed seed (farming, then a boss) end the same with effects on and off
    ends, fired, errs = [], [], []
    for fx in ('true', 'false'):
        page, errors = await open_game(browser, STILL)
        r = await page.evaluate("""fx=>{seedRnd(7);S=newState();S.fx=fx;S.training.str=S.training.vit=8;S.training.prec=20;S.best=8;setIdx(8);Object.assign(R.hero,{atkCd:0,swing:0,hitT:0,hitCd:0});
          let dmg=0,frozen=0,held=0,parts=0;const oh=hit,ok=kill;let kills=0;hit=(e,d,o)=>{dmg+=d;oh(e,d,o)};kill=(e,o)=>{kills++;ok(e,o)};
          for(let k=0;k<1200;k++){if(k===300){S.autoPush=true;setIdx(9);}if(k>=300)for(const e of R.enemies)if(e.boss)e.hp=Math.min(e.hp,40);
            R.live=true;update(.05);R.live=false;R.realT+=.05;if(R.stopT){frozen++;R.stopT=0;}if(R.hold)held++;parts=Math.max(parts,POOL.filter(p=>p.life>0).length);R.intro=null;}
          update(.05);return {end:[kills,dmg,S.gold,S.xp,S.level,S.best,stageIdx(),R.hero.hp,R.hero.x,S.inv.map(i=>i.main)],frozen,held,parts};}""", fx == 'true')
        ends.append(r['end'])
        fired.append((r['frozen'], r['held'], r['parts']))
        errs += errors
        await page.context.close()
    on, off = fired
    check('game feel: 60 s of fighting at a fixed seed ends exactly the same with effects on and off',
          ends[0] == ends[1] and ends[0][0] > 20 and on[0] > 5 and on[1] >= 1 and on[2] > 20 and off[0] == off[1] == 0 and not errs, (ends, fired, errs))


async def test_feel_freeze(browser):
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("()=>{" + CLEAN + """S.best=99;const o={};R.realT=10;
      o.dead=freeze('crit');R.live=true;
      o.first=freeze('crit');o.shorter=freeze('kill');o.longer=freeze('brute');o.len=R.stopT;
      R.stopT=0;R.realT+=.1;o.gap=freeze('heavy');R.realT+=.03;o.after=freeze('crit');
      R.stopT=0;R.realT+=.05;o.boss=freeze('bossKill');
      R.stopT=0;R.realT+=5;spawnEnemy(false,120,200,'grunt');for(let k=0;k<12;k++)feelKill(R.enemies[0]);R.stopT=0;R.realT+=.5;o.twelve=freeze('crit');
      R.stopT=0;R.realT+=.2;feelKill(R.enemies[0]);o.fast=freeze('crit');R.realT+=1.1;R.stopT=0;o.slow=freeze('crit');
      R.stopT=0;R.realT+=1;panelOpen=true;o.menu=freeze('crit');panelOpen=false;
      S.fx=false;R.trauma=0;o.off=freeze('crit');shake('bossKill');o.offShake=R.trauma;S.fx=true;o.on=freeze('crit');return o;}""")
    check('freezes: only from the game loop; a longer one replaces a shorter one; 0.12 s apart (a boss kill always); none over 12 kills a second, behind a menu or with effects off',
          r == {'dead': False, 'first': True, 'shorter': False, 'longer': True, 'len': .05, 'gap': False, 'after': True, 'boss': True, 'twelve': True, 'fast': False,
                'slow': True, 'menu': False, 'off': False, 'offShake': 0, 'on': True} and not errors, (r, errors))
    r = await page.evaluate("()=>{" + CLEAN + """setIdx(9);R.bossSpawned=true;R.bossT=40;let sim=0;const u=update;update=dt=>{sim+=dt;};
      R.stopT=.3;R.stopSpd=.25;const f0=R.fxT;fxText(100,100,'9','#fff');const y0=R.fx[0].y;advance(.2);const o={frozen:sim,bossT:R.bossT,left:R.stopT,fx:R.fxT-f0,moved:y0-R.fx[0].y>0};
      advance(.1);o.still=sim;for(let k=0;k<400;k++)advance(.01);o.sim=sim;update=u;return o;}""")
    check('freezes: the fight and the boss timer stand still, effects run at a quarter speed, and the lost time is made up afterwards',
          r['frozen'] == 0 and r['still'] < 1e-6 and r['bossT'] == 40 and abs(r['left'] - .1) < 1e-9 and abs(r['fx'] - .05) < 1e-9 and r['moved'] and abs(r['sim'] - 4.3) < 1e-6 and not errors, (r, errors))
    # A boss kill: the next stage waits for the freeze, but the clear counts at once and leaving the stage keeps it
    r = await page.evaluate("()=>{" + CLEAN + """S.autoPush=true;S.best=18;setIdx(19);const fight=()=>{advance(.05);R.intro=null;for(const e of R.enemies){if(e.boss){e.hp=1;e.x=R.hero.x;e.y=R.hero.y+20;}}for(let k=0;k<200&&!R.hold;k++)advance(.01);};
      fight();const o={hold:R.hold,stage:stageIdx(),best:S.best};advance(.6);o.next=stageIdx();o.held=R.hold;
      S.best=18;setIdx(19);R.stopT=0;fight();o.again=R.hold;setIdx(18);advance(.7);o.left=[stageIdx(),S.best,R.hold];return o;}""")
    check('freezes: a boss kill is seen in its own arena, then the next stage starts; the clear is safe straight away',
          r == {'hold': True, 'stage': 19, 'best': 19, 'next': 20, 'held': False, 'again': True, 'left': [18, 19, False]} and not errors, (r, errors))
    await page.context.close()


async def test_feel_shake(browser):
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("()=>{" + CLEAN + """let max=0,whole=true,moved=0;for(let k=0;k<2000;k++){R.trauma=k%2?1:fxRnd();R.fxT+=.0137;for(const v of shakeOffset()){max=Math.max(max,Math.abs(v));whole=whole&&Number.isInteger(v);if(v)moved++;}}
      R.live=true;R.trauma=0;for(let k=0;k<9;k++)shake('bossKill');const cap=R.trauma;for(let k=0;k<50;k++)stepFx(.01);const end=R.trauma,rest=shakeOffset().map(Math.abs);
      R.trauma=1;R.fxT=.01;const o0=[VIEW.ox,VIEW.oy];draw();const kept=VIEW.ox===o0[0]&&VIEW.oy===o0[1];
      R.trauma=0;const one={};for(const k of ['crit','brute','heavy','bossHit','epic','land','bossKill']){R.trauma=0;shake(k);let m=0;for(let j=0;j<300;j++){R.fxT+=.0137;m=Math.max(m,...shakeOffset().map(Math.abs));}one[k]=m;}
      return {max,whole,moved:moved>500,cap,end,rest,kept,one};}""")
    check('shake: whole art pixels, 4 at most; gone within 0.5 s; every event can be seen (at least 1 px)',
          r['max'] <= 4 and r['whole'] and r['moved'] and r['cap'] == 1 and r['end'] == 0 and r['rest'] == [0, 0] and r['kept']
          and r['one'] == {'crit': 1, 'brute': 1, 'heavy': 1, 'bossHit': 1, 'epic': 1, 'land': 2, 'bossKill': 3} and not errors, (r, errors))
    await page.context.close()


async def test_feel_particles(browser):
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("()=>{" + CLEAN + """const first=POOL[0];for(let k=0;k<10000;k++)particle(1,1,0,1,9,1,2,'#ffffff','');
      const o={n:POOL.length,same:POOL[0]===first,live:POOL.filter(p=>p.life>0).length,newest:Math.min(...POOL.map(p=>p.born))===bornN-95};
      const live=f=>{for(const p of POOL)p.life=0;f();return POOL.filter(p=>p.life>0).length;},E=role=>{R.enemies=[];spawnEnemy(role==='boss',160,200,role==='boss'?'grunt':role);const e=R.enemies[0];e.hp=e.max=1e9;return e;};
      const g=E('grunt');R.live=true;o.hit=live(()=>hit(g,5));o.crit=live(()=>hit(g,5,{crit:true}));o.star=star.on;o.bleed=live(()=>hit(g,5,{quiet:true}));o.block=live(feelBlock);
      for(const k of ['swarmer','grunt','rusher','brute','boss']){const e=E(k);R.fx=[];R.flash=0;o[k]=[live(()=>feelKill(e)),R.fx.filter(f=>f.k==='r').length];}o.flash=R.flash;
      S.fx=false;R.flash=0;const b=E('boss');o.calm=[live(()=>hit(g,5)),live(()=>feelKill(b)),R.flash];S.fx=true;
      R.live=false;o.bot=live(()=>hit(g,5));return o;}""")
    check('particles: a fixed pool of 96, oldest reused; sparks per hit, crit and block; shards and rings per kill; a third with effects off; none for the bot',
          r == {'n': 96, 'same': True, 'live': 96, 'newest': True, 'hit': 4, 'crit': 8, 'star': True, 'bleed': 0, 'block': 5, 'swarmer': [6, 1], 'grunt': [10, 1],
                'rusher': [10, 1], 'brute': [16, 1], 'boss': [40, 3], 'flash': .1, 'calm': [1, 13, 0], 'bot': 0} and not errors, (r, errors))
    root, burst = Path(__file__).resolve().parent.parent / 'assets/sprites', {}
    data = await page.evaluate("[...Object.values(SPRITES.enemies),...Object.values(SPRITES.bosses)].flatMap(d=>Object.keys(d.files).map(k=>[d.files[k],d.burst[k]]))")
    for file, cols in data:
        px = sorted((c for c in png_pixels(root / file) if c != (34, 24, 52)), key=lambda c: (max(c) + min(c), c))
        want = ['#%02x%02x%02x' % c for c, _ in collections.Counter(px[len(px) // 2:]).most_common(2)]
        if cols != want:
            burst[file] = (cols, want)
    check('particles: shard colours match every sprite (the two main colours of its brighter half)', len(data) == 30 and not burst, burst)
    await page.context.close()


async def test_feel_numbers(browser):
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("()=>{" + CLEAN + """const o={txt:[2,2.04,2.4,9.96,10.6,118,1500].map(dmgTxt)};GF.num.dx=0;for(let k=0;k<5;k++)fxText(100,100,String(k),'#fff');o.ys=R.fx.map(f=>f.y);R.fx=[];
      fxText(100,100,'1','#fff');fxText(200,100,'2',FX_COL.crit,true);const [a,b]=R.fx;o.life=[a.life,b.life];o.start=[numScale(a),numScale(b)];const ya=a.y;
      stepFx(.05);o.mid=numScale(a)>1&&numScale(a)<1.4;stepFx(.08);o.end=[numScale(a),numScale(b)];o.up=ya-a.y;stepFx(.6);o.left=R.fx.map(f=>f.t);
      R.fx=[];S.fx=false;fxText(100,100,'3','#fff');o.calm=numScale(R.fx[0]);stepFx(.1);o.still=R.fx[0].y;S.fx=true;return o;}""")
    check('damage numbers: decimals only under 10 and never ".0"; they pop in, hop up, and stack instead of overlapping; crits last longer; with effects off they only fade',
          r['txt'] == ['2', '2', '2.4', '10', '10', '118', '1.50K'] and r['ys'] == [100, 90, 80, 70, 70] and r['life'] == [.6, .85] and r['start'] == [1.4, 1.7] and r['mid']
          and r['end'] == [1, 1] and 3 < r['up'] < 7 and r['left'] == ['2'] and r['calm'] == 1 and r['still'] == 100 and not errors, (r, errors))
    await page.context.close()


async def test_feel_edges(browser):
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("()=>{" + CLEAN + """const op=h=>{R.hpShow=h;let lo=9,hi=0;for(let k=0;k<60;k++){R.fxT+=.05;drawEdges();const v=+document.getElementById('redge').style.opacity;lo=Math.min(lo,v);hi=Math.max(hi,v);}return [lo,hi];};
      const o={full:op(1),low:op(.2),mid:op(.32),ok:op(.4),mid2:op(.32)};S.fx=false;o.calm=op(.2);S.fx=true;op(1);
      R.live=true;const st=stats();S.equip.offhand.sub=-1;spawnEnemy(false,120,200);const e=R.enemies[0],h=R.hero;h.immune=0;e.dmg=st.hp*.04;damageHero(e);o.light=R.edgeT;e.dmg=st.hp*.06;damageHero(e);o.heavy=R.edgeT;R.hpShow=1;drawEdges();o.flash=edgeA;stepFx(.2);drawEdges();o.after=edgeA;return o;}""")
    check('red edges: pulse below 30% HP until above 35% (steady with effects off), and flash on a hit over 5% of max HP',
          r == {'full': [0, 0], 'low': [.25, .45], 'mid': [.25, .45], 'ok': [0, 0], 'mid2': [0, 0], 'calm': [.3, .3], 'light': 0, 'heavy': .1, 'flash': .35, 'after': 0} and not errors, (r, errors))
    await page.context.close()


async def test_feel_boss_intro(browser):
    ARRIVE = "S.autoPush=true;S.best=18;setIdx(19);R.enemies=[];advance(.01);"
    LOOK = "({on:!!R.intro,banner:!document.getElementById('bossin').hidden,calm:document.getElementById('bossin').classList.contains('calm'),bossT:R.bossT,trauma:R.trauma,lift:R.enemies.filter(e=>e.boss).map(introLift)[0],dim:introDim()})"
    STEP_MS = "ms=>{for(let k=0;k<ms/10;k++)advance(.01);}"
    page, errors = await open_game(browser, STILL)
    await page.evaluate(ARRIVE + "S.sound=true;window.__p=[];play=n=>{__p.push(n)};")
    start = await page.evaluate(LOOK)
    hud = await page.evaluate("(()=>{updateHud();return [document.getElementById('bossui').hidden,document.getElementById('bossinname').textContent]})()")
    await page.evaluate(STEP_MS, 500)
    mid = await page.evaluate(LOOK)
    await page.evaluate(STEP_MS, 310)
    land = await page.evaluate("({..." + LOOK + ",snd:__p.includes('bossLand'),shards:POOL.filter(p=>p.life>0).length})")
    await page.evaluate(STEP_MS, 380)
    late = await page.evaluate(LOOK)
    await page.evaluate(STEP_MS, 30)
    end = await page.evaluate("(()=>{draw();updateHud();return {..." + LOOK + ",hud:!document.getElementById('bossui').hidden}})()")
    check('boss entrance: 1.2 s with the fight and its timer paused; banner, dimming and drop; it lands with a thud, a shake and shards; then the fight starts',
          start['on'] and start['banner'] and not start['calm'] and start['bossT'] == 60 and start['lift'] == 1 and hud == [True, 'The Overseer'] and mid['on'] and 0 < mid['lift'] < 1
          and abs(mid['dim'] - .3) < 1e-9 and land['lift'] == 0 and land['trauma'] > .35 and land['snd'] and land['shards'] == 16 and late['on'] and late['bossT'] == 60
          and not end['on'] and not end['banner'] and 59.9 < end['bossT'] <= 60 and end['dim'] == 0 and end['hud'] and not errors, (start, hud, mid, land, late, end, errors))
    await page.evaluate(ARRIVE)
    await page.mouse.click(200, 300)
    skip = await page.evaluate(LOOK)
    await page.evaluate(ARRIVE + "setIdx(3);")
    left = await page.evaluate(LOOK)
    await page.evaluate("S.best=30;setIdx(19);R.enemies=[];advance(.01);")
    beaten = await page.evaluate(LOOK)
    await page.evaluate("panelOpen=true;" + ARRIVE)
    menu = await page.evaluate(LOOK)
    await page.evaluate("panelOpen=false;S.fx=false;" + ARRIVE)
    calm = await page.evaluate(LOOK)
    await page.evaluate(STEP_MS, 780)
    calm2 = await page.evaluate(LOOK)
    await page.evaluate(STEP_MS, 40)
    calm3 = await page.evaluate(LOOK)
    check('boss entrance: a tap skips it; none for a beaten boss or behind a menu; leaving the stage drops it',
          not any(x['on'] or x['banner'] for x in (skip, left, beaten, menu)) and skip['bossT'] == 60 and not errors, (skip, left, beaten, menu, errors))
    check('boss entrance: with effects off only the banner, 0.8 s, with no dimming, drop or shake',
          calm['on'] and calm['banner'] and calm['calm'] and calm['lift'] == 0 and calm['dim'] == 0 and calm2['on'] and calm2['trauma'] == 0 and not calm3['on'] and not errors, (calm, calm2, calm3, errors))
    await page.context.close()
    ctx = await browser.new_context(viewport={'width': 400, 'height': 900}, reduced_motion='reduce')
    page = await ctx.new_page()
    await page.add_init_script(STILL)
    await page.goto(GAME)
    await booted(page)
    r = await page.evaluate("()=>{" + ARRIVE + "const o={intro:R.intro.calm,len:R.intro.len,anim:getComputedStyle(document.getElementById('bossin')).animationName};endIntro();R.live=true;o.freeze=freeze('bossKill');shake('bossKill');o.trauma=R.trauma;fxText(9,9,'1','#fff');o.num=numScale(R.fx[R.fx.length-1]);return o;}")
    check('game feel: with reduced motion no freeze, shake, number pop or boss drop', r == {'intro': True, 'len': .8, 'anim': 'none', 'freeze': False, 'trauma': 0, 'num': 1}, r)
    await ctx.close()


async def test_feel_setting(browser):
    save = save_v5(15, 7, now(), gold=50)
    save.update({'v': 11, 'seenNotes': '0.4.98', 'bagRows': 1, 'sound': False, 'volume': 0.3})
    page, errors = await open_game(browser, seed(save), web=True)
    st = await page.evaluate("({v:S.v,fx:S.fx,sound:S.sound,volume:S.volume,rows:S.bagRows,best:S.best})")
    check('v11 save migrates to v12: screen effects on, nothing else changed',
          st == {'v': SAVE_V, 'fx': True, 'sound': False, 'volume': .3, 'rows': 1, 'best': 15} and not errors, (st, errors))
    read = "({fx:S.fx,a:document.getElementById('fxsw').getAttribute('aria-checked'),h:document.getElementById('fxsw').getBoundingClientRect().height>=44})"
    await page.click('[data-a=settings]')
    on = await page.evaluate(read)
    await page.click('#fxsw')
    off = await page.evaluate(read)
    await page.wait_for_function(f"JSON.parse(localStorage.getItem('{KEY}')).fx===false")  # the switch saves at once; reload only after that
    await reload(page)
    await page.click('[data-a=settings]')
    kept = await page.evaluate(read)
    check('settings: the Screen effects switch turns effects off and is saved across a reload',
          on == {'fx': True, 'a': 'true', 'h': True} and off == kept == {'fx': False, 'a': 'false', 'h': True} and not errors, (on, off, kept, errors))
    await page.context.close()


async def test_fonts(browser):
    root = Path(__file__).resolve().parent.parent
    html, css = (root / 'index.html').read_text(encoding='utf-8'), (root / 'css/style.css').read_text(encoding='utf-8')
    files = re.findall(r'url\(\.\./(assets/fonts/[^)]+)\)', css)
    real = [f for f in files if (root / f).exists() and (root / f).read_bytes()[:4] == b'wOF2']
    page, errors = await open_game(browser)
    loaded = await page.evaluate("Promise.all([...document.fonts].map(f=>f.load())).then(l=>l.map(f=>f.family.replace(/[\"']/g,'')+' '+f.weight).sort())")
    check('fonts: the five files ship with the game, with their licence, and load; nothing points at Google Fonts',
          len(files) == len(real) == 5 and (root / 'assets/fonts/OFL.txt').exists() and 'fonts.g' not in html + css
          and loaded == ['Barlow Condensed 500', 'Barlow Condensed 600', 'Barlow Condensed 700', 'Rajdhani 600', 'Rajdhani 700'] and not errors, (files, real, loaded, errors))
    await page.context.close()


ROOT = Path(__file__).resolve().parent.parent
read = lambda f: (ROOT / f).read_text(encoding='utf-8')


async def test_name(browser):
    page, errors = await open_game(browser)
    await page.evaluate('showNotes()')
    head = await page.inner_text('#mcard h2')
    got = await page.evaluate('[GAME_NAME,SAVE_KEY,document.title,HELP_HTML.includes(GAME_NAME)]')
    old = [f.name for f in [ROOT / 'index.html', ROOT / 'manifest.webmanifest', ROOT / 'README.md', *(ROOT / 'js').glob('*.js')]
           if re.search(r'idle[ -]rpg v|Idle RPG|Prototype v', f.read_text(encoding='utf-8'))]
    check('name: the game is called Space IDLE everywhere, and the save key is unchanged',
          got == ['Space IDLE', KEY, 'Space IDLE', True] and 'SPACE IDLE' in head.upper() and read('README.md').startswith('# Space IDLE')
          and json.loads(read('manifest.webmanifest'))['name'] == 'Space IDLE' and not old and not errors, (got, head, old, errors))
    await page.context.close()


async def test_hosting_files(browser):
    m, html = json.loads(read('manifest.webmanifest')), read('index.html')
    want = {'name': 'Space IDLE', 'short_name': 'Space IDLE', 'start_url': './', 'scope': './', 'display': 'standalone',
            'orientation': 'portrait', 'background_color': '#05080f', 'theme_color': '#05080f'}
    size = lambda f: 'x'.join(map(str, struct.unpack('>II', (ROOT / f).read_bytes()[16:24])))
    icons = [(i['src'], i['sizes']) for i in m['icons']] + [('assets/icons/favicon-32.png', '32x32'), ('assets/icons/apple-touch-icon.png', '180x180')]
    bad = [(f, s) for f, s in icons if not (ROOT / f).exists() or size(f) != s]
    tags = ['rel="manifest" href="manifest.webmanifest"', 'href="assets/icons/favicon-32.png"', 'rel="apple-touch-icon"', 'name="theme-color" content="#05080f"',
            'name="apple-mobile-web-app-capable"', 'name="mobile-web-app-capable"', 'content="black-translucent"', 'content="Space IDLE"', 'viewport-fit=cover']
    check('hosting: the manifest, its icons (real sizes), the head tags and .nojekyll are in place',
          all(m.get(k) == v for k, v in want.items()) and [i.get('purpose') for i in m['icons']] == [None, None, 'maskable'] and not bad
          and all(x in html for x in tags) and (ROOT / '.nojekyll').exists(), (m, bad, [x for x in tags if x not in html]))


async def test_relative_paths(browser):
    files = [ROOT / 'index.html', ROOT / 'sw.js', *(ROOT / 'css').glob('*.css'), *(ROOT / 'js').glob('*.js')]
    bad = [(f.name, m) for f in files for m in re.findall(r"""(?:(?:src|href)\s*=\s*["'`]?/|url\(\s*["']?/|(?:register|fetch)\(\s*["'`]/)[^\s>)]*""", f.read_text(encoding='utf-8'))]
    check('hosting: no path starts with /, so the game works in a sub-folder', not bad, bad)


GAME_FILES = ['index.html', 'manifest.webmanifest', 'sw.js', 'css', 'js', 'assets']


async def test_precache_list(browser):
    sw = read('sw.js')
    listed = re.findall(r"'([^']+)'", re.search(r'PRECACHE=\[(.*?)\]', sw, re.S)[1])
    disk = {f.relative_to(ROOT).as_posix() for d in GAME_FILES for f in ([ROOT / d] if (ROOT / d).is_file() else (ROOT / d).rglob('*')) if f.is_file()}
    disk = (disk - {'sw.js'}) | {'./'}
    version = re.search(r"VERSION='([\d.]+)'", read('js/config.js'))[1]
    check('hosting: the service worker keeps exactly the files of the game, and takes its version from config.js (README matches)',
          set(listed) == disk and len(listed) == len(set(listed)) and "importScripts('js/config.js')" in sw and "'space-idle-'+VERSION" in sw
          and f'**v{version}**' in read('README.md'), (disk ^ set(listed), version))


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class GameServer(http.server.ThreadingHTTPServer):
    request_queue_size = 128  # the service worker asks for all files at once; with the default of 5 some can be refused


async def served(browser, **kw):
    """The game's files served from http://127.0.0.1/spaceIDLE/, as on GitHub Pages. Returns page, context, folder, url, errors, bad, stop."""
    tmp = Path(tempfile.mkdtemp())
    for f in GAME_FILES:
        src, dst = ROOT / f, tmp / 'spaceIDLE' / f
        dst.parent.mkdir(exist_ok=True)
        shutil.copytree(src, dst) if src.is_dir() else shutil.copy(src, dst)
    server = GameServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=str(tmp)))
    server.handle_error = lambda *a: None  # a browser closing mid-download is fine
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}/'
    ctx = await browser.web_context(**{'viewport': {'width': 390, 'height': 844}, **kw})
    errors, bad, down = [], [], []
    ctx.on('request', lambda r: None if r.url.startswith((base, 'data:', 'blob:')) else bad.append(r.url))
    ctx.on('response', lambda r: bad.append((r.status, r.url)) if r.status >= 400 else None)
    page = await ctx.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))

    def stop_server():
        if not down:
            down.append(1)
            server.shutdown()
            server.server_close()

    async def stop():
        await ctx.close()
        stop_server()
        shutil.rmtree(tmp, ignore_errors=True)
    stop.server = stop_server
    return page, ctx, tmp / 'spaceIDLE', base + 'spaceIDLE/', errors, bad, stop


CONTROLLED = "Promise.race([navigator.serviceWorker.ready,new Promise((_,no)=>setTimeout(()=>no(new Error('the service worker did not install')),15000))]).then(()=>true)"


async def test_web_app(browser):
    page, ctx, folder, url, errors, bad, stop = await served(browser)
    try:
        await page.goto(url)
        await booted(page)
        await page.wait_for_selector('#mcard.devwarn', timeout=5000)
        notice = await page.inner_text('#mcard')
        await page.click('[data-a=deviceOk]')
        await page.evaluate(CONTROLLED)
        await page.wait_for_timeout(500)
        first = await page.evaluate("({update:!!R.update||!document.getElementById('update').hidden})")
        await page.reload()
        await booted(page)
        ctl = await page.evaluate("({scope:(navigator.serviceWorker.controller||{}).scriptURL})")
        await page.wait_for_timeout(1200)
        again = await page.is_visible('#modal.show')
        await page.click('[data-a=settings]')
        line = await page.inner_text('#sync')
        check('hosting: served from /spaceIDLE/ the game boots with no missing files, and the service worker takes over after one reload',
              ctl['scope'] == url + 'sw.js' and not first['update'] and not bad and not errors, (ctl, first, bad, errors))
        check("hosting: on the game's own address the device-only notice shows once, and Settings says where the save is",
              'SAVED ON THIS DEVICE' in notice.upper() and 'Copy code' in notice and 'Claude' not in notice and not again
              and line == 'Saved on this device · back it up with a save code', (notice, again, line))
        stop.server()
        await ctx.set_offline(True)
        n = len(bad)
        await page.reload()
        await booted(page)
        off = await page.evaluate("""(async()=>{await document.fonts.load('700 16px Rajdhani');const names=(await (await caches.open((await caches.keys())[0])).keys()).map(r=>r.url);
          const pics=names.filter(u=>/sprites.*png$/.test(u));
          const ok=await Promise.all(pics.map(u=>new Promise(y=>{const i=new Image();i.onload=()=>y(true);i.onerror=()=>y(false);i.src=u;})));
          return {font:[...document.fonts].some(f=>f.family.includes('Rajdhani')&&f.status==='loaded'),pics:ok.length,ok:ok.every(Boolean)};})()""")
        k = await page.evaluate('({threat:R.threat,best:S.best})')
        await page.goto(url + 'index.html?from=home')
        await booted(page)
        check('hosting: with the server gone and no network the game still opens, fonts and sprites included',
              off['font'] and off['ok'] and off['pics'] > 30 and len(bad) == n and not errors, (off, k, bad[n:], errors))
    finally:
        await stop()


async def test_worker_update(browser):
    page, ctx, folder, url, errors, bad, stop = await served(browser)
    try:
        await page.goto(url)
        await booted(page)
        await page.click('[data-a=deviceOk]')
        await page.evaluate(CONTROLLED)
        await page.reload()
        await booted(page)
        await page.evaluate("S.gold=777777;saveGame()")
        cfg = folder / 'js/config.js'
        cfg.write_text(re.sub(r"VERSION='[\d.]+'", "VERSION='9.9.9'", cfg.read_text(encoding='utf-8')), encoding='utf-8')
        await page.wait_for_function('swReg')  # the registration comes a moment after the reload
        await page.evaluate("R.intro={t:0,len:1e9,calm:true};stepIntro=()=>{};swReg.update().then(()=>1)")
        await page.wait_for_function('R.update&&swReg.waiting', timeout=10000)
        await page.wait_for_timeout(200)
        intro = await page.is_visible('#update')
        await page.evaluate('endIntro()')
        await page.wait_for_selector('#update:not([hidden])', timeout=5000)
        old = await page.evaluate("({v:VERSION,h:document.getElementById('update').offsetHeight})")
        loads = []
        page.on('load', lambda p: loads.append(1))
        await page.click('#update')
        await page.wait_for_function("typeof VERSION!=='undefined'&&VERSION==='9.9.9'", timeout=10000)
        await booted(page)
        await page.wait_for_timeout(1500)
        new = await page.evaluate("caches.keys().then(k=>({v:VERSION,k,gold:S.gold,upd:!document.getElementById('update').hidden}))")
        check('update: "Update ready" waits for the boss entrance, and tapping it reloads once into the new version with the save kept',
              not intro and old['v'] != '9.9.9' and old['h'] >= 44 and new['k'] == ['space-idle-9.9.9'] and 777777 <= new['gold'] < 778777
              and not new['upd'] and len(loads) == 1 and not bad and not errors, (intro, old, new, loads, bad, errors))
    finally:
        await stop()


async def test_no_worker_on_file(browser):
    page, errors = await open_game(browser, "window.__reg=0;if(window.ServiceWorkerContainer)ServiceWorkerContainer.prototype.register=()=>{window.__reg++;return Promise.reject()};")
    await page.wait_for_timeout(500)
    r = await page.evaluate("({n:window.__reg,c:!!(navigator.serviceWorker&&navigator.serviceWorker.controller),site:SITE})")
    check('hosting: opened from disk the game never registers a service worker', r == {'n': 0, 'c': False, 'site': False} and not errors, (r, errors))
    await page.context.close()
    page, ctx, folder, url, errors, bad, stop = await served(browser)
    try:
        (folder / 'frame.html').write_text('<iframe src="index.html" width=390 height=800></iframe>')
        await page.goto(url + 'frame.html')
        frame = page.frames[1]
        await frame.wait_for_function("typeof R==='object'&&document.getElementById('hptxt').textContent!=='HP'")
        await page.wait_for_timeout(500)
        r = await frame.evaluate("navigator.serviceWorker.getRegistrations().then(l=>[l.length,SITE])")
        check('hosting: inside another page (like the play-test link) it never registers one either', r == [0, False] and not errors, (r, errors))
    finally:
        await stop()


async def test_install(browser):
    page, ctx, folder, url, errors, bad, stop = await served(browser)
    try:
        await page.goto(url)
        await booted(page)
        await page.click('[data-a=deviceOk]')
        await page.click('[data-a=settings]')
        seen = lambda: page.evaluate("['installb','iosinstall'].map(i=>document.getElementById(i).offsetHeight>0)")
        ask = "(()=>{const e=new Event('beforeinstallprompt',{cancelable:true});window.__p=0;e.prompt=()=>window.__p++;dispatchEvent(e);return e.defaultPrevented})()"
        before = await seen()
        stopped = await page.evaluate(ask)
        shown = await seen()
        tall = await page.evaluate("document.getElementById('installb').offsetHeight")
        fits = await page.evaluate("(()=>{const c=document.querySelector('.scard');return c.scrollWidth<=c.clientWidth})()")
        await page.click('#installb')
        tapped = await page.evaluate('window.__p'), await seen()
        await page.evaluate(ask + ";dispatchEvent(new Event('appinstalled'))")
        done = await seen()
        check('install: the button shows in Settings only when the browser offers it, asks once, and goes away after installing',
              before == [False, False] and stopped and shown == [True, False] and tall >= 44 and fits and tapped == (1, [False, False])
              and done == [False, False] and not errors, (before, stopped, shown, tall, tapped, done, errors))
    finally:
        await stop()
    ua = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1'
    page, ctx, folder, url, errors, bad, stop = await served(browser, user_agent=ua)
    try:
        await page.goto(url)
        await booted(page)
        ios = await page.evaluate("[document.getElementById('installb').hidden,document.getElementById('iosinstall').hidden,document.getElementById('iosinstall').textContent]")
        home = await page.evaluate("(()=>{Object.defineProperty(navigator,'standalone',{value:true});showInstall();return document.getElementById('iosinstall').hidden})()")
        check('install: an iPhone gets the Share instructions with the save-code reminder instead, until it is installed',
              ios[:2] == [True, False] and 'save code' in ios[2] and home and not errors, (ios, home, errors))
    finally:
        await stop()


async def test_safe_areas(browser):
    ctx = await browser.new_context(viewport={'width': 390, 'height': 844})
    page = await ctx.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    cdp = await ctx.new_cdp_session(page)
    await cdp.send('Emulation.setSafeAreaInsetsOverride', {'insets': {'top': 47, 'bottom': 34}})
    await page.goto(GAME)
    await booted(page)
    R = """()=>{const r=q=>{const b=document.querySelector(q).getBoundingClientRect();return [b.top,b.bottom]};
      return {pill:r('.lvlp'),cog:r('#toprow .iconb'),frame:r('#frame'),nav:r('#tabs'),tab:r('.tab'),sheet:r('#sheet'),scroll:document.documentElement.scrollHeight<=innerHeight&&document.documentElement.scrollWidth<=innerWidth}}"""
    g = await page.evaluate(R)
    await page.click('.tab[data-tab=gear]')
    await page.wait_for_timeout(400)
    s = await page.evaluate(R)
    await page.click('[data-a=closeSheet]')
    await page.evaluate("onAction({dataset:{a:'settings'}});installAsk={};showInstall()")
    card = await page.evaluate("(()=>{const b=document.querySelector('#settings .mwrap').getBoundingClientRect(),c=document.querySelector('.scard'),d=c.getBoundingClientRect();return [b.top,b.bottom,d.bottom<=b.bottom+1]})()")
    await page.evaluate("onAction({dataset:{a:'closeSettings'}});showNotes()")
    notes = await page.evaluate("(()=>{const b=document.querySelector('#modal .mwrap').getBoundingClientRect();return [b.top,b.bottom]})()")
    check('safe areas: with a notch and a home bar nothing sits under them, and the one-screen layout holds',
          g['pill'][0] >= 47 and g['cog'][0] >= 47 and g['tab'][1] <= 810 and g['nav'][1] == 844 and g['frame'][1] - g['frame'][0] > 300 and g['scroll']
          and s['sheet'][0] >= 91 and s['sheet'][1] <= s['nav'][0] + 1 and card[0] >= 47 and card[1] <= 810.5 and card[2]
          and notes[0] >= 47 and notes[1] <= 810.5 and not errors, (g, s, card, notes, errors))
    await ctx.close()


async def test_worlds(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("""()=>({n:WORLDS.length,places:WORLDS.map(w=>w.places.length),of:[1,5,6,11,40,45].map(chapterLabel),own:[10,11].map(c=>worldOf(c).own),
      label:chapterLabel(3),long:chapterLong(7),stage:stageLabel(63),scenes:WORLDS.flatMap(w=>w.scenes||[]).every(s=>ARENA_SCENES[s])&&ARENA_FALLBACK.scenes.every(s=>ARENA_SCENES[s])})""")
    check('worlds: 8 worlds of 5 places; chapters map to the right one and stay on Pluto 5 past 40; labels read "Earth 3", "Mars 2 · Valles Marineris", "Mars 2-4"',
          r == {'n': 8, 'places': [5] * 8, 'of': ['Earth 1', 'Earth 5', 'Mars 1', 'Ceres 1', 'Pluto 5', 'Pluto 5'], 'own': [True, False], 'label': 'Earth 3',
                'long': 'Mars 2 · Valles Marineris', 'stage': 'Mars 2-4', 'scenes': True} and not errors, (r, errors))
    cut = {}
    for w in (360, 390, 1280):
        await page.set_viewport_size({'width': w, 'height': 800})
        cut[w] = await page.evaluate("""()=>{const bad=[],h=document.getElementById('stagelbl'),old=S.chapter;for(let c=1;c<=40;c++)for(const s of [7,10]){S.chapter=c;S.stage=s;updateHud();
          if(h.scrollWidth>h.clientWidth||document.getElementById('stnum').getBoundingClientRect().right>document.getElementById('stagerow').getBoundingClientRect().right)bad.push(c);}S.chapter=old;S.stage=1;return bad}""")
    check('worlds: every place name fits the stage bar, also on a 360 px phone', not any(cut.values()) and not errors, (cut, errors))
    await page.context.close()


PIXELS = """(w,h,ch)=>{const k=document.createElement('canvas');k.width=w;k.height=h;const g=k.getContext('2d');paintArena(g,w,h,Math.round(h*.1),ch);return g.getImageData(0,0,w,h).data}"""


async def test_scene_snapshots(browser):
    # Hashes of the Earth and Mars pictures of v0.4.991, before they became scenes (their chapters 1 and 2)
    page, errors = await open_game(browser)
    r = await page.evaluate("()=>{const px=" + PIXELS + """,o=[];for(const [w,h] of [[240,380],[390,560]])for(const ch of [1,6]){let a=0x811c9dc5;for(const v of px(w,h,ch))a=Math.imul(a^v,0x01000193)>>>0;o.push(a.toString(16));}return o}""")
    check('scenes: the City at dusk and the Red dunes are pixel for pixel the Earth and Mars of v0.4.991', r == ['3812a823', '93814740', '6b04876b', '810696a6'] and not errors, (r, errors))
    await page.context.close()


async def test_scenes(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("()=>{const px=" + PIXELS + """,out={};for(let ch=1;ch<=10;ch++){const same=[[240,380],[390,560],[520,700]].every(([w,h])=>{const a=px(w,h,ch),b=px(w,h,ch);return a.every((v,i)=>v===b[i])});
        const d=px(372,600,ch),from=60*372*4;let s=0,n=0,hole=0;for(let i=0;i<d.length;i+=4){if(d[i+3]<255)hole++;if(i>=from){n++;s+=(Math.max(d[i],d[i+1],d[i+2])+Math.min(d[i],d[i+1],d[i+2]))/5.1;}}
        out[worldOf(ch).scene]={same,hole,light:s/n};}
      return {out,kinds:Object.values(ARENA_SCENES).flatMap(s=>[...s.horizon.filter(h=>!HORIZON[h.type]),...s.features.filter(f=>!FEATURE[f.type])]).length}}""")
    out = r['out']
    check('scenes: all ten draw without errors, leave no holes, and give the same picture every time at 3 sizes',
          len(out) == 10 and r['kinds'] == 0 and all(x['same'] and not x['hole'] for x in out.values()) and not errors, (out, r['kinds'], errors))
    sprites = await page.evaluate("Object.values(ENEMY_SPRITES)")
    darkest = {w: min(png_lightness(ROOT / f'assets/sprites/{pair[k]}_normal.png') for pair in sprites) for k, w in enumerate(('earth', 'mars'))}
    bad = {n: (round(x['light'], 1), round(darkest[n.split('_')[0]], 1)) for n, x in out.items()
           if n not in ('earth_city', 'mars_dunes') and x['light'] > darkest[n.split('_')[0]] * .85}
    check('scenes: every new ground is at least 15% darker than each enemy of its world', not bad, bad)
    await page.context.close()


async def test_chapter_banner(browser):
    page, errors = await open_game(browser, STILL)
    LOOK = "({on:!document.getElementById('chin').hidden,world:!document.getElementById('chnew').hidden,text:document.getElementById('chname').textContent+'|'+document.getElementById('chplace').textContent})"
    BEAT = "i=>{S.autoPush=true;S.best=i-1;setIdx(i);R.newCh=0;R.clear=true;endStage();advance(.01);}"  # beat stage i for the first time
    await page.evaluate("()=>{for(let k=0;k<20;k++)advance(.05)}")
    fresh = await page.evaluate(LOOK)
    await page.evaluate(BEAT, 19)
    first = await page.evaluate(LOOK)
    t0 = await page.evaluate("()=>{const a=R.spawnT;advance(.3);return a-R.spawnT}")  # the fight goes on
    await page.evaluate("()=>{R.hero.immune=99;advance(1.2)}")
    still = await page.evaluate(LOOK)
    await page.evaluate("()=>{advance(.15)}")
    gone = await page.evaluate(LOOK)
    await page.evaluate("()=>{R.death=true;endStage();advance(.01);S.autoPush=true;R.clear=true;endStage();advance(.01);}")  # fall back a stage, then return
    back = await page.evaluate("({..." + LOOK + ",idx:stageIdx()})")
    await page.evaluate("()=>{S.best=35;setIdx(20);advance(.01)}")
    farm = await page.evaluate(LOOK)
    await page.evaluate(BEAT, 18)
    plain = await page.evaluate(LOOK)
    check('chapter banner: shows once when a chapter is first reached, 1.6 s with the fight running; not for a new player, farming, or after falling back',
          not fresh['on'] and first == {'on': True, 'world': False, 'text': 'Earth 3|Desert'} and t0 > .29 and still['on'] and not gone['on'] and not back['on'] and back['idx'] == 20
          and not farm['on'] and not plain['on'] and not errors, (fresh, first, t0, still, gone, back, farm, plain, errors))
    worlds = {}
    for ch in (2, 5, 6, 7, 11, 16, 36, 41):
        await page.evaluate(BEAT, (ch - 1) * 10 - 1)
        worlds[ch] = (await page.evaluate(LOOK))['world']
        await page.evaluate("endBanner()")
    await page.evaluate(BEAT, 49)
    await page.evaluate("()=>{R.hero.immune=99;advance(2.1)}")
    long = await page.evaluate(LOOK)
    await page.mouse.click(200, 400)
    tapped = await page.evaluate(LOOK)
    check('chapter banner: NEW WORLD on chapters 6, 11, 16 ... for 2.2 s; a tap hides it',
          worlds == {2: False, 5: False, 6: True, 7: False, 11: True, 16: True, 36: True, 41: False} and long['on'] and not tapped['on'] and not errors, (worlds, long, tapped, errors))
    await page.evaluate("()=>{panelOpen=true;(" + BEAT + ")(29)}")
    menu = await page.evaluate(LOOK)
    await page.evaluate("()=>{panelOpen=false;advance(.01)}")
    after = await page.evaluate(LOOK)
    await page.evaluate("()=>{endBanner();S.fx=false;(" + BEAT + ")(39)}")
    calm = await page.evaluate("(()=>{const b=document.getElementById('chin');return [b.classList.contains('calm'),getComputedStyle(b).animationName,getComputedStyle(b,'::after').animationName]})()")
    await page.evaluate("()=>{endBanner();S.fx=true;S.best=58;setIdx(59);advance(.01);R.intro=null;for(const e of R.enemies)if(e.boss){e.hp=1;e.x=R.hero.x;e.y=R.hero.y+20;}for(let k=0;k<200&&!R.hold;k++)advance(.01);}")
    held = await page.evaluate("({..." + LOOK + ",hold:R.hold})")
    await page.evaluate("()=>{advance(.7)}")
    won = await page.evaluate(LOOK)
    check('chapter banner: waits while a menu is open and until a boss kill has been seen; with effects off it only fades',
          not menu['on'] and after['on'] and after['text'] == 'Earth 4|Frozen tundra' and calm == [True, 'chfade', 'none'] and held['hold'] and not held['on'] and won['on'] and won['text'].startswith('Mars 2')
          and not errors, (menu, after, calm, held, won, errors))
    await page.context.close()
    ctx = await browser.new_context(viewport={'width': 400, 'height': 900}, reduced_motion='reduce')
    page = await ctx.new_page()
    await page.add_init_script(STILL)
    await page.goto(GAME)
    await booted(page)
    await page.evaluate(BEAT, 49)
    r = await page.evaluate("(()=>{const b=document.getElementById('chin');return [b.hidden,getComputedStyle(b).animationName,getComputedStyle(b,'::after').animationName]})()")
    check('chapter banner: with reduced motion it only fades', r == [False, 'chfade', 'none'], r)
    await ctx.close()


async def test_world_boss(browser):
    page, errors = await open_game(browser, STILL)
    r = {}
    for ch in (4, 5, 6, 10):
        r[ch] = await page.evaluate("i=>{S.best=i-1;setIdx(i);R.enemies=[];advance(.01);const t=[!document.getElementById('bossin').hidden,document.getElementById('bossinkind').textContent];endIntro();return t}", ch * 10 - 1)
    check('world boss: the boss of every fifth chapter is announced as a World boss',
          r == {4: [True, 'Boss'], 5: [True, 'World boss'], 6: [True, 'Boss'], 10: [True, 'World boss']} and not errors, (r, errors))
    await page.context.close()


# A mid-game hero with fixed numbers (level 30, training 10, Rare gear with lines, picks at 5 and 15): GEAR.gs or GEAR.blunt
# Stats / Cards on the arena edge open that view in Gear (from Home: menus closed)
async def open_mastery(page):
    """Hero › Mastery (Mastery has no tab of its own since v0.5.16)."""
    if not await page.evaluate("panelOpen&&tab==='hero'||WIDE_MQ.matches&&tab==='hero'"):
        await page.click('[data-tab=hero]')
        await page.wait_for_timeout(100)
    await page.click('#panel .seg [data-t=hero][data-k=mastery]')
    await page.wait_for_timeout(100)


async def edge_view(page, k):
    await page.evaluate("tab='hero';panelOpen=false;R.gs=null;showTabs();")
    await page.wait_for_timeout(300)
    await page.click(f'#frame [data-a=gearView][data-k={k}]')


# Gear › Stats: open it from the arena's Stats button; STAT_ROWS reads its rows as {name: value}
async def open_stats(page):
    await edge_view(page, 'stats')
    await page.wait_for_selector('#panel .statrow')
STAT_ROWS = "Object.fromEntries([...document.querySelectorAll('#panel .statrow')].map(t=>[t.querySelector('.stn b').textContent,t.querySelector('.sv').textContent]))"


MID_GAME = SET_L + """S=newState();S.level=30;S.training={str:10,vit:10};for(const p in S.mastery)S.mastery[p].lvl=16;
  S.picks={greatsword:{5:'cleave',15:'bleed'},shield:{5:'shBlock',15:'thorns'},blunt:{5:'sunder',15:'stun'}};
  const SH=setL({id:'s',kind:'shield',slot:'offhand',ilvl:40,rar:2,main:1200,sub:0.14},{hp:0.08,block:0.03}),GEAR={
   gs:{...emptySlots(),weapon:setL({id:'w',kind:'greatsword',slot:'weapon',ilvl:40,rar:2,main:400,sub:1.2},{dmg:0.1,crit:0.04}),offhand:SH},
   blunt:{...emptySlots(),weapon:setL({id:'b',kind:'blunt',slot:'weapon',ilvl:40,rar:2,main:420,sub:0.8},{aspd:0.06,cdmg:0.2}),offhand:SH}};"""


async def test_buckets(browser):
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("""()=>{const live=BUCKETS.filter(b=>!b.later);return {sum:live.reduce((a,b)=>a+b.plan,0),ok:BUCKETS.every(b=>b.id&&b.n&&b.plan>=0),live:live.map(b=>b.id),
      later:BUCKETS.filter(b=>b.later).every(b=>b.plan===0)}}""")
    check('buckets: every one has an id, a name and a plan; the plans of the live ones add up to 1',
          abs(r['sum'] - 1) < 1e-9 and r['ok'] and r['later'] and r['live'] == ['base', 'train', 'gear', 'mastery', 'talents'] and not errors, (r, errors))
    # Expected damage per second and toughness: v0.4.992
    r = await page.evaluate("()=>{" + MID_GAME + """const o={};for(const k in GEAR){S.equip=GEAR[k];const p=powerBuckets(),st=stats(),q=f=>p.buckets.reduce((a,b)=>a*b[f],1);
        const s=JSON.stringify(S),rnd=Math.random;let rolls=0;Math.random=()=>{rolls++;return rnd()};powerBuckets();Math.random=rnd;
        o[k]={stats:[dpsOf(st),toughOf(st)],anchor:p.anchor,err:[q('mult')/(p.power/p.anchor),q('off')/(dpsOf(st)/15.75),q('def')/(toughOf(st)/100)].map(x=>Math.abs(x-1)),pure:rolls===0&&s===JSON.stringify(S),
         mult:Object.fromEntries(p.buckets.map(b=>[b.id,[b.off,b.def]])),power:Math.abs(p.power-dpsOf(st)*Math.sqrt(toughOf(st)))};}
      S=newState();Object.assign(S.equip.weapon,{main:10});const n=stats();o.plain=S.equip.weapon.lines.length;o.fresh=[dpsOf(n),toughOf(n)];o.unit=powerBuckets().buckets.map(b=>b.mult);return o}""")
    near = lambda got, want: all(abs(g / w - 1) < 1e-9 for g, w in zip(got, want))
    # v0.5.7's numbers (Strength and Vitality 10 = x4 with one Breakthrough; Haste, Precision and Ferocity are talents now, none taken here)
    check('buckets: stats() gives the same damage and toughness as v0.5.7, mid-game and for a new hero',
          near(r['gs']['stats'], [7050.12, 980]) and near(r['blunt']['stats'], [5919.664128, 18848.219178082196]) and near(r['fresh'], [15.75, 100]) and r['plain'] == 0 and not errors, (r, errors))
    two = [r['gs'], r['blunt']]
    check('buckets: they multiply up to exactly power ÷ new hero, for both weapons against the same new hero, without rolling dice or touching the save',
          all(max(x['err']) < 1e-9 and x['pure'] and x['power'] < 1e-6 for x in two) and two[0]['anchor'] == two[1]['anchor'] and all(abs(m - 1) < 1e-9 for m in r['unit']), r)
    m = r['gs']['mult']
    check('buckets: each one only counts its own bonuses',
          near(m['train'], [4, 4]) and near(m['mastery'], [1, 1]) and near(m['talents'], [1, 1]) and near(m['gear'], [1.1 * (1 + .09) / (1 + .05), 1])
          and near(r['blunt']['mult']['mastery'], [1, (1 - .17) / (1 - .27)]), r)
    await page.context.close()


async def test_caps(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("()=>{update=()=>{};" + MID_GAME + """S.equip=GEAR.blunt;setL(S.equip.weapon,{crit:.9,aspd:9});setL(S.equip.offhand,{block:.9});const st=stats();dirty();
      const e={x:0,y:0,r:9,hp:1e9,max:1e9,dmg:1,role:'grunt',stun:0,sunder:0,vx:0,vy:0,flash:0},roll=(v,f)=>{const q=Math.random;Math.random=()=>v;f();Math.random=q;};
      const hit=v=>{e.flashCrit=false;roll(v,()=>attack(e,stats()));return e.flashCrit},block=v=>{const a=R.hero.hp=100;roll(v,()=>damageHero(e));return R.hero.hp===a};
      return {crit:st.crit,block:st.block,aps:st.aps/WEP.blunt.aps,hit:[hit(.74),hit(.76)],blocked:[block(.74),block(.76)]}}""")
    await open_stats(page)
    tiles = await page.evaluate(STAT_ROWS)
    check('caps: 90% crit and block count as 75% and attack speed stops at +300%, in the fight and in Gear › Stats',
          r == {'crit': .75, 'block': .75, 'aps': 4, 'hit': [True, False], 'blocked': [True, False]} and tiles['Crit chance'] == '75%' and tiles['Block'] == '75%' and not errors, (r, tiles, errors))
    await page.context.close()


async def test_damage_counter(browser):
    async def fight(sword_picks, secs=60):
        page, errors = await open_game(browser, STILL + "seedRnd(7);")
        r = await page.evaluate("([picks,secs])=>{seedRnd(7);" + MID_GAME + """S.equip=GEAR.gs;S.equip.weapon.main=8;S.equip.armour={...makeItem("armour",0,0),main:9e4};S.picks.greatsword=picks;S.autoPush=false;S.autoSkill=false;S.best=99;setIdx(26);R.dmgBy={};R.dmgBase=0;
          let kills=0;const k0=kill;kill=(...a)=>{kills++;k0(...a)};for(let t=0;t<secs;t+=.05)update(.05);kill=k0;
          return {by:R.dmgBy,base:R.dmgBase,mult:combatMult(),gold:S.gold,kills,hp:R.hero.hp}}""", [sword_picks, secs])
        await page.context.close()
        return r, errors
    (a, e1), (b, e2), (none, e3) = [await fight(p) for p in ({'5': 'cleave', '15': 'bleed'}, {'5': 'cleave', '15': 'bleed'}, {})]
    check('damage counter: main hits, Cleave and Bleed are counted apart, combat picks come out above ×1, and the same seed gives the same fight',
          all(a['by'].get(k, 0) > 0 for k in ('main', 'cleave', 'bleed')) and a['mult'] > 1 and a['kills'] > 0 and a == b and not e1 + e2, (a, b, e1, e2))
    check('damage counter: without picks it is exactly ×1', list(none['by']) == ['main'] and abs(none['mult'] - 1) < 1e-9 and not e3, (none, e3))
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("()=>{" + MID_GAME + """const foe=()=>({x:R.hero.x,y:R.hero.y,r:9,hp:1e9,max:1e9,dmg:1,role:'grunt',stun:0,sunder:0,vx:0,vy:0,flash:0}),by=f=>{R.dmgBy={};R.dmgBase=0;f();return {...R.dmgBy}};
      Math.random=()=>.5;S.equip=GEAR.gs;S.picks.greatsword={10:'momentum',30:'whirl'};R.mom=5;R.hero.attacks=0;by(()=>attack(foe(),stats()));const mom=combatMult();R.mom=0;R.dmgBy={main:150,bleed:30,cleave:90,whirl:30};R.dmgBase=100;const one=[combatMult(),combatMult(true)];
      R.hero.attacks=9;const e=foe();R.enemies=[e];const whirl=by(()=>attack(e,stats()));
      S.equip=GEAR.blunt;S.picks.shield={5:'shBlock',15:'thorns',30:'bulwark'};S.picks.blunt={5:'quake'};R.hero.blocks=4;const m0=S.mastery.blunt.xp;Math.random=()=>0;const s=foe();R.enemies=[s];const shield=by(()=>damageHero(s)),xp=S.mastery.blunt.xp-m0;
      const dying={...foe(),hp:1};R.enemies=[dying,foe()];const quake=by(()=>attack(dying,stats()));return {mom,one,whirl:Object.keys(whirl),shield:Object.keys(shield),xp,quake:Object.keys(quake)}}""")
    check('damage counter: Momentum counts as extra attacks; Whirlwind, Thorns, Bulwark and Earthquake have their own source, shield hits still give no weapon mastery, and area picks can be left out',
          abs(r['mom'] - 1.15) < 1e-9 and r['one'] == [3, 1.8] and r['whirl'] == ['main', 'whirl'] and r['shield'] == ['thorns', 'bulwark'] and r['xp'] == 0 and r['quake'] == ['main', 'quake'] and not errors, (r, errors))
    await page.context.close()


async def test_balance_bot(browser):
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / 'bot.json'
        # 15 minutes of game time (about a second): the first boss comes after about 8. No PYTHONIOENCODING, as on a plain Windows console.
        p = await asyncio.create_subprocess_exec(sys.executable, str(ROOT / 'tools/boss_bot.py'), '0.25', '--weapon', 'blunt', '--json', str(out),
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                                                 env={k: v for k, v in os.environ.items() if k != 'PYTHONIOENCODING'})
        text = (await p.communicate())[0].decode('utf-8', 'replace')
        r = json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
    rep = next((b['report'] for b in r.get('bosses', []) if b.get('report')), None)
    check('balance bot: --weapon blunt fights with hammers only, and the bucket report is printed and written to the JSON file',
          p.returncode == 0 and list(r['seen']['weapons']) == ['blunt'] and r['weapon'] == 'blunt' and rep and [b['id'] for b in rep['buckets']] == ['base', 'train', 'gear', 'mastery', 'talents']
          and abs(sum(b['share'] for b in rep['buckets']) - 1) < 1e-9 and 'of par (off' in text and 'share' in text, (p.returncode, text[-800:]))


async def test_bot_seed(browser):
    # --seed: the same seed plays the same run (bosses, deaths, kills all equal); another seed plays another one
    async def run(seed, d):
        out = Path(d) / f'bot{seed}.json'
        p = await asyncio.create_subprocess_exec(sys.executable, str(ROOT / 'tools/boss_bot.py'), '0.25', '--seed', str(seed), '--json', str(out),
                                                 stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        await p.wait()
        return json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
    with tempfile.TemporaryDirectory() as d:
        a, b, c = await asyncio.gather(run(3, d), run(3, d), run(4, d))
    key = lambda r: json.dumps({k: r.get(k) for k in ('best', 'falls', 'tally', 'bosses')}, sort_keys=True)
    check('balance bot: --seed 3 twice plays the same run, --seed 4 another; the seed is written to the JSON',
          a and a.get('seed') == 3 and key(a) == key(b) and key(a) != key(c), (a.get('seed'), key(a)[:300], key(c)[:300]))


async def test_bot_players(browser):
    # --player idle --days 2: two 10-minute sessions a day with the game's offline progress between them; an unknown player is refused
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / 'idle.json'
        p = await asyncio.create_subprocess_exec(sys.executable, str(ROOT / 'tools/boss_bot.py'), '--player', 'idle', '--days', '2', '--json', str(out),
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        text = (await p.communicate())[0].decode('utf-8', 'replace')
        r = json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
        q = await asyncio.create_subprocess_exec(sys.executable, str(ROOT / 'tools/boss_bot.py'), '--player', 'nobody', '--days', '1',
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        bad = (await q.communicate())[0].decode('utf-8', 'replace')
    dl = r.get('daily', [])
    check('balance bot: --player idle --days 2 plays 2 x 10 min a day with offline progress between; a line per day with active and offline gold',
          p.returncode == 0 and r.get('player') == 'idle' and [x['day'] for x in dl] == [1, 2] and abs(r['hours'] - 2 / 3) < 0.02
          and all(x['offline'] > 0 and x['gold'] > 0 for x in dl) and dl[1]['best'] >= dl[0]['best'] and 'day   2:' in text and 'an hour away pays' in text
          and q.returncode != 0 and 'not in BENCH.players' in bad, (p.returncode, dl, text[-400:], bad[-200:]))


async def test_bot_systems(browser):
    # One engaged day: the bot uses every system a player would (picks, talents, Collection, Forge, anomaly runs) and reports it
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / 'eng.json'
        p = await asyncio.create_subprocess_exec(sys.executable, str(ROOT / 'tools/boss_bot.py'), '--player', 'engaged', '--days', '1', '--json', str(out),
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        text = (await p.communicate())[0].decode('utf-8', 'replace')
        r = json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
    y = r.get('systems', {})
    check('balance bot: in one engaged day it makes mutation picks, spends talent points, claims cards, upgrades items and plays anomaly runs; a Systems line sums it up',
          p.returncode == 0 and y.get('picks', 0) > 0 and y.get('talents', 0) > 0 and y.get('claims', 0) > 0 and y.get('upgrades', 0) > 0
          and y.get('runs', 0) > 0 and sum(y.get('stars', [])) == y['runs'] and 'Systems: talents' in text, (p.returncode, y, text[-500:]))
    d = (r.get('daily') or [{}])[0]
    c = {x['id']: x for x in r.get('checks', [])}
    check('balance bot: the daily report has power, gold by sink, items found / kept / put on, deaths, Stardust and Dark Matter; the run is checked against BENCH (Pluto still open after 1 day, boss first attempts)',
          d.get('power', 0) > 0 and set(d.get('sink', {})) == {'train', 'bag', 'recal'} and d.get('drops', 0) >= d.get('kept', 0) > 0 and 0 < d.get('awayDrops', 0) < d['drops'] and abs(d['itemsH'] * 3 - (d['drops'] - d['awayDrops'])) < 1e-6 and d.get('equips', 0) > 0
          and 'deaths' in d and d['dust']['got'] > 0 and d['dm']['spent'] == d['runs'] and c.get('pace', {}).get('result') == 'OPEN'
          and c.get('bossFirstTry', {}).get('result') in ('PASS', 'MISS') and 0 < d.get('offRate', 0) < 5 and len(d['sessions']) == 3 and all(s['trainMin'] > 0 for s in d['sessions']) and abs(d['runsH'] * 3 - d['runs']) < 1e-6 and d['sessions'][-1]['cards'] > 0 and d['sessions'][-1]['codexLvl'] >= d['sessions'][-1]['cards'] and set(d['forge']) == {'upgrades', 'evolves', 'recals'} and c.get('offline', {}).get('result') in ('PASS', 'MISS') and 'BENCH pace  OPEN' in text and 'BENCH boss' in text, (d, c, text[-500:]))


async def test_pace_check(browser):
    # tools/pace_check.py: several seeded runs of a player, a row per day (median and slowest stage), the pace target checked; no --save, no files written
    base = (ROOT / 'tools/baselines/latest.json').read_bytes()
    p = await asyncio.create_subprocess_exec(sys.executable, str(ROOT / 'tools/pace_check.py'), '--days', '1', '--seeds', '2', '--players', 'engaged',
                                             stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    text = (await p.communicate())[0].decode('utf-8', 'replace')
    q = await asyncio.create_subprocess_exec(sys.executable, str(ROOT / 'tools/pace_check.py'), '--days', '1', '--players', 'nobody',
                                             stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    bad = (await q.communicate())[0].decode('utf-8', 'replace')
    check('pace check: 2 engaged runs of 1 day give a day row (median and slowest stage), Earth done in time and Pluto still OPEN; an unknown player is refused; nothing saved without --save',
          p.returncode == 0 and 'Engaged (180 min a day in 3 sessions) · 2 runs of 1 days' in text and re.search(r'\n +1  \w+ \d-\d+ +\w+ \d-\d+', text)
          and 'BENCH pace  PASS  Earth done' in text and 'BENCH pace  OPEN  Pluto done' in text and text.count('BENCH gear') == 2 and text.count('BENCH gold') == 2 and text.count('BENCH dm') == 1 and text.count('BENCH dust') == 1 and text.count('BENCH cards') == 4 and re.search(r'BENCH tries PASS  Earth: 1\.0 tries', text) and re.search(r'BENCH offline (PASS|MISS)  an hour away pays \d+%', text) and '2 runs in' in text and q.returncode != 0 and 'not in BENCH.players' in bad
          and (ROOT / 'tools/baselines/latest.json').read_bytes() == base, (text[-700:], bad[-200:]))


async def test_bot_gold(browser):
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / 'bot.json'
        p = await asyncio.create_subprocess_exec(sys.executable, str(ROOT / 'tools/boss_bot.py'), '1', '--weapon', 'greatsword', '--json', str(out),
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        text = (await p.communicate())[0].decode('utf-8', 'replace')
        r = json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
    g = (r.get('hourly') or [{}])[0].get('gold', {})
    check('balance bot: each hour it reports gold earned and spent (training) and salvage\'s share of income, in the hourly line and the JSON',
          p.returncode == 0 and g.get('earned', 0) > 0 and 0 < g.get('spent', 0) <= g['earned'] * 1.5 and 0 < g.get('salvShare', 0) < 0.5
          and 'spent' in text and 'of income' in text, (p.returncode, g, text[-600:]))


async def test_perf_check(browser):
    p = await asyncio.create_subprocess_exec(sys.executable, str(ROOT / 'tools/perf_check.py'), '--seconds', '1', '--throttle', '1', '--warmup', '0.3', '--floor', '0.5',
                                             stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    text = (await p.communicate())[0].decode('utf-8', 'replace')
    check('perf check: tools/perf_check.py builds the busy Mars 2 scene at 390x844 dpr 3 and prints frame times against the targets and the cost of each part',
          p.returncode == 0 and 'dpr 3' in text and re.search(r'Scene: (2\d|3\d) enemies', text) and 'average' in text and '95th percentile' in text
          and 'enemies (sprites)' in text and 'Empty page' in text and 'Page errors' not in text, text[-900:])


async def test_par(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("""()=>{const hero=(i,o={})=>({dmg:parOff(i),aps:1,crit:0,critMult:2,hp:parDef(i),block:0,armour:0,regen:0,...o});
      return {off:parOff(0)/(enemyHp(0)*BOSS.hp/PAR.killS),def:parDef(0)/(enemyDmg(0)*BOSS.dmg/BOSS.atk*PAR.surviveS),s:[PAR.killS,PAR.surviveS],
       one:[0,9,59].map(i=>parRatio(hero(i),i)),two:parRatio(hero(59,{block:.75}),59,2),regen:[.02,.04].map(x=>parRatio(hero(59,{regen:x}),59).regen)}}""")
    ones = all(abs(x[k] - 1) < 1e-9 for x in r['one'] for k in ('off', 'def', 'power')) and not any(x['regen'] for x in r['one'])
    check('par: a hero who kills the boss alone in 35 s and survives it alone for 35 s reads 1.0; combat picks, block and regen count as they should',
          abs(r['off'] - 1) < 1e-9 and abs(r['def'] - 1) < 1e-9 and r['s'] == [35, 35] and ones and abs(r['two']['off'] - 2) < 1e-9 and abs(r['two']['def'] - 4) < 1e-9
          and abs(r['two']['power'] - 4) < 1e-9 and r['regen'] == [False, True] and not errors, (r, errors))
    await page.context.close()


async def sweep_page(browser):
    page, errors = await open_game(browser, STILL)
    await page.add_script_tag(path=str(ROOT / 'tools/builds.js'))
    return page, errors


async def test_sweep_builds(browser):
    page, errors = await sweep_page(browser)
    r = await page.evaluate("""()=>{const all=makeBuilds(),miss=[];for(const w in WEP){const own=all.filter(b=>b.weapon===w);if(!own.length)miss.push(w);
       for(const p of pathsOf(w))for(const ms of msFor(p))for(const o of MUT[p][ms])if(!own.some(b=>b.picks[p][ms]===o[0]))miss.push(o[0]);}
      const few=makeBuilds(4),ok=b=>b.gear.length===(WEP[b.weapon].twoHand?5:6)&&b.gear.every(g=>g.rar>0&&g.lines.length===g.rar+(WEP[g.kind]?.twoHand?1:0))&&b.gear[0].kind===b.weapon;
      const o={n:all.length,ids:new Set(all.map(b=>b.id)).size,miss,same:JSON.stringify(all)===JSON.stringify(makeBuilds()),ok:all.every(ok),few:[few.length,new Set(few.map(b=>b.train)).size],
       spent:Object.keys(TRAIN_PROFILES).map(p=>{const T=spendTraining(p,20000);let g=0;for(const k in T)for(let l=0;l<T[k];l++)g+=trainCost(k,l);return [g<=20000&&g>10000,T.vit]})};
      WEP.spear={n:'Spear',aps:1,mult:1.3,range:40};PATHS.spear={n:'Spear'};KIND_NAME.spear='Spear';MUT.spear=Object.fromEntries(MILESTONES.map(m=>[m,[1,2,3,4].map(k=>['sp'+m+k])]));
      const spear=makeBuilds().filter(b=>b.weapon==='spear');o.spear=[spear.length,new Set(spear.map(b=>JSON.stringify(b.picks))).size,spear[0].gear.map(g=>g.kind)];return o}""")
    vit = [v for _, v in r['spent']]
    check('build sweep: builds cover every weapon and every pick, the same ones every time, with fitting gear; a new weapon joins on its own (64 of its pick combinations)',
          r['n'] == r['ids'] == 384 and not r['miss'] and r['same'] and r['ok'] and r['few'] == [8, 3] and all(g for g, _ in r['spent']) and vit[2] > vit[0] > vit[1]
          and r['spear'] == [192, 64, ['spear', 'shield', 'armour', 'helmet', 'boots', 'ring']] and not errors, (r, errors))
    q = await page.evaluate("""()=>Object.keys(WEP).filter(w=>w!=='spear').map(w=>{const bs=makeBuilds(8).filter(b=>b.weapon===w),cols=pathsOf(w).flatMap(p=>msFor(p).map(ms=>bs.map(b=>b.picks[p][ms]===MUT[p][ms][0][0]?1:0).join('')));
      return {w,n:bs.length,half:cols.every(c=>[...c].filter(x=>x==='1').length===4),apart:new Set(cols.flatMap(c=>[c,[...c].map(x=>1-x).join('')])).size===cols.length*2}})""")
    check('build sweep: the quick builds (8 per weapon) are balanced: each milestone\'s two picks in 4 builds each, no two milestones split the builds the same way',
          all(x['n'] == 8 and x['half'] and x['apart'] for x in q), q)
    sys.path.insert(0, str(ROOT / 'tools'))
    import build_sweep
    cp = {'place': 'X', 'idx': 0, 'mastery': {'p': 30}}
    rows = [(cp, {'id': i, 'weapon': 'w', 'picks': {'p': {'5': 'a' if i < 2 else 'b', '10': 'c' if i < 2 else 'd'}}},
             {'progress': 1 + i, 'boss': 10, 'champ': 10, 'stageT': 5}) for i in range(4)]
    cfg = {'pair': {'horde': 1, 'boss': 0.8, 'champ': 0.8, 'chapter': 1.33, 'defence': [0.75, 1.33]}, 'wall': 60, 'champTime': 20, 'weapons': {'w': 'W'},
           'defence': {}, 'paths': {'p': 'P'}, 'mut': {'p': {'5': ['a', 'b'], '10': ['c', 'd']}}}
    try:
        res = build_sweep.pairs([cp], rows, cfg)
    except Exception as e:
        res = [str(e)]
    check('build sweep: two pairs whose builds split the same way are listed as "same" and not checked', len(res) == 2 and all(x['same'] and not x['checks'] for x in res), res)
    await page.context.close()


async def test_sweep_checkpoints(browser):
    page, errors = await sweep_page(browser)
    # Made-up bots: greatswords get to stage 75 (mastery 25), hammers to 65 (mastery 20)
    r = await page.evaluate("""()=>{const bots=['greatsword','greatsword','greatsword','blunt','blunt','blunt'].map((w,k)=>({weapon:w,at:Object.fromEntries([...Array(w==='blunt'?66:76).keys()].map(i=>[i,
       {level:i+k%3,ilvl:i,gold:i*100,mastery:{greatsword:w==='blunt'?0:i/3,blunt:w==='blunt'?i/3.25:0,shield:w==='blunt'?i/3.25:0}}]))}));
      bots[0].at[90]=bots[0].at[75];UNLOCKS.push({n:'Forge',stage:44},{n:'Skills',level:30},{n:'Far',stage:500});
      const c=makeCheckpoints(bots),h=progressionHash(),o={c,cap:[3,6].map(n=>capCheckpoints(c,n)),world:CHAPTERS_PER_WORLD*STAGES_PER_CHAPTER,h,hashes:[]};UNLOCKS.length=0;
      o.hashes.push(progressionHash());for(const [T,k] of [[TRAIN.str,'c0'],[TRAIN.vit,'g'],[BOSS,'hp'],[WORLDS[0],'name'],[MILESTONES,1]]){const was=T[k];T[k]=typeof was==='number'?was*1.1:'x';o.hashes.push(progressionHash());T[k]=was;}
      o.back=progressionHash()===o.hashes[0];return o}""")
    cps, why = r['c'], ' | '.join(w for c in r['c'] for w in c['why'])
    want = [f'Greatsword milestone {m}' for m in (5, 10, 15, 20, 25, 30)] + [f'{p} milestone {m}' for p in ('Hammer', 'Shield') for m in (5, 15, 30)] + ['Forge unlock', 'Skills unlock']
    starts = [c for c in cps if 'world start' in c['why']]
    last = cps[-1]
    check('build sweep: a checkpoint for every world start, mastery milestone and unlock in reach, named by place and reason; milestones out of reach are tested at the last one',
          all(w in why for w in want) and 'Far' not in why and len(starts) == 2 and all(0 <= c['idx'] - s <= 10 for c, s in zip(starts, (10, r['world'] + 10)))
          and starts[1]['place'].startswith('Mars') and all(b['idx'] > a['idx'] for a, b in zip(cps[:-1], cps[1:-1]))
          and last['extra'] and last['why'] == ['not reached by the bot yet: Greatsword milestone 30, Hammer milestone 30, Shield milestone 30']
          and last['mastery'] == {'greatsword': 30, 'blunt': 30, 'shield': 30} and all(c['level'] == c['idx'] + 1 and c['gold'] == c['idx'] * 100 for c in cps)
          and [len(x) for x in r['cap']] == [3, min(6, len(cps))] and all(x[-1]['extra'] for x in r['cap']) and all(w in str(r['cap'][0]) for w in want) and not errors, (cps, r['cap'], errors))
    # Each weapon's own hero: from its own bots, at its furthest point where they didn't get as far (hammers stop at 65)
    own = lambda c, w, far: min(c['idx'], far)
    check("build sweep: every checkpoint has each weapon's own hero, from that weapon's bots only (at their furthest point if they got no further), with that weapon's mastery paths",
          all(c['by']['greatsword']['level'] == own(c, 'greatsword', 75) + 1 and c['by']['blunt']['level'] == own(c, 'blunt', 65) + 1
              and c['by']['blunt']['gold'] == own(c, 'blunt', 65) * 100 and set(c['by']['greatsword']['mastery']) == {'greatsword'}
              and set(c['by']['blunt']['mastery']) == {'blunt', 'shield'} for c in cps)
          and last['by']['blunt']['mastery']['shield'] == 30 and last['by']['greatsword']['mastery']['greatsword'] == 30, [(c['idx'], c['by']) for c in cps])
    sys.path.insert(0, str(ROOT / 'tools'))
    import build_sweep
    base, changed = r['hashes'][0], r['hashes'][1:]
    check('build sweep: changing a progression number or an unlock marks the saved checkpoints as out of date',
          r['back'] and r['h'] != base and base not in changed and not build_sweep.stale({'hash': base}, base) and all(build_sweep.stale({'hash': base}, h) for h in changed + [r['h']])
          and build_sweep.stale(None, base), r['hashes'])
    await page.context.close()


async def test_sweep_smoke(browser):
    page, errors = await sweep_page(browser)
    cps = json.loads(read('tools/checkpoints.json'))['checkpoints']
    r = await page.evaluate("""cp=>makeBuilds(4).map(b=>{const fine=o=>Object.values(o).every(v=>typeof v!=='number'||Number.isFinite(v));setBuild(b,cp);const st=stats(),p=powerBuckets(),w=WEP[S.equip.weapon.kind];
      const start={ok:S.level===heroAt(cp,b.weapon).level&&stageIdx()===cp.idx&&S.equip.weapon.kind===b.weapon,caps:st.crit<=CAPS.crit&&st.block<=CAPS.block&&st.aps<=w.aps*(1+CAPS.aspd)+1e-9,err:Math.abs(p.buckets.reduce((a,x)=>a*x.mult,1)/(p.power/p.anchor)-1)};
      const a=playBuild(b,cp,1),end=stats(),again=JSON.stringify(playBuild(b,cp,1))===JSON.stringify(a);return {id:b.id,...start,fine:fine(st)&&fine(end)&&fine(a)&&fine(a.shares),progress:a.progress,share:Object.values(a.shares).reduce((x,y)=>x+y,0),again}})""", cps[len(cps) // 2])
    bad = [x for x in r if not (x['ok'] and x['caps'] and x['err'] < 1e-9 and x['fine'] and x['progress'] > 0 and abs(x['share'] - 1) < 1e-9 and x['again'])]
    check('build sweep: eight random builds fight for a minute without errors or broken numbers, stay under the caps and get somewhere, the same way every time',
          len(r) == 8 and not bad and not errors, (bad, errors))
    await page.context.close()


# A seeded fight for the pick tests: one weapon, some picks, the given enemies (hp 1e12 and harmless unless set), nothing else spawns.
# Every hit is logged: time, source, damage dealt, which enemy (index), its HP share and stun before the hit. HP is refilled every tick unless keepHp.
PICK_FIGHT = """window.pickFight=o=>{const rnd=Math.random;Math.random=()=>o.rnd??0.99;// 0.99: no crits, blocks or Concussion; 0: all of them
 S=newState();S.sound=false;S.autoSkill=false;R.skills=[];S.level=10;S.equip.weapon=makeItem(o.weapon,10,0);S.picks={greatsword:{},shield:{},blunt:{},...o.picks};
 for(const p in S.mastery)S.mastery[p].lvl=30;setIdx(o.boss?STAGES_PER_CHAPTER-1:5);R.enemies=[];Object.assign(R.hero,{attacks:0,hits:0,blocks:0,fortT:0,immune:0,atkCd:0,focusOn:null});
 const h=R.hero,E=o.foes.map(f=>{spawnEnemy(!!f.boss,h.x+(f.dx??20),h.y+(f.dy??0),f.role||'grunt',!!f.elite);const e=R.enemies[R.enemies.length-1];if(f.champ)e.champ=true;
  e.hp=e.max=f.hp??1e9;if(f.left)e.hp=e.max*f.left;e.dmg=f.dmg??0;if(f.still)e.spd=0;return e;});
 const log=[],real=hit,st=stats();let t=0,most=0;
 hit=(e,d,x={})=>{const h0=e.hp,l={t:+t.toFixed(2),src:x.src||'main',i:E.indexOf(e),left:e.hp/e.max,stun:e.stun};real(e,d,x);log.push({...l,d:h0-e.hp});};
 try{for(;t<o.secs-1e-9;t+=0.05){R.spawnT=R.eventT=R.bossT=1e9;R.queue=[];R.bossSpawned=true;if(!o.keepHp)h.hp=st.hp;o.tick?.(t,E);update(0.05);
   most=Math.max(most,...E.map(e=>e.bleeds.length));}}
 finally{hit=real;Math.random=rnd;}
 return {log,dmg:st.dmg,critMult:st.critMult,most,hp:h.hp,maxHp:st.hp,mom:R.mom,frenzy:R.frenzy};};"""
near = lambda a, b: abs(a / b - 1) < 1e-6  # damage is read back from HP, which rounds


async def test_picks(browser):
    page, errors = await open_game(browser, STILL + PICK_FIGHT)
    await page.evaluate("update0=update")
    P = await page.evaluate("PICK")  # the tests follow the tuning numbers
    main = lambda r, i=0: [x for x in r['log'] if x['src'] == 'main' and x['i'] == i]
    # Focus: its bonus from the first attack that comes its delay after the first one on this target
    r = await page.evaluate("pickFight({weapon:'greatsword',picks:{greatsword:{5:'focus'}},foes:[{}],secs:5})")
    m = main(r)
    t0 = m[0]['t']
    F = P['focus']
    check(f"picks: Focus adds {F['dmg']:.0%} once the hero has hit the same target for {F['after']} s, not before",
          len(m) > 4 and all(near(x['d'], r['dmg'] * (1 + F['dmg'] if x['t'] - t0 >= F['after'] - 1e-6 else 1)) for x in m)
          and any(x['t'] - t0 < F['after'] for x in m) and any(x['t'] - t0 >= F['after'] for x in m), m)
    # Giant Slayer: +50% on a boss above half HP, +25% below; nothing on a normal enemy
    r = await page.evaluate("pickFight({weapon:'greatsword',picks:{greatsword:{10:'giant'}},foes:[{boss:true,hp:2e3,left:.6}],secs:30})")
    g = await page.evaluate("pickFight({weapon:'greatsword',picks:{greatsword:{10:'giant'}},foes:[{}],secs:3})")
    m, G = main(r), P['giant']
    check(f"picks: Giant Slayer is +{G['high']:.0%} on a boss above half HP, +{G['boss']:.0%} below it, and nothing on a normal enemy",
          all(near(x['d'], r['dmg'] * (1 + (G['high'] if x['left'] > G['at'] else G['boss']))) for x in m) and any(x['left'] > G['at'] for x in m) and any(x['left'] <= G['at'] for x in m)
          and all(near(x['d'], g['dmg']) for x in main(g)), m)
    # Bleed: every hit a crit; stacks reach 3 and never more; each stack bleeds 60% of its hit over 3 s
    r = await page.evaluate("""(()=>{const o=pickFight({weapon:'greatsword',picks:{greatsword:{15:'bleed'}},foes:[{}],secs:6,rnd:0});
      const e=R.enemies[0];o.last=e.bleeds.map(b=>b.dps);return o})()""")
    m = main(r)
    B = P['bleed']
    check(f"picks: Bleed stacks up to {B['max']} times and no more, {B['pct']:.0%} of the hit over {B['dur']} s each",
          r['most'] == B['max'] and len(m) > 6 and near(r['last'][-1], m[-1]['d'] * B['pct'] / B['dur']) and sum(x['d'] for x in r['log'] if x['src'] == 'bleed') > 0, (r['most'], r['last'], m[-1]))
    # Guardbreaker: every Nth attack multiplies and stuns (normal enemies and bosses)
    GB = P['guardbreak']
    for boss in (False, True):
        r = await page.evaluate("b=>pickFight({weapon:'greatsword',picks:{greatsword:{25:'guardbreak'}},foes:[{boss:b}],secs:9})", boss)
        m = main(r)
        ok = len(m) >= 10 and all(near(x['d'], r['dmg'] * (GB['mult'] if (k + 1) % GB['every'] == 0 else 1)) for k, x in enumerate(m))
        stuns = await page.evaluate("b=>{const o=pickFight({weapon:'greatsword',picks:{greatsword:{25:'guardbreak'}},foes:[{boss:b}],secs:0.05});R.hero.attacks=PICK.guardbreak.every-1;const e=R.enemies[0];e.stun=0;attack(e,stats());return e.stun}", boss)
        check(f"picks: Guardbreaker deals ×{GB['mult']} on every {GB['every']}th attack and stuns {GB['stun']} s ({'boss' if boss else 'normal enemy'})", ok and abs(stuns - GB['stun']) < 1e-9, (stuns, [x['d'] / r['dmg'] for x in m]))
    # Executioner: a boss under its threshold takes more from main attacks; a normal enemy under its threshold dies to the next hit
    X = P['exec']
    r = await page.evaluate("pickFight({weapon:'greatsword',picks:{greatsword:{30:'exec'}},foes:[{boss:true,hp:3e3,left:.6}],secs:30})")
    n = await page.evaluate("(()=>{const o=pickFight({weapon:'greatsword',picks:{greatsword:{30:'exec'}},foes:[{hp:1e6,left:.1}],secs:1});return {...o,dead:R.enemies.length===0||R.enemies[0].dead}})()")
    m = main(r)
    check(f"picks: Executioner adds {X['dmg']:.0%} to main attacks on a boss under {X['boss']:.0%} HP (none above), and kills a normal enemy under {X['below']:.0%}",
          all(near(x['d'], r['dmg'] * (1 + X['dmg'] if x['left'] < X['boss'] else 1)) for x in m) and any(x['left'] < X['boss'] for x in m) and any(x['left'] >= X['boss'] for x in m)
          and n['dead'] and main(n)[0]['d'] >= 1e5, m)
    # Shockwave: every Nth hammer hit also strikes the enemies near the target (Cleave's radius) for a share of that hit, never one further away
    W = P['shockwave']
    r = await page.evaluate("""pickFight({weapon:'blunt',picks:{blunt:{30:'shockwave'}},secs:12,
      foes:[{hp:1e10,still:true,dx:40},{still:true,dx:40,dy:25},{still:true,dx:40,dy:-25},{still:true,dx:40+CLEAVE_R+20}]})""")
    m, sw = main(r), [x for x in r['log'] if x['src'] == 'shockwave']
    hit_t = {x['t'] for x in sw}
    check(f"picks: Shockwave hits the enemies near the target for {W['pct']:.0%} on every {W['every']}th hit, and no one further away",
          len(m) >= 2 * W['every'] and len(sw) == 2 * (len(m) // W['every']) and {x['i'] for x in sw} == {1, 2} and all(near(x['d'], r['dmg'] * W['pct']) for x in sw)
          and hit_t == {x['t'] for k, x in enumerate(m) if (k + 1) % W['every'] == 0}, (len(m), sw))
    # Shield Bash: +20% only while its own stun lasts; another stun (a hammer's) gives nothing
    r = await page.evaluate("""(()=>{pickFight({weapon:'blunt',picks:{shield:{15:'bash'}},foes:[{},{role:'brute'}],secs:0.05});const [e,b]=R.enemies,o={},rnd=Math.random;
      const dealt=x=>{const h0=x.hp;hit(x,100,{quiet:true});return h0-x.hp;};
      stunEnemy(e,1);o.other=dealt(e);e.stun=0;Math.random=()=>0;damageHero(e);damageHero(b);Math.random=rnd;o.stun=e.stun;o.bash=dealt(e);o.bruteT=b.bashT;
      for(let k=0;k<Math.ceil(PICK.bash.stun/0.05)+1;k++){R.hero.hp=stats().hp;for(const x of R.enemies)x.dmg=0;update0(0.05);}o.after=dealt(e);o.stunAfter=e.stun;return o})()""")
    BS = P['bash']
    check(f"picks: Shield Bash stuns {BS['stun']} s and adds {BS['dmg']:.0%} only while its own stun lasts, not on other stuns",
          r['other'] == 100 and abs(r['stun'] - BS['stun']) < 1e-9 and abs(r['bash'] - 100 * (1 + BS['dmg'])) < 1e-9 and r['after'] == 100 and abs(r['bruteT'] - BS['stun'] / 2) < 1e-9, r)
    # Kill-based picks: one stack (and one heal) per 1.5 s of hitting a boss; nothing from hitting a normal enemy that doesn't die
    r = await page.evaluate("""(()=>{let heals=0,last=null;const o=pickFight({weapon:'greatsword',picks:{greatsword:{10:'momentum',15:'lifeKill',25:'frenzy'}},foes:[{boss:true,dx:30}],secs:7.4,keepHp:true,
      tick:(t,E)=>{const h=R.hero;if(t===0)h.hp=1;if(last!==null&&h.hp-last>stats().hp*0.02)heals++;last=h.hp;}});return {...o,heals}})()""")
    n = await page.evaluate("pickFight({weapon:'greatsword',picks:{greatsword:{10:'momentum',25:'frenzy'}},foes:[{dx:30}],secs:4})")
    check('picks: Momentum, Bloodthirst and Blood Frenzy gain one stack per 1.5 s of hitting a boss (4 in 7.4 s), none from a normal enemy that lives',
          r['frenzy'] == 4 and r['mom'] == 4 and r['heals'] == 4 and n['frenzy'] == 0 and n['mom'] == 0, (r['frenzy'], r['mom'], r['heals'], n['frenzy']))
    # Hammer damage, the pick texts and the Horde / Hunter order
    t = await page.evaluate("""({mult:WEP.blunt.mult,ids:Object.fromEntries(Object.keys(MUT).map(p=>[p,Object.fromEntries(msFor(p).map(ms=>[ms,MUT[p][ms].map(o=>o[0])]))])),
      gone:['gsSpeed','heavy','knock'].filter(id=>Object.values(MUT).some(p=>Object.values(p).some(l=>l.some(o=>o[0]===id))))})""")
    check('picks: the Hammer deals ×1.60; weapon milestones list Horde then Hunter; Swiftness, Heavy Edge and Knockback are gone',
          t['mult'] == 1.6 and t['ids']['greatsword'] == {'5': ['cleave', 'focus'], '10': ['momentum', 'giant'], '15': ['lifeKill', 'bleed'], '20': ['ironwill', 'secondwind'],
                                                          '25': ['frenzy', 'guardbreak'], '30': ['whirl', 'exec']}
          and t['ids']['blunt'] == {'5': ['quake', 'sunder'], '15': ['stun', 'punish'], '30': ['shockwave', 'crusher']} and not t['gone'] and not errors, (t, errors))
    await page.context.close()


async def test_v12_migrates_to_v13(browser):
    """A v0.4.995 save (v12) with each removed or moved pick: those milestones open again, everything else stays, and a toast says so once."""
    save = save_v5(25, 20, now(), gold=50)
    save.update({'v': 12, 'seenNotes': '0.4.995', 'bagRows': 1, 'sound': False, 'volume': 0.3, 'fx': False,
                 'mastery': {'greatsword': {'lvl': 30, 'xp': 0}, 'shield': {'lvl': 30, 'xp': 0}, 'blunt': {'lvl': 30, 'xp': 0}},
                 'picks': {'greatsword': {'5': 'gsSpeed', '10': 'heavy', '15': 'bleed', '20': 'ironwill'}, 'shield': {'5': 'shHp', '15': 'thorns', '30': 'bulwark'},
                           'blunt': {'5': 'knock', '15': 'stun', '30': 'quake'}}})
    page, errors = await open_game(browser, seed(save))
    st = await page.evaluate("({v:S.v,picks:S.picks,fx:S.fx,best:S.best,rows:S.bagRows,toast:document.getElementById('toasts').innerText,reset:pickReset})")
    await open_mastery(page)
    await page.wait_for_timeout(150)
    rows = await page.evaluate("[...document.querySelectorAll('.mrow')].map(r=>r.dataset.ms+':'+r.className.replace('mrow ',''))")
    check('v12 save migrates to v13: removed picks (Swiftness, Heavy Edge, Knockback) and Earthquake at 30 are cleared, the rest kept, one toast',
          st['v'] == SAVE_V and st['picks'] == {'greatsword': {'15': 'bleed', '20': 'ironwill'}, 'shield': {'5': 'shHp', '15': 'thorns', '30': 'bulwark'}, 'blunt': {'15': 'stun'}}
          and st['fx'] is False and st['best'] == 25 and st['rows'] == 1 and not st['reset']
          and st['toast'].count('Mastery changed: choose your picks again at the highlighted milestones.') == 1
          and rows[:3] == ['5:ready', '10:ready', '15:done'] and not errors, (st, rows, errors))
    await page.context.close()
    keep = save_v5(5, 5, now())
    keep.update({'v': 12, 'seenNotes': '0.4.995', 'picks': {'greatsword': {'5': 'cleave'}, 'shield': {}, 'blunt': {'5': 'sunder'}}})
    page, errors = await open_game(browser, seed(keep))
    st = await page.evaluate("({v:S.v,picks:S.picks,toast:document.getElementById('toasts').innerText})")
    check('v12 save without removed picks: nothing cleared, no toast', st['v'] == SAVE_V and st['picks']['greatsword'] == {'5': 'cleave'} and st['picks']['blunt'] == {'5': 'sunder'}
          and 'Mastery changed' not in st['toast'] and not errors, (st, errors))
    await page.context.close()


async def test_sweep_boss(browser):
    page, errors = await sweep_page(browser)
    cps = json.loads(read('tools/checkpoints.json'))['checkpoints']
    r = await page.evaluate("""cp=>makeBuilds(2).map(b=>{const t=bossBench(b,cp);return {id:b.id,t,again:bossBench(b,cp)===t,adds:R.enemies.filter(e=>!e.boss).length}})""", cps[0])
    ch = await page.evaluate("""cp=>makeBuilds(2).map(b=>{const t=champBench(b,cp);return {t,again:champBench(b,cp)===t,stage:stageIdx(),others:R.enemies.filter(e=>!e.champ).length}})""", cps[0])
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / 'sweep.json'
        p = await asyncio.create_subprocess_exec(sys.executable, str(ROOT / 'tools/build_sweep.py'), '--quick', '--minutes', '0.2', '--no-calibrate', '--json', str(out),
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        text = (await p.communicate())[0].decode('utf-8', 'replace')
        j = json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
    # A build that clears no normal stage in its run (in 15 s at Mars 2 most don't) gets the time a whole stage would take at its pace, not "none"
    slow = await page.evaluate("cp=>makeBuilds(2).map(b=>{const r=playBuild(b,cp,0.25);return {p:r.progress,t:r.stageT}})", next(c for c in cps if c['place'] == 'Mars 2'))
    check('build sweep: a build that clears no normal stage gets its stage time from its pace (run time ÷ the part of the stage it did)',
          sum(0 < x['p'] < 1 for x in slow) >= 2 and all(x['t'] is not None and abs(x['t'] - 15 / x['p']) < 1e-6 for x in slow if x['p'] < 1), slow)
    check('build sweep: each build fights its chapter boss and its champion alone for up to 60 s, the same way every time; the report shows boss × and champ × per pick, the pairs with chapter time and walls, and their targets, also in the JSON',
          len(r) == 4 and all(0 < x['t'] < 1e9 and x['again'] and x['adds'] == 0 for x in r) and p.returncode == 0 and '/ boss ' in text and '/ champ ' in text and 'Pair targets:' in text
          and len(ch) == 4 and len({x['t'] for x in ch}) > 1 and all(0 < x['t'] < 1e4 and x['again'] and x['stage'] % 10 == 4 and x['others'] == 0 for x in ch)
          and 'chapter ×' in text and 'champ ×' in text and 'walls ' in text and all(x['result']['boss'] > 0 and x['result']['champ'] > 0 and 'stageT' in x['result'] for x in j.get('rows', []))
          and j.get('pairs') and all('chapter' in x and 'walls' in x and 'champ' in x for x in j['pairs']) and not errors, (r, ch, text[-600:], errors))
    # Chapter time = 8 normal stages + the champion + the boss; a build is walled by a boss over 60 s or a champion over its 20 s
    sys.path.insert(0, str(ROOT / 'tools'))
    import build_sweep
    cfg = {'wall': 60, 'champTime': 20}
    check('build sweep: chapter time is 8 × the normal stage + the champion + the boss; a champion over 20 s is a wall like a boss over 60 s',
          build_sweep.chapter_time({'stageT': 10, 'champ': 15, 'boss': 40}, 60) == 135 and build_sweep.walled({'boss': 61, 'champ': 5}, cfg)
          and build_sweep.walled({'boss': 30, 'champ': 21}, cfg) and not build_sweep.walled({'boss': 60, 'champ': 20}, cfg))
    await page.context.close()


async def test_reload_guard(browser):
    calls = [t.__name__ for t in TESTS if 'page.reload(' in inspect.getsource(t) and 'served(' not in inspect.getsource(t)]
    check('tests: every reload goes through reload(), on a web address (a page opened from disk can come back with empty storage)', not calls, calls)


LOST = """async()=>{const raf=()=>new Promise(r=>requestAnimationFrame(r)),blank=k=>k.getContext('2d').clearRect(0,0,9999,9999);
  const hash=k=>{const d=k.getContext('2d').getImageData(0,0,k.width,k.height).data;let h=0,a=0;for(let i=0;i<d.length;i++){h=(h*31+d[i])|0;if(i%4===3)a+=d[i];}return a?h:0;};
  const o={};await raf();const bg=arenaImage(),h0=hash(bg);o.painted=h0!==0;
  blank(bg);o.blanked=hash(arenaImage())===0;document.dispatchEvent(new Event('visibilitychange'));await raf();o.visible=hash(arenaImage())===h0;
  blank(arenaImage());dispatchEvent(new Event('pageshow'));await raf();o.pageshow=hash(arenaImage())===h0;
  const lost=arenaImage();blank(lost);lost.getContext('2d').isContextLost=()=>true;await raf();o.lostCtx=arenaImage()!==lost&&hash(arenaImage())===h0;
  blank(arenaImage());arenaImage().dispatchEvent(new Event('contextrestored'));await raf();o.restored=hash(arenaImage())===h0;
  // no trails: the cache stays blank, the canvas holds a magenta 'last frame', one draw() must cover all of it
  blank(arenaImage());cx.setTransform(1,0,0,1,0,0);cx.fillStyle='#ff00ff';cx.fillRect(0,0,cv.width,cv.height);draw();
  const d=cx.getImageData(0,0,cv.width,cv.height).data;let m=0;for(let i=0;i<d.length;i+=4)if(d[i]===255&&d[i+1]===0&&d[i+2]===255)m++;o.trail=m;
  // a sprite's flash copy
  const sp=SPR[SPRITES.hero[heroSheet(S.equip.weapon.kind)].file],hs=hash(sp.white);o.spritePainted=hs!==0;
  blank(sp.white);document.dispatchEvent(new Event('visibilitychange'));o.spriteVisible=hash(sp.white)===hs;
  blank(sp.white);sp.white.dispatchEvent(new Event('contextrestored'));o.spriteRestored=hash(sp.white)===hs;
  const w=sp.white;blank(w);w.getContext('2d').isContextLost=()=>true;await raf();o.spriteLost=sp.white!==w&&hash(sp.white)===hs;
  // a damage number
  fxText(50,50,'123','#fff');const f=R.fx[R.fx.length-1],b=numImage(f,VIEW);o.numPainted=hash(b.cv)!==0;
  blank(b.cv);document.dispatchEvent(new Event('visibilitychange'));const b2=numImage(f,VIEW);o.numVisible=hash(b2.cv)!==0;
  blank(b2.cv);b2.cv.getContext('2d').isContextLost=()=>true;const b3=numImage(f,VIEW);o.numLost=b3!==b2&&hash(b3.cv)!==0;
  return o;}"""


async def test_lost_canvas(browser):
    page, errors = await open_game(browser, web=True)  # from disk the sprites would taint the canvas, and its pixels couldn't be read
    await page.wait_for_function("Object.values(SPR).every(o=>o.white||o.bad)")
    r = await page.evaluate(LOST)
    check('lost canvases: a blanked arena comes back within one frame of returning to the app (visibilitychange, pageshow), '
          'and when its canvas is lost or restored', all(r[k] for k in ('painted', 'blanked', 'visible', 'pageshow', 'lostCtx', 'restored')) and not errors, (r, errors))
    check('lost canvases: with the arena picture blank, no pixel of the previous frame survives a draw', r['trail'] == 0, r)
    check('lost canvases: sprite flash copies and damage numbers are drawn again from their source',
          all(r[k] for k in ('spritePainted', 'spriteVisible', 'spriteRestored', 'spriteLost', 'numPainted', 'numVisible', 'numLost')), r)
    await page.context.close()


async def test_elites(browser):
    page, errors = await open_game(browser, STILL + PICK_FIGHT)
    E = await page.evaluate('ELITE')
    # Multipliers: HP ×6 (×10 from idx 70), damage, size and speed; the same random numbers as a normal one of its role otherwise
    r = await page.evaluate("""()=>[30,70].flatMap(i=>['grunt','brute'].map(role=>{S.best=99;setIdx(i);const two=[false,true].map(el=>{seedRnd(9);spawnEnemy(false,100,200,role,el);return R.enemies.at(-1)});
      const [n,e]=two;return {i,role,hp:e.max/n.max,dmg:e.dmg/n.dmg,r:e.r/n.r,spd:e.spd/n.spd,elite:e.elite===true&&!('elite' in n)}}))""")
    check('elites: HP ×6 (×10 from stage index 70), damage ×1.5, size ×1.4 and speed ×0.9 against a normal enemy of the same role',
          all(near(x['hp'], E['hpLate'] if x['i'] >= E['lateFrom'] else E['hp']) and near(x['dmg'], E['dmg']) and near(x['r'], E['size']) and near(x['spd'], E['spd']) and x['elite'] for x in r), r)
    # Rewards ×6 (×10): gold and XP; drop chance ×6 at the same random roll; stuns last half as long (brutes no less than half)
    r = await page.evaluate("""()=>{const out=[],ax=addXp;let xp=0;addXp=a=>{xp=a;};
      for(const i of [30,75]){S.best=99;setIdx(i);for(const el of [false,true]){spawnEnemy(false,100,200,'grunt',el);const e=R.enemies.at(-1),g=S.gold,rnd=Math.random;Math.random=()=>0.99;kill(e,{});Math.random=rnd;out.push([S.gold-g,xp]);}}
      addXp=ax;
      const drops=[false,true].map(el=>{setIdx(30);let n=0;const d=dropItem;dropItem=()=>{n++;};const rnd=Math.random;Math.random=()=>DROP_CHANCE*5;spawnEnemy(false,100,200,'grunt',el);kill(R.enemies.at(-1),{});Math.random=rnd;dropItem=d;return n;});
      setIdx(30);for(const role of ['grunt','brute'])spawnEnemy(false,100,200,role,true);const [g,b]=R.enemies.slice(-2);stunEnemy(g,1);stunEnemy(b,1);
      return {out,drops,stun:[g.stun,b.stun]}}""")
    o = r['out']
    check('elites: gold and XP ×6 (×10 late), and the drop chance ×6; stuns on them last half as long',
          near(o[1][0] / o[0][0], E['hp']) and near(o[1][1] / o[0][1], E['hp']) and near(o[3][0] / o[2][0], E['hpLate']) and near(o[3][1] / o[2][1], E['hpLate'])
          and r['drops'] == [0, 1] and r['stun'] == [0.5, 0.5], r)
    # Two rarity rolls, the better kept: seeded, the lucky roll equals the better of two plain rolls with the same numbers; an elite's drop uses it
    r = await page.evaluate("""()=>{const out=[];setIdx(30);for(let s=1;s<=300;s++){seedRnd(s);const a=rollRarity(false),b=rollRarity(false);seedRnd(s);const e=rollRarity(true);
        if(e!==Math.max(a,b))out.push([s,a,b,e]);}
      const luck=[false,true].map(el=>{let l=null;const d=dropItem;dropItem=(i,boss)=>{l=boss;};spawnEnemy(false,100,200,'grunt',el);const rnd=Math.random;Math.random=()=>0;kill(R.enemies.at(-1),{});Math.random=rnd;dropItem=d;return l;});
      return {bad:out,luck}}""")
    check('elites: their drops roll rarity twice and keep the better roll (seeded)', not r['bad'] and r['luck'] == [False, True], r)
    # Hunter picks: Giant Slayer and Executioner treat elites as bosses (no execute below 25%, +80% under 35%)
    P = await page.evaluate('PICK')
    G, X = P['giant'], P['exec']
    main = lambda r, i=0: [x for x in r['log'] if x['src'] == 'main' and x['i'] == i]
    g = await page.evaluate("pickFight({weapon:'greatsword',picks:{greatsword:{10:'giant'}},foes:[{elite:true,hp:2e3,left:.6}],secs:30})")
    x = await page.evaluate("pickFight({weapon:'greatsword',picks:{greatsword:{30:'exec'}},foes:[{elite:true,hp:3e3,left:.35}],secs:30})")
    low = await page.evaluate("(()=>{const o=pickFight({weapon:'greatsword',picks:{greatsword:{30:'exec'}},foes:[{elite:true,hp:1e6,left:.1}],secs:1});return {...o,alive:!R.enemies[0].dead}})()")
    m, mx = main(g), main(x)
    check('elites: Giant Slayer and Executioner treat them as bosses (no execute below 25%; +80% under 35%)',
          all(near(z['d'], g['dmg'] * (1 + (G['high'] if z['left'] > G['at'] else G['boss']))) for z in m) and any(z['left'] <= G['at'] for z in m)
          and all(near(z['d'], x['dmg'] * (1 + X['dmg'] if z['left'] < X['boss'] else 1)) for z in mx) and any(z['left'] < X['boss'] for z in mx)
          and low['alive'] and all(near(z['d'], low['dmg'] * (1 + X['dmg'])) for z in main(low)), (m[:3], mx[:3], main(low)[:2]))
    # Kill-based picks: one stack per 1.5 s of hitting an elite or a champion, as on a boss
    r = await page.evaluate("""['elite','champ'].map(k=>pickFight({weapon:'greatsword',picks:{greatsword:{10:'momentum',15:'lifeKill',25:'frenzy'}},foes:[{[k]:true}],secs:7.4}))""")
    check('elites and champions: Momentum, Bloodthirst and Blood Frenzy gain one stack per 1.5 s of hitting them (4 in 7.4 s)',
          all(x['frenzy'] == 4 and x['mom'] == 4 for x in r), [(x['mom'], x['frenzy']) for x in r])
    await page.context.close()


async def test_elite_pack(browser):
    page, errors = await open_game(browser, STILL)
    # Count by chapter, escorts of the same role, from one edge, together; never before index 10
    r = await page.evaluate("""()=>{const o={bad:[],n:{}};S.autoPush=false;S.best=99;seedRnd(3);
      for(const i of [12,33,61,75])for(let k=0;k<60;k++){setIdx(i);const P=rollEvent({key:'elite',budget:4},999,30,false),el=P.spots.filter(s=>s.elite),es=P.spots.filter(s=>!s.elite),ch=chap(i)+1;
        const [lo,hi]=ch>=7?[2,3]:ch>=4?[1,2]:[1,1];(o.n[i]??=new Set()).add(el.length);
        if(el.length<lo||el.length>hi||es.length<2||es.length>3||new Set(P.spots.map(s=>s.role)).size!==1||P.t!==0)o.bad.push([i,el.length,es.length]);}
      for(const i in o.n)o.n[i]=[...o.n[i]].sort();
      // no room: escorts go first; it waits when not even one elite fits, then comes late with one
      setIdx(33);const te=threatOf({role:'grunt',elite:true}),tn=threatOf({role:'grunt'});
      const others=['rusher','brute','swarmer'].map(k=>[k,ENEMY_ROLES[k].from]);for(const [k] of others)ENEMY_ROLES[k].from=999;o.room=[rollEvent({key:'elite',budget:4},te+tn+0.01,30,false),rollEvent({key:'elite',budget:4},te-1,30,false),rollEvent({key:'elite',budget:4},te-1,30,true),rollEvent({key:'elite',budget:4},999,0,true)]
        .map(P=>P&&[P.spots.filter(s=>s.elite).length,P.spots.filter(s=>!s.elite).length]);for(const [k,f] of others)ENEMY_ROLES[k].from=f;
      // at least one per stage from index 10 (forced at 60% of the meter), none before; the director brings them in
      o.per=[5,12,25,47].map(i=>{seedRnd(i);setIdx(i);S.equip.weapon.main=10;S.equip.weapon.main*=enemyHp(i)*1.5/stats().dmg;let n=0;const was=spawnEnemy;spawnEnemy=(...a)=>{if(a[4])n++;was(...a);};
        for(let t=0;t<6000&&!R.clear;t++){R.hero.immune=9;update(.05);}spawnEnemy=was;return n;});
      setIdx(45);R.eventT=99;R.threat=17.9;direct(.05);o.notYet=R.elitePack;R.threat=18;direct(.05);o.forced=R.elitePack;setIdx(5);R.eventT=99;R.threat=25;direct(.05);o.early=R.elitePack;return o}""")
    check('elite pack: 1 elite from chapter 2, 1-2 from chapter 4, 2-3 from chapter 7, with 2-3 escorts of the same role, all at once',
          not r['bad'] and r['n'] == {'12': [1], '33': [1, 2], '61': [2, 3], '75': [2, 3]}, r)
    check('elite pack: escorts are dropped first when there is no room; it waits when not even one elite fits, then comes late with one; none before index 10, at least one per stage from 10 (at 60% of the meter at the latest)',
          r['room'][0][0] == 1 and r['room'][0][1] <= 1 and r['room'][1] is None and r['room'][2] == [1, 0] and r['room'][3] is None
          and r['per'][0] == 0 and all(x >= 1 for x in r['per'][1:]) and not r['notYet'] and r['forced'] and not r['early'] and not errors, (r, errors))
    await page.context.close()


async def test_champion(browser):
    page, errors = await open_game(browser, STILL)
    LOOK = "({banner:!document.getElementById('champin').hidden,bar:!document.getElementById('bossui').hidden,name:document.getElementById('bossname').textContent,time:document.getElementById('bosstime').textContent,champ:document.getElementById('bossui').classList.contains('champ')})"
    # Only on stage 5, when the meter fills: the director rests, the banner shows, then it walks in from the far edge
    r = await page.evaluate("""()=>{const o={};S.autoPush=false;S.best=99;S.equip.weapon.main=1e-9;
      const fill=i=>{setIdx(i);R.threat=STAGE_THREAT-0.5;spawnEnemy(false,100,200,'grunt');R.live=true;kill(R.enemies.at(-1),{});R.live=false;};
      fill(33);o.other=[!!R.champ,R.clear];fill(34);o.five=[!!R.champ,R.clear];
      for(let k=0;k<10;k++)spawnEnemy(false,30+k*15,200,'grunt');const n=R.enemies.filter(e=>!e.dead).length;o.banner=!document.getElementById('champin').hidden;
      let t=0,spawned=0;const was=spawnEnemy;spawnEnemy=(...a)=>{spawned++;was(...a);};
      while(!R.champ.e&&t<5){R.hero.immune=9;update(.05);t+=.05;}spawnEnemy=was;const c=R.champ.e;
      o.walk=+t.toFixed(2);o.kept=R.enemies.filter(e=>!e.champ).length===n;o.spawned=spawned;
      o.stats=[c.max/enemyHp(34),c.dmg/enemyDmg(34),c.spd,c.r/ENEMY_ROLES.brute.r,c.role];o.far=Math.hypot(c.x-R.hero.x,c.y-R.hero.y)>80;
      for(let k=0;k<98;k++){R.hero.immune=9;update(.05);}o.more=R.enemies.length-n-1;updateHud();o.look="""+LOOK+""";return o}""")
    check('champion: only on stage 5 when the meter fills; spawning stops, the enemies on screen stay; a banner, then it walks in from the far edge; its bar and timer show',
          r['other'] == [False, True] and r['five'] == [True, False] and r['banner'] and abs(r['walk'] - 1.2) < .06 and r['kept'] and r['spawned'] == 0 and r['more'] == 0 and r['far']
          and near(r['stats'][0], 12) and near(r['stats'][1], 1.2) and r['stats'][2] == 24 and near(r['stats'][3], 1.3) and r['stats'][4] == 'brute'
          and r['look']['bar'] and r['look']['champ'] and r['look']['name'] == 'Champion' and r['look']['time'] == '0:16' and not errors, (r, errors))
    # Win: the stage clears, exactly one item (rarity rolled twice), 12 grunts' gold and XP
    r = await page.evaluate("""()=>{const o={};S.autoPush=true;S.best=99;S.autoSalvR=[false,false,false,false];setIdx(34);R.champ={t:0,e:null};update(.05);const c=R.champ.e,g=S.gold,n=S.inv.length;let luck=null;
      const d=dropItem;dropItem=(i,boss,...a)=>{luck=boss;d(i,boss,...a);};const st=stats();kill(c,{});dropItem=d;o.gold=(S.gold-g)/goldFor(34);o.items=S.inv.length-n;o.luck=luck;
      o.clear=R.clear;endStage();o.next=stageIdx();return o}""")
    check('champion: a win clears the stage, drops exactly one item (rarity rolled twice) and pays 12 grunts of gold',
          near(r['gold'], 12) and r['items'] == 1 and r['luck'] is True and r['clear'] and r['next'] == 35 and not errors, r)
    # Timeout: the meter resets and stage 5 starts over, also on a new stage (no fall-back). A death falls back as usual.
    r = await page.evaluate("""()=>{const o={};S.autoPush=true;S.best=33;S.equip.weapon.main=1e-9;setIdx(34);R.threat=STAGE_THREAT;R.champ={t:0,e:null};
      let t=0;while(t<25&&R.champ){R.hero.immune=9;R.hero.hp=stats().hp;update(.05);t+=.05;}o.up=[+t.toFixed(1),stageIdx(),!!R.champ?.e,S.autoPush,enrageMult(R.champ.e)];
      setIdx(34);R.champ={t:0,e:null};update(.05);R.death=true;endStage();o.death=[stageIdx(),S.autoPush];
      S.best=60;S.autoPush=true;setIdx(34);R.champ={t:0,e:null};update(.05);R.death=true;endStage();o.farmDeath=[stageIdx()];return o}""")
    check('champion: past its 20 s it enrages (×1.5 at once, +0.5 every 5 s) and the fight goes on; a death falls back as usual',
          r['up'] == [25, 34, True, True, 1.5] and r['death'] == [33, False] and r['farmDeath'] == [34] and not errors, r)
    await page.context.close()


async def test_bleed_ticks(browser):
    page, errors = await open_game(browser, STILL + PICK_FIGHT)
    # Bleed every crit, then no more crits: per second one small dark-red number per enemy, the sum of all its stacks that second
    r = await page.evaluate("""fx=>{S.fx=fx;const o=pickFight({weapon:'greatsword',picks:{greatsword:{15:'bleed'}},foes:[{dx:20},{dx:-20,dy:10}],secs:.05,rnd:0});
      const E=[...R.enemies];for(const e of E){e.bleeds=[{dps:30,t:3},{dps:12,t:1.5}];e.bleedSum=e.bleedT=0;}S.fx=fx;R.fx=[];R.hero.atkCd=99;
      const nums=[],seen=new Set();for(let t=0;t<4;t+=.05){R.hero.atkCd=99;R.hero.hp=stats().hp;update(.05);for(const f of R.fx)if(f.k==='t'&&f.small&&!seen.has(f)){seen.add(f);nums.push([+t.toFixed(2),f.t,f.c]);}}
      return {nums,col:FX_COL.bleed}}""", True)
    off = await page.evaluate("""fx=>{const o=pickFight({weapon:'greatsword',picks:{greatsword:{15:'bleed'}},foes:[{}],secs:.05,rnd:0});const e=R.enemies[0];e.bleeds=[{dps:30,t:3}];S.fx=false;R.fx=[];
      for(let t=0;t<4;t+=.05){R.hero.atkCd=99;update(.05);}return R.fx.filter(f=>f.small).length}""", False)
    n = r['nums']
    # Each enemy: 1 s → 30 + 12 = 42; 2 s → 30 + 6 = 36; 3 s → 30; then nothing
    want = sorted(['42', '42', '36', '36', '30', '30'])
    check('bleed ticks: one small dark-red number per bleeding enemy per second, the bleed damage of that second (all stacks summed); none with Screen effects off',
          sorted(x[1] for x in n) == want and all(x[2] == r['col'] for x in n) and off == 0 and not errors, (n, off, errors))
    await page.context.close()


BACKUP = KEY + '_backup'


# Real v15 saves, made by v0.4.9991 (a two-hander and a one-hander with a shield), for the v0.5.0 migration test. lastSave is set when used.
V15_SAVES = {
    'greatsword': json.loads("{\"v\":15,\"build\":\"0.4.9991\",\"sound\":true,\"volume\":0.6,\"fx\":true,\"seenNotes\":\"0.4.9991\",\"gold\":121.92699999999991,\"level\":34,\"xp\":7.5520000000000715,\"chapter\":5,\"stage\":6,\"best\":45,\"autoPush\":true,\"training\":{\"str\":0,\"vit\":0,\"haste\":0,\"prec\":0,\"fer\":0},\"autoSalv\":0,\"bagRows\":0,\"test\":false,\"mastery\":{\"greatsword\":{\"lvl\":3,\"xp\":78.46611346974503},\"shield\":{\"lvl\":0,\"xp\":0},\"blunt\":{\"lvl\":0,\"xp\":0}},\"picks\":{\"greatsword\":{},\"shield\":{},\"blunt\":{}},\"bossDay\":{\"d\":\"\",\"c\":{}},\"equip\":{\"weapon\":{\"id\":\"wsa4ykn6\",\"kind\":\"greatsword\",\"ilvl\":46,\"rar\":2,\"aff\":{\"aspd\":0.044,\"hp\":0.076},\"locked\":false,\"val\":621.5074386307936,\"hp\":1118.7133895354284},\"shield\":{\"id\":\"0povbfr3\",\"kind\":\"shield\",\"ilvl\":0,\"rar\":0,\"aff\":{},\"locked\":false,\"val\":29.558946645545678,\"block\":0.1}},\"inv\":[{\"id\":\"cfy2gl9r\",\"kind\":\"blunt\",\"ilvl\":0,\"rar\":0,\"aff\":{},\"locked\":false,\"val\":9.144072910390861},{\"id\":\"n0j4tn6i\",\"kind\":\"greatsword\",\"ilvl\":1,\"rar\":0,\"aff\":{},\"locked\":false,\"val\":10.812208969648967,\"hp\":19.461976145368144,\"fresh\":true},{\"id\":\"llm98ltq\",\"kind\":\"blunt\",\"ilvl\":2,\"rar\":0,\"aff\":{},\"locked\":false,\"val\":11.330505078637007,\"fresh\":true},{\"id\":\"xf5bqov0\",\"kind\":\"shield\",\"ilvl\":2,\"rar\":1,\"aff\":{\"gold\":0.099},\"locked\":false,\"val\":43.554729257023865,\"block\":0.12000000000000001,\"fresh\":true},{\"id\":\"5uh2y2iq\",\"kind\":\"greatsword\",\"ilvl\":3,\"rar\":1,\"aff\":{\"drop\":0.076},\"locked\":false,\"val\":15.915438354136299,\"hp\":28.64778903744534},{\"id\":\"dqglj52s\",\"kind\":\"shield\",\"ilvl\":2,\"rar\":0,\"aff\":{},\"locked\":false,\"val\":34.34912581009148,\"block\":0.1}],\"lastSave\":0}"),
    'blunt': json.loads("{\"v\":15,\"build\":\"0.4.9991\",\"sound\":true,\"volume\":0.6,\"fx\":true,\"seenNotes\":\"0.4.9991\",\"gold\":83.56999999999994,\"level\":20,\"xp\":16.07000000000002,\"chapter\":3,\"stage\":7,\"best\":25,\"autoPush\":true,\"training\":{\"str\":0,\"vit\":0,\"haste\":0,\"prec\":0,\"fer\":0},\"autoSalv\":0,\"bagRows\":0,\"test\":false,\"mastery\":{\"greatsword\":{\"lvl\":2,\"xp\":99.8126056658288},\"shield\":{\"lvl\":0,\"xp\":0},\"blunt\":{\"lvl\":0,\"xp\":0}},\"picks\":{\"greatsword\":{},\"shield\":{},\"blunt\":{}},\"bossDay\":{\"d\":\"\",\"c\":{}},\"equip\":{\"weapon\":{\"id\":\"3x6cj8yc\",\"kind\":\"blunt\",\"ilvl\":26,\"rar\":2,\"aff\":{\"cdmg\":0.18,\"drop\":0.168},\"locked\":false,\"val\":126.24237731651445},\"shield\":{\"id\":\"73xkh5mp\",\"kind\":\"shield\",\"ilvl\":26,\"rar\":1,\"aff\":{\"regen\":0.003},\"locked\":false,\"val\":274.5230729032481,\"block\":0.12000000000000001}},\"inv\":[{\"id\":\"be9at2r7\",\"kind\":\"blunt\",\"ilvl\":0,\"rar\":0,\"aff\":{},\"locked\":false,\"val\":10.758013243083546},{\"id\":\"2n62xeel\",\"kind\":\"blunt\",\"ilvl\":0,\"rar\":0,\"aff\":{},\"locked\":false,\"val\":10.76698735376445,\"fresh\":true},{\"id\":\"z9v71aog\",\"kind\":\"blunt\",\"ilvl\":0,\"rar\":0,\"aff\":{},\"locked\":false,\"val\":10.500171558432909,\"fresh\":true},{\"id\":\"vh1reily\",\"kind\":\"shield\",\"ilvl\":0,\"rar\":0,\"aff\":{},\"locked\":false,\"val\":31.39953069513673,\"block\":0.1,\"fresh\":true},{\"id\":\"jkudr51u\",\"kind\":\"greatsword\",\"ilvl\":0,\"rar\":1,\"aff\":{\"crit\":0.029},\"locked\":false,\"val\":13.545295468931933,\"hp\":24.38153184407748,\"fresh\":true},{\"id\":\"43ll5tp2\",\"kind\":\"greatsword\",\"ilvl\":0,\"rar\":0,\"aff\":{},\"locked\":false,\"val\":9.491145046879716,\"hp\":17.08406108438349},{\"id\":\"1yfk0hp1\",\"kind\":\"greatsword\",\"ilvl\":3,\"rar\":1,\"aff\":{\"xp\":0.032},\"locked\":false,\"val\":15.394461739287514,\"hp\":27.71003113071752},{\"id\":\"ies3tcrt\",\"kind\":\"shield\",\"ilvl\":2,\"rar\":0,\"aff\":{},\"locked\":false,\"val\":35.13074778357682,\"block\":0.1}],\"lastSave\":0}"),
}


async def test_v15_saves_migrate(browser):
    """v0.5.0: real v15 saves (two-hander, one-hander) migrate to v16 with a backup; shield → offhand; the 4 new slots get a plain Common filler."""
    for w, old in V15_SAVES.items():
        old = dict(old, lastSave=now() - 30e3)
        page, errors = await open_game(browser, seed(old))
        r = await page.evaluate(f"""(()=>{{const b=JSON.parse(localStorage.getItem('{BACKUP}'));
          const fill=['armour','helmet','boots','ring'].map(s=>{{const it=S.equip[s],sl=SLOT[s];
            return {{kind:it.kind,slot:it.slot,ilvl:it.ilvl,rar:it.rar,lines:it.lines,m:it.main/(sl.base*(sl.mainScale==='flat'?1:itemGrowth(S.best))),s:it.sub/sl.subR[0]}}}});
          return {{b:b&&b.save,v:S.v,keys:Object.keys(S.equip),equip:S.equip,inv:S.inv,fill,best:S.best,saved:JSON.parse(localStorage.getItem('{KEY}')).v,
            hp:stats().hp,hpOld:(100+S.equip.offhand.main*!twoHanded())*(1+HERO_HP_PER_LVL*(S.level-1))*(1+(lineVals(S.equip.weapon).hp||0)+(lineVals(S.equip.offhand).hp||0)*!twoHanded())}}}})()""")
        two = w == 'greatsword'
        b = r['b'] and {k: v for k, v in r['b'].items() if k != 'lastSave'}
        check(f'v15 → v16 ({w}): the untouched v15 save is kept as the backup; the game is now on the current format and saves in it',
              b == {k: v for k, v in old.items() if k != 'lastSave'} and r['v'] == SAVE_V and r['saved'] == SAVE_V and not errors, (r['v'], r['saved'], errors))
        check(f'v15 → v16 ({w}): no "shield" slot; the offhand holds the old shield, the weapon and every bag item keep their stats (val → main, block → sub)'
              + ('; the two-hander has no HP and one new weapon-pool line' if two else ''),
              set(r['keys']) == {'weapon', 'offhand', 'armour', 'helmet', 'boots', 'ring'} and same_equip(r['equip'], old['equip'])
              and same_items(r['inv'], old['inv']) and all('hp' not in it and 'val' not in it for it in [r['equip']['weapon'], *r['inv']]), r['equip'])
        check(f'v15 → v16 ({w}): armour, helmet, boots and ring each get a Common item at the best item level ({old["best"]}), no bonus lines, main and substat in the ±3% roll',
              [(f['kind'], f['slot'], f['ilvl'], f['rar'], f['lines']) for f in r['fill']] == [(k, k, old['best'], 0, []) for k in ('armour', 'helmet', 'boots', 'ring')]
              and all(0.97 <= f['m'] <= 1.03 and 0.97 <= f['s'] <= 1.03 for f in r['fill']), r['fill'])
        check(f'v15 → v16 ({w}): Max HP is not lower than the old formula gave (the fillers make up for the two-hander HP)',
              r['hp'] >= r['hpOld'], (r['hp'], r['hpOld']))
        await page.context.close()


async def test_slots_and_items(browser):
    """v0.5.0: 6 slots, each kind only fits its slot, the item formulas (ring flat, substat ±10%), lines from the slot's pool, two-handers."""
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("""(()=>{seedRnd(11);const o={ids:SLOTS.map(s=>s.id),fit:{},main:[],sub:[],pool:[],two:[],arm:[]};
      const kinds=SLOTS.flatMap(s=>s.kinds);for(const k of kinds)o.fit[k]=makeItem(k,5,1).slot;
      // wear() puts an item in its own slot and nowhere else
      S.inv=[];const h=makeItem('helmet',3,0);S.inv.push(h);const before=JSON.stringify(Object.fromEntries(SLOTS.map(s=>[s.id,S.equip[s.id]?.id||null])));wear(h);
      o.wear={helmet:S.equip.helmet===h,others:SLOTS.filter(s=>s.id!=='helmet').every(s=>(S.equip[s.id]?.id||null)===JSON.parse(before)[s.id])};
      for(const k of kinds)for(const rar of [0,1,2,3])for(const il of [0,40,90])for(let n=0;n<40;n++){const it=makeItem(k,il,rar),sl=SLOT[it.slot];
        o.main.push(it.main/(sl.base*(sl.mainScale==='flat'?1:itemGrowth(il))*RAR[rar].m));
        if(sl.sub==='aspdType')o.sub.push(it.sub===WEP[k].aps?1:0);else o.sub.push(it.sub/sl.subR[rar]);
        const keys=it.lines.map(l=>l.key);
        o.pool.push({k,ok:keys.every(x=>sl.pool.includes(x))&&new Set(keys).size===keys.length,n:keys.length,want:rar+(WEP[k]?.twoHand?1:0),
          tier:it.lines.every(l=>l.tier===tierAt(il)&&l.roll>=0&&l.roll<1)});
        if(WEP[k]?.twoHand)o.two.push('hp' in it||keys.includes('hp'));
        for(const l of it.lines)if(l.key==='armour')o.arm.push([rar,lineVal(it,l)/tierMult(l.tier)]);}
      return o;})()""")
    m, sb = r['main'], r['sub']
    check('slots: 6 slots in board order (weapon, offhand, armour, helmet, boots, ring); every kind fits only its own slot; wearing a helmet changes only the helmet slot',
          r['ids'] == ['weapon', 'offhand', 'armour', 'helmet', 'boots', 'ring'] and r['fit'] == {'greatsword': 'weapon', 'blunt': 'weapon', 'shield': 'offhand', 'armour': 'armour',
          'helmet': 'helmet', 'boots': 'boots', 'ring': 'ring'} and r['wear'] == {'helmet': True, 'others': True} and not errors, (r['fit'], r['wear'], errors))
    check('items: main = base × item growth × rarity × 0.97–1.03 (the ring: base × rarity × roll, the same at every item level); substat = subR[rarity] × 0.97–1.03; a weapon\'s substat is its type\'s attack speed',
          0.97 <= min(m) and max(m) <= 1.03 and min(m) < 0.975 and max(m) > 1.025 and 0.97 <= min(sb) and max(sb) <= 1.03, (min(m), max(m), min(sb), max(sb)))
    bad = [p for p in r['pool'] if not p['ok'] or p['n'] != p['want'] or not p['tier']]
    check('items: bonus lines only from the slot\'s pool, no repeats, one per rarity step (two-handers one more); each line has a roll 0–1 and the tier of its item level',
          not bad and len(r['pool']) == 7 * 4 * 3 * 40, bad[:5])
    lo = [[0.0285, 0.0315], [0.04275, 0.04725], [0.047025, 0.051975]]
    check('items: two-handers have no HP; Armour lines (at T1) roll Uncommon 2.85–3.15%, Rare 4.28–4.73%, Epic = Rare × 1.1',
          r['two'] and not any(r['two']) and r['arm'] and all(lo[max(1, a) - 1][0] - 1e-9 <= v <= lo[max(1, a) - 1][1] + 1e-9 for a, v in r['arm']), r['arm'][:8])
    await page.context.close()


async def test_v17_lines_migrate(browser):
    """v0.5.3: a v17 save's lines ({key: value}) become T1 {key, roll, tier} lines showing the same values; gold, XP and drop lines become pool lines."""
    it = lambda i, kind, slot, rar, aff, main=100, sub=0.05: {'id': i, 'kind': kind, 'slot': slot, 'ilvl': 30, 'rar': rar, 'main': main, 'sub': sub, 'aff': aff, 'locked': False}
    old = {'v': 17, 'build': '0.5.2', 'gold': 99, 'level': 12, 'xp': 0, 'chapter': 4, 'stage': 2, 'best': 31, 'autoPush': True,
           'training': {'str': 1, 'vit': 1, 'haste': 0, 'prec': 0, 'fer': 0}, 'autoSalvR': [False] * 4, 'autoSalvL': 0, 'bagRows': 0,
           'mastery': {p: {'lvl': 0, 'xp': 0} for p in ('greatsword', 'shield', 'blunt')}, 'picks': {'greatsword': {}, 'shield': {}, 'blunt': {}},
           'bossDay': {'d': '', 'c': {}}, 'lastSave': now(),
           'equip': {'weapon': it('w', 'blunt', 'weapon', 3, {'dmg': 0.15, 'crit': 0.05, 'cdmg': 0.3}, 999, 0.8), 'offhand': it('o', 'shield', 'offhand', 1, {'gold': 0.08}),
                     'armour': it('a', 'armour', 'armour', 0, {}), 'helmet': it('h', 'helmet', 'helmet', 2, {'xp': 0.06, 'armour': 0.035}),
                     'boots': None, 'ring': it('r', 'ring', 'ring', 1, {'drop': 0.1})},
           'inv': [it('i', 'boots', 'boots', 2, {'hp': 0.06, 'regen': 0.004})]}
    page, errors = await open_game(browser, seed(old))
    r = await page.evaluate("""(()=>{const all=[...Object.values(S.equip).filter(Boolean),...S.inv];
      return {v:S.v,aff:all.some(i=>'aff' in i),vals:Object.fromEntries(all.map(i=>[i.id,lineVals(i)])),lines:Object.fromEntries(all.map(i=>[i.id,i.lines])),
        main:S.equip.weapon.main,pool:Object.fromEntries(all.map(i=>[i.id,SLOT[i.slot].pool])),star:hasStar(S.equip.weapon)}})()""")
    near = lambda a, b: abs(a - b) < 1e-12
    v, L = r['vals'], r['lines']
    kept = (near(v['w']['dmg'], 0.15) and near(v['w']['crit'], 0.05) and near(v['w']['cdmg'], 0.3) and near(v['h']['armour'], 0.035)
            and near(v['i']['hp'], 0.06) and near(v['i']['regen'], 0.004) and v['a'] == {} and r['main'] == 999)
    swapped = all(len(L[i]) == 1 and L[i][0]['key'] in r['pool'][i] and 0 <= L[i][0]['roll'] < 1 for i in ('o', 'r')) and len(L['h']) == 2 and L['h'][1]['key'] in ('crit', 'cdmg')
    tiers = all(l['tier'] == 1 for ls in L.values() for l in ls)
    check('v17 → v18: every line becomes T1 with the same value (old high rolls kept, above the new ranges, and starred); gold, XP and drop lines become '
          'a random pool line the item lacks; main stats unchanged; no aff left', r['v'] == SAVE_V and not r['aff'] and kept and swapped and tiers and r['star'] and not errors, (r, errors))
    await page.click('[data-tab=gear]')
    await tap(page, '.dslot[data-slot=weapon] .tile')
    eq = await page.evaluate("document.querySelector('#gsbox .eqcard').innerText.replace(/\\s+/g,' ')")
    check('v17 → v18: the migrated weapon shows its lines as before, one decimal ("+15.0% Damage ★")', '+15.0% Damage ★' in eq and '+5.0% Crit' in eq and not errors, eq)
    await page.context.close()


async def test_forge(browser):
    """v0.5.4 Forge: a v18 save gets Stardust 0 and +0 items; salvaging pays Stardust (by rarity, plus 70% of what was spent forging);
    the Forge tab forges the picked item (+4% main stat per level, rising cost, max +5); the item shows +N; Compare has the Forge button."""
    it = lambda i, kind, slot, rar, main=100, sub=0.05: {'id': i, 'kind': kind, 'slot': slot, 'ilvl': 30, 'rar': rar, 'main': main, 'sub': sub, 'lines': [], 'locked': False}
    old = {'v': 18, 'build': '0.5.3', 'gold': 99, 'level': 12, 'xp': 0, 'chapter': 4, 'stage': 2, 'best': 31, 'autoPush': True,
           'training': {'str': 1, 'vit': 1, 'haste': 0, 'prec': 0, 'fer': 0}, 'autoSalvR': [False] * 4, 'autoSalvL': 0, 'bagRows': 0,
           'mastery': {p: {'lvl': 0, 'xp': 0} for p in ('greatsword', 'shield', 'blunt')}, 'picks': {'greatsword': {}, 'shield': {}, 'blunt': {}},
           'bossDay': {'d': '', 'c': {}}, 'lastSave': now(),
           'equip': {'weapon': it('w', 'blunt', 'weapon', 2, 500, 0.8), 'offhand': it('o', 'shield', 'offhand', 1), 'armour': it('a', 'armour', 'armour', 0),
                     'helmet': None, 'boots': None, 'ring': None},
           'inv': [it('e', 'boots', 'boots', 3), it('c', 'boots', 'boots', 0)]}
    page, errors = await open_game(browser, seed(old))
    m = await page.evaluate("({v:S.v,dust:S.dust,main:S.equip.weapon.main,forge:Object.values(S.equip).filter(Boolean).some(i=>i.forge),dmg:stats().dmg})")
    mig = m['v'] == SAVE_V and m['dust'] == 0 and m['main'] == 500 and not m['forge']
    # Gear › weapon slot › Upgrade opens the Forge on the weapon; too little Stardust = disabled button
    await tap(page, '[data-tab=gear]')
    await tap(page, '#panel .dslot[data-slot=weapon]')
    await tap(page, '#gsbox [data-a=toForge]')
    t = await page.evaluate("""(()=>{const q=s=>document.querySelector('#panel '+s);return {title:document.getElementById('sheettitle').textContent,
      seg:[...document.querySelectorAll('#panel .seg button')].map(b=>[b.textContent,b.disabled]),btn:q('.fgo').innerText.replace(/\\s+/g,' '),dis:q('.fgo').disabled,
      pips:document.querySelectorAll('#panel .fpips i').length,bag:document.querySelectorAll('#panel .fgrid .tile').length,back:!!q('[data-a=toGear]'),
      gs:!!R.gs,lit:document.querySelector('[data-tab=gear]').classList.contains('act'),name:q('.fsel b').textContent}})()""")
    tab_ok = (t['title'] == 'Forge' and t['seg'] == [['Upgrade', False], ['Evolve', False], ['Recalibrate', False]] and t['btn'].startswith('Upgrade +1 20')
              and t['dis'] and t['pips'] == 5 and t['bag'] == 0 and t['back'] and not t['gs'] and t['lit'] and t['name'].startswith('Rare hammer'))
    # forge the weapon to +5 (costs 20/40/80/160/320); +4% main stat per level
    await page.evaluate("S.dust=2000;dirty();")
    for k in range(5):
        await tap(page, '#panel .fgo')
    f = await page.evaluate("""(()=>({forge:S.equip.weapon.forge,dust:S.dust,dmg:stats().dmg,btn:document.querySelector('#panel .fgo').innerText,dis:document.querySelector('#panel .fgo').disabled,
      on:document.querySelectorAll('#panel .fpips i.on').length,name:document.querySelector('#panel .fsel b').textContent,tag:document.querySelector('#panel .fsel .tfg')?.textContent,
      hud:document.getElementById('dust').textContent}))()""")
    forge_ok = (f['forge'] == 5 and f['dust'] == 2000 - 620 and abs(f['dmg'] / m['dmg'] - 1.2) < 1e-9 and f['btn'] == 'Upgraded +5' and f['dis'] and f['on'] == 5
                and f['name'].endswith('+5') and f['tag'] == '+5' and f['hud'] == '1,380' or f['hud'] == '1.38K')
    # ‹ Gear goes back; a bag item's Compare › Upgrade opens the Forge on it; salvaging it refunds 70% of what was spent, plus its rarity's Stardust
    await tap(page, '#panel [data-a=toGear]')
    back = await page.evaluate("tab")
    await card(page, 'e')
    await tap(page, '#gsbox [data-a=toForge]')
    pick = await page.evaluate("document.querySelector('#panel .fsel b').textContent")
    await tap(page, '#panel .fgo')
    await tap(page, '#panel .fgo')
    s1 = await page.evaluate("({forge:findItem('e').forge,dust:S.dust,give:salvageDust(findItem('e')),btn:document.querySelector('#panel .fgo').innerText.replace(/\\s+/g,' ')})")
    await tap(page, '#panel [data-a=toGear]')
    await card(page, 'e')
    await tap(page, '#gsbox [data-a=salv]')
    s2 = await page.evaluate("({gone:!findItem('e'),dust:S.dust,c:salvageDust(findItem('c'))})")
    salv_ok = (back == 'gear' and s1['forge'] == 2 and s1['dust'] == 1380 - 60 and s1['give'] == 15 + 42 and s1['btn'].startswith('Upgrade +3 80') and s2['gone']
               and s2['dust'] == 1320 + 57 and s2['c'] == 1 and pick.startswith('Epic boots'))
    check('Forge: v18 → v19 adds Stardust 0 and keeps items (+0); an item\'s Upgrade (slot panel, Compare) opens the Forge on it (Upgrade | Evolve | Recalibrate; 5 pips; '
          'no bag outside Evolve; Gear stays lit; ‹ Gear goes back); upgrading costs 20/40/80/160/320, +4% main stat per level, max +5 ("Upgraded +5"); '
          'name and tile show +5; salvage refunds 70% plus rarity Stardust',
          mig and tab_ok and forge_ok and salv_ok and not errors, errors or dict(m=m, t=t, f=f, back=back, pick=pick, s1=s1, s2=s2))
    await page.context.close()


async def test_sections(browser):
    """v0.5.5.1 sections: menus group their rows in flat panels under banded headers; Forge and Evolve show the gain in green beside
    the item's main stat (not under the button); Compare's Forge button keeps its gain line."""
    page, errors = await open_game(browser)
    await page.evaluate("tab='hero';panelOpen=true;showTabs();renderPanel()")
    h = await page.evaluate("({hd:document.querySelector('#panel .sgrp')?.textContent,cards:document.querySelectorAll('#home .tst>.tcl').length,n:Object.keys(TRAIN).length})")
    await page.evaluate("tab='gear';R.gearView='stats';showTabs();renderPanel()")
    st = await page.evaluate("({lists:document.querySelectorAll('#panel .stlist.grp').length,rows:document.querySelectorAll('#panel .grp>.statrow').length})")
    await page.evaluate("tab='mastery';R.gearView=null;showTabs();renderPanel()")
    ms = await page.evaluate("!!document.querySelector('#panel .mtree')")
    await page.evaluate("S.dust=1e6;tab='forge';R.fmode='forge';R.fsel=S.equip.weapon.id;showTabs();renderPanel()")
    q = """(()=>{const it=findItem(R.fsel),[,v,f]=STAT_ROW[SLOT[it.slot].main],g=document.querySelector('#panel .fsel .mv .fgain');
      return {g:g?.textContent,fg:getComputedStyle(g).color===getComputedStyle(document.documentElement).getPropertyValue('--ok').trim().replace(/^#(..)(..)(..)$/,(m,a,b,c)=>`rgb(${parseInt(a,16)}, ${parseInt(b,16)}, ${parseInt(c,16)})`),
        want:'▲ '+f((R.fmode==='evolve'?evoNext(it):forgeNext(it))-v(it)),f2:!!document.querySelector('#panel .fgo .f2'),btn:document.querySelector('#panel .fgo').innerText.replace(/\\s+/g,' ').trim(),
        ln:document.querySelector('#panel .eva .fgain')?.textContent||'',worn:!!document.querySelector('#panel .frow.grp')}})()"""
    fg = await page.evaluate(q)
    await page.evaluate("R.fmode='evolve';renderPanel()")
    ev = await page.evaluate(q)
    await page.evaluate("const it=makeItem('blunt',5,1);it.id='CX';S.inv.push(it);R.gs=[{v:'cmp',id:'CX'}];renderGs()")
    cmp = await page.evaluate("document.querySelector('#gsbox .cfrow [data-a=toForge]')?.textContent==='Upgrade'")
    # v0.5.5.2: Compare keeps each change on its line's row; Forge and Gear scroll as one list (Evolve reaches the bag at 360x640)
    await page.evaluate("const o=makeItem('blunt',5,2);o.id='CY';o.lines=[{key:'dmg',roll:.5,tier:2},{key:'crit',roll:.99,tier:2}];S.inv.push(o);R.gs=[{v:'cmp',id:'CY'}];renderGs()")
    row = await page.evaluate("""[...document.querySelectorAll('#gsbox .ccard.nw .ln')].every(l=>{const r=l.getBoundingClientRect(),d=l.querySelector('.dl'),s=l.querySelector('.lst');
      const mid=e=>{const b=e.getBoundingClientRect();return b.top+b.height/2;};return d&&Math.abs(mid(d)-(r.top+r.height/2))<3&&(!s||Math.abs(mid(s)-(r.top+r.height/2))<3)&&r.height<30;})""")
    await page.evaluate("R.gs=null;renderGs()")
    await page.set_viewport_size({'width': 360, 'height': 640})
    await page.evaluate("for(let i=0;i<12;i++){const x=makeItem('ring',5,1);x.id='F'+i;S.inv.push(x);}tab='forge';R.fmode='evolve';showTabs();renderPanel()")
    await page.wait_for_timeout(100)
    reach = await page.evaluate("""(()=>{const f=document.querySelector('#panel .fall');f.scrollTop=1e5;const t=[...f.querySelectorAll('.fgrid .tile')].pop().getBoundingClientRect(),b=f.getBoundingClientRect();
      return {forge:t.bottom<=b.bottom+1&&t.top>=b.top&&!f.querySelector('.scroll')}})()""")
    await page.evaluate("for(let i=0;i<12;i++){const x=makeItem('boots',5,1);x.id='G'+i;S.inv.push(x);}tab='gear';showTabs();renderPanel()")
    await page.wait_for_timeout(100)
    reach['gear'] = await page.evaluate("""(()=>{const g=document.querySelector('#panel .gall'),d=document.querySelector('#panel .doll').getBoundingClientRect().top;g.scrollTop=200;
      return g.scrollHeight>g.clientHeight&&document.querySelector('#panel .doll').getBoundingClientRect().top<d})()""")
    ok = (h['hd'] is None and h['cards'] == h['n'] and st['lists'] == 2 and st['rows'] == 8 and ms
          and fg['g'] == fg['want'] and fg['fg'] and not fg['f2'] and fg['btn'] == 'Upgrade +1 20' and not fg['worn']
          and ev['g'] == ev['want'] and not ev['f2'] and ev['btn'].startswith('Evolve ') and ev['ln'] in ('', '+1 line') and cmp and row and reach['forge'] and reach['gear'] and not errors)
    check('sections: Training and Stats rows sit in flat groups under banded headers; Forge/Evolve show the gain in green beside the main stat, '
          'the button shows only level and cost; Compare has Upgrade (opens the Forge), each change and ★ centred on its row; Forge and Gear scroll as one list', ok, (h, st, ms, fg, ev, cmp, row, reach, errors))
    await page.context.close()


async def test_recalibrate(browser):
    """v0.5.6 Recalibrate: an item's iL rises to the best stage (S.best); main stat × 1.08^gap (ring's flat main stays), substat +0.5% per iL gained,
    at most +25% over the rarity's top roll (weapon attack speed stays); keeps rolls, lines, tiers, Upgrade level, rarity; cost 7 ✦ per iL + 2 × gap × salvage gold
    at the new iL; repeatable; "Calibrated" at the top. Opened from an item's Upgrade button."""
    page, errors = await open_game(browser)
    r = await page.evaluate("""(()=>{const o={};S.best=70;S.dust=1e6;S.gold=1e12;
      const b=makeItem('boots',40,2);b.forge=2;b.lines=[{key:'hp',roll:.95,tier:1}];b.locked=false;const m0=b.main,s0=b.sub,l0=JSON.stringify(b.lines),c=recalCost(b);
      o.cost=c;o.want={d:Math.ceil(7*30*0.7),g:Math.round(2*30*salvageGold(70,2))};const d0=S.dust;o.ok=recalibrate(b);
      o.b={ilvl:b.ilvl,main:b.main/m0,sub:b.sub/s0,lines:JSON.stringify(b.lines)===l0,forge:b.forge,rar:b.rar,paid:d0-S.dust};
      o.again=recalibrate(b);o.gap=recalGap(b);
      // the substat cap: +25% over the rarity's top roll, however many times
      const s=makeItem('shield',0,3);S.best=300;S.gold=1e30;recalibrate(s);o.cap=s.sub/(SLOT.offhand.subR[3]*(1+MAIN_ROLL));
      // ring: main flat, substat grows; weapon: damage grows, attack speed stays
      const rg=makeItem('ring',10,1),rm=rg.main,rs=rg.sub;S.best=30;recalibrate(rg);o.ring={main:rg.main===rm,sub:rg.sub/rs};
      const w=makeItem('blunt',10,1),wm=w.main,ws=w.sub;recalibrate(w);o.wep={main:w.main/wm,sub:w.sub===ws};
      // v0.5.6.1: −15% Stardust per Upgrade level: +5 over 50 iL = ceil(350 × 0.25) = 88, +0 = 350
      S.best=100;const f5=makeItem('helmet',50,3);f5.forge=5;const f0=makeItem('helmet',50,3);o.f5=[recalCost(f5).d,recalCost(f0).d];
      // too poor: nothing changes
      const p=makeItem('helmet',10,1);S.dust=0;o.poor=recalibrate(p)||p.ilvl!==10;return o;})()""")
    logic = (r['cost'] == r['want'] and r['ok'] and r['b']['ilvl'] == 70 and abs(r['b']['main'] - 1.08 ** 30) < 1e-9 and abs(r['b']['sub'] - 1.15) < 1e-9
             and r['b']['lines'] and r['b']['forge'] == 2 and r['b']['rar'] == 2 and r['b']['paid'] == 147 and r['f5'] == [88, 350] and not r['again'] and r['gap'] == 0
             and abs(r['cap'] - 1.25) < 1e-9 and r['ring']['main'] and abs(r['ring']['sub'] - 1.1) < 1e-9 and abs(r['wep']['main'] - 1.08 ** 20) < 1e-9 and r['wep']['sub'] and not r['poor'])
    # UI: armour slot › Upgrade › Recalibrate (iL 40 → 70, ▲ on main and substat, button with ✦ and gold), Calibrated after
    await page.evaluate("""(()=>{S.best=70;S.dust=1000;S.gold=1e12;const b=Object.assign(makeItem('armour',40,2),{id:'A0'});S.equip.armour=b;R.fsel='A0';
      tab='hero';panelOpen=false;showTabs();})()""")
    await tap(page, '[data-tab=gear]')
    await tap(page, '#panel .dslot[data-slot=armour]')
    await tap(page, '#gsbox [data-a=toForge]')
    await tap(page, '#panel [data-a=fmode][data-k=recal]')
    q = """(()=>{const q=s=>document.querySelector('#panel '+s);return {seg:q('.seg button.on')?.textContent,eva:q('.eva')?.textContent,tags:document.querySelectorAll('#panel .fsel .fgain').length,
      sb:!!q('.fsel .sv .fgain.sb'),btn:q('.fgo').innerText.replace(/\\s+/g,' ').trim(),dis:q('.fgo').disabled,wide:document.documentElement.scrollWidth<=innerWidth}})()"""
    u1 = await page.evaluate(q)
    await tap(page, '#panel .fgo')
    u2 = await page.evaluate(q)
    ui = (u1['seg'] == 'Recalibrate' and u1['eva'] == 'iL 40→70' and u1['tags'] == 2 and u1['sb'] and u1['btn'].startswith('Recalibrate 210')
          and not u1['dis'] and u1['wide'] and u2['eva'] == 'iL 70' and u2['tags'] == 0 and u2['btn'] == 'Calibrated' and u2['dis'])
    check('Recalibrate: iL to best stage; main × 1.08^gap (ring flat), substat +0.5%/iL up to +25% over top roll (weapon speed stays); keeps lines, Upgrade level, rarity; '
          'cost 7 ✦/iL (−15% per Upgrade level) + 2 × gap × salvage gold; "Calibrated" at the top; UI: slot › Upgrade › Recalibrate, iL 40 → 70, ▲ on main and substat',
          logic and ui and not errors, errors or dict(r=r, u1=u1, u2=u2))
    await page.context.close()


async def test_evolve(browser):
    """v0.5.5 Evolve: one rarity up (to Epic) for Stardust + same-slot same-rarity fodder; keeps rolls, Forge level and tier; new line rolls <= 0.70;
    auto-pick skips star, forged, locked and worn items; tap to swap; forged fodder takes 70% of its Forge Stardust off the price; ceiling = dropped Epic."""
    page, errors = await open_game(browser, STILL)

    async def rtap(page, sel):  # no animation frames here: draw the panel by hand
        await page.click(sel)
        await page.evaluate('renderPanel()')
    r = await page.evaluate("""(()=>{seedRnd(5);const o={};
      // ceiling: a max-roll Rare evolved to Epic never beats a max-roll dropped Epic (main, substat, every line); the new line stays <= 0.70
      const mx=(k,rar)=>{const it=makeItem(k,450,rar),sl=SLOT[it.slot];it.main=sl.base*(sl.mainScale==='flat'?1:itemGrowth(450))*RAR[rar].m*(1+MAIN_ROLL);
        if(sl.subR)it.sub=sl.subR[rar]*(1+MAIN_ROLL);it.lines.forEach(l=>l.roll=1);it.locked=false;return it;};
      o.ceil=[];for(const k of ['greatsword','blunt','shield','armour','helmet','boots','ring'])for(let t=0;t<20;t++){
        const a=mx(k,2),e=mx(k,3);S.inv=[a,...[0,1,2].map(()=>Object.assign(makeItem(k,450,2),{lines:[]}))];S.inv.forEach(x=>x.locked=false);S.dust=1e6;R.fod=null;evolve(a);
        const nl=a.lines[a.lines.length-1],top=l=>lineVal(e,{key:l.key,roll:1,tier:tierAt(450)});
        o.ceil.push([k,a.rar===3,a.locked,a.main<=e.main*(1+1e-9),a.sub<=e.sub*(1+1e-9),a.lines.length===e.lines.length,nl.roll<=EVOLVE.lineMax,a.lines.every(l=>lineVal(a,l)<=top(l)*(1+1e-9)),lineVal(a,nl)<top(nl)]);}
      o.bad=o.ceil.filter(c=>c.slice(1).some(v=>!v)).slice(0,3);o.ceil=!o.bad.length;
      // keeps Forge level, tier, item level and its rolls; main and substat follow the rarity multiplier
      const b=makeItem('boots',120,1);b.forge=3;b.lines[0].roll=.95;const m0=b.main,s0=b.sub,l0={...b.lines[0]};
      const f=(id,ilvl,extra={})=>Object.assign(makeItem('boots',ilvl,1),{id,locked:false,lines:[]},extra);
      S.equip.boots=b;S.inv=[f('hi',90),f('lo',20),f('st',10,{lines:[{key:'hp',roll:.95,tier:1}]}),f('fg',5,{forge:2}),f('lk',1,{locked:true}),f('rr',1,{rar:2}),
        Object.assign(makeItem('helmet',1,1),{id:'hm'})];R.fod=null;
      o.pick=evoFodder(b).map(x=>x.id);
      o.price=[evoPrice(b,evoFodder(b)),EVOLVE.cost[1][1]];
      // hand pick: the forged boots replace the second fodder; 70% of its 60 Stardust comes off
      R.fod={id:b.id,ids:['lo','fg']};o.hand=evoFodder(b).map(x=>x.id);o.price2=evoPrice(b,evoFodder(b));
      S.dust=o.price2-1;o.poor=evolve(b);S.dust=100;o.ok=evolve(b);
      o.after={rar:b.rar,forge:b.forge,ilvl:b.ilvl,main:b.main/m0,sub:b.sub/s0,l0:b.lines[0].roll===l0.roll&&b.lines[0].key===l0.key,n:b.lines.length,
        nl:b.lines[1].roll<=.7&&b.lines[1].tier===tierAt(120)&&b.lines[1].key!==l0.key,dust:S.dust,inv:S.inv.map(x=>x.id).sort().join(),locked:b.locked};
      return o;})()""")
    a = r['after']
    logic = (r['ceil'] and r['pick'] == ['lo', 'hi'] and r['price'] == [80, 80] and r['hand'] == ['lo', 'fg'] and r['price2'] == 80 - 42 and not r['poor'] and r['ok']
             and a['rar'] == 2 and a['forge'] == 3 and a['ilvl'] == 120 and abs(a['main'] - 1.7 / 1.3) < 1e-9 and abs(a['sub'] - 0.005 / 0.004) < 1e-9
             and a['l0'] and a['n'] == 2 and a['nl'] and a['dust'] == 100 - 38 and a['inv'] == 'hi,hm,lk,rr,st' and not a['locked'])
    # UI: Evolve segment; Rare -> Epic; fodder row 1/3 with gaps; disabled button; swap by tapping a fodder tile then a bag tile; Epic max
    await page.evaluate("""(()=>{const w=Object.assign(makeItem('ring',40,2),{id:'R0'});S.equip.ring=w;
      S.inv=[Object.assign(makeItem('ring',30,2),{id:'R1',locked:false,lines:[]}),Object.assign(makeItem('ring',20,2),{id:'R2',locked:false,lines:[{key:'dmg',roll:.95,tier:1}]})];
      S.dust=1000;R.fsel='R0';R.fod=null;tab='forge';R.fmode='forge';panelOpen=true;showTabs();renderPanel();})()""")
    await rtap(page, '#panel .seg [data-k=evolve]')
    q = """(()=>{const q=s=>document.querySelector('#panel '+s);return {eva:q('.eva')?.textContent,fod:q('.fodh b')?.textContent,poor:!!q('.fodh b.poor'),
      tiles:[...document.querySelectorAll('#panel .fod .tile')].length,gaps:document.querySelectorAll('#panel .fod .gap').length,btn:q('.fgo').innerText.replace(/\\s+/g,' '),dis:q('.fgo').disabled,
      dim:[...document.querySelectorAll('#panel .fgrid .tile.ffod')].map(t=>t.dataset.id||t.dataset.a),can:[...document.querySelectorAll('#panel .fgrid .tile.fcan')].map(t=>t.dataset.id),
      wide:document.documentElement.scrollWidth<=innerWidth}})()"""
    u1 = await page.evaluate(q)
    await rtap(page, '#panel .fod .gap')
    u2 = await page.evaluate(q)
    await rtap(page, '#panel .fgrid .tile.fcan')
    u3 = await page.evaluate(q)
    await page.evaluate("S.inv.push(Object.assign(makeItem('ring',5,2),{id:'R3',locked:false,lines:[]}));renderPanel();")
    await rtap(page, '#panel .fgo')
    u4 = await page.evaluate("({rar:findItem('R0').rar,inv:S.inv.length,btn:document.querySelector('#panel .fgo').innerText,dis:document.querySelector('#panel .fgo').disabled,fod:document.querySelectorAll('#panel .fod').length})")
    ui = (u1['eva'] == 'Rare→Epic+1 line' and u1['fod'] == '1/3' and u1['poor'] and u1['tiles'] == 1 and u1['gaps'] == 2 and u1['dis'] and u1['btn'].startswith('Evolve 400')
          and u1['btn'].strip() == 'Evolve 400' and u1['dim'] == ['R1'] and u1['wide'] and u2['can'] == ['R2'] and u3['fod'] == '2/3' and u3['tiles'] == 2
          and u4['rar'] == 3 and u4['inv'] == 0 and u4['btn'] == 'Epic · max' and u4['dis'] and u4['fod'] == 0)
    check('Evolve: one rarity up to Epic for Stardust + same-slot same-rarity fodder (C 1+15, U 2+80, R 3+400); keeps Forge level, tier, rolls; '
          'main/substat follow the rarity; new line rolls <= 0.70 at the item tier; evolved Epic <= dropped Epic and locked; auto-pick lowest iL, skips star/forged/locked/worn; '
          'hand pick by tapping fodder then bag tile; forged fodder refunds 70% off the price; UI: segment, Rare→Epic, Fodder n/3 with gaps, button, Epic · max',
          logic and ui and not errors, errors or dict(r=r, u1=u1, u2=u2, u3=u3, u4=u4))
    await page.context.close()


async def test_lines_and_tiers(browser):
    """v0.5.3: tier from the world of the item level, line values grow with tier, ★ at roll ≥ 0.9, line text, tier tags, no ★ on tiles."""
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("""(()=>{seedRnd(9);const t=[0,49,50,99,100,399,449,450,5000].map(tierAt);
      const it={rar:2},l=k=>({key:'dmg',roll:.5,tier:k}),v1=lineVal(it,l(1)),v10=lineVal(it,l(10));
      const g=makeItem('blunt',120,2);g.lines=[{key:'dmg',roll:.95,tier:2},{key:'crit',roll:.2,tier:5},{key:'cdmg',roll:.89,tier:1}];
      const h=lineHtml(g,g.lines[0]),d=document.createElement('div');d.innerHTML=itemLines(g);
      const rows=[...d.querySelectorAll('.ln')].map(x=>({t:x.textContent,star:!!x.querySelector('.lst'),tag:x.querySelector('.ltt')?.textContent||null,hot:!!x.querySelector('.ltt.hot')}));
      S.equip.weapon=g;S.inv=[Object.assign(makeItem('ring',10,1),{id:'ST',lines:[{key:'crit',roll:.93,tier:1}]}),Object.assign(makeItem('ring',10,1),{id:'NO',lines:[{key:'crit',roll:.5,tier:1}]})];
      tab='gear';panelOpen=true;showTabs();renderPanel();
      return {t,ratio:v10/v1,mult:[tierMult(1),tierMult(10)],rows,
        tiles:['ST','NO'].map(id=>!!document.querySelector(`#panel .tile[data-id=${id}] .tst`)),avg:!!document.querySelector('#panel .avgil')}})()""")
    rows = r['rows']
    ok = (r['t'] == [1, 1, 2, 2, 3, 8, 9, 10, 10] and abs(r['ratio'] - 1.35) < 1e-9 and r['mult'][0] == 1 and abs(r['mult'][1] - 1.35) < 1e-12
          and rows[0]['t'].startswith('+') and rows[0]['star'] and rows[0]['tag'] == 'T2' and not rows[0]['hot']
          and not rows[1]['star'] and rows[1]['tag'] == 'T5' and rows[1]['hot'] and not rows[2]['star'] and rows[2]['tag'] is None
          and all(re.match(r'^\+\d+\.\d%', x['t']) for x in rows) and r['tiles'] == [False, False] and not r['avg'])
    check('lines: tier = world of the item level (T1 Earth, T2 Mars ..., max T10), T10 lines ×1.35; ★ only at roll ≥ 0.9; "+x.x% Name ★ T2", no tag at T1, '
          'filled tag from T5; no ★ or Avg iL on the gear tab (★ shows on the lines)', ok and not errors, (r, errors))
    await page.context.close()


async def test_slot_stats(browser):
    """v0.5.0: HP adds every main stat (offhand only with a one-hander), armour cuts damage after block (cap 60%), crit / crit damage / regen sources."""
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate(SET_L + """(()=>{seedRnd(3);S.level=1;S.training={str:0,vit:0,haste:0,prec:0,fer:0};for(const p in S.picks)S.picks[p]={};
      const mk=(k,il,rar)=>{const it=makeItem(k,il,rar);it.lines=[];return it;},o={};
      const e={weapon:mk('blunt',10,0),offhand:mk('shield',10,1),armour:mk('armour',10,2),helmet:mk('helmet',10,1),boots:mk('boots',10,3),ring:mk('ring',10,2)};
      S.equip=e;let st=stats();
      o.hp=[st.hp,100+e.offhand.main+e.armour.main+e.helmet.main+e.boots.main];
      o.crit=[st.crit,0.05+e.helmet.sub+e.ring.sub];o.cdmg=[st.critMult,2+e.ring.main];o.regen=[st.regen,0.02+e.boots.sub];o.armour=[st.armour,e.armour.sub];o.block=[st.block,e.offhand.sub];
      o.tough=[toughOf(st),st.hp/((1-st.block)*(1-st.armour))];
      // empty slots count as nothing
      const em={...e,armour:null,helmet:null,boots:null,ring:null};const s0=stats(em);o.empty=[s0.hp,100+e.offhand.main,s0.armour,s0.crit,s0.critMult,s0.regen];
      // a two-hander: the offhand counts for nothing
      const g=mk('greatsword',10,0),a=stats({...e,weapon:g}),b=stats({...e,weapon:g,offhand:null});o.twoh=[a.hp,b.hp,a.block,b.block];
      // armour cap and the damage it takes off (after block)
      e.armour.sub=0.5;setL(e.armour,{armour:0.3});o.cap=stats().armour;
      e.armour.sub=0.25;e.armour.lines=[];e.offhand.sub=0;R.hero.immune=0;R.hero.hp=1e9;const hp0=R.hero.hp;damageHero({dmg:100,x:R.hero.x,y:R.hero.y});o.hit=hp0-R.hero.hp;
      return o;})()""")
    close = lambda a, b: abs(a - b) < 1e-9 * max(1, abs(b))
    check('stats: Max HP = 100 + offhand, armour, helmet and boots main stats; block from the shield, armour from the armour substat',
          close(*r['hp']) and close(*r['block']) and close(*r['armour']) and not errors, (r, errors))
    check('stats: crit chance adds the helmet and ring substats, crit damage the ring main stat, regen the boots substat; toughness = HP ÷ ((1 − block)(1 − armour))',
          close(*r['crit']) and close(*r['cdmg']) and close(*r['regen']) and close(*r['tough']), r)
    e = r['empty']
    check('stats: an empty slot counts as nothing; with a two-hander the offhand adds no HP and no block',
          close(e[0], e[1]) and e[2] == 0 and close(e[3], 0.05) and close(e[4], 2) and close(e[5], 0.02) and close(r['twoh'][0], r['twoh'][1]) and r['twoh'][2] == r['twoh'][3] == 0, (e, r['twoh']))
    check('stats: armour is capped at 60%; a 100-damage hit with 25% armour (no block) takes 75 HP',
          close(r['cap'], 0.60) and abs(r['hit'] - 75) < 1e-6, (r['cap'], r['hit']))
    await page.context.close()


async def test_power_and_equip_best(browser):
    """v0.5.0: Power in the Gear header = powerOf(stats()); the card's Power change = compare(); ▲ = score > UPGRADE_MIN; Equip best per slot."""
    page, errors = await open_game(browser, STILL)
    await page.evaluate("""seedRnd(5);S.level=20;S.best=30;const mk=(k,il,rar)=>{const it=makeItem(k,il,rar);it.lines=[];return it;};
      S.equip.helmet=mk('helmet',10,0);S.equip.ring=null;
      window.__h1=mk('helmet',30,1);window.__h2=mk('helmet',30,2);window.__h0=mk('helmet',2,0);window.__w=mk('blunt',60,3);window.__s=mk('shield',60,3);window.__r=mk('ring',5,0);
      S.inv=[__h0,__h1,__w,__s,__h2,__r];dirty();0""")
    await page.click('[data-tab=gear]')
    await page.evaluate("renderPanel();updateHud()")  # no frame loop under STILL: draw the panel once by hand
    r = await page.evaluate("""(()=>{const o={head:document.getElementById('shpow').textContent,want:'Power '+fmt(powerOf(stats())),
      up:[...document.querySelectorAll('#panel .grid .tile[data-id]')].map(t=>[!!t.querySelector('.tup'),compare(S.inv.find(i=>i.id===t.dataset.id)).score>UPGRADE_MIN]),
      dpf:fmt(Math.abs(Math.round(compare(__h2).dPower))),dp:compare(__h2).dPower};return o;})()""")
    cardv = await page.evaluate("R.gs=[{v:'cmp',id:__h2.id}];renderGs();document.querySelector('#gsbox .cpow .up').textContent")
    check('power: the Gear header shows Power = fmt(powerOf(stats())); a bag tile has ▲ exactly when its Power ratio is above UPGRADE_MIN; Compare\'s Power change is compare().dPower',
          r['head'] == r['want'] and r['up'] and all(a == b for a, b in r['up']) and any(a for a, _ in r['up']) and r['dp'] > 0 and cardv == '▲ +' + r['dpf'] and not errors,
          (r, cardv, errors))
    await page.evaluate("R.gs=null;renderGs()")
    w0 = await page.evaluate("({kind:S.equip.weapon.kind,off:S.equip.offhand.id,p0:powerOf(stats()),gains:[__h1,__h2,__h0].map(h=>compare(h).dPower)})")
    await page.click('[data-a=equipBest]')
    await page.evaluate("renderPanel()")
    a = await page.evaluate("""({helmet:S.equip.helmet.id===__h2.id,ring:S.equip.ring?.id===__r.id,kind:S.equip.weapon.kind,off:S.equip.offhand.id,
      gain:powerOf(stats()),toast:[...document.querySelectorAll('#toasts .toast')].map(t=>t.textContent).join('|'),inv:S.inv.map(i=>i.id)})""")
    want = f"Equipped 2 items (+{await page.evaluate(f'fmt(Math.round({a['gain']}-{w0['p0']}))')} Power)"
    check('equip best: per slot the item with the highest Power gain (the best of 3 helmets; a ring into the empty slot); never another weapon type; nothing in the offhand with a two-hander; toast "Equipped 2 items (+N Power)"',
          a['helmet'] and a['ring'] and a['kind'] == w0['kind'] == 'greatsword' and a['off'] == w0['off'] and max(w0['gains']) == w0['gains'][1]
          and want in a['toast'], (a, w0, want))
    await page.evaluate("document.getElementById('toasts').innerHTML=''")
    await page.click('[data-a=equipBest]')
    await page.evaluate("renderPanel()")
    t = await page.evaluate("document.getElementById('toasts').textContent")
    check('equip best: a second tap says "Already wearing your best"', 'Already wearing your best' in t, t)
    await page.context.close()


async def test_drop_kinds(browser):
    """v0.5.0: over 10,000 seeded drops the kinds follow the slot weights (±2%); the drop chance is unchanged."""
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("""(()=>{seedRnd(21);const c={};for(let k=0;k<10000;k++){const x=rollKind();c[x]=(c[x]||0)+1;}
      S.inv=[];S.autoSalvR=[false,false,false,false];let n=0;const m0=makeItem;makeItem=(...a)=>{n++;return m0(...a);};dropItem(10,false,100,100);makeItem=m0;
      return {c,chance:DROP_CHANCE,items:n,bag:S.inv.length,dpr:DPR_MAX};})()""")
    tot = 25 + 15 * 5
    want = {'greatsword': 12.5 / tot, 'blunt': 12.5 / tot, **{k: 15 / tot for k in ('shield', 'armour', 'helmet', 'boots', 'ring')}}
    got = {k: v / 10000 for k, v in r['c'].items()}
    check('drops: over 10,000 seeded drops, weapon 25 (half greatsword, half hammer), shield, armour, helmet, boots and ring 15 each, all within ±2%',
          set(got) == set(want) and all(abs(got[k] - want[k]) <= 0.02 for k in want) and not errors, got)
    check('drops: the drop chance is unchanged (3%) and one drop is still one item', r['chance'] == 0.03 and r['items'] == 1 and r['bag'] == 1, r)
    check('canvas: sharpness is capped at 2× (DPR_MAX) so phones stay fast', r['dpr'] == 2, r['dpr'])
    await page.context.close()




async def test_save_backup(browser):
    """Section 6 of v0.4.999: an older save is backed up untouched before it migrates; Settings can restore it (and it migrates again)."""
    old = save_v5(25, 20, now() - 60e3, gold=777)
    old.update({'v': 12, 'seenNotes': '0.4.995', 'bagRows': 1, 'picks': {'greatsword': {'5': 'gsSpeed', '15': 'bleed'}, 'shield': {}, 'blunt': {}},
                'mastery': {'greatsword': {'lvl': 20, 'xp': 0}, 'shield': {'lvl': 0, 'xp': 0}, 'blunt': {'lvl': 0, 'xp': 0}}})
    page, errors = await open_game(browser, seed(old))
    b = await page.evaluate(f"JSON.parse(localStorage.getItem('{BACKUP}'))")
    st = await page.evaluate("({v:S.v,build:S.build,picks:S.picks.greatsword})")
    check('backup: loading a v12 save keeps the untouched save as the backup (v12, no build, dated) before it migrates to the current format',
          b and b['save'] == old and b['v'] == 12 and b['build'] is None and abs(b['date'] - now()) < 60e3
          and st['v'] == SAVE_V and st['picks'] == {'15': 'bleed'} and not errors, (b and {k: b[k] for k in ('v', 'build', 'date')}, st, errors))
    # Settings shows the row; restoring asks first (the game's own popup), then loads it, migrates it again and keeps the backup
    await page.evaluate("S.gold=5;S.best=40;S.picks.greatsword={5:'cleave'};saveGame();update=()=>{};document.getElementById('modal').classList.remove('show');")
    await page.click('[data-a=settings]')
    row = await page.evaluate("({shown:!document.getElementById('restorerow').hidden,text:document.getElementById('restorelab').textContent})")
    dialogs = []
    page.on('dialog', lambda d: (dialogs.append(d.message), asyncio.ensure_future(d.dismiss())))
    await page.click('#restorerow [data-a=restoreAsk]')
    ask = await page.evaluate("({modal:document.getElementById('modal').classList.contains('show'),text:document.getElementById('mcard').innerText,gold:S.gold})")
    await page.click('[data-a=restoreDo]')
    after = await page.evaluate(f"({{v:S.v,gold:S.gold,best:S.best,picks:S.picks.greatsword,rows:S.bagRows,kept:JSON.parse(localStorage.getItem('{BACKUP}')).save,"
                                f"saved:JSON.parse(localStorage.getItem('{KEY}')).best,toast:document.getElementById('toasts').innerText}})")
    check('backup: Settings › "Restore previous save (v0.4.998 or earlier, date)"; a confirm popup first; restoring loads it, migrates it again and keeps the backup',
          row['shown'] and row['text'].startswith('Restore previous save (v0.4.998 or earlier, ') and ask['modal'] and 'Restore previous save?' in ask['text'] and ask['gold'] == 5
          and not dialogs and after['v'] == SAVE_V and after['gold'] == 777 and after['best'] == 25 and after['picks'] == {'15': 'bleed'} and after['rows'] == 1
          and after['kept'] == old and after['saved'] == 25 and 'Previous save restored' in after['toast'] and not errors, (row, ask, after, dialogs, errors))
    await page.context.close()
    # A current save makes no backup, and the row stays hidden; a v13 save gets the build stamp on its next save
    cur = dict(as_v16(old), v=SAVE_V, build='0.4.999', picks={'greatsword': {}, 'shield': {}, 'blunt': {}})
    page, errors = await open_game(browser, seed(cur))
    await page.evaluate("document.getElementById('modal').classList.remove('show')")
    await page.click('[data-a=settings]')
    none = await page.evaluate(f"({{b:localStorage.getItem('{BACKUP}'),row:document.getElementById('restorerow').hidden}})")
    await page.context.close()
    v13 = dict(old, v=13, picks={'greatsword': {}, 'shield': {}, 'blunt': {}})
    page, errors2 = await open_game(browser, seed(v13))
    t = await page.evaluate(f"(()=>{{const b=JSON.parse(localStorage.getItem('{BACKUP}'));saveGame();return {{bv:b.v,v:S.v,build:JSON.parse(localStorage.getItem('{KEY}')).build,ver:VERSION}}}})()")
    # Only the latest backup is kept
    one = await page.evaluate(f"""(()=>{{backupSave({{v:11,level:3}});backupSave({{v:12,level:9}});backupSave({{v:SAVE_V,level:50}});
      return {{n:Object.keys(localStorage).filter(k=>k.includes('backup')).length,level:JSON.parse(localStorage.getItem('{BACKUP}')).save.level}}}})()""")
    check('backup: a current save makes no backup (no row); a v13 save is backed up and saved again in the current format with the build that saved it; only the latest backup is kept',
          none['b'] is None and none['row'] and t['bv'] == 13 and t['v'] == SAVE_V and t['build'] == t['ver'] and one == {'n': 1, 'level': 9} and not errors and not errors2,
          (none, t, one, errors, errors2))
    await page.context.close()
    # Cloud: an older cloud save is backed up before it migrates
    init = CLOUD_MOCK + f"window.__cloud={{json:{json.dumps(json.dumps(old))},lastSave:{old['lastSave']}}};"
    page, errors = await open_game(browser, init)
    await page.wait_for_function("window.__sets.length", timeout=5000)
    c = await page.evaluate(f"({{b:JSON.parse(localStorage.getItem('{BACKUP}')),v:S.v,best:S.best}})")
    check('backup: an older cloud save loaded on a fresh device is backed up untouched before it migrates',
          c['b'] and c['b']['save'] == old and c['b']['v'] == 12 and c['v'] == SAVE_V and c['best'] == 25 and not errors, (c['b'] and c['b']['v'], c['v'], errors))
    await page.context.close()


CLEAR_MODALS = "document.querySelectorAll('.modal.show').forEach(m=>m.classList.remove('show'));"


async def test_map_button(browser):
    """v0.4.9991: the MAP button opens the planet view of your world over everything; ✕ closes it; the fight keeps running underneath."""
    page, errors = await open_game(browser)
    await page.evaluate("S.best=45;setIdx(46);" + CLEAR_MODALS)
    b = await page.evaluate("""(()=>{const b=document.getElementById('mapb').getBoundingClientRect(),f=document.getElementById('frame').getBoundingClientRect(),
      st=document.getElementById('stagerow').getBoundingClientRect(),bu=document.getElementById('bossui');bu.hidden=false;
      const b2=document.getElementById('mapb').getBoundingClientRect(),bb=bu.getBoundingClientRect();bu.hidden=true;
      return {w:b.width,h:b.height,right:Math.round(f.right-b.right),under:b.top>=st.bottom&&b.top<f.top+20,label:document.getElementById('mapb').textContent.trim(),
        boss:b2.top>=bb.bottom-0.5,svg:!!document.querySelector('#mapb svg')}})()""")
    check('map: a 44x44 floating planet icon (no frame, no label, v0.5.17.1) at the right edge of the arena, just under the stage panel (under the boss banner when it shows)',
          b['w'] == 44 and b['h'] == 44 and b['right'] <= 10 and b['under'] and b['label'] == '' and b['boss'] and b['svg'], b)
    await page.evaluate("window.__n=0;const u0=update;update=dt=>{window.__n++;return u0(dt);};")
    await page.click('#mapb')
    await page.wait_for_timeout(700)
    o = await page.evaluate("""({on:M.on,level:M.level,shown:!document.getElementById('map').hidden,title:document.getElementById('maptitle').textContent,
      sub:document.getElementById('mapsub').textContent,n:window.__n,full:(r=>r.width>=innerWidth-1&&r.height>=innerHeight-1)(document.getElementById('map').getBoundingClientRect()),
      top:document.elementFromPoint(innerWidth/2,innerHeight/2).closest('#map')!==null,seen:arenaSeen()})""")
    await page.click('[data-a=mapClose]')
    c = await page.evaluate("({on:M.on,hidden:document.getElementById('map').hidden})")
    check('map: MAP opens the planet view of the current world full screen on top; the fight keeps running underneath (no banners while hidden); ✕ closes it',
          o['on'] and o['level'] == 'planet' and o['shown'] and o['title'] == 'Earth' and o['sub'] == 'Chapters 1–5 · 46 of 50 stages' and o['n'] > 10
          and o['full'] and o['top'] and not o['seen'] and c == {'on': False, 'hidden': True} and not errors, (o, c, errors))
    await page.context.close()


NODES = """(()=>{const img=document.querySelector('#mplanet .mart').getBoundingClientRect(),s=img.width/SPRITES.map[MAP[WORLDS[M.world].key].surface].size[0];
  return [...document.querySelectorAll('#mplanet .mnod')].map(n=>{const r=n.getBoundingClientRect();
    return [Math.round((r.left+r.width/2-img.left)/s-.5),Math.round((r.top+r.height/2-img.top)/s-.5),n.className.replace('mnod ',''),n.dataset.c];});})()"""


async def test_map_nodes(browser):
    page, errors = await open_game(browser, STILL)
    want = await page.evaluate("[MAP.earth.nodes,MAP.mars.nodes]")
    r = await page.evaluate("S.best=45;setIdx(46);openMap();" + NODES)
    lab = await page.evaluate("[...document.querySelectorAll('#mplanet .mlab')].map(l=>l.textContent)")
    farm = await page.evaluate("closeMap();setIdx(12);openMap();" + NODES)
    mars = await page.evaluate("closeMap();S.best=72;setIdx(73);openMap();" + NODES)
    pos = lambda r, w: len(r) == 5 and all(abs(a[0] - b[0]) <= 1 and abs(a[1] - b[1]) <= 1 for a, b in zip(r, w))
    check('map nodes: 5 per world at the MAP positions on the surface sprite; cleared ✓, the chapter you\'re in, locked ahead, open (reached, not cleared) when farming elsewhere',
          pos(r, want[0]) and [x[2] for x in r] == ['done'] * 4 + ['here'] and [x[2] for x in farm] == ['done', 'here', 'done', 'done', 'open']
          and pos(mars, want[1]) and [x[2] for x in mars] == ['done', 'done', 'here', 'lock', 'lock'] and [x[3] for x in mars] == ['5', '6', '7', '8', '9']
          and lab[0] == '1 · City at dusk10/10' and lab[4] == '5 · Launch site6/10 · you' and not errors, (r, farm, mars, lab, errors))
    await page.context.close()


async def test_map_chapter(browser):
    page, errors = await open_game(browser, STILL)
    await page.evaluate("S.best=45;setIdx(45);openMap();window.__set=[];const s0=setIdx;setIdx=i=>{window.__set.push(i);s0(i);};0")
    await page.click('.mnod[data-c="4"]')
    ROWS = """(()=>{const box=document.getElementById('mapsheet');return {shown:!box.hidden,head:box.querySelector('.mshead').textContent,
      rows:[...box.querySelectorAll('.mslist li')].map(li=>[li.querySelector('b').textContent,li.querySelector('.mk').className.replace('mk ',''),li.querySelector('.mwhat').textContent,
        li.querySelector('.mgo')?'go:'+li.querySelector('.mgo').dataset.i:li.querySelector('.mhere')?'here':li.querySelector('.mlocked').textContent])}})()"""
    r = await page.evaluate(ROWS)
    rows = r['rows']
    check('chapter sheet: header (Chapter 5 of 5 · World boss chapter, place, cleared count) and 10 rows; 5-5 is the champion, 5-10 the world boss with its name',
          r['shown'] and 'Chapter 5 of 5 · World boss chapter' in r['head'] and 'Launch site' in r['head'] and '6 / 10 cleared' in r['head'] and len(rows) == 10
          and [x[1].replace(' done', '') for x in rows] == ['norm'] * 4 + ['champ'] + ['norm'] * 4 + ['boss'] and rows[4][2] == 'Champion' and rows[9][2] == 'World boss · The Overseer', r)
    sq = await page.evaluate("""(()=>{const s=getComputedStyle(document.documentElement).getPropertyValue('--sky').trim(),t=document.createElement('i');t.style.background=s;document.body.append(t);
      const sky=getComputedStyle(t).backgroundColor;t.remove();return {sky,bg:[...document.querySelectorAll('#mapsheet .mk.norm')].map(m=>getComputedStyle(m).backgroundColor)}})()""")
    check('chapter sheet: cleared stages (5-1 to 5-6) are marked done and their squares are filled blue; the rest stay open',
          [' done' in x[1] for x in rows] == [True] * 6 + [False] * 4 and [b == sq['sky'] for b in sq['bg']] == [True] * 5 + [False] * 3, (sq, rows))
    check('chapter sheet: Go for every stage you can reach (index ≤ best + 1), "You are here" on the current one, "clear 5-7 first" on the rest',
          [x[3] for x in rows] == ['go:40', 'go:41', 'go:42', 'go:43', 'go:44', 'here', 'go:46', 'clear 5-7 first', 'clear 5-7 first', 'clear 5-7 first'], rows)
    await page.click('[data-a=mapSheetClose]')
    await page.click('.mnod[data-c="2"]')
    ch3 = await page.evaluate(ROWS)
    await page.click('[data-a=mapGo][data-i="22"]')
    g = await page.evaluate("({set:window.__set,idx:stageIdx(),hidden:document.getElementById('map').hidden,toast:[...document.querySelectorAll('#toasts .toast')].map(t=>t.textContent)})")
    check('chapter sheet: a normal chapter\'s boss is "Boss · name"; Go calls setIdx(i), closes the map and shows "Moved to Earth 3-3"',
          ch3['rows'][9][2].startswith('Boss · ') and g['set'] == [22] and g['idx'] == 22 and g['hidden'] and 'Moved to Earth 3-3' in g['toast'], (ch3['rows'][9], g))
    lk = await page.evaluate("S.best=72;setIdx(73);openMap();M.sheet=9;renderSheet();" + ROWS.replace('(()=>', '(()=>', 1))
    check('chapter sheet: a locked chapter opens too, every row locked ("clear 3-4 first")',
          lk['shown'] and all(x[3] == 'clear 3-4 first' for x in lk['rows']) and 'Phobos' in lk['head'] and not errors, (lk, errors))
    await page.context.close()


async def test_map_zoom(browser):
    page, errors = await open_game(browser, STILL)
    await page.evaluate("S.best=45;setIdx(46);openMap();")
    lv = lambda: page.evaluate("M.level+(document.getElementById('map').classList.contains('sys')?'/sys':'')")
    seq = []
    await page.click('#mapout-btn'); seq.append(await lv())
    await page.click('#mapin-btn'); seq.append(await lv())
    await page.click('#mapsysb'); seq.append(await lv())
    await page.click('#mapin-btn'); seq.append(await lv())
    wheel = "(d,ctrl)=>{const e=new WheelEvent('wheel',{deltaY:d,ctrlKey:!!ctrl,bubbles:true,cancelable:true,clientX:200,clientY:400});document.getElementById('mplanet').dispatchEvent(e);return e.defaultPrevented}"
    await settle(page, "performance.now()>MAP_ZOOM_MS+200")  # the wheel's cooldown counts from time 0, so a very fast run waits it out
    p1 = await page.evaluate(f"({wheel})(120)"); seq.append(await lv())
    await page.wait_for_timeout(650)
    await page.evaluate(f"({wheel})(-120)"); seq.append(await lv())
    pinch = """(a,b,c)=>{const el=document.getElementById('map'),P=(t,id,x)=>el.dispatchEvent(new PointerEvent(t,{pointerId:id,clientX:x,clientY:400,bubbles:true,isPrimary:id===1}));
      P('pointerdown',1,a);P('pointerdown',2,b);P('pointermove',2,(a+b)/2+(c-(a+b)/2));P('pointermove',2,c);P('pointerup',1,a);P('pointerup',2,c);}"""
    await page.evaluate(f"({pinch})(100,300,130)"); seq.append(await lv())
    await page.evaluate(f"({pinch})(180,200,320)"); seq.append(await lv())
    await page.evaluate("mapZoomOut()")
    await page.evaluate("""document.querySelector('.mwld[data-w="0"]').click()"""); seq.append(await lv())
    check('map zoom: − / + buttons, System, the mouse wheel, a pinch (in and out) and one tap on an unlocked world switch between planet and Solar System',
          seq == ['system/sys', 'planet', 'system/sys', 'planet', 'system/sys', 'planet', 'system/sys', 'planet', 'planet'] and p1, seq)
    org = await page.evaluate("""(()=>{mapZoomOut();const b=document.querySelector('.mwld[data-w="0"]').getBoundingClientRect(),m=document.getElementById('mapin').getBoundingClientRect();
      const o=getComputedStyle(document.getElementById('msystem')).transformOrigin.split(' ').map(parseFloat);return [Math.abs(o[0]-(b.left+b.width/2-m.left)),Math.abs(o[1]-(b.top+b.height/2-m.top))]})()""")
    lock = await page.evaluate("""(()=>{const w=reachedW()+1,b=document.querySelector(`.mwld[data-w="${w}"]`);b.click();
      return {lv:M.level,shake:b.classList.contains('shake')||document.querySelector(`.mwld[data-w="${w}"]`).classList.contains('shake'),toast:[...document.querySelectorAll('#toasts .toast')].map(t=>t.textContent),name:WORLDS[w].name}})()""")
    check('map zoom: the dive is centred on the tapped planet; a locked planet stays in the Solar System, shakes and toasts "Reach <planet> first"',
          max(org) < 3 and lock['lv'] == 'system' and lock['shake'] and f"Reach {lock['name']} first" in lock['toast'], (org, lock))
    t = await page.evaluate("""(()=>{const d=()=>getComputedStyle(document.getElementById('mplanet')).transitionDuration;S.fx=true;renderMap();const on=d();S.fx=false;renderMap();
      return {on,off:d(),calm:document.getElementById('map').classList.contains('calm')}})()""")
    blocked = await page.evaluate(f"""({{meta:document.querySelector('meta[name=viewport]').content,touch:getComputedStyle(document.getElementById('map')).touchAction,ctrl:({wheel})(-50,true)}})""")
    check('map zoom: a 400 ms scale and fade between levels, none with Screen effects off (calmFx); the page itself never zooms (no user scaling, touch-action:none, ctrl+wheel caught)',
          '0.4s' in t['on'] and set(t['off'].split(', ')) == {'0s'} and t['calm'] and 'user-scalable=no' in blocked['meta'] and blocked['touch'] == 'none'
          and blocked['ctrl'] and not errors, (t, blocked, errors))
    await page.context.close()


async def test_map_system(browser):
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("""(()=>{S.fx=false;S.best=45;setIdx(46);openMap();mapZoom('system',0);const sun=document.querySelector('#msystem .mart').getBoundingClientRect(),cx=sun.left+sun.width/2,cy=sun.top+sun.height/2;
      const off=WORLDS.map((wd,w)=>{const o=MAP[wd.key].orbit,a=o.a*Math.PI/180,b=document.querySelector(`.mwld[data-w="${w}"]`).getBoundingClientRect();
        return Math.hypot(b.left+b.width/2-(cx+o.r*Math.cos(a)),b.top+b.height/2-(cy+o.r*MAP_ORBIT_Y*Math.sin(a)))});
      const e=document.querySelector('.mwld[data-w="0"]').getBoundingClientRect(),rings=[...document.querySelectorAll('.mring')].map(x=>{const q=x.getBoundingClientRect();return Math.hypot(q.left+q.width/2-e.left-e.width/2,q.top+q.height/2-e.top-e.height/2)});
      return {n:document.querySelectorAll('.mwld').length,off:Math.max(...off),rings,far:document.querySelectorAll('.mwld.far').length,orbits:document.querySelectorAll('.morbits ellipse').length,
        you:document.querySelector('.mwlab.cur').textContent,sub:document.getElementById('mapsub').textContent,title:document.getElementById('maptitle').textContent}})()""")
    check('solar system: the sun, 8 orbits and 8 worlds at their MAP orbit positions; yours has a double ring and "· you"; worlds not reached are dimmed; header counts all 400 stages',
          r['n'] == 8 and r['off'] < 1.5 and len(r['rings']) == 2 and max(r['rings']) < 1.5 and r['far'] == 7 and r['orbits'] == 8 and r['you'] == 'Earth · you'
          and r['sub'] == 'Stage 47 of 400 · 353 to go' and r['title'] == 'Solar System', r)
    CARD = "(()=>{const c=document.querySelector('.mapcard.world');return {t:c.textContent,view:!!c.querySelector('[data-a=mapView]'),stat:c.querySelector('.mstat').textContent}})()"
    await page.click('.mwld[data-w="1"]')
    mars = await page.evaluate(CARD)
    earth = await page.evaluate("mapZoom('system',0);" + CARD)
    await page.click('.mapcard.world [data-a=mapView]')
    ev = await page.evaluate("M.level")
    await page.evaluate("S.test=true;mapZoom('system',0);")
    await page.click('.mwld[data-w="2"]')
    ceres = await page.evaluate(CARD)
    await page.click('.mwld[data-w="1"]')
    lv = await page.evaluate("[M.level,document.getElementById('maptitle').textContent]")
    check('solar system cards: a locked world says how to land there and has no View; View only on a reached world with a surface (Ceres: "Surface map arrives with its chapters"); View zooms in; in test mode one tap lands on Mars',
          'Chapters 6–10 · Red dunes, Valles Marineris, Polar ice cap, Olympus Mons, Phobos' in mars['t'] and 'Beat the Earth world boss (5-10) to land here.' in mars['t']
          and not mars['view'] and mars['stat'] == 'Locked' and earth['view'] and earth['stat'] == 'Current' and not ceres['view'] and 'Surface map arrives with its chapters' in ceres['t']
          and ev == 'planet' and lv == ['planet', 'Mars'] and not errors, (mars, earth, ceres, ev, lv, errors))
    await page.context.close()


async def test_map_test_mode(browser):
    page, errors = await open_game(browser, web=True)
    await page.evaluate(CLEAR_MODALS + "S.best=5;setIdx(5);dirty();")
    await page.click('[data-a=settings]')
    hid = await page.evaluate("document.getElementById('testgrp').hidden")
    for _ in range(5):
        await page.click('#version')
    shown = await page.evaluate("!document.getElementById('testgrp').hidden")
    await page.click('#testsw')
    await page.wait_for_timeout(200)
    on = await page.evaluate("({t:S.test,sw:document.getElementById('testsw').getAttribute('aria-checked'),badge:!document.getElementById('testb').hidden,badgeTxt:document.getElementById('testb').textContent})")
    await page.click('[data-a=closeSettings]')
    await page.evaluate("openMap();M.sheet=33;renderSheet();")
    gos = await page.evaluate("document.querySelectorAll('#mapsheet .mgo').length")
    await page.click('[data-a=mapGo][data-i="337"]')
    j = await page.evaluate("({idx:stageIdx(),best:S.best})")
    await page.evaluate("openMap();M.sheet=33;renderSheet();")
    await page.click('[data-a=mapGo][data-i="338"]')
    j2 = await page.evaluate("(()=>{const i=stageIdx();R.clear=true;endStage();return {i,best:S.best,after:stageIdx()}})()")
    await reload(page)
    kept = await page.evaluate(CLEAR_MODALS + "({t:S.test,badge:!document.getElementById('testb').hidden,grp:(syncSettings(),!document.getElementById('testgrp').hidden)})")
    off = await page.evaluate("(()=>{const i=stageIdx();toggleTest();updateHud();return {same:stageIdx()===i,best:S.best,badge:document.getElementById('testb').hidden}})()")
    check('test mode: the Testing group is hidden until the version line is tapped 5 times; the switch turns it on and an amber TEST badge shows in the top bar',
          hid and shown and on == {'t': True, 'sw': 'true', 'badge': True, 'badgeTxt': 'Test'}, (hid, shown, on))
    check('test mode: every stage on the map has Go; jumps from the map go past your best without raising it, even after clearing a stage there; kept across a reload; off leaves you where you are',
          gos == 10 and j == {'idx': 337, 'best': 5} and j2['i'] == 338 and j2['best'] == 5 and j2['after'] == 339 and kept == {'t': True, 'badge': True, 'grp': True}
          and off['same'] and off['best'] == 5 and off['badge'] and not errors, (gos, j, j2, kept, off, errors))
    await page.context.close()
    ctx = await browser.new_context(viewport={'width': 400, 'height': 900})
    page = await ctx.new_page()
    await page.goto(GAME + '?test')
    await booted(page)
    q = await page.evaluate("syncSettings();!document.getElementById('testgrp').hidden&&!S.test")
    await ctx.close()
    old = save_v5(30, 12, now() - 60e3)
    old.update({'v': 14, 'build': '0.4.999'})
    page, errors = await open_game(browser, seed(old))
    m = await page.evaluate(f"({{t:S.test,v:S.v,best:S.best,b:JSON.parse(localStorage.getItem('{BACKUP}'))}})")
    check('test mode: shown with ?test in the address (still off); a v14 save migrates to v15 with test mode off and is backed up first',
          q and m['t'] is False and m["v"] == SAVE_V and m['best'] == 30 and m['b'] and m['b']['v'] == 14 and m['b']['save'] == old and not errors, (q, m['t'], m['v'], m['b'] and m['b']['v'], errors))
    await page.context.close()


async def test_map_art(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("""Promise.all(Object.entries(SPRITES.map).map(([k,d])=>new Promise(ok=>{const im=new Image();im.onload=()=>ok([k,im.naturalWidth===d.size[0]&&im.naturalHeight===d.size[1]]);
      im.onerror=()=>ok([k,false]);im.src=SPRITE_DIR+d.file;})))""")
    meta = json.loads(read('assets/sprites/sprites.json'))['map']
    names = {'earth_surface', 'mars_surface', 'sun', 'stars'} | {f'{p}_{w}' for p in ('planet', 'icon') for w in ('earth', 'mars', 'belt', 'jupiter', 'saturn', 'uranus', 'neptune', 'pluto')}
    nodes = await page.evaluate("[MAP.earth.nodes,MAP.mars.nodes]")
    sizes = {k: meta[k]['size'] for k in ('earth_surface', 'mars_surface', 'sun', 'stars', 'planet_saturn', 'planet_jupiter', 'icon_earth')}
    check('map art: every map sprite is in sprites.json and loads at its size; surfaces 356x356, sun 72, stars 390x844, Saturn with rings 54x30; the chapter nodes match MAP',
          set(meta) == names and all(ok for _, ok in r) and len(r) == len(names) and sizes == {'earth_surface': [356, 356], 'mars_surface': [356, 356], 'sun': [72, 72], 'stars': [390, 844],
          'planet_saturn': [54, 30], 'planet_jupiter': [30, 30], 'icon_earth': [30, 30]} and nodes == [meta['earth_surface']['nodes'], meta['mars_surface']['nodes']] and not errors, (r, sizes, errors))
    await page.context.close()
    try:
        from PIL import Image
    except ImportError:
        check('map art: Pillow is installed (needed to rebuild the sprites: pip install pillow)', False)
        return
    e, m = Image.open(ROOT / 'assets/sprites/map/earth_surface.png').convert('RGBA'), Image.open(ROOT / 'assets/sprites/map/mars_surface.png').convert('RGBA')
    outside = [(x, y) for y in range(356) for x in range(356) if math.hypot(x + .5 - 178, y + .5 - 178) > 178.6 and e.getpixel((x, y))[3]]
    corners = [im.getpixel(p)[3] for im in (e, m) for p in ((0, 0), (355, 0), (0, 355), (355, 355))]
    rows = [[x for x in range(356) if e.getpixel((x, y))[3] == 255] for y in range(3, 353)]  # the disc: one span per row, no stray pixels
    spans = all(r and r[-1] - r[0] + 1 == len(r) for r in rows)
    # The rebuild (several CPU seconds) can only come out differently when its inputs change: the sprite scripts, the committed sprite
    # files or Pillow. A fingerprint of those is kept after a rebuild that matched, and the rebuild is skipped while it still fits.
    import PIL
    h = hashlib.sha256(PIL.__version__.encode())
    for f in sorted([*(ROOT / 'tools/sprites').glob('*.py'), *(ROOT / 'assets/sprites').rglob('*.png'), ROOT / 'assets/sprites/sprites.json', ROOT / 'js/sprites.js']):
        h.update(f.relative_to(ROOT).as_posix().encode() + f.read_bytes())
    stamp = h.hexdigest()
    if REBUILD_OK.exists() and REBUILD_OK.read_text() == stamp:
        code, same, js_same, json_same, out = 0, [], True, True, ''
    else:
        with tempfile.TemporaryDirectory() as d:
            p = await asyncio.create_subprocess_exec(sys.executable, str(ROOT / 'tools/sprites/build.py'), '--out', d, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            out = (await p.communicate())[0].decode('utf-8', 'replace')
            code = p.returncode
            # pixels, not file bytes: Pillow versions compress the same picture differently
            px = lambda f: (lambda im: (im.size, im.tobytes()))(Image.open(f).convert('RGBA'))
            same = [f.name for f in (ROOT / 'assets/sprites/map').glob('*.png') if px(Path(d) / 'assets/sprites/map' / f.name) != px(f)]
            js_same = (Path(d) / 'js/sprites.js').read_text() == read('js/sprites.js')
            json_same = json.loads((Path(d) / 'assets/sprites/sprites.json').read_text()) == json.loads(read('assets/sprites/sprites.json'))
        if code == 0 and not same and js_same and json_same:
            REBUILD_OK.write_text(stamp)
    check('map art: transparent outside the planets; the Earth disc is solid with one clean span per row; build.py rebuilds the map sprites pixel for pixel, sprites.json and sprites.js too',
          not outside and not any(corners) and spans and code == 0 and not same and js_same and json_same, (len(outside), corners, spans, same, js_same, json_same, out[-400:]))


async def test_hunter_tuning(browser):
    """v0.4.999: Sunder, Guardbreaker and Executioner do what their texts say, with the tuned numbers (seeded fights)."""
    page, errors = await open_game(browser, STILL + PICK_FIGHT)
    P = await page.evaluate("PICK")
    txt = await page.evaluate("Object.fromEntries(Object.values(MUT).flatMap(m=>Object.values(m).flat()).filter(o=>['sunder','guardbreak','exec'].includes(o[0])).map(o=>[o[0],o[2]]))")
    check('hunter tuning: Sunder +35% for 3 s, Guardbreaker every 5th attack ×4 (0.3 s stun), Executioner bosses and elites under 50% take +150% (normal execute still 25%), and the texts say so',
          P['sunder'] == {'dmg': 0.35, 'dur': 3} and P['guardbreak'] == {'every': 5, 'mult': 4, 'stun': 0.3} and P['exec'] == {'below': 0.25, 'boss': 0.5, 'dmg': 1.5}
          and txt['sunder'] == 'Hit enemies take +35% damage for 3s.' and txt['guardbreak'] == 'Every 5th attack deals quadruple damage and stuns 0.3s.'
          and txt['exec'] == 'Hits kill normal enemies under 25% HP; bosses and elites under 50% HP take +150%.', (P['sunder'], P['guardbreak'], P['exec'], txt))
    # Seeded: the damage of each hit against a boss, with and without the pick
    r = await page.evaluate("""(()=>{const run=(w,picks,left)=>{seedRnd(7);return pickFight({weapon:w,picks,foes:[{boss:true,hp:1e6,left}],secs:6,rnd:0.99})};
      const main=o=>o.log.filter(x=>x.src==='main'&&x.i===0).map(x=>x.d);
      const s0=run('blunt',{},1),s1=run('blunt',{blunt:{5:'sunder'}},1),g0=run('greatsword',{},1),g1=run('greatsword',{greatsword:{25:'guardbreak'}},1),
        e0=run('greatsword',{},.49),e1=run('greatsword',{greatsword:{30:'exec'}},.49),e2=run('greatsword',{greatsword:{30:'exec'}},.9);
      return {s:[main(s0),main(s1)],g:[main(g0),main(g1)],e:[main(e0),main(e1),main(e2)],dmg:[s0.dmg,g0.dmg]}})()""")
    s0, s1 = r['s']; g0, g1 = r['g']; e0, e1, e2 = r['e']
    sun = len(s1) > 3 and abs(s1[0] - s0[0]) < 1e-6 * s0[0] and all(abs(b / a - 1.35) < 1e-6 for a, b in zip(s0[1:], s1[1:]))
    gb = len(g1) >= 6 and all(abs(b / a - (4 if (k + 1) % 5 == 0 else 1)) < 1e-6 for k, (a, b) in enumerate(zip(g0, g1)))
    ex = len(e1) > 3 and all(abs(b / a - 2.5) < 1e-6 for a, b in zip(e0, e1)) and abs(e2[0] / r['dmg'][1] - 1) < 1e-9
    check('hunter tuning (seeded): Sunder\'s target takes ×1.35 after the first hit; every 5th Guardbreaker hit is ×4; Executioner\'s boss under 50% takes ×2.5, above it nothing extra',
          sun and gb and ex and not errors, (s0[:3], s1[:3], g0[:6], g1[:6], e0[:2], e1[:2], e2[:1], r['dmg']))
    await page.context.close()


async def test_salvage_curve(browser):
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("""[1,50,100].flatMap(il=>[0,1,2,3].map(rar=>[il,rar,salvageGold(il,rar)]))""")
    k, rr = await page.evaluate("[SALVAGE_K,SALVAGE_RAR]")
    gone = await page.evaluate("typeof salvageVal")
    src = '\n'.join(read(f) for f in ('js/progression.js', 'js/combat.js', 'js/ui.js', 'js/input.js', 'js/state.js'))
    card = await page.evaluate("(()=>{const it=makeItem('blunt',50,2);S.inv.push(it);return [salvageGold(50,2),it.ilvl,it.rar]})()")
    check('salvage: salvageGold = SALVAGE_K × 1.10^iLvl × SALVAGE_RAR (today\'s rarity ×1/1.3/1.7/2.3) at item levels 1, 50 and 100; the old 1.08 formula is gone',
          rr == [1, 1.3, 1.7, 2.3] and all(abs(g - k * 1.10 ** il * rr[rar]) < 1e-9 * g for il, rar, g in r) and gone == 'undefined'
          and 'salvageVal' not in src and '5*itemGrowth' not in src and not errors, (k, r[:4], gone))
    await page.context.close()


async def test_declutter(browser):
    """v0.5.8: number suffixes past Qi, cost buttons (headline over cost), talent points header."""
    page, errors = await open_game(browser)
    r = await page.evaluate("""(()=>{update=()=>{};const f=[1.5e18,2.3e19,1e25,9.99e65,1.2e66].map(fmt);
      S.level=50;S.talents={swift:1};S.gold=1e12;dirty();renderPanel();return {f};})()""")
    await page.click('[data-tab=hero]')
    await page.click('[data-k=talents]')
    await page.wait_for_timeout(200)
    h = await page.evaluate("""({pts:document.querySelector('.thead .tl').textContent,reset:document.querySelector('.treset').textContent,tbd:!!document.querySelector('.tbd'),
      swift:document.querySelector('[data-id=swift] .small').textContent})""")
    ok = (r['f'] == ['1.50Qi', '23.0Qi', '10.0Sp', '999Vg', '1.20e66'] and h['pts'] == '4 points · next at Lv 60'
          and h['reset'] == 'Reset' and not h['tbd'] and h['swift'] == '+8% attack speed' and not errors)
    check('declutter: suffixes past Qi (Sp, Vg, then 1.20e66); talents header "4 points · next at Lv 60" with a Reset link (free first); ranked talent shows its total', ok, (r, h, errors))
    await page.close()


async def test_talent_effects(browser):
    """v0.5.10: effect talents (Combo, Arc, Expose, Barrier, Overcharge, Unbreakable, Lucky Find) and the v20 -> v21 talent reset."""
    page, errors = await open_game(browser)
    r = await page.evaluate("""(()=>{const U=update;update=()=>{};const o={},F=TALENT_FX,big=(x,y,el)=>{spawnEnemy(false,x,y,'brute');const e=R.enemies.at(-1);e.hp=e.max=1e12;e.elite=!!el;return e;};
      S.level=200;const st={...stats(),crit:0};resetStage();R.live=false;
      S.talents={combo:1};let t=big(130,200);R.hero.attacks=F.combo.every-1;R.dmgBy={};attack(t,st);o.combo=R.dmgBy.combo/R.dmgBy.main;
      R.dmgBy={};attack(t,st);o.combo2=R.dmgBy.combo||0;
      resetStage();S.talents={arc:1};t=big(130,200);big(150,205);big(140,230);big(400,400);R.dmgBy={};const fx0=R.fx.filter(f=>f.k==='l').length;
      attack(t,{...st,crit:1});o.arc=R.dmgBy.arc/R.dmgBy.main;o.bolts=R.fx.filter(f=>f.k==='l').length-fx0;
      resetStage();S.talents={expose:1};t=big(130,200,true);for(let k=0;k<70;k++)attack(t,st);o.expose=t.expose;const plain=big(130,200);o.exHit=talentHit(t)/talentHit(plain);
      resetStage();S.talents={barrier:1};R.hero.hp=stats().hp;update0(0.01);o.bar=R.barrier/stats().hp;const hp0=R.hero.hp,e=big(130,200);e.dmg=stats().hp*0.1;
      const rnd=Math.random;Math.random=()=>0.99;damageHero(e);o.barHit=[R.hero.hp===hp0,R.barrier/stats().hp];
      resetStage();S.talents={overcharge:1};const e2=big(120,200);R.hero.hp=stats().hp;R.dmgBy={};e2.dmg=stats().hp*0.6;damageHero(e2);R.hero.hp=stats().hp;damageHero(e2);o.over=R.dmgBy.overcharge/(st.dmg*F.overcharge.pct);
      resetStage();S.talents={unbreak:1};spawnEnemy(true);const b=R.enemies.find(x=>x.boss);R.bossEnr=20;o.unb=[enrageMult(b,true),enrageMult(b),talentHit(b)];
      resetStage();S.talents={lucky:1};Math.random=()=>0;const g=S.gold;const g1=big(130,200);g1.hp=1;kill(g1,{});o.lucky=(S.gold-g)/goldFor(stageIdx());Math.random=rnd;
      return o;})()""".replace('update0(0.01)', 'R.hero.immune=0;U(0.01)'))
    near = lambda a, b: abs(a - b) < 1e-6
    ok = (near(r['combo'], 1) and r['combo2'] == 0 and near(r['arc'], 0.8) and r['bolts'] == 2 and r['expose'] == 60 and near(r['exHit'], 1.6)
          and near(r['bar'], 0.25) and r['barHit'][0] and near(r['barHit'][1], 0.15) and r['over'] >= 1 and r['unb'] == [1.5, 3.5, 2]
          and r['lucky'] > 25 and not errors)
    check('talent effects: Combo (every 5th attack +2 hits at 50%), Arc (crit jumps to the 2 nearest for 40% each, 2 bolts), Expose (+1% per hit, max 60), '
          'Barrier (25% max HP absorbs hits), Overcharge (blasts at max HP taken), Unbreakable (Enrage ×1.5 at most, +20% damage per step), Lucky Find (25 kills of gold)', ok, (r, errors))
    await page.context.close()
    old = {'v': 20, 'build': '0.5.9', 'gold': 100, 'dust': 5, 'level': 60, 'xp': 0, 'chapter': 4, 'stage': 2, 'best': 31, 'autoPush': True,
           'training': {'str': 10, 'vit': 2}, 'talents': {'swift': 5, 'sharpen': 3, 'deathblow': 1}, 'respecs': 2, 'lastSave': now()}
    page, errors = await open_game(browser, seed(old))
    m = await page.evaluate("({v:S.v,tal:S.talents,rs:S.respecs,free:talentFree(),cost:respecCost(),gold:S.gold})")
    check('v20 -> v21: talents start empty with every point back (level 60 = 6) and the next reset free; nothing else changes',
          m == {'v': SAVE_V, 'tal': {}, 'rs': 0, 'free': 6, 'cost': 0, 'gold': 100} and not errors, (m, errors))
    await page.context.close()


async def test_skills(browser):
    """v0.5.17: one skill per weapon on a timer; the button fires it when ready; Auto (saved, on by default) fires it by itself;
    Flying Slash hits each enemy in its path once, Falling Hammer hits every enemy near where it lands; a v23 save gets Auto on."""
    page, errors = await open_game(browser)
    r = await page.evaluate("""(()=>{const o={};update=()=>{};o.def=S.autoSkill;S.autoSkill=false;
      const mk=(x,y)=>{spawnEnemy(false,x,y);const e=R.enemies[R.enemies.length-1];e.hp=e.max=1e12;e.x=x;e.y=y;e.vx=e.vy=0;return e;};
      R.enemies=[];R.skills=[];R.skillCd=0;R.dmgBy={};const h=R.hero;h.x=60;h.y=150;h.target=null;
      S.equip.weapon=makeItem('greatsword',5,1);const a=mk(110,150),b=mk(150,152),far=mk(60,60);
      o.cast=castSkill();o.again=castSkill();o.cd=R.skillCd;
      for(let k=0;k<60;k++)stepSkills(1/60);o.slashHit=[a,b,far].map(e=>e.hp<e.max);o.slashDmg=(a.max-a.hp)/stats().dmg;
      for(let k=0;k<120;k++)stepSkills(1/60);o.gone=R.skills.length;
      S.equip.weapon=makeItem('blunt',5,1);R.enemies=[];R.skills=[];R.skillCd=0;const c=mk(170,170),d=mk(180,175),e=mk(30,90);
      castSkill();o.land=[R.skills[0].x,R.skills[0].y];stepSkills(SKILLS.blunt.fall/2);o.early=c.hp===c.max;
      for(let k=0;k<60;k++)stepSkills(1/60);o.hamHit=[c,d,e].map(x=>x.hp<x.max);o.hamDmg=(c.max-c.hp)/stats().dmg;
      R.skillCd=0.01;S.autoSkill=true;R.skills=[];stepSkills(0.02);o.auto=R.skills.length;
      o.cfg=[SKILLS.greatsword.mult,SKILLS.blunt.mult,SKILLS.greatsword.cd,SKILLS.blunt.cd];return o;})()""")
    await page.evaluate("S.autoSkill=false;R.skillCd=3.2;")
    await page.wait_for_timeout(600)
    ui = await page.evaluate("({k:document.getElementById('skb').dataset.k,t:document.getElementById('sktm').textContent,ready:document.getElementById('skb').classList.contains('ready'),auto:document.getElementById('skauto').getAttribute('aria-pressed')})")
    await page.click('#skauto')
    await page.wait_for_timeout(300)
    saved = await page.evaluate("S.autoSkill===true&&document.getElementById('skauto').getAttribute('aria-pressed')!=='false'")
    await page.click('#skauto')
    files = await page.evaluate("Object.values(SPRITES.fx).map(d=>[d.file,SPR[d.file]&&SPR[d.file].img.naturalWidth===d.cell[0]*d.frames])")
    g, m = r['cfg'][0], r['cfg'][1]
    ok = (r['def'] is True and r['cast'] and not r['again'] and abs(r['cd'] - r['cfg'][2]) < 1e-9 and r['slashHit'] == [True, True, False]
          and abs(r['slashDmg'] - g) < 0.01 and r['gone'] == 0 and r['early'] and r['hamHit'] == [True, True, False] and abs(r['hamDmg'] - m) < 0.01
          and r['auto'] == 1 and ui['k'] == 'hammer' and ui['ready'] is False and ui['auto'] == 'false' and saved and all(f[1] for f in files) and len(files) == 3)
    check('skills: one per weapon on a timer (button shows the seconds left); Flying Slash hits each enemy in its path once, Falling Hammer everything where it lands after its fall; Auto (on by default, saved) fires it when ready; effect sheets load',
          ok and not errors, errors or dict(r=r, ui=ui, saved=saved, files=files))
    await page.context.close()
    old = {'v': 23, 'build': '0.5.16', 'gold': 100, 'dust': 5, 'level': 30, 'xp': 0, 'chapter': 1, 'stage': 1, 'best': 5, 'autoPush': True,
           'training': {'str': 4, 'vit': 2}, 'talents': {}, 'respecs': 0, 'codex': {}, 'buyMax': False, 'lastSave': now(), 'inv': []}
    page, errors = await open_game(browser, seed(old))
    m2 = await page.evaluate("({v:S.v,auto:S.autoSkill,str:S.training.str,gold:S.gold})")
    check('v23 -> v24: skills start with Auto on, nothing else changes', m2 == {'v': SAVE_V, 'auto': True, 'str': 4, 'gold': 100} and not errors, (m2, errors))
    await page.context.close()


async def test_home(browser):
    """v0.5.15: Home rows under the arena: never empty, gear upgrade first, at most HOME_ROWS, buttons open the right screen or buy."""
    page, errors = await open_game(browser)
    rows = lambda: page.evaluate("[...document.querySelectorAll('#home .hrow b')].map(b=>b.textContent)")
    await page.evaluate("S.gold=0;S.dust=0;S.inv=[];renderHome()")
    await page.wait_for_timeout(700)
    idle = await rows()
    await page.evaluate("""S.gold=1e12;S.dust=1e6;const w=worn(S.equip)[0];const it=makeItem(w.kind,(w.ilvl||10)+60,3);it.slot=w.slot;S.inv.push(it);renderHome()""")
    await page.wait_for_timeout(700)
    busy = await rows()
    n = await page.evaluate('HOME_ROWS')
    g0 = await page.evaluate('S.gold+S.dust')
    await page.click('#home .hrow .hbuy')
    await page.wait_for_timeout(100)
    paid = await page.evaluate(f'S.gold+S.dust<{g0}')
    await page.click('#home .hrow.up .hgo')
    await page.wait_for_timeout(300)
    gear = await page.evaluate("tab==='gear'&&panelOpen")
    check('home: no rows when nothing can be done (Training is always there), gear upgrade first, at most HOME_ROWS rows, a buy row pays, Gear opens the gear window',
          len(idle) == 0 and busy and busy[0] == 'Gear upgrade ready' and len(busy) <= n and paid and gear and not errors,
          dict(idle=idle, busy=busy, paid=paid, gear=gear, errors=errors))
    await page.context.close()


async def test_home_fit(browser):
    """v0.5.18.1: Home rows fit on phones (3 full rows at 390x844, 2 at 360x740), the ×1/Max switch sits beside the HP bar,
    Training shows "×2 at N" only within 2 levels of a Breakthrough, and plain toasts sit over the arena, not over the Home rows."""
    seed4 = """update=()=>{};S.level=60;S.talents={};S.gold=1e12;S.dust=1e6;for(const p in S.mastery)S.mastery[p].lvl=16;S.picks={greatsword:{},shield:{},blunt:{}};
      const w=worn(S.equip)[0];const it=makeItem(w.kind,(w.ilvl||10)+60,3);it.slot=w.slot;S.inv.push(it);S.training={str:18,vit:12};renderHome();"""
    fit = """(()=>{const h=document.getElementById('home').getBoundingClientRect(),rows=[...document.querySelectorAll('#home .hrow')];
      return {n:rows.length,full:rows.filter(r=>r.getBoundingClientRect().bottom<=h.bottom+0.5).length,hd:!!document.querySelector('#home .trhd'),
       sw:!!document.querySelector('.hprow .tsw [data-a=buyMode]'),cell:Math.round(document.querySelector('.tcl').getBoundingClientRect().height),
       str:document.querySelector('.tcl[data-k=str] .tcn small').textContent,vit:document.querySelector('.tcl[data-k=vit] .tcn small').textContent}})()"""
    out = {}
    for w, h in [(390, 844), (360, 740)]:
        page, errors = await open_game(browser)
        await page.set_viewport_size({'width': w, 'height': h})
        await page.evaluate(seed4)
        await page.wait_for_timeout(700)
        out[w] = await page.evaluate(fit)
        out[w]['errors'] = errors
        if w == 390:
            await page.evaluate("toast('Saved on this device')")
            out['toast'] = await page.evaluate("""(()=>{placeTopToasts();const t=document.getElementById('toasts').getBoundingClientRect(),f=document.getElementById('frame').getBoundingClientRect(),
              m=document.getElementById('home').getBoundingClientRect();return {over:t.top>=f.top&&t.bottom<=f.bottom,clear:t.bottom<=m.top}})()""")
            await page.click('[data-tab=hero]')
            await page.wait_for_timeout(400)
            await page.evaluate("toast('Saved on this device')")
            out['sheet'] = await page.evaluate("""(()=>{placeTopToasts();const t=document.getElementById('toasts').getBoundingClientRect(),h=document.querySelector('.sheet .seg').getBoundingClientRect(),
              n=document.querySelector('.tabs').getBoundingClientRect();return t.top>=h.bottom&&t.bottom<=n.top})()""")
        await page.context.close()
    a, b = out[390], out[360]
    ok = (a['n'] == 4 and a['full'] >= 3 and b['full'] >= 2 and not a['hd'] and a['sw'] and a['cell'] <= 88
          and a['str'] == 'Lv 18 · ×2 at 20' and a['vit'] == 'Lv 12' and out['toast'] == {'over': True, 'clear': True} and out['sheet'] is True and not a['errors'] and not b['errors'])
    check('home fit: 3 full rows at 390x844 and 2 at 360x740, the ×1/Max switch beside the HP bar, Training cards at most 88px with "×2 at N" only near a Breakthrough, '
          'plain toasts over the arena and clear of the Home rows (at the bottom, clear of the sheet header, while a sheet is open)', ok, out)


async def test_collection(browser):
    """v0.5.11: Collection cards from drops and Evolve, Claim adds Codex levels (+0.5% damage and HP each), a full row unlocks a trophy;
    a v21 save fills the Collection from what it owns."""
    page, errors = await open_game(browser)
    r = await page.evaluate("""(()=>{const U=update;update=()=>{};const o={};S.codex={};const d0=stats().dmg,h0=stats().hp;
      S.best=120;dropItem(120,false,100,100);o.cards=Object.keys(S.codex).length;const k=Object.keys(S.codex)[0];o.card=S.codex[k];
      S.codex={};for(let r=0;r<4;r++)codexAdd(makeItem('blunt',60,r));codexAdd(makeItem('blunt',160,2));o.newN=codexNew();o.lv0=codexLvl();o.tro0=trophy('blunt');
      codexClaim();o.lv=codexLvl();o.tro=trophy('blunt');o.dmg=stats().dmg/d0;o.hp=stats().hp/h0;
      const it=makeItem('helmet',30,0);S.inv.push(it);S.dust=1e6;for(let i=0;i<1;i++)S.inv.push(makeItem('helmet',10,0));evolve(it);o.evo=!!S.codex['helmet:1'];
      return o;})()""")
    await page.wait_for_timeout(600)  # Home refreshes twice a second
    dot = await page.evaluate("!document.getElementById('codexdot').hidden")
    await edge_view(page, 'codex')
    await page.wait_for_timeout(200)
    ui = await page.evaluate("""({title:document.getElementById('sheettitle').textContent,rows:document.querySelectorAll('.crow').length,cards:document.querySelectorAll('.crow .colc').length,
      lit:document.querySelectorAll('.crow .colc:not(.off)').length,news:document.querySelectorAll('.colc.new').length,claim:!!document.querySelector('[data-a=claim]'),
      tro:document.querySelectorAll('.tro.on').length,lv:document.querySelector('.chead .lv').textContent})""")
    await page.click('[data-a=claim]')
    await page.wait_for_timeout(200)
    after = await page.evaluate("({n:codexNew(),claim:!!document.querySelector('[data-a=claim]')})")
    near = lambda a, b: abs(a - b) < 1e-6
    ok = (r['cards'] == 1 and r['card'] == {'b': 3, 'c': 0} and r['newN'] == 4 * 2 + 2 and r['lv0'] == 0 and not r['tro0'] and r['lv'] == 10 and r['tro']
          and near(r['dmg'], 1.05) and near(r['hp'], 1.05) and r['evo'] and dot and ui['title'] == 'Collection' and ui['rows'] == 7 and ui['cards'] == 28
          and ui['news'] >= 1 and ui['claim'] and ui['tro'] == 1 and after == {'n': 0, 'claim': False} and not errors)
    check('collection: drops and Evolve add cards (best tier), Claim turns them into Codex levels (+0.5% damage and HP each), four rarities claimed = trophy; '
          'Gear › Collection shows 7 rows of 4 cards, NEW cards and a Claim button, a dot on the button', ok, (r, dot, ui, after, errors))
    await page.context.close()
    old = {'v': 21, 'build': '0.5.10', 'gold': 100, 'dust': 5, 'level': 30, 'xp': 0, 'chapter': 1, 'stage': 1, 'best': 5, 'autoPush': True,
           'training': {'str': 1, 'vit': 1}, 'talents': {}, 'respecs': 0, 'lastSave': now(),
           'inv': [{'id': 'a', 'kind': 'ring', 'ilvl': 70, 'rar': 2, 'locked': False, 'slot': 'ring', 'main': 0.1, 'sub': 0.02, 'lines': []}]}
    page, errors = await open_game(browser, seed(old))
    m = await page.evaluate("({v:S.v,ring:S.codex['ring:2'],n:Object.keys(S.codex).length,lv:codexLvl()})")
    check('v21 -> v22: the Collection starts with what you own, ready to claim (no Codex levels yet)',
          m['v'] == SAVE_V and m['ring'] == {'b': 2, 'c': 0} and m['n'] >= 2 and m['lv'] == 0 and not errors, (m, errors))
    await page.context.close()


async def test_hero_rework(browser):
    """v0.5.7: Training is Strength and Vitality with Breakthroughs; talents: points by level, tier gates, one capstone, reset cost, stats and
    combat effects; a v19 save's old training gold comes back."""
    page, errors = await open_game(browser)
    r = await page.evaluate("""(()=>{update=()=>{};const o={};
      o.mult=[trainMult('str',9),trainMult('str',10),trainMult('str',25)];o.cost=[trainCost('str',8)/trainCost('str',7),trainCost('str',9)/trainCost('str',8)];
      o.pts=[talentPts(9),talentPts(10),talentPts(19),talentPts(20),talentPts(85)];
      S.level=10;const d0=stats().dmg;o.free=talentFree();
      const t=id=>TALENTS.find(x=>x.id===id);o.gate=canRank(t('brutal'));
      S.level=95;S.talents={swift:2};o.gate2=canRank(t('brutal'));S.talents={swift:3};o.tier2=canRank(t('brutal'));o.tier3=canRank(t('pressure'));
      S.talents={swift:3,keen:3,brutal:2};o.cap=canRank(t('expose'));S.talents.expose=1;o.other=canRank(t('rampage'));
      const s1=stats();o.dmg=s1.dmg/d0;o.crit=s1.crit;o.aps=s1.aps/WEP[S.equip.weapon.kind].aps;
      o.reset=[respecCost()];S.respecs=1;o.reset.push(respecCost()/goldFor(Math.max(0,S.best)));S.respecs=3;o.reset.push(respecCost()/goldFor(Math.max(0,S.best)));
      S.talents={tough:3,plating:3,wall:3,jugg:1};const s2=stats(),s3=stats(S.equip,{talents:true});o.jugg=s2.dmg/s3.dmg;o.ba=s2.block+s2.armour;
      S.best=3;S.talents={};let g=S.gold;applyOffline(3600);o.off0=S.gold-g;S.talents={night:2,moonlight:1};g=S.gold;applyOffline(3600);o.off1=(S.gold-g)/o.off0;$('modal').classList.remove('show');
      return o;})()""")
    near = lambda a, b: abs(a - b) < 1e-6
    ok = (r['mult'] == [1.9, 4, 14] and near(r['cost'][0], 1.7) and near(r['cost'][1], 1.7 * 5) and r['pts'] == [0, 1, 1, 2, 8] and r['free'] == 1 and not r['gate']
          and not r['gate2'] and r['tier2'] and not r['tier3'] and r['cap'] and not r['other'] and near(r['dmg'], (1 + 0.05 * 94) / (1 + 0.05 * 9)) and near(r['crit'], 0.14) and near(r['aps'], 1.24)
          and r['reset'][0] == 0 and near(r['reset'][1], 600) and near(r['reset'][2], 1200) and near(r['jugg'], 1 + r['ba']) and 1.25 < r['off1'] < 1.7)
    check('hero rework: Breakthrough x2 every 10 levels (its level costs x5), points at level 10 then every 10, tier gates 3/6/8, one capstone per branch, '
          'talent stats, Juggernaut, offline talents raise the kill cap (+27 points = about x1.42 gold, drops vary), first reset free then 600 grunts of gold +50% each', ok and not errors, (r, errors))
    await page.evaluate("S.level=40;S.gold=1e9;S.talents={};S.respecs=0;dirty();")
    await page.click('[data-tab=hero]')
    await tap(page, '.seg [data-k=talents]')
    await tap(page, '[data-a=talent][data-id=swift]')
    ui = await page.evaluate("""({r:S.talents.swift,dot:!!document.querySelector('.seg [data-k=talents] .dot'),locked:document.querySelectorAll('.tcard.tal.locked').length,
      need:[...document.querySelectorAll('.tgate')].map(g=>g.classList.contains('open')?'open':g.textContent),reset:document.querySelector('[data-a=respec]')?.textContent})""")
    await tap(page, '[data-a=respec]')
    after = await page.evaluate("({t:S.talents,n:S.respecs,gold:S.gold})")
    check('hero rework: the Talents view ranks a talent, shows locked tiers and their gates (3 / 6 / 8 points), and a free first reset',
          ui['r'] == 1 and ui['dot'] and ui['locked'] == 6 and ui['need'] == ['open', '3', '6', '8'] and ui['reset'] == 'Reset'
          and after == {'t': {}, 'n': 1, 'gold': 1e9} and not errors, (ui, after, errors))
    await page.context.close()
    old = {'v': 19, 'build': '0.5.6.1', 'gold': 100, 'dust': 5, 'level': 30, 'xp': 0, 'chapter': 4, 'stage': 2, 'best': 31, 'autoPush': True,
           'training': {'str': 10, 'vit': 2, 'haste': 3, 'prec': 0, 'fer': 1}, 'lastSave': now()}
    page, errors = await open_game(browser, seed(old))
    m = await page.evaluate("""(()=>{const sp=(c,g,l)=>c*(g**l-1)/(g-1),old=sp(15,1.6,10)+sp(15,1.6,2)+sp(40,1.9,3)+sp(30,1.7,1);
      let now=0;for(const k in S.training)for(let l=0;l<S.training[k];l++)now+=trainCost(k,l);
      return {v:S.v,t:S.training,tal:S.talents,back:S.gold-100+now-old}})()""")
    check('v19 → v20: Haste, Precision and Ferocity are refunded; Strength and Vitality keep the levels their gold buys on the new curve, the rest comes back',
          m['v'] == SAVE_V and sorted(m['t']) == ['str', 'vit'] and m['t']['str'] >= 7 and m['tal'] == {} and abs(m['back']) < 1e-6 * max(1, abs(m['back']) + 1e4) and not errors, (m, errors))
    await page.context.close()


async def test_skills_page(browser):
    """v0.5.18: Hero › Skills shows the equipped weapon's skill (what it does, damage %, cooldown, its share of this session's
    damage), an Auto switch tied to the arena's Auto tag, and 3 upgrade slots that open at weapon Mastery SKILL_SLOTS."""
    page, errors = await open_game(browser)
    await page.evaluate("update=()=>{};S.equip.weapon=makeItem('greatsword',5,1);S.mastery.greatsword.lvl=9;S.autoSkill=true;R.dmgBy={main:300,skill:100};dirty();")
    await page.click('[data-tab=hero]')
    await tap(page, '.seg [data-k=skills]')
    q = """(()=>{const p=document.getElementById('panel'),t=s=>[...p.querySelectorAll(s)].map(e=>e.textContent.trim());
      return {name:t('.skcard b')[0],desc:t('.skcard .small')[0],tiles:t('.skcard .stile .sv'),
       slots:[...p.querySelectorAll('.skslot')].map(e=>e.classList.contains('open')),lock:t('.skslot:not(.open) .small'),
       sw:p.querySelector('[data-a=autoSkill][role=switch]')?.getAttribute('aria-checked')}})()"""
    a = await page.evaluate(q)
    await page.evaluate("S.mastery.greatsword.lvl=10;dirty();")
    await page.wait_for_timeout(100)
    b = await page.evaluate(q)
    await tap(page, '#panel [data-a=autoSkill]')
    off = await page.evaluate("[S.autoSkill,document.getElementById('skauto').getAttribute('aria-pressed'),document.querySelector('#panel [data-a=autoSkill]').getAttribute('aria-checked')]")
    await page.evaluate("S.equip.weapon=makeItem('blunt',5,1);R.dmgBy={};dirty();")
    await page.wait_for_timeout(100)
    c = await page.evaluate(q)
    cfg = await page.evaluate("[SKILL_SLOTS,SKILLS.greatsword.d,SKILLS.blunt.d]")
    ok = (cfg[0] == [10, 20, 30] and a['name'] == 'Flying Slash' and a['desc'] == cfg[1] and a['tiles'] == ['400%', '8 s', '25%']
          and a['slots'] == [False, False, False] and a['lock'] == ['Mastery 10', 'Mastery 20', 'Mastery 30'] and a['sw'] == 'true'
          and b['slots'] == [True, False, False] and off == [False, 'false', 'false']
          and c['name'] == 'Falling Hammer' and c['desc'] == cfg[2] and c['tiles'] == ['600%', '10 s', '–'])
    check('skills page: Hero › Skills shows the equipped skill (what it does, damage %, cooldown, share of damage), an Auto switch tied to the arena tag, '
          'and upgrade slots that open at weapon Mastery 10 / 20 / 30', ok and not errors, errors or dict(a=a, b=b, off=off, c=c, cfg=cfg))
    await page.context.close()


async def test_hidden_is_hidden(browser):
    """An element with the hidden attribute is never on the screen, whatever display rule its class has."""
    page, errors = await open_game(browser)
    bad = await page.evaluate("""[...document.querySelectorAll('[id]')].filter(e=>{const h=e.hidden;e.hidden=true;
        const shown=getComputedStyle(e).display!=='none';e.hidden=h;return shown;}).map(e=>e.id)""")
    check('hidden: no display rule shows an element that has the hidden attribute', bad == [] and not errors, (bad, errors))
    await page.context.close()


async def test_skill_hold_tip(browser):
    """v0.5.18.2: holding the skill button SKILL_HOLD seconds shows a tip (name, what it does, damage %) and doesn't cast;
    letting go hides it (on the screen, not only its hidden attribute: a display rule can beat that); a short tap still casts."""
    page, errors = await open_game(browser)
    ready = """S.autoSkill=false;R.skills=[];R.skillCd=0;R.enemies=[];spawnEnemy(false,120,150);const e=R.enemies[0];e.hp=e.max=1e12;e.vx=e.vy=0;"""
    await page.evaluate("update=()=>{};S.equip.weapon=makeItem('greatsword',5,1);" + ready)
    await page.wait_for_timeout(200)
    hold = await page.evaluate('SKILL_HOLD')
    await page.hover('#skb')
    await page.mouse.down()
    await page.wait_for_timeout(int(hold * 1000) + 150)
    held = await page.evaluate("""(()=>{const t=document.getElementById('sktip');return {shown:!!t&&t.checkVisibility(),text:t?t.textContent:'',cd:R.skillCd}})()""")
    await page.mouse.up()
    await page.wait_for_timeout(100)
    after = await page.evaluate("({hidden:!document.getElementById('sktip').checkVisibility(),cd:R.skillCd,n:R.skills.length})")
    await page.evaluate(ready)
    await page.click('#skb')
    await page.wait_for_timeout(100)
    tap = await page.evaluate("({cd:R.skillCd>0,hidden:!document.getElementById('sktip').checkVisibility()})")
    K = await page.evaluate("[SKILLS.greatsword.n,SKILLS.greatsword.d]")
    ok = (hold == 0.4 and held['shown'] and K[0] in held['text'] and K[1] in held['text'] and '400% damage' in held['text'] and held['cd'] == 0
          and after == {'hidden': True, 'cd': 0, 'n': 0} and tap == {'cd': True, 'hidden': True})
    check('skill hold tip: holding the button 0.4 s shows name, what it does and damage %, without casting; letting go hides it; a short tap casts',
          ok and not errors, errors or dict(held=held, after=after, tap=tap))
    await page.context.close()


async def test_talents_look(browser):
    """v0.5.12: each branch has its colour, the spine fills with points spent, + only where a point can go, rank diamonds, wide effect cards."""
    page, errors = await open_game(browser)
    await page.evaluate("update=()=>{};S.level=98;S.talents={swift:3,keen:2,combo:1,brutal:1,arc:1};R.tb='fury';dirty();")
    await page.click('[data-tab=hero]')
    await tap(page, '.seg [data-k=talents]')
    r = await page.evaluate("""(()=>{const sp=document.querySelector('.tspine'),cs=getComputedStyle(sp),q=s=>[...document.querySelectorAll(s)];
      return {bc:cs.getPropertyValue('--bc').trim(),want:getComputedStyle(document.documentElement).getPropertyValue('--fury').trim(),fill:sp.style.getPropertyValue('--fillh'),
       plus:q('.tplus').map(b=>b.dataset.id),pips:q('[data-id=keen] .pips i.on').length,feat:q('.tcard.tal.feat').map(c=>c.dataset.id),
       gates:q('.tgate.open').length,icons:q('.tcard.tal svg').length}})()""")
    await tap(page, '.bseg [data-k=aegis]')
    a = await page.evaluate("getComputedStyle(document.querySelector('.tspine')).getPropertyValue('--bc').trim()===getComputedStyle(document.documentElement).getPropertyValue('--aegis').trim()")
    ok = (r['bc'] == r['want'] and r['fill'] == '100%' and sorted(r['plus']) == ['brutal', 'expose', 'keen', 'pressure', 'rampage'] and r['pips'] == 2
          and sorted(r['feat']) == ['arc', 'combo', 'expose', 'rampage'] and r['gates'] == 4 and r['icons'] == 8 and a)
    check('talents look: branch colour (Fury orange, Aegis cyan), the spine full at 8 points, a + only where a point can go, rank diamonds, '
          'wide cards for effects and capstones, an icon on every talent', ok and not errors, (r, a, errors))
    await page.context.close()


async def test_dark_matter(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("""()=>{update=()=>{};S.autoPush=false;const o={},rnd=Math.random;let drops=0;dropItem=()=>{drops++;};
      const boss=i=>{setIdx(i);spawnEnemy(true);kill(R.enemies.at(-1),{});},champ=i=>{setIdx(i);R.champ={t:0,e:null};spawnChampion();kill(R.enemies.find(e=>e.champ&&!e.dead),{});};
      const line=i=>{setIdx(i);updateHud();return document.getElementById('sttxt').textContent;};
      S.dm=0;S.dmMeter=0;S.best=8;o.lineFirst=line(9);boss(9);o.first=S.dm;o.firstDrops=drops>0;
      S.best=48;o.lineWorld=line(49);boss(49);o.world=S.dm-o.first;
      S.best=49;drops=0;S.dm=0;o.lineRepeat=line(49);o.meter=[];for(let k=0;k<5;k++){boss(49);o.meter.push([S.dmMeter,S.dm]);}o.repeatDrops=drops;
      o.lineOld=line(9);for(let k=0;k<5;k++)boss(9);o.old=[S.dmMeter,S.dm];
      S.dm=0;Math.random=()=>0;champ(44);o.champHit=S.dm;champ(4);o.champOld=S.dm;Math.random=()=>0.99;champ(44);o.champMiss=S.dm;Math.random=rnd;
      S.dm=2;S.lastSave=Date.now();applyOffline(5*3600);o.offline=S.dm;
      const pill=document.getElementById('dmpill');updateHud();o.pill=[pill.hidden,document.getElementById('dm').textContent];S.dm=0;updateHud();o.pill0=pill.hidden;
      o.cfg=[DARK_MATTER.boss,DARK_MATTER.world,DARK_MATTER.meter,DARK_MATTER.champ,DARK_MATTER.back];return o;}""")
    want = dict(lineFirst='First kill: 1 Dark Matter', first=1, firstDrops=True, lineWorld='First kill: 3 Dark Matter', world=3, lineRepeat='Dark Matter 0 / 5',
                meter=[[1, 0], [2, 0], [3, 0], [4, 0], [0, 1]], repeatDrops=0, lineOld='', old=[0, 1], champHit=1, champOld=1, champMiss=1, offline=2,
                pill=[False, '2'], pill0=True, cfg=[1, 3, 5, 0.05, 1])
    check('Dark Matter: 1 for a first boss kill, 3 for a World boss; repeat kills drop no items and 5 of them give 1; champions have a 5% chance; old chapters and offline time give none; the counter shows only when you own some',
          r == want and not errors, errors or {k: (r.get(k), want[k]) for k in want if r.get(k) != want[k]})
    await page.context.close()
    old = {'v': 24, 'build': '0.5.18.2', 'gold': 100, 'dust': 5, 'level': 30, 'xp': 0, 'chapter': 1, 'stage': 1, 'best': 49, 'autoPush': True, 'autoSkill': True,
           'training': {'str': 4, 'vit': 2}, 'talents': {}, 'respecs': 0, 'codex': {}, 'buyMax': False, 'bossDay': {'d': '2026-12-1', 'c': {'9': 3}}, 'lastSave': now(), 'inv': []}
    page, errors = await open_game(browser, seed(old))
    m = await page.evaluate("({v:S.v,dm:S.dm,meter:S.dmMeter,day:'bossDay' in S,gold:S.gold,best:S.best})")
    check('v24 -> v25: bosses already beaten pay their Dark Matter (5 chapters, one World boss = 7), the daily boss limit is gone, nothing else changes',
          m == {'v': SAVE_V, 'dm': 7, 'meter': 0, 'day': False, 'gold': 100, 'best': 49} and not errors, (m, errors))
    await page.context.close()
    page, errors = await open_game(browser, seed({**old, 'best': 5}))
    m = await page.evaluate("S.dm")
    check('v24 -> v25: a save that has beaten no boss starts with no Dark Matter', m == 0 and not errors, (m, errors))
    await page.context.close()


async def test_anomaly(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("""()=>{update=()=>{};const o={},A=ANOMALY,rnd=Math.random,near=(a,b)=>Math.abs(a-b)<1e-6;
      const row=()=>{homeKey='';renderHome();return !!document.querySelector('#home [data-a="anomScan"]');};
      S.best=33;setIdx(20);S.dm=0;S.gold=100;S.mastery.greatsword.lvl=12;o.row0=row();S.dm=2;o.row1=row();
      const sc=[...anomScan()];o.scan=[sc.length,sc.every(k=>ANOMALY.twists[k]),new Set(sc).size===sc.length,JSON.stringify(anomScan())===JSON.stringify(sc)];
      S.anom.scan=['well','meteor','well'];anomAction({dataset:{a:'anomScan'}});o.cards=document.querySelectorAll('#mcard .ancard').length;o.cost=document.querySelector('#mcard .anenter .cc').textContent;
      o.enter=anomEnter(0);o.open=S.anom.run;o.in=[S.dm,R.anom.tw,R.anom.i,R.anom.wave,isBoss(),stageIdx(),S.chapter,S.stage,R.pulls.length,row()];
      updateHud();o.hud=[document.getElementById('stagelbl').textContent,document.getElementById('stnum').textContent,document.getElementById('sttxt').textContent,document.getElementById('anleave').hidden,document.getElementById('push').hidden];
      const g0=S.gold,x0=S.xp,l0=S.level,m0=S.mastery.greatsword.xp,inv0=S.inv.length;let drops=0;const d0=dropItem;dropItem=()=>{drops++;};
      const one=()=>{spawnEnemy(false,100,200,'grunt');const e=R.enemies.at(-1);hit(e,e.hp+1,{});};
      let n=0;while(R.anom.wave===1&&n++<200)one();o.wave2=[R.anom.wave,R.threat];n=0;while(R.anom.wave===2&&n++<200)one();n=0;while(!R.champ&&n++<200)one();
      o.champ=[R.anom.wave,!!R.champ,R.clear];o.noPay=[S.gold===g0,S.xp===x0&&S.level===l0,S.mastery.greatsword.xp===m0,drops,S.best];dropItem=d0;
      spawnChampion();R.anom.t=140;kill(R.champ.e,{});o.cleared=R.clear;endStage();
      o.shut=S.anom.run;o.win2=[R.anom,S.anom.depth,S.dm,S.anom.imp.drag,S.anom.slots[0],S.anom.scan,S.chapter,S.stage,S.best,R.anomRes.stars,R.anomRes.got];
      o.sheet=[document.querySelectorAll('#mcard .anstars i.on').length,!!document.querySelector('#mcard .anwon'),document.getElementById('modal').classList.contains('show')];
      o.stars=[anomStars(105),anomStars(105.1),anomStars(150),anomStars(150.1)];
      S.anom.scan=['well','well','well'];anomEnter(0);o.depth2=R.anom.i;R.anom.t=200;R.clear=true;endStage();o.win1=[S.anom.depth,S.dm,R.anomRes.stars,R.anomRes.deep];
      S.anom.scan=['meteor','well','well'];anomEnter(0);R.death=true;endStage();o.lost=[S.anom.depth,S.dm,R.anomRes.win,S.anom.imp.impact===undefined];
      S.dm=1;S.anom.scan=['well','well','well'];anomEnter(0);R.anom.t=A.limit-0.01;anomStep(0.02);o.late=R.death;endStage();o.noDm=anomEnter(0);
      // twists
      S.dm=5;S.anom.scan=['well','meteor','well'];anomEnter(0);spawnEnemy(false,ARENA_W/2+100,GROUND_MID,'grunt');let e=R.enemies.at(-1);anomStep(1);o.well=near(ARENA_W/2+100-e.x,A.twists.well.pull);
      spawnEnemy(false,ARENA_W/2+200,GROUND_MID,'grunt');e=R.enemies.at(-1);const x1=e.x;anomStep(1);o.wellFar=e.x===x1;R.anom.t=999;R.death=true;endStage();
      S.anom.scan=['well','meteor','well'];anomEnter(1);const T=A.twists.meteor;anomStep(T.every-0.01);o.met0=R.meteors.length;anomStep(0.02);const m=R.meteors[0];o.met1=[R.meteors.length,m.tw,near(m.t,T.warn-0.02)];
      m.x=R.hero.x;m.y=R.hero.y;spawnEnemy(false,m.x+10,m.y,'grunt');e=R.enemies.at(-1);const hp=R.hero.hp,eh=e.hp;R.hero.immune=0;anomStep(T.warn);
      o.land=[R.meteors.length,near((eh-e.hp)/e.max,T.foe),near(hp-R.hero.hp,enemyDmg(stageIdx())*T.hero*(1-stats().armour))];
      R.barrier=1e9;const hb=R.hero.hp;damageHero({dmg:5},true);o.barrier=R.hero.hp===hb;R.barrier=0;o.clock=[anomClock(106),anomClock(151)];
      R.death=R.clear=true;endStage();o.both=R.anomRes.win;anomEnter(1);adoptState(JSON.parse(JSON.stringify(S)));o.adopt=R.anom;
      // Imprints: only in a slot the weapon's Mastery has opened; they work in story fights
      S.anom.imp={drag:1,impact:1};S.anom.slots=['drag','impact',null];S.mastery.greatsword.lvl=20;setIdx(20);const K=SKILLS.greatsword;
      spawnEnemy(false,R.hero.x+40,R.hero.y,'grunt');e=R.enemies.at(-1);e.hp=e.max=1e12;R.skillCd=0;S.autoSkill=false;castSkill();const f=R.skills[0],ex=e.x;for(let k=0;k<40;k++)stepSkills(0.05);
      o.slashDrag=[!!e.drag,near(e.drag.t,A.imprints.drag.slash.px/K.speed)];o.slashImpact=[R.meteors.length,near(R.meteors[0]?.d,stats().dmg*A.imprints.impact.slash.mult)];
      anomStep(1);o.dragMove=near(e.x-ex,A.imprints.drag.slash.px);
      setIdx(20);S.mastery.greatsword.lvl=5;spawnEnemy(false,R.hero.x+40,R.hero.y,'grunt');e=R.enemies.at(-1);e.hp=e.max=1e12;R.skillCd=0;castSkill();for(let k=0;k<40;k++)stepSkills(0.05);o.locked=[!e.drag,R.meteors.length,imprintOn('drag')];
      setIdx(20);R.enemies=[];R.meteors=[];R.pulls=[];S.mastery.blunt.lvl=20;const ham={x:100,y:200,d:600};const wk=S.equip.weapon.kind;S.equip.weapon.kind='blunt';imprintHammer(ham);S.equip.weapon.kind=wk;
      o.hammer=[R.pulls.length,R.pulls[0]?.t,R.meteors.length,near(R.meteors[0]?.d,600/SKILLS.blunt.mult*A.imprints.impact.hammer.mult)];
      S.mastery.greatsword.lvl=12;S.anom.slots=[null,null,null];const cyc=[];for(let k=0;k<3;k++){imprintCycle(0);cyc.push(S.anom.slots[0]);}S.anom.slots=[null,'drag',null];imprintCycle(0);cyc.push(S.anom.slots[0]);o.cycle=cyc;
      return o;}""")
    want = dict(row0=False, row1=True, scan=[3, True, True, True], cards=3, cost='1 Dark Matter', enter=True, open=True, **{'in': [1, 'well', 33, 1, False, 33, 3, 1, 1, False]},
                hud=['Gravity Well · Depth 1', 'Wave 1/3', '0:00 / 1:45', False, True], wave2=[2, 0], champ=[3, True, False], noPay=[True, True, True, 0, 33], cleared=True, shut=False,
                win2=[None, 2, 2, 1, 'drag', None, 3, 1, 33, 2, 'drag'], sheet=[2, True, True], stars=[3, 2, 2, 1], depth2=34, win1=[2, 1, 1, False],
                lost=[2, 0, False, True], late=True, noDm=False, well=True, wellFar=True, met0=0, met1=[1, True, True], land=[0, True, True], barrier=True, clock=['1:46 / 2:30', '2:31 / 4:00'], both=True, adopt=None,
                slashDrag=[True, True], dragMove=True, slashImpact=[1, True], locked=[True, 0, False], hammer=[1, 2, 2, True], cycle=['drag', 'impact', None, 'impact'])
    check('anomaly: the Home row and scan (3 different twists, 1 Dark Matter); a run fights at best stage + Depth, pays nothing while it runs, has 3 waves then a champion; '
          'stars by time; 2 stars go one Depth deeper, refund and give the Imprint; 1 star, a loss, the time limit give nothing; Gravity Well pulls, meteors hit both sides; '
          'Imprints change the skill only in an open slot',
          r == want and not errors, errors or {k: (r.get(k), want[k]) for k in want if r.get(k) != want[k]})
    await page.context.close()
    old = {'v': 25, 'build': '0.5.19', 'gold': 100, 'dust': 5, 'dm': 4, 'dmMeter': 2, 'level': 30, 'xp': 0, 'chapter': 1, 'stage': 1, 'best': 12, 'autoPush': True, 'autoSkill': True,
           'training': {'str': 4, 'vit': 2}, 'talents': {}, 'respecs': 0, 'codex': {}, 'buyMax': False, 'lastSave': now(), 'inv': []}
    page, errors = await open_game(browser, seed(old))
    m = await page.evaluate("({v:S.v,anom:S.anom,dm:S.dm,meter:S.dmMeter,gold:S.gold,run:R.anom})")
    check('v25 -> v26: anomalies start at Depth 1 with no Imprints; Dark Matter and everything else is kept',
          m == {'v': SAVE_V, 'anom': {'depth': 1, 'scan': None, 'run': False, 'imp': {}, 'slots': [None, None, None]}, 'dm': 4, 'meter': 2, 'gold': 100, 'run': None} and not errors, (m, errors))
    await page.context.close()
    open_run = dict(old, v=SAVE_V, build='0.5.20', anom={'depth': 3, 'scan': ['well', 'meteor'], 'run': True, 'imp': {'drag': 1}, 'slots': ['drag', None, None]})
    page, errors = await open_game(browser, seed(open_run))
    m = await page.evaluate("({anom:S.anom,dm:S.dm,run:R.anom,toast:document.getElementById('toasts').innerText,saved:(saveGame(),JSON.parse(JSON.stringify(S)).anom.run)})")
    check('a save with a run still open (the game was closed during it): the run is lost with a message, a new scan comes up, Depth, Imprints and Dark Matter stay',
          m['anom'] == {'depth': 3, 'scan': None, 'run': False, 'imp': {'drag': 1}, 'slots': ['drag', None, None]} and m['dm'] == 4 and m['run'] is None
          and 'run lost' in m['toast'] and m['saved'] is False and not errors, (m, errors))
    await page.context.close()


async def test_anomaly_result(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("""async()=>{update=()=>{};const o={},A=ANOMALY,near=(a,b)=>Math.abs(a-b)<1e-6,q=s=>document.querySelector('#mcard '+s);
      S.best=33;setIdx(20);S.dm=5;S.anom.scan=['well','meteor'];R.dmgBy={main:1000,skill:500};anomEnter(0);
      o.tint=[anomTint(),(R.anom.t=A.fade/2,near(anomTint(),A.tintA/2)),(R.anom.t=5,anomTint()===A.tintA)];
      R.live=true;const fx0=R.fx.length;R.threat=STAGE_THREAT-0.5;spawnEnemy(false,100,200,'grunt');let e=R.enemies.at(-1);hit(e,e.hp+1,{});R.live=false;
      o.wave=[R.anom.wave,R.fx.filter(f=>f.k==='r'&&f.r===A.waveR).length];
      R.anom.dmg0={...R.dmgBy};R.dmgBy.main+=600;R.dmgBy.skill+=300;R.dmgBy.imprint=60;R.dmgBy.cleave=30;R.dmgBy.arc=10;R.dmgBy.twist=5;
      updateHud();const tx=document.getElementById('sttxt');R.anom.t=A.stars[1]-A.warnS-1;updateHud();o.warn=[tx.classList.contains('warn')];R.anom.t=A.stars[1]-A.warnS+1;updateHud();o.warn.push(tx.classList.contains('warn'));
      R.anom.t=A.stars[1]+1;updateHud();o.warn.push(tx.classList.contains('warn'));
      R.meteors.push({x:50,y:200,t:0.01,warn:1,r:40,d:1});anomStep(0.02);o.scorch=[R.scorch.length,near(R.scorch[0].t,A.scorch)];anomStep(A.scorch);o.scorch.push(R.scorch.length);
      R.anom.t=120;S.fx=false;R.clear=true;endStage();const res=R.anomRes;
      o.bars=res.bars.map(b=>[b[0],Math.round(b[1]*1000)]);o.rows=[...document.querySelectorAll('#mcard .anbars span:nth-child(3n+1)')].map(x=>x.textContent);
      o.calm=[q('.anstars').classList.contains('calm'),q('#antime').textContent,q('.anhint2').textContent,q('.annote').textContent];
      o.fade=[near(R.anomFade,A.fade),near(anomTint(),A.tintA)];anomStep(A.fade/2);o.fade.push(near(anomTint(),A.tintA/2));anomStep(A.fade);o.fade.push(anomTint());
      o.story=(document.getElementById('modal').classList.remove('show'),updateHud(),tx.classList.contains('warn'));
      S.fx=true;S.anom.scan=['well','meteor'];anomEnter(0);R.anom.t=200;R.clear=true;endStage();o.live=[q('.anstars').classList.contains('calm'),q('#antime').textContent,q('.anhint2').textContent,q('.annote').textContent];
      await new Promise(f=>setTimeout(f,A.count*1000+250));o.counted=q('#antime').textContent;
      S.anom.scan=['well','meteor'];anomEnter(0);R.anom.t=90;R.clear=true;endStage();o.three=[!!q('.anhint2'),document.querySelectorAll('#mcard .anstars i.on').length];
      S.anom.scan=['well','meteor'];anomEnter(0);R.death=true;endStage();o.lost=[q('#antime').textContent,!!q('.anbars'),!!q('.anhint2')];
      return o;}""")
    want = dict(tint=[0, True, True], wave=[2, 1], warn=[False, True, False], scorch=[1, True, 0],
                bars=[['Attacks', 597], ['Skill', 299], ['Imprints', 60], ['Mastery', 30]], rows=['Attacks', 'Skill', 'Imprints', 'Mastery'],
                calm=[True, 'Cleared in 2:00', '15 s faster for 3 stars', 'Dark Matter refunded · Depth 2 is open'], fade=[True, True, True, 0], story=False,
                live=[False, 'Cleared in 0:00', '50 s faster for 2 stars', '2 stars or more open the next Depth'], counted='Cleared in 3:20', three=[False, 3], lost=['Run lost', False, False])
    check('anomaly result and polish: the tint fades in and out, a new wave rings, the clock warns 10 s before a star is lost, meteors leave a mark; '
          'the result shows the top 4 damage sources, the next-star hint, and counts the time up (not with Screen effects off)',
          r == want and not errors, errors or {k: (r.get(k), want[k]) for k in want if r.get(k) != want[k]})
    await page.context.close()


async def test_map_rift(browser):
    # Every chapter of the two worlds with art, at a phone and a desktop size: the rift stays on the map, clear of nodes and labels
    FIT = """()=>{const out=[],box=r=>{const b=r.getBoundingClientRect();return [b.left,b.top,b.right,b.bottom];},hit=(a,b)=>a[0]<b[2]&&b[0]<a[2]&&a[1]<b[3]&&b[1]<a[3];
      for(let c=0;c<10;c++){S.best=c*10+3;setIdx(S.best);S.dm=1;openMap();const el=document.querySelector('#mplanet .mrift');if(!el){out.push([c,'none']);closeMap();continue;}
       const r=box(el),area=box(document.getElementById('mapin')),all=[...document.querySelectorAll('#mplanet .mlab')].map(box),mid=b=>[(b[0]+b[2])/2,(b[1]+b[3])/2],m=mid(r);
       if([...document.querySelectorAll('#mplanet .mnod')].map(box).map(mid).some(q=>Math.hypot(q[0]-m[0],q[1]-m[1])<46))out.push([c,'on a node']);
       if(r[0]<area[0]||r[2]>area[2]||r[1]<area[1]||r[3]>area[3])out.push([c,'off']);if(all.some(b=>hit(r,b)))out.push([c,'overlap']);
       if(r[2]-r[0]<44||r[3]-r[1]<44)out.push([c,'small']);closeMap();}
      return out;}"""
    bad = {}
    for w, h in ((375, 812), (1280, 800)):
        ctx = await browser.new_context(viewport={'width': w, 'height': h})
        page = await ctx.new_page()
        await page.add_init_script(STILL)
        await page.goto(GAME)
        await page.wait_for_function("typeof R==='object'")
        bad[w] = await page.evaluate(FIT)
        await ctx.close()
    page, errors = await open_game(browser, STILL)
    r = await page.evaluate("""()=>{const o={},n=s=>document.querySelectorAll(s).length;
      S.best=33;setIdx(33);S.dm=0;openMap();o.none=n('#mplanet .mrift');closeMap();S.dm=2;openMap();o.one=[n('#mplanet .mrift'),document.querySelector('.mrift').getAttribute('aria-label')];
      mapZoomOut();o.dot=[n('#msystem .mriftdot'),document.querySelector('.mwld[data-w="0"]').getAttribute('aria-label').includes('anomaly rift'),document.querySelector('.mwld[data-w="1"]').getAttribute('aria-label').includes('rift')];
      closeMap();S.best=63;setIdx(63);S.test=true;openMap();mapZoom('planet',0);o.otherWorld=n('#mplanet .mrift');mapZoom('planet',1);o.mars=n('#mplanet .mrift');S.test=false;closeMap();
      S.best=33;setIdx(33);S.anom.scan=['well','meteor'];openMap();document.querySelector('.mrift').click();o.tap=[document.getElementById('map').hidden,document.getElementById('modal').classList.contains('show'),n('#mcard .ancard'),document.querySelector('#mcard .anhint').textContent];
      anomEnter(0);openMap();o.inRun=n('#mplanet .mrift');return o;}""")
    place = await page.evaluate("WORLDS[0].places[3]")
    want = dict(none=0, one=[1, 'Anomaly rift: open the scan'], dot=[1, True, False], otherWorld=0, mars=1, tap=[True, True, 2, f'{place} · Depth 1 · clear in 2:30 for 2 stars'], inRun=0)
    check('map rift: a marker beside the chapter of your best stage while you own Dark Matter and no run is on; it opens the scan; its world has a dot on the '
          'Solar System view; it stays on the map and clear of nodes and labels for every chapter at phone and desktop sizes',
          r == want and not any(bad.values()) and not errors, errors or (bad, {k: (r.get(k), want[k]) for k in want if r.get(k) != want[k]}))
    await page.context.close()


async def test_anomaly_flare_eclipse(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("""()=>{update=()=>{};const o={},A=ANOMALY,F=A.twists.flare,E=A.twists.eclipse,near=(a,b)=>Math.abs(a-b)<1e-6;
      const foe=(x,y,k)=>{spawnEnemy(false,x,y,k||'grunt');const e=R.enemies.at(-1);e.hp=e.max=1000;return e;};
      S.best=33;setIdx(20);S.dm=9;S.mastery.greatsword.lvl=30;S.mastery.blunt.lvl=30;
      // Solar Flare: warning, then everything burns; the hero's burn is never deadly and speeds his skill up
      S.anom.scan=['flare','eclipse','well'];anomEnter(0);let e=foe(100,200);anomStep(F.every-0.01);o.f0=[R.anom.warnT,e.burn==null];anomStep(0.02);o.f1=near(R.anom.warnT,F.warn);
      anomStep(F.warn-0.01);o.f2=[e.burn==null,R.heroBurn];R.hero.hp=stats().hp;R.skillCd=5;anomStep(0.02);o.f3=[near(e.burn.dps,1000*F.foe/F.dur),near(R.heroBurn,F.dur-0.02),R.anom.flash>0];
      const hp0=R.hero.hp,eh=e.hp,cd0=R.skillCd;anomStep(1);o.f4=[near(eh-e.hp,1000*F.foe/F.dur),near(hp0-R.hero.hp,stats().hp*F.hero/F.dur),near(cd0-R.skillCd,F.cd-1)];
      anomStep(F.dur);o.f5=[e.burn,R.heroBurn<=0,near(1000-e.hp,1000*F.foe)];R.hero.hp=2;R.heroBurn=F.dur;anomStep(F.dur);o.f6=[R.hero.hp,R.death];
      const ch=foe(120,200);ch.champ=true;R.anom.warnT=0.01;anomStep(0.02);o.f7=near(ch.burn.dps,1000*F.big/F.dur);R.death=true;endStage();
      // Eclipse: light, then dark (faster enemies), then the light returns and stuns
      S.anom.scan=['flare','eclipse','well'];anomEnter(1);e=foe(100,200);const c2=foe(120,200);c2.champ=true;o.e0=[anomSpd(),anomDark()];
      anomStep(E.every-E.warn/2);o.e1=[anomSpd(),near(anomDark(),0.5)];anomStep(E.warn/2+0.01);o.e2=[anomSpd()===E.spd,anomDark(),R.anom.dark>0];
      anomStep(E.dur);o.e3=[anomSpd(),near(e.stun,E.stun),near(c2.stun,E.big),R.anom.lift>0,anomDark()>0];anomStep(E.out+0.01);o.e4=anomDark();R.death=true;endStage();
      // Ignite and Dazzle on the Flying Slash, in a story fight
      S.anom.imp={ignite:1,dazzle:1};S.anom.slots=['ignite','dazzle',null];setIdx(20);e=foe(R.hero.x+40,R.hero.y);e.hp=e.max=1e12;R.skillCd=0;S.autoSkill=false;castSkill();for(let k=0;k<10;k++)stepSkills(0.05);
      const G=A.imprints.ignite,Z=A.imprints.dazzle;o.slash=[near(e.burn.dps,stats().dmg*G.slash.mult/G.slash.dur),e.burn.src,near(e.stun,Z.slash.stun*stunMulOf(e))];
      // ... and on the Hammer: a burning crater and a stun
      setIdx(20);R.enemies=[];e=foe(100,200);const far=foe(300,200),wk=S.equip.weapon.kind;S.equip.weapon.kind='blunt';imprintHammer({x:100,y:200,d:600});S.equip.weapon.kind=wk;
      o.ham=[R.zones.length,near(R.zones[0].dps,600/SKILLS.blunt.mult*G.hammer.mult),near(e.stun,Z.hammer.stun*stunMulOf(e)),far.stun];
      const h1=e.hp,h2=far.hp;anomStep(1);o.zone=[near(h1-e.hp,R.zones[0].dps),far.hp===h2];anomStep(G.hammer.dur);o.zoneEnd=R.zones.length;
      o.bars=Object.keys(A.src);o.icons=Object.keys(A.twists).every(k=>AN_ICON[k])&&Object.values(A.twists).every(t=>A.imprints[t.imp]);
      S.anom.scan=['flare','eclipse','well'];anomAction({dataset:{a:'anomScan'}});o.cards=[...document.querySelectorAll('#mcard .ancard b')].map(b=>b.textContent);return o;}""")
    want = dict(f0=[0, True], f1=True, f2=[True, 0], f3=[True, True, True], f4=[True, True, True], f5=[None, True, True], f6=[1, False], f7=True,
                e0=[1, 0], e1=[1, True], e2=[True, 1, True], e3=[1, True, True, True, True], e4=0, slash=[True, 'imprint', True], ham=[1, True, True, 0],
                zone=[True, True], zoneEnd=0, bars=['Attacks', 'Skill', 'Imprints', 'Mastery', 'Talents', 'Twist'], icons=True, cards=['Solar Flare', 'Eclipse', 'Gravity Well'])
    check('Solar Flare (warning, burn on both sides, never deadly, faster skill) and Eclipse (dark closes in, enemies rush, the light stuns them); '
          'Ignite burns from the slash and in the Hammer\'s crater, Dazzle stuns; every twist has an icon and an Imprint',
          r == want and not errors, errors or {k: (r.get(k), want[k]) for k in want if r.get(k) != want[k]})
    await page.context.close()


async def test_imprint_rank2(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("""()=>{update=()=>{};const o={},A=ANOMALY,I=A.imprints,near=(a,b)=>Math.abs(a-b)<1e-6;
      const foe=(x,y)=>{spawnEnemy(false,x,y,'grunt');const e=R.enemies.at(-1);e.hp=e.max=1e12;return e;};
      const win=()=>{R.anom.t=60;R.clear=true;endStage();const g=[R.anomRes.got,R.anomRes.rank];document.getElementById('modal').classList.remove('show');return g;};
      S.best=33;setIdx(20);S.dm=9;S.mastery.greatsword.lvl=30;S.mastery.blunt.lvl=30;
      // earning it: rank I first, no rank II below Depth rank2, rank II at it, nothing after
      S.anom.scan=['flare','well','meteor'];anomEnter(0);o.first=win();S.anom.depth=A.rank2-1;S.anom.scan=['flare','well','meteor'];anomAction({dataset:{a:'anomScan'}});
      o.card1=document.querySelector('#mcard .ancard small').textContent;anomEnter(0);o.low=win();o.depth=S.anom.depth;
      S.anom.scan=['flare','well','meteor'];anomAction({dataset:{a:'anomScan'}});o.card2=[document.querySelector('#mcard .ancard small').textContent,document.querySelector('#mcard .anrew').classList.contains('own')];
      anomEnter(0);R.anom.t=60;R.clear=true;endStage();o.up=[R.anomRes.got,R.anomRes.rank,S.anom.imp.ignite,document.querySelector('#mcard .anwon .tk').textContent,document.querySelector('#mcard .anwon b').textContent,document.querySelector('#mcard .anwon .small').textContent===I.ignite.r2.d];
      document.getElementById('modal').classList.remove('show');S.anom.scan=['flare','well','meteor'];anomAction({dataset:{a:'anomScan'}});o.card3=document.querySelector('#mcard .ancard small').textContent;anomEnter(0);o.after=win();
      // the four effects, in a story fight; rank I must not have them
      const slash=()=>{R.skillCd=0;S.autoSkill=false;R.meteors=[];castSkill();for(let k=0;k<40&&R.skills.length;k++)stepSkills(0.05);};
      const run=rk=>{const q={};S.anom.imp={drag:rk,impact:rk,ignite:rk,dazzle:rk};
        S.anom.slots=['ignite','dazzle','impact'];setIdx(20);R.enemies=[];let e=foe(R.hero.x+40,R.hero.y),n=foe(R.hero.x+40,R.hero.y+50),far=foe(R.hero.x+40,R.hero.y-150);
        slash();q.met=R.meteors.length;q.jumpStun=n.stun>0;q.farStun=far.stun>0;q.flag=e.burn.jump;e.hp=1e-9;n.burn=null;anomStep(0.05);q.dead=e.dead;q.spread=!!n.burn&&n.burn.src==='imprint';q.farBurn=!!far.burn;
        S.anom.slots=['drag',null,null];setIdx(20);R.enemies=[];e=foe(R.hero.x+40,R.hero.y);slash();const st0=e.stun;for(let k=0;k<10;k++)anomStep(0.05);q.drag=[st0,e.drag,near(e.stun,rk>1?I.drag.r2.stun*stunMulOf(e):0)];
        // Hammer: crater pull ends in a stun, 3 meteors, a death in the crater spreads fire, the stun jumps outside the crater
        S.anom.slots=['drag','impact',null];setIdx(20);R.enemies=[];e=foe(100,200);const wk=S.equip.weapon.kind;S.equip.weapon.kind='blunt';imprintHammer({x:100,y:200,d:600});q.hmet=R.meteors.length;R.meteors=[];
        anomStep(I.drag.hammer.dur+0.01);q.hpull=near(e.stun,rk>1?I.drag.r2.stun*stunMulOf(e):0);
        S.anom.slots=['ignite','dazzle',null];setIdx(20);R.enemies=[];e=foe(100,200);n=foe(100+SKILLS.blunt.r+30,200);far=foe(100,200-SKILLS.blunt.r-120);imprintHammer({x:100,y:200,d:600});S.equip.weapon.kind=wk;
        q.hjump=[e.stun>0,n.stun>0,far.stun>0];e.hp=1e-9;n.x=130;anomStep(0.05);q.hspread=[e.dead,!!n.burn&&n.burn.jump===true];return q;};
      o.r1=run(1);o.r2=run(2);
      S.anom.slots=['ignite',null,null];S.anom.imp={ignite:2};S.tab='hero';dirty();o.name=[imprintName('ignite'),rank2('ignite')===I.ignite.r2,imprintName('drag')];S.anom.slots=[null,null,null];o.off=rank2('ignite');return o;}""")
    eff = lambda on: dict(met=2 if on else 1, jumpStun=on, farStun=False, flag=on, dead=True, spread=on, farBurn=False, drag=[0, None, True], hmet=3 if on else 2, hpull=True,
                          hjump=[True, on, False], hspread=[True, on])
    want = dict(first=['ignite', 1], card1='II at Depth 10', low=[None, None], depth=10, card2=['Ignite II', False], up=['ignite', 2, 2, 'Imprint upgraded', 'Ignite II', True],
                card3='III at Depth 25', after=[None, None], r1=eff(False), r2=eff(True), name=['Ignite II', True, 'Drag'], off=None)
    check('Imprint rank II: earned by a 2-star clear at Depth 10 or deeper for an owned Imprint (scan card, result card); Drag II stuns when the pull ends, '
          'Impact II adds a meteor, Ignite II spreads fire from a burning enemy that dies, Dazzle II stuns one more enemy; rank I has none of them',
          r == want and not errors, errors or {k: (r.get(k), want[k]) for k in want if r.get(k) != want[k]})
    await page.context.close()


async def test_imprint_rank3(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("""()=>{update=()=>{};const o={},A=ANOMALY,I=A.imprints,near=(a,b)=>Math.abs(a-b)<=1e-4*Math.max(1,Math.abs(b));
      const foe=(x,y)=>{spawnEnemy(false,x,y,'grunt');const e=R.enemies.at(-1);e.hp=e.max=1e9;return e;};
      S.best=33;setIdx(20);S.dm=9;S.mastery.greatsword.lvl=30;S.mastery.blunt.lvl=30;
      // earning it: from II, at Depth rank3 or deeper only; the scan card and the result say so
      const card=()=>{S.anom.scan=['flare','well','meteor'];anomAction({dataset:{a:'anomScan'}});return document.querySelector('#mcard .ancard small').textContent;};
      const win=()=>{anomEnter(0);R.anom.t=60;R.clear=true;endStage();const g=[R.anomRes.got,R.anomRes.rank,document.querySelector('#mcard .anwon b')?.textContent||null];document.getElementById('modal').classList.remove('show');return g;};
      S.anom.imp={ignite:2};S.anom.depth=A.rank3-1;o.c1=card();o.low=win();o.c2=card();o.up=win();o.c3=card();o.after=win();
      S.anom.imp={ignite:1};S.anom.scan=['flare','well','meteor'];o.step=win();// far below: one rank per clear
      const base=stats().dmg,slash=()=>{R.skillCd=0;S.autoSkill=false;R.meteors=[];castSkill();for(let k=0;k<40&&R.skills.length;k++)stepSkills(0.05);};
      const run=rk=>{const q={};S.anom.imp={drag:rk,impact:rk,ignite:rk,dazzle:rk};
        // Drag III: the dragged enemy takes the slam when the drag ends; so does everything in the Hammer's pull
        S.anom.slots=['drag',null,null];setIdx(20);R.enemies=[];let e=foe(R.hero.x+40,R.hero.y),h0;slash();h0=e.hp;for(let k=0;k<10;k++)anomStep(0.05);q.slam=near(h0-e.hp,rk>2?base*I.drag.r3.mult:0);
        setIdx(20);R.enemies=[];e=foe(100,200);const wk=S.equip.weapon.kind;S.equip.weapon.kind='blunt';imprintHammer({x:100,y:200,d:base*SKILLS.blunt.mult});h0=e.hp;anomStep(I.drag.hammer.dur+0.01);q.hslam=near(h0-e.hp,rk>2?base*I.drag.r3.mult:0);
        // Impact III: the crater slows what stands in it, for r3.dur s
        S.anom.slots=['impact',null,null];setIdx(20);R.enemies=[];e=foe(100,200);const far=foe(300,300);R.meteors=[];imprintHammer({x:100,y:200,d:600});S.equip.weapon.kind=wk;
        R.meteors.forEach(m=>{m.x=100;m.y=200;});anomStep(2);q.slow=[near(anomSpd(e),rk>2?1-I.impact.r3.slow:1),anomSpd(far),anomSpd()];anomStep(I.impact.r3.dur);q.slowEnd=[anomSpd(e),R.scorch.length];
        // Ignite III: the dying enemy explodes, and the fire it spreads explodes on
        S.anom.slots=['ignite',null,null];setIdx(20);R.enemies=[];e=foe(R.hero.x+40,R.hero.y);const n=foe(R.hero.x+40,R.hero.y+50),n2=foe(R.hero.x+40,R.hero.y+100);slash();n.burn=null;
        e.hp=1e-9;h0=n.hp;const h2=n2.hp;anomStep(1e-6);q.boom=[e.dead,near(h0-n.hp,rk>2?base*I.ignite.r3.mult:0),h2-n2.hp<1,rk>1?near(n.burn.boom||0,rk>2?base*I.ignite.r3.mult:0):!n.burn];
        // Dazzle III: a hit on a dazzled enemy always crits, and only while the stun lasts
        S.anom.slots=['dazzle',null,null];setIdx(20);R.enemies=[];e=foe(R.hero.x+40,R.hero.y);slash();const rnd=Math.random;Math.random=()=>0.999;const st=stats();
        h0=e.hp;attack(e,st);const d1=h0-e.hp;e.stun=0;h0=e.hp;attack(e,st);const d2=h0-e.hp;Math.random=rnd;q.crit=near(d1/d2,rk>2?st.critMult:1);
        e.stun=0;e.daz=true;q.stale=dazzleCrit(e);return q;};
      o.r2=run(2);o.r3=run(3);S.anom.imp={ignite:3};S.anom.slots=['ignite',null,null];S.tab='hero';S.heroTab='skills';dirty();o.name=imprintName('ignite');return o;}""")
    eff = lambda on: dict(slam=True, hslam=True, slow=[True, 1, 1], slowEnd=[1, 0], boom=[True, True, True, True], crit=True, stale=False)
    want = dict(c1='III at Depth 25', low=[None, None, None], c2='Ignite III', up=['ignite', 3, 'Ignite III'], c3='Owned', after=[None, None, None], step=['ignite', 2, 'Ignite II'],
                r2=eff(False), r3=eff(True), name='Ignite III')
    check('Imprint rank III: earned from rank II by a 2-star clear at Depth 25 or deeper, one rank per clear; Drag III hurts when the pull ends, '
          'Impact III craters slow, Ignite III explodes on death, Dazzle III makes hits on dazzled enemies crit; rank II has none of them',
          r == want and not errors, errors or {k: (r.get(k), want[k]) for k in want if r.get(k) != want[k]})
    await page.context.close()


async def test_anomaly_boss(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("""()=>{update=()=>{};const o={},A=ANOMALY,B=A.boss,near=(a,b)=>Math.abs(a-b)<=1e-6*Math.max(1,Math.abs(b));
      const enter=(d,best,tw)=>{S.best=best;S.dm=9;S.anom.depth=d;S.anom.scan=['well','meteor','flare'];anomEnter(1);if(tw&&R.anom.boss)R.anom.boss.tw=tw;return R.anom.boss;};
      const out=()=>{R.death=true;endStage();document.getElementById('modal').classList.remove('show');};
      // who gets a boss: Depth 5 or deeper, and a boss beaten
      o.shallow=enter(B.depth-1,33);out();o.none=enter(B.depth,5);out();
      const chs=new Set(),tws=new Set();for(let k=0;k<60;k++){const b=enter(B.depth,33);chs.add(b.ch);tws.add(b.tw);out();}o.pick=[[...chs].sort(),[...tws].sort()];
      // Split: the champion slot holds the boss; at half HP it becomes two, and both must die
      enter(B.depth,33,'split');R.anom.boss.ch=2;R.champ={t:0,e:null};R.live=true;championBanner();o.banner=[document.getElementById('champsub').textContent,document.getElementById('champname').textContent];R.live=false;
      spawnChampion();let e=R.champ.e;const i=stageIdx();o.stats=[e.champ,e.boss,e.bossCh,near(e.max,enemyHp(i)*BOSS.hp),near(e.dmg,enemyDmg(i)*BOSS.dmg),e.r===BOSS.r,R.champT===BOSS_TIME_S,enemyArt(e,1)===SPRITES.bosses[bossSlug(2)],bossLike(e)];
      updateHud&&dirty();e.hp=e.max*0.6;anomStep(0.05);o.noSplit=R.enemies.filter(x=>x.champ).length;e.hp=e.max*0.4;const left=e.hp;anomStep(0.05);
      const two=R.enemies.filter(x=>x.champ);o.split=[two.length,two.every(x=>near(x.hp,left/2)&&near(x.max,left/2)&&near(x.r,BOSS.r*B.twists.split.size)&&x.z===B.twists.split.art),two[0].x<two[1].x,two[0].bleeds!==two[1].bleeds];
      two[0].hp=two[0].max*0.1;anomStep(0.05);o.once=R.enemies.filter(x=>x.champ).length;
      kill(two[0],{});o.half=[R.clear,R.champ.e===two[1]];R.anom.t=60;kill(two[1],{});o.done=R.clear;endStage();o.res=[R.anomRes.boss,document.querySelector('#mcard .shead .small').textContent];document.getElementById('modal').classList.remove('show');
      // Grows: every s, harder and bigger, up to max times
      enter(B.depth,33,'grows');R.champ={t:0,e:null};spawnChampion();e=R.champ.e;const G=B.twists.grows,d0=e.dmg;anomStep(G.every-0.1);o.g0=[R.anom.boss.grown,e.dmg===d0];anomStep(0.2);
      o.g1=[R.anom.boss.grown,near(e.dmg,d0*(1+G.dmg)),near(e.r,BOSS.r*(1+G.size)),near(e.z,1+G.size)];for(let k=0;k<G.max+3;k++)anomStep(G.every);o.gmax=[R.anom.boss.grown,near(e.dmg,d0*(1+G.dmg*G.max))];
      VIEW.s=2;o.art=[artS({bossCh:1}),artS({bossCh:1,z:0.5}),artS({bossCh:1,z:1.1}),artS({bossCh:1,z:1.5}),artS({champ:true})];
      // the boss is not dragged or pulled
      S.anom.imp={drag:1};S.anom.slots=['drag',null,null];S.mastery.greatsword.lvl=30;imprintSlashHit({vx:1,vy:0,d:1},e);o.drag=e.drag||null;out();
      // depth 1 still gets the plain champion
      enter(1,33);R.champ={t:0,e:null};R.live=true;championBanner();R.live=false;spawnChampion();o.plain=[R.champ.e.bossCh||null,document.getElementById('champsub').textContent,document.getElementById('champname').textContent,R.champT===CHAMPION.time];out();return o;}""")
    want = dict(shallow=None, none=None, pick=[[1, 2, 3], ['binary', 'grows', 'shield', 'split']], banner=['Final wave · Split', 'The Overseer'],
                stats=[True, False, 2, True, True, True, True, True, True], noSplit=1, split=[2, True, True, True], once=2, half=[False, True], done=True,
                res=['The Overseer', 'Depth 5 · The Overseer'], g0=[0, True], g1=[1, True, True, True], gmax=[5, True], art=[2, 1, 3, 3, 3], drag=None,
                plain=[None, 'Final wave', 'Champion', True])
    check('anomaly boss: from Depth 5 the final wave is a beaten boss (its sprite, name, boss numbers and timer) with a random boss twist; Split makes two halves at 50% HP '
          'that must both die; Grows makes it hit harder and get bigger up to 5 times; whole-pixel sizes; not dragged; Depth 1 keeps the champion',
          r == want and not errors, errors or {k: (r.get(k), want[k]) for k in want if r.get(k) != want[k]})
    await page.context.close()


async def test_anomaly_boss2(browser):
    page, errors = await open_game(browser)
    r = await page.evaluate("""()=>{update=()=>{};const o={},A=ANOMALY,B=A.boss.twists,near=(a,b)=>Math.abs(a-b)<=1e-6*Math.max(1,Math.abs(b));
      const enter=(best,tw,ch)=>{S.best=best;S.dm=9;S.anom.depth=A.boss.depth;S.anom.scan=['well','meteor','flare'];anomEnter(1);const b=R.anom.boss;b.tw=tw;if(ch){b.ch=ch;b.ch2=anomBoss2(ch,Math.floor((best+1)/10));}
        R.champ={t:0,e:null};R.live=true;championBanner();R.live=false;const ban=[document.getElementById('champsub').textContent,document.getElementById('champname').textContent,document.getElementById('champin').classList.contains('two')];spawnChampion();return ban;};
      const out=()=>{R.death=true;endStage();document.getElementById('modal').classList.remove('show');};
      // Binary: two different bosses with 60% HP each; the survivor rages once; both must fall
      o.ban=enter(63,'binary',2);let two=R.enemies.filter(e=>e.champ),i=stageIdx(),d0=two[1].dmg,s0=two[1].spd;
      o.pair=[two.length,two.every(e=>near(e.max,enemyHp(i)*BOSS.hp*B.binary.hp)&&e.hp===e.max),two[0].bossCh,two[1].bossCh,bossSlug(two[0].bossCh)!==bossSlug(two[1].bossCh),two[0].bleeds!==two[1].bleeds];
      kill(two[0],{});o.rage=[R.clear,R.champ.e===two[1],near(two[1].dmg,d0*(1+B.binary.dmg)),near(two[1].spd,s0*(1+B.binary.spd)),R.anom.boss.raged];
      R.anom.t=60;kill(two[1],{});o.done=R.clear;endStage();o.res=R.anomRes.boss;document.getElementById('modal').classList.remove('show');
      o.same=(enter(13,'binary',1),R.enemies.filter(e=>e.champ).map(e=>e.bossCh));o.sameBan=document.getElementById('champname').textContent;out();// only one boss beaten: two of it
      // Shield: up every s for dur s; cuts all but the skill, Imprints and the twist; the skill breaks it and stuns
      o.ban2=enter(33,'shield',1);let e=R.champ.e;const SH=B.shield,dealt=(src)=>{const h=e.hp;hit(e,100,{src,quiet:true});return h-e.hp;};e.hp=e.max=1e9;
      o.open=[e.shield||0,near(dealt('main'),100)];anomStep(SH.every-0.1);o.wait=e.shield||0;anomStep(0.2);o.up=near(e.shield,SH.dur);
      o.cut=[near(dealt('main'),100*(1-SH.cut)),near(dealt('bleed'),100*(1-SH.cut)),near(dealt('combo'),100*(1-SH.cut)),near(dealt('imprint'),100),near(dealt('twist'),100),e.shield>0];
      e.stun=0;o.brk=[near(dealt('skill'),100),e.shield,near(e.stun,SH.stun),near(dealt('main'),100)];
      anomStep(SH.every+0.1);o.again=e.shield>0;anomStep(SH.dur+0.1);o.down=[e.shield<=0,near(dealt('main'),100)];out();
      // a normal fight never asks the shield
      setIdx(20);spawnEnemy(false,100,200,'grunt');e=R.enemies.at(-1);e.hp=e.max=1e9;o.plain=[e.shield===undefined,near(dealt('main'),100)];return o;}""")
    want = dict(ban=['Final wave · Binary', 'The Overseer & Olympus Wyrm', True], pair=[2, True, 2, 6, True, True], rage=[False, True, True, True, True], done=True,
                res='The Overseer & Olympus Wyrm', same=[1, 1], sameBan='The Overseer', ban2=['Final wave · Shield', 'The Overseer', False], open=[0, True], wait=0, up=True,
                cut=[True, True, True, True, True, True], brk=[True, 0, True, True], again=True, down=[True, True], plain=[True, True])
    check('boss twists Binary (two different bosses at 60% HP, the survivor rages once, both must fall, two of one boss when only one is beaten) and Shield '
          '(up every 12 s for 6 s, cuts attacks, mastery and talents by 80%, lets the skill, Imprints and the twist through; the skill breaks it and stuns); normal fights unchanged',
          r == want and not errors, errors or {k: (r.get(k), want[k]) for k in want if r.get(k) != want[k]})
    await page.context.close()


TESTS = (test_boot_and_fight, test_anomaly, test_anomaly_result, test_anomaly_flare_eclipse, test_imprint_rank2, test_imprint_rank3, test_anomaly_boss, test_anomaly_boss2, test_map_rift, test_dark_matter, test_old_save_migrates, test_offline, test_offline_cap, test_boss_timer, test_boss_banner,
         test_hud, test_sheet, test_enemy_roles, test_threat, test_director, test_events, test_boss_spawns, test_offline_same, test_boss_balance, test_layout, test_settings,
         test_v5_migrates_to_v6, test_v6_migrates_to_v7, test_training_marker, test_item_lock, test_gear_grid, test_slot_panel, test_compare, test_no_select, test_gear_sizes, test_auto_salvage_rules, test_save_v17_and_run_stats, test_autopush_toggle, test_salvage_selection,
         test_salvage_mode, test_stats_tiles, test_training_cards, test_equip_hp, test_new_ring, test_whats_new, test_v7_migrates_to_v8,
         test_bag_expand, test_v8_migrates_to_v9, test_loot_beams,
         test_cleanup1, test_mastery_tree, test_settings_and_help, test_offline_summary, test_cleanup3_layout, test_v9_migrates_to_v10, test_sound_play, test_sound_table, test_sound_hooks, test_sound_missing, test_volume_setting, test_v10_migrates_to_v11, test_device_only_warning, test_save_code, test_cloud_save, test_data_reference, test_benchmarks_doc, test_reskin, test_layout_without_fonts,
         test_sprite_files, test_sprite_choice, test_sprite_drawing, test_sprite_missing, test_pixel_icons, test_arenas, test_mars_contrast, test_ground,
         test_feel_same_fight, test_feel_freeze, test_feel_shake, test_feel_particles, test_feel_numbers, test_feel_edges, test_feel_boss_intro, test_feel_setting, test_fonts,
         test_name, test_hosting_files, test_relative_paths, test_precache_list, test_web_app, test_worker_update, test_no_worker_on_file, test_install, test_safe_areas,
         test_worlds, test_scene_snapshots, test_scenes, test_chapter_banner, test_world_boss,
         test_buckets, test_caps, test_damage_counter, test_balance_bot, test_bot_seed, test_bot_players, test_bot_systems, test_pace_check,
         test_par, test_sweep_builds, test_sweep_checkpoints, test_sweep_smoke, test_lost_canvas, test_reload_guard,
         test_picks, test_v12_migrates_to_v13, test_sweep_boss, test_elites, test_elite_pack, test_champion, test_bleed_ticks, test_save_backup, test_v15_saves_migrate, test_slots_and_items, test_v17_lines_migrate, test_forge, test_declutter, test_talent_effects, test_talents_look, test_skills, test_skills_page, test_skill_hold_tip, test_hidden_is_hidden, test_home, test_home_fit, test_collection, test_evolve, test_recalibrate, test_clear_dust, test_sections, test_lines_and_tiers, test_slot_stats, test_power_and_equip_best, test_drop_kinds, test_salvage_curve, test_hunter_tuning, test_bot_gold, test_perf_check,
         test_map_button, test_map_nodes, test_map_chapter, test_map_zoom, test_map_system, test_map_test_mode, test_map_art, test_hero_rework)
PARALLEL = int(os.environ.get('TEST_PARALLEL') or max(2, min(8, (os.cpu_count() or 4) // 2)))  # more at once makes the timing-based fight tests flaky
# How long each test took last time (local, not committed): the slowest start first, so none of them is left running alone at the end
TIMINGS = Path(__file__).resolve().parent / '.timings.json'
REBUILD_OK = Path(__file__).resolve().parent / '.rebuild_ok'  # fingerprint of the sprite inputs the last matching rebuild saw (local, not committed)


async def main():
    times = '--times' in sys.argv
    names = [a for a in sys.argv[1:] if a != '--times']
    tests = [t for t in TESTS if not names or any(n in t.__name__ for n in names)]
    if not tests:
        sys.exit(f'No test matches {names}. Tests: ' + ', '.join(t.__name__[5:] for t in TESTS))
    t0 = time.time()
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        gate = asyncio.Semaphore(PARALLEL)
        # The whole run is offline: every request that isn't a file is blocked, and fails the last check
        web, new_context = set(), browser.new_context

        async def block(route):
            web.add(route.request.url)
            await route.abort()

        async def offline_context(**kw):
            ctx = await new_context(**kw)
            await ctx.route(re.compile(r'^(https?|wss?):'), block)
            return ctx
        browser.new_context, browser.web_context = offline_context, new_context  # web_context: only for the local test server (served())

        took = {}

        async def run(test):
            buf = []
            _out.set(buf)  # each task has its own context, so its check() lines land in its own list
            async with gate:
                t = time.time()
                try:
                    await asyncio.wait_for(test(browser), 90)  # a page that never answers fails its test instead of hanging the run
                except Exception as e:
                    check(test.__name__, False, repr(e))
                took[test.__name__] = time.time() - t
            return buf

        try:
            last = json.loads(TIMINGS.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            last = {}
        # Tasks queue at the gate in the order they are created: slowest first (new tests count as slow); output keeps the TESTS order
        tasks = {t: asyncio.create_task(run(t)) for t in sorted(tests, key=lambda t: -last.get(t.__name__, 99))}
        for t in tests:
            for line in await tasks[t]:
                print(line)
        try:
            TIMINGS.write_text(json.dumps({**last, **{k: round(v, 2) for k, v in took.items()}}, indent=0, sort_keys=True), encoding='utf-8')
        except OSError:
            pass
        check('offline: the game asks the network for nothing', not web, web)
        await browser.close()
    print()
    if times:
        print('Slowest tests: ' + ', '.join(f'{n[5:]} {s:.1f}s' for n, s in sorted(took.items(), key=lambda x: -x[1])[:15]))
    print(f'{sum(results)}/{len(results)} passed in {time.time() - t0:.0f}s')
    sys.exit(0 if all(results) else 1)

asyncio.run(main())
