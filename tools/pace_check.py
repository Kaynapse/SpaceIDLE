"""Pace check: plays each kind of player for N days, several seeds each, and checks the pace against BENCH in config.js.

    python tools/pace_check.py [--days N] [--seeds N] [--players engaged,light,idle] [--save]

Each run is boss_bot.py --player P --days N --seed k (k = 1..seeds; seeds defaults to BENCH.runs.seeds), side by side. N defaults
to the player's last target day, rounded up. A target counts as reached when the first session that beat its stage ends (days since a new game).
For each player it prints, every few days: the median run's best stage and the slow run's (the slowest BENCH.runs.slow share,
read as that quantile of the runs), and the medians of offline's share of gold, items found a day, items put on a day and
deaths a day ("hour away": what an hour offline pays against an hour played). Then each pace target (BENCH.pace) for that player: the day the median run and the slow run reached it.
Then the offline check (BENCH.offlineRate) on the median day of all runs. PASS = both inside the target's days; MISS = either too early or too late; OPEN = not reached yet while the run is shorter than the target.
--save also writes the result to tools/baselines/pace.json and its summary into tools/baselines/latest.json ("pace").
Needs Python 3 and Playwright (same as tests/run_tests.py).
"""
import argparse, asyncio, json, math, os, statistics, subprocess, sys, tempfile, time
from datetime import date
from pathlib import Path
from playwright.async_api import async_playwright
TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import data_reference  # reads BENCH and the world names from the game
from boss_bot import reached


def quantile(v, q):
    """The value q of the way up the sorted list (0 = lowest), nearest rank."""
    s = sorted(v)
    return s[min(len(s) - 1, max(0, round(q * (len(s) - 1))))]


