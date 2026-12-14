"""Build comparison: plays Greatsword and Hammer + shield with the balance bot and shows the gap between them.

    python tools/build_compare.py HOURS [RUNS]

Plays RUNS bots per build (default 5), side by side, each HOURS of game time (boss_bot.py --weapon), and
averages them: gold varies by 30% and more from run to run. Run k plays seed k (the same seeds for both builds), so a rerun gives the same table. Prints one table. gap = Hammer + shield against
Greatsword; shares are compared in points. The boss rows are taken at the last boss every run of both builds
reached, at its first attempt: the slower build gets there later, so with more power; read "minutes to
reach it" first. ttk and ttd (the middle run) leave combat picks out, the shares include them, power ÷ par only those that work on a boss.
Then each build's power buckets at that boss (its first run), any stat cap that was reached, and the gap.
The target is GAP_STAGES (config.js) stages. Gold is for information: one stage is worth about 10%.
Needs Python 3 and Playwright (same as tests/run_tests.py).
"""
import asyncio, json, math, os, statistics, sys, tempfile
from pathlib import Path
from boss_bot import bucket_lines
BOT=Path(__file__).resolve().parent/'boss_bot.py'
BUILDS=[('greatsword','Greatsword'),('blunt','Hammer + shield')]
mean=lambda v:sum(v)/len(v)
async def play(gate,weapon,hours,out,seed):
    async with gate:
        p=await asyncio.create_subprocess_exec(sys.executable,str(BOT),hours,'--weapon',weapon,'--seed',str(seed),'--json',str(out),
            stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.PIPE)
        err=(await p.communicate())[1]
        if p.returncode:sys.exit(f'boss_bot.py --weapon {weapon} failed:\n'+err.decode(errors='replace'))
    return json.loads(out.read_text(encoding='utf-8'))
async def main():
    hours,runs=sys.argv[1],int(sys.argv[2]) if len(sys.argv)>2 else 5
    gate=asyncio.Semaphore(max(2,(os.cpu_count() or 4)-2))
    with tempfile.TemporaryDirectory() as d:
        flat=await asyncio.gather(*[play(gate,w,hours,Path(d)/f'{w}{k}.json',k+1) for w,_ in BUILDS for k in range(runs)])
    A,B=flat[:runs],flat[runs:]
    at=[{b['idx']:b for b in r['bosses'] if b.get('report')} for r in flat]  # per run: each boss's first attempt
    common=set.intersection(*[set(x) for x in at])
    rows=[];gaps={}
    def row(name,a,b,fmt,rng=False,points=False):
        ma,mb=mean(a),mean(b);gaps[name]=g=(mb-ma)*100 if points else (mb/ma-1)*100 if ma else 0
        show=lambda v,m:fmt(m)+(f' ({fmt(min(v))}–{fmt(max(v))})' if rng and len(v)>1 else '')
        rows.append([name,show(a,ma),show(b,mb),f'{g:+.0f}'+(' pts' if points else '%')])
    n=lambda x:f'{x:,.0f}'
    row('stages cleared',[r['best']+1 for r in A],[r['best']+1 for r in B],n,rng=True)
    row('gold/min, last hour',[r['gpm'] for r in A],[r['gpm'] for r in B],n,rng=True)
    row('deaths per hour',[r['falls']/float(hours) for r in A],[r['falls']/float(hours) for r in B],n,rng=True)
    one=lambda x:f'{x:,.1f}'
    for k,name in (('champ','champion attempts/h'),('champWin','  won/h'),('champFail','  failed/h'),('elites','elites killed/h')):
        row(name,[r['tally'][k]/float(hours) for r in A],[r['tally'][k]/float(hours) for r in B],one,rng=True)
    pct=lambda x:f'{x:.0%}'
    for h in range(1,int(float(hours))+1):  # gold earned and spent, and salvage's share of income, in each hour
        at_h=lambda R:[s['gold'] for r in R for s in r['hourly'] if s['h']==h]
        ga,gb=at_h(A),at_h(B)
        if not ga or not gb:continue
        row(f'hour {h}: gold earned',[g['earned'] for g in ga],[g['earned'] for g in gb],n)
        row(f'  spent (training)',[g['spent'] for g in ga],[g['spent'] for g in gb],n)
        row(f'  salvage share',[g['salvShare'] for g in ga],[g['salvShare'] for g in gb],pct,points=True)
    if common:
        i=max(common);a,b=[x[i] for x in at[:runs]],[x[i] for x in at[runs:]]
        rows.append([f'At boss {a[0]["stage"]}:','','',''])
        pick=lambda f:([f(x) for x in a],[f(x) for x in b])
        row('  minutes to reach it',*pick(lambda x:x['t0']/60),n)
        row('  ttk, seconds',*pick(lambda x:x['ttk']),n)
        # ttd: "never" = regen heals more than the boss deals (the bot prints the hero's HP there), so a middle run instead of an average
        ttd=[statistics.median(v) for v in pick(lambda x:x['ttd'] if x['ttd']<x['heroHp']-1 else math.inf)]
        rows.append(['  ttd, seconds']+['never' if v==math.inf else n(v) for v in ttd]+['' if math.inf in ttd else f'{(ttd[1]/ttd[0]-1)*100:+.0f}%'])
        row('  power ÷ par',*pick(lambda x:x['report']['ratio']),lambda x:f'{x:.2f}')
        for k,c in enumerate(a[0]['report']['buckets']):
            row(f'  share: {c["n"]}',*pick(lambda x:x['report']['buckets'][k]['share']),lambda x:f'{x:.0%}',points=True)
    print(f'{hours} h, average of {runs} runs per build\n')
    head=['']+[n for _,n in BUILDS]+['gap'];w=[max(len(r[c]) for r in rows+[head]) for c in range(4)]
    for r in [head]+rows:print('  '.join([r[0].ljust(w[0])]+[r[c].rjust(w[c]) for c in (1,2,3)]).rstrip())
    if common:
        for (_,name),x in zip(BUILDS,(a[0],b[0])):print(f'\n{name} at {x["stage"]}, run 1:\n'+'\n'.join(bucket_lines(x['report'])))
    # every chapter boss all runs of a build reached: the hero's Power and the minutes to get there, first attempt, middle run
    each=[{b['idx']:b for b in r['bosses']} for r in flat]
    seen=lambda R:set.intersection(*[set(x) for x in R])
    sa,sb=seen(each[:runs]),seen(each[runs:])
    if sa|sb:
        print('\nChapter bosses (first attempt, middle run): Power · minutes to reach it')
        for i in sorted(sa|sb):
            cell=lambda R,s:(lambda v:f"{statistics.median([x['power'] for x in v]):>12,.0f} · {statistics.median([x['t0'] for x in v])/60:4.0f} min")([x[i] for x in R]) if i in s else ' '*19
            st=next(x[i]['stage'] for x in each if i in x)
            print(f'  {st:>5}  {cell(each[:runs],sa)}   {cell(each[runs:],sb)}')
    print()
    top={k:max(r['seen'][k] for r in flat) for k in ('crit','block','aspd')}
    print('highest values: '+', '.join(f'{n} {top[k]:.0%}' for k,n in (('crit','crit'),('block','block'),('aspd','attack speed bonus'))))
    gap=mean([r['best'] for r in A])-mean([r['best'] for r in B])
    print(f"gap: {abs(gap):.0f} stages (target: within {A[0]['gapStages']}) · gold {gaps['gold/min, last hour']:+.0f}%")
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')  # Windows pipes can't write × and → otherwise
    asyncio.run(main())
