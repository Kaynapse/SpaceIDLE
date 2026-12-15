# Balance: known issues for the big pass

Rule: no tuning until the big balance pass. Collect findings here. Tools and how often to run them: see CLAUDE.md › Checks. Baseline: `tools/baselines/latest.json`. Targets: `docs/benchmarks.md`.

## Pacing and walls

- Pace baseline (v0.5.26, 10 seeds, against the per-world targets): every player passes Earth to Ceres too fast (engaged: Ceres done on day 1, target 2.25-3.75), Jupiter a little late, then walls in Saturn; no run finishes Saturn (engaged target: by day 6-10). Light and idle end at Saturn 2-5 and Saturn 1-9: offline nearly erases the gap between players. After day 5 almost no anomaly runs (no Dark Matter at a wall) and no gear put on.
- Enemy HP grows ×1.11 per stage and ×1.4 per chapter; items grow ×1.08 per iL. Walls sit on champions and bosses (DPS checks).
- Bot (10 days, 3 h active a day) at v0.5.11: Greatsword wall Saturn 2 around day 6, Hammer Saturn 4 by day 10. Faster than planned.
- v0.5.17 skills are a big buff: Mars 5 bot went from 0.3 to 2.3 stages per 5 min. Halving them is an open question.
- Home arena (v0.5.15) is about 10% slower early (shorter field).
- Active play is not worth more than idle at a wall. Need time bands per world boss as a tuning anchor.
- Bot runs are seeded (`--seed`), play the three players with offline days (`--player`, `--days`) and use every system (talents, random picks, bag rows, Collection, Forge, anomaly runs); a daily report (power, gold by sink, items, deaths, Stardust, Dark Matter) ends with BENCH checks (pace, boss first attempts). `pace_check.py` plays 10 seeds per player and checks the median and slowest 10%; its result is the `pace` baseline.
- The build sweep's calibration bot now uses every system, but `setBuild` (builds.js) still sets no talents, Forge or Imprints: sweep builds are a little weaker than the checkpoint.

## Weapons

- Weapon gap 15 stages (target 5) at v0.5.6. Hammer's toughness doesn't help at DPS walls.
- Gear ceiling (perfect vs typical Rare): Greatsword 3.2×, Hammer 3.7×; target about 3×. Trim Hammer.

## Enrage and sustain

- Greatsword with heal picks feels immortal at ×10 Enrage: hero defence is 4-5× par at every boss, regen 2%/s base, Bloodthirst counts a boss hit as a kill every 1.5 s.
- Proposal: compound Enrage (×1.5 per step), check defence par, base regen, Bloodthirst boss rate.

## Economy

