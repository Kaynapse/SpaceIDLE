# Changelog

Only changes that are live in a published build get an entry here, newest first. Planned work lives in the roadmap.

Each entry: version, date, then one line per change, tagged **Build** (new or changed feature), **Fix**, **Tuning** (numbers only), **Design** (a rule changed) or **Code** (no player-facing change).

## v0.5.26.1 (2026-12-15)

- **Fix:** The skill info closes when you let go of the skill button. It stayed on the screen until a reload, because a display rule in the CSS beat the `hidden` attribute.
- **Fix:** Settings no longer shows an empty Restore row when there is no earlier save (the same cause).
- **Code:** One CSS rule now hides every element with the `hidden` attribute, and a test checks them all.

## v0.5.26 (2026-12-14)

- **Build:** Boss twist Binary: two bosses walk in, each with 60% of a boss's HP (two different bosses when two are beaten, else two of the same). When the first falls the other rages once: 30% more damage, 30% faster. Both must fall.
- **Build:** Boss twist Shield: every 12 s the boss raises a shield for 6 s. Attacks, mastery and talent damage are cut by 80%; the skill, Imprints and the run's twist are not. A skill hit breaks the shield and stuns the boss for 1 s.
- **Build:** A boss from Depth 5 now has one of four twists (Split, Grows, Binary, Shield). The Binary banner and result show both names.
- **Code:** No save change. `hit()` asks `anomShield()` only for an enemy with a shield up.

## v0.5.25 (2026-12-14)

- **Build:** Boss twists. From Depth 5 the final wave of a run is a boss you have beaten, picked at random, in place of the champion (below Depth 5, or with no boss beaten, it stays the champion). It has a boss's HP, damage, speed and size at the run's stage and 60 s before it rages.
- **Build:** The boss has one boss twist, picked at random on entering. Split: at 50% HP it becomes two smaller bosses, each with half of the HP left; both must die. Grows: every 10 s it hits 20% harder and gets 10% bigger, up to 5 times.
- **Build:** The final-wave banner reads "Final wave · Split" with the boss's name; the boss bar shows its name; the result's header adds it after the Depth. The run's twist hits it by the boss rules, and it is not dragged or pulled.
- **Code:** No save change. The boss rides in the champion's slot (`e.champ` with `e.bossCh`), so the champion's bar, timer and rage code is reused.

## v0.5.24 (2026-12-14)

- **Build:** Imprint rank III. A 2-star clear at your own Depth, at Depth 25 or deeper, raises that twist's Imprint from II to III. One rank per clear.
- **Build:** Drag III: enemies take 100% damage when the pull ends. Impact III: meteor craters stay 3 s and slow enemies in them by 40%. Ignite III: the dying burning enemy also explodes for 150% within 50 px, and the fire it spreads carries the explosion on. Dazzle III: the hero's hits on an enemy stunned by Dazzle always crit.
- **Build:** The scan card shows "Ignite III" or "III at Depth 25"; Hero › Skills shows the rank and one gold line per rank effect.
- **Code:** No save change. The hero's attack asks `dazzleCrit()` after its own crit roll, so the random rolls of a fight are unchanged.

## v0.5.23 (2026-12-14)

- **Build:** Imprint rank II. A 2-star clear at your own Depth, at Depth 10 or deeper, raises that twist's Imprint from I to II (you must own rank I first). Each rank II adds one effect, for both skills.
- **Build:** Drag II: enemies are stunned 0.5 s when the pull ends. Impact II: one more meteor (slash 2, Hammer 3). Ignite II: an enemy that dies burning from Ignite, or in the burning crater, sets enemies within 50 px on fire. Dazzle II: the stun jumps to one more enemy within 60 px.
- **Build:** The scan card shows "Ignite II" in gold when the run can give it and "II at Depth 10" before that; Hero › Skills shows the rank and its extra line; the result says "Imprint upgraded".
- **Code:** No save change (the save already stored a rank per Imprint).

## v0.5.22 (2026-12-14)

- **Build:** Twist Solar Flare: every 10 s a flare hits after a 1.5 s warning glow. Everything burns for 3 s: enemies lose 15% of their HP (bosses, elites, champions 4%), the hero 6% of max HP. A burn never kills the hero, and his skill recharges twice as fast while he burns.
- **Build:** Twist Eclipse: 12 s of light, then 4 s of dark that closes in over the last 1.5 s. In the dark enemies move 50% faster and only a circle around the hero is lit. When the light returns, enemies are stunned 1.5 s (bosses, elites, champions 0.5 s).
- **Build:** Imprint Ignite (from Solar Flare): Flying Slash burns enemies for 100% over 3 s; the Hammer's crater burns for 3 s, 50% a second. Imprint Dazzle (from Eclipse): Flying Slash stuns 0.8 s, the Hammer's crater 1.2 s (the usual stun rules for bosses and elites).
- **Build:** With 4 twists the scan shows 3 at random; 4 Imprints share the 3 skill slots. The result's "Meteors" bar is now "Twist".
- **Code:** No save change.

## v0.5.21.1 (2026-12-14)

- **Build:** Rift on the Map (MAP_RIFT): while you own Dark Matter and no run is on, a purple marker sits beside the chapter that holds your best stage. Tapping it closes the Map and opens the scan. It picks the first of 4 spots that stays on the map and clear of other nodes and labels.
- **Build:** The Solar System view puts a small purple dot on the world that holds the rift.
- **Build:** The scan's hint line names the place: "Frozen Tundra · Depth 1 · clear in 2:30 for 2 stars".

## v0.5.21 (2026-12-14)

- **Build:** Anomaly result sheet: the stars pop in 0.25 s apart with a tick each, the time counts up over 0.6 s, and a line says how many seconds faster the next star needs. With Screen effects off everything is simply there.
- **Build:** The result lists the run's top 4 damage sources as bars (Attacks, Skill, Imprints, Mastery, Talents, Meteors).
- **Build:** In a run: the clock turns amber 10 s before a star's time runs out; a new wave gets a ring and a sound; the tint fades in and out over 0.5 s.
- **Build:** Twist visuals: specks spiral into gravity wells, meteors leave a mark for 2 s, enemies carried by Drag leave a short trail.
- **Code:** No save change. All of it is drawing and sound; a test checks effects still never change a fight.

## v0.5.20 (2026-12-14)

- **Build:** Anomaly runs (ANOMALY, js/anomaly.js). A Home row "Anomaly detected" opens the scan once you own Dark Matter: one card per twist (up to three), each a twist and the Imprint it gives, fixed until a run ends. Enter costs 1 Dark Matter.
- **Build:** A run is 3 waves of one stage's threat, then a champion, fought at your best stage plus Depth - 1. It pays no gold, XP, items, Mastery or Dark Matter while it runs. Stars by time: 1 for a clear, 2 within 2:30, 3 within 1:45; death, 4:00 or leaving loses it.
- **Build:** 2 or 3 stars at your own Depth: one Depth deeper, the Dark Matter back, and the twist's Imprint the first time. Anything else gives nothing; Depth never drops.
- **Build:** Twists: Gravity Well (enemies within 130 px of the centre are pulled in at 45 px/s) and Meteor Shower (every 4 s a meteor lands near the hero after a 1.5 s shadow: 2 enemy hits to the hero, which armour, Barrier and the other defences reduce but block does not, 20% of their HP to enemies, 5% to champions).
- **Build:** Imprints, rank I, in the skill slots on Hero › Skills (tap a slot to step through the ones you own; a new one goes into a free slot). Drag: Flying Slash carries enemies 60 px, the Hammer's crater pulls enemies in for 2 s. Impact: a 200% meteor where the slash ends, two 150% meteors around the Hammer's crater. They work in every fight.
- **Build:** During a run the stage header shows the twist, Depth, wave, and the time next to the time to beat for the next star, the arena is tinted, and a banner names the twist. The auto-push button becomes Leave (tap twice). A sheet at the end shows stars, time and what you got.
- **Build:** If the game is closed during a run, the next start says the run was lost (the Dark Matter stays spent) and a new scan comes up.
- **Code:** Save v26 (anom: depth, scan, run open, Imprints owned and slotted).

## v0.5.19 (2026-12-14)

- **Build:** Dark Matter (DARK_MATTER), the entry resource for anomalies: 1 for the first kill of a boss, 3 for a World boss. Repeat boss kills fill a meter and every 5 give 1. A champion has a 5% chance to drop 1. Repeat kills and champions only count in the chapter you are pushing or the one before it. Nothing comes in offline. Nothing spends it yet.
- **Build:** A Dark Matter counter sits beside Stardust once you own some. The boss stage line reads "First kill: 1 Dark Matter", then "Dark Matter 3 / 5".
- **Build:** The XP bar sits under the level in the top bar, so it keeps its width when gold, Stardust and Dark Matter all show.
- **Design:** Repeat boss kills drop no items, and the daily boss loot limit (BOSS_DAILY, 5 full-loot repeats a day) is gone.
- **Code:** Save v25: bosses already beaten pay their first-kill Dark Matter; the daily counter (bossDay) is removed.

## v0.5.18.2 (2026-12-14)

- **Build:** Hold the skill button 0.4 s (SKILL_HOLD) for a tip above it: name, what it does and damage %. Letting go or sliding off hides it without casting; a short tap still casts. No long-press menu or text selection on the button.

