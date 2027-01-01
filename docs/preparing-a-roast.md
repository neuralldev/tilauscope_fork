# Preparing a roast

!!! abstract "Artisan does / TilauScope adds"
    **Artisan does** — offers a roast properties dialog where every field is typed in by
    hand, and a PID whose setpoint is set manually before each batch.

    **TilauScope adds** — a preparation sheet that already knows which coffee is being
    roasted, reads the batch weight off the scale, judges the batch before it starts, and
    starts preheating on its own. Nothing is written to the roast until the sheet is
    confirmed.

Selecting a bean in **BeanCave** and choosing **Roast** opens **ROAST SETUP**, a sheet in
four tabs. **Plan**, beside it on the bean record, opens the same sheet straight on its
**ⓘ PLAN** tab — to see what a batch would look like without roasting it, since opening the
sheet commits to nothing: preheating only starts with the roast. Everything below lives there,
unless stated otherwise.

On a screen too short for the whole sheet, such as a small laptop, the tabs scroll while the
title and the **Cancel** and **⬥ Start Roast** buttons stay in view.

---

## The bean and the batch

The **⬥ ROAST** tab opens with the coffee itself: name, origin, farm, process, variety,
altitude, SCA score — pulled from its BeanCave record, so the coffee about to be roasted can
be checked at a glance without going back to the database.

**Roast title** is pre-filled from the bean name, process and harvest year, and remains
editable.

**Batch** shows the number this roast *will* receive, and a **track batches** checkbox turns
numbering on without opening Artisan's own batch dialog.

