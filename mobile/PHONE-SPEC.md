# Phones (Android + iOS), in landscape — spec, 2026-12-08 (D1-D6 decided; roast screen mockup P0 validated)

The tablet apps (Android, iPad) run on a phone, **held in landscape like the tablet**
(Tilau 2026-12-08: in portrait nothing works without rearranging everything). Same app, same
shared pages (`mobile/web`), same Python core, same arrangement of each screen: on a phone the
pages are **compacted**, mostly in height, and a few things are left out. The tablet does not
change.

## 1. What exists (read in the code)

- **One set of pages** for both apps (`mobile/web`, decision 2026-11-22: never duplicated in
  `android/` or `ios/`), laid out for a landscape tablet. `common.css` sets
  `body{min-width:1000px;min-height:660px}`: below that the page keeps that size and scrolls.
  On a phone today everything would scroll in both directions.
- **Orientation**: Android `android:screenOrientation="sensorLandscape"`, no screen-size
  restriction in the manifest (a phone can already install the APK). iOS `UIRequiresFullScreen`,
  `TARGETED_DEVICE_FAMILY = 2` (iPad only), window minimum 1000×700 (`TilauApp.swift`).
- **Roast screen** (`roast.html`): 52 px header of chips (link, room, alarms, cracks, coffee,
  BeanCave, Settings, replay, Stop); `<main>` = curve (`#chart`, lanes under it) + right column
  `#aside` (status/clock, BEANS + ROR, burner and air capsules `− | value | +`, drum and
  extractor chips, weights, phase card with the 96 px button).
- **Other screens**: `setup.html` (first-run wizard, grids of 2-3 cards), `roast-setup.html`
  (three columns), `beancave.html` (5 tabs in the header; coffee sheet in 2 columns),
  `settings.html` (side nav of 6 sections with subtitles + content), check screens (`check.js`
  and the others: `.ck-left` 380 px + `.ck-right`).
- Screen kept awake while recording: both apps already.

**The space** (CSS px, landscape, after system bars and safe areas):

| Device | Usable | Against the tablet floor 1000×660 |
|---|---|---|
| iPhone 15 / 16 | ≈ 734 × 372 (notch 59 px each side) | 73 % of the width, **56 % of the height** |
| iPhone SE | 667 × 375 | 67 % × 57 % |
| Android phone, 360 dp tall | ≈ 750-800 × 330-360 (navigation bar) | ≈ 78 % × **52 %** |

The height is the problem: about half the tablet's. The width loses a quarter.

## 2. Goal and limits

- **Goal**: a full roast on a phone alone — choose the coffee, Roast Setup, roast, save,
  weigh, label. Same `.alog`, same journal, same BLE links as the tablet.
- **No page scrolls** (D4); the roast screen does not scroll at all. Zones that scroll on the
  tablet keep scrolling inside themselves.
- **Each screen keeps its arrangement** (curve at the left, controls at the right; nav at the
  left in Settings…): what is learned on the tablet holds on the phone.
- **Not a goal**: portrait, split screen, any change to the tablet layout.
- Rules unchanged: same lever rules as the desktop on every device
  (`machine_slider_enabled`); colours from the theme; tablet gestures (tap the zone, touch
  elsewhere closes, pictos and switches); platform-neutral words.

## 3. Decisions

