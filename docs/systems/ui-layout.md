# UI layout

## Screen

- One portrait column, max 480 px, one screen (100dvh), never scrolls; only lists inside a panel scroll, vertically. Touch targets ≥44 px.
- **Top strip:** level, gold, Stardust, Settings (help, What's new, saves).
- **Home:** arena about 43% of the height (world 240 × 230), then the HP bar with the ×1 / Max switch, Training cells and up to 4 spend rows (3 fit fully at 390×844, 2 at 360×740; the rest scroll) ("Gear upgrade ready", Forge step, Mastery pick, Talents, Training). Home always shows something.
- **Toasts:** at the top of the arena, item-found ones first; with a menu window open on a phone, plain ones show at the bottom.
- **Arena icons:** Map, Stats, Cards float on the arena; skill button + Auto tag bottom-left.
- **Tabs:** Home, Gear, Hero (Talents | Mastery | Skills). Gear and Hero open as a pop-up window over the dimmed game; tap the game to close.
- Wide screens: Gear and Hero beside the arena. Phone first: PC can lag behind.

## Look (holo)

- Pixel art at whole pixels. Fonts Rajdhani (headings, numbers) and Barlow Condensed (body), bundled.
- Dark see-through panels, 1 px cyan edges, cut corners; glow only on pressable or ready things. Colours only as tokens in `:root`. No box-shadow; text ≥12 px.
- Branch colours: Fury orange, Aegis cyan, Fortune gold. Rarity colours for items only.

## Calm rules

- Show only what you can act on or care about now. Cut labels and explaining text.
- Cost buttons: name centred, cost below.
- New items: a gold dot, cleared when you leave Gear. No dailies, no timers nagging.