!!! note
    The batch number shown is a forecast. It is only consumed at [DROP](glossary.md#drop),
    so opening and closing the sheet, or abandoning a roast, never burns a number.

A numbered roast carries its number at the head of its file name: *#44_Guji_26-12-23_1534*. A
roast without a number has no prefix at all.

**Batch mode**, off each time the sheet opens, is for several roasts of the same coffee in a row.
Each roast is then saved by itself, and the next one goes back to preheating without this sheet.
Batch mode numbers its roasts, so it turns **track batches** on and keeps it on; the box stays
ticked for the roasts that follow, until you untick it. See
[Several batches in a row](the-guided-roast.md#several-batches-in-a-row).

**Green weight** drives everything downstream — the roast plan, the stock count, the
[weight loss](glossary.md#weight-loss) figure. It opens on the weight of the last batch of this
coffee, marked *last batch*, since a bag is usually worked through at one batch size. That
figure is a proposal: **Start Roast** stays disabled until the batch has been weighed on the
scale or the weight typed in, because a roast planned on last week's weight produces a wrong
plan and a meaningless yield.

Ticking **Decrease bean stock by this weight after OK** takes the batch out of the bag's
stock in BeanCave, with no second entry. In batch mode, every new batch takes the same
weight out when its preheat starts. If BeanCave is open at that moment, it reloads to show the new
stock, and an edit not yet saved in its form is lost.

**↺ Rebuild from bean** regenerates the descriptive bean text that Artisan stores in the
roast file, straight from the BeanCave record.

<!-- CAPTURE 5.1 [scene:setup_batch] — the ⬥ ROAST tab filled in, Batch mode on: the number the roast will receive, track batches ticked, the green weight confirmed -->

![The ROAST tab, filled in, with Batch mode on and the number the roast will receive.](assets/preparing-a-roast-5.1.png)

![the Batch block, checked and unchecked.](assets/preparing-a-roast-5.2.png)

### Weighing from the scale

With a [Bluetooth scale](hardware.md#bluetooth-scale) paired, a **⚖ SCALE** window floats beside the sheet showing live weight.
Clicking the value writes it into **Green weight**; double-clicking it tares the scale. No
retyping, and no leaving the sheet.

If a weight has already been entered by hand, TilauScope asks **Replace Weight?** first,
rather than silently overwriting it.

The line under the value says what the scale is doing: *tap to use* when a reading is live,
*connecting…* while the link is being established, *disconnected* when it is lost, and
*no scale — tap to retry* when it could not be reached. A scale that has gone idle is asked
again for about a minute; tapping the empty value asks once more. The scale stays connected
after the sheet is confirmed, so it is still live at the end of the roast.

![the ⚖ SCALE window beside the sheet, showing a live value](assets/preparing-a-roast-5.3.png)

---

## What the coffee and the room are doing

The **⚙ OPTIONS** tab holds *Physical properties*: [density](glossary.md#density),
[moisture](glossary.md#moisture-content) and green bean temperature, pre-filled from the
BeanCave record where they are known. These three feed the roast plan directly and shape the
projected drying time — a humid, dense coffee does not dry like a dry, light one. Left empty, the
density counts as an average bean, 700 g/L. The coffee's
[screen size](glossary.md#screen-size), when the record has one, is written into the roast's
properties at the same time; it is kept with the roast and does not change the plan.

With a [moisture & density meter](hardware.md#moisture--density-meter) paired and its key set, a
**MOISTURE & DENSITY** window floats beside the sheet, under the scale. Fill the meter with green
beans and measure on it: the window fills with the moisture, density and bean temperature, and a
tap on it writes all three into *Physical properties*. A value a field cannot hold is left out and
said so, and values already there are replaced after one confirmation.

With an ambient probe configured, a **🌡 AMBIENT** window floats beside the sheet with live
room temperature, humidity and pressure, and those readings are stored in the roast file
when the sheet is confirmed. The day's conditions are recorded and accounted for without
being typed in, and the plan is redrawn when the room changes.

The window shows only what the probe reads now. A room changes from one day to the next, so no
past reading is kept: when the probe gives no reading, the window says why and names what the
plan uses instead, for example *Plan uses 20 °C and sea-level pressure*.

| The window says | Because |
|---|---|
| *waiting for probe* | The window has just opened; the probe has not been read yet. |
| *connected* | The probe answers but gives no reading yet, or its readings stopped for a few seconds. |
| *live* | The probe reads the room. |
| *offline* | The probe is switched off or out of reach. |
| *no sensor* | The probe answers, but without its room sensor: a struck-through chip takes the place of the readings. |

Without a reading, the room can be noted from any thermometer and hygrometer on the bench, in the
roast's properties.

Without an ambient probe, a **☂ WEATHER** window takes its place. It does nothing until it is
tapped: **Tap for local weather** reads the temperature, humidity, pressure and altitude of your town
online — after asking, the first time, since finding your town means handing your internet
address to a lookup service abroad (see [Configuration](configuration.md#privacy)). **I'll type
it** offers the three values to fill in by hand instead; a typed altitude is remembered for the
next roasts. Online weather reads the temperature **outside**, which in winter can be far from
the room's — type the room's own figure when the two differ.

The **air pressure** of the place you roast in matters for the plan, a little: thinner air
carries less heat. The plan nudges its reference charge temperature, burner and airflow for
it, and expects first crack slightly earlier — about 0.5 °C lower at 1,500 m, 0.9 °C at 2,500 m.
Values learned from your own roasts already carry your location and are not corrected again.
The plan takes the pressure from the probe or the weather; without one it works the pressure
out from the altitude — from the probe, the weather or the typed value, otherwise from Artisan's
own altitude setting — and assumes sea level when none of them has one. Under each reading the
card says which it is, for example *Plan uses 18 °C and about 846 hPa, worked out from 1500 m*.
The altitude where the
coffee was **grown** is a different figure: it only stands in for the bean's density, see
[The roast plan](the-roast-plan.md).

<!-- CAPTURE 5.17 [scene:setup_weather] — the ☂ WEATHER window beside the sheet (no ambient probe configured): once
before the tap (*Tap for local weather*), once with a reading (temperature, humidity, altitude,
town and time). CAPTURE 5.18 [scene:setup_ambient_no_sensor] — the 🌡 AMBIENT window with a probe that answers
without its room sensor: the struck-through chip, *no sensor* and what the plan uses. -->

![The WEATHER window before a tap, and with a reading.](assets/preparing-a-roast-5.17.png)

![The AMBIENT window with a probe that has no room sensor.](assets/preparing-a-roast-5.18.png)

Room **temperature** matters more here than it looks: the beans start at it, and ten degrees
between a winter morning and a summer afternoon is worth roughly twenty seconds of drying on a
400 g batch. The plan accounts for it. Room **humidity** is recorded but does not change the
plan — it acts on green coffee in storage, not on the roast in progress.

**Target roast profile** sets the [Agtron](glossary.md#agtron) level being aimed for. It
drives the roast plan and the roadmap on the PLAN tab, where the same choice can be made.

![the ⚖ SCALE window beside the sheet, showing a live value](assets/preparing-a-roast-5.5.png)
![AMBIENT window showing live readings](assets/preparing-a-roast-5.6.png)

---

## Saying what the coffee is for

The **⚙ OPTIONS** tab opens on **Roast intent**, above the target profile, because it decides
what that profile has to serve.

**What is this coffee for?** — *Filter*, *[Omni](glossary.md#omni)* or *Espresso*. It is the
one thing here you choose; everything else on the card is read for you. The choice sets the
development time: filter the shortest, espresso the longest, omni between the two. The gap is a
handful of seconds, which is enough to be tasted, and it carries through to the drop temperature
and to the [weight loss](glossary.md#weight-loss) to aim for. Your choice is remembered for this
coffee, and a coffee with no choice yet starts from the last one you made. The same choice sits
on the PLAN tab and in the [guided assistant](the-guided-roast.md#the-panel) — one setting,
three places to set it.

The roast keeps what it was roasted for when it is prepared here with a roast level, at the Guided
and the Expert level alike, and the
[rest calendar](brew.md#when-a-coffee-is-ready) rests it for that: filter, espresso, or both for
omni.

**Bean family** states what TilauScope read from the coffee's variety and what it did with it —
for example *Bourbon — takes a slower roast (−4 °C on the charge)*. When the record names no
variety, or names one that is not placed in a [family](glossary.md#bean-family), it says *not
known — using the standard pace* and the charge is exactly what it would have been before. The
line is there so the adjustment is visible rather than silently applied.

When you tasted the last roast of this coffee and something was off, a second line recalls it
with the change the plan made — for example *💡 Last taste: Flat, papery — Keep the burner one
notch higher after first crack (70 → 75 %)*. See [Tasting](after-the-roast.md#tasting).

## Judging the batch before it starts

The **ⓘ PLAN** tab shows the roast before it happens. Three choices stay at the top while the
rest scrolls: the **green weight** — tap it to take the scale's reading; it says whether the
weight was *weighed on the scale*, *entered by hand* or is still the *last batch* proposal —,
**What is this coffee for?**, and the **roast level**. They are the same settings as on the other
tabs: changing one here changes it there.

### Choosing a roasting style

On a roaster that offers it — today the Skywalker V2 — a fourth choice, **Roasting style**, sets how
the burner and the air share the work:

- **Usual** — the burner leads the roast up to first crack.
- **Modern style** — a strong start, burner at 80 % and air at 40 %. From dry end the burner steps
  down while the air opens, and before first crack the air is above the burner. The roast ends with
  the air at 80 %. *Very Light* and *Light* end with the burner at 40 % and are dropped soon after first
  crack, about 45 seconds; *Medium Light* keeps the development of the usual plan and ends with the
  burner at 45 %.

Modern style is for batches **up to 350 g** and for the *Very Light*, *Light* and *Medium Light*
[levels](glossary.md#roast-level). Outside these limits its tile is greyed and says which one is
passed. If the weight or the level changes after Modern style was chosen, the plan goes back to Usual
and a line under the roadmap says why.

The roadmap, the PDF, the plan's alarms, the guided assistant and AUTO all follow the style chosen.
The choice holds **for this roast, or for the whole series in batch mode**; the next roast starts on
Usual again.

A roast made in Modern style **does not change your usual plans**: it is saved as excluded from
learning, and a line under the roadmap recalls it.

The Android, iPad and iPhone apps offer the same choice on the **Plan** tab of their Roast Setup.
With BeanCave alone, without TilauScope's roasting window, the choice is not shown.

<!-- CAPTURE 5.20 [scene:setup_style] — the ⓘ PLAN tab, 340 g, Light, Modern style chosen: the two tiles, the roadmap and the line saying the usual plans do not change -->

![The PLAN tab with Modern style chosen](assets/preparing-a-roast-5.20.png)

### Reading the roadmap

**Roadmap** is the plan in four lines — CHARGE, DRY END, FC START and DROP — each with its bean
temperature, the time it should arrive and the burner, air and drum settings to have in place
as the roast reaches it. A last line gives the [weight loss](glossary.md#weight-loss) to aim for
after cooling and what the batch should then weigh on the scale. The charge line comes first
because it is the first figure you act on: it is the temperature to preheat to, whether you let
TilauPID do it or heat by hand.

Under the roadmap, one line says what the plan rests on — *Based on 4 roasts of this coffee*,
or, for a coffee never roasted, that the plan starts from its characteristics and is worth
adjusting after tasting. A single earlier roast is too few to learn from: the plan then also
starts from the coffee's characteristics, and the line says so. When you tasted the last roast and something was off, the change the
plan made for it is recalled there too.

When the coffee has a [reference roast](glossary.md#reference-roast), the line is framed in
yellow and names it — *★ Based on your reference roast of 12 Sep (#44).* — adding, when it
applies, that the change asked by the last tasting is not applied because going back to the
reference is the correction, or that it is applied on top — when the last roast was planned from
the reference, or is the reference itself with something noted off. A new harvest without a
reference of its own says *Timings and temperatures from the 2025 crop's reference roast (#31),
until this crop has roasts of its own*: the burner still follows the new lot. When the reference cannot serve this batch, a grey ☆ line says
why — *it was 250 g and this batch is 400 g*, *it was roasted Light and this roast is Medium*,
*it was not tasted Yes*, *its tasting was not found*, *it is excluded from learning*, *its roast
file was not found* — followed by what the plan rests on instead.

**📌 Pin** sets the current plan aside so it can be compared with another: pin it, then change
the weight, the use or the level, and the roadmap becomes a table of both plans side by side with
what moved — later first crack, longer development, a lighter batch after cooling. **Unpin**
returns to the single roadmap.

**📄 PDF** saves the plan as a document to keep at hand during the roast, with the full detail
described in [The roast plan](the-roast-plan.md). With a plan pinned, the PDF opens with a
comparison page of the two. The plan's alarm set is saved beside it, to load later from the
alarm editor.

At the [Expert](getting-started.md#guided-or-expert) level, **Load the plan's alarms at start**
replaces your current alarms with the plan's when the roast starts. It is off by default,
because it overwrites alarms you may have written yourself.

Below the plan:

**Green signals** flags whatever is outside the norm in this coffee or this batch size, and
what it implies for the roast.

**Load & setup** shows whether the batch suits the machine, with a fill bar for under- and
overloading.

**Phase cheat-sheet (RoR)** gives the [RoR](glossary.md#ror--rate-of-rise) bands worth
holding in each phase, available before the roast rather than discovered during it.

**STRATEGY** condenses the whole thing into one sentence for this coffee, on this machine, at
this target.

<!-- CAPTURE 5.7 [scene:setup_plan] — the ⓘ PLAN tab: weight weighed on the scale,
Omni, Medium; the roadmap and the confidence line visible. CAPTURE 5.8 [scene:setup_compare] — the same tab with a
plan pinned (Filter) and Espresso chosen, showing the comparison table. -->

![The PLAN tab with its roadmap](assets/preparing-a-roast-5.7.png)

![The PLAN tab comparing a pinned plan with the current one](assets/preparing-a-roast-5.8.png)

---

## Automating the start

The **⚙ MORE OPTIONS** tab decides what happens without being asked.

**Enable TilauPID at start of roast**, with its **Target temp**, starts preheating the moment
START is pressed — see [Preheating: TilauPID](#preheating-tilaupid) below for what it then
does. **Input: BT / ET** chooses whether preheating aims at bean temperature or at air
temperature; it is not offered for a machine without an air probe, where preheating always aims
at bean temperature. When a roast plan is selected, its charge temperature fills this setpoint
automatically and is also applied to the SV slider — until you type a setpoint of your own.
From then on the field is yours: the plan stops replacing it and states its own figure beside
it instead, as *Plan recommends 186 °C*, with **use** to go back to it in one click. The
recommendation only appears while the two differ.
During preheating, the joined **PID ON / PID OFF** control in the graph toolbar lets you
temporarily enable or disable TilauPID; it disappears once CHARGE is marked.
**PID ON** aims at the charge temperature of the roast's plan, unless you have moved the SV
slider yourself during this roast: your own value is then kept. When TilauPID was enabled in
Roast Setup, or when no plan is being followed, it aims at the SV slider.
Choosing **PID OFF** also removes TilauPID from the preheating status immediately.

START also sets the air for the preheat: **20 %**, or **40 %** for a roast in
[Modern style](#choosing-a-roasting-style). It replaces the air set before START; it can be moved
freely afterwards. The plan gives its own air
values from CHARGE on. The Android, iPad and iPhone apps do the
same. The air is left as it is when a past roast is replayed or followed and, on the computer, when
no roaster is chosen or when the roaster is a fluid bed, whose air carries the beans.

Under *Roast automation*, four milestones can be marked automatically. The boxes start from the
defaults set in [Configuration → DETECTION](configuration.md#-detection--how-milestones-get-marked-automatically)
and hold **for this roast, or for the whole series in batch mode**: a box that differs from its default carries a yellow **changed**
tag, and every box goes back to its default when the roast, or the series, is stopped after Charge, or when
monitoring is switched off. Quitting the application never keeps such a choice as a default.

<!-- CAPTURE 5.19 [scene:setup_auto_changed] — the ⚙ MORE OPTIONS tab, Roast automation card: the line "For this roast, or
this batch of roasts. The defaults are in Configuration › Detection and come back at the end.", Auto Drop ticked
against an unticked default so its yellow "changed" tag shows. -->

![The Roast automation card: for this roast or this batch of roasts, Auto Drop ticked against its default and tagged changed.](assets/preparing-a-roast-5.19.png)

| Option | What it does |
|---|---|
| **Auto Charge** | Marks [CHARGE](glossary.md#charge) on its own. |
| **Auto Drop** | Marks [DROP](glossary.md#drop) on its own, once first crack is marked. |
| **Auto Dry End** | Marks [dry end](glossary.md#de--dry-end) on its own. |
| **Auto First Crack** | Marks [first crack](glossary.md#fc--first-crack) when bean temperature reaches the first-crack target, sooner if a burst of cracks is heard. |

!!! note "Auto Dry End has a prerequisite"
    It needs a Dry-phase BT target set in **Artisan → Phases**. Without one, the box can
    still be ticked but the automation is switched off when the sheet is confirmed, and
    TilauScope says so: *Set a Dry-phase BT target in Artisan Phases first*. The feature is
    not broken — it has nothing to aim at.

!!! info "Hardware — Auto First Crack"
    Automatic first-crack marking needs a crack counter among your devices — an acoustic source
    such as the TilauAmbient probe. See [Hardware and peripherals](hardware.md). It also waits
    for dry end to be marked before it starts looking. The DETECTION tab in
    [Configuration](configuration.md#-detection--how-milestones-get-marked-automatically) says
    which of the two is missing, and lets you set how much temperature tolerance the target gets.

Under *Roast Replay*, a background curve loaded before the sheet was opened can be replayed
live during the roast: **Enable roast replay** turns it on — see
[Roast Replay](glossary.md#roast-replay) in the glossary. The box stays unavailable, with a
short explanation, until a background curve is loaded and the machine profile supports replay.
At the [Expert](getting-started.md#guided-or-expert) level, when no background is loaded and
the coffee has a [reference roast](glossary.md#reference-roast), a button takes the place of
that explanation — **★ Load 12 Sep · #44** — and loads the reference as the background curve.
The box then becomes available, with the loaded roast named beside it; nothing is replayed
until you tick it. If Artisan cannot load it — in its Designer mode, for example — a message
says so and the button stays.
Choosing replay switches the roast to the [Expert](getting-started.md#guided-or-expert) level
for as long as the replay lasts: a replay follows a recorded curve, not the guided plan. This
is borrowed, not kept — the level you normally roast at comes back when the replay ends, along
with the assistant exactly as you left it, docked or detached, open or closed, and the app
opens that way next time.
Automatic dry-end and first-crack detection also stands down for the duration: a replayed roast
takes its milestones from the curve it follows, and a mark placed a moment beside that curve
would be a milestone the replay never had.

!!! note "Stopping a replay mid-roast"
    A header button next to the operator level control mirrors this setting once the roast is
    running, and turns replay off immediately — too much drift from the curve, or a change of
    mind, does not need the roast to be interrupted. It stops **every** playback mode at once,
    including the one that marks DROP from the recorded curve, so nothing is left able to end
    the roast on its own. The same button lights up, and works the same way, for a playback you
    armed yourself in Artisan's own Background dialog. Changing the roasting machine in Settings
    while the window is open disarms an already-running replay the same way, since a replay
    armed for one machine's profile no longer applies once the machine changes.

<!-- CAPTURE 5.9 [scene:setup_replay_reference] — the ⚙ MORE OPTIONS tab with the Roast Replay card at the Expert level, on a
coffee with a reference roast: the reference loaded with ★ Load…, the box ticked, the ★ chip
naming the loaded roast beside it. -->

![The MORE OPTIONS tab at the Expert level: Roast Replay ticked, the loaded reference roast named by its ★ chip.](assets/preparing-a-roast-5.9.png)

---

## Telling TilauScope which machine it is

The machine profile is not part of the sheet — it is set once, in **TilauScope → TilauScope
Config...**, under *Machine Profile → Model*, from sixteen predefined roasters. See
[Configuration](configuration.md#-general--the-machine-and-how-tilauscope-behaves) for the full
detail of that dialog.

The profile is what makes the guidance specific: the roast plan, the pre-roast benchmarks,
the slider labels and the load checks all follow from the machine's real characteristics —
its [thermal mass](glossary.md#thermal-mass), the top rate of rise it can reach, how finely its
controls can be set. The [turning point](glossary.md#tp--turning-point) is a special case: how
far the temperature dives after charging depends above all on how much coffee went in, so the
plan places its opening dip from the batch size — a small batch turns markedly higher than a
full drum charged to the same temperature. It remains a placeholder rather than a prediction,
because the firing decides the rest: the plan replaces it with the real turning point the moment
it happens, about a minute in, and re-times everything that follows.

### Machines TilauScope cannot drive

For a machine adjusted entirely by hand, tick **Read-only (monitoring only — Artisan does not
control the machine)**. Every control slider disappears — in Artisan and in the assistant —
and the application confines itself to recording [BT](glossary.md#bt--bean-temperature) and
[ET](glossary.md#et--environmental-temperature). Guidance becomes advice to act on rather
than a control to move.

Unticking it restores the sliders exactly as they were, so a manual slider setup is not
overwritten by a trip through read-only mode.

An uncatalogued roaster needs no profile at all: leave **Model** on *— select a roaster
model —* and tick read-only.

![ Machine Profile with the model list open](assets/preparing-a-roast-5.12.png)

---

## Drum speed is set before the roast, not during it

Drum speed is treated as a setup parameter. It is computed once for the batch, from weight
and density, and applied at [CHARGE](glossary.md#charge) — then left alone. On machines where
changing drum speed mid-roast disturbs the temperature reading, TilauScope will not propose
the gesture at all.

There is nothing to set: the value arrives with the roast plan and needs no attention. It is
listed here because *when* drum speed is decided matters — see
[The roast plan](the-roast-plan.md) for the value itself, and
[The guided roast](the-guided-roast.md) for what happens at charge.

---

## Preheating: TilauPID

Preheating decides how the first two minutes of the roast will go. Charge into a machine that
has not settled, or into one that has overshot and is on its way back down, and the drying
phase is already compromised before any lever has been touched. **TilauPID exists to make that
starting point repeatable**, which is why it is worth understanding rather than simply leaving
switched on.

Ordinary PID control chases the error it can see right now: it heats until the setpoint is
reached, by which point the machine's stored heat is still arriving and the temperature sails
past. TilauPID instead steers on where the temperature is *projected* to end up, so it eases
off before the setpoint rather than after it.

Once the machine has remained close to the setpoint with an almost flat rate of rise for ten
seconds, a deliberately slow integral trim removes any small remaining temperature offset. It
cannot act during the ramp or a fast approach, is limited to six burner percentage points and
unwinds when the machine leaves the hold zone. This gives the steady hold time to settle
without allowing accumulated correction to drive the next approach or an overshoot.

### During preheating

Between START and [CHARGE](glossary.md#charge), the assistant shows its **Preheat** page: how
far the machine is from the [setpoint](glossary.md#sv--setpoint-value), which way
[RoR](glossary.md#ror--rate-of-rise) is trending, and one instruction to act on. The page
comments on what it is doing rather than leaving you guessing — *PID ramping to SV — let it
work, charge when BT is stable ± 2°*, then *Approaching SV — PID will cut heat; slight
overshoot is normal*, and finally *✅ SV reached — stabilize then charge*. The charge button
becomes available once bean temperature is stable.

The page carries a **Burner** slider, so preheating can be corrected by hand without leaving
the assistant. On a read-only machine the slider is hidden.

TilauPID stops applying heat immediately if its selected temperature reading disappears,
becomes invalid or changes in a way the machine cannot physically produce. A single bad
reading holds the burner at zero until three valid readings have followed it. Repeated bad
readings, a frozen sensor while the machine should be heating, or several seconds without a
reading stop preheating and show a message; press START again only after checking the probe
and its connection. A probe that alternates between good and bad readings never settles into
either state, so preheating also stops if the burner has been held at zero for twenty seconds
without the reading recovering — rather than staying at zero, silently, for the whole
preheat. All of these delays are counted on the sampling interval, which TilauScope fixes at one
reading per second. An interrupted or sensor-degraded preheat
is never used to recalibrate the controller. Preheating also stops, with a message, when the
link to the roaster drops: heat is never re-applied on its own once the link is back.

In **Simulator**, replay can run faster than real time. TilauPID therefore does not apply its
wall-clock jump, frozen-sensor or missing-update tests to replayed samples; a fast but valid
recorded temperature cannot latch the controller off. Missing, non-numeric and out-of-range
values are still rejected, while all temporal protections remain active on a real machine.

### Following the preheat on the roast graph

The graph draws the climb up to the charge as soon as the machine is being read, whether
TilauPID is driving it or you are heating by hand. Until a first temperature arrives it says
which of the three nothings you are looking at: no roaster chosen yet, a machine that has not
answered, or a reading in hand and the charge still to come. Time runs from the moment the probes
started, the temperature scale opens as far as the drum goes, and every burner, air or drum
setting you play during the preheat is placed on that time — so a hand-driven preheat is
followed on the graph exactly like a controlled one. What TilauPID adds to it is the target
line, the arrival mark on that line, and the panel below.

The assistant window is not required to see what preheating is doing. Whenever TilauPID is
running, a **Preheat** panel is drawn on the roast graph itself, next to the bean temperature
curve, and stays there until [CHARGE](glossary.md#charge) is marked. It shows a countdown to the
target [setpoint](glossary.md#sv--setpoint-value) and a bar tracking the climb toward it, on
whichever temperature the **Input** setting steers on — bean or air. The header changes colour
as the machine closes in. Early in the climb, while an arrival time would be pure guesswork, the
panel simply reads *Heating*; it switches to *Stabilizing* when the power is easing off before
the target, and to *Ready to charge*, in green, once the temperature is within 2 °C (3.6 °F) of
the setpoint, below or above it. A machine that overshoots beyond that band reads *Stabilizing*
until it comes back into it. Bean/air temperature,
RoR and burner power are not repeated here — they are already on the graph and its LCDs.

Below the countdown, an [Experience](glossary.md#experience) reading states how much TilauPID
already knows about heating to this exact setpoint — see [It learns your
machine](#it-learns-your-machine) below for what the four levels mean.

This is a leaner version of the same story the assistant's Preheat page tells, for roasting
straight from the Artisan window.

<!-- CAPTURE 5.16 — the redesigned Preheat panel on the roast graph: countdown, climb bar and
the Experience reading with its two capability lines, mid-preheat with a Tuned or Calibrated
reading if a suitable roast history is available. -->

### It learns your machine

**Preheating calibrates itself across roasts.** Two things are re-derived from your own
previous roasts at the same setpoint: the power needed to *hold* that temperature, and how
early to ease off to arrive without overshooting. Both are properties of your machine and your
room, not of a specification sheet — which is why they are measured rather than assumed.

The Preheat panel states where that learning stands as an
[Experience](glossary.md#experience) reading: *Learning* the first time this exact setpoint is
used, *Estimated* once a nearby setpoint or the machine's general thermal behaviour can stand
in for it, *Tuned* once real preheats at this exact setpoint have been recorded, and
*[Calibrated](glossary.md#calibrated)* once enough of them have — a settled reading, not
something to chase. Two lines underneath say plainly what has and has not been learned yet:
whether the holding power for this setpoint is known, estimated from other roasts, or still
being found; and, separately, whether TilauPID already knows when to ease off approaching the
setpoint, or is still learning that too. The two need not agree — a machine that already holds
a temperature well can still be finding out how early to brake, or the other way round. In
**Simulator**, the Experience reading says so instead of a level, since a replayed preheat
teaches TilauPID nothing about the real machine.

There is no calibration button and nothing to maintain. A completed preheat can benefit the
next one once it contains enough trustworthy evidence: at least a minute of observation, a
complete temperature window and, for holding power, a continuous stable hold around the
setpoint. A preheat whose setpoint you change on the way teaches nothing: it never ran to one
temperature. TilauPID uses filtered, robust measurements and limits how far one session may move
either setting, so one probe spike or unusual start cannot dominate the model.

Learning is kept separate for each machine and selected BT/ET input. Each qualified setpoint
becomes a learned point at its actual temperature; between two nearby learned points, holding
power and lead time are interpolated continuously. This avoids a control change simply because
the requested setpoint crossed an arbitrary 10 °C boundary. Outside the learned range, the
nearest point fades back to the physical or historical fallback over 15 °C, and points more
than 40 °C apart are not joined as though they described one thermal regime. Existing learned
10 °C values are retained as initial interpolation points during migration. Historical profiles
from another machine or input, simulated profiles, interrupted sessions and sensor-degraded
sessions are ignored. Excluding a roast from cooking-plan learning does not discard its
separate preheat evidence. The controller
also keeps the preceding learned values and the evidence behind each update, so a bad update
can be diagnosed and rolled back without changing Artisan's profile format.

The slow hold correction itself starts from zero on every preheat. When it produces a genuinely
stable hold, the resulting burner power is included in the qualified holding-power evidence;
the next preheat can therefore begin with a better base value and need less integral correction.

An advanced offline identification tool can also build a thermal-model candidate from saved
real preheats. The archive is analysed outside START, so this work cannot freeze the controls.
The candidate then enters [shadow validation](glossary.md#shadow-validation): for three
consecutive qualified real preheats it predicts temperature from the measured burner commands
without controlling the heater. Only a candidate that remains within the prediction-error
limits becomes a bounded fallback for holding power and response lead. Simulation and
interrupted, short or poorly excited sessions never qualify; a later qualified
failure withdraws the fallback. Direct stable-hold evidence and learned setpoint values always
take priority, and no Artisan profile structure is changed.

!!! note "Checking what it learned"
    Each time the model is consulted, TilauPID writes a short diagnostic to the application
    log stating what your history suggests for that machine, input and setpoint — the holding
    power it settled on, how much lead time it expects to need, the thermal candidate's
    shadow/active state, the number of qualified updates and the evidence used for the latest
    one. It is there for the roaster who wants to see the
    reasoning behind the preheat, or to understand why a preheat behaved differently from the
    last one. Nothing needs to be read for TilauPID to work.

![the Preheat page](assets/preparing-a-roast-5.14.png)

!!! note "PID Autotune is a different tool"
    **TilauScope → PID Autotune** is a separate guided tool for *Artisan's own* software PID.
    It first checks the setup without heating. A supported machine can then run a supervised,
    empty-machine test lasting about ten minutes around one stable temperature. The screen gives
    one preparation instruction at a time and keeps the engineering gains hidden. Every test ends
    with a 0% heat command and requires you to verify physically that the heater is off. This is
    unrelated to TilauPID preheating, which needs no calibration from you.

<!-- CAPTURE 5.15 — the roast graph during preheating, showing the Preheat panel's Experience
reading and its two capability lines in a Learning or Estimated state, contrasted with the
capture at 5.16 above. -->

![The roast graph during preheating, showing the Preheat panel's Experience reading and its two capability lines in a Learning or Estimated state, contrasted with the capture at 5.16 above.](assets/preparing-a-roast-5.15.png)

---

## Starting

Confirming the sheet closes it with a **Start a new roast** message naming the coffee, and
the guided assistant opens and docks itself, ready for the roast.

If the roast still on screen has not been saved, Artisan first asks whether to save it.
Cancelling that question leaves the sheet open with everything entered, and nothing is applied:
the roast on screen stays as it was, and no stock is taken out of the bag.

![guiding assistant](assets/preparing-a-roast-5.16.png)

---

## Next

- The green coffee this sheet draws from: see [BeanCave](beancave.md).
- What the plan contains and what it learns from previous roasts: see [The roast plan](the-roast-plan.md).
- What the assistant reports once the drum is turning: see [The guided roast](the-guided-roast.md).
- The devices mentioned here — pairing, limits: see [Hardware and peripherals](hardware.md).
