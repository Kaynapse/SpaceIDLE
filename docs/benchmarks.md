# Benchmarks

The targets every balance change is checked against. Written by `python tools/data_reference.py` from `BENCH` and the balance-tooling constants in `js/config.js`: change them there, never here, and only with a dated line in `docs/decisions.md`.

## Players

Each tool run plays one of these (`python tools/boss_bot.py --player ID --days N`). Sessions are equal and spread evenly over the day; between them the game's own offline progress runs.

| Player | id | Active a day | Sessions | Each session | Offline between |
|---|---|---|---|---|---|
| Engaged | engaged | 180 min | 3 | 60 min | 7 h |
| Light | light | 60 min | 2 | 30 min | 11.5 h |
| Idle | idle | 20 min | 2 | 10 min | 11.83 h |

## Pace

| Target | Stage | idx | Player | Days |
|---|---|---|---|---|
| Launch content: the Solar System | Pluto 5-10 | 399 | Engaged | 14–28 |

- The game has 400 stages (idx 0–399).
- A pace check plays 10 runs per player and reads the median and the slowest 10%. Both must land inside the target.

## Boss fights

- First attempt at a chapter boss: 25–45 s.
- Par: the hero a boss at stage index i is tuned for kills it alone in 35 s and survives it alone, without regen, for 35 s. Power ÷ par = 1.0 is on target.
  - Offence: `i=>enemyHp(i)*BOSS.hp/PAR.killS`
  - Defence: `i=>enemyDmg(i)*BOSS.dmg/BOSS.atk*PAR.surviveS`

## Power buckets

Planned share of the hero's power growth (log scale) from a new game. The boss bot flags a share below 0.5× (LOW) or above 1.3× (HIGH) its plan.

| Bucket | Plan share |
|---|---|
| Base | 57% |
| Training | 15% |
| Gear lines | 8% |
| Mastery | 10% |
| Talents | 10% |
| Skills | later |
| Artifacts | later |
| Rebirth | later |

## Builds

- Weapons: the best stage of any two weapons at most 5 stages apart (`tools/build_compare.py`).
- Build sweep: no DEAD builds (below 0.7× the median progress and 0.5 stages from it); DOMINANT is above 1.3×. The best build of each weapon within ×1.3 of the top one.
- Mastery pairs, Horde pick against Hunter pick: Horde progress at least 1× Hunter's; Hunter kills bosses and champions at least 1.25× faster; Hunter's chapter time at most 1.33× Horde's; no more walled builds than Horde (boss not dead within 60 s, champion not within 20 s).
- Defensive pairs (all of Shield, Greatsword 20, Blunt 15): progress within 0.75–1.33× of each other.

## Not set yet

Set in this order, each from the pace above:

- Days per world for each player
- Offline gold as a share of active gold
- Items found per hour, and how long one stays equipped
- Gold: share spent on each sink
- Stardust and Dark Matter earned and spent per day
- Deaths per hour, and how often the hero dies to a boss
- Anomaly runs: share lost at your own Depth
- Collection: cards and trophies per world
