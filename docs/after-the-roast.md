# After the roast

!!! abstract "Artisan does / TilauScope adds"
    **Artisan does** — records the curve and saves it. Reading it back means loading it and
    reading raw numbers.

    **TilauScope adds** — a record that can be reopened and completed later, a reading that
    grades the roast against your own history, a profile analysis that points to where the rate
    of rise left a reference and says what that may mean, a way to compare several roasts side
    by side, and correction to the timeline after the fact.

This chapter picks up where [The guided roast](the-guided-roast.md#after-the-drop) leaves
off: **ROAST SUMMARY**, colour closing the loop into the next plan, and
**🚫 Exclude from learning** all happen right at DROP and are documented there. What follows
here is everything reached later, from **BeanCave → Roasts**.

---

## The roast review

The moment a recording is stopped, the left of the roasting window has nothing left to steer. The
[machine controls](the-window.md#machine-controls), the readouts above them and the status line
all describe a live session, so the whole column is given over to the **roast review**: what the
roast did, and how it compares to the plan.

The same thing happens when a past roast is opened from **File → Open**, whether to look at it or
to replay it in the simulator, and whenever the roasting window opens on a finished roast, such as
the last one reopened when the application starts. There is nothing to switch on or off — switching
monitoring on, starting a recording or a simulation hands the column back to the live session, and
RESET clears it.

At the [Guided](getting-started.md#guided-or-expert) level the docked assistant steps aside for
the review, since the roast it was guiding is over. Calling the assistant back — with the
assistant button, or by setting up the next roast from BeanCave — hands it the column again.

For a roast that followed the guided assistant, the review reads from the top down:

**The verdict.** One sentence saying whether the roast ran to plan, the single deviation that
mattered most, and one thing to do differently next time. It is the only part meant to be read
during a two-second glance; everything below it is the evidence behind it.

**The phase ribbon.** Drying, Maillard and development, each with its duration and its share of
the roast.

**The milestones.** Charge, turning point, dry end, first crack and drop — each with its time and
its bean temperature. When the roast has a plan, dry end, first crack and drop also show how far
they landed from it: on the clock for the first two and on temperature for the drop, because that
is how each one is actually steered.

**Four figures.** [Development](glossary.md#dtr--development-time-ratio),
[development rise](glossary.md#development-rise), the peak
[rate of rise](glossary.md#ror--rate-of-rise) and
[weight loss](glossary.md#weight-loss). Each is shown with the plan's target or the typical range
for the roast level, so no figure has to be judged on its own. That level is read from the roast
itself — how long it developed and how hot it left — as [Coach's Advice](#coachs-advice) reads
it, never from the colour measured afterwards. Weight loss also follows the water this particular
lot carried and the development the roast actually got; the panel shows its aim and the range it
is judged on, so a loss a little under the aim but inside that range reads as fine.

Under the figures, the **Coach** card sums up the coach's reading in one line: the level the roast
was read at, and the remark that matters most — or that every check is within range. Tapping the
card opens the full reading, the same one BeanCave shows under [Coach's Advice](#coachs-advice).
Below it sit the weights, the colour and the room conditions the roast was recorded in.

**Next batch**, the blue pill at the top of the review, prepares the next roast of the same
coffee. It saves this roast if needed, resets, puts back the same coffee, its charge weight and
its [density](glossary.md#density), [moisture](glossary.md#moisture-content) and green bean
temperature, and loads this roast as the background curve. Nothing heats and nothing records
until you press MONITOR and START. At the Guided level the assistant comes back with that coffee
selected. It keeps the roasting target of the last setup when that setup was for the same coffee;
for another coffee the target is left empty, and the assistant waits until you pick one.

!!! note "When there is no plan to compare against"
    Only a roast that followed the guided assistant, or **The plan** or **AUTO** in the apps, is
    judged by its plan. For any other, the review sets each figure against its typical range for
    the roast level — **COMPARED TO TYPICAL RANGES** — and gives no verdict. A roast driven by hand
    may still have kept its plan: see [The roast and its plan](#the-roast-and-its-plan).

!!! note "Colour is reported, never prescribed"
    When the plan has a colour target, the measured colour is shown next to it. The advice never
    tells you to drop hotter or cooler to correct a colour: no reliable relationship between drop
    temperature and colour has been established, and inventing one would be worse than silence.

If the roasted weight has not been entered yet, the review offers to take it — the only missing
value that can still be measured at that moment. Filling it in updates the review straight away.

A milestone marked late, or forgotten, can be corrected on the curve beside the review — drag it
sideways, or right-click where it happened. The review is recalculated as soon as the correction
is made. See [Correcting a milestone](the-window.md#correcting-a-milestone).

<!-- CAPTURE 8.0 [scene:review] — the roasting window just after STOP: the left column given over to the roast
     review of a roast that ran to plan — readouts and status line gone, verdict block at the top,
     phase ribbon, milestone table with the VS PLAN column, the four figures, the Next batch
     pill beside the plan badge and the Coach card under the figures. -->

![The roast review in the left column just after a recording stops.](assets/after-the-roast-8.0.png)

---

## Finishing a roast later

A roast is not always completed on the spot — in [batch mode](the-guided-roast.md#several-batches-in-a-row) each roast is saved without its
result form, and an older or imported file can simply be missing fields. The weight and the
whole-bean colour of the roast before can be entered during the next preheat, on the
**Last roast** card; what is still missing is completed here.

In the Roasts tab, a roast saved without its result opens under a banner that says so:
**Record result** opens the exact same result form as the one shown at DROP — weight, colour,
notes — whenever it is convenient to fill it in. The **Record result…** icon opens it for any roast,
to correct one already filled in. Confirming it writes the result into the roast file.

![The Roasts tab with an incomplete roast selected, its Record result banner above the figures](assets/after-the-roast-8.1.png)

<!-- CAPTURE 8.1 — the Roasts tab with an incomplete roast selected: its row carries the No result badge under its day heading, and the banner "No result yet — weight and colour are missing" with Record result sits above its figures, which read Not recorded for weight and colour -->

Such a roast is easy to find again: its row in the list carries a **No result** badge.

---

## The Roasts tab

!!! note "The ground colour is the roast's colour"
    The ground reading averages the whole bean; a whole-bean reading sees only the surface. On a
    Skywalker the ground reads about 10 Agtron points lighter than the whole bean, and the gap
    depends on how the roaster heats. So a roast measured whole only is shown and judged at its
    estimated ground colour, marked **~** and **ground (est.)**. A ground reading always wins.

**BeanCave → Roasts** lists every roast file on the left, on two lines each: the coffee and the
time it was roasted, then its process, crop year and charge weight, with the batch number on
the right. The dot in front of a roast carries its measured colour, on the same roast scale as
the rest of the application: filled for a ground reading, an outline for a roast measured on the
whole bean only, drawn at its estimated ground colour, and an empty grey ring when no colour was
recorded. A **No result** badge marks a roast whose weight and colour were never
filled in — see [Finishing a roast later](#finishing-a-roast-later); a roast that came from
another roaster carries a **Shared** badge instead, **Shared · learning** once your plan learns
from it — see
[Sharing a coffee](beancave.md#what-a-shared-roast-is). A yellow **★** before the
batch number marks the coffee's [reference roast](glossary.md#reference-roast) — see
[Marking the reference roast](#marking-the-reference-roast).

Roasts are grouped under a heading per day — **Today**, **Yesterday**, then the date — with the
number of roasts that day. The heading of the day at the top of the list stays in place while
you scroll.

- **Search** matches the coffee, its process, crop year, farm and country, and the batch
  number (type `#44`). Accents and capitals do not matter, and every word typed must match.
  **Ctrl+F** (**⌘F** on macOS) moves to the search box; **Esc** empties it.
- **All coffees** narrows the list to one coffee, each shown with its number of roasts.
  Double-clicking a coffee in BeanCave's Green Beans tab, or **All 4 roasts →** on its record,
  opens the Roasts tab narrowed to that coffee. Selecting a coffee with a single click does not
  change the list. While the list shows one coffee, a chip names it — *☕ Caturra · 2025 · 4
  roasts* — in place of the menu, and its **✕** shows every coffee again. A coffee never
  roasted says so — *Guji 74110 has no roast yet* — with **Show all coffees** to leave it.
- The order menu offers **Most recent**, **Oldest first** and **Coffee A–Z**. In coffee order
  the headings name the coffee instead of the day, and each roast shows its charge weight and
  its roasted weight. The order is kept for next time; the search and the coffee filter are
  not.

Under the list, the count reads how many roasts are shown out of the total, with **Clear
filters** beside it while a search or a coffee filter is active.

Searching never changes the roast on the right: a roast the search hides stays on screen, and
selected, until you click another one.

Selecting one roast — or several at once — fills the right side. BeanCave opens on the roast
you are most likely to want rather than on the top row: whichever roast is currently loaded in
TilauScope, or failing that the one you had selected last time, or failing that your most
recent roast.

A selected roast opens under its name and the day it was roasted, with its process, crop year
and batch number, and five figures, each with what it means underneath:

| Figure | Underneath |
|---|---|
| **Roasted weight** | The weight loss, the charge weight it came from and, when the coffee has a [price](beancave.md#price-and-screen-size), what that green cost — hover it for the cost per roasted kg |
| **Roast time** | The [development](glossary.md#dtr--development-time-ratio) time, when first crack was marked |
| **Drop temperature** | The bean temperature at first crack |
| **Colour** | **Ground** and its colour category — or, without a ground reading, **Ground (est.)** with a **~** before the figure, or **Whole bean** on a roaster with no declared gap |
| **Energy** | The roast's total kWh, preheat and cooling included, and where the figure comes from; without a power meter, the roast alone, and the line says **Charge → Drop** — see [Energy](energy.md#after-the-roast); a **›** opens the roast's energy detail |

A figure that was never recorded reads **Not recorded**. With several roasts selected, the head
reads how many are compared, names each one in its curve's colour, and gives the roast time,
drop temperature and colour as a range with its spread. Colour is compared only when every roast
was measured the same way, all ground or all whole bean. **Clear** returns to the first of them,
on its own. Up to five roasts are drawn at once.

Beside the roast's name, **Open in Artisan** opens the roast in Artisan's own view for full
analysis, drawn with bean temperature, its [projection](glossary.md#projection) and its rate of
rise — see [Configuration](configuration.md#artisan-settings-tilauscope-keeps-fixed).
**Background** loads it as a comparison curve behind whatever is roasting or being reviewed next.
After them, two groups of icons hold the rest. Resting the pointer on an icon names it with a
line of help, and an icon is greyed while it cannot apply. The first group shares the roast:
**Label (PDF)**, **Print label** on the paired label printer, **Roast card (PNG)** and
**Curve image (PNG)** (see [Sharing a roast](#sharing-a-roast)), and **Publish to the library…**,
which puts the roast in the [Library](beancave.md#the-library) for other roasters. A dot on the
printer's icon gives its state — green when it is ready, amber when it needs a look (cover open,
labels running low), red when it cannot print — and its tooltip says why, or how many labels are
left. The second group is about the roast itself: **Record result…**, **Taste…** (see
[Tasting](#tasting)), **Planning**, **Dial-in**, **Data** and **Refresh list**. While several
roasts are compared, the sharing group is hidden.

!!! note
    **Planning** and **Dial-in** are about brewing the roast rather
    than reading it back — see [Filter coffee and espresso (Brew)](brew.md).

### Reading the curve

**Curve**, at the top of the card under the figures, shows the recorded curve — BT and ET, BT
alone for a machine without an air probe, or ET alone for one that roasts on its air probe —
drawn exactly as the roasting window draws it:
the same frame, the same phase grounds, the same milestone labels parked in rows above the
curve rather than sitting on it, and the same lever strips underneath. A roast reviewed is the
same picture as the roast that was driven. When a crack probe counted during the
roast, one tick per crack runs along the foot of the plot, exactly as in the roasting window — see
[Listening to the crack](the-window.md#listening-to-the-crack). **Statistics**, beside it, holds
the reading described under [Coach's Advice](#coachs-advice), **Plan** the page described under
[The roast and its plan](#the-roast-and-its-plan), and **Analysis** the one described
under [Profile analysis](#profile-analysis). At the right of that row, on
**Curve**, the full-screen button opens the curve on the whole window; the same button, or ESC,
closes it.

Under the card, three choices change what the curve shows, and are kept for next time:

- **View** — **Temperatures**, **Rate of rise** or **Both**: the bean and air temperatures,
  their [rate of rise](glossary.md#ror--rate-of-rise), or the two together.
- **Time range** — **Auto** fits the roast from charge to drop; **0–12 min** keeps the same
  scale from one roast to the next, so two roasts read alike at a glance; **Custom…** asks for
  a start and an end, and says so when the end is less than half a minute after the start.
- **Burner & air** — the strip of burner, air and drum settings under the curve: the settings
  that explain its shape, each change labelled with its new value.

With **two or more roasts** selected, **Time range** and **Burner & air** step aside — a
comparison is framed on its roasts — and **View** offers three ways to compare them instead:

- **Overlay** draws every roast on the same axes, each in its own colour.
- **Consistency** overlays the selected roasts on one reference, with a shaded band showing
  how much they spread — a tight band means the same coffee roasted the same way twice; a
  wide one flags what actually varied.
- **Aligned** stretches each roast so its milestones line up with the reference roast's, so
  the *shape* of a phase can be compared independent of how long it happened to run. No rate of
  rise is drawn in this view: stretching time would make the rate a figure about nothing.

With two or three roasts selected, the **Blend these roasts** icon also mixes them into a blend, to
print its label or to keep it — see [Saved blends](#saved-blends).

A comparison is drawn the way the roasting window draws a roast: the same frame, the same phase
grounds, the same milestone labels parked above the curves. The first roast selected holds the
chart — it keeps the bean colour, carries the phase grounds and the labelled milestones, and every
other roast is drawn against it in a colour of its own. Where those roasts reached each milestone
is marked on the time axis underneath, so a roast that dried later is seen rather than read.

Resting the pointer anywhere on the chart draws a crosshair, reads the bean temperature, air
temperature and rate of rise of the roast holding the chart, and dots every other roast at the
same instant in its own colour.

Under the curves, a **[gap strip](glossary.md#gap-strip)** measures each roast against the one holding the chart, from
charge to drop — each roast's own drop, so a roast dropped first ends there rather than trailing
into its cooling tray: the reference is the flat line through the middle, and everything else is how far
that roast ran from it, on a scale of its own so that a few degrees are visible rather than lost
against the temperature axis. Its right-hand figure says how wide the strip is.

Each roast is then named under the chart with the colour it is drawn in, how long it took, and how
its time split between drying, Maillard and development. A name that will not fit gives up its
split, then its time, so a roast is never drawn without being named.

![The curve card, single roast, all milestones labelled](assets/after-the-roast-8.2.png)

<!-- CAPTURE 8.2 [scene:cave_roast] — the Roasts tab, one roast selected in the list grouped by day: its name, date and five figures (Energy included) above the curve card on Curve, the roast drawn by the curve engine with its milestone labels in rows above the curve and the lever strips under it, View on Both and Burner & air on -->

![Consistency view on 3+ roasts of the same coffee](assets/after-the-roast-8.3.png)

<!-- CAPTURE 8.3 [scene:cave_consistency] — View on Consistency with 3+ roasts of the same coffee; the shaded spread band around the roast holding the chart, the gap strip under the curves, the roasts named below it, the pointer off the chart -->

![Aligned view
on the same set](assets/after-the-roast-8.4.png)

<!-- CAPTURE 8.4 [scene:cave_aligned] — View on Aligned with the same set, the list narrowed to that coffee with All coffees; the compared roasts' milestone marks sitting on the reference's rules, no rate of rise drawn -->


### Correcting the timeline afterward

A milestone is corrected here with the same gestures as on the roasting window: drag its label
sideways to move it, right-click the curve at a moment to add one that is missing — see
[Correcting a milestone](the-window.md#correcting-a-milestone) for what a drag follows and
where it is allowed to stop. One thing differs: this is a roast on file, so nothing is written
as you go. The correction is staged, and a pill above the curve names it — the milestone with
its time on file and its new time, or how many milestones were corrected — with **Save** to
write it into the roast file and **Undo** to put the milestones back as the file has them. A
milestone let go where it was, or brought back to its place, stages nothing, and a correction
left unsaved is dropped when another roast is shown.

![DRY END just moved on the curve, with the pill above it naming the correction, Undo and
Save](assets/after-the-roast-8.5.png)

<!-- CAPTURE 8.5 — the Roasts tab on Curve, View on Both, DRY END just dragged to a new instant
and released: the milestone at its new place, and above the plot the pill naming the correction
(DRY END old time → new time) with Undo and Save -->


### Reading back every sample

The **Data** icon opens a full, read-only table of everything recorded — every sample, every phase
metric — with a navigator down the side that jumps straight to any milestone. Time is shown
from when recording actually started, so the preheat before CHARGE can be read too. Nothing
here can be changed; it exists for a real, unhurried read of the roast, when the curve alone
does not answer the question.

The view stays open while you work in the roast list: selecting another roast shows that
roast in it, with the same filter and, where the roast has one, the same milestone selected —
so one point of the roast can be read across several roasts in a row.

![The Data view, navigator open, a milestone selected](assets/after-the-roast-8.7.png)

---

## Coach's Advice

**Statistics**, beside **Curve** in the Roasts tab, reads the finished roast, not the plan for it; the **Coach**
card in the roast review opens the same reading in the roasting window.

The page opens on what matters: the **one thing to look at**, or *Nothing stands out* when every
reading is within its range, and beside it what to do **next time**. When you have tasted the
roast, your cup decides that line, and the reading comes second. Under them, the three phases
with their duration, average rise and state, then weight loss, development ratio and the roast
level it was read as. **All figures and advice** opens the full sheet: every temperature, the
average rises, the accumulated heat, and each point the coach noted; **‹ Summary** comes back.

The roast level
it judges against is read from what the roast did — how long the bean developed and how hot it
left, the pair that sets the colour — corrected for your machine's own probe, never from the
colour measured afterwards. The advice opens by naming that level and the pair it was read
from; where the arrival lands closer to a neighbouring level than the roaster can resolve, both
are named, because a home machine's drop temperature is not a laboratory measurement.

The colour is the result of the roast, so a roast whose colour disagrees is a roast that cooked
badly, not a roast that belongs to another level. It is shown for what it is, with a category
name only when it was measured on ground beans, since that is the scale those names belong to.

The average figures of each phase are **average rises**: the degrees gained across a phase
divided by its length, from the turning point to the drop. They are not the rate of rise drawn
on the curve, which moves throughout each phase — a drying phase averaging 12°/min contains
readings well above and well below that.

Weight loss and
[DTR](glossary.md#dtr--development-time-ratio) are checked against sane ranges for that roast
level and the coffee's process — each with the tolerance its own measurement deserves, so a
ratio a tenth of a point over a limit, or a weight loss within a gram of the floor, is not
reported as a fault; each phase duration is checked against your own history of
this coffee where you have one, and against general guidance where you do not; drop
temperature and DTR are cross-checked to catch an under- or over-developed roast even when
either figure alone looks fine; and the rate of rise around
[first crack](glossary.md#fc--first-crack) is read for a stall, a crash or a flick. Only an
accident large enough to be visible on the curve is named, and only the most pronounced one,
with the time it happened — so you can go and look at that spot yourself.

!!! note
    This is a different reading from the **Judging the batch** plan shown before roasting
    (see [Preparing a roast](preparing-a-roast.md#judging-the-batch-before-it-starts)). That
    one works from the coffee and the plan; this one works from what was actually measured.

![Statistics: the one point to look at, the next change, the phases and three checks.](assets/after-the-roast-8.8.png)

<!-- CAPTURE 8.8 [scene:cave_stats] (image) — Statistics chosen beside Curve in the Roasts tab: the one point to look at, the next change, the phases and the three checks -->


---

## The roast and its plan

**Plan**, beside **Statistics** in the Roasts tab, draws one roast over the plan it
[kept at START](the-roast-plan.md#predictive-validation). Everything is given as values, the real
one and the planned one; the page gives no verdict, since you may leave the plan on purpose.

- **Two curves.** The bean temperature of the roast is the solid line, the planned one the dashed
  line. The legend, at the top right, names each with its own colour reading. The planned colour is
  a ground colour; a roast measured whole only shows the ground colour it would read, marked **~**.
- **Milestones.** A vertical dashed line marks charge, turning point, dry end, first crack and drop
  as the roast reached them, with the temperature and the time above it. The planned values are
  written beside the hollow points of the dashed line.
- **Burner and air.** Under the curves, each has its own strip: solid for the roast, dashed for the
  plan. At each milestone, the upper figure is the setting in place when the roast reached it, and
  the lower one is the planned setting. A change made just after a milestone counts for the next phase.

On a small window, scroll the page to reach the air strip. A milestone that was not marked is left out.

The page says so when there is nothing to draw: several roasts are selected, no plan was kept,
CHARGE or DROP is not marked, or the charge weight is more than 10 % away from the one the plan was
made for. Roasts recorded before TilauScope kept the plan have none, and it cannot be added later.

![The Plan page: the roast drawn over its plan, the real and planned values at each milestone, burner and air underneath.](assets/after-the-roast-8.22.png)

<!-- CAPTURE 8.22 [scene:cave_plan] (image) — Plan chosen in the Roasts tab: the roast over its plan, a dashed line at each milestone, both colours named in the legend, the burner and air strips -->

### On a tablet or a phone

In the Android, iPad and iPhone apps, open **BeanCave › Roasts** and touch a roast. When it kept a plan
that can be compared, **Curve / Plan** appears beside its name: **Plan** puts the same picture in the
curve's place. Tap it twice to open it full screen, and twice again to close it. On a phone, scroll or
open it full screen to see the burner and the air. Without such a plan, the choice does not appear.

![The Plan view of a roast on a tablet: the roast over its plan, with the real and planned values at each milestone.](assets/after-the-roast-8.23.png)

<!-- CAPTURE 8.23 [scene:tablet_plan] — BeanCave › Roasts on a tablet, a roast that kept its plan, Plan chosen beside its name -->

![The same Plan view on a phone.](assets/after-the-roast-8.24.png)

<!-- CAPTURE 8.24 [scene:phone_plan] — the same on a phone, in landscape -->

---

## The journal

**Journal**, beside **Plan** in the Roasts tab, follows one coffee from roast to roast, so
you can see what you have already tried. Select one roast: the page shows all the roasts of its
coffee, latest first. Roasts received from another roaster and simulated roasts are left out.

**Next roast**, at the top, gives the one change your latest tasting asks for, or invites you to
taste that roast first. Each roast below shows its date and batch, then two things:

- **Tried** — the change its plan carried, with the values before and after. The first roast of
  a coffee says so.
- **In the cup** — your verdict and what you ticked, or *Not tasted yet*.

A line marked **Suggested**, in grey, is what the tasting before asked for on a roast that has
no record of it: older roasts, and roasts started without the assistant. It tells you what was
advised, not what was done.

![The Journal page: the next roast at the top, then each roast of the coffee with what it tried and how it tasted.](assets/after-the-roast-8.8c.png)

<!-- CAPTURE 8.8c [scene:cave_journal] (image) — Journal chosen in the Roasts tab, four roasts of one coffee -->

---

## Profile analysis

Artisan's Analyzer fits a trend to the bean temperature and prints, in two text boxes over the
curve, how far the rate of rise strayed from it. **Analysis**, beside **Journal** in the
Roasts tab, takes its place — the Analyzer is no longer offered in the **Tools** menu. It runs
the same kind of reading on the roast selected, lays it out as a page, and names the passages
worth a look. It is computed only while the page is
open, one roast at a time — select a single roast; the page waits while you browse.

The row at the top holds the choices:

- **Reference** — what the measured [rate of rise](glossary.md#ror--rate-of-rise) is compared
  with: a [reference trend](glossary.md#reference-trend) fitted to the roast itself
  (quadratic, cubic or logarithmic), **Previous roast**, the latest earlier roast of the same
  coffee, or **★ Reference roast**, the coffee's [reference roast](glossary.md#reference-roast)
  when it has one and it is not the roast on screen. Both roasts are aligned on CHARGE and read
  up to whichever roast dropped first. Its name shows when the pointer rests on the choice.
- **Period** — from **dry end** to DROP, or from **two minutes before first crack** to DROP.
- **⚙ Settings** — where the trend is fitted from, if not from the start of the period, and
  the two thresholds under which small wobbles are merged: a duration and a deviation. They
  group noise; they are not quality limits. The rate of rise itself is smoothed as the curve
  settings say.

Beside **Summary**, a mark says whether CHARGE and DROP are both there; without them, or
without the dry-end or first-crack mark the period needs, the page says which one is missing and
offers to go back to the curve.

**Summary** puts the chart on the left: the measured rate of rise, the reference dashed, dry
end, first crack and DROP ruled across. On the right:

- **Three figures** — how close the bean temperature stayed to the reference (its root mean
  square deviation, in °C), the mean gap between the two rates of rise over the period, and the
  gap at first crack, shown in yellow when it reaches 2 °C/min. Resting the pointer on a figure
  says what it measures.
- **Segment** — the stretch of the period where the rate of rise stayed on one side of the
  reference: when it starts and ends, whether it ran above or below, its largest and mean
  deviation, and its swing, the change of largest deviation from the segment before. Click
  anywhere on the chart to read the segment under the pointer; it is shaded on the chart.
- **To examine** — the passages worth a look, numbered as on the chart. A
  [crash](glossary.md#crash) or a [flick](glossary.md#flick) is named only when the measured
  rate of rise itself dips or rises by at least 2 °C/min, on the side of the reference that
  confirms it; a passage that simply runs 2 °C/min slower or faster than the reference is
  named as such, with its phase; and a rate of rise that does not decline over the period is
  flagged. **Understand** opens what the passage usually indicates and what to check — the
  heat and air changes just before it, the first-crack mark — and every reading ends the same
  way: confirm it in the cup. Clicking a passage shades its segment on the chart.

**Expert** sets every reference side by side — the gap in bean temperature, its square, the
gap at first crack and the largest gaps each way — and gives the fitted equation, how well it
fits, the rate of rise at first crack and the overall slope of both rates of rise.

!!! note
    Being close to a reference describes the shape of the curve. On its own it does not predict
    the cup, and a passage named here is something to look at, not a fault. All the figures are
    in Celsius. They can differ slightly from Artisan's Analyzer, which works on the smoothed
    temperatures; this page fits the recorded ones.

<!-- CAPTURE 8.8a [scene:cave_analysis] — the Roasts tab on Analysis, one roast selected: Summary with the rate of rise against the quadratic reference on the left, the three figures, the selected segment and To examine on the right -->

![The Roasts tab on Analysis: the rate of rise against its reference, the three figures, the selected segment and the passages to examine.](assets/after-the-roast-8.8a.png)

---

## Weight, colour and notes

The result form — whether filled at DROP or reopened later — records roasted weight and any
defect weight, whole-bean and ground colour, free notes, and the burns visible on the beans.
Colour can be typed, judged by eye against named roast levels, or read from a colour meter
where one is paired: up to five readings of the same sample, averaged before they are saved (see
[Colour meter](hardware.md#colour-meter)).

Next to the roasted weight, the form shows the [weight loss](glossary.md#weight-loss) as soon as
the weight is typed, beside the loss to aim for and its range — the same aim the review uses,
built from this lot's moisture, the level the roast ran and its development. It turns green
inside the range and orange outside. A roast without first crack and drop marked has no level
to read, so only the loss itself is shown.

Sometimes Artisan already has a roasted weight it only guessed — for instance when the batch
size was taken from the background profile. The form then opens with the weight field empty
and that guess shown greyed inside it (*≈ 340*), a dashed outline and an **ESTIMATE** tag
reading *Weigh your beans and type the real weight.* The weight loss beside it is marked as
approximate and is not coloured against the aim. Typing the weight, or clicking the floating
scale reading (see [Bluetooth scale](hardware.md#bluetooth-scale)), replaces the estimate;
clearing the field brings it back. Saving without weighing keeps the estimate, still marked as
one, so the roast does not pass for weighed.

Across the top the form recalls which roast this is — the coffee, its batch number, and the
five figures the roast produced: total time, charge and drop temperature, development time
and DTR. Below that, the fields to fill sit on the left and the notes box on the right. On a
screen too short for the whole form, this middle part scrolls while the title and **⬥ Save
roast** stay in place; on a narrow screen the form opens inside it, with **⬥ Save roast** in
view.

Under the notes box, **Seen on the beans** offers two marks: **Tipping**, when the ends of the
beans are burnt dark, and **Scorching**, when their flat side carries dark patches — see
[tipping](glossary.md#tipping) and [scorching](glossary.md#scorching). Click one to mark it; it
lights up with a ✓, and a second click clears it. The marks are saved with the roast when the
form is confirmed — they are the same ones Artisan's own roast properties show — and a roast
reopened later comes back with its marks already set.

**Recording a colour is what closes the loop.** A roast with a colour on file becomes part of
what the next plan for that coffee learns from — see
[The roast plan](the-roast-plan.md#how-history-becomes-a-plan) for how. A roast left
without one simply does not teach the plan anything about drop temperature.

With an AI provider configured, **✦ AI Summary** writes a short account of the roast from its
recorded figures, and from the colour, the marks and the notes entered in the form — a starting
point for notes, not a replacement for judging the cup.
**What is sent** in the same panel shows the exact text the request would carry, cleaned as it
will be sent, along with a line naming what was taken out of it; reading it sends nothing.

The roast's label is printed from BeanCave once the form is saved: select the roast in the
Roasts tab. See [Labels and QR](labels-and-qr.md#what-each-label-carries).

<!-- CAPTURE 8.8b [scene:result] — the result form, two columns: weight and colour filled in on the left, notes written on the right, and Tipping marked (lit, with its ✓) under the Seen on the beans caption, below the notes box -->

![Roast result with weight, colour, notes and Tipping marked.](assets/after-the-roast-8.8b.png)

<!-- CAPTURE 8.9 — the result form reopened from the Record result… icon on an older roast, batch and metrics shown across the top -->

![The result form reopened from the Record result… icon on an older roast, batch and metrics shown across the top.](assets/after-the-roast-8.9.png)

<!-- CAPTURE 8.10 — the AI Summary panel docked beside the result form -->

![The AI Summary panel docked beside the result form.](assets/after-the-roast-8.10.png)


---

## Tasting

A roast is judged in the cup, once it has rested. When a roast in the Roasts tab has rested
long enough, a line under its figures asks *Rested and ready — how did it taste?* with
**Taste…**; the **Taste…** icon opens the same form at any time.

The form asks one question per block. First *Would you roast it the same way again?* —
**👍 Yes**, **🤏 Almost** or **👎 No**. When the coffee has an
[intention](beancave.md#the-bean-record), the next block asks whether the cup brought it out —
*Did it bring out its sweetness?*, for instance — **Yes**, **Partly** or **No**. Then *What did
you taste?*: **🎡 Flavors** opens the flavour wheel to pick the notes found in the cup; those the
coffee announced turn green with a ✓, and a line under them lists the announced notes and counts
how many were found. Notes are matched on their name in the wheel. Last, what was off, if
anything, among six tastes in plain words, and a free note. As you tick, a **Next time** line
names the one change it asks of the next roast of the same coffee:

| What was off | Next time |
|---|---|
| **Burnt** | Charge 3 °C cooler |
| **Bitter, smoky** | Burner one notch lower before first crack |
| **Flat, papery** | Burner one notch higher before first crack |
| **Bready, dull** | Start with the burner one notch higher |
| **Grassy, raw** | Let it develop 20 s longer after first crack |
| **Sour, thin** | Drop 2 °C later |

A notch is 5 % of burner. With several tastes ticked, the first in this list decides: one change
at a time, judged on the next roast. Once saved, the line under the roast recalls what you said —
*Tasted: 🤏 Almost · Flat, papery · 🎯 Sweetness: partly · Found 2 of 4 notes* — with **Edit** to change it.
The intention and the notes found change nothing in the next plan.

The next plan of that coffee makes the change; see
[The roast plan](the-roast-plan.md#which-previous-roasts-count). Only the tasting of the coffee's
**most recent** roast counts: once you have roasted it again, the older tasting has done its job.
When that roast is [excluded from learning](#repairing-incomplete-roast-files), its tasting changes nothing.

Cupping scores and Artisan's own cupping tools, reached from **Open in Artisan**, are untouched.

### Marking the reference roast

A roast you answered **👍 Yes** for can become the coffee's
[reference roast](glossary.md#reference-roast): the roast the next plans of that coffee start
from. So can a [shared roast](glossary.md#shared-roast) your plan learns from, without a tasting
of yours — see [Sharing a coffee](beancave.md#what-a-shared-roast-is). A grey **☆** offers it, at the end of the tasting line under the roast and, in the tasting
form, at the end of the *Yes · Almost · No* row once *Yes* is chosen. Click it: it turns into a
yellow **★**, and the roast is the reference. Click the ★ again to remove it.

A coffee has one reference. Marking another roast asks first — *Replace the reference roast of
2 Sep (#41) with this one?* — and nothing changes if you cancel. Changing the tasting of the
reference to *Almost* or *No* later stops the plan from using it, and the coffee's record says
why; the Roasts list and the Analysis no longer show it as the reference. The ★ stays on it, in
the tasting line and the tasting form, so you can still remove it. Deleting the reference's roast
file removes the ★: BeanCave finds it gone the next time it reads the roast folder. A folder it
cannot reach (a disconnected disk) removes nothing. How the plan uses the reference is in
[The roast plan](the-roast-plan.md#which-previous-roasts-count).

<!-- CAPTURE 8.18 [scene:cave_reference_tasting] — the tasting line of a roast tasted Yes that is its coffee's reference: the
yellow ★ at the end of the line, its tooltip "Reference roast — click to remove" shown; the
roast list beside it with the ★ before that roast's batch number. -->

![The tasting line of the reference roast with its yellow ★ and tooltip, the roast list marking it with a ★.](assets/after-the-roast-8.18.png)

<!-- CAPTURE 8.16 [scene:tasting_form] — the tasting form on a rested roast: Almost chosen, Flat, papery ticked, the Next time card showing "Burner one notch higher before first crack". -->

![The tasting form with Almost chosen, Flat, papery ticked and the Next time card.](assets/after-the-roast-8.16.png)

---

## Saved blends

A blend here is two or three of your roasts mixed after roasting. Select them together in the
**Roasts** tab, open the **Blend these roasts** icon, set the shares and press **Save**. The label
and its window are described in [The blend label](labels-and-qr.md#the-blend-label).

Above the list, **Roasts** and **Blends** choose what the tab shows. On **Blends**, each blend
shows its shares as a small bar, its coffees, the day it was last made and the verdict of its last
tasting. The search looks for a blend by its name or by one of its coffees.

<!-- CAPTURE 8.20 [scene:cave_blends] — the Roasts tab on Blends: two saved blends in the list, Morning espresso
     shown with its bar at 60 / 40, its tasting, its two roasts with their colour, its label, Made 2 times. -->

![The Blends side of the Roasts tab: the saved blends on the left; the blend shown on the right with its split, how it tasted, its roasts, its label and each time it was made.](assets/after-the-roast-8.20.png)

A blend keeps its recipe — the coffees, the colour of their roasts and the shares — and every time
you made it, with the roasts used that day. Select one of those times to read it back.

- **Make it again** proposes the recipe with your present roasts: for each coffee, the latest roast
  whose colour is within 5 points of the recipe's. When none is, it takes the latest roast of that
  coffee with no measured colour, marked **no colour**. Select a roast to choose another one, change
  the shares if needed, then save. The new shares become the recipe's, and the earlier mixes stay as
  they were. When a coffee has no roast left, choose another roast in its place.
- **Taste…** asks whether you would make the blend again, what you tasted and any note. The tasting
  belongs to that one mix, and never changes the roast plan of its coffees.
- **Print label** prints one label of the mix shown, even when its roasts are no longer in the list.
- The pen renames the blend. The bin deletes it with its tastings; the roasts stay.

Blends are kept in the bean library, so they follow it in a backup or a move to another computer.

In the Android, iPad and iPhone apps, the same two choices sit above the list in **BeanCave ›
Roasts**. Swipe a blend in the list to delete it. When you bring the computer's BeanCave into an
app, the blends of the two are put together: neither side's are lost. A blend deleted on one side
only can therefore come back.

<!-- CAPTURE 8.21 [scene:tablet_blend_saved] — BeanCave › Roasts › Blends on a tablet: one blend in the list, its bar at
     60 / 40, its tasting, its roasts, its label, Made once. -->

![A saved blend on a tablet: its split, how it tasted, its roasts, its label and the day it was made.](assets/after-the-roast-8.21.png)

## Sharing a roast

The **Roast card (PNG)** icon exports the selected roast as a **3200 × 1800 landscape PNG**, to share or keep.
Across the top: the coffee's identity, date and roaster, then three columns of figures —
total duration, development time and share, and how much the bean temperature rose during development;
green and roasted weights and weight loss; measured colour (ground or whole bean), energy used,
and the ambient temperature, humidity and pressure measured during the roast.
The curve shows bean temperature, air temperature and [rate of rise](glossary.md#ror--rate-of-rise)
from charge to drop, with charge, turning point, dry end, first crack and drop labelled
and the peak rate of rise marked. Under it, a phase bar gives drying, Maillard and development
their durations and shares of the roast, then each setting played on the machine (burner, air,
drum…) is drawn on the same time axis, in the colours and names of your event sliders.
The **Key moments** column on the right lists the milestones and every settings change from charge
to drop, with bean temperature and rate of rise at that moment; settings put in place with the charge
count as starting values, and a setting moved several times within a few seconds keeps its last value.
When the column cannot hold every change, drum, damper and then air changes are left out before burner changes.
Missing milestones are left out; figures that were not recorded show a dash, and ambient
conditions are left out when no reading was taken. A roast without charge or drop exports
its figures with **Charge or drop not marked** in place of the curve.

This is the roast's counterpart to the bean record's own card
(see [BeanCave](beancave.md#sharing-and-printing)).
The **Curve image (PNG)** icon is simpler: a plain image of the curve exactly as it is displayed, crack ticks included, with the roast's summary cards (weight, time, drop temperature, colour, energy) above it.

<!-- CAPTURE 8.19 [scene:roast_export] — Roast card (PNG) of a completed roast: key figures, the curve with its milestones and settings lanes, the Key moments column. -->

![An exported roast card: key figures, the curve with its milestones and the settings played, and the key moments.](assets/after-the-roast-8.19.png)


Scanning a roast's printed label or QR opens a different, read-only **roast card**: title,
date, a small curve with its milestones, weight and loss, colour and
[DTR](glossary.md#dtr--development-time-ratio), key times, tasting notes if present, and a
link back to the source coffee. See [Labels and QR](labels-and-qr.md) for printing and
scanning; this is what scanning a roast actually shows.

<!-- CAPTURE 8.11 [scene:card] — The read-only roast card a scanned label or QR opens: title, roast date, the small curve with its milestones, weights and loss, colour, DTR and key times. -->

![The read-only roast card opened by scanning a roast's label or QR.](assets/after-the-roast-8.11.png)

---

## Repairing incomplete roast files

**Repair ALogs**, opened from **TilauScope → Roast Profile Maintenance…**, lists every roast
file with a completeness mark — missing its coffee link, or missing a field the plan or the
record relies on (weights, density, moisture, colour, ambient conditions). Selecting one opens
it for editing directly. The **All / To complete / To review** filter above the list narrows it
to the files missing something, or to those marked **⚑** for a
[recording fault](#recording-faults).

A file marked **⛔ damaged** cannot serve the roast plan: it cannot be read, a milestone points
past the recorded curve, or fewer than 11 samples lie between CHARGE and DROP. While it stays in
the roast folder, the plan for its coffee cannot be built. Selecting it shows a red banner naming
the defect; move the file out of the roast folder. The summary above the list counts damaged files
alongside incomplete ones.

The window opens on its full list straight away. Should the reading take longer — a very
large folder, or one on a slow network drive — the list fills in as it goes and a progress
bar appears with a **Cancel** button: the files already listed stay usable, and **Scan
again** picks the reading back up.

BeanCave keeps how many roasts and how much weight each green coffee has behind it — the
figures shown in [BeanCave's catalogue](beancave.md#the-catalogue) — in step with the roast
folder on its own: a roast saved, or a file copied into the folder, counts as soon as BeanCave
reads the folder again. A folder holding no roast of any coffee in the library — a new empty
folder, or a cloud folder whose files are not downloaded yet — leaves the figures as they were.
**Update Roast Counts**, above the list, reads every file of the folder in full and recomputes
those figures on demand.

**Complete from bean** fills only the fields still empty, from the coffee chosen under
**Green bean** — nothing already filled is touched; it stays grey until a coffee is chosen.
**Record** links the roast to the coffee chosen under **Green bean**, validates and writes the file, and
keeps the same roast selected so you can check what was saved. The file takes the name Artisan
would give it — the title followed by the roast date and time, previewed under **→ NEW FILENAME**.
A roast without a readable date keeps the date and time already in its name. If the system refuses
the rename (file locked, cloud sync in progress), the repair is still saved under the previous name
and a message says so. **Next incomplete ▸** moves on
to the following file needing attention, so a backlog of half-finished roasts can be cleared
in one pass rather than one file open at a time.

!!! note
    A file is only rewritten to disk when **Record** is pressed. Browsing the list, or
    closing without pressing it, changes nothing.

**Plan learning** is set here too, per file, at the top of the editing panel — three states
rather than a switch:

| State | What it means | Does the plan learn from it? |
|---|---|---|
| **✓ Admitted** | You opened this roast, checked it, and it is sound. | Yes |
| **– Not reviewed** | No decision recorded. Every file starts here. | Yes |
| **🚫 Excluded** | You judged this roast unfit to teach anything. | No |

Only **Excluded** keeps a roast out of the history. **Admitted** does not make the plan trust
it more — it records that *you* looked, so a long list shows at a glance what has been vetted
and what has merely never been opened. An imperfect roast still teaches something, which is why
*Not reviewed* is learned from.

The state is written to the file the moment you press it, without **Record**, and the list marks
it: ✅ for admitted, 🚫 for excluded, nothing for not reviewed. Browsing the list never changes a
state — only pressing a button does.

<!-- CAPTURE 8.15 [scene:repair_learning] — the Repair ALogs editor pane, PLAN LEARNING segmented control visible with
"– Not reviewed" selected, beside the file list. -->

![The PLAN LEARNING control on Not reviewed, the file list showing an admitted and an excluded roast.](assets/after-the-roast-8.15.png)

The 🚫 switch shown right after DROP sets the same **Excluded** state.

### Recording faults

Some files carry a fault of the software or of an instrument rather than of the roast itself.
The list marks them **⚑** followed by the number of faults found, and **To review** shows only
them. Selecting one shows a card per fault above **PLAN LEARNING**, the most serious first; the
first card that can be acted on carries the highlighted button.

| Card | What it means | What to do |
|---|---|---|
| **Devices do not match this roast** | A channel holds readings its device cannot produce — a burner channel reading temperatures, an ambient probe reading pressure. A change in device numbering left the roast pointing at the wrong devices. | **Open this roast** closes the window and loads the roast; in **Devices**, choose **Change device** for that channel, then save. Refused while monitoring is on, since opening a roast replaces the live curve. |
| **Preheat burner commands missing** | The preheat control ran, but its burner commands never reached the file, so its [hold power](glossary.md#hold-power) cannot be learned from this roast. The burner channel recorded them. | **Rebuild n commands** writes them back from that channel. |
| **Same roast saved twice** | Another file has the same start time, so the plan counts the roast twice. | **Show the other file**, then set one copy to **Excluded**. |
| **Power meter incomplete** | The meter recorded nothing, fell silent for three minutes or more, or read no heating during the roast. The energy figures of this roast are incomplete. | Nothing: it is for information. |
| **Bean temperature gaps** | Five readings or more are missing between CHARGE and DROP, or a gap lasts longer than 10 s. | If the curve is unusable, set the roast to **Excluded**. |
| **Milestones out of order** | DRY END sits before the [turning point](glossary.md#tp--turning-point), FIRST CRACK before DRY END, or FIRST CRACK after DROP: the phase durations read from this roast are wrong. | **Open this roast**, move the marks, then save. |
| **Bean probe jumps** | The rate of rise goes above 40 °C/min or below −20 °C/min: the probe reading jumped. | If the curve is unusable, set the roast to **Excluded**. |
| **Coffee link broken** | The roast points to a coffee that is no longer in BeanCave. | Choose the coffee under **Green bean**, press **Relink to the selected coffee**, then **Record**. |
| **Simulated roast** | Recorded by the simulator, never used for learning. | Nothing. |

Rebuilt commands are written to the file at once, like the plan-learning state; a green card then
offers **Undo**, which removes exactly those commands and nothing else.

A device that was already wrong while the roast was being recorded leaves readings that match it:
such a roast cannot be told apart from a sound one, and is not marked.

<!-- CAPTURE 8.13 [scene:repair_list] — Repair ALogs, the file list with the All / To complete / To review filter,
To review selected, rows marked ⚑ with their count, and the card of a roast whose devices no longer match. -->

![Roast Profile Maintenance on To review: rows marked with their fault count, and the card of a roast whose devices no longer match.](assets/after-the-roast-8.13.png)

<!-- CAPTURE 8.17 [scene:repair_faults] — Repair ALogs editor pane on a file with a preheat fault: the "Preheat burner
commands missing" card with Rebuild 3 commands highlighted above PLAN LEARNING, and a "Same roast
saved twice" card below it. -->

![Fault cards of a roast: preheat burner commands missing with Rebuild 3 commands, and the same roast saved twice.](assets/after-the-roast-8.17.png)

<!-- CAPTURE 8.14 [scene:repair_complete] — Roast Profile Maintenance editor pane on an incomplete roast: a coffee chosen under
Green bean, Complete from bean about to be used, the empty fields outlined; Record, Next incomplete ▸
and Close below the fields. -->

![The editor pane of an incomplete roast, its coffee chosen under Green bean, before Complete from bean.](assets/after-the-roast-8.14.png)

---

## Next

- What happens at DROP itself: see [The guided roast](the-guided-roast.md#after-the-drop).
- How a recorded colour changes the next plan: see [The roast plan](the-roast-plan.md).
- Printing or scanning a roast: see [Labels and QR](labels-and-qr.md).
- A roast saved remotely, from a phone, still needs its weight and colour completed here: see
  [Piloting from a phone](phone-piloting.md).
- Brewing this coffee: see [Filter coffee and espresso (Brew)](brew.md).
- Any unfamiliar term: see the [Glossary](glossary.md).
