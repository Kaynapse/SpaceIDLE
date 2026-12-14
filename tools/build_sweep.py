"""Build sweep: plays many different builds and shows which ones dominate, which are dead, and why.

    python tools/build_sweep.py [--minutes 10] [--checkpoints all|"Earth 2,Mars 2"] [--quick] [--only ID]
                                [--json FILE] [--csv FILE] [--calibrate] [--no-calibrate]

tools/builds.js makes the builds from config.js: every weapon with every combination of mastery picks (64 at most),
each with all three ways to spend training gold (even, offence, defence), each time with other bonus lines. Every item's
main stat counts as Rare, so rarity only changes the lines.
Each build starts at several checkpoints and plays 10 minutes of game time there by the bot's rules (push, and farm 120 s
after a defeat). It buys, equips and picks nothing, so this measures the build. Progress = stages gained, up to the
furthest point reached. DOMINANT and DEAD: SWEEP_HIGH, SWEEP_LOW and SWEEP_MIN in config.js, against the median build.

Checkpoints come from config.js too: the second chapter of each world the bot reaches, every mastery milestone, every entry
in UNLOCKS. At most 6 (--checkpoints all for every one). Their heroes (level, item level, mastery, training gold) come from
calibration: the bot plays each weapon for 3 hours, 9 times, and the median when it first gets to the stage counts. Each weapon
gets its own hero there (cp.by), from its own bots only: a Hammer build plays as far as a Hammer bot had got. Saved in
tools/checkpoints.json; when the progression numbers in config.js change it is done again by itself (--no-calibrate: not).

Each build also fights its checkpoint chapter's boss alone (no adds) for up to BOSS_BENCH_S seconds: its kill time ("boss"), and the
chapter's champion (stage 5) the same way ("champ").
Reading the report: picks, lines and training show progress with it ÷ without it; picks also show boss and champion kill speed (boss ×, champ ×).
Pairs: each mastery milestone's two picks against each other, checked against PAIR_TARGETS (config.js): progress, boss kill speed,
chapter time (8 normal stages at the build's average stage time + its champion and boss kill times) and walls (boss not dead within
BOSS_BENCH_S, or champion not within CHAMPION.time). ~ = too small to tell from chance. Picks
are compared among builds of the same weapon; lines among builds with the same weapon and rarities that could have rolled
them.
--quick: 16 builds, 2 checkpoints, 5 minutes. --only ID: shows one build and plays it. Needs Python 3 and Playwright.
"""
import argparse, asyncio, csv, json, os, statistics as stat, sys, time
from datetime import date
from pathlib import Path
from playwright.async_api import async_playwright
TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from boss_bot import BOT, REPO
CACHE = TOOLS / 'checkpoints.json'
CAL_HOURS, CAL_RUNS = 3, 9  # calibration: game hours per run, runs per weapon (seeded, so the same numbers give the same checkpoints)
MAX_POINTS = 6
WORKERS = max(2, (getattr(os, 'process_cpu_count', os.cpu_count)() or 2) - 1)

# Notes the hero the first time the bot gets to a stage. ilvl: the item level at which Rare gear (builds.js: MAIN_RAR) is as strong as the bot's
TRACK = r"""window.__at={};let __far=-1;const __ilvl=it=>Math.max(0,Math.log(it.main/(SLOT[it.slot].base*RAR[MAIN_RAR].m))/Math.log(itemGrowth(1)));
// An anomaly run's stage is best + Depth, not a story stage: skipped
function trackStage(){if(R.anom)return;const i=stageIdx();if(i<=__far)return;__far=i;const g=worn(S.equip).filter(it=>SLOT[it.slot].mainScale!=='flat').map(__ilvl);// rings don't grow with item level
 __at[i]={level:S.level,ilvl:g.reduce((a,x)=>a+x,0)/g.length,gold:__spent,mastery:Object.fromEntries(Object.keys(S.mastery).map(p=>[p,S.mastery[p].lvl]))};}
"""


async def game_page(p):
    """A browser of its own (so they run side by side), with the game and builds.js loaded and nothing moving."""
    page = await (await p.chromium.launch()).new_page()
    await page.add_init_script('window.requestAnimationFrame=()=>0;')
    await page.goto((REPO / 'index.html').as_uri())
    await page.wait_for_timeout(200)
    await page.add_script_tag(path=str(TOOLS / 'builds.js'))
    return page