| # | Question | Decision |
|---|---|---|
| D1 | Phone orientation | ✅ **Landscape only**, as the tablet (Tilau 2026-12-08). |
| D2 | When the pages compact | ✅ **By the window's height**, in CSS: `@media (max-height: 520px)` (JS reads the same query through `matchMedia`). No bridge call, no device test. A tablet never goes below 660 px high, so it never compacts. (Tilau 2026-12-08) |
| D3 | iOS packaging | ✅ **One universal app** (iPhone + iPad): `TARGETED_DEVICE_FAMILY = "1,2"`, one TestFlight. **Bundle id renamed `org.tilauscope.app`** (tests `org.tilauscope.app.tests`), now, while TestFlight is internal only (Tilau 2026-12-08). See §4.1. |
| D4 | Smallest phone | ✅ **A page never scrolls on a phone**, even the smallest (Tilau 2026-12-08): no floor under the D2 query, every screen fits down to 640 × 330. **The zones that already scroll on the tablet keep scrolling inside themselves** (lists of coffees, roasts, alarms, library; coffee sheet columns; Settings content; Roast Setup body; editor bodies): the header, the tabs and the action buttons never leave the screen. **The roast screen never scrolls: every button and every lever is reachable without scrolling, non-negotiable** (Tilau 2026-12-08). |
| D5 | Word "tablet" in the pages | ✅ **Neutralised** (Tilau 2026-12-08). ~120 occurrences, part of them visible ("close to the tablet", "Already on the tablet", "The tablet talks to it over Bluetooth"): visible text becomes neutral ("this device", or no subject at all). Code comments unchanged. |
| D6 | What is left out on the phone | ✅ Reviewed with Tilau 2026-12-08, line by line: the "Left out" lists of §5 are the decided ones; what was kept is noted under each. |

## 4. How it is built

### 4.1 Native (small)

- **Android**: nothing for the orientation (`sensorLandscape` already). Check the display
  cutout (`layoutInDisplayCutoutMode`) so the page uses the full width beside a camera hole.
- **iOS**: `TARGETED_DEVICE_FAMILY = "1,2"`; iPhone orientations = landscape left and right
  only; the iPad keys unchanged. The window minimum 1000×700 applies to the iPad only. iOS 26
  minimum holds for the iPhone too.
- **Bundle id `org.tilauscope.ipad` → `org.tilauscope.app`** (D3): `project.pbxproj` (app +
  `.tests`), the log subsystem in `AppLog.swift`, `ios/SPEC.md` §7a. Outside the code, by Tilau:
  register the identifier in the developer account, create the app in App Store Connect (an app
  record cannot change its bundle id), invite the internal testers again.
  ⚠️ **A new bundle id is a new app for the iPad**: the old app stays installed beside it, and
  the new one starts empty — Settings, BeanCave and the 113 roasts copied on 2026-11-23 are
  not carried over. Before deleting the old app: export BeanCave and the roasts from it
  (Settings › BeanCave), import them into the new one.

### 4.2 Pages

- **One page per screen, never a phone copy.** The phone = rules under the D2 media query in
  each page's CSS, plus a few JS branches where something is not drawn (lanes, plan texts).
  Under the query a page marked `<body class="fits">` (its lot done) has no floor and no page scroll (D4); a page
  not yet fitted keeps the tablet's floor and scrolls, rather than overlap (seen on the Android phone, 2026-12-08).
- **Safe areas**: `viewport-fit=cover` + `env(safe-area-inset-left/right/bottom)` — in
  landscape the notch sits at a side and the home bar at the bottom.
- **What compacts first**: vertical gaps and paddings, header height, card titles (eyebrows),
  then secondary lines (subtitles under a title). Hero figures (BEANS, ROR, clock) keep a
  size readable at arm's length; touch targets stay ≥ 44 px.

## 5. Screen by screen

### 5.1 Roast screen (priority)

Same arrangement: curve at the left, controls column at the right. Mockup P0 validated by
Tilau 2026-12-08: https://claude.ai/artifact/QAx1bivtf5wRpmV3ndU5DF (iPhone 17 874×402, small
Android 640×330).

- **Header 52 → 40 px (38 on the small phone)**: link chip, coffee chip (name truncated),
  status icon, then at the right **phase, DEV (time + %) and clock** — the tablet's status line
  moves into the header (Tilau 2026-12-08) — and Stop. Room, Door, Alarms and Cracks **fold
  into the status icon** with a dot of the worst state; tapping it opens a sheet over the right
  column with the same chips as on the tablet, touching elsewhere closes it. BeanCave and
  Settings stay as icons when not recording; before the start the preheat chip sits in place of
  phase/DEV/clock.
- **Curve** ≈ 60 % of the width, full height under the header; RoR axis at the right; planned
  curve kept. Lanes under the curve: **all kept** (burner, air, drum, extractor), thinner, without
  their written name (the colour and the level chip name them, as the capsules at the right).
  Milestone labels on the curve without their time (it is under the milestone in the phase card;
  the TP keeps its own); time labels every 2, 4, 5 or 10 min as the width allows.