- Anomalies give no way past a wall yet: a run pays only Depth, a refund and Imprints (4, ranks I-III). Martin wants anomalies and talents to be how players get past walls, so runs need a reward that helps there.
- Anomaly runs (4 seeds, 15 days): the bot wins nearly all runs until Depth 10-12 (engaged), 17-22 (light) or 22-35 (idle), then loses every one for the rest of the 15 days. Depth never drops and there is no way to enter lower, so a lost run leaves nothing to do but grow.
- Forge purchases (4 seeds, 15 days, engaged): 13.6 per hour played on day 1, 3.6 on days 2-5, 1.6 on days 6-10, 0.9 by days 11-15 (target 3-5).
- Boss attempts per boss (same runs, engaged): 1.0 on Earth and Mars (never a loss), 1.6 on Ceres, 9.7 on Jupiter, 29 on the Saturn bosses reached.
- Gold split (4 seeds, 15 days): Training takes 96-100% of gold spent for every player (target 55-75%). The bot buys Training first, so it overstates this; when other sinks get real gold prices, give it a buying rule (best gain per gold) before trusting the check.
- Dark Matter dries up (same runs, engaged): anomaly runs per hour played 10 on day 1, 0.9 on days 2-5, 0.2 on days 6-10, 0.05 by days 11-15. No run won after day 1. Stardust found falls from 1,100 a day to about 100 and is nearly all spent.
- Training wait (4 seeds, 15 days, engaged): the next level costs 15 minutes of play on day 1, 124 on days 2-5, 491 by days 11-15 (target 7-13 throughout). Training costs grow ×1.7 per level, income ×1.10 per stage.
- Gear drops (4 seeds, 15 days, engaged): 59 items found per hour played on day 1, 12 on days 2-5, 6 by days 11-15 (target 9-15 throughout); 31 put on per hour on day 1, 0.4 by days 11-15 (target 0.5-1.5).
- Offline cap: 24 h now, 12 h decided for the pass. First bot runs: an idle player (2 × 10 min a day) gets 93-95% of its gold offline.
- Gold and Stardust pile up with no sinks (gold 7e12 by day 8; 11-16K Stardust unspent at the wall).
- Forge Upgrade +4%/step ≈ only 3 stages of iL growth: payoff is weak.
- Stardust is flat. Scaling income and costs per world needs per-item spent-Stardust in the save (stops the refund exploit).
- Collection fills too fast and its bonus comes too early. Measured (4 seeds, 15 days, engaged): 21 of 28 cards and 2 trophies when Earth is done (day 0.04), 3 trophies after Mars, 5.5 by day 15; Codex level 36 after Earth (+18% damage and HP), 123 by day 15 (+62%).
- Dark Matter from champions (5%) can be farmed by replaying stage 5 of the previous chapter: far more than the model's 4 champion kills per 30 min. Tune the rate or add a limit.
- Old saves got Dark Matter for bosses already beaten (v0.5.19): long saves start with a pile.

## Power buckets

- Gear lines give about 3% of power growth (plan 8%), Mastery 3-5% (plan 10%).
- Run stats show Mastery 0% for Greatsword: buckets count stat picks only. Show combat picks instead.
- Hero upgrades and any Rebirth must be stage-scaling multipliers, not flat steps.

## Anomalies

- v0.5.20 numbers are first guesses: star times (2:30 / 1:45), meteor damage, pull speeds, +1 stage per Depth. Measure real run times with the bot.
- v0.5.26 first guesses: Binary 2 × 60% HP (120% in all), survivor +30% damage and speed; Shield every 12 s for 6 s, 80% cut, 1 s stun on break (with Auto on, the 8 s skill breaks it by itself: decide if that is wanted).
- v0.5.25 first guesses: boss from Depth 5 with BOSS numbers (HP ×38 against the champion's ×12, so Depth 5 is a jump: check 2-star times), 60 s to rage; Split at 50%; Grows +20% damage and +10% size every 10 s, 5 times.
- v0.5.24 first guesses: rank III at Depth 25; Drag III 100%; Impact III slow 40% for 3 s; Ignite III explosion 150% in 50 px (chains through a pack); Dazzle III always-crit on dazzled enemies (strong with crit damage and bleed picks: check first).
- v0.5.23 first guesses: rank II at Depth 10; Drag II stun 0.5 s; Impact II +1 meteor; Ignite II spread 50 px (it chains, and a crater death spreads the crater's 50%/s for 3 s); Dazzle II jump 60 px.
- v0.5.22 first guesses: flare burn (15% / 4% / hero 6%, skill ×2), Eclipse (speed ×1.5, stun 1.5 s / 0.5 s), Ignite (100% over 3 s; crater 50%/s), Dazzle (0.8 s / 1.2 s). Dazzle on an 8 s skill may be strong with stun picks.
- Meteors can't be blocked (armour and Barrier still work): check that shield builds aren't worse off in Meteor Shower.
- Imprints work in story fights too: a new power source the buckets don't count yet.
- A strong build chains refunded runs until it stops 2-starring: check how far Depth runs ahead of the story.

- Fair rules modelled in Machinations: about 26 runs per 24 h play, Depth tracks power. Refunds anywhere let Dark Matter pile up: refund only at current Depth. If champion drops are the only source, it's about 1 run per 2-3 h at a wall.
