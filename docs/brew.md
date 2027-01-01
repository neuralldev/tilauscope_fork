# Filter coffee and espresso (Brew)

!!! abstract "Artisan does / TilauScope adds"
    **Artisan does** — nothing here. Brewing is entirely outside Artisan's scope.

    **TilauScope adds** — a sense of when a roasted coffee is ready to brew, a recipe
    calculated from that coffee's own roast, an iterative way to dial it in by taste, and a
    printed recipe card to work from at the machine.

Brewing lives inside **BeanCave**, reached from a roast rather than from a separate menu:
either the **Dial-in** icon in the Roasts tab, on a specific roast, or the **☕ Brew this
coffee** prompt offered by the rest calendar below.

---

## When a coffee is ready

The **Planning** icon, in the Roasts tab, opens a calendar of every roast in the catalogue, each
shown as a card in the roast's colour across the days since it was roasted: too soon to brew,
in its best window, or past its peak and fading. A lighter roast needs longer to rest and holds
its peak longer once it gets there; a darker roast is ready sooner but fades sooner too.

Each roast rests for what it was roasted for — the [destination](preparing-a-roast.md#saying-what-the-coffee-is-for) chosen
in its setup: *Filter*, *Espresso* or *[Omni](glossary.md#omni)*. Espresso and other pressure
methods want three extra days' rest beyond filter. A filter or espresso roast has one line,
marked with a filter or a cup; an [omni](glossary.md#omni) roast has two, filter above
espresso, each with its own window. A roast that recorded no destination (roasted before
TilauScope kept it, or not prepared in Roast Setup with a roast level) takes its coffee's, and its card says so; with
neither, it shows both lines.

Hovering a roast shows exactly where it stands, for each way it is brewed — *ready in N
days*, *N days left in its window*, or *past its window, drink soon* — its destination, along with the coffee's own details, and a
**☕ Brew this coffee** button that opens Dial-in directly on it, once it has a recorded
colour and is linked to its coffee. A roast missing either says so instead of offering to
brew it.

These windows assume an opened bag kept at room temperature, as the line under the legend
says. Frozen coffee, and a valve bag that has never been opened, age far more slowly. So each
line carries a **❄** at the end of its own window: the day by which to freeze, in sealed portions,
whatever will not be drunk in time. From a week before that day the roast's card says so —
*Won't finish it in N days? Freeze it now in sealed portions* — and keeps saying it once the
window is past, until the coffee is clearly stale; after that, the card only suggests freezing
earlier next time.

Clicking the roast's **name** at the top of that card does something else: it closes the
calendar, opens that roast in the main window, and selects it in the Roasts tab — a direct
way to go and look at how a coffee was roasted while judging when to brew it.

!!! note
    This calendar is about *when to brew*, not the roast's own timeline — it has nothing to
    do with how the roast itself was paced. See [After the roast](after-the-roast.md) for
    that.

<!-- CAPTURE 11.1 [scene:brew_planning] — the rest calendar with several roasts at different stages, each a card
in its colour: an omni roast on two lines (filter above espresso), a filter roast and an espresso
roast on one line each, a filter or a cup ahead of every line and a ❄ at the end of every line;
the legend must state the filter days and the espresso shift, the line under the legend must be
visible. -->

![The rest calendar: each roast a card in its colour, an omni roast on two lines, filter and espresso roasts on one, a ❄ at the end of every line.](assets/brew-11.1.png)

<!-- CAPTURE 11.2 [scene:brew_planning_card] — the same calendar with the card open on an omni roast in the last week
of its filter window, showing its destination, both windows, the ❄ freeze advice and the ☕ Brew
this coffee button; the card's windows and the bars must agree. -->

![The same calendar with an omni roast's card open, showing its destination, both windows and the ☕ Brew this coffee button.](assets/brew-11.2.png)

---

## Dial-in

**Dial-in** calculates a starting recipe for a chosen coffee from its own roast — colour,
weight loss, how it was developed, its origin and altitude, how many days it has rested — and
the brewing method chosen: filter methods (V60, French press, AeroPress, Pulsar, Weber Bird,
Moka) or espresso.

Under the coffee's name, three pills sum up the roast the recipe is built on: its roast level,
in the colour BeanCave's rest calendar uses, with the measured colour; its weight loss; and its
rest — the days since roasting with where they stand, in the words and colours of the rest
calendar: *not ready yet*, *in its window*, *drink soon* once past its peak, or *past its
window*.

A weight loss is called high or low against the loss this roast should have had — the lot's
moisture, its colour and its development — not against one fixed range: a wet lot loses more
without being over-developed. Without a colour measurement there is no aim, and weight loss is
not flagged.

The recipe covers dose, ratio, water temperature, grind, and a step-by-step timed pour or
extraction sequence suited to the method — bloom and pulses for a pour-over, fill and press
timing for an immersion brewer, the full lead-in sequence for espresso once a machine profile
is set.

**For espresso**, the machine itself matters: setting a machine profile (E61, dual boiler,
lever, and others) shapes the pre-infusion timing to match it — a machine that has none is
given none, and its sequence starts at full pressure — and a **Classic / Turbo /
Modern** shot style chooses how the shot is timed. Classic is ratio-driven, running as long as
the roast needs; Turbo aims for a short, fast shot of about 18 seconds, pre-infusion included, and
opens the grind to match — it skips the long low-flow phase of the machines that have one, and is
never slower or finer than Classic; Modern is for a
high-flow basket on a medium-light roast or lighter — a short fixed pre-infusion (bloom, then a
soak) followed by a fast 9-bar pull, its length read from the roast itself rather than fixed.
Chosen on a darker roast, or a machine with no pre-infusion, Modern explains why it fell back to
Classic timing instead.

!!! note
    A coffee with water quality entered — general and carbonate hardness — has that folded
    into the grind recommendation as well, on its own, independent of temperature.

Under the steps, **Before you brew** lists what the advisor noticed about this coffee, its
rest, the water or the method, worst first: each note carries an icon — **✕** a problem, **!**
something to watch, **✓** a good sign, **i** a tip — and the heading counts them. Warnings are
always shown. When there are more than four notes, the extra tips fold behind **Show N more
notes**.

A recipe value that comes from your own dial-in of this coffee, rather than from the
calculation, is marked on its tile — *GRIND · YOURS* — with the value it replaced: *▲ was
292 µm · coarser*.

<!-- CAPTURE 11.3 [scene:brew_filter] — Dial-in on a filter method for a coffee past its rest window: the peach rest
pill, the roast-level pill with its colour, Before you brew open with a warning and two tips
under the steps. -->

![Dial-in open on a filter method, recipe and step list visible](assets/brew-11.3.png)

<!-- CAPTURE 11.4 [scene:brew_espresso] — the same for espresso, with a machine profile selected, on a coffee already
dialled in: the grind tile marked YOURS with the value it replaced. -->

![the same for espresso, with a machine profile selected](assets/brew-11.4.png)


### Dialling in by taste

Four buttons — **Sour / Bitter / Harsh / Thin** — plus **Balanced**, describe how the last
brew tasted. Each carries a colour: yellow for sour, the under-extracted side; peach and red
for bitter and harsh, the over-extracted side; sky blue for thin, a matter of ratio; green for
balanced. TilauScope reads what actually happened against what was planned — brew time,
ratio, whether the coffee is at the right point in its rest — and proposes a bounded
correction, one reasonable grind step at a time.

It distinguishes a genuine under- or over-extraction from a **channeling** problem — bitter or
drying with a fast time, or sour with a slow one, both point at uneven water flow through the bed
rather than grind size, and TilauScope says so rather than proposing a grind change that
would not fix it. Sour and bitter together, at the same time, likewise points at distribution
rather than grind. A coffee still resting is flagged plainly, since a young coffee can taste
off for reasons no adjustment will fix.

Thin together with bitter or harsh is read as **tea-like**: plenty was extracted, but the cup
is too dilute. A coarser grind would make it thinner still, so the correction keeps the grind
and uses less water for the same dose. An espresso that ran fast is the exception — thin and
bitter there is a channeling problem, and it is reported as one. A sour espresso that ran on
time is corrected with a longer shot rather than hotter water, because how much is drawn into
the cup moves extraction far more than temperature does.

The verdict comes in a card: what went wrong, why, then **NEXT BREW** — the setting that changes,
the current value struck through and the new one in large, *Grind 667 → 707 µm ▲ coarser* — and
**Apply to next brew** at the bottom of the card. Once a brew is done, the steps fold into a
single **Brew done** line — steps, time and weight, with **Show steps** to open them — and
Before you brew keeps only the notes to watch, so the verdict has the room.

Accepting a correction does two separate things: it becomes the starting point the next time
Dial-in opens for this coffee and method, and it is added to this coffee's brew journal below
— what changed, and what it tasted like.

**Balanced** is accepted the same way, and it matters as much as a correction: it records the
setting you just brewed as the one this coffee reopens on. A coffee you have already dialled
in is never moved afterwards by what your other coffees needed.

<!-- CAPTURE 11.5 [scene:brew_verdict] — after a measured brew, Bitter selected: the Brew done line in place of the
steps, the verdict card with NEXT BREW and Apply to next brew, the debrief on the right. -->

![ the taste buttons and a proposed correction.](assets/brew-11.5.png)

### Brewing live, with a scale

With a scale paired, **Start** tracks the brew live against the planned pour, weight and
timing on one chart, and detects when it finishes on its own. On machines with their own
built-in scale, a manual entry card takes the same figures by hand instead.

Stopping shows a short comparison of what was planned against what happened, before taste is
even entered — a first read on the brew, before the subjective one.

![a live brew in progress, planned vs actual on the chart](assets/brew-11.6.png)

### The brew journal

Every measured brew is kept, per coffee and method, back a couple of dozen tries — enough to
look back on, though today the only place that history is actually shown is a **before and
after** card comparing the last two tries once a new correction is applied: what changed, and
whether the result moved. It is a record kept for the moment a fuller history view is worth
building, not yet a browsable log of its own.

If the journal's file cannot be read, a new brew is not recorded over it: the file is left as
it is, so it can be restored, rather than replaced by that single brew.

---

## The printed recipe

**🖨 50×30 label**, at the bottom of Dial-in, prints the current recipe to a small label:
dose, water or yield, ratio, temperature and grind for espresso; a compact recipe line and
the full timed step sequence for every other method — each with an icon for the method (a
couple of the less common ones share a plain cup icon rather than a dedicated one).

Printing needs the same paired Niimbot printer as every other label in TilauScope, loaded
with its narrower roll — see [Hardware and peripherals](hardware.md) and
[Labels and QR](labels-and-qr.md). The button explains what is missing rather than doing
nothing if the printer isn't ready.

![a live brew in progress, planned vs actual on the chart](assets/brew-11.7.png)

---

## Where the numbers come from

Roast colour and water activity — both used above — can be typed in, or read live from a
paired colour meter or water-activity meter; see
[Hardware and peripherals](hardware.md#colour-meter) and
[Hardware and peripherals](hardware.md#aquagauge--water-activity-meter).

---

## Next

- The roast this recipe is calculated from: see [After the roast](after-the-roast.md).
- The coffee it belongs to: see [BeanCave](beancave.md).
- Printing the recipe: see [Labels and QR](labels-and-qr.md).
- Any unfamiliar term: see the [Glossary](glossary.md).