- **Right column 300 px (262 on the small phone)**, no status line, in this order:
  BEANS | ROR on one row (ET beside the BEANS label: "BEANS · ET 228") · burner capsule · air
  capsule · drum and extractor chips on one row · phase card. Every element is reachable
  without scrolling, on the small phone too: Small_Phone in landscape leaves **640 × 312** under
  its status and navigation bars, lower than the 330 planned, and holds it (checked 2026-12-08).
- **Lever capsules carry their name inside** (Tilau 2026-12-08): `− 5 | Burner 55 % | + 5`,
  46 px high (40 on the small phone), no title row above.
- **Phase card**: the milestone track as dots with the name under each and the time under the
  name (on one line, "First crack 8:16" does not fit a quarter of the column); undo at the left; big button 96 → 52 px high (46 on the small phone), the rest
  of the column's width.
- **"Roast complete" covers the curve only, as on the tablet** (Tilau 2026-12-08): 4 tiles on
  one row, then the rows still to do (weigh, colour), label and share icons in its title; Save
  and New roast stay in the phase card under the thumb. It fits without scrolling. "No signal"
  covers the curve as on the tablet. Guide, alarm toasts, recovered banner: one line over the top of the curve,
  tap for the rest. Mode choice (By hand / Plan / AUTO / A roast) above the curve before the
  start, icons only.

**Left out on the phone** (D6):
- "DRY / FC / DROP plan" texts on the planned milestones (dotted lines kept);
- the Room · T · H text in the header (in the status sheet);
- the subtitle line of the big button (its title stays);
- the weights row during the roast (weighing stays in Roast Setup and in the summary);
- Roast Replay: the speed buttons become one button that cycles the speeds.

**Kept** (D6): drum and extractor lanes; the header chips through the status icon.

### 5.2 Roast Setup

Columns kept, tighter; the body scrolls inside itself as on the tablet, header and Ready to
roast stay on screen. Plan tab: each choice (roast level, use) on one line that slides; the
roadmap and the planned curve keep a usable height (at least 220 px) and the tab scrolls under
them; each milestone's settings on their own line under it. Nothing left out.

### 5.3 First-run wizard and check screens

Wizard: same grids, shorter cards (the machine cards carry no description line); the body
scrolls inside its zone, the stepper and the step buttons stay on screen.
Check screens: `.ck-left` 380 → 260 px, the lede shortened to its first sentence on the phone,
the "ask" row (Yes / No) fixed at the bottom. **Left out** (D6): description lines of the wizard cards.

### 5.4 BeanCave

- Header tabs: **icons only** (Coffees, Roasts, Planning, Library, Storage), the name in the
  tab's tooltip and in the page title.
- List and sheet keep side by side, list narrower (≈ 260 px); the coffee sheet goes from 2
  columns to 1, scrolling inside the sheet as its columns do on the tablet.
- Roasts tab: same; the detail scrolls inside itself, tiles in 2 columns, its actions (Taste, replay, follow, card, share) stay at its foot.
- Edit, flavour dial, measure sheets (scale, density, aw): kept whole; their bodies scroll
  inside themselves as on the tablet, their buttons stay on screen. The editor's rows are lower,
  its labels and its devices column narrower; the flavour dial's family column narrower.
- Roast full screen: the curve takes the screen's height, its tiles below it, scrolled to.
- Planning, Library, Storage: kept whole; their lists scroll inside their zone. Planning's roast
  sheet keeps its four parts side by side, smaller (ring 112 px, one tile per line); on the
  narrowest phones (≤ 700 px wide) a destination is told by its pictogram, as in the legend.
- Values set by hand (tablet and phone, same rule): the shared wheel (wheel.js) for a short range
  and the weights; a long range (colour, altitude, density, SCA score, preheat target, stock,
  price) stays typed (Tilau 2026-12-09). An unweighed roasted weight opens on the green less 10 %.

**Left out** (D6): tab names in the header.

### 5.5 Settings