## v0.5.18.1 (2026-12-14)

- **Fix:** Plain toasts sat just above the tabs and hid the Home rows; they now sit at the top of the arena, under the item-found ones. While a menu window is open on a phone they show at the bottom, clear of its header and tabs.
- **Fix:** Only one Home row fit fully on a 390×844 phone (none on 360×740). The Training header line is gone (its ×1 / Max switch sits beside the HP bar), Training cells are 85px (were 105) with name and level on one line, rows are 48px (were 58) and Home gaps 4px (were 6): 3 full rows at 390×844, 2 at 360×740.
- **Design:** Training shows "×2 at N" only within 2 levels of a Breakthrough (BRK_NEAR).

## v0.5.18 (2026-12-14)

- **Build:** Hero › Skills, a third tab next to Talents and Mastery: the equipped weapon's skill with its icon, name and what it does (new `d` in SKILLS), its damage (400% / 600%), cooldown (8 s / 10 s) and its share of all damage dealt since the game was opened.
- **Build:** An Auto switch on the Skills page, the same setting as the arena's Auto tag.
- **Build:** Three skill upgrade slots that open at weapon Mastery 10, 20 and 30 (SKILL_SLOTS); empty for now, Imprints fill them later. No save change.

## v0.5.17.3 (2026-12-14)

- **Fix:** The Map icon's ring reaches past its 24-unit box and was clipped at its ends since the icons grew; floating icons now draw outside their box.

## v0.5.17.2 (2026-12-14)

- **Design:** The floating Map, Stats and Cards icons are 26px (were 18), with a thin dark edge and a cyan underglow so they read on any arena.

## v0.5.17.1 (2026-12-14)

- **Design:** Skill button 48px (was 56). On cooldown it is greyed (icon faded), the seconds left sit in the middle and a ring around it empties as the skill comes back; ready = gold edge and glow, no ring. Auto is a small tag on a 44px touch area.
- **Design:** Map, Stats and Cards are frameless 44px icons floating on the arena (no labels, soft shadow); Stats and Cards sit closer under Map.

## v0.5.17 (2026-12-14)

- **Build:** Skills, one per weapon type, on a timer (SKILLS in config.js). Greatsword: Flying Slash (every 8 s), a crescent that flies toward Leo's target and hits each enemy in its path once for 4× damage. Hammer: Falling Hammer (every 10 s), a giant hammer that lands after 0.45 s on the enemy with the most others within 50 and hits all of them for 6× damage. Starting numbers; the big balance pass sets them. Offline progress is unchanged.
- **Build:** Skill button at the bottom left of the arena (cooldown fills it, seconds left, gold when ready; tap to fire) and an Auto toggle beside it, saved, on by default (save v24).
- **Build:** Pixel-art effect sheets made by tools/sprites/pixfx.py: the slash crescent (6 frames, with after-images), the falling hammer (2 frames, drawn at double size with a landing shadow) and its impact (7 frames: flash ring, dust, debris, cracks). Shake and the landing sound follow the usual Screen effects and sound rules.

## v0.5.16 (2026-12-14)

- **Design:** The nav is Home, Gear, Hero (wide screens: Gear, Hero). Hero holds Talents | Mastery; Mastery keeps its weapon tabs and star chart. The Mastery tab is gone.
- **Design:** Training lives on Home: a Training header with the ×1/Max switch and one cell per stat (×multiplier, level, next Breakthrough, Train button), above the Home rows. Home rows no longer list Training, and Home always has something to tap.
- **Design:** The Hero badge marks a free talent point or a waiting Mastery pick; affordable Training shows as gold buttons on Home instead of a badge. On short phones (under 700px tall) the arena takes at most 44% of the screen to make room.

## v0.5.15.1 (2026-12-14)

- **Design:** The NEW pill on bag tiles is now a small gold dot in the top-right corner. All dots clear when you leave Gear (before: only when each item was opened), so each visit marks only what dropped since the last one.

## v0.5.15 (2026-12-14)

- **Design:** Home screen. The arena is about square (240×230 world, was 240×380) and takes the top ~43% of a phone; Home rows fill the rest. Rows show only what you can do now, gear upgrade first: "Gear upgrade ready", the cheapest Forge Upgrade of a worn item, Mastery pick, Talent points, then affordable Training. With nothing to do, the cheapest Training shows as the next goal. At most 4 rows (HOME_ROWS).
- **Design:** Stats and Cards (Collection) are buttons on the arena edge under Map, with a dot when cards wait to be claimed. They left the Gear header, which keeps only Equip best.
- **Tuning:** Ring events have radius 70 (was 95) to fit the shorter arena. The shorter field costs about 10% early pace (quick sweep Earth 3: 2.8 vs 3.1 stages per 5 min); later stages unchanged.

## v0.5.14 (2026-12-14)

- **Design:** On phones, menus open as a window over the dimmed game (10px margin) instead of a sheet with a combat strip. The same tab, ✕, Home, a tap on the dimmed game or a swipe down closes it. The top strip (gold, Settings) stays usable.
- **Design:** The nav is Home, Gear, Hero, Mastery. The Forge tab and the locked "Soon" slot are gone; wide screens show Gear, Hero, Mastery.
- **Build:** The Forge opens from an item: Upgrade in the slot panel (worn item) or in Compare opens it on that item, with Upgrade | Evolve | Recalibrate and ‹ Gear to go back. The Forge hub and its item picker are gone; the bag shows only on Evolve, for fodder.

## v0.5.13.2 (2026-12-14)

- **Fix:** Cost labels on buttons (Train, Forge, bag +6) showed a dark square box behind them since v0.5.11: the Collection card style shared their class name. Collection cards now have their own class.

## v0.5.13.1 (2026-12-14)

- **Tuning:** Each bag upgrade adds 6 slots instead of 5, one full row on a phone. Rows already bought count as 6 too (max 90 slots, was 80). Price unchanged.
- **Design:** The bag buy tile shows only a big "+6" with its cost below.
- **Fix:** The NEW tag moved to the tile's top-right corner, so it no longer covers the item level. The lock shows there once NEW clears.

## v0.5.13 (2026-12-13)

- **Design:** Mastery star chart. Each path is drawn over its own nebula (Hammer orange and violet, Greatsword blue, Shield green); milestones are stars on a centre line that lights up in the path colour, part of the way toward the next star.
- **Design:** Picks are round orbs with their names under them (Horde / Hunter under weapon picks). Chosen orbs glow in the path colour, the other pick shrinks and is crossed out, a waiting pair glows gold.
- **Design:** A slim card (name, milestone, text, gold Choose) only for a waiting or tapped pick; Reset picks is a small link in the header. The band header and "From hammer damage" are gone.

## v0.5.12 (2026-12-13)

- **Design:** Talents rebuilt visually. Branch colours (Fury orange, Aegis cyan, Fortune gold) on the branch bar, icons, rank diamonds and learned cards; a line icon on every talent (config.js).
- **Design:** Stat talents sit in pairs of small cards with rank diamonds; effect talents and capstones get wide cards with a diamond badge that lights up once learned. Learned cards are tinted in the branch colour.
- **Design:** A spine down the left fills in the branch colour as points go in; its diamonds are the tier gates (3 / 6 / 8) and light up when a tier opens.
- **Design:** One line on top ("1 point · next at Lv 60") with Reset as a small link; a small gold + only where a point can go now; no Max / Learned buttons.

## v0.5.11.3 (2026-12-13)

- **Design:** Calmer Training. One Train button per stat (Breakthrough on its level); a ×1 / Max switch on top replaces each card's Max button, and Max buys every level you can afford.
- **Design:** Cards lead with the total bonus (×83.2 damage) and a line icon per stat; "+10% a level" is gone; the Breakthrough bar is gold and thinner.
- **Code:** Save v23: the switch is saved (buyMax), starting on ×1.

## v0.5.11.2 (2026-12-13)

- **Design:** Calmer Forge. The hub's three boxes are slimmer (72px, smaller icons and titles, softer edges and glow).
- **Design:** Forge picker: Equipped and Bag are small dim labels with a hairline (no band or tick), the equipped row has no panel, the bag shows 6 tiles a row.

## v0.5.11.1 (2026-12-13)

- **Design:** Calmer Gear tab. The doll loses its slot labels and Avg iL; Equip best is the one wide button (hidden while nothing in the bag is better), Stats and Collection are icon buttons beside it.
- **Design:** Bag header without a band: dim "Bag n / max", Sort icon, outline Salvage. Auto-salvage moved into the Salvage screen (and Settings).
- **Design:** Bag 6 tiles a row on phones; tiles keep ▲, iL, +n and the lock, ★ only shows on the item's lines; softer rarity edges; the buy-slots tile is an outline, gold only when you can afford it.

## v0.5.11 (2026-12-13)

