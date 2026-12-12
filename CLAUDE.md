# CLAUDE.md

Rules for working on this repo. Read README.md for the file layout.

## The game

**Space IDLE** (written exactly like that) is a tap-free idle RPG. The hero fights on his own in a box arena; the player never taps to attack. Design goals, in priority order:
1. Every build is viable: no single "correct" weapon, mutation or stat path.
2. Progression differs per player (mastery grows from how you fight, mutation picks, gear rolls).
3. Active play and offline play are both worth it.

Current state: Warrior-only prototype. Classes, dungeons and prestige come later (see the roadmap, kept outside this repo).

## Tech rules

- Plain JavaScript, HTML and CSS. No framework, no bundler, no npm dependencies, no build step. Ask before adding any.
- Classic `<script>` files sharing one global scope, loaded in the order listed in `index.html`. A new file goes into that list in the right place. No ES modules (they would break opening `index.html` directly).
- Each JS file starts with a one-line comment saying what it holds, then `'use strict';`.
- Mobile first: one portrait column, max 480px wide, touch targets at least 44px tall. The page never scrolls (one screen, 100dvh); only lists inside the panel do, and only vertically. Nothing ever scrolls sideways.
- Content is data first: new mutations, extra stats, enemy types and similar go into `js/config.js` as entries, not as new engine code, wherever possible. All tuning numbers live in `config.js`.
- The game is served from a sub-path (kaynapse.github.io/SpaceIDLE): every path is relative. A new game file also goes into the `PRECACHE` list in `sw.js`. `js/config.js` must not touch the page while loading, because `sw.js` imports it.
- All storage goes through `js/save.js`. Nothing else touches `localStorage` or the cloud.
- Changing the save format needs a migration in `withDefaults()` in `js/state.js`, and a bump of `v` in `newState()`. Existing players must never lose progress.
- Offline progress is computed from timestamps, never from a running timer.
- Cloud save uses the `claude` runtime object, which exists only when the game runs as a published Claude artifact. The code must keep working without it (device-only save).
- Avoid bloat: no speculative abstractions, no code for features that aren't in the current patch.

## Versions and commits

- Fixes, tuning and small additions bump the last digit (v0.4.0 → v0.4.1). A new major system bumps the middle digit (v0.4.x → v0.5). v1.0 is the first release-ready build.
- A digit never rolls over on its own: after .9 the last number keeps counting without an extra dot (v0.4.9.9 → v0.4.91 → v0.4.92 …) until Martin decides on the next increment (e.g. v0.5.0). No new dot levels.
- Small patches. One patch = one commit = one tag (`git tag v0.4.0`). Don't bundle unrelated changes.
- Commit message: first line `vX.Y.Z: short summary`, then a few lines in plain words on what changed for the player.
- Update `VERSION` in `js/config.js` (Settings and the service worker read it; without a bump, players are never offered the update) and the version in README.md ("Current build") in the same commit.
- Add the patch to the top of `CHANGELOG.md` in the same commit, in its format. Only changes in this patch; never planned work.
- Add the patch to the top of `PATCH_NOTES` in `js/config.js` in the same commit (the in-game What's new): version, then 1-6 short lines in plain player words, one change per line. Leave out code-only changes; a patch with nothing for players adds no entry. The tests check that the top entry is not newer than the version in the settings modal.
- Push commits and tags: `git push && git push --tags`.

## Git

- Work on main. Before starting a patch: `git pull`.
- One commit per patch, message `vX.Y.Z: <patch name>`, then `git tag vX.Y.Z`, then `git push && git push --tags`.
- Never force-push main and never rewrite history that's already pushed.
- Don't commit secrets or local files (.env, credentials, .claude/settings.local.json).
- If a push is rejected because main moved: `git pull --rebase`, run the tests again, then push.
- After pushing, give Martin a short report: version, what changed, test results, the time each step took.

## Before committing

- Run `python tests/run_tests.py` (about 25 seconds; tests run side by side, slowest first; `--times` lists the slowest). All tests must pass. It checks: the game boots and fights, the tabs, menu sheet and help (from Settings) render, old saves migrate, offline progress and its cap, boss timer and banner, enemy roles, the threat meter and the spawn director, elites, Elite packs, champions and bleed ticks, the one-screen layout at phone and desktop sizes, the gear tab (slot panel, Compare, Sort & filter and Auto-salvage sheets, no `<select>`, the PC layout), the tile style, salvage mode, Hero › Stats tiles and their breakdowns, Training cards, the Mastery tree, Settings rows and How to play topics, run stats (copy and save fields), the offline summary, sound (play() rules, the SOUNDS table, no Web Audio), the volume setting, hit flashes, NEW tags, bag expansion, loot orbs and top toasts, What's new, the Forge (tab, costs, Stardust, refund, v18 save), the cloud-save conflict rules, the device-only warning, and save codes (copy, load, reject, migrate), the holo rules (fonts, colours only as tokens in `:root`, line icons, cut corners, reward edges), game feel (effects never change a fight, freezes, shake, particles, damage numbers, red edges, the boss's entrance, the Screen effects switch), the bundled fonts and the layout without them, that nothing loads from the network, worlds and places (names, labels, scenes: snapshots, same picture every time, grounds darker than the enemies; chapter banner, World boss), balance tooling (power buckets, stat caps, the damage counter, the balance bot and its gold report, the build sweep, the phone performance check), the salvage curve, the save backup and restore, hosting (name, manifest, relative paths, the precache list, the service worker offline and updating, the install button, notch insets), the sprites (files and sizes, which sprite for which role and chapter, whole-pixel drawing, Leo's animation, missing images), item icons and arenas (including Mars contrast and staying below the horizon), the map (MAP button, chapter spots, chapter sheet and Go, zoom by every input, the Solar System view and world cards, test mode, the map art and its rebuild), and that `docs/DATA.md` matches config.js. While working on one area, `python tests/run_tests.py sheet layout` runs only the tests whose names match.
- When a patch adds a feature or changes saving, add a test for it to `tests/run_tests.py`. A save format change needs a test that loads a save from the previous version.
- After changing `js/config.js`, run `python tools/data_reference.py` to regenerate `docs/DATA.md` (a test fails while it is out of date).
- For balance changes, `python tools/boss_bot.py 3` (it also reports each power bucket's share) or `python tools/balance_sim.py` shows pacing. `python tools/build_compare.py 3` shows the gap between Greatsword and Hammer + shield (target: within 5 stages). How often to run these: see Checks below.

## Checks (keep token use low)

- During work: run only the tests for the area you touch (`python tests/run_tests.py <keyword>`). Run the full suite once, before committing. Never run it twice in a row.
- Balance changes only: one `build_sweep.py --quick` after the change, compared with `tools/baselines/latest.json`. Don't re-run the old version. `build_compare.py 3 3` only when weapons or mastery change.
- `perf_check.py` only when rendering changes.
- Screenshots: only screens that changed, at most 3.
- Report: at most 15 lines (what changed, test count, numbers against the baseline).
- Milestone check (only when the spec asks for it): full sweep, `build_compare.py 3 9`, `perf_check.py`, `--calibrate` if progression changed, full screenshot set. Then save the results to `tools/baselines/latest.json`.

## What stays outside this repo

The roadmap, design doc and player research live in Claude Docs (links in README.md). Publishing the build to the play-test link is done from Claude chat. Don't create copies of those docs here unless asked. Patch specs come from Martin; if one is unclear or conflicts with these rules, ask before building.
