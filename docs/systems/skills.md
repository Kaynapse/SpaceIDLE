# Skills

One big skill per weapon. It fires on its own when Auto is on (default), or you tap the button (bottom-left of the arena) to pick the moment.

- **Greatsword, Flying Slash:** every 8 s, a crescent that flies 230 px through a line of enemies for 400% damage.
- **Hammer, Falling Hammer:** every 10 s, a giant hammer drops on the biggest group for 600% in a 50 px area.
- On cooldown the button greys out with seconds left and an emptying ring.
- Art is a stand-in from our own scripts (`tools/sprites/pixfx.py`); better pixel art later.

## Hero › Skills (v0.5.18)

- The equipped weapon's skill: icon, name, what it does, damage %, cooldown, and its share of all damage since the game was opened.
- Auto switch (same setting as the arena tag).
- 3 upgrade slots, open at weapon Mastery 10 / 20 / 30 (`SKILL_SLOTS`). They hold Imprints from anomalies (`anomalies.md`): tap a slot to step through the ones you own.

- Hold the button 0.4 s (`SKILL_HOLD`) for a tip: name, what it does, damage %. Letting go doesn't cast; a short tap does (v0.5.18.2).
- Later: charging from hits instead of a timer; skills changing with Mastery and Talent picks.