- **Build:** Collection (Gear › Collection): 28 cards, one per item kind (Greatsword, Hammer, Shield, Armour, Helmet, Boots, Ring) and rarity. Every drop (salvaged ones too) and every Evolve lights its card at the item's tier; a better tier raises it. Nothing is used up.
- **Build:** Claim turns new card tiers into Codex levels: +0.5% damage and max HP each (Gear lines bucket). A gold Claim button and a dot on the Collection button show when there is something to claim.
- **Build:** All four rarities of a kind claimed = its trophy: Wide Arc (Greatsword reach +20%), Aftershock (every 3rd Hammer hit cracks the ground for 60% a second later), Rebound (each block +10% damage for 3 s, up to 5), Last Stand (once a stage a killing blow leaves 1 HP and 2 s immune), Clear Sight (first hit on each enemy crits), Quick Start (+50% attack speed for the first 5 s of a stage), Echo (crits have 25% to strike again).
- **Code:** Save v22: the Collection starts with the items you own, ready to claim.
- **Tuning:** Bots (engaged, 10 days, claiming): Greatsword walls at Saturn 2-9 by day 6; Hammer + shield reaches Saturn 4-3 by day 10. Faster than v0.5.10; Codex strength is a big-pass item.

## v0.5.10 (2026-12-13)

- **Build:** Talents rebuilt around effects. A point at level 10, then one every 10 levels (was 5); tier gates 3 / 6 / 8 points in the branch. Stat talents have 2-3 bigger ranks; each branch has two one-point effect talents (names in cyan): Combo (every 5th attack strikes twice more at 50%), Arc (crits jump to the 2 nearest enemies for 40%, drawn as lightning), Barrier (a 25% max HP shield, back after 6 s without a hit), Overcharge (damage taken charges a 300% nova around Leo), Lucky Find (3% of kills drop a gold cache worth 25 kills).
- **Build:** New capstones: Expose replaces Deathblow (each hit on a boss, champion or elite: +1% damage taken, up to +60%); Unbreakable replaces Bastion (Enrage hits you at most ×1.5, and each Enrage step gives +20% damage). Sharpen and Recovery are gone.
- **Design:** Save v21: talents start empty with every point back, and the next reset is free.
- **Tuning:** Bots (engaged, 10 days): Greatsword Saturn 1-9 by day 8; Hammer + shield Jupiter 5-4 by day 10 (single runs, noisy).

## v0.5.9 (2026-12-13)

- **Design:** Enrage replaces the timer fail. A boss (60 s) or champion (20 s) past its timer fights on with damage ×(1 + 0.5 × n): n = 1 at once, +1 every 5 s. Only a death ends the attempt. The banner shows "Rage ×1.5" instead of the clock. Bastion still stretches the timer, so it delays Enrage.
- **Tuning:** Bots (engaged, 3 h a day): Greatsword walls at Jupiter 5-4 by day 8 (was Jupiter 3-4, day 7); Hammer + shield reaches Saturn 1 by day 10 (was walled at Ceres 5-4). 3 h build_compare gap 19 → 21-24 stages (Hammer still slower early). Hammer damage unchanged (×1.84 tested: early gap 9, but it pulls well ahead later).

## v0.5.8 (2026-12-13)

