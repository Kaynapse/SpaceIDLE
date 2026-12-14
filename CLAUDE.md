# CLAUDE.md

Rules for working on this repo. Read README.md for the file layout.

## The game

**Space IDLE** (written exactly like that) is an idle RPG set in space. The hero fights on his own; the only input in a fight is one big skill per weapon, which also fires on its own (Auto). Warrior-only prototype for now.

## Docs: read these first

The repo is the single source of truth. Read what touches your task before planning:

- `docs/vision.md`: pitch, pillars, what is parked or dropped.
- `docs/decisions.md`: Martin's decisions, dated, newest first. Add new ones on top in the same commit.
- `docs/roadmap.md`: what is live and what comes next, in order.
- `docs/systems/`: one short file per system (combat, gear, forge, training, talents, mastery, collection, skills, anomalies, ui-layout).
- `docs/balance.md`: known balance issues, saved for the big balance pass.
- `docs/DATA.md`: every tuning number, generated from config.js.
- `docs/benchmarks.md`: the balance targets (pace, bosses, buckets, builds), generated from `BENCH` in config.js. Check against these; don't invent new ones.

Keep docs short, plain and current: when a patch changes a system, update its file, the roadmap and (if Martin decided something) decisions.md in the same commit. No history dumps; CHANGELOG.md holds history.

## Design rules

- Every build is viable: no single correct weapon, pick or stat path.
- Upgrades add new attacks, effects and mechanics, not stacks of flat % stats.
- No dailies, login rewards or piles of small handouts. Few rewards, each one meaningful.
- Calm UI: show only what the player can act on now; little explaining text; cost buttons = name centred, cost below.
- Phone first. Mechanics drawn from space and astronomy, not copied from other games.
- No balance changes until the big balance pass; collect findings in `docs/balance.md`.

## How we work

- **Plan first, wait for OK.** Send Martin a short plan (max 15 lines, exact numbers) and wait for his OK before building. Go over open questions with him before deciding.
- **Show visuals before pushing.** For any visible change, check screenshots for flaws (clipped icons, overlaps) and show them to Martin. Push only after his OK.
- **Small patches, one risky thing each.**
- Martin is still learning the tools: explain simply.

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

