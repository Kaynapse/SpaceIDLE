# Combat

The hero fights on his own. Numbers live in `js/config.js`; `docs/DATA.md` lists them all.

- **Stages:** 8 worlds × 5 chapters × 10 stages (400). Stage 5 of each chapter has a champion, stage 10 a boss; every 5th chapter's boss is a World boss.
- **Growth:** enemy HP ×1.11 per stage and ×1.4 per chapter; enemy damage ×1.08 per stage and ×1.35 per chapter.
- **Enemies:** roles grunt, rusher (from chapter 2), brute (3), swarmer (4). A spawn director keeps on-screen threat at a target and fires an event every 15-20 s (Column, Ring, Swarm burst, Elite pack). Max 30 enemies.
- **Elites:** ×6 HP, threat and rewards (×10 from chapter 8). Count as bosses for Hunter picks.
- **Champion:** 12 grunts of HP, 20 s timer, guaranteed drop. Failing resets stage 5.
- **Boss:** 38× HP, packs of adds. After 60 s it enrages: +50% damage every 5 s (no fail).
- **Boss loot:** first kill full loot and Dark Matter. Repeat kills drop no items; they fill the Dark Matter meter (see `anomalies.md`).
- **Auto-push** moves on after a clear; dying sends you back a stage into farming.
- **Offline:** computed from timestamps, cap 24 h, 65% efficiency, at most 0.15 threat/s.
- **Game feel** (hit-stop, shake, particles, damage numbers) never changes a fight's outcome.