async def play(gate, player, days, seed, out):
    async with gate:
        p = await asyncio.create_subprocess_exec(sys.executable, str(TOOLS / 'boss_bot.py'), '--player', player, '--days', str(days), '--seed', str(seed),
                                                 '--json', str(out), stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
        err = (await p.communicate())[1]
        if p.returncode:
            sys.exit(f'boss_bot.py --player {player} --seed {seed} failed:\n' + err.decode(errors='replace'))
    return json.loads(out.read_text(encoding='utf-8'))


def report(d, player, runs, days, slow):
    """Aggregate one player's runs: rows per day and the pace checks."""
    b = d['bench']
    place = lambda i: data_reference.place(d, i) if i >= 0 else '-'
    rows = []
    for k in range(days):
        day = [r['daily'][k] for r in runs]
        med = lambda key: statistics.median(x[key] for x in day)
        rows.append({'day': k + 1, 'best': statistics.median(x['best'] for x in day), 'slow': quantile([x['best'] for x in day], slow),
                     'offShare': med('offShare'), 'offRate': med('offRate'), 'drops': med('drops'), 'equips': med('equips'), 'deaths': med('deaths'),
                     'runs': med('runs'), 'lvl': med('lvl')})
    checks = []
    for t in b['pace']:
        if t['player'] != player:
            continue
        lo, hi = t['days']
        at = [reached(r['daily'], t['idx']) for r in runs]
        never = days + 1  # not reached in this run: counts as later than its last day
        got = [a if a is not None else never for a in at]
        med, slw = statistics.median(got), quantile(got, 1 - slow)
        seen = [v for v in (med, slw) if v != never]
        if any(v < lo for v in seen):
            res = 'MISS'  # too fast
        elif len(seen) < 2:
            res = 'OPEN' if days < hi else 'MISS'  # not reached yet: open while the target's days aren't all played
        else:
            res = 'PASS' if med <= hi and slw <= hi else 'MISS'
        show = lambda v: f'day {v:.2f}' if v != never else f'not in {days} days'
        checks.append({'name': t['n'], 'idx': t['idx'], 'days': [lo, hi], 'median': None if med == never else med, 'slow': None if slw == never else slw,
                       'reached': sum(a is not None for a in at), 'runs': len(runs), 'result': res,
                       'line': f"BENCH pace  {res:4}  {t['n']} ({place(t['idx'])}, {lo}-{hi} days): median {show(med)}, slowest {slow:.0%} {show(slw)}"
                               f" ({sum(a is not None for a in at)}/{len(runs)} runs reached it)"})
    lo, hi = b['offlineRate'] - b['offlineTol'], b['offlineRate'] + b['offlineTol']
    m = statistics.median(x['offRate'] for r in runs for x in r['daily'])
    res = 'PASS' if lo <= m <= hi else 'MISS'
    checks.append({'name': 'Offline gold per hour', 'result': res, 'median': m,
                   'line': f"BENCH offline {res:4}  an hour away pays {m:.0%} of an hour played (median day of all runs; target {lo:.0%}-{hi:.0%})"})
    # Gear: the average of all runs on day 1, days 2-5, then per 5 days (a single short day is too noisy); every block must be inside.
    # Items put on and Forge purchases: engaged only, the others get most of their upgrades and Stardust offline
    edges = [0, 1] + list(range(5, days, 5)) + [days] if days > 1 else [0, 1]
    waits = [statistics.median(s['trainMin'] for r in runs for x in r['daily'][i:j] for s in x['sessions']) for i, j in zip(edges, edges[1:])]
    lo, hi = b['trainMin']
    res = 'PASS' if all(lo <= v <= hi for v in waits) else 'MISS'
    checks.append({'name': 'Training wait, minutes', 'result': res, 'blocks': waits,
                   'line': f"BENCH gold  {res:4}  minutes of play for the next Training level on day 1, days 2-5, then per 5 days: {', '.join(f'{v:.1f}' for v in waits)} (target {lo:g}-{hi:g})"})
    # Training's share: all gold spent in the block, over all runs; None = nothing spent
    lo, hi = b['trainShare']
    shares = []
    for i, j in zip(edges, edges[1:]):
        sinks = [x['sink'] for r in runs for x in r['daily'][i:j]]
        spent = sum(sum(s.values()) for s in sinks)
        shares.append(sum(s['train'] for s in sinks) / spent if spent else None)
    res = 'PASS' if all(v is not None and lo <= v <= hi for v in shares) else 'MISS'
    checks.append({'name': "Training's share of gold spent", 'result': res, 'blocks': shares,
                   'line': f"BENCH gold  {res:4}  Training's share of gold spent on day 1, days 2-5, then per 5 days: {', '.join('-' if v is None else f'{v:.0%}' for v in shares)} (target {lo:.0%}-{hi:.0%})"})
    for key, name, tag in (('itemsH', 'items found', 'gear '), ('wornH', 'items put on', 'gear '), ('runsH', 'anomaly runs', 'dm   '), ('forgeH', 'Forge purchases', 'dust ')):
        if key in ('wornH', 'forgeH') and player != 'engaged':
            continue
        lo, hi = b[key]
        blocks = [statistics.mean(x[key] for r in runs for x in r['daily'][i:j]) for i, j in zip(edges, edges[1:])]
        res = 'PASS' if all(lo <= v <= hi for v in blocks) else 'MISS'
        checks.append({'name': name + ' per hour played', 'result': res, 'blocks': blocks,
                       'line': f"BENCH {tag} {res:4}  {name} per hour played on day 1, days 2-5, then per 5 days: {', '.join(f'{v:.1f}' for v in blocks)} (target {lo:g}-{hi:g})"})
    checks += tries(d, runs)
    if player == 'engaged':  # the others find most items offline, so hours played don't fit them
        n = b['players'][player]['sessions']
        each = b['players'][player]['activeH'] / n
        for r, (name, (lo, hi)) in enumerate(zip(d['rar'], b['setH'])):
            at = [next(((k + 1) * each for k, s in enumerate(s for x in run['daily'] for s in x['sessions']) if s['sets'][r] >= 7), math.inf) for run in runs]
            m = statistics.median(at)
            res = 'PASS' if lo <= m <= hi else 'OPEN' if m == math.inf and days * n * each < hi else 'MISS'
            checks.append({'name': f'Collection, {name} set', 'result': res, 'median': None if m == math.inf else m,
                           'line': f"BENCH cards {res:4}  {name} set complete after {'-' if m == math.inf else f'{m:.0f}'} h played (median run; target {lo:g}-{hi:g} h)"})
    return rows, checks, place


def tries(d, runs):
    """Tries per new boss: the average per world over all runs, and the hardest boss of each world for the median run that met it.
    A boss not beaten yet counts its tries so far, so too many is a MISS at once; too few is OPEN until every run beat the world's last boss."""
    b, tol, size = d['bench'], d['bench']['bossTriesTol'], d['perWorld'] * 10
    out = []
    for w, (name, want) in enumerate(zip(d['worlds'], b['bossTries'])):
        per = []  # per run: boss stage -> tries
        for r in runs:
            n = {}
            for x in r['bosses']:
                if x['idx'] // size == w:
                    n[x['idx']] = n.get(x['idx'], 0) + 1
            per.append(n)
        every = [v for n in per for v in n.values()]
        if not every:
            continue
        done = all(any(x['idx'] == (w + 1) * size - 1 and x['end'] == 'kill' for x in r['bosses']) for r in runs)
        mean = statistics.mean(every)
        top = max(statistics.median(n[i] for n in per if i in n) for i in {i for n in per for i in n})
        lo, hi = max(1, want - tol), want + tol
        res = 'MISS' if mean > hi or top > b['bossTriesMax'] else 'OPEN' if not done else 'PASS' if mean >= lo else 'MISS'
        out.append({'name': f'Boss tries, {name}', 'result': res, 'mean': mean, 'hardest': top, 'done': done,
                    'line': f"BENCH tries {res:4}  {name}: {mean:.1f} tries per boss on average (target {lo:g}-{hi:g}), hardest boss {top:g} (max {b['bossTriesMax']:g})" + ('' if done else ', not finished by every run')})
    return out


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--days', type=int, help="days per run (default: each player's last target day, rounded up)")
    ap.add_argument('--seeds', type=int)
    ap.add_argument('--players')
    ap.add_argument('--save', action='store_true')
    a = ap.parse_args()
    t0 = time.time()
    async with async_playwright() as p:
        br = await p.chromium.launch()
        d = await data_reference.read(br, data_reference.READ_BENCH)
        d['version'] = await data_reference.read(br, 'VERSION')
        await br.close()
    b = d['bench']
    seeds, slow = a.seeds or b['runs']['seeds'], b['runs']['slow']
    players = a.players.split(',') if a.players else list(b['players'])
    for pl in players:
        if pl not in b['players']:
            sys.exit(f'--players: {pl} is not in BENCH.players (config.js)')
    gate = asyncio.Semaphore(max(2, (os.cpu_count() or 4) - 2))
    with tempfile.TemporaryDirectory() as tmp:
        span = {pl: a.days or math.ceil(max([t['days'][1] for t in b['pace'] if t['player'] == pl] or [30])) for pl in players}
        jobs = [(pl, k) for pl in players for k in range(1, seeds + 1)]
        jobs.sort(key=lambda j: -span[j[0]] * b['players'][j[0]]['activeH'])  # longest runs first
        flat = await asyncio.gather(*[play(gate, pl, span[pl], k, Path(tmp) / f'{pl}{k}.json') for pl, k in jobs])
    result = {'days': span, 'seeds': seeds, 'slow': slow, 'players': {}}
    for pl in players:
        runs = [r for (q, _), r in zip(jobs, flat) if q == pl]
        days = span[pl]
        every = 1 if days <= 10 else 5
        rows, checks, place = report(d, pl, runs, days, slow)
        P = b['players'][pl]
        print(f"\n{P['n']} ({P['activeH'] * 60:g} min a day in {P['sessions']} sessions) · {seeds} runs of {days} days · median and slowest {slow:.0%}")
        print(f"{'day':>4}  {'median stage':<14}{'slowest':<14}{'level':>6}  {'offline gold':>12}  {'hour away':>9}  {'items/day':>9}  {'put on':>6}  {'deaths':>6}  {'anomaly runs':>12}")
        for r in rows:
            if r['day'] % every == 0 or r['day'] == 1:
                print(f"{r['day']:>4}  {place(int(r['best'])):<14}{place(int(r['slow'])):<14}{r['lvl']:>6.0f}  {r['offShare']:>12.0%}  {r['offRate']:>9.0%}  {r['drops']:>9.0f}  "
                      f"{r['equips']:>6.0f}  {r['deaths']:>6.0f}  {r['runs']:>12.0f}")
        for c in checks:
            print(c['line'])
        result['players'][pl] = {'rows': rows, 'checks': checks}
    print(f'\n{len(jobs)} runs in {time.time() - t0:.0f} s')
    if a.save:
        commit = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()
        result.update({'version': d.get('version'), 'commit': commit, 'date': date.today().isoformat()})
        (TOOLS / 'baselines' / 'pace.json').write_text(json.dumps(result, indent=1) + '\n', encoding='utf-8', newline='\n')
        latest = TOOLS / 'baselines' / 'latest.json'
        base = json.loads(latest.read_text(encoding='utf-8'))
        base['pace'] = {'version': d.get('version'), 'commit': commit, 'date': result['date'], 'how': f'pace_check.py --seeds {seeds}' + (f' --days {a.days}' if a.days else ''),
                        'players': {pl: {f'day{span[pl]}': {k: v for k, v in x['rows'][-1].items() if k != 'day'},
                                         'checks': [{k: v for k, v in c.items() if k != 'line'} for c in x['checks']]}
                                    for pl, x in result['players'].items()}}
        latest.write_text(json.dumps(base, separators=(',', ':')), encoding='utf-8', newline='\n')
        print('Saved tools/baselines/pace.json and the "pace" summary in tools/baselines/latest.json')

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    asyncio.run(main())
