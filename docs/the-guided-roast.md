# The guided roast

!!! abstract "Artisan does / TilauScope adds"
    **Artisan does** — draws the curve, in real time and accurately, and leaves every decision
    to the roaster. What the numbers mean, and what to do about them, is yours to know.

    **TilauScope adds** — an assistant that reads the same data against the
    [roast plan](the-roast-plan.md) and says what to do next: which lever, which direction, when.
    It announces heat reductions before they are due, states whether the roast is ahead of or
    behind plan, counts down to [DROP](glossary.md#drop) and, when it is over, reports where the
    roast diverged from its plan.

!!! warning "The assistant recommends — it never moves your levers"
    Nothing described in this chapter touches the machine. Every instruction is for the roaster
    to carry out. There is no mode in which TilauScope takes the controls.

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
TilauScope's own, Artisan's, or the one on your phone. At Expert level it is started manually.

<!-- CAPTURE 7.1 — the assistant docked mid-roast, Coach view: the line under the
coffee's name must show the roasting target followed by the destination, e.g.
"☕ Espresso  +10s dev". -->
<!-- CAPTURE 7.2 — the same assistant in Expert view, same roast. -->

![the expert view](assets/the-guided-roast-7.2.png)

![the docked assistant mid-roast](assets/the-guided-roast-7.1.png)

### Coach view and Expert view

In Guided level, a small button at the top right of the graph switches between two readings of
the same roast:

- **Coach view** — one recommendation and a phase verdict. Nothing else.
- **Expert view** — the full set of readings.

![the Coach view](assets/the-guided-roast-7.3.png)
![the Expert view](assets/the-guided-roast-7.4.png)

---

## What it tells you, phase by phase

### The current instruction

Recommendations are given as gestures, not analyses: *one notch up on the burner*, *one notch
down on the burner*. A notch is what the machine's own controls actually allow, so the
instruction can be carried out without arithmetic.

Instructions take the machine into account. On a high-[thermal-mass](glossary.md#thermal-mass)
drum the assistant asks for the step-down early — *High Thermal Mass: Step down heater now to
control FC entry* — and on a radiant machine earlier still, ahead of
[first crack](glossary.md#fc--first-crack). The same roast on two machines does not get the same
advice.

### Heat reductions are announced

During [Maillard](glossary.md#maillard), the next scheduled reduction is displayed before it is
due, as *next 48% @170°* — the power level and the bean temperature that triggers it. The heat
profile stops being a surprise: what is coming is on screen, with time to prepare for it.

### Airflow, by phase

Airflow guidance changes with the phase — *keep low to conserve heat* while drying, *moderate
for even drying*, then *raise to manage browning & chaff* — and the assistant warns when a fan
change would cost more than it gains: *Airflow is high-impact: Avoid fan changes to keep RoR
smooth*.

!!! info "Hardware — AirWave"
    With a DiFluid AirWave extractor paired, its mode can be changed from the panel itself
    (**MODE STD** / **MODE EXT**), without leaving the roast screen. See
    [Hardware and peripherals](hardware.md#airwave--smoke-extractor).

### Advice specific to this coffee

The guidance carries the coffee's own properties: *dense bean → needs sustained heat*, *low
density → heat transfer faster*, *humid → keep RoR moderate, longer drying ahead*, *dry beans →
watch for flash drying*, *natural/honey process → extended drying phase expected*. Two coffees
at the same batch size are not steered identically.

![Maillard page showing an announced next reduction.](assets/the-guided-roast-7.5.png)
![page showing bean-specific advice](assets/the-guided-roast-7.6.png)

---

## Where the roast stands

**Against the plan.** During drying and Maillard the assistant states the lead or lag against
the planned curve — *plan +0:15* — or simply *on plan*.

**Against the expected slope.** [RoR](glossary.md#ror--rate-of-rise) is judged at the point on
the curve the roast has actually reached, not against a fixed number:
**RoR IN BAND** / **RoR OUT OF BAND**, with the band itself shown as *Ideal interval 12–15
°/min*. This is why the assistant does not call a roast "too fast" early in Maillard when that
slope is exactly what the plan asked for.

**In plain terms.** Readings come with their consequence: *RoR is high → volatile aromas
escaping*, *RoR too low → risk of baked coffee*, *RoR increasing — look after the slope*.

**Milestones ahead.** *DRY END ~1:20*, *FCs ~2:45*, and when they arrive, *now*.

![the plan lead/lag and RoR band indicators](assets/the-guided-roast-7.7.png)

---

## Marking milestones

When a milestone is detected, the assistant does not mark it for you. It proposes: the relevant
button turns prominent, a prompt appears, and it beeps once. **Confirming is a click** — on
**Mark DRY END**, **Mark FC START** or **Mark DROP**. The roaster stays the authority on what
happened in the drum.

Each confirmed milestone re-plans the rest of the roast against reality, so targets and estimates
after it are recomputed rather than left stale.

A milestone marked at the wrong moment can be cancelled from Artisan's own event buttons, and the
assistant follows: it goes back to the phase the roast is in again, offers that milestone for
confirmation a second time, and lets go of the re-plan it had taken on it — so the corrected mark
is the one the rest of the roast is measured against.

This is the Guided behaviour. At [Expert](getting-started.md#guided-or-expert) level there is no
prompt to answer: a detected milestone is marked straight away, since the assistant is not
necessarily on screen to ask.

![the plan lead/lag and RoR band indicators](assets/the-guided-roast-7.8.png)

**Charge** is marked from the panel too. If it was marked by mistake, **Cancel charge** appears
for 15 seconds and undoes it.

![the plan lead/lag and RoR band indicators](assets/the-guided-roast-7.9.png)

---

## Finishing the roast

**The DROP countdown** — *DROP ~0:45* — accounts for the curve flattening out at the end, so it
does not promise a drop that is still two minutes away. Under twenty seconds it says so
plainly: *⏱ DROP in less than 20 seconds — get ready!*

**Development is tracked against its target** as it happens: **DTR ON TARGET**, **DTR near
target**, **DTR OFF TARGET**, **DTR DRIFTING**. The
[DTR](glossary.md#dtr--development-time-ratio) the roast is heading for is visible while there
is still time to influence it.

**The expected colour** — *~Ag 71* on the line under the development figure — is the colour
the roast would have if dropped now, on the ground scale of the target. TilauScope learns it from
your own roasts measured whole: the drop temperature, the development ratio, and how this coffee
coloured in its earlier roasts. When it falls inside the target range, the DROP button reads
*color in range* and the coach line *in target range → envisage DROP*. It is one more input to
the drop decision, not a replacement for it. It appears once 15 roasts carry a whole-bean colour;
weight loss plays no part in it, since two roasts with the same loss can end at different colours.

![the plan lead/lag and RoR band indicators coach](assets/the-guided-roast-7.10.png)
![the plan lead/lag and RoR band indicators expert view](assets/the-guided-roast-7.11.png)

---

## When something goes wrong

The assistant raises problems while they can still be fixed.

| Alert | What it means |
|---|---|
| *⚠ RoR crash — 3.4°/min lost in 15s — raise the air; if the RoR does not pick up, raise the burner* | The rate of rise has [crashed](glossary.md#crash) before first crack. The air comes first, the burner only if the air is not enough. |
| *⚠ RoR crash — 3.4°/min lost in 15s — keep the burner where it is, raise the air by 5 % steps* | A crash after first crack on a coffee you have roasted before. The burner stays to support the reaction; the air keeps climbing. |
| *⚠ RoR crash — 3.4°/min lost in 15s — 5 % more air and burner, step by step until the RoR picks up* | The same crash on a coffee never roasted, in the first minute after first crack. It is the one case where the burner goes back up: nothing is known yet about this coffee. |
| *⚠ RoR too low — DROP soon* | The rate of rise has fallen so far that waiting would only bake the coffee. |
| *↩ Recovery — RoR rebuilding after turning point* | Not a fault — the normal rebuild after [TP](glossary.md#tp--turning-point). |
| *⚠ Extended drying: ~5:30 vs plan 4:45 — baked risk, raise heater* | Drying is running long enough to risk a [baked](glossary.md#baked) cup. |
| *⚠ Extended Maillard — baked risk, raise heat or anticipate FCs* | The same problem, one phase later. |
| *⚠️ Premature browning detected!* | The opposite: the roast is developing colour too early. |
| *Flash drying risk — check FIR power* | Surface drying ahead of the core. See [flash drying](glossary.md#flash-drying). |
| *Hold the burner — a wet lot (12.4 %) turns high, then resists* | Not a fault, a reading. A wet coffee takes the heat quickly before its water starts to leave, so it turns at a higher temperature than the plan drew — and then resists once the water does start to leave. Cutting the burner on that high turning point is the classic way to run out of heat in the middle of the roast and end up [baked](glossary.md#baked). Shown once, only when the coffee's [moisture](glossary.md#moisture-content) was measured and the turning point really did land above the plan. |
| *⚠ Critical Gap between ET/BT — dangerous thermic gradiant* | The two probes have diverged dangerously. Never raised on a machine without an air probe. |
| *⚠ No bean temperature coming in — advice on hold until it returns* | The bean probe has stopped reporting. Rather than repeat advice built on a temperature the coffee has left behind, the assistant holds everything it says until a fresh reading arrives, and picks up on its own when it does. |

Alerts name the correction, not just the condition — *raise heater*, *reduce heater*, *raise the
air*. An alert you cannot act on is noise.

!!! warning "Alarms behave differently in Guided"
    At Guided level, and in Expert while the assistant is running, the alarm actions configured
    in Artisan do not fire, so that two sources of instructions cannot contradict each other. See
    [Getting started](getting-started.md#guided-or-expert).

---

## Cooling, and the next batch

At [DROP](glossary.md#drop) the assistant moves to its cooling page and stays useful: *Open drum
door & cooling tray, keep drum spinning. Don't cut main power until BT < 50°*, with **COOLING** /
**NOT COOLING** state and, if the beans are not cooling, an unambiguous *⚠ BEANS NOT COOLING -
RISK OF FIRE*.

Once a roast is over, **Next batch**, at the top of its review, prepares the same coffee, with its charge weight, density, moisture and green
bean temperature, and that roast as the background curve, without heating or recording anything. See [After the roast](after-the-roast.md#the-roast-review).

![the cooling page](assets/the-guided-roast-7.13.png)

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

On a read-only roaster, the control sliders are absent and the assistant gives recommendations to
act on by hand instead. Everything else in this chapter — plan tracking, milestone suggestions,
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
