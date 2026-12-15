# Decisions

Dated log of Martin's decisions, newest first. One line each. Add new ones on top.

## 15 Dec 2026

- Collection: trophies go; their effects can come back later (Mastery and Talent rework first). Each new card gives a small % bonus and a finished rarity a bigger one, +32% in all. Item tiers no longer raise it. Built in the balance pass.
- Anomalies get selectable Depths in 3 tiers: 1-3 give rank I Imprints, 4-6 rank II, 7-9 rank III. Repeat a Depth for missing Imprints; beating one unlocks the next. Fixed difficulty per Depth. No Dark Matter back for a clear. Replaces the single ladder; built in the balance pass.
- Repeat anomaly wins fill a talent bar (a full bar = 1 talent point). Points get slowly dearer and each tier of Depths gives at most 3: 34 wins for all 9 (the first draft, 54, would be a chore). A lost run gives nothing.

## 14 Dec 2026

- Boss tries: about 2-3 on average, rising slowly: Earth 1, Mars to Jupiter 2, Saturn and Uranus 2.5, Neptune and Pluto 3 (each ±0.5). No single boss above 5 for a typical player. At a wall, anomalies and talent upgrades are how the player gets past it.
- Stardust: about 4 Forge purchases per hour played (3-5), the same at every point of the game, so most but not all gear can be maxed.
- Dark Matter: about 2 anomaly runs per hour played (1.5-2.5), the same at every point of the game and for every player; it has to come mostly from normal play, new bosses are a bonus.
- Gold split: Training gets about two thirds of gold spent (55-75%); everything else shares the rest, and a new gold sink takes from that rest, never from Training.
- Gold: the next Training level costs about 10 minutes of play (7-13), the same at every point of the game.
- Gear: about 12 items found per hour played (9-15) and about 1 put on (0.5-1.5), the same at every point of the game, so an item lasts about a world.
- Offline earns 15% of active gold per hour (target 10-20%), with the 12 h cap: about 1.8 h of play for a full 12 h away.
- Pace per world (engaged player): 0.5, 1, 1.5, 2, 3, 3.5, 4.5, 5 days in Earth to Pluto (done by day 21), ±25% (at least ±0.5 day). Light players take 1.25× as long, idle players 1.75× (closer than 1.5× / 2.5×, so offline still counts).
- Offline cap goes from 24 h to 12 h, set in the balance pass (economy step), not before.
- Balance pass target: an engaged player (3 h a day) finishes the Solar System (Pluto 5-10) in 2-4 weeks. Light (1 h) and idle (20 min) players are measured too.
- Benchmarks are set once and kept in `BENCH` in config.js (`docs/benchmarks.md` is written from it); every later check uses them instead of new ones.
- Version numbers follow our own pace, not the roadmap: the roadmap's numbers are dropped.
- Before the balance pass: fix the tools and tests first (bots that play like players, offline days, repeatable runs), then set the targets.
- Boss twists: bosses return from Depth 5; Split and Grows first (v0.5.25), Binary and the skill-only shield next (v0.5.26). No extra reward for the boss.
- Dazzle III is "hits on dazzled enemies always crit", not the safer "stun jumps to 2 more".
- Imprint ranks are split: rank II in v0.5.23, rank III in v0.5.24, boss twists move to v0.5.25. Each rank adds one new effect, not a bigger number.
- Anomaly results show stars, time and damage bars, no score: a third number is clutter.
- The rift on the Map gets its own patch (v0.5.21.1), apart from the result-screen polish.
- Anomaly run (v0.5.20) ships with 2 twists done well (Gravity Well, Meteor Shower); Solar Flare and Eclipse follow in their own patch.
- A run cut off by closing the game stays lost (no refund), but the next start shows "run lost".
- Run rules: no gold, XP or items inside a run; a loss gives nothing and Depth never drops; the first 2-star clear of a twist always gives its Imprint; no danger levels yet.
- Anomalies ship in small patches: Dark Matter (v0.5.19), the run (v0.5.20), result screen and polish (v0.5.21), Imprint ranks II-III (v0.5.22), boss twists (v0.5.23).
- The first anomaly run patch already pays out rank I Imprints, so a win is worth something from day one.
- Dark Matter (v0.5.19): repeat boss kills drop no items; 5 repeat kills = 1. Champions 5%. Old saves are paid for bosses already beaten.
- Machinations credits are saved for the balance pass.
- Toasts and Home rows (v0.5.18.1): plain toasts move over the arena (bottom while a menu window is open); the ×1 / Max switch goes beside the HP bar; Training shows "×2 at N" only within 2 levels of a Breakthrough. Hold tip moves to v0.5.18.2.
- Skills page (v0.5.18): skill upgrade slots open at weapon Mastery 10 / 20 / 30 for every weapon, shown now (locked or empty) before Imprints exist; only the equipped weapon's skill is shown; the card shows the skill's share of damage; Auto switch on the page too. The hold tip moves to v0.5.18.1 (one risky thing per patch).
- Repo `docs/` is the single source of truth for vision, roadmap, systems and balance notes.
- Anomalies: one shared Depth ladder for all anomalies (not one per twist).
- Anomaly rewards: skill upgrades first (Imprints), gear rewards later. Must be constant to do, scale in difficulty, and not be abusable.
- Skill upgrades are a mix: Mastery opens upgrade slots, anomaly rewards power them.
- Skill hold-tip shows only what the skill does and its damage in %.
- Skill button alone is unintuitive: a Hero › Skills page comes next.
- Next big blocks: Skills page, then anomalies (end game), then extensive balancing.
- Machinations diagrams may be public (free plan). Ask before spending Credits.
- Skills: on a timer for now (charging later), Auto toggle default on. Greatsword Flying Slash, Hammer Falling Hammer. Effects must be good pixel art; current art is a stand-in.
- Show visual changes for OK before pushing; check screenshots for flaws (clipped icons etc.).
- 3 tabs: Home, Gear, Hero (Hero = Talents | Mastery, Skills later). Training lives on Home.
- New-item marker = small gold dot, cleared when leaving Gear.
- Menus open as a pop-up window over the dimmed game. Forge lives inside Gear (reached through an item's Upgrade).
- Home always shows something: arena ~43% of the screen, "spend rows" only when actionable, map/stats/cards as floating arena icons.
- Bag upgrade = one row (+6). Phone first; PC layout can lag.
- Enrage stacking issue (Greatsword near unkillable) waits for the big balance pass.
- Layout first, then simple skills. Combat should revolve around skills, unique, not copied.

## 13 Dec 2026

- Vision answers: slower game, side content leads, bosses are breakpoints, show all accomplishments, run result = score + rewards + summary.
- Anomalies lead side content: a stage with random twists; always open but entry costs a rare resource (from bosses). Beaten bosses with twists live inside anomalies (no Boss Gallery). Anomalies boost progress through a new reward built on current systems.
- First input: one big ability per weapon, auto-fires, player may choose the moment. Abilities change with Mastery and Talent picks.
- Boss repeat loot: the daily limit was a bad call; leaning to no repeat item loot at all.
- Collection fills too fast and gives bonuses too early: cards should come slower.
- Daily contracts and login streaks dropped.
- Rebirth on hold. Focus on polish and add-ons that make existing systems fresh.
- Design rule: upgrades, talents and trees must not be mostly flat % boosts. Cut clutter and over-explaining. Cost buttons: name centred, cost below.
- Calm UI for every tab (Gear, Forge, Training, Talents v2, Mastery star chart): all accepted. Keep the lock on bag tiles.
- Talents: fewer, bigger rewards; effect talents mixed with % talents. Respec not free (first one free).
- Training: Strength and Vitality only, Breakthroughs every 10 levels, paid in gold (hero progress stays apart from gear).
- Enrage after the boss timer instead of failing.
- Forge hub: Upgrade / Evolve / Recalibrate. Recalibrate bumps iL to best stage, keeps tier, rolls and Forge level; never scales ★ lines.
- Evolve: one rarity step, fodder = same slot + same rarity, cap at Epic, new line rolls max 0.70.

## 12 Dec 2026

- No balance changes until one big balance pass (after weapons, Mastery expansion, gear, Forge, hero upgrades). Collect findings only.
- Versioning: numbers count past 9. Features bump the 3rd number, fixes the 4th, milestones the minor.
- Still testing, no real players: save and balance churn is fine.
- Forge: level lives on the item, no failure chance, +4%/step main stat, max +5, 70% Stardust refund on salvage.
- Gear budget: a perfect item ≈ 3× a typical Rare.