- **Build:** Cost buttons show the action centred with the cost under it: Train / Breakthrough, talent Reset, bag slots, Upgrade +N, Evolve, Recalibrate (Compare's Upgrade keeps its stat change as a third line). Affordable buttons no longer add ▲; the gold fill shows it.
- **Build:** Less text: Training cards read "×13.2 damage · +10% a level" and "×2 at Lv 30"; the Talents header reads "4 points to spend · next at Lv 45"; ranked talents show their total; the branch blurb, the duplicate Training header, the Stats and Mastery tap hints and "· active" on Mastery are gone; an empty bag says "Bag is empty".
- **Build:** Number suffixes go past Qi: Sx, Sp, Oc, No, Dc, Ud, Dd, Td, Qad, Qid, Sxd, Spd, Ocd, Nod, Vg (10^63); beyond that, 1.23e66.

## v0.5.7 (2026-12-13)

- **Build:** Training is two cards, Strength (+10% damage per level) and Vitality (+10% max HP per level), with no cap. Level l costs 15 × 1.7^l gold. Every 10 levels a Breakthrough doubles the stat; that level costs 5 times a normal one. Cards show "now ×N", a bar to the next Breakthrough, and a Max button.
- **Build:** Talents (Hero › Talents): a point at player level 10, then one every 5 levels. Three branches (Fury, Aegis, Fortune) of 5 talents and a capstone pair each; tier 2 opens at 5 points in the branch, tier 3 at 10, the capstone (one of two) at 15. Capstones: Rampage or Deathblow, Juggernaut or Bastion, Daylight or Moonlight. A dot on the tab and the Hero ▲ show a free point; level-ups that bring a point say so.
- **Build:** Talent reset: the first is free, then 600 grunts' gold at your best stage, +50% for each further reset.
- **Design:** Haste, Precision and Ferocity left Training (Swift Strikes, Keen Eye and Brutality are talents now). Saves: their gold is refunded; Strength and Vitality keep the levels their gold buys on the new curve, and the rest is refunded.
- **Design:** Offline talents (Night Shift, Moonlight) raise the offline kill cap by the same factor as the speed, since most heroes farm at that cap.
- **Code:** New Talents power bucket (plan shares: base 0.57, training 0.15, gear 0.08, mastery 0.10, talents 0.10). Save v20.

## v0.5.6.1 (2026-12-13)

- **Tuning:** Every stage clear pays 2 Stardust ✦, first clears and farm repeats alike, on stages at most 10 below your best (lower stages pay none, so farming an easy old stage isn't the best source).
- **Tuning:** Time away pays Stardust: 2 ✦ per stage cleared offline (enemies defeated ÷ 30), within the 24 h cap; at most 36 ✦ an hour. The offline summary shows a Stardust tile next to Gold, and How to play mentions it.
- **Tuning:** Recalibrate's Stardust cost drops 15% per Upgrade level of the item (+5: 1.75 ✦ per iL instead of 7), so keeping upgraded gear current costs far less than upgrading a new item. Gold cost unchanged.

## v0.5.6 (2026-12-13)

- **Build:** Recalibrate (Forge tab): raise an item's level to your best stage's item level. The main stat grows like a drop of that level (rings' flat crit damage stays); the substat gains +0.5% per level gained, at most +25% over its rarity's top roll (a weapon's attack speed stays). Rolls, ★ lines, line tiers, Upgrade level, rarity and lock stay. Cost: 7 ✦ per level of gap plus 2 × gap × the item's salvage gold at the new level. Repeatable. The screen shows "iL 40 → 70", green ▲ tags on main stat and substat, and greyed "Calibrated" when the item is at your level.
- **Build:** The Forge tab opens on a hub of three boxes (Upgrade, Evolve, Recalibrate) on a starfield; the Upgrade | Evolve | Recalibrate bar stays inside, and tapping the tab again returns to the hub.
- **Design:** The Forge's +1..+5 step is now called Upgrade: "Upgrade +3 → +4", "Upgraded +5", also in Compare. "Forge" stays only as the tab's name.

## v0.5.5.2 (2026-12-13)

- **Fix:** Compare on phones: a line's ▲/▼ change stays on the line's row (it wrapped below and pushed rows down); the change keeps one width, so ★ and the tier tag line up and sit centred. Line text 14px (names 13px in Compare); long names trim with "…".
- **Fix:** Forge tab: everything under Forge | Evolve | Recalibrate scrolls as one list, so Evolve's bag can be reached on short phones.
- **Design:** Gear tab on phones: the doll, Equip best | Stats, the bag header and the bag scroll together. PC keeps the doll left and the bag scrolling on the right.

## v0.5.5.1 (2026-12-13)

- **Design:** Menus get layers: section headers sit on a fading band with a cyan tick; Training, Stats, the Mastery tree, the Forge's worn row and the gear doll each sit in one flat panel, with grey lines between rows instead of a box per row. Only things you can press keep an outline.
- **Design:** Secondary buttons (Equip best, Stats, Back) are filled cyan; sort and Auto-salvage are quiet text buttons. The Bag and Mastery headers sit on a light band; the menu sheet behind is darker.
- **Design:** Forge and Evolve show the main stat's gain as a green ▲ tag beside the item's stat (and "+1 line" on Evolve); the button shows only level and cost. Compare's Forge button keeps its gain line.

## v0.5.5 (2026-12-13)

- **Build:** Evolve: the Forge tab's Evolve segment raises the picked item one rarity (Common → Uncommon → Rare → Epic, capped at Epic). Cost: Common 1 Common + 15 ✦, Uncommon 2 Uncommons + 80 ✦, Rare 3 Rares + 400 ✦; fodder = bag items of the same slot and rarity, unlocked, used up.
- **Build:** An evolved item keeps its rolls, Forge level, item level and tier; main stat, substat and lines take the new rarity's values, and it gains one new line at its tier, rolled at most 0.70 (never ★). An evolved Epic is locked, like a dropped one, and never beats a dropped Epic.
- **Build:** The card shows "Rare → Epic"; a Fodder n/3 row auto-picks the lowest item levels, skipping ★ and forged items. Tap a fodder tile, then a bag item, to swap it (★ and forged allowed). Forged fodder takes 70% of its Forge Stardust off the price. Epics show "Epic · max".
- **Design:** Forge and Evolve buttons are solid, brighter purple while they can be pressed.

## v0.5.4 (2026-12-12)

- **Build:** The Forge: a new bottom-nav tab (anvil icon, replaces the first "Soon" slot) with Forge | Evolve | Recalibrate (the last two greyed out). Pick any worn or bag item; each Forge level (+1..+5) adds +4% to its main stat and never fails. Cost 20 / 40 / 80 / 160 / 320 Stardust (620 for +5).
- **Build:** Stardust ✦: salvaging pays Common 1, Uncommon 2, Rare 5, Epic 15, plus 70% (rounded down) of what was spent forging that item. Auto-salvage, full-bag and offline salvage pay it too. A ✦ counter sits in the top bar; Salvage buttons, salvage mode, its toast and the offline summary show ✦.
- **Build:** Forged items show "+N" after the name and on the tile (bottom right). Compare has the Forge button above Equip.
- **Design:** Compare's Power bar is now one small centred line: "Power 130K ▼ −23.8K", no box.
- **Code:** Save v19 adds Stardust (0); items without a Forge level count as +0.

## v0.5.3 (2026-12-12)

- **Build:** Bonus lines and tiers: every line keeps its roll (0–1) and tier; its value is worked out from the rarity range × roll × tier. Tier = the world the item dropped in (T1 Earth, T2 Mars …, max T10); line values grow linearly from ×1.00 (T1) to ×1.35 (T10). A roll of 0.9+ shows a gold ★.
- **Build:** Item cards: main stat big with the substat under it; lines read "+4.3% Crit ★ T2" (one decimal), tier tags in the world's colour (filled from T5). ★ on bag tiles; slot panel rows show "main · N lines ★". "Avg iL" under the hero on the gear tab.
- **Build:** Compare: two cards and one Power bar (big change, new total). The New card shows a green ▲ / red ▼ change on the main stat, substat and each line; lines the other item lacks are marked, lost lines crossed out. The stats table is gone.
- **Build:** DPS and Toughness are no longer shown anywhere (Power is the one number); Gear › Stats drops the DPS row, the Power note, the Utility group and the Lifesteal row.
- **Design:** Gold found, XP gained and item drop chance lines are removed (no more Utility lines).
- **Tuning:** Epic main stat ×2.3 → ×1.9; main stat and substat rolls ±10% → ±3%; Uncommon and Rare lines = their old middle ±5% (Rare damage 8.6–9.5%, crit damage 21–24%, max HP 7.1–7.9%); Epic lines and substats = Rare × 1.1.
- **Code:** Save v18: existing lines become T1 with the roll worked back, so they show the same values (old rolls may lie above the new ranges); gold, XP and drop lines become a random line from the slot's pool.

## v0.5.2 (2026-12-12)

- **Build:** Combat screen: the skills row (3 empty skill slots and the Auto-push button) and the previous / next stage arrows are removed; the arena takes the freed height. The Map is the only way to change stage.
- **Build:** Auto-push is a 44px toggle icon on the stage panel: cyan when on, dim when off, labelled "Auto-push: on / off". Saved as before.
- **Build:** Salvage selection: no outer red outline; a selected tile gets a 1px red edge, a dark red tint and a small ✓ inside its top-right corner. Nothing draws outside the tile.

## v0.5.1 (2026-12-12)

- **Build:** Gear tab redone: the DPS / HP / Crit strip is gone (Power stays in the header); the bag grid takes the rest of the screen and scrolls inside itself (4.5+ rows at 390×844). Tiles: 1px rarity edge fading to 25%, 7px cut corners, a radial rarity glow on a dark fill.
- **Build:** Slot panel: tapping a slot lists what you wear and every bag item for that slot, sorted by Power change (+N ▲ / −N ▼ / 0). Compare replaces the item card: Equipped and New side by side, Power old → new, and only the stat totals that change (DPS and toughness included); Equip, Lock and Salvage.
- **Build:** Sort & filter and Auto-salvage sheets (no dropdowns left). Sort: upgrades first, rarity, item level, slot; filter by slot and rarity (saved). Auto-salvage: a switch per rarity and an item level filter (any, 5+ or 10+ below the item you wear); upgrades are never auto-salvaged.
- **Build:** From 900px wide the gear tab is a 900px two-column dialog over the arena (doll left, bag right with 7 columns); the sheets become a centred 420px dialog.
- **Build:** Map: one tap on a planet in the Solar System zooms into it (0.4 s, centred on the planet); a locked planet shakes and says "Reach <planet> first". Double-tap is gone.
- **Build:** Settings › Copy run stats: version, best stage, weapon and mastery, Power and its buckets, gear, boss times, deaths, gold per minute and screen size as plain text.
- **Code:** Save v17: `autoSalvR`, `autoSalvL`, `bagSort`, `bagSlot`, `bagRar` and `runStats` (play time, play time at each chapter's first boss kill, deaths per chapter); the old Auto-salvage level migrates to the rarity switches.

## v0.5.0 (2026-12-12)

- **Build:** Six equipment slots: weapon, offhand, armour, helmet, boots and ring, all open from the start (`SLOTS` in config.js). A new game gets the starter greatsword and shield; the 4 new slots start empty. With a two-hander the shield stays in the offhand, dimmed as "2H held", and counts for nothing.
- **Design:** Item model: every item has a main stat and a substat. Main = slot base × item growth × rarity × 0.9–1.1 (the ring's crit damage is flat: base × rarity × roll); substat = `subR[rarity]` × 0.9–1.1; a weapon's substat is its type's attack speed. Mains: weapon Damage, offhand / armour / helmet / boots Max HP, ring Crit damage. Substats: Block, Armour, Crit chance, Regen, Crit chance.
- **Design:** New stat Armour: damage taken × (1 − armour), after block, capped at 60%. Toughness = HP ÷ ((1 − block)(1 − armour)). HP = (100 + every HP main; the offhand only with a one-hander) × bonuses. Crit chance adds the helmet and ring substats, crit damage the ring main, regen the boots substat.
- **Design:** Bonus lines come from each slot's pool (weapon: damage, attack speed, crit, crit damage; offhand: HP, armour, block, regen, utility; armour: HP, armour, regen; helmet: crit, crit damage, armour, utility; boots: attack speed, HP, armour, regen, utility; ring: damage, attack speed, crit, crit damage, utility). A Utility line rolls gold, XP or drops, at most one per item. New Armour line: Uncommon 2–4%, Rare 3–6%, Epic 5–8%. No duplicate lines; existing items keep theirs.
- **Design:** Two-handers no longer carry extra HP (`TWO_HAND_HP` is gone); they roll one extra bonus line instead.
- **Build:** Power = DPS × √toughness, shown in the Gear header. Every item card shows "Power if equipped" (green gain with ▲, red loss, or "(empty slot)"); ▲ on a tile means more than +0.5% Power (`UPGRADE_MIN`).
- **Build:** Gear tab rebuilt: Leo in the middle with Helmet, Armour, Boots on the left and Weapon, Offhand, Ring on the right; a DPS / HP / Crit / Block strip; Equip best (per slot the biggest Power gain, never another weapon type, no offhand with a two-hander) and Stats buttons; bag header with count, auto-salvage, sort (upgrades first) and Salvage; the buy-slots button is the last bag tile.
- **Build:** Stats moved from Hero to Gear › Stats: Power, then Offence, Defence (with Armour; Lifesteal "—" until bonus lines bring it) and Utility rows, each with a one-line note and tap-for-sources. Hero now holds Training only.
- **Build:** Item card: "Rare helmet" header with item level, Power if equipped, main and substat rows with their change, bonus lines, an empty scroll line, "vs equipped", Equip and Salvage +gold. With a two-hander a shield's card says "Your shield is unused with this weapon".
- **Tuning:** Drops: weapon 25 (half greatsword, half hammer), shield, armour, helmet, boots and ring 15 each, for every drop source. The total drop chance is unchanged. Power buckets: Base plan 55% → 62% (main stats and substats count here), Gear lines 15% → 8%.
- **Build:** Pixel-art icons for armour, helmet, boots and ring.
- **Fix:** The canvas draws at most at 2× density (was 3×): on a 3× phone a busy Mars fight takes 17.9 ms a frame instead of 29.6 ms.
- **Fix:** Map chapter sheet: cleared stages show a filled blue square.
- **Design:** Save v16: the shield slot becomes the offhand; items get slot, main and sub from their old values; two-handers lose their HP and gain one weapon-pool line; existing saves (not new games) get a Common item without lines at their best item level in each new slot, so nobody is weaker after the update. The old save is backed up first.
- **Code:** The balance bot and sweep fill all 6 slots (the bot with Equip best); build_compare reports Power at each chapter boss; the sweep recalibrates its checkpoints when the slot table changes; data_reference.py documents slots, drop weights, Armour and Power. The map art test compares sprite pixels instead of PNG bytes.

## v0.4.9991 (2026-12-12)

- **Build:** Solar System map. A MAP button at the top right of the arena (below the boss banner in boss fights) opens a full-screen map; the fight keeps running underneath. Planet view: the current world's surface with its 5 chapter spots (cleared, current, locked), the route between them and a card for the next world. Tapping a chapter opens its sheet: 10 stages (champion at 5, boss or world boss at 10) with Go on every stage up to your best + 1; Go moves you there. Solar System view: the sun, 8 orbits and worlds placed by `MAP` in config.js, with a card per world (chapters, places, status, how to unlock, View when it has a surface).
- **Build:** Zoom between the two views by pinch, mouse wheel or trackpad, the + / − buttons, double-tap, and the System / View buttons; a 250 ms scale and fade, none when Screen effects are off. The page itself never zooms.
- **Build:** Test mode (Settings › Testing, shown with `?test` in the address or 5 taps on the version line): every stage and world is open on the map and the arrows, an amber TEST badge shows, and progress is unchanged (clearing a stage only raises your best when it is the next new one).
- **Build:** New pixel art in `tools/sprites/pixplanets.py`: Earth and Mars surfaces (356 px, Mars with Phobos), the 8 small planets, card icons, the sun and a star field, in `assets/sprites/map/`. build.py only rewrites a PNG when its pixels change and takes `--out DIR`.
- **Design:** Save v15 (adds the test mode switch, off for existing saves; the old save is backed up first). A fall on a stage past your best steps back one only when it is the next new stage.
- **Build:** How to play has a Map topic.

## v0.4.999 (2026-12-12)

- **Tuning:** Salvage gold follows the kill-gold curve: `salvageGold = 5 × 1.10^iLvl × SALVAGE_RAR` (×1 / 1.3 / 1.7 / 2.3 by rarity, as before) instead of 5 × 1.08^iLvl. The same at item level 0, ×2.5 at item level 50, ×6.3 at 100. With every drop salvaged it is 18% of income at stage index 10, 14% at 50 and 13% at 100 (was 17% falling to 3%); later roles drop fewer items per gold, which the constant can't even out.
- **Tuning:** Sunder +15% → +35%. Guardbreaker every 5th attack ×3 → ×4. Executioner: bosses and elites under 35% → 50% HP take +80% → +150% (normal enemies still die under 25%); its text now says elites.
- **Build:** Save backup: before a save from an older format is migrated (on this device, or loaded from the cloud), the untouched save is kept under its own key with its format, build and date; only the latest is kept. Settings › "Restore previous save (version, date)" asks first, then loads it (it migrates again). Saves now record the game version that saved them.
- **Design:** Save v14 (adds the build stamp).
- **Code:** Pair targets add Hunter champion kill speed ≥ 1.25× its Horde partner's (`PAIR_TARGETS.champ`). Still failing after tuning, at the top of their ranges: Sunder's champion target at Earth 3, Earth 4 and Mars 2 (×0.80–0.83), Executioner (boss ×0.82, champion ×0.81), Guardbreaker's boss target (×0.81–0.82); Guardbreaker every 4th ×4 would pass but drops Blood Frenzy's progress ratio to ×0.68–0.70, so it stops at every 5th ×4.
- **Code:** The balance bot reports gold earned and spent per hour and salvage's share of income (hourly lines, `--json`, build_compare), and salvages a full bag for gold instead of dropping the items. New `tools/perf_check.py`: frame times of a busy Mars 2 fight at 390×844, dpr 3, CPU throttled ×4, with the cost of each part of a frame.

## v0.4.998 (2026-12-12)

- **Build:** Elites: ×6 HP (×10 from stage index 70), ×1.5 damage, ×1.4 size, ×0.9 speed, stuns last half as long. They fill the meter, pay gold and XP and roll drops ×6 (×10), and their drops roll rarity twice and keep the better. A ring aura in the world's accent colour and an "ELITE" tag; the meter flashes when one dies. Giant Slayer, Executioner and the 1.5 s kill rule treat them as bosses.
- **Build:** Elite pack event (from stage index 10): 1 elite (chapter 2), 1–2 (chapter 4), 2–3 (chapter 7+) of one role plus 2–3 escorts of that role, all at once from one edge. At least one per stage, by 60% of the meter at the latest; it waits for room like the other events but ignores the budget.
- **Build:** Champions: when stage 5's meter fills, spawning stops, a CHAMPION banner shows and a big brute (×12 HP, ×1.2 damage, ×1.6 attack speed, ×1.3 size) walks in from the far edge with a boss-style bar and a 20 s timer. A win clears the stage, drops exactly one item (rarity rolled twice) and pays 12 grunts' gold and XP. A timeout resets the meter and stage 5 starts over, with no fall-back; a death falls back as usual. Counts as a boss for the Hunter and kill-based picks.
- **Build:** Bleed ticks: once a second, one small dark-red number per bleeding enemy (all stacks summed). Follows the Screen effects switch.
- **Tuning:** Threat per stage 20 → 30.
- **Design:** No more red spawn markers or their wait: events arrive at once (the Column still one by one).
- **Code:** Build sweep: heroes per weapon at each checkpoint (calibrated from that weapon's own runs), a champion benchmark (champ × per pick), chapter time 8 × stage time + champion + boss, and a champion over 20 s counts as a wall. The bot and build_compare count champion attempts, wins, fails and elites per hour.

## v0.4.997 (2026-12-11)

- **Design:** Every weapon mastery milestone pairs a Horde pick (clearing packs, left) with a Hunter pick (bosses, right); the cards carry a Horde or Hunter tag. Both Shield picks stay defensive. Kill-based picks (Momentum, Bloodthirst, Blood Frenzy) also count every 1.5 s of hitting a boss as a kill.
- **Build:** New picks: Focus (+80% damage after 0.5 s on the same target) and Giant Slayer (+40% damage to bosses, +70% above half HP) for the Greatsword; Shockwave (every 4th hit also strikes enemies near the target for 75%) for the Hammer. Swiftness, Heavy Edge and Knockback are gone. Earthquake moved to Hammer level 5. Pick numbers live in one table (`PICK`).
- **Tuning:** Cleave 50% → 15%. Bleed 60% → 100% of the crit over 3 s, stacks 3 times. Blood Frenzy +2% / 30% cap → +4% / 50%. Guardbreaker every 6th ×2, 0.5 s stun → every 5th ×3, 0.3 s stun. Executioner kills under 25% (was 15%), and bosses under 35% take +80%. Earthquake 60% → 40%. Crusher every 5th ×3 → every 4th ×4. Shield Bash stuns 1.5 s and its target takes +20%. Thorns 50% → 40%. Bulwark 200% → 100%. Fortress every 20 s → every 10 s. Hammer damage ×1.4 → ×1.6. Brutes are no longer knockback-proof (knockback is gone); their stuns still last half as long.
- **Design:** Save v13: picks that no longer exist at their milestone are cleared, with a note to choose again at the highlighted milestones.
- **Code:** Build sweep: a boss benchmark (the boss alone, up to 60 s), normal-stage times, chapter time (9 × the stage time + the boss) and walled builds, checked per mastery pair against `PAIR_TARGETS`. Targets still failing in the full sweep: Hunter boss speed ≥ 1.25× for Hammer 5 Sunder (×1.12–1.16), Greatsword 25 Guardbreaker (×1.01–1.03) and Greatsword 30 Executioner (×1.15); Horde progress ≥ Hunter for Greatsword 25 Blood Frenzy (×0.82–0.95); Hunter chapter time ≤ 1.33× for Greatsword 5 Focus (Earth 4, Earth 5, Mars 3), Hammer 5 Sunder (Earth 2, Earth 4, Mars 2, Mars 3), Hammer 30 Crusher (Mars 2, Mars 3) and Greatsword 30 Executioner (×1.40); defensive pairs within 0.75–1.33 for Greatsword 20 at Earth 5 (×1.33, just over) and Shield 30 Bulwark / Fortress (×1.62). No ranges were widened.

## v0.4.996 (2026-12-11)

- **Fix:** The arena could turn black with smeared trails on phones after switching apps: Android throws away the arena's cached picture in the background. Every frame now starts by clearing the arena with the place's ground colour, and the arena, the sprites' hit-flash copies and the damage numbers are drawn again when their canvas is lost or the game comes back to the screen.
- **Code:** Tests that reload the game now load it from a test web address: a page opened from disk could come back from a reload with empty storage, which made the Screen effects test fail about 1 run in 3. A check keeps every reload on that address.

## v0.4.995 (2026-12-11)

- **Design:** Stages fill a threat meter instead of counting kills: each enemy adds its HP compared with a grunt (`STAGE_THREAT`). The bar shows a percentage.
- **Build:** A spawn director keeps the arena busy: small groups keep coming whenever there is room (`DIRECTOR`), and an event comes every 15-20 s. Boss stages spawn exactly as before.
- **Build:** New event: the Column, a warned single file from one edge, at least once in every stage that has it unlocked. Chapters take turns favouring Column, Ring and Burst. The pincer is gone.
- **Code:** Offline progress counts threat (rewards unchanged); the bot and the build comparison report deaths per hour.

## v0.4.994 (2026-12-11)

- **Code:** Build sweep: many gear, mastery and training builds tested from checkpoints that follow the game's progression; par measured against the target boss fight; build gap target 5 stages; two test fixes. No gameplay change.

## v0.4.993 (2026-12-11)

- **Code:** Balance tooling: power buckets, par curve, stat caps, bucket report and build comparison in the balance bot. No gameplay change.

## v0.4.992 (2026-12-11)

- **Build:** Eight worlds of five chapters, every chapter a place (`WORLDS`). Earth and Mars have all ten scenes; chapters 11-40 show their real names over recoloured Earth and Mars until their art is drawn.
- **Build:** Arenas are built from reusable layers (js/arena.js) and one `ARENA_SCENES` entry per place. City at dusk and Red dunes are pixel for pixel as before.
- **Build:** A banner names each chapter when it is first reached, with NEW WORLD on the first of a world. The boss of every fifth chapter is announced as World boss (no stat change).
- **Design:** Players see "Mars 2-4" instead of "7-4". The stage bar is two lines: place and stage number, then the kill bar.
- **Design:** Earth's aliens and boss stay on Earth (chapters 1-5), Mars's on Mars (6-10). Glow colours start at chapter 11, void colours and night at 26.
- **Fix:** The game's address in the README and What's new has the right capitals.
- **Code:** A test that gets no answer now fails after 90 s instead of hanging the run.
- **Code:** Enemy stats, rewards and saves still use the plain chapter number: at the same seeds, the bot and offline progress match v0.4.991 exactly.

## v0.4.991 (2026-12-11)

- **Build:** The game is now called Space IDLE. The save key and save codes keep their old prefixes, so no progress is lost.
- **Build:** Installable app for GitHub Pages: manifest, icons, notch and home-bar spacing, and an Install button in Settings (instructions on iPhone).
- **Build:** Plays offline (service worker). A new version shows "Update ready · Tap to reload" over the arena; nothing reloads until it's tapped.
- **Build:** On GitHub Pages a one-time notice says progress is saved on this device, and the browser is asked not to clear it. The claude.ai link is unchanged.
- **Design:** Leo holds his greatsword in both hands, in a low guard; new greatsword icon.
- **Code:** The version lives in `VERSION` (config.js). Tests serve the game from a sub-folder, cut the network, and update it.

## v0.4.99 (2026-12-09)

- **Build:** Game feel, with every number in `GAME_FEEL` (config.js). Freeze frames on crits, kills, heavy hits (over 5% of max HP) and boss kills; the fight then runs up to 10% faster until the lost time is made up. Screen shake in whole art pixels. Damage numbers pop, hop and no longer overlap. Impact sparks, a crit star, pixel shards and a ring on kills. Leo lunges into hits and flinches back.
- **Build:** The arena's edges flash red on a heavy hit and pulse below 30% HP.
- **Build:** A boss you haven't beaten gets a 1.2 s entrance: its name slides in and it drops from above, with a new landing sound. The fight and its timer wait; a tap skips it.
- **Build:** Screen effects switch in Settings (on by default, save v12). Off, or with reduced motion: no freezes, shake, flashes, boss drop or number pop, and a third of the particles.
- **Design:** A boss kill is now seen in its own arena: the next stage starts after the 0.5 s freeze. The clear counts straight away.
- **Fix:** Damage numbers under 10 no longer show ".0".
- **Code:** The fonts ship with the game (`assets/fonts/`), so nothing loads from Google anymore. Damage numbers are drawn once each instead of every frame. Effects use their own random numbers: at the same seeds, the bot and offline progress match v0.4.98 exactly. Tests run offline.

## v0.4.98 (2026-12-09)

- **Fix:** Enemies, bosses and Leo stay on the ground: nothing appears, walks or gets knocked above the horizon anymore. The fight area is 15% shorter, and Leo starts each stage in the middle of it. Pacing is unchanged (boss bot, 16 × 3h before and after).

## v0.4.97 (2026-12-09)

- **Build:** Holo UI (Reskin 1b): dark see-through panels with thin cyan edges and two cut corners replace the chunky glass; HP, XP, stage and boss bars are square; the stage bar is 10 segments. Rajdhani for titles, values and buttons, Barlow Condensed for text, labels and live numbers. Body text is 14px and nothing is under 12px.
- **Build:** Reward moments (Rare and Epic item cards, the offline summary, found toasts) get a glowing edge in the rarity colour and one scan sweep on opening, instead of the carved gold frame.
- **Build:** Thin line icons for tabs, settings, arrows, close and locks. Item and mutation icons are unchanged.
- **Design:** Glow only on affordable gold buttons, reward edges and boss UI. Item tiles have a 2px rarity edge and a faint rarity tint. Upgrade badges use dark text on green; salvage and reset buttons are a deeper red with white text. Damage numbers are larger and use the new colours.
- **Fix:** The Mars ground and rocks are darker, so the Dune Skitter and Crag Crab stand out.
- **Code:** One selector list in style.css gives every panel its edge and fill; only those background layers are cut, so badges, focus rings and glows are not. New tests for the holo rules and Mars contrast.

## v0.4.96 (2026-12-09)

- **Build:** Pixel-art sprites (Reskin 2): Leo with his greatsword or hammer and shield (idle, walk, attack, flinch), eight aliens by role and odd/even chapter, and two bosses, in three palettes (normal, glow from chapter 5, void from chapter 8). Enemies bob, lean, squash and flash when hit, turn towards the hero and fade out when they die. A sprite that fails to load falls back to a circle.
- **Build:** Procedural pixel arenas: Earth on odd chapters, Mars on even ones, with a small colour shift from chapter 3 and night in the void chapters.
- **Build:** Pixel item icons: 32px in tiles, 64px on the item card.
- **Build:** Boss banner shows the boss's name (The Overseer, Olympus Wyrm); bosses get a purple aura instead of the drawn crown.
- **Design:** Leo is always drawn on top of the crowd; his attack animation beats his flinch, which plays at most twice a second. The wind-up frame shows just before the hit, so combat timing is unchanged. His damage numbers start above his head. Bleeding enemies drip red pixels instead of changing colour.
- **Code:** New files: js/spriteload.js (loading, choosing and placing sprites) and js/arena.js (backgrounds). Sprite, palette and arena tables are in config.js. The arena is drawn at up to 3x screen density (was 2x). New tests for sprites, icons and arenas.

## v0.4.95 (2026-12-09)

- **Build:** New look around the arena (Reskin 1): deep space background with a static starfield, glass pills for the top strip, stage row, combat strip and chips, solid navy sheets and cards, Lilita One for titles, values, gold, tabs and buy buttons, Nunito for text.
- **Build:** Every icon is now filled and chunky with a dark outline: tabs, cog, crown, heart, locks, Settings and How to play rows, item tiles and all 24 mutation icons (Whirlwind, Earthquake, Executioner and Thorns got new shapes with the same meaning). Skill slots show a lock instead of the word Skill.
- **Build:** Carved gold frame with corner studs, only at reward moments: Rare and Epic item cards, the offline summary, and a thin version on "found!" toasts.
- **Build:** Item tiles: rarity border and inner glow instead of the bottom strip; equipped items get an accent E tag; salvage selection is a red outline.
- **Design:** New colour roles: cyan accent for XP, the active tab, selection and switches; blue stage bar; purple boss banner with glow; gold only for buy, confirm and gold. New rarity colours and damage-number colours (white hits, yellow crits, red damage taken, green heals). White text on green or red gets a dark stroke for contrast.
- **Code:** Every colour is a CSS variable in :root (tests check that none sits outside it); damage-number colours are FX_COL in config.js. Tests now read colours from the tokens. New tests for fonts, tokens, filled tab icons, reward frames, and the one-screen layout with Google Fonts blocked.

## v0.4.94 (2026-12-08)

- **Tuning:** Smaller jump between chapters: enemy HP ×1.4 per chapter (was ×1.5), enemy hit ×1.35 (was ×1.42). Applies to every enemy and boss, so it grows from chapter 2 on. Boss bot (3 × 8h): the chapter 7 boss falls on the first try (was 7–23 tries), bosses 1–6 within 3 tries, and the bot is about one chapter further at 3h. The chapter 8 boss is still a wall.

## v0.4.93 (2026-12-08)

- **Code:** New tools/data_reference.py writes docs/DATA.md, the Game Data Reference, from the live config.js (stages and enemies, roles, spawn patterns, bosses, items, rarities and extra stats, weapons, hero, training, mutations, bag, drops, offline, glossary). A test fails while it is out of date. It replaces the Claude Docs copy.
- **Code:** tools/boss_bot.py also reports, each full hour, the stage, level and DPS, gold income per minute and the next training costs.
- **Design:** What's new only gets an entry when a patch changes something for players; the top entry may be older than the build.

## v0.4.92 (2026-12-08)

- **Build:** Sound. Short, cartoony synth sounds for hits, crits, boss hits, kills, getting hurt, blocks, boss defeated, falling, stage clear, level up, loot landing (by rarity), salvage gold, buying, choosing a mutation, and button taps. Loud only for level up, boss defeated and Epic loot.
- **Build:** ⚙ Settings has a Volume slider (0-100%, starts at 60%) under the Sound switch, with a preview sound while you drag; greyed out while Sound is off.
- **Build:** Enemies flash white for a moment when hit; crits flash longer and fully white.
- **Design:** Each sound has a rate limit (hit 60ms, crit and kill 80ms, block 150ms, hurt 250ms) and a random ±6% pitch; kills get quieter when many land close together. Nothing plays while the page is hidden or while offline progress is counted.
- **Code:** New js/audio.js with play(name), the only way to make sound. SOUNDS in config.js holds a synth recipe per sound; an entry can later be an audio file path. Audio starts on the first tap and stays silent without Web Audio. Save format v11 (volume); older saves get Sound on at 60%.

## v0.4.91 (2026-12-08)

- **Build:** Mastery tab is an icon tree: path chips with mastery levels (dot when a pick waits), a compact header with "Next at N", and one row per milestone with its two mutations as icon nodes. Edge colours show chosen (green), available (yellow), not chosen (faded) and locked (dim dashed). Tap a node to read it in the card below; available picks have a Choose button, with Reset picks (free) beside it. A waiting pick is preselected.
- **Build:** Every mutation has its own line icon, stored with the mutation in config.js.
- **Build:** How to play rewritten as six short topics with icons (Fighting, Gear, Training, Mastery, While you are away, Saving), one open at a time, with a ‹ Settings button back.
- **Build:** Settings redesigned: icon rows for How to play, What's new, a Sound switch (saved; no sound yet) and Auto-salvage; a save card with the cloud status, how long ago it saved, Save now and the save codes; version and an outlined Reset save at the bottom; ✕ to close.
- **Build:** The offline summary shows the time away, the farmed stage, tiles for Gold, Levels, Enemies defeated and Mastery gained, items found as rarity chips with auto-salvaged ones and their gold, and a big Collect button.
- **Fix:** How to play no longer mentions the old new-item ring.
- **Code:** Save format v10 (sound setting). Versions now count v0.4.91, v0.4.92 …

## v0.4.9.9 (2026-12-08)

- **Build:** Hero › Stats redesigned: Offense (a gold Damage per second card, then Damage per hit, Attacks per second, Crit chance, Crit damage, Targeting), Defense (Max HP, Block, Regen) and Bonuses (Gold, XP, Drops as separate tiles). Each tile shows one total; the "base · gear" lines are gone.
- **Build:** Tap a stat tile to open its breakdown (Without gear, From gear in green), which adds up to the total; one open at a time, tap again to close.
- **Build:** Hero › Training: each training is a card with a level badge and "+X% per level · now +Y%"; the buy button is solid gold with ▲ when affordable, dark grey when not, and an outlined Max pill when maxed.
- **Design:** Damage per second on the Stats tab now includes crits, matching the DPS on item cards.
- **Design:** "Best stage cleared" and "Offline farming" rows removed from Stats (offline rules are in How to play).

## v0.4.9.8 (2026-12-08)

- **Build:** When the game runs in Claude without cloud save (signed out, or View access), a one-time notice warns that progress is only saved in this browser and how to keep it. ⚙ Settings shows a ⚠ Device only tag next to the save status whenever cloud save is off. The notice returns only if cloud save works again and is later lost.
- **Build:** ⚙ Settings › Back up your save: Copy code puts the whole save on the clipboard as a compressed text code (or shows it to copy by hand when the clipboard is blocked); Load code takes a pasted code, shows its best stage and level, and replaces progress only after a confirm.
- **Design:** Save codes are checked before use, and older codes migrate like old saves. Loading a code gives no offline reward for the time since it was made.

## v0.4.9.7 (2026-12-08)

- **Build:** Calmer rarity palette (Common #7d786e, Uncommon #5e9a6b, Rare #5f8ec4, Epic #8f6fc4) with lighter versions for item names; used on tiles, the item card, found messages, loot orbs and the hero's gear trim.
- **Build:** Item tiles: neutral dark background, thin rarity border, a rarity strip along the bottom, rarity-coloured icon; grey item level and padlock, green ▲ bottom-left.
- **Build:** A gold NEW tag on the tile's corner replaces the new-item ring; it goes once the item's card has been opened.
- **Build:** The item card closes with a round ✕ in its top-right corner (the Close link is gone); tapping outside the card closes it too.
- **Build:** The "?" button is gone; How to play is the first row in ⚙ Settings. The settings button has a proper cog icon.
- **Tuning:** Gold "+X g" from auto-salvaged drops uses the UI gold instead of the bright crit yellow.

## v0.4.9.6 (2026-12-08)

- **Design:** Rare and Epic orbs again wait 0.5s at the drop spot before flying to the hero, and Epics flash the arena again: the v0.4.9.4 effect minus the beam.

## v0.4.9.5 (2026-12-08)

- **Design:** Loot beams and the Epic arena flash are removed for now: drops are only the flying orbs (burst or "+X g" on landing).
- **Build:** "Rare/Epic … found!" messages now appear at the top of the arena, under the boss banner on boss stages, or under the combat strip (HP) when a menu covers the arena. Other messages stay at the bottom.

## v0.4.9.4 (2026-12-08)

- **Tuning:** Loot beams: the pillar is now an upside-down cone (narrow at the drop spot, widening and fading upward), about half as bright, and the same height for Rare and Epic.

## v0.4.9.3 (2026-12-08)

- **Build:** Loot beams: a dropped item flies from where the enemy died to the hero as a glowing orb in its rarity colour, ending in a burst. Rare drops show a light pillar first; Epics a taller pillar and a short arena flash. Auto-salvaged drops fly grey and turn into "+X g". A boss's second drop starts a moment later beside the first. At most 8 in flight; offline drops show nothing. With reduced motion, only a ring on the hero.

## v0.4.9.2 (2026-12-08)

- **Build:** Bag expansion: a gold "+5 slots" button under the bag buys one more grid row with gold, up to 10 rows (80 slots). The next row costs 2,000 × 4^(rows bought): 2K, 8K, 32K … Hidden once maxed ("max").
- **Build:** The bag count turns red when the bag is full, since new non-Epic drops are then salvaged.
- **Build:** The Gear tab shows a gold ▲ when a bag row is affordable and no upgrade is waiting (upgrades still show as the green count).
- **Code:** Save format v9 (bag rows bought); older saves start at 0 extra rows. INV_CAP replaced by invCap().

## v0.4.9.1 (2026-12-08)

- **Build:** What's new: a "What's new" button in ⚙ Settings lists every patch from v0.4.0 on, newest first, in a few short lines each. A gold dot on ⚙ shows when there are notes you haven't read.
- **Code:** Save format v8 (last patch notes read); older saves count the current notes as read.

## v0.4.9 (2026-12-08)

- **Build:** Gear as a grid. The Gear menu shows your equipped weapon and shield as tiles (the shield shows "unused" with a two-hander), what your gear adds (damage, HP, extra stats), filter chips (All, Swords, Hammers, Shields), a ⇅ sort button, and the bag as a 5-column grid of item tiles: rarity frame, item level, a green ▲ for upgrades, a padlock for locked items.
- **Build:** Item card: tap any item (equipped ones too) to see its stats, extra stats and how it compares with what you wear (DPS and toughness), with Equip, Lock and Salvage. It tells you when a weapon would make your shield unused. Equipped items show Lock only.
- **Build:** Salvage mode: tap Salvage under the bag, then tap items or use the quick chips (Commons, Uncommons, Rares, Not upgrades, Clear) to select them. The red button shows the count and gold and salvages right away. Locked items can't be selected; upgrades only by hand. Replaces the old Salvage… pop-up.
- **Build:** New items get a light ring until you open their card (saved, so it covers items found offline too).
- **Build:** Hero › Stats shows under each stat gear affects how much is your base and how much comes from gear.
- **Build:** The Gear tab badge now counts upgrades in your bag (green), not every new item. Auto-salvage moved to ⚙ Settings.
- **Fix:** Swapping gear no longer heals you: your current HP stays the same, capped at the new max HP.
- **Code:** Save format v7 (new-item flag); older saves load with every item counted as seen.

## v0.4.8 (2026-12-08)

- **Build:** Menus over the arena (phones). Hero, Mastery and Gear open as a sheet that slides up over the arena while the fight keeps running underneath. Close it with the same tab, the ✕, a tap on the combat strip, or a swipe down (from the header, or from a list that is scrolled to the top). Wide screens keep the menu as the right-hand panel.
- **Build:** Combat strip above the open sheet: stage, a mini HP bar with numbers, and stage progress, or on boss stages the boss HP (purple) and the timer. The HP bar pulses under 30%, and the strip flashes red when you fall, the boss outlasts the timer, or the stage changes.
- **Build:** Toasts now appear just above the bottom nav, so they no longer cover your level and gold.

## v0.4.7 (2026-12-08)

- **Build:** Full-screen arena HUD. Phones: top strip (level, XP, gold, ?, ⚙), stage row, the arena fills all spare height, then a red HP bar with ♥, an action row (◀, 3 empty Skill slots for later, Auto-push, ▶) and a bottom icon nav (Hero, Mastery, Gear, 2 locked "Soon" slots). Tap a tab to open its panel above the nav, tap it again to close it. Wide screens: arena left, panel right.
- **Build:** Arena zoom: the arena is now a portrait 240×380 field scaled to fit, so everything is about 1.5× bigger on screen. Sizes, ranges and speeds are unchanged; the ring wave sits closer to the hero (radius 95, was 140) to fit. The small HP bar over the hero is gone (the big bar shows it).
- **Build:** Boss banner at the top of the arena: crown, "Warlord of Chapter N", boss HP, a purple HP bar and the timer as a gold pill (red and pulsing under 10s). The stage row shows "Stage X-10 · Boss" and loot left.
- **Build:** Damage numbers: at most 6 on screen, gone after 0.6s; normal hits small grey-white, crits bigger gold, damage to you red.
- **Design:** One colour, one meaning: red = you / danger, purple = bosses, gold = buy / confirm, green = upgrades, blue = stage progress; rarity colours only on items. Body text 13px.

## v0.4.6 (2026-12-07)

- **Build:** Hero tab opens on Training (Training / Stats). A gold ▲ on the Hero tab and the Training chip shows when a training upgrade you haven't seen becomes affordable, and affordable buy buttons get a gold border (red = something to pick, gold = something to buy).
- **Build:** Item lock: every bag item has a 🔒/🔓 button; locked items can't be salvaged and keep their lock when equipped. Epics drop locked, and an Epic always goes into the bag, even when it's full. Existing Epics were locked on load; nothing else in your save changed.
- **Build:** "Salvage commons" is now "Salvage…": it shows exactly how many items and how much gold, and keeps locked items and upgrades.

## v0.4.5 (2026-12-07)

- **Fix:** Nothing scrolls sideways on phones any more. The Gear tab's filter, sort and auto-salvage controls now sit in two rows at the top of the bag list instead of one row that scrolled sideways. The Shield mastery view no longer sticks out a few pixels to the side.

## v0.4.4 (2026-12-07)

- **Build:** One-screen layout: the game always stays in view and the page never scrolls; only lists scroll inside the panel. On phones the arena is as large as fits above a panel of at least a third of the screen. On wide screens the game sits on the left and the tabs and panel on the right. Panels have sub-tabs (Hero: Stats / Training; Mastery: one path at a time, red dot where a mutation is waiting). Gear shows your equipped items in two lines, then filter, sort and auto-salvage in one row above the bag. A new ⚙ button holds the version, save status, Save now and Reset save (the footer is gone).

## v0.4.3 (2026-12-07)

- **Tuning:** Boss fights last longer and the timer matters: boss HP ×38 of a normal enemy (was ×14), boss hit ×1 (was ×3), boss attacks every 2s (was 1.2s). Enemy damage grows slower (×1.08 per stage, ×1.42 per chapter; was ×1.09 and ×1.5), enemy HP grows a little faster (×1.11 per stage, was ×1.10). Hero max HP +5% per player level (was +3%).
- **Build:** Boss stages have at most 3 other enemies next to the boss. Waves overlap: the next one comes quickly once 2 or fewer enemies are left, so the arena no longer empties between waves. Boss numbers now live in one table in the game's settings.

## v0.4.2 (2026-12-07)

- **Build:** Spawn patterns. Besides the usual pack, waves can now be a pincer (two packs from opposite edges, from 1-5), a ring of 6–8 grunts or rushers around the hero (from 2-1) or a burst of 10–14 swarmers from a corner (from 3-1; rushers until swarmers unlock). Rings and bursts are announced by faint red ground markers 0.6s before they appear. Boss stages keep normal packs.
- **Tuning:** Bigger waves are followed by a longer pause (pincer and burst 2×, ring 2.5×), so enemies and stage progress per minute stay within 8% of before.

## v0.4.1 (2026-12-07)

- **Build:** Enemy roles. Besides the normal enemy (grunt) there are now rushers (fast, fragile, hit often; from chapter 2), brutes (slow, tough, hit hard, count 2 toward stage progress, immune to Knockback and stunned for half as long; from chapter 3) and swarmers (packs of 5–8 tiny ones, count 0.5 each; from chapter 4). Each pack is one type. Each type has its own look: orange rushers with speed streaks, big dark brutes, small green swarmers.
- **Tuning:** Averaged over packs, enemy HP and gold/XP per point of stage progress stay within 8% of before. Bosses and offline progress are unchanged.

## v0.4.0 (2026-12-07)

- **Design:** Offline progress now counts up to 24 hours away (was 8). Efficiency (65%) and the kill-rate cap are unchanged.
- **Build:** Boss timer: every boss fight lasts at most 60s of game time. If the boss survives, it counts as a fall: a boss you've never beaten sends you back one stage into Farming, a boss you've beaten restarts.
- **Build:** On boss stages, a big red boss HP bar sits across the top of the arena with the time left under it (red and pulsing under 10s). The blue stage bar is hidden on boss stages.

## v0.3.9.1 (2026-12-07)

- **Code:** No gameplay change. The game is split into separate files (page, styles, and 10 scripts: config, save, state, combat, progression, render, ui, help, input, main) and lives on GitHub, tagged v0.3.9 and v0.3.9.1. Browser tests added (`tests/run_tests.py`). Saves are unaffected.

## v0.3.9 (2026-12-06)

- **Fix:** Cloud save bug: opening the game on a new device created a fresh save that counted as newer and overwrote the cloud. Now a device that has never cleared a stage always loads the cloud save, and when this device and the cloud disagree (one is newer, the other has more progress), the game asks which save to keep.

## v0.3.8 (2026-12-06)

- **Build:** Extra-stat values now depend on rarity, with overlapping ranges (e.g. crit chance: Uncommon +1–3%, Rare +1–5%, Epic +4–9%). Existing items keep their extra stats with values re-rolled in their rarity's range. HP display is now a big animated bar with the numbers inside it.

## v0.3.7 (2026-12-06)

- **Build:** Greatsword mastery now has 6 milestones (5, 10, 15, 20, 25, 30), matching Hammer + Shield's 6 picks. New mutations: 10 – Momentum (kill: +3% attack speed for 4s, stacks 5) or Heavy Edge (+25% damage to enemies above 50% HP); 20 – Iron Will (−20% damage taken with 3+ enemies in reach) or Second Wind (below 30% HP, heal 20%; every 30s); 25 – Blood Frenzy (kill: +2% damage until stage ends, max +30%) or Guardbreaker (every 6th attack: double damage, 0.5s stun).

## v0.3.6 (2026-12-06)

- **Build:** Stages now take 20 kills (was 10). New extra stat: item drop chance (+10–20%, weapons and shields). Weapon swings leave a short trail. "?" button next to your gold opens a short in-game guide (stages, gear, training, mastery, offline, saving).

## v0.3.5 (2026-12-06)

- **Build:** Every stage now starts at full HP. Dying only sends you back a stage (and into farming mode) on a stage you've never cleared; on a cleared stage it just restarts. Footer now says "Saved on this device only" when the cloud refuses a save (e.g. Viewer access) and stops retrying. Game Data Reference: added a Key terms glossary.

## v0.3.4 (2026-12-06)

- **Build:** Rarity rework: Uncommon, Rare and Epic items get 1, 2 or 3 random extra stats (damage, attack speed, crit chance, crit damage, max HP, block, HP regen, gold found, XP gained) on top of the rarity multiplier. Existing items rolled theirs on load. Gear tab now compares items by their real effect on the hero (DPS and toughness, which counts HP and block), so Greatsword vs Hammer + shield compares fairly. HP bars: animated bar over the hero in the arena, and the HUD bar now glides and shows a pale trail of damage just taken.

## v0.3.3 (2026-12-06)

- **Build:** Enemies now arrive in packs of 2–4 from one spot (a pack every ~3.5s, sooner when the arena is empty), so cleave and other area effects hit more often; Cleave reach 40 → 50px. Dying now sends you back one stage and switches to farming mode (was: back to stage 1 of the chapter). Crit chance and crit damage shown as separate rows. Animated hero HP bar: smooth drop, a pale trail showing damage just taken, and a pulse below 30% HP.

## v0.3.2 (2026-12-06)

- **Build:** Boss loot limit: first kill always full loot, then 5 full-loot repeats per boss per day (resets at local midnight); after that 6% drop chance at normal rarity. Stage title shows loot left. New training: Haste (+5% attack speed, max 10), Precision (+1% crit chance, max 25), Ferocity (+10% crit damage). Greatsword is now two-handed: no shield, block or Shield mastery while equipped; damage multiplier 0.85 → 1.25 and carries 60% of a same-level shield's HP. Bag: filter by type, sort (upgrades first, newest, rarity, item level), ▲ Upgrade markers, auto-salvage setting for new drops.

## v0.3.1 (2026-12-06)

- **Tuning:** Pacing rebalance. Enemies: HP 1.10 per stage (was 1.15), damage 1.09 (was 1.14), both ×1.5 per new chapter. Gear: 1.08 per item level (was 1.15). Gold and XP per kill: 1.10 per stage. Player level: 30 × 1.25^(level−1) XP (was 20 × 1.18). Drops 3% (was 8%). Spawns every 1.3s (was 0.9s). Training cost 15 × 1.6^level (was 10 × 1.5). Old saves: items recalculated on the new curve.

## v0.3 (2026-12-06)

- **Build:** Targeting fix: the hero locks onto a target until it dies instead of re-picking every 0.5s, prefers enemies already in reach, and weighs distance more, so he no longer runs back and forth in swarms. Greatsword still favours grouped enemies; Hammer the toughest (bosses first).

## v0.2 (2026-12-06)

- **Build:** Save now button (bottom of the page): saves on the device and uploads to the cloud immediately, with a confirmation. Autosave unchanged: device every 10s, cloud every 30s, both on close or leaving the game.

## v0.1 (2026-12-06)

- **Build:** Cloud save: progress is stored on your Claude account and synced across devices (Claude app and browser). The newest save wins; it checks the cloud on open and when you return to the game. The local save remains as a backup.

## v0 (2026-12-06)

- **Build:** First playable prototype published: Warrior with Greatsword, Shield and Blunt mastery and all 18 mutations; chapters of 10 stages with a boss; gear drops in 4 rarities; Strength and Vitality training; offline farming (best stage, 65%, 8h cap); autosave.
- **Design:** Punish (Blunt, mastery 15) now stuns on every 4th hit itself, since its pair Concussion was the only other stun source.
- **Tuning:** Stage length cut from 15 to 10 kills. Starting weapon damage raised (base 6 → 10), enemy damage lowered (2 → 1.6), HP regen raised to 2%/s.
- **Tuning:** Halved offline gains (kill rate capped at 0.15/s) after the first test reached player level 24 in 3h. Silenced level-up pop-ups during offline catch-up; at most 3 on screen.
