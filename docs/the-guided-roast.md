# The guided roast

!!! abstract "Artisan does / TilauScope adds"
    **Artisan does** — draws the curve, in real time and accurately, and leaves every decision
    to the roaster. What the numbers mean, and what to do about them, is yours to know.

    **TilauScope adds** — an assistant that reads the same data against the
    [roast plan](the-roast-plan.md) and says what to do next: which lever, which direction, when.
    It announces heat reductions before they are due, states whether the roast is ahead of or
    behind plan, counts down to [DROP](glossary.md#drop) and, when it is over, reports where the
    roast diverged from its plan.

!!! warning "Who moves the levers: MANUAL or AUTO"
    With **MANUAL**, where every roast starts, the assistant only advises: every instruction is for
    you to carry out. With **AUTO**, which you switch on yourself for one roast, TilauScope moves the
    burner, the air and the other controls along the plan, and marks dry end, first crack and drop.
    Moving a control pauses it. See [AUTO: the plan drives the levers](#auto-the-plan-drives-the-levers).

---

## The panel

The assistant is one panel, titled **◉ ROAST ASSISTANT**. It can sit **docked** in place of the
control panel, or be **detached** into its own window with the ⤢ button — see
[Getting started](getting-started.md#guided-or-expert). For the window around it — readouts,
machine controls, the live event column — see [The TilauScope window](the-window.md).

The two are placements, not an on/off switch: closing a detached assistant with its ✕ sends it
back to its dock rather than putting it away, so the guidance keeps following the roast. The
assistant exists at Guided level only — switching to Expert takes it down, wherever it was, and
ends the session it was running.

It follows the roast by itself, showing one page per stage: idle, preheat, drying, Maillard,
development, cooling. There is nothing to switch: the page changes with the phase, so what is on
screen is what matters now.

Before starting, two things are required: the coffee, from the **Green Bean** list, and the
*Target roasting level (Agtron scale)*. Without them the assistant will not run, because a roast
with no identity and no target teaches the plan nothing. If a roast starts anyway — in Guided the
recording itself starts the assistant — the panel says which of the two is missing, and completing
the selection starts the assistant on the roast already under way.
When the roast on screen already names a coffee — a record opened from the cellar, a replay — it
is pre-selected in the list, and the line under it shows the coffee it resolved to.

Under them, **Brewed as** — *Filter*, *[Omni](glossary.md#omni)* or *Espresso* — is the same
choice, and the same setting, as the *What is this coffee for?* of the
[roast setup sheet](preparing-a-roast.md#saying-what-the-coffee-is-for), on its OPTIONS and
PLAN tabs: change it in any of the three and all three follow. It is
here as well because the assistant can be opened without going through the setup sheet, and the
choice is worth a few seconds of development, which carries through to the drop temperature and
the weight loss to aim for. Once the roast starts it stops being a choice: the line under the
coffee's name states which one the plan was built on.

The list normally offers only coffees still in stock. The one being roasted is the exception:
it stays in the list even once its remaining stock has reached zero — roasting the bottom of a
bag must not make the coffee disappear from its own roast — and is marked *(empty stock)*.

In Guided level the assistant opens, starts and closes with the roast, whichever START you use:
TilauScope's own, Artisan's, or the one on your phone.

<!-- CAPTURE 7.1 — the assistant docked in Maillard, MANUAL, the next burner step announced -->

![The assistant docked during Maillard: the next burner setting, the bean temperature it is due at, and the time to first crack.](assets/the-guided-roast-7.1.png)

### Coach view and Expert view

In Guided level, a small button at the top left of the graph switches between two readings of
the same roast, on the card beside the curve:

- **Coach view** — the time to the next milestone and a phase verdict. Nothing else.
- **Expert view** — the full set of readings.

![The Coach view card: first crack forecast and a short verdict.](assets/the-guided-roast-7.3.png)

![The Expert view card: time, first crack forecast and target, bean temperature.](assets/the-guided-roast-7.4.png)

---

## What it tells you, phase by phase

### The current instruction

The largest text on the panel is what to do: *Burner 60 %* under **Now** when a step of the plan is
due, *Hold the burner* when there is nothing to change, *First crack soon* under **Listen**, then
*Drop at 205°*. The line below it gives what comes next. **Details ›** opens the figures behind it,
**Hide details** closes them.

Corrections are given as gestures too, not analyses: *one notch up on the burner*, *one notch
down on the burner*. A notch is what the machine's own controls actually allow, so the
instruction can be carried out without arithmetic.

### Heat reductions are announced

During [Maillard](glossary.md#maillard), the next scheduled reduction is displayed before it is
due, as *Burner 48 %* and *At 170°* — the power level and the bean temperature that triggers it. The heat
profile stops being a surprise: what is coming is on screen, with time to prepare for it.

![A burner step due now, with the button that sets it.](assets/the-guided-roast-7.5.png)

### Airflow

When the plan opens the air, the step is shown the same way as a burner step: *Air 45 %*, and the bean
temperature it is due at.

!!! info "Hardware — AirWave"
    With a DiFluid AirWave extractor paired, its mode can be changed from the panel itself
    (**MODE STD** / **MODE EXT**), without leaving the roast screen. See
    [Hardware and peripherals](hardware.md#airwave--smoke-extractor).

### Advice specific to this coffee

When the rate of rise leaves its range during drying, the advice also names what in this coffee may explain it: *dense bean → needs sustained heat*, *low
density → heat transfer faster*, *humid → give it energy at the start*, *dry beans →
watch for flash drying*, *natural/honey process → extended drying phase expected*. Two coffees
at the same batch size are not steered identically.

---

## Where the roast stands

**Against the plan.** During drying and Maillard, **Details ›** states the lead or lag against
the planned curve — *plan +0:15*.

**Against the expected slope.** [RoR](glossary.md#ror--rate-of-rise) is judged at the point on
the curve the roast has actually reached, not against a fixed number. As long as it stays in range the assistant says nothing; a line
appears only when it drifts. This is why the assistant does not call a roast "too fast" early in Maillard when that
slope is exactly what the plan asked for.

**In plain terms.** Readings come with their consequence: *RoR is high → volatile aromas
escaping*, *RoR increasing — look after the slope*.

**Milestones ahead.** *First crack in about 2:45* under the instruction; *DRY END ~1:20* and
*FCs ~2:45* in the details.

![The details open: first crack forecast, gap, lead or lag against the plan, next step.](assets/the-guided-roast-7.7.png)

---

## Marking milestones

With **MANUAL**, a detected milestone is not marked for you. The assistant proposes: a
**Confirm DRY END** or **Confirm FC START** button turns prominent, a line says what was detected, and it
beeps once. **Confirming is a click.** [DROP](glossary.md#drop) can be marked at any time during development,
with the **Drop** button. The roaster stays the authority on what
happened in the drum.

Each confirmed milestone re-plans the rest of the roast against reality, so targets and estimates
after it are recomputed rather than left stale.

A milestone marked at the wrong moment can be cancelled from Artisan's own event buttons, and the
assistant follows: it goes back to the phase the roast is in again, offers that milestone for
confirmation a second time, and lets go of the re-plan it had taken on it — so the corrected mark
is the one the rest of the roast is measured against.

With **AUTO** on, dry end, first crack and drop are marked without asking. At [Expert](getting-started.md#guided-or-expert) level there is no
prompt to answer: a detected milestone is marked straight away, since the assistant is not
necessarily on screen to ask.

![Dry end detected: the assistant asks for a confirmation.](assets/the-guided-roast-7.8.png)

**Charge** is marked from the panel too. If it was marked by mistake, **Cancel charge** appears
for 15 seconds and undoes it.

![Just after charge: the Cancel charge button.](assets/the-guided-roast-7.9.png)

---

## AUTO: the plan drives the levers

AUTO carries out the [roast plan](the-roast-plan.md) on the machine: it moves the levers you would
have moved yourself, at the bean temperatures the plan set. It does not chase the rate of rise. It is
off at the start of every roast.

!!! danger "Stay by the roaster"
    AUTO does not watch the beans, the smoke or the chaff, and it does not empty the drum. Keep an
    eye and an ear on the roast, and be ready to take over.

### Switching it on

The **MANUAL | AUTO** switch is at the top of the panel, beside the coffee's name. **AUTO** can be
pressed once the plan is ready, just after START; until then it is greyed out, and its tooltip says why.
Press it during the preheat or at any point of the roast. Switched on mid-roast, it sets the levers of
the current phase at once.

AUTO also accepts a coffee you have never roasted. The plan then rests on reference values instead
of your own roasts, so watch it more closely.

### What it does

AUTO acts from [CHARGE](glossary.md#charge) to [DROP](glossary.md#drop). The preheat runs as usual, and
AUTO does not mark CHARGE.

| Stage | What AUTO does |
|---|---|
| **Charge** | Sets the plan's burner, air and drum. An AirWave, if one is connected, goes to FAN at 30 %. On a roaster whose drum speed must not change mid-roast, such as the Skywalker, the drum then stays where it is. |
| **Drying and Maillard** | Lowers the burner step by step after the [turning point](glossary.md#tp--turning-point), then opens the air gradually from the middle of Maillard. Marks dry end and first crack. With an AirWave connected, switches it to STD at dry end, when the smoke starts, still at 30 %. |
| **Development** | Lowers the burner gently, by no more than 5 % a minute just after first crack, and raises the air. With an AirWave connected, switches it to EXT at 35 % at first crack. |
| **Drop** | Once the bean temperature holds at the plan's drop temperature, beeps, counts down 10 seconds, then marks DROP. |
| **Cooling** | Cuts the burner and sets the cooling known for your roaster, then switches itself off. |

The burner never goes above the ceiling set for your roaster.

**Marking DROP does not empty the drum.** When the countdown starts, get ready to open the door.

### What the panel shows

While AUTO drives, the panel shows **● AUTO PILOTING** with the phase and the time, the temperature of
the next step (*NEXT STEP AT 172°*), the last thing AUTO did, and the four levers with their values. A lever
AUTO has just moved lights up for a few seconds. A button still lets you mark the next milestone
yourself, for example if you hear first crack before it is marked.

<!-- CAPTURE 7.21 — AUTO during drying: the switch on AUTO, the next step, the last action and the four levers -->

![AUTO driving during drying: next step, last action, and the four levers with their values.](assets/the-guided-roast-7.21.png)

<!-- CAPTURE 7.22 — AUTO during the 10-second drop countdown, Cancel auto-DROP shown -->

![The drop countdown, with the button that cancels it.](assets/the-guided-roast-7.22.png)

### Taking over

- **Move a control, or tap one of the four levers on the panel**: AUTO pauses and the usual pages come
  back. The levers stay where they are. Press **AUTO** to resume, **MANUAL** to switch it off.
- **✕ Cancel auto-DROP**, during the countdown, cancels the automatic drop. AUTO keeps driving, and DROP is yours
  to mark for this roast.
- The [heat cut](the-window.md#cutting-the-heat-in-an-emergency) switches AUTO off.

<!-- CAPTURE 7.23 — AUTO paused after a lever was touched, in Maillard -->

![AUTO paused: the usual page is back and the levers are yours.](assets/the-guided-roast-7.23.png)

AUTO also pauses by itself, and says so, when:

- the rate of rise [crashes](glossary.md#crash) before first crack;
- the bean temperature stops coming in. AUTO cannot be resumed until it is back, and never resumes
  by itself;
- it meets repeated errors.

After first crack, a crash does not pause it. AUTO stops lowering the burner and raises the air by 5 %, up to
three times, until the rate of rise picks up. On a coffee never roasted, during the first
minute after first crack, it raises the burner as well.

### Where it is available

AUTO belongs to the Guided level and needs a roaster TilauScope can control. It is also in the Android, iPad and iPhone
apps, as one of the choices offered before START.

---

## Finishing the roast

**The time to DROP** — *Drop at 204°*, *In about 0:45* — accounts for the curve flattening out at the end, so
it does not promise a drop that is still two minutes away. When the beans are about to reach that
temperature, the label turns to **Now**, and the computer beeps in the last seconds.

**Development is tracked against its target** under **Details ›**: the target
[DTR](glossary.md#dtr--development-time-ratio), and the *final* one the roast is heading for, while there
is still time to influence it.

**The expected colour** — *~Ag 71* in the details, under the development figures — is the colour
the roast would have if dropped now, on the ground scale of the target. TilauScope learns it from
your own roasts measured whole: the drop temperature, the development ratio, and how this coffee
coloured in its earlier roasts. When it falls inside the target range, the **Drop** button reads
*color in range*. It is one more input to
the drop decision, not a replacement for it. It appears once 15 roasts carry a whole-bean colour;
weight loss plays no part in it, since two roasts with the same loss can end at different colours.

![Development: drop temperature and time to it.](assets/the-guided-roast-7.10.png)

![The same page with the details open: target and final DTR.](assets/the-guided-roast-7.11.png)

---

## When something goes wrong

The assistant raises problems while they can still be fixed.

| Alert | What it means |
|---|---|
| *⚠ RoR crash — 3.4°/min lost in 15s — raise the air; if the RoR does not pick up, raise the burner* | The rate of rise has [crashed](glossary.md#crash) before first crack. The air comes first, the burner only if the air is not enough. |
| *⚠ RoR crash — 3.4°/min lost in 15s — keep the burner where it is, raise the air by 5 % steps* | A crash after first crack on a coffee you have roasted before. The burner stays to support the reaction; the air keeps climbing. |
| *⚠ RoR crash — 3.4°/min lost in 15s — 5 % more air and burner, step by step until the RoR picks up* | The same crash on a coffee never roasted, in the first minute after first crack. It is the one case where the burner goes back up: nothing is known yet about this coffee. |
| *⚠ RoR too low — DROP soon* | The rate of rise has fallen so far that waiting would only bake the coffee. |
| *⚠️ Premature browning detected!* | The opposite: the roast is developing colour too early. |
| *⚠ Critical Gap between ET/BT — dangerous thermic gradiant* | The two probes have diverged dangerously. Never raised on a machine without an air probe. |
| *⚠ No bean temperature coming in — advice on hold until it returns* | The bean probe has stopped reporting. Rather than repeat advice built on a temperature the coffee has left behind, the assistant holds everything it says until a fresh reading arrives, and picks up on its own when it does. |

Alerts name the correction, not just the condition — *raise heater*, *reduce heater*, *raise the
air*. An alert you cannot act on is noise.

!!! warning "Alarms behave differently in Guided"
    At Guided level, the alarm actions configured in Artisan do not fire, so that two sources of instructions cannot contradict each other. See
    [Getting started](getting-started.md#guided-or-expert).

---

## Cooling, and the next batch

At [DROP](glossary.md#drop) the assistant moves to its cooling page and stays useful: *Open drum
door & cooling tray, keep drum spinning. Don't cut main power until BT < 50°*, with **COOLING** /
**NOT COOLING** state and, if the beans are not cooling, an unambiguous *⚠ BEANS NOT COOLING -
RISK OF FIRE*.

Once a roast is over, **Next batch**, at the top of its review, prepares the same coffee, with its charge weight, density, moisture and green
bean temperature, and that roast as the background curve, without heating or recording anything. See [After the roast](after-the-roast.md#the-roast-review).

![The cooling page after DROP, with the roast summary under it.](assets/the-guided-roast-7.13.png)

### Several batches in a row

With **Batch mode** on in [Roast Setup](preparing-a-roast.md#the-bean-and-the-batch), nothing is
asked at the end of a roast. The cooling page offers two buttons:

- **Run new batch** saves the roast and starts preheating again, with the same coffee, the same
  charge weight and the coffee's density, moisture and green bean temperature. Below 160 °C it goes
  at once. Above, it waits for the drum to cool and leaves by itself; meanwhile the button reads
  **Cancel the new batch**. The wait needs the bean probe: if it stops answering, its red alert
  stays on screen and no preheat starts until readings are back.
- **Stop** saves the roast and ends the series.

When the cooling page is not on screen, the STOP button at the top of the window asks the same
question after DROP. Every roast of the series is saved, a failed one included; delete it from the
Roasts tab if you do not want to keep it. If a roast cannot be saved, the series stops and the
result form opens, so the roast is not lost.

The file goes to BeanCave's roast folder, where the Roasts tab lists it, and weight and colour
entered later are written into it. If Artisan's own autosave points to another folder, Artisan
still writes its copy there.

A [heat cut](the-window.md#cutting-the-heat-in-an-emergency) cancels a new batch that is waiting.
**Run new batch** can still be pressed afterwards: the new preheat starts with the heat cut released
and ready to be used again.

The Android, iPad and iPhone apps work the same way: Batch mode is in their Roast Setup, and the
two buttons take the place of **New roast** and **Save roast** at the end of the roast. A roast
stopped before DROP is saved by itself too, but **Run new batch** is not offered, since the beans
may still be in the drum. Without
Batch mode, a roast can be saved with nothing filled in, or thrown away.

<!-- CAPTURE 7.20 [scene:window_cooling_batch] — the assistant's cooling page in batch mode, bean temperature above 160 °C: Stop and Run new batch -->

![The cooling page in batch mode: Stop on the left, Run new batch on the right.](assets/the-guided-roast-7.20.png)

While the next batch preheats, the preheat page of the assistant shows a **Last roast** card for
the roast before: its roasted weight and its whole-bean colour (Agtron) can be entered there,
typed in and confirmed with Enter, or taken with **From scale** and **From meter** when a scale
or a colour meter is set up. Each value is written into that roast's file as soon as it is
entered. A roasted weight that is not below the green weight is refused with a message, since a
roast only loses weight. The weight shows the weight loss and whether it is low, in range or
high for the planned roast level; the colour shows its roast level and the colour the plan aimed
for. Ground colour is not asked here.

Entering them is optional. The card disappears at [CHARGE](glossary.md#charge), with no reminder
(it comes back if CHARGE is undone, and goes if the preheat is stopped before it),
and whatever is left out can be filled in later from the Roasts tab (see
[Finishing a roast later](after-the-roast.md#finishing-a-roast-later)). Nothing is lost.

<!-- CAPTURE 7.19 [scene:window_preheat_last_roast] — the assistant's preheat page of a new batch: the Last roast card under the coach line, weight and colour entered -->

![The assistant's preheat page of a new batch, the Last roast card under the coach line.](assets/the-guided-roast-7.19.png)

<!-- CAPTURE 7.18 [scene:last_roast] — the Last roast card of a new batch's preheat page: roasted weight entered with its weight loss "in range", whole-bean colour entered with its level and "planned N" -->

![The Last roast card during the next preheat: the roasted weight with its weight loss in range, and the whole-bean colour with its level and the planned colour.](assets/the-guided-roast-7.18.png)

---

## After the drop

**ROAST SUMMARY** compares what happened to what was planned, phase by phase: *Actual BT* and
*Actual RoR* against the plan, each phase reported as having run *hotter* or *cooler*, and a
verdict — *Trajectory well held across all phases*, *Well held — slight drift in Maillard*, or
*Marked drift in Maillard*. This is the sentence worth reading: it says which phase to attend to
next time.

**Colour closes the loop.** The colour recorded here — measured or judged — corrects the drop
target of the next plan for this coffee. See [The roast plan](the-roast-plan.md#how-history-becomes-a-plan).

**Notes** are recorded against the roast, while the detail is fresh.

**🚫 Exclude from learning** keeps a roast out of the plan's history. A batch that went wrong for
reasons that have nothing to do with the coffee — an interruption, a mistake, a probe problem —
should not become a reference. This is the switch that protects every future plan for that coffee.
Later, from the file list, you can also mark a roast as reviewed and sound — see
[After the roast](after-the-roast.md#repairing-incomplete-roast-files).

<!-- CAPTURE 7.15 [scene:window_summary] — the ROAST SUMMARY, on a roast with a visible drift in one phase.
CAPTURE 7.16 [scene:result] — the colour entry and the Exclude from learning control. -->

![The ROAST SUMMARY of a finished roast.](assets/the-guided-roast-7.15.png)

![The result form with its colour entry.](assets/the-guided-roast-7.16.png)

---

## Machines TilauScope cannot drive

On a read-only roaster, the control sliders are absent, AUTO is unavailable and the assistant gives
recommendations to act on by hand instead. Everything else in this chapter — plan tracking, milestone suggestions,
alerts, the countdown, the end-of-roast summary — works exactly the same, because it all comes
from reading [BT](glossary.md#bt--bean-temperature) — and
[ET](glossary.md#et--environmental-temperature) on a machine with an air probe — not from
driving the machine.

---

## Alarms written as sentences

TilauScope can express alarms as readable rule sentences rather than as rows in a table, and can
show the resulting strategy as a narrative before the roast starts. The alarms themselves are
Artisan's; what changes is that the rule can be read back and checked.

A sentence names, in order, the event the alarm starts from, the delay after that event, the
sensor condition, and the action. Delay and condition are a pair — the alarm acts once the delay
has elapsed and the condition holds, and the sentence says so: *when CHARGE +2:00 and once
BT > 190*. A condition already met when the delay ends acts at once; a probe that stops reading
holds the alarm until it reads again. The delay counts from where the event is placed, so a
milestone marked late acts on what is already due. Any part left unset appears as a dashed
placeholder — *+ delay*, *+ condition*, *+ guard*; a rule with neither a delay nor a condition
acts at the event itself.

A rule can also wait on another one. Given a [guard](glossary.md#guard), *if #3 fired* starts the
alarm the moment alarm #3 acts, and on that form the sensor threshold is a **change measured from
that moment**, not a temperature: *BT > +10 since then* means ten degrees above whatever the beans
read when #3 acted. A rule can equally be held back by another one — *only if #3 not fired* — but
that form has no starting event of its own, so it is offered on alarms anchored to a roast event
and closed off on those that already start on a guard.

Reopening the alarm editor mid-roast shows which alarms have already fired: the status dot next
to a fired alarm turns into a checkmark, and the time it fired at appears at the end of the
line — updated live while the window stays open, so nothing is lost by checking. An alarm that
fires while the window is open stays fired when you close it.

A whole alarm programme can be saved under a name from the **Presets** menu and reloaded later —
for a different bean, a different machine, or a different roast style — without rebuilding it
line by line. The same menu reads and writes alarm files (.alrm): **Import alarm file…** replaces
the programme on screen with the one in the file — for example the alarm set saved next to a
roast plan's PDF — and **Export to file…** writes the programme on screen to a file, to share it
or keep it outside TilauScope.

![the Expert view](assets/the-guided-roast-7.17.png)

<!-- CAPTURE 7.17 [scene:alarms] — the alarm editor, grouped by phase, on a full programme: milestone rows
with no delay, and one row pairing a delay with a temperature ("FC START +0:30 and once BT > 200"). -->


---

## Next

- How the plan being tracked here was built: see [The roast plan](the-roast-plan.md).
- Setting up the batch and preheating: see [Preparing a roast](preparing-a-roast.md).
- Reopening a record, reading it back, comparing roasts: see [After the roast](after-the-roast.md).
