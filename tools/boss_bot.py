"""Boss balance bot: plays the real game headless at high speed like a normal player and reports every boss fight.

    python tools/boss_bot.py HOURS [--weapon greatsword|blunt] [--seed N] [--json FILE] [@overrides.txt]
    python tools/boss_bot.py --player engaged|light|idle --days N [...the same options]

The bot pushes stages, farms 120s after a death, buys the cheapest training, equips upgrades
(Gear tab comparison) and auto-salvages commons. Like a player it also (choices from its own seeded random, apart from the game's):
picks one of the two mutations at each milestone at random, spends talent points on a random open talent, buys a bag row when the
bag is nearly full, claims new Collection cards, spends Stardust on its worn items (Recalibrate when 10+ item levels behind, then
Evolve, then Upgrade), fills open skill slots with its Imprints, and enters an anomaly run (twist with an Imprint it lacks first)
whenever it has Dark Matter and isn't at a boss. A run still going when a session ends is played out first.
For each chapter boss it prints: player level, hero HP and DPS, boss HP and hit, ttk (seconds to
kill the boss alone), ttd (seconds the hero survives the boss alone), then each attempt
(k=kill, d=death, t=timeout, with seconds) and which attempt won.
Under it, the power buckets (BUCKETS in config.js) at the first attempt: the hero's power against a new
hero and against par (PAR in config.js: 1.0 = kills the boss alone in 35 s and survives it alone 35 s
without regen; picks that hit an area don't count here), and how much each bucket multiplies it. share = its part of
the growth (log scale); LOW / HIGH = far from its planned share. Mastery counts stat picks and combat
picks (measured in the fights since the last boss), so ttk and ttd, which leave combat picks out, differ.
Each full hour: stage, best, level, DPS, champion attempts, wins and fails and elites killed that hour, gold income per minute
(last 10 min), gold earned and spent that hour (the bot spends only on training) with salvage's share of what it earned, and
the next training costs. A full bag is salvaged for gold (everything but upgrades and Rares and better, the newest 20 kept).
Target since v0.4.3: first attempts take ~25-45s, ttk and ttd in the same range, a few tries at most.

--weapon  plays one weapon type only (blunt = hammer + shield) and salvages what it can't use.
--player  plays N days as that player (BENCH.players in config.js): each day its sessions, and between them the game's own offline
          progress (applyOffline) for the hours away. Prints a line per day instead of per hour: stage, best, level, active hours so far,
          gold earned active and offline that day and offline's share; under it gold spent by sink, items found / kept / put on,
          deaths, Stardust and Dark Matter got and spent, anomaly runs. Hours of active play = days x the player's hours a day.
At the end, BENCH lines check the run against config.js: the pace targets for this player (PASS, MISS, or OPEN while days are left)
and the first attempt at each chapter boss (median against BENCH.bossFirstTry). The JSON holds them as "checks".
--seed    the run's random seed (default 1): the same seed and the same numbers play the same run. Effects keep their own random.
--json    also writes the boss log, the hourly lines and the bucket reports to FILE.

Optional overrides file, one per line, to test numbers without editing the game:
    NAME=value                    replaces a config.js constant, e.g. BOSS_TIME_S=45
    --src                         then lines like  js/combat.js=old text>>new text
Needs Python 3 and Playwright (same as tests/run_tests.py). One seed is one run: compare several seeds (build_compare.py does).
"""
import asyncio, json, sys, shutil, tempfile, re
from pathlib import Path
from playwright.async_api import async_playwright
REPO=Path(__file__).resolve().parent.parent
# Seeded Math.random (mulberry32, the same as buildRnd in builds.js), set before the game's own scripts run
SEED_JS='(s=>{Math.random=()=>{s=(s+0x6D2B79F5)>>>0;let t=Math.imul(s^s>>>15,1|s);t=(t+Math.imul(t^t>>>7,61|t))^t;return((t^t>>>14)>>>0)/4294967296;};})(%d);'
BOT=r"""
window.__log=[];window.__t=0;window.__spent=0;window.__salv=0;window.__off=0;
// The bot's own choices use their own seeded random, so the game's random sequence stays the game's
const brnd=(s=>()=>{s=(s+0x6D2B79F5)>>>0;let t=Math.imul(s^s>>>15,1|s);t=(t+Math.imul(t^t>>>7,61|t))^t;return((t^t>>>14)>>>0)/4294967296;})(window.__seed*7919+17);
const any=a=>a[Math.floor(brnd()*a.length)];
// What the bot did with each system (the JSON's "systems")
window.__sys={sink:{train:0,bag:0,recal:0},drops:0,awayDrops:0,kept:0,equips:0,talents:0,picks:0,rows:0,claims:0,upgrades:0,evolves:0,recals:0,dustSpent:0,runs:0,wins:0,stars:[0,0,0,0],depth:1,imprints:{}};
const _end=anomEnd;anomEnd=win=>{const r0=S.anom.depth;_end(win);const r=R.anomRes;__sys.runs++;if(win)__sys.wins++;__sys.stars[r.stars]++;__sys.depth=S.anom.depth;__sys.imprints={...S.anom.imp};$('modal').classList.remove('show');};let farmT=0,cur=null,lastMsg='';
const _toast=toast;toast=m=>{lastMsg=m;};
// Gold from salvage (auto-salvage, full bag, and what the bot salvages itself), counted apart from kill gold
const salvOf=it=>typeof salvageGold==='function'?salvageGold(it.ilvl,it.rar):salvageVal(it);
const salvage=it=>{const g=salvOf(it);S.gold+=g;__salv+=g;};
const _give=giveItem;giveItem=it=>{const g=S.gold,kept=_give(it);__salv+=S.gold-g;__sys.drops++;if(kept)__sys.kept++;return kept;};
S.autoSalvR=[true,false,false,false];
// --weapon: start with that weapon, then use only that type (and shields, if it leaves a hand free); armour, helmets, boots and rings always
const ONLY=window.__weapon||null;
if(ONLY&&S.equip.weapon.kind!==ONLY){const i=S.inv.findIndex(x=>x.kind===ONLY),it=i<0?makeItem(ONLY,0,0):S.inv[i];if(i>=0)S.inv[i]=S.equip.weapon;S.equip.weapon=it;}
const usable=it=>!ONLY||it.kind===ONLY||!WEP[it.kind]&&(it.kind!=='shield'||!WEP[ONLY].twoHand);
window.__seen={weapons:{},crit:0,block:0,aspd:0};// what the hero used, and the highest value of each capped stat
// The bucket report (see the top of this file). Reading it starts the next combat-pick measurement.
function bucketReport(i){const p=powerBuckets(),cm=combatMult(),par=parRatio(stats(),i,combatMult(true)),by=R.dmgBy;R.dmgBy={};R.dmgBase=0;
 const power=p.power/p.anchor*cm;
 return {power,ratio:par.power,off:par.off,def:par.def,regen:par.regen,by,buckets:p.buckets.map(b=>{const c=BUCKETS.find(x=>x.id===b.id),m=b.id==='mastery',mult=m?b.mult*cm:b.mult,
  share=power>1?Math.log(mult)/Math.log(power):0;
  return {id:b.id,n:c.n,plan:c.plan,mult,share,flag:share<BUCKET_LOW*c.plan?'LOW':share>BUCKET_HIGH*c.plan?'HIGH':'',...(m?{stat:b.mult,combat:cm}:{})};})};}
const reported=new Set();
function botTick(){
 for(const it of S.inv.filter(x=>!usable(x))){salvage(it);S.inv.splice(S.inv.indexOf(it),1);}
 // training: buy cheapest affordable repeatedly
 for(let g=0;g<50;g++){let best=null,bc=1e300;for(const k in TRAIN){const t=TRAIN[k],l=S.training[k];if(t.max&&l>=t.max)continue;const c=trainCost(k,l);if(c<bc){bc=c;best=k;}}
  if(best&&S.gold>=bc){S.gold-=bc;__spent+=bc;__sys.sink.train+=bc;S.training[best]++;}else break;}
 // equip: Equip best (per slot, the bag item with the highest Power gain, same weapon type); without --weapon also a better weapon of the other type
 const worn0=SLOTS.map(s=>S.equip[s.id]?.id);// items put on (Equip best or a better weapon), for how long an item stays worn
 if(typeof equipBest==='function'){equipBest();if(!ONLY){let best=null,bs=UPGRADE_MIN;for(const it of S.inv)if(WEP[it.kind]){const s=compare(it).score;if(s>bs){bs=s;best=it;}}if(best)wear(best);}}
 else{let bi=-1,bs=1.005;S.inv.forEach((it,i)=>{const s=compare(it).score;if(s>bs){bs=s;bi=i;}});// builds before v0.5.0
  if(bi>=0){const it=S.inv[bi],slot=it.kind==='shield'?'shield':'weapon';S.inv[bi]=S.equip[slot];S.equip[slot]=it;}}
 __sys.equips+=SLOTS.filter((s,k)=>S.equip[s.id]&&S.equip[s.id].id!==worn0[k]).length;
 if(S.inv.length>=invCap()-2){const keep=S.inv.filter(x=>compare(x).score>1.005||x.rar>=2).slice(-20);for(const it of S.inv)if(!keep.includes(it))salvage(it);S.inv=keep;}// a full bag: salvage the rest
 // mutation picks: one of the two at random
 for(const p in PATHS)for(const ms of msFor(p))if(S.mastery[p].lvl>=ms&&!S.picks[p][ms]){S.picks[p][ms]=any(MUT[p][ms])[0];__sys.picks++;}
 // talents: a random open talent while points are free
 for(let x;talentFree()>0&&(x=TALENTS.filter(canRank)).length;){const t=any(x);S.talents[t.id]=(S.talents[t.id]||0)+1;__sys.talents++;}
 // bag row when nearly full and affordable; new Collection cards
 if(S.inv.length>=invCap()-6&&S.bagRows<BAG.maxRows&&S.gold>=bagCost()){const c=bagCost();S.gold-=c;__spent+=c;__sys.sink.bag+=c;S.bagRows++;__sys.rows++;}
 if(codexNew()){codexClaim();__sys.claims++;}
 // Stardust on worn items: Recalibrate (10+ item levels behind), then Evolve, then Upgrade, cheapest first
 for(const s of SLOTS){const it=S.equip[s.id];if(!it)continue;const d0=S.dust,g0=S.gold;
  if(recalGap(it)>=10&&recalibrate(it)){__sys.recals++;__spent+=g0-S.gold;__sys.sink.recal+=g0-S.gold;}
  if(evolve(it))__sys.evolves++;
  const f=it.forge||0;if(f<FORGE.max&&S.dust>=FORGE.cost[f]){S.dust-=FORGE.cost[f];it.forge=f+1;__sys.upgrades++;}
  __sys.dustSpent+=Math.max(0,d0-S.dust);}
 // Imprints into open empty skill slots
 for(let k=0;k<skillSlotsOpen();k++)if(!S.anom.slots[k]){const id=Object.keys(S.anom.imp).find(x=>!S.anom.slots.includes(x));if(id)S.anom.slots[k]=id;}
 // anomaly run: whenever there is Dark Matter, not at a boss and not in a run
 if(!R.anom&&S.dm>=1&&!isBoss()&&!cur){const sc=anomScan(),k=Math.max(0,sc.findIndex(tw=>!S.anom.imp[ANOMALY.twists[tw].imp]));anomEnter(k);}
 // re-push after farming 120s
 if(!S.autoPush){if((farmT+=1)>=120){S.autoPush=true;farmT=0;}}
 {const st=stats(),k=S.equip.weapon.kind;__seen.weapons[k]=1;__seen.crit=Math.max(__seen.crit,st.crit);__seen.block=Math.max(__seen.block,st.block);__seen.aspd=Math.max(__seen.aspd,st.aps/WEP[k].aps-1);}
 // boss tracking
 const i=stageIdx();
 if(cur&&(i!==cur.idx||S.best>=cur.idx)){cur.cleared=S.best>=cur.idx;cur.dur=+(__t-cur.t0).toFixed(1);cur.end=cur.cleared?'kill':(lastMsg.startsWith("Time")?'timeout':'death');__log.push(cur);cur=null;}
 if(!cur&&isBoss()&&i>S.best){const b=R.enemies.find(e=>e.boss);if(b){const st=stats();
  cur={idx:i,stage:S.chapter+'-'+S.stage,t0:__t,lvl:S.level,power:Math.round(powerOf(st)),heroHp:Math.round(st.hp),dps:Math.round(dpsOf(st)),bossHp:Math.round(b.max),bossHit:Math.round(b.dmg),regen:st.regen,block:+st.block.toFixed(2),
   ttk:+(b.max/dpsOf(st)).toFixed(1),ttd:+(st.hp/Math.max(1,b.dmg/(typeof BOSS==='object'?BOSS.atk:1.2)*(1-Math.min(st.block,0.75))*(1-(st.armour||0))-st.hp*st.regen)).toFixed(1),weapon:S.equip.weapon.kind};
  if(!reported.has(i)){reported.add(i);cur.report=bucketReport(i);}}}}
// Offline between sessions: the game's own applyOffline; its gold is counted apart (__off), so earned stays active-play gold
window.__away=s=>{while(R.anom){update(0.05);__t+=0.05;}const g=S.gold,n=__sys.drops;applyOffline(s);__off+=S.gold-g;__sys.awayDrops+=__sys.drops-n;$('modal').classList.remove('show');return S.gold-g;};
window.__snap=()=>({sys:{...__sys,sink:{...__sys.sink},stars:[...__sys.stars]},power:powerOf(stats()),dust:S.dust,dm:S.dm,cards:Object.keys(S.codex||{}).length,sets:RAR.map((_,r)=>Object.keys(S.codex||{}).filter(k=>k.endsWith(':'+r)).length),trophies:typeof trophy==='function'?Object.keys(TROPHY).filter(trophy).length:0,codexLvl:typeof codexLvl==='function'?codexLvl():0,falls:R.fails||0,stage:S.chapter+'-'+S.stage,best:S.best,lvl:S.level,dps:Math.round(dpsOf(stats())),earned:S.gold+__spent-__off,off:__off,spent:__spent,salv:__salv,tally:{...R.tally},
 train:Object.keys(TRAIN).map(k=>{const t=TRAIN[k],l=S.training[k];return [t.n,l,t.max&&l>=t.max?null:Math.round(trainCost(k,l))];})});
window.__run=secs=>{const end=__t+secs;let acc=0;while(__t<end){update(0.05);__t+=0.05;acc+=0.05;if(acc>=1){acc=0;botTick();}}
 return {t:__t,stage:S.chapter+'-'+S.stage,best:S.best,lvl:S.level};};
"""
async def main():
    argv=sys.argv[1:];args=[]
    def option(name):
        if name not in argv:return None
        i=argv.index(name);v=argv[i+1];del argv[i:i+2];return v
    weapon,out,seed=option('--weapon'),option('--json'),int(option('--seed') or 1)
    player,days=option('--player'),int(option('--days') or 0)
    hours=0.0 if player else float(argv.pop(0))
    for a in argv:
        args+= [l for l in open(a[1:]).read().splitlines() if l.strip()] if a.startswith('@') else [a]
    tmp=Path(tempfile.mkdtemp());shutil.copytree(REPO,tmp/'g',ignore=shutil.ignore_patterns('.git','tests','tools'))
    cfg=tmp/'g/js/config.js';c=cfg.read_text(encoding='utf-8')
    srcmode=False
    src=[]
    for a in args:
        if a=='--src':srcmode=True;continue
        if srcmode:src.append(a);continue
        k,v=a.split('=',1)
        c2=re.sub(r'(\b'+re.escape(k)+r'\s*=\s*)([^,;]+)',lambda m:m.group(1)+v,c,count=1);assert c2!=c,k;c=c2
    cfg.write_text(c,encoding='utf-8')
    for a in src:
        f,rest=a.split('=',1);old,new=rest.split('>>',1);fp=tmp/'g'/f;t=fp.read_text(encoding='utf-8');assert old in t,(f,old);fp.write_text(t.replace(old,new),encoding='utf-8')
    async with async_playwright() as p:
        b=await p.chromium.launch();pg=await b.new_page()
        await pg.add_init_script("window.requestAnimationFrame=()=>0;"+SEED_JS%seed)
        await pg.goto((tmp/'g/index.html').as_uri());await pg.wait_for_timeout(300)
        if weapon and not await pg.evaluate("k=>k in WEP",weapon):sys.exit(f'--weapon {weapon}: no such weapon in config.js')
        await pg.evaluate(f"window.__weapon={json.dumps(weapon)};window.__seed={seed};"+BOT)
        earned=[0];snaps=[];daily=[];mins=[0]
        async def minute():
            k=mins[0];mins[0]+=1
            st=await pg.evaluate("__run(60)")
            if k%30==29 and not player:print(f"{k+1:4d}min stage {st['stage']} best {st['best']} lvl {st['lvl']}",flush=True)
            sn=await pg.evaluate("__snap()");earned.append(sn['earned'])
            if (k+1)%60==0:
                sn['h']=(k+1)//60;sn['gpm']=(earned[-1]-earned[-11])/10;sn['gpm60']=(earned[-1]-earned[-61])/60
                sn['hour']={x:sn['tally'][x]-(snaps[-1]['tally'][x] if snaps else 0) for x in sn['tally']}  # champions and elites this hour
                prev=snaps[-1] if snaps else {'earned':0,'spent':0,'salv':0}
                g=sn['earned']-prev['earned'];sn['gold']={'earned':g,'spent':sn['spent']-prev['spent'],'salvage':sn['salv']-prev['salv'],'salvShare':(sn['salv']-prev['salv'])/max(1e-9,g)}
                snaps.append(sn)
            return sn
        if not player:
            for _ in range(int(hours*60)):sn=await minute()
        else:
            P=await pg.evaluate("p=>BENCH.players[p]||null",player)
            if not P:sys.exit(f'--player {player}: not in BENCH.players (config.js)')
            n=P['sessions'];length=round(P['activeH']*60/n);away=24*3600/n-length*60
            offH=n*min(away,await pg.evaluate("OFFLINE_CAP_S"))/3600  # hours away a day that offline pays for
            prev=await pg.evaluate("__snap()")
            for day in range(1,days+1):
                sess=[]
                for j in range(n):
                    for _ in range(length):sn=await minute()
                    rate=(earned[-1]-earned[-min(11,len(earned))])/min(10,len(earned)-1);cost=min(c for _,_,c in sn['train'] if c is not None)
                    sess.append({'t':round(day-1+j/n+length/1440,4),'best':sn['best'],'trainMin':cost/max(1e-9,rate),'cards':sn['cards'],'sets':sn['sets'],'trophies':sn['trophies'],'codexLvl':sn['codexLvl']})  # days since a new game when the session ends
                    await pg.evaluate("s=>__away(s)",away)
                sn=await pg.evaluate("__snap()")
                act,off=sn['earned']-prev['earned'],sn['off']-prev['off']
                y,z=sn['sys'],prev['sys'];dy=lambda k:y[k]-z[k]
                runs=dy('runs');dust=dy('dustSpent')
                d={'day':day,'sessions':sess,'trainMin':sorted(s['trainMin'] for s in sess)[n//2],'stage':sn['stage'],'best':sn['best'],'lvl':sn['lvl'],'dps':sn['dps'],'power':sn['power'],'activeH':mins[0]/60,'gold':act,'offline':off,
                   'offShare':off/max(1e-9,act+off),'offRate':(off/offH)/max(1e-9,act/(n*length/60)),'sink':{k:y['sink'][k]-z['sink'][k] for k in y['sink']},'deaths':sn['falls']-prev['falls'],
                   'drops':dy('drops'),'awayDrops':dy('awayDrops'),'itemsH':(dy('drops')-dy('awayDrops'))/(n*length/60),'wornH':dy('equips')/(n*length/60),'kept':dy('kept'),'equips':dy('equips'),'dust':{'got':sn['dust']-prev['dust']+dust,'spent':dust},
                   'dm':{'got':sn['dm']-prev['dm']+runs,'spent':runs},'runs':runs,'runsH':runs/(n*length/60),'wins':dy('wins'),'forge':{k:dy(k) for k in ('upgrades','evolves','recals')},'forgeH':sum(dy(k) for k in ('upgrades','evolves','recals'))/(n*length/60)}
                daily.append(d);prev=sn;sk=d['sink'];spent=sum(sk.values())
                print(f"day {day:3d}: stage {d['stage']} best {d['best']} lvl {d['lvl']} power {d['power']:.3g} | {d['activeH']:.1f} h played | gold {act:,.0f} active, {off:,.0f} offline ({d['offShare']:.0%} offline; an hour away pays {d['offRate']:.0%} of an hour played)\n"
                      f"         spent {spent:,.0f}: training {sk['train']/max(1,spent):.0%}, bag {sk['bag']/max(1,spent):.0%}, Recalibrate {sk['recal']/max(1,spent):.0%}; next Training level {d['trainMin']:.0f} min away | items {d['drops']} found ({d['awayDrops']} offline; {d['itemsH']:.1f} per hour played), {d['kept']} kept, {d['equips']} put on | "
                      f"deaths {d['deaths']} | Stardust +{d['dust']['got']:,} -{dust:,} | Dark Matter +{d['dm']['got']} -{runs} | anomaly runs {runs} ({d['wins']} won)",flush=True)
            hours=mins[0]/60
        log=await pg.evaluate("__log");seen=await pg.evaluate("__seen");caps=await pg.evaluate("CAPS");gap=await pg.evaluate("GAP_STAGES");bench=await pg.evaluate("BENCH");await b.close()
    shutil.rmtree(tmp,ignore_errors=True)
    summary(log)
    if not player:hourly(snaps)
    shares(log)
    y=sn['sys']
    print(f"Systems: talents {y['talents']}, picks {y['picks']}, bag rows {y['rows']}, Collection claims {y['claims']} | Forge: "
          f"{y['recals']} recalibrated, {y['evolves']} evolved, {y['upgrades']} upgrades, {y['dustSpent']:,} Stardust spent, {sn['dust']:,} left | "
          f"anomaly runs {y['runs']} ({y['wins']} won; stars 0/1/2/3: {'/'.join(map(str,y['stars']))}), Depth {y['depth']}, Imprints "
          +(', '.join(f"{k} {v}" for k,v in y['imprints'].items()) or 'none')+f", Dark Matter left {sn['dm']}")
    for k in ('crit','block','aspd'):
        if seen[k]>=caps[k]-1e-9:print(f"CAP reached: {k} at {seen[k]:.0%}")
    checks=bench_checks(bench,log,daily,player,days)
    print('\n'.join(c['line'] for c in checks))
    if out:
        span=min(60,len(earned)-1)
        Path(out).write_text(json.dumps({'hours':hours,'weapon':weapon,'seed':seed,'checks':checks,'systems':sn['sys'],'dust':sn['dust'],'dm':sn['dm'],'player':player,'days':days,'daily':daily,'best':sn['best'],'falls':sn['falls'],'gpm':(earned[-1]-earned[-1-span])/span,'tally':sn['tally'],'seen':seen,'gapStages':gap,'bosses':log,'hourly':snaps}),encoding='utf-8')
def reached(daily,idx):
    # Days since a new game when the first session ending with stage index idx beaten ended (None: not reached)
    return next((s['t'] for d in daily for s in d['sessions'] if s['best']>=idx),None)
def bench_checks(bench,log,daily,player,days):
    # This run against BENCH (config.js; docs/benchmarks.md): the pace targets for this player, and the first attempt at each chapter boss
    out=[]
    for t in bench['pace']:
        if t['player']!=player:continue
        lo,hi=t['days'];at=reached(daily,t['idx'])
        if at is None:res,txt='OPEN' if days<hi else 'MISS',f"not reached in {days} days (best idx {daily[-1]['best'] if daily else -1})"
        else:res,txt='PASS' if lo<=at<=hi else 'MISS',f"reached after {at:.2f} days"
        out.append({'id':'pace','name':t['n'],'result':res,'at':at,'line':f"BENCH pace  {res:4}  {t['n']} (idx {t['idx']}, {lo}-{hi} days): {txt}"})
    if daily:
        lo,hi=bench['offlineRate']-bench['offlineTol'],bench['offlineRate']+bench['offlineTol'];m=sorted(d['offRate'] for d in daily)[len(daily)//2]
        res='PASS' if lo<=m<=hi else 'MISS'
        out.append({'id':'offline','result':res,'median':m,'line':f"BENCH offline {res:4}  an hour away pays {m:.0%} of an hour played (median day; target {lo:.0%}-{hi:.0%})"})
    first={}
    for r in log:first.setdefault(r['idx'],r)
    if first:
        lo,hi=bench['bossFirstTry'];ds=sorted(r['dur'] for r in first.values());med=ds[len(ds)//2]
        inside=sum(lo<=x<=hi for x in ds)/len(ds);won=sum(r['cleared'] for r in first.values())/len(ds)
        res='PASS' if lo<=med<=hi else 'MISS'
        out.append({'id':'bossFirstTry','result':res,'median':med,'inside':inside,'won':won,
                    'line':f"BENCH boss  {res:4}  first attempts at {len(ds)} chapter bosses: median {med:.0f} s (target {lo}-{hi}), {inside:.0%} inside, {won:.0%} won"})
    return out
def hourly(snaps):
    # Where the bot stands each hour, champions (attempts, won, failed) and elites killed that hour, and gold income (last 10 min,
    # counting what it spent) against the next training costs
    for s in snaps:
        c=s['hour']
        print(f"{s['h']}h: stage {s['stage']} best {s['best']} lvl {s['lvl']} dps {s['dps']} | champions {c['champ']} ({c['champWin']} won, {c['champFail']} failed), "
              f"elites {c['elites']} | gold {s['gpm']:.0f}/min; this hour earned {s['gold']['earned']:,.0f}, spent {s['gold']['spent']:,.0f} (training), salvage {s['gold']['salvShare']:.0%} of income | "
              +', '.join(f"{n} L{l} " + (f"{c} ({c/max(1,s['gpm']):.1f}min)" if c is not None else 'max') for n,l,c in s['train']))
def summary(log):
    seen={}
    for r in log:seen.setdefault(r['stage'],[]).append(r)
    for s,rs in seen.items():
        f=rs[0];win=next((i+1 for i,r in enumerate(rs) if r['cleared']),None)
        print(f"{s:5} lvl{f['lvl']:3} hp {f['heroHp']:>8} dps {f['dps']:>8} bossHp {f['bossHp']:>9} hit {f['bossHit']:>7} ttk {f['ttk']:6} ttd {f['ttd']:6} | "
              +' '.join(f"{r['end'][0]}{r['dur']:.0f}" for r in rs[:8])+f"  won@{win}")
        if f.get('report'):print('\n'.join(bucket_lines(f['report'])))
def mult(x):
    return '×'+(f'{x:,.0f}' if x>=100 else f'{x:.1f}' if x>=10 else f'{x:.2f}')
def bucket_lines(r):
    L=[f"      power {mult(r['power'])} since a new hero · {r['ratio']:.2f} of par (off {r['off']:.2f}, def {r['def']:.2f})"+(' · regen outheals boss' if r['regen'] else '')]
    for b in r['buckets']:
        L.append(f"      {b['n']:<11}{mult(b['mult']):<10} share {b['share']:4.0%}  plan {b['plan']:4.0%}  {b['flag']:<4}"
                 +(f"  (stat {mult(b['stat'])} · combat {mult(b['combat'])})" if 'stat' in b else ''))
    return [x.rstrip() for x in L]
def shares(log):
    # Each bucket's share at the first and the last boss
    rs=[r for r in log if r.get('report')]
    if rs:
        a,z=rs[0],rs[-1]
        for x,y in zip(a['report']['buckets'],z['report']['buckets']):
            print(f"{x['n']:<11} share {x['share']:4.0%} at {a['stage']} → {y['share']:4.0%} at {z['stage']}  (plan {x['plan']:.0%})")
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')  # Windows pipes can't write × and → otherwise
    asyncio.run(main())
