# Anomalies

The end-game side content. A run plays out from your build and ends with a readable result. Numbers: `ANOMALY` and `DARK_MATTER` in config.js. Code: `js/anomaly.js`. Older design draft: https://claude.ai/artifact/DMTnt2AcYPJMGQfnLPtVHc

## Live

- **Dark Matter (v0.5.19):** first kill of a boss 1, World boss 3. Repeat boss kills drop no items; every 5 give 1. Champions: 5% chance of 1. Repeat kills and champions only count in the chapter you are pushing or the one before it. Nothing offline.
- **Entry (v0.5.20):** a Home row "Anomaly detected" while you own Dark Matter. The scan shows up to 3 different twists (2 for now), each with its Imprint, fixed until a run ends. Enter costs 1.
- **Run:** 3 waves of one stage's threat, then a champion. Enemies are built from your best stage + Depth - 1. No gold, XP, items, Mastery or Dark Matter inside a run. Leaving or closing the game loses it; after a close, the next start says so.
- **Stars:** 1 for a clear, 2 within 2:30, 3 within 1:45. Death or 4:00 is a loss. The header shows the time next to the time to beat.
- **Depth:** one shared ladder. 2 or 3 stars at your own Depth: one Depth deeper and the Dark Matter back. Anything else gives nothing; Depth never drops.
- **Twists:** Gravity Well (enemies are pulled to the centre), Meteor Shower (meteors land near the hero after a shadow warning and hit everyone), Solar Flare (flares burn everyone; the hero's skill recharges faster while he burns, and a burn never kills him), Eclipse (enemies rush in the dark; the returning light stuns them). The scan shows 3 of the 4.
- **Imprints (rank I):** the first 2-star clear of a twist gives its Imprint. They sit in the skill slots on Hero › Skills (Mastery 10 / 20 / 30) and work in every fight. Drag: the slash carries enemies along, the Hammer's crater pulls them in. Impact: a meteor where the slash ends, two around the Hammer's crater. Ignite: the slash sets enemies on fire, the Hammer's crater burns. Dazzle: the slash and the crater stun. 4 Imprints, 3 slots.
- **Rank II:** a 2-star clear at Depth 10 or deeper raises an owned Imprint to II. Drag II stuns when the pull ends, Impact II adds a meteor, Ignite II spreads fire when a burning enemy dies, Dazzle II stuns one more enemy.
- **Rank III:** the same at Depth 25, from II. Drag III hurts when the pull ends, Impact III craters slow, Ignite III explodes on death, Dazzle III makes hits on dazzled enemies crit.

- **Result (v0.5.21):** stars pop in, the time counts up, a hint says how much faster the next star needs, and bars show the run's top 4 damage sources. No score.
- **Boss (from Depth 5):** the final wave is a beaten boss, picked at random, with one boss twist: Split (two halves at 50% HP, both must die), Grows (harder and bigger every 10 s, 5 times), Binary (two bosses at 60% HP; the survivor rages) or Shield (a shield every 12 s that cuts attacks by 80%; the skill breaks it and stuns). It sits in the champion's slot: same bar, 60 s timer, then rage. No extra reward.
- **Run cues:** the clock turns amber 10 s before a star is lost; a ring and a sound mark a new wave; wells pull in specks, meteors leave a mark, Drag leaves a trail.

- **Rift on the Map (v0.5.21.1):** a marker beside the chapter of your best stage (and a dot on its world in the Solar System view) while a run can be started; tapping it opens the scan.

## Next

Selectable Depths (decided 15 Dec, built in the balance pass; replaces the one ladder and the rank II / III Depths above):

- 9 Depths in 3 tiers. Depths 1-3 give rank I Imprints, 4-6 rank II, 7-9 rank III. Each Depth is harder than the last.
- The player picks any unlocked Depth. Beating one (any win) unlocks the next.
- Every Depth has a fixed difficulty, not tied to your best stage. Depth 1 about as hard as late Mars, Depth 9 as late Pluto.
- A Depth can be repeated for the Imprints still missing from its tier. The scan always shows at least one that gives a missing Imprint.
- No Dark Matter back, ever.
- Every win gives something: a missing Imprint, or else it fills the tier's talent bar. A full bar gives 1 talent point. A lost run gives nothing.
- Each tier has its own bar and a limit of talent points, and each point needs more wins than the last. Draft, not agreed yet: 3 points per tier, needing 2, 3, 4 wins (tier 1), 5, 6, 7 (tier 2) and 8, 9, 10 (tier 3).
- Open: what stars are for (they used to unlock Depths and refund).
- Tries per new Depth: 2-3.

Later:

- Twists: Low Gravity, Pulsar, Alien Hive, Event Horizon.
- 2 twists per run from Depth 10, 3 from Depth 25.
- Gear rewards: not decided.