- Version numbers count past 9 (v0.5.9 → v0.5.10). A new feature bumps the third number (v0.5.4 → v0.5.5). Small fixes and tweaks add a fourth (v0.5.4 → v0.5.4.1). Milestones (new weapons, the big balance pass) bump the second number (v0.5.x → v0.6.0). v1.0 is the first release-ready build.
- Small patches. One patch = one commit = one tag (`git tag v0.4.0`). Don't bundle unrelated changes.
- Commit message: first line `vX.Y.Z: short summary`, then a few lines in plain words on what changed for the player.
- Update `VERSION` in `js/config.js` (Settings and the service worker read it; without a bump, players are never offered the update) and the version in README.md ("Current build") in the same commit.
- Add the patch to the top of `CHANGELOG.md` in the same commit, in its format. Only changes in this patch; never planned work.
- Add the patch to the top of `PATCH_NOTES` in `js/config.js` in the same commit (the in-game What's new): version, then 1-6 short lines in plain player words, one change per line. Leave out code-only changes; a patch with nothing for players adds no entry. The tests check that the top entry is not newer than the version in the settings modal.
- Push commits and tags: `git push && git push --tags`. Cloud sessions can't push tags: give Martin the lines to run on Windows PowerShell (no `&&`): `git fetch origin`, `git tag vX.Y.Z <sha>`, `git push origin vX.Y.Z`.
- A docs-only commit needs no version, tag, CHANGELOG or PATCH_NOTES entry. Message: `docs: short summary`.

## Git

- Work on main, but push only after Martin's OK. Before starting a patch: `git pull`.
- One commit per patch, message `vX.Y.Z: <patch name>`, then `git tag vX.Y.Z`, then `git push && git push --tags`.
- Never force-push main and never rewrite history that's already pushed.
- Don't commit secrets or local files (.env, credentials, .claude/settings.local.json).
- If a push is rejected because main moved: `git pull --rebase`, run the tests again, then push.
- After pushing, give Martin a short report: version, what changed, test results, the time each step took.

## Before committing

- Run `python tests/run_tests.py` (about 25 seconds; tests run side by side, slowest first; `--times` lists the slowest). All tests must pass. It checks: the game boots and fights, the tabs, menu sheet and help (from Settings) render, old saves migrate, offline progress and its cap, boss timer and banner, enemy roles, the threat meter and the spawn director, elites, Elite packs, champions and bleed ticks, the one-screen layout at phone and desktop sizes, the gear tab (slot panel, Compare, Sort & filter and Auto-salvage sheets, no `<select>`, the PC layout), the tile style, salvage mode, Hero › Stats tiles and their breakdowns, Training cards, the Mastery tree, Settings rows and How to play topics, run stats (copy and save fields), the offline summary, sound (play() rules, the SOUNDS table, no Web Audio), the volume setting, hit flashes, NEW tags, bag expansion, loot orbs and top toasts, What's new, the Forge (tab, costs, Stardust, refund, v18 save), the cloud-save conflict rules, the device-only warning, and save codes (copy, load, reject, migrate), the holo rules (fonts, colours only as tokens in `:root`, line icons, cut corners, reward edges), game feel (effects never change a fight, freezes, shake, particles, damage numbers, red edges, the boss's entrance, the Screen effects switch), the bundled fonts and the layout without them, that nothing loads from the network, worlds and places (names, labels, scenes: snapshots, same picture every time, grounds darker than the enemies; chapter banner, World boss), balance tooling (power buckets, stat caps, the damage counter, the balance bot (its gold report, seeded runs, the players with offline days, every system used, the daily report and its BENCH checks, the pace check), the build sweep, the phone performance check), the salvage curve, the save backup and restore, hosting (name, manifest, relative paths, the precache list, the service worker offline and updating, the install button, notch insets), the sprites (files and sizes, which sprite for which role and chapter, whole-pixel drawing, Leo's animation, missing images), item icons and arenas (including Mars contrast and staying below the horizon), the map (MAP button, chapter spots, chapter sheet and Go, zoom by every input, the Solar System view and world cards, test mode, the map art and its rebuild), and that `docs/DATA.md` matches config.js. While working on one area, `python tests/run_tests.py sheet layout` runs only the tests whose names match.
- When a patch adds a feature or changes saving, add a test for it to `tests/run_tests.py`. A save format change needs a test that loads a save from the previous version.
- After changing `js/config.js`, run `python tools/data_reference.py` to regenerate `docs/DATA.md` and `docs/benchmarks.md` (a test fails while either is out of date).
- For balance changes, `python tools/boss_bot.py 3` (it also reports each power bucket's share) or `python tools/pace_check.py` (every player for 30 days, 10 seeds each, median and slowest 10% checked against `docs/benchmarks.md`; about 10 minutes). `python tools/build_compare.py 3` shows the gap between Greatsword and Hammer + shield (target: within 5 stages). How often to run these: see Checks below.

## Checks (keep token use low)

- During work: run only the tests for the area you touch (`python tests/run_tests.py <keyword>`). Run the full suite once, before committing. Never run it twice in a row.
- Balance changes only: one `build_sweep.py --quick` after the change, compared with `tools/baselines/latest.json`. Pacing changes: one `pace_check.py`, compared with its `pace` section. Don't re-run the old version. `build_compare.py 3 3` only when weapons or mastery change.
- `perf_check.py` only when rendering changes.
- Screenshots: only screens that changed, at most 3.
- Report: at most 15 lines (what changed, test count, numbers against the baseline).
- Milestone check (only when the spec asks for it): full sweep, `build_compare.py 3 9`, `perf_check.py`, `--calibrate` if progression changed, full screenshot set. Then save the results to `tools/baselines/latest.json`.

## Outside the repo

Old Claude Docs (roadmap, design doc, research) are history; `docs/` replaces them. Mockups, screenshots and long design drafts can stay outside; link them from the system file. Patch specs come from Martin; if one is unclear or conflicts with these rules, ask before building.