Side nav kept **whole: pictos, names and subtitles** (D6, Tilau 2026-12-08), narrowed as far as
its texts allow; the content scrolls
inside itself as on the tablet. MQTT
table (SENSOR | TOPIC | FEEDS | NOW) keeps its 4 columns, TOPIC truncated, rows scroll inside
the table. Alarm editor: the list scrolls inside its zone; its bottom panels fit the height.

Nothing left out.

### 5.6 Unchanged

Label printing (the canvas has the label's size), roast card sharing (fixed image), About,
every bridge call and every file.

## 6. Lots

| Lot | Content | Gate |
|---|---|---|
| P0 | **Visual mockup** (artifact) at real phone size: roast screen before start + recording, Roast Setup, BeanCave, Settings. ✅ Roast screen choices validated 2026-12-08 (header, capsules, end of roast) | Validation by Tilau, before any code |
| P1 | Native (4.1) incl. bundle id rename, D2 media query, safe areas, words "tablet" (D5). **Coded 2026-12-08**, to validate: iOS safe areas need no CSS (the web view is pinned to the safe area, `TilauApp`); Android pads the camera cutout | Tablet unchanged (screenshots before/after) |
| P2 | Roast screen (5.1). **Validated by Tilau 2026-12-08** | Simulation at phone size: Replay of a real roast, AUTO, end of roast |
| P3b | Choosing the coffee from the roast screen (mockup 2026-12-10): cards screen, Change coffee / No coffee in Roast Setup. **Validated 2026-12-11** | |
| P3 | Roast Setup, wizard, checks (5.2, 5.3). **Coded 2026-12-08**, to validate; the check screens of Settings (extractor, water, moisture, printer) get the shared compaction, their ledes in P5 | |
| P4 | BeanCave (5.4). **Coded 2026-12-10**: tabs, editors, flavour dial, full-screen roast, delete card and Planning sheet checked at 870×336 and 640×312; the hand-entry wheel rule; to validate | |
| P5 | Settings, alarm editor (5.5). **Coded 2026-12-11**: nav whole (Back and title on one line), rows with two buttons or figures put their name above them, alarm chips wrap to a second line, action tiles 5 a row, check cards put their button under the text; checked at 640×312 and 870×336. **Validated 2026-12-11** | |
| P6 | Tilau's tests **in the simulators** (§7). **Validated 2026-12-11** (P3, P4 and the wheel with it); iOS checked by captures on iPhone SE and iPhone 17: iOS text autosizing turned off, roast actions on two lines, Planning legend slides with Today kept | Precise steps, screen by screen |

## 7. Validation

- **Tests that can fail**: a page test (`mobile/tests/pages`) loads each page at 640×330 and
  734×372 and fails if the page scrolls in either direction (`scrollWidth > clientWidth`,
  `scrollHeight > clientHeight` on the document), in each state of each screen (roast before
  start, recording, summary; each tab and section). The same pages at 1000×660 guard the tablet.
- **Simulators only** (Tilau 2026-12-08: no Android phone; an iPhone, but he works in
  simulators). Profiles, smallest and notched of each system:
  - iOS 26.5 runtime, simulators present 2026-12-08: **iPhone SE (3rd generation)** (667×375, no notch, the
    smallest) and **iPhone 17** (Dynamic Island, side safe areas). Driven with `-TilauEval` /
    `-TilauEvalThen`, captured with `simctl io screenshot`. ⚠️ The iPad simulator showed the
    landscape app as a band in a portrait window (memory, 2026-11-22): check the iPhone
    simulator really turns before judging a layout.
  - Android `android-35` phone image (`google_apis_playstore;arm64-v8a`), AVDs created
    2026-12-08: **`Small_Phone`** (720×1280 @ 320 dpi = 360×640 dp) and **`Pixel_9`**
    (1080×2424 @ 420 dpi ≈ 411×923 dp, camera hole). Driven through the WebView's DevTools.
  - The page test of the first point covers 640×330, which no simulator gives exactly.
- No test on a real phone is planned; the BLE links on a phone are the same code as on the
  tablet and stay as validated there.
- **Tablets**: a screenshot of each screen before and after P1, compared: the tablet must not move.

## 8. To settle before P1

- Publication: an iPhone app given to anyone outside internal TestFlight brings the same
  obligation as the iPad (`ios/` published in tilauscope_fork first).
