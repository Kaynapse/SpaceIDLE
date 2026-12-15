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

Days from a new game until the world's last stage is beaten. The engaged player spends 0.5, 1, 1.5, 2, 3, 3.5, 4.5, 5 days in the worlds in turn; the others take 1×, 1.25×, 1.75× as long. A target is that day ±25% (at least ±0.5 day). The engaged player's Solar System must stay inside 14–28 days.

| World done | Stage | idx | Engaged | Light | Idle |
|---|---|---|---|---|---|
| Earth done | Earth 5-10 | 49 | 0–1 | 0.13–1.13 | 0.38–1.38 |
| Mars done | Mars 5-10 | 99 | 1–2 | 1.38–2.38 | 1.97–3.28 |
| Ceres done | Ceres 5-10 | 149 | 2.25–3.75 | 2.81–4.69 | 3.94–6.56 |
| Jupiter done | Jupiter 5-10 | 199 | 3.75–6.25 | 4.69–7.81 | 6.56–10.94 |
| Saturn done | Saturn 5-10 | 249 | 6–10 | 7.5–12.5 | 10.5–17.5 |
| Uranus done | Uranus 5-10 | 299 | 8.63–14.38 | 10.78–17.97 | 15.09–25.16 |
| Neptune done | Neptune 5-10 | 349 | 12–20 | 15–25 | 21–35 |
| Pluto done | Pluto 5-10 | 399 | 15.75–26.25 | 19.69–32.81 | 27.56–45.94 |

- The game has 400 stages (idx 0–399).
- A pace check plays 10 runs per player and reads the median and the slowest 10%. Both must land inside the target.

## Offline

- Offline earns 15% of active play's gold per hour (target 10%–20%): gold per hour away, up to the offline cap, ÷ gold per hour played that day. Checked per player on the median day.
- What it means for a day of each player (hours away capped at 12 h):

| Player | Played | Away (counted) | Gold from offline | Gold a day (1 = an hour played) | Of the engaged player's |
|---|---|---|---|---|---|
| Engaged | 3 h | 21 h | 51% | 6.15 | 100% |
| Light | 1 h | 23 h | 78% | 4.45 | 72% |
| Idle | 0.33 h | 23.67 h | 91% | 3.88 | 63% |

## Gold

- The cheapest next Training level costs 7–13 minutes of play (about 10): its price ÷ gold per minute over the last 10 minutes played, read at the end of each session. The same at every point of the game, for every player.
- Training gets 55–75% of all gold spent (about two thirds). Everything else that costs gold shares the rest: a new gold sink takes from that rest, never from Training. Price sinks in minutes of play.

## Gear

- Items found: 9–15 per hour played (about one every 5 minutes), offline finds not counted.
- Items put on: 0.5–1.5 per hour played (about 1), so with 6 slots an item lasts about a world. Engaged player only: the others find most upgrades offline.
- The same at every point of the game: the pace check takes the average of all runs on day 1, on days 2–5 and then per 5 days, and each must be inside.

## Stardust

- Forge purchases (Upgrade, Evolve or Recalibrate): 3–5 per hour played (about 4), the same at every point of the game. About 1 new item an hour needs 5 Upgrades to reach +5, so not everything can be maxed. Engaged player only: the others get much of their Stardust offline.

## Dark Matter

- Anomaly runs: 1.5–2.5 per hour played (about 2), the same at every point of the game, for every player. Each run costs 1 Dark Matter, so this sets how fast it comes in.
- Tries to beat each new Depth: 2–3. For the planned fixed Depths (`systems/anomalies.md`); not checked until they are built.

## Boss fights

- Average tries per new boss: Earth 1–1.5, Mars 1.5–2.5, Ceres 1.5–2.5, Jupiter 1.5–2.5, Saturn 2–3, Uranus 2–3, Neptune 2.5–3.5, Pluto 2.5–3.5. No single boss takes the median run more than 5 tries. Later bosses take a bit more: anomalies and talents are the way past a wall.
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

## Collection

- A rarity is complete (all 7 item kinds found) after: Common 1–3 h, Uncommon 5–10 h, Rare 15–30 h, Epic 45–70 h played. Engaged player only: the others find most items offline.