async def spread(p, jobs, work):
    """Runs work(page, job) for every job on WORKERS pages; results in the order of the jobs."""
    out, todo = [None] * len(jobs), list(enumerate(jobs))[::-1]

    async def worker():
        page = await game_page(p)
        while todo:
            k, job = todo.pop()
            out[k] = await work(page, job)
        await page.context.browser.close()
    await asyncio.gather(*[worker() for _ in range(min(WORKERS, len(jobs)))])
    return out


def stale(cache, digest):
    """Out of date: the progression numbers changed, or it was made before each weapon got its own hero (cp.by)."""
    return not cache or cache.get('hash') != digest or not all('by' in c for c in cache.get('checkpoints', []))


async def calibrate(p, page, digest):
    t0 = time.time()
    weapons = await page.evaluate('Object.keys(WEP)')

    async def run(pg, job):
        weapon, seed = job
        await pg.reload()  # a new bot needs a page without the last one's code
        await pg.add_script_tag(path=str(TOOLS / 'builds.js'))
        await pg.evaluate('s=>{Math.random=buildRnd(s);S=newState();setIdx(0)}', seed)
        await pg.evaluate(f'window.__weapon={json.dumps(weapon)};window.__seed={seed};' + BOT.replace('function botTick(){', TRACK + 'function botTick(){trackStage();', 1) + ';0')
        await pg.evaluate(f'(()=>{{trackStage();__run({CAL_HOURS * 3600})}})()')
        return {'weapon': weapon, 'at': await pg.evaluate('__at')}
    runs = await spread(p, [(w, k + 1) for w in weapons for k in range(CAL_RUNS)], run)
    points = await page.evaluate('r=>makeCheckpoints(r)', runs)
    cache = {'version': await page.evaluate('VERSION'), 'hash': digest, 'date': date.today().isoformat(),
             'from': f'{CAL_RUNS} bots per weapon, {CAL_HOURS} h each (build_sweep.py --calibrate)', 'checkpoints': points}
    CACHE.write_text(json.dumps(cache, indent=1, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
    print(f'Calibrated in {time.time() - t0:.0f} s → tools/checkpoints.json')
    return cache


def title(cp):
    return f"{cp['place']} ({', '.join(cp['why'])})"


def hero(cp, w):
    """The hero a build of weapon w plays at a checkpoint: its weapon's own (calibrated from that weapon's bots), else the pooled one (builds.js: heroAt)."""
    h = cp.get('by', {}).get(w)
    return {**cp, **h, 'mastery': {**cp['mastery'], **h['mastery']}} if h else cp


def hero_line(cp, cfg=None):
    one = lambda h: f"level {h['level']}, item level {h['ilvl']}, training gold {h['gold']:,}, mastery " + ' · '.join(f'{p} {v}' for p, v in h['mastery'].items())
    if not cp.get('by'):
        return f"stage index {cp['idx']}, " + one(cp)
    return f"stage index {cp['idx']}; " + '; '.join(f"{(cfg or {}).get('weapons', {}).get(w, w)}: " + one(h) for w, h in cp['by'].items())


def open_picks(b, cp):
    """(path, milestone, pick) of the picks this build has at this checkpoint."""
    m = hero(cp, b['weapon'])['mastery']
    return [(p, ms, o) for p, d in b['picks'].items() for ms, o in d.items() if int(ms) <= m[p]]


def short(b, cp, cfg):
    return f"{cfg['weapons'][b['weapon']]} " + '·'.join(o for _, _, o in open_picks(b, cp)) + f" · {b['train']} · " + '/'.join(cfg['rar'][g['rar']] for g in b['gear']) + f"  [{b['id']}]"


def lines_of(b):
    return {l['key'] for g in b['gear'] for l in g['lines']}


def ratio(a, b):
    """×with ÷ without, with ~ in front when the difference is no bigger than chance (2 standard errors)."""
    if len(a) < 2 or len(b) < 2 or not stat.mean(b):
        return '–'
    noise = 2 * (stat.variance(a) / len(a) + stat.variance(b) / len(b)) ** .5
    return ('~' if abs(stat.mean(a) - stat.mean(b)) < noise else '') + f'×{stat.mean(a) / stat.mean(b):.2f}'


def flag_of(v, med, cfg):
    far = abs(v - med) >= cfg['min']
    return 'DOMINANT' if far and v > cfg['high'] * med else 'DEAD' if far and v < cfg['low'] * med else ''


def report(cp, rows, cfg, minutes):
    """rows = [(build, result)]. Prints one checkpoint and returns (number of DEAD builds, {weapon: best progress})."""
    val = [r['progress'] for _, r in rows]
    med = stat.median(val)
    cut = stat.quantiles(val, n=10) if len(val) > 1 else val * 9
    print(f"\n{title(cp)}\n  {hero_line(cp, cfg)}")
    print(f"  {len(rows)} builds · median {med:.1f} stages in {minutes:g} min (p10 {cut[0]:.1f}, p90 {cut[8]:.1f})")
    ranked = sorted(rows, key=lambda x: -x[1]['progress'])
    group = {f: [b for b, r in rows if flag_of(r['progress'], med, cfg) == f] for f in ('DOMINANT', 'DEAD')}
    for f, sign, lim, word, (b, r) in (('DOMINANT', '>', cfg['high'], 'best', ranked[0]), ('DEAD', '<', cfg['low'], 'worst', ranked[-1])):
        print(f"  {f:<9} ({sign} {lim}× median): {len(group[f])} builds   {word}: {r['progress']:.1f}  {short(b, cp, cfg)}")
    by = {w: [r for b, r in rows if b['weapon'] == w] for w in cfg['weapons']}
    by = {w: v for w, v in by.items() if v}
    best = {w: max(r['progress'] for r in v) for w, v in by.items()}
    print('  By weapon:   ' + ' · '.join(f"{cfg['weapons'][w]} {stat.mean(r['progress'] for r in v):.1f} (best {best[w]:.1f}, par {stat.median(r['power'] for r in v):.2f})" for w, v in by.items()))
    # What a group of builds has more often than builds in general
    traits = lambda b: ({cfg['weapons'][b['weapon']], b['train'] + ' training'} | {o for _, _, o in open_picks(b, cp)}
                        | {cfg['rar'][g['rar']] + ' ' + g['kind'] for g in b['gear']})
    have = lambda bs, x: sum(x in traits(b) for b in bs) / len(bs)
    every, names = [b for b, _ in rows], sorted(set().union(*[traits(b) for b, _ in rows]))
    for f in group:
        if group[f]:
            top = sorted(names, key=lambda x: have(every, x) - have(group[f], x))[:4]
            print(f"  More often in {f} builds: " + ' · '.join(f'{x} {have(group[f], x):.0%} (all {have(every, x):.0%})' for x in top))
    print('  Picks:')
    for p in dict.fromkeys(p for b in every for p in b['picks']):
        parts = []
        for ms in sorted({m for b in every for m in b['picks'].get(p, {}) if int(m) <= hero(cp, b['weapon'])['mastery'][p]}, key=int):
            own = [(b['picks'][p][ms], r['progress']) for b, r in rows if p in b['picks']]
            opts = list(dict.fromkeys(o for o, _ in own))
            fast = [(b['picks'][p][ms], 1 / r['boss']) for b, r in rows if p in b['picks']]  # boss kill speed
            champ = [(b['picks'][p][ms], 1 / r['champ']) for b, r in rows if p in b['picks']]  # champion kill speed
            vs = lambda L, o: ratio([v for x, v in L if x == o], [v for x, v in L if x != o])
            parts.append(f'{ms}: ' + ' '.join(f'{o} {vs(own, o)} / boss {vs(fast, o)} / champ {vs(champ, o)}' for o in sorted(opts)))
        if parts:
            print(f"    {cfg['paths'][p]:<11}" + '   '.join(parts))
    # Each build against the average of its own weapon and rarities, so a line isn't judged by the item it comes on
    kin = lambda b: (b['weapon'], tuple(g['rar'] for g in b['gear']))
    mean = {k: stat.mean(r['progress'] for b, r in rows if kin(b) == k) for k in {kin(b) for b in every}}
    rel = [(b, r['progress'] / mean[kin(b)]) for b, r in rows if mean[kin(b)] > 0]
    lines = cfg['lines']
    can = lambda b, x: any(x in cfg['pool'][g['kind']] for g in b['gear'])
    print('  Lines:       ' + '  '.join(f'{x} ' + ratio([v for b, v in rel if x in lines_of(b)], [v for b, v in rel if can(b, x) and x not in lines_of(b)]) for x in lines))
    wm = {w: stat.mean(r['progress'] for r in v) for w, v in by.items()}
    rel = [(b, r['progress'] / wm[b['weapon']]) for b, r in rows if wm[b['weapon']] > 0]
    print('  Training:    ' + '  '.join(f'{t} ' + ratio([v for b, v in rel if b['train'] == t], [v for b, v in rel if b['train'] != t]) for t in cfg['training']))
    return len(group['DEAD']), best


def chapter_time(r, wall):
    """8 normal stages at the build's average stage time plus its champion and boss kill times (inf only when it made no progress at all)."""
    return float('inf') if r.get('stageT') is None else 8 * r['stageT'] + r['champ'] + r['boss']


def walled(r, cfg):
    """A wall: the boss not dead within BOSS_BENCH_S, or the champion not within its timer."""
    return r['boss'] > cfg['wall'] or r['champ'] > cfg['champTime']


def pairs(cps, rows, cfg):
    """Each mastery pair at each checkpoint where both picks are open, checked against PAIR_TARGETS. rows = [(checkpoint, build, result)].
    Weapon pairs are [Horde, Hunter] (config.js lists them in that order): progress and boss kill speed are A ÷ B (means), chapter is B ÷ A
    (medians), walls = builds whose boss isn't dead within BOSS_BENCH_S. Defensive pairs (Shield, PAIR_DEFENCE) only compare progress.
    A pair whose builds split exactly like another pair's (the same builds take its first pick, or its second) can't be told apart
    from it: it is listed with 'same' and no checks."""
    T, wall, out = cfg['pair'], cfg['wall'], []
    for cp in cps:
        here = [(b, r) for c, b, r in rows if c is cp]
        split = {}  # (path, milestone) -> the ids of the builds on its first pick, for the 'same' check
        for p, mss in cfg['mut'].items():
            for ms, (a, b) in mss.items():
                ids = frozenset(x['id'] for x, r in here if x['picks'].get(p, {}).get(ms) == a and int(ms) <= hero(cp, x['weapon'])['mastery'][p])
                rest = frozenset(x['id'] for x, r in here if x['picks'].get(p, {}).get(ms) == b and int(ms) <= hero(cp, x['weapon'])['mastery'][p])
                if ids and rest:
                    split[(p, ms)] = (ids, rest)
        for p, mss in cfg['mut'].items():
            for ms, (a, b) in mss.items():
                own = [(x['picks'][p][ms], r) for x, r in here if ms in x['picks'].get(p, {}) and int(ms) <= hero(cp, x['weapon'])['mastery'][p]]
                A, B = [r for o, r in own if o == a], [r for o, r in own if o == b]
                if not A or not B:
                    continue
                prog = stat.mean(r['progress'] for r in A) / max(1e-9, stat.mean(r['progress'] for r in B))
                boss = stat.mean(1 / r['boss'] for r in A) / stat.mean(1 / r['boss'] for r in B)  # = Hunter's kill time ÷ Horde's
                champ = stat.mean(1 / r['champ'] for r in A) / stat.mean(1 / r['champ'] for r in B)
                ca, cb = stat.median(chapter_time(r, wall) for r in A), stat.median(chapter_time(r, wall) for r in B)
                chap = cb / ca if ca < float('inf') else 1.0 if cb == ca else 0.0
                wa, wb = sum(walled(r, cfg) for r in A), sum(walled(r, cfg) for r in B)
                defence = p not in cfg['weapons'] or int(ms) in cfg['defence'].get(p, [])
                same = [f"{cfg['paths'][q]} {m}" for (q, m), (i2, r2) in split.items() if (q, m) != (p, ms) and {i2, r2} == set(split[(p, ms)])]
                if same:
                    checks = {}
                elif defence:
                    lo, hi = T['defence']
                    checks = {f'progress within {lo}–{hi}': lo <= prog <= hi}
                else:
                    checks = {'horde progress ≥ hunter': prog >= T['horde'], 'hunter boss ≥ 1.25× faster': boss <= T['boss'],
                              'hunter champion ≥ 1.25× faster': champ <= T['champ'], f"hunter chapter ≤ {T['chapter']}×": chap <= T['chapter'], 'hunter walls ≤ horde': wb <= wa}
                out.append({'checkpoint': cp['place'], 'path': p, 'milestone': int(ms), 'a': a, 'b': b, 'progress': prog, 'boss': boss, 'champ': champ,
                            'chapter': chap, 'chapter_a': ca, 'chapter_b': cb, 'walls': [wa, wb], 'of': [len(A), len(B)], 'defence': defence, 'same': same, 'checks': checks})
    return out


def print_pairs(res, cfg):
    print('\nPairs (A / B; weapons: A = Horde, B = Hunter): progress A÷B, boss and champion kill speed A÷B, chapter time B÷A (medians), walled builds A/B (boss or champion)')
    for x in res:
        print(f"  {x['checkpoint']:<9} {cfg['paths'][x['path']]:<11}{x['milestone']:>3}  {x['a'] + ' / ' + x['b']:<22} progress ×{x['progress']:.2f}  boss ×{x['boss']:.2f}  champ ×{x['champ']:.2f}  "
              f"chapter ×{x['chapter']:.2f}  walls {x['walls'][0]}/{x['walls'][1]} of {x['of'][0]}   "
              + ('NOT CHECKED: same builds as ' + ', '.join(x['same']) if x.get('same') else '  '.join(('pass ' if ok else 'FAIL ') + k for k, ok in x['checks'].items())))
    skip = [x for x in res if x.get('same')]
    res = [x for x in res if not x.get('same')]
    bad = [x for x in res if not all(x['checks'].values())]
    print(f"Pair targets: {len(res) - len(bad)}/{len(res)} pairs pass" + (f" ({len(skip)} not checked: their builds can't tell them apart)" if skip else '') + (' · failing: ' + ', '.join(f"{x['checkpoint']} {x['a']}/{x['b']}" for x in bad) if bad else ''))


CONFIG = """({version:VERSION,pair:PAIR_TARGETS,defence:PAIR_DEFENCE,wall:BOSS_BENCH_S,champTime:CHAMPION.time,mut:Object.fromEntries(Object.keys(PATHS).map(p=>[p,Object.fromEntries(msFor(p).map(ms=>[ms,MUT[p][ms].map(o=>o[0])]))])),high:SWEEP_HIGH,low:SWEEP_LOW,min:SWEEP_MIN,rar:RAR.map(r=>r.n),pool:Object.fromEntries(Object.keys(KIND_NAME).map(k=>[k,SLOT[slotOf(k)].pool])),lines:Object.keys(AFF),training:Object.keys(TRAIN_PROFILES),
 paths:Object.fromEntries(Object.keys(PATHS).map(p=>[p,pathName(p)])),weapons:Object.fromEntries(Object.keys(WEP).map(w=>[w,WEP[w].n+(WEP[w].twoHand?'':' + shield')]))})"""


async def main():
    a = argparse.ArgumentParser(prog='build_sweep.py', description='Plays many builds and reports which ones dominate and which are dead.')
    a.add_argument('--minutes', type=float)
    a.add_argument('--checkpoints', default='', metavar='all|NAMES')
    for f in ('--quick', '--calibrate', '--no-calibrate'):
        a.add_argument(f, action='store_true')
    for f in ('--only', '--json', '--csv'):
        a.add_argument(f)
    a = a.parse_args()
    t0 = time.time()
    async with async_playwright() as p:
        page = await game_page(p)
        digest = await page.evaluate('progressionHash()')
        cache = json.loads(CACHE.read_text(encoding='utf-8')) if CACHE.exists() else None
        old = stale(cache, digest)
        if a.calibrate or (old and not a.no_calibrate) or not cache:
            if not a.calibrate:
                print('checkpoints out of date, re-calibrating')
            cache, old = await calibrate(p, page, digest), False
        cps = cache['checkpoints']
        if a.calibrate:
            cfg = await page.evaluate(CONFIG)
            for cp in cps:
                print(f'  {title(cp)}: {hero_line(cp, cfg)}')
            return
        if a.checkpoints and a.checkpoints != 'all':
            names = [x.strip() for x in a.checkpoints.split(',')]
            unknown = [x for x in names if x not in [c['place'] for c in cps]]
            if unknown:
                sys.exit(f"no checkpoint {', '.join(unknown)}; there are: " + ', '.join(c['place'] for c in cps))
            cps = [c for c in cps if c['place'] in names]
        elif not a.checkpoints:
            cps = await page.evaluate('([c,n])=>capCheckpoints(c,n)', [cps, MAX_POINTS])
            if a.quick:
                cps = [cps[0], cps[len(cps) // 2]] if len(cps) > 1 else cps
        minutes = a.minutes or (5 if a.quick else 10)
        cfg = await page.evaluate(CONFIG)
        builds = await page.evaluate('n=>makeBuilds(n)', round(16 / len(cfg['weapons'])) if a.quick else None)
        if a.only:
            builds = [b for b in await page.evaluate('makeBuilds()') if b['id'] == a.only]
            if not builds:
                sys.exit(f'no build {a.only}')
            print(json.dumps(builds[0], indent=1, ensure_ascii=False))
        await page.context.browser.close()
        jobs = [(cp, b) for cp in cps for b in builds]
        res = await spread(p, jobs, lambda pg, j: pg.evaluate('([b,c,m])=>({...playBuild(b,c,m),boss:bossBench(b,c),champ:champBench(b,c)})', [j[1], j[0], minutes]))
    rows = [{'checkpoint': cp, 'build': b, 'result': r} for (cp, b), r in zip(jobs, res)]
    if a.only:
        for x in rows:
            r = x['result']
            print(f"{title(x['checkpoint'])}: {r['progress']:.2f} stages in {minutes:g} min, {r['deaths']} defeats, {r['power']:.2f} of par (off {r['off']:.2f}, def {r['def']:.2f}), "
                  f"boss alone {r['boss']:.1f} s, champion alone {r['champ']:.1f} s, normal stage {'–' if r['stageT'] is None else round(r['stageT'], 1)} s, ttk {r['ttk']:.0f} s, ttd {'never' if r['ttd'] is None else str(round(r['ttd'])) + ' s'}, shares " + ' · '.join(f'{k} {v:.0%}' for k, v in r['shares'].items()))
    else:
        dead, apart = {}, {}
        for cp in cps:
            n, best = report(cp, [(x['build'], x['result']) for x in rows if x['checkpoint'] is cp], cfg, minutes)
            if n:
                dead[cp['place']] = n
            top, low = max(best.values()), min(best.values())
            if top > cfg['high'] * low:
                apart[cp['place']] = f"{cfg['weapons'][min(best, key=best.get)]} {1 - low / top:.0%} behind"
        pair_res = pairs(cps, [(x['checkpoint'], x['build'], x['result']) for x in rows], cfg)
        print_pairs(pair_res, cfg)
        print(f"\ntarget: no DEAD builds · the best build of each weapon within ×{cfg['high']} of the top one")
        print('DEAD builds: ' + (', '.join(f'{k} {v}' for k, v in dead.items()) or 'none') + ' · best builds too far apart: ' + (', '.join(f'{k} ({v})' for k, v in apart.items()) or 'none'))
    if old:
        print('WARNING: the checkpoints are out of date (the progression numbers in config.js changed); run --calibrate')
    print(f'{len(rows)} test fights in {time.time() - t0:.0f} s')
    if a.json:
        Path(a.json).write_text(json.dumps({'version': cfg['version'], 'minutes': minutes, 'rows': rows, 'pairs': [] if a.only else pair_res}, ensure_ascii=False), encoding='utf-8')
    if a.csv:
        shares = list(rows[0]['result']['shares'])
        with open(a.csv, 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.writer(f)
            w.writerow(['id', 'checkpoint', 'weapon', 'picks', 'rarities', 'lines', 'training', 'stages gained', 'defeats', 'power/par', 'off', 'def', 'ttk', 'ttd', 'boss alone s', 'champion alone s', 'stage s'] + [f'share {s}' for s in shares])
            for x in rows:
                cp, b, r = x['checkpoint'], x['build'], x['result']
                w.writerow([b['id'], cp['place'], cfg['weapons'][b['weapon']], ' '.join(o for _, _, o in open_picks(b, cp)), ' '.join(cfg['rar'][g['rar']] for g in b['gear']),
                            ' '.join(f"{l['key']}:{l['roll']:.2f}" for g in b['gear'] for l in g['lines']), b['train'], round(r['progress'], 3), r['deaths']]
                           + [round(r[k], 3) for k in ('power', 'off', 'def', 'ttk')] + ['' if r['ttd'] is None else round(r['ttd'], 1), round(r['boss'], 1), round(r['champ'], 1), '' if r['stageT'] is None else round(r['stageT'], 1)] + [round(r['shares'][s], 4) for s in shares])

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')  # Windows pipes can't write × and → otherwise
    asyncio.run(main())
