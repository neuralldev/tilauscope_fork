# Configuration

!!! abstract "Artisan does / TilauScope adds"
    **Artisan does** — configures each device in its own dialog, spread across menus, with no
    single place that says what a working setup looks like.

    **TilauScope adds** — one dialog, seven tabs, covering everything the fork needs to work: the
    machine, the names of its controls and what each milestone sends to it, the sensors, how
    milestones get detected, the outside services it can talk to, printing, and BeanCave's folders. This chapter exists because a wrong or missing setting here is the most common
    reason a guided feature seems broken when it is simply unconfigured.

Open it from **TilauScope → TilauScope Config...**. Nothing here is required to start
TilauScope — the [first-time setup wizard](getting-started.md#first-time-setup) already covers
the essentials — but this is where every one of those choices can be revisited, and where the
finer settings live that the wizard does not ask about. What reads the roaster and which extra
devices feed the counters are set in the separate [Devices](devices.md) window.

![the config dialog with all seven tabs visible in the tab strip](assets/configuration-4.1.png)

<!-- CAPTURE 4.1 — Configuration, GENERAL tab open, with the seven tabs visible in the tab strip:
GENERAL, CONTROLS, SENSORS, DETECTION, INTEGRATIONS, PRINTING, BEANCAVE. -->

---

## ⚙ GENERAL — the machine, and how TilauScope behaves

### Machine Profile

**Model** selects the active roaster profile from sixteen predefined machines. This is the
single most consequential setting in the whole dialog: it is what makes the
[roast plan](the-roast-plan.md), the pre-roast [roadmap](preparing-a-roast.md#judging-the-batch-before-it-starts)
and the guidance during roasting specific to your machine rather than generic. Leaving it unset
does not stop TilauScope from working, but every recommendation it gives will be a guess rather
than something tuned to your drum.

**Read-only (monitoring only — Artisan does not control the machine)** is for a roaster adjusted
entirely by hand. Ticking it hides every control slider, in Artisan and in the assistant, and
TilauScope confines itself to recording [BT](glossary.md#bt--bean-temperature) and
[ET](glossary.md#et--environmental-temperature). Unticking it restores your previous slider
configuration exactly — nothing is lost by toggling it. An uncatalogued machine can be used this
way with no model selected at all.

![Machine Profile with a model selected and Read-only unticked](assets/configuration-4.2.png)

![Read-only ticked, showing the assistant with sliders hidden](assets/configuration-4.3.png)

### UI Features

**Enable floating annotations** shows phase-event markers directly on the roast graph.

**Show the cleaning reminder at startup** opens the routine check when TilauScope starts: where
the roaster stands in its cleaning cycle, and your recent roasts.

### Remote access

**Record web server (phone QR scan)** runs the small web server a phone camera talks to when
scanning a label — see [Labels and QR](labels-and-qr.md). It is off until you tick **Let a
phone open records by scanning a label**: a fresh installation opens no network port, printed
labels still print, and a phone scanning one reaches nothing until you switch it on. The
**Port** beside it stays greyed out while the server is off. **Remote control (phone
piloting)**, its own **Port**, and **Pair a phone…** set up controlling the roast from a
phone — see [Piloting from a phone](phone-piloting.md). Both are off by default, take effect
only after a restart, and are covered in their own chapters, since what they enable matters
more than the toggle itself.

![the UI Features and Remote access groups](assets/configuration-4.4.png)

<!-- CAPTURE 4.4 [scene:config_general] — Configuration → GENERAL, the UI Features and Remote access groups, with
the new record web server tick box unticked and its Port field greyed out. -->

---

## 🎚 CONTROLS — control names and milestone commands

### Control names

The four fields name the machine's four controls — on a Skywalker, typically *Air*, *Drum*,
*Airwave* and *Burner*. The names appear on the sliders, the event buttons, the alarms and the
phone. A new name takes effect everywhere on **Save**; a field left empty keeps the previous
name. When an AirWave is first assigned in the SENSORS tab, the third control is named
*Airwave* automatically; it can be renamed here afterwards.

### Milestone commands

A milestone command is what TilauScope sends to the roaster at the moment a
[milestone](glossary.md#roast-phases-and-milestones) is marked — whether it is marked on the
roasting window, in Artisan, from the phone or automatically. On a Skywalker, for example,
[CHARGE](glossary.md#charge), [DROP](glossary.md#drop) and COOL END each send an *IO Command*
to the machine.

The line of milestones at the top shows which ones send something: a filled dot has a command,
an empty dot has none. Only the milestones with a command show their card below. Click an empty
milestone to add one: its card opens with the *IO Command* type selected. Each card holds the
command type — the full list Artisan offers — and the command itself; **✕** removes it. A card
saved without a command sends nothing.

**Monitoring buttons**, folded by default, holds the commands sent by RESET, ON and OFF. START
is shown there but cannot be changed: it carries the preheat temperature, which is set in the
[roast setup](preparing-a-roast.md).

<!-- CAPTURE 4.14 [scene:config_skywalker] — Configuration → CONTROLS, a Skywalker setup: the four control names filled,
CHARGE, DROP and COOL END dots filled with their three cards showing skywalker(EVT,…) commands,
and Monitoring buttons unfolded with START reading "Preheat to 181 °C". -->

![The CONTROLS tab of a Skywalker: control names, three milestone commands, and Monitoring buttons with the preheat on START.](assets/configuration-4.14.png)

---

## 📡 SENSORS — every device, by role

Each device gets its own group, always in the same shape: a **Device** dropdown listing what has
been found nearby, a status cell, and whatever parameters belong to that device alone. Bluetooth
scanning runs in the background for the whole time this tab is open — there is no separate Scan
button to press.

Devices are listed by the name they broadcast, so two of the same kind can be told apart: a Skywalker V2's
own Bluetooth starts with **TD5325A**, an add-on box reads **BLE_Host_Delta**. When two devices share a
name, or when the chosen one is switched off, the end of its address is shown as well. Hold the pointer
over a device in the list to read its full address.

The status cell shows a turning ring for as long as a group is still searching and has found
nothing, so a quiet group is visibly still looking rather than stalled. The ring stops as soon as
something is found, and a device that is assigned but switched off shows no ring — there is
nothing in progress to watch.

| Group | Device | What it configures |
|---|---|---|
| **Ambient** | TilauAmbient (BME280 / BLE) | Which probe to use. Below it, the live state of the [drop door contact](hardware.md#drop-door-contact). |
| **Color & Airflow** | Difluid AirWave (BLE) | Which extractor to use, how fast it may change speed, the fan output, duct limit and mode for each phase, and whether it should emulate an Omniflux colour channel. |
| **Roaster Link** | Skywalker V2 (TC4-BLE) | Which roaster link to use. |
| **Color Meter** | Roast colour (Bluetooth) | Which colour meter the roast result form reads, among the [supported colour meters](hardware.md#colour-meter) found nearby. |
| **Green beans** | Moisture & density (Bluetooth) | Which [moisture & density meter](hardware.md#moisture--density-meter) fills the green bean's moisture, density and temperature before a roast. Below it, a **Key** field (see note). |
| **Water Quality** | Lebrew AquaGauge (BLE) | Which water probe to use. |
| **Scale** | Scale (Bluetooth) | Which scale every weight capture reads, among the [supported scales](hardware.md#bluetooth-scale) found nearby. A new choice connects to it when you save. |
| **Label Printer** | Niimbot (BLE), named after the last printer connected | Which printer to use: a Niimbot B21S, B21 or B1. |

Devices detected nearby but not recognised are listed separately, for identification only — see
[Getting started](getting-started.md#first-time-setup).

!!! info "Hardware — the moisture & density meter's key"
    The DiFluid CoffMeter M1 protects its Bluetooth link, and DiFluid does not publish the way to
    read it, so TilauScope cannot read the meter on its own. If you own an M1, open the meter's own
    app, copy the device key it shows (32 characters), and paste it in the **Key** field below the
    meter. **Verify** then connects to the meter and asks you to fill its cup and press its button:
    the reading it shows confirms the key is right.
    The key stays on this computer and is never sent anywhere. Without it, the green bean's density
    is measured with the scale, as before.

!!! info "Hardware — AirWave PID parameters"
    A collapsible **AirWave PID parameters** section under the AirWave group exposes its full gain
    table (Kp, Ki, minimum fan percentage, inlet limit, mode, ramp) per airflow mode.
    The inlet limit is in degrees Celsius whatever unit the graph is set to, and the ramp is the
    number of fan percentage points the extractor may move in one second.
    It is collapsed by default because the defaults suit the AirWave out of the box — open it only
    if airflow needs tuning to a specific room or drum.


<!-- CAPTURE 4.5 [scene:config_sensors] — the scene also configures a moisture & density meter with a key, so the Green beans group is present further down the tab. Configuration → SENSORS, Roaster Link group reading "Skywalker V2 (TC4-BLE)" with a
Skywalker V2 assigned, and at least one other device detected and connected below it. -->

![the SENSORS tab with at least two devices detected and connected](assets/configuration-4.5.png)

![the AirWave PID parameters section expanded](assets/configuration-4.6.png)

---

## 🔬 DETECTION — how milestones get marked automatically

This tab sets the defaults of the four automatic milestones — the boxes
[Roast automation](preparing-a-roast.md#automating-the-start) starts from on every roast, and can
change for one roast — and tunes the algorithms behind Auto First Crack and Auto Dry End: what
counts as a crack, and what counts as the end of drying, in terms specific enough to matter for
your machine and your microphone.

### Charge and Drop

**Enable automatic Charge detection & marking** and **Enable automatic Drop detection & marking**
turn on the automatic CHARGE and DROP. Charge is marked when bean temperature plunges as the
beans go in (from above 77 °C / 170 °F), and placed one reading before the plunge; a gentle slope
before it, a burner easing off, is not taken for it. Drop is found by the fall that follows, when the
machine is opened to ventilate it: bean temperature 8 °C / 14 °F under its peak and still falling
fast, by 20 °C / 36 °F a minute or more for 12 seconds. It is looked for once
[first crack](glossary.md#fc--first-crack) is marked, no earlier than 7 minutes into the roast, and
from a peak above 160 °C / 320 °F. A wrong reading or a noisy probe is not taken for a
drop, nor is a burner cut with the beans still in. Without first crack marked, no DROP is marked
automatically: mark it by hand, or let the [drop door contact](hardware.md#drop-door-contact) mark it.
The probe keeps reading the hot drum for a moment after the beans leave — a couple of seconds on
most roasters, about 6 on the Skywalker V2 — so the mark comes about 25 seconds after the
beans come out, later when the machine cools slowly, and is placed back where they left. The cooling
that AUTO or the plan's alarms start at DROP waits for that mark: to cool without delay, press the DROP
button as the beans come out, or fit the drop door contact. A
[crash](glossary.md#crash) after first crack slows the climb without making bean temperature
fall, so it is never taken for a drop. The boxes are the same settings as Artisan's Auto Mark
boxes: changing them there changes the defaults too. An alarm or an event button that turns them on or off
during a roast acts on that roast only.

The line under the boxes shows the [drop door contact](hardware.md#drop-door-contact). When it shows
**Closed**, the door marks DROP the moment it opens, even with the Drop box unticked, and the curve is
no longer read for it. The curve takes over again, if the box is ticked, when the probe has been
silent for more than 30 seconds or no contact is wired.

### First Crack (FC)

First crack is called on **bean temperature**, not on sound: TilauScope waits for BT to reach the
first-crack target set in **Artisan → Phases**. Cracks are a corroborating signal — a burst of them
heard at or above that target calls first crack sooner than temperature alone would. Colour plays no
part here.

**Enable automatic FC detection & marking** turns the algorithm on. Three parameters shape it:

- **Temperature tolerance** — how far BT may sit either side of the target. It sets where TilauScope
  starts listening (target minus the tolerance) and the point past which first crack is marked
  whatever happens (target plus the tolerance). Narrower trusts the target; wider gives a missed
  crack burst more room. The line under the field spells the resulting band out in full, so there is
  never a figure to work out by hand.
- **Cracks to confirm** — how many cracks must be heard to call first crack early, once the target
  is in reach.
- **Listening window** — how long a crack keeps counting toward that total.

The tolerance is shown in the unit your graph uses. With no first-crack target set in Artisan, the
band falls back to 195–200 °C and the line under the field says so.

!!! note "Auto first crack has two prerequisites"
    It needs a **crack counter** among your devices — an acoustic channel for TilauScope to bind
    to. Without one the box can still be ticked, and the tab says so in place of the usual
    explanation: *No crack counter among your devices*. It also only starts looking **once dry end
    is marked**, by hand or by the Dry End automation below.

### Dry End (DE)

**Enable automatic Dry End detection & marking** turns on a different kind of detection: it
watches the convergence of the [BT/ET RoR](glossary.md#ror--rate-of-rise) ratio, the slope of the
gap between the two probes, and BT's progress toward the Dry End target — the same target that
must be set in **Artisan → Phases** for [Auto Dry End](preparing-a-roast.md#automating-the-start)
to do anything. Colour is used as a bonus signal where a colour device is configured.

![the DETECTION tab, First Crack and Dry End groups](assets/configuration-4.7.png)

<!-- CAPTURE 4.7 [scene:config_detection] — Configuration → DETECTION, the whole tab: the Charge and Drop group
at the top (Charge ticked, Drop unticked), then the First Crack group with
Temperature tolerance at 5 °C and the band line reading a real target, Cracks to confirm at 4,
Listening window at 35 s, and the Dry End group below. Capture on a machine that has a crack
counter, so the status line is the grey one, not the peach warning. -->

---

## 🌐 INTEGRATIONS — outside services

### MQTT Broker

**Broker URL**, **Port**, **Topic**, **Username**, **Password**, and a **Test Connection** button
that checks the connection before it is relied on. The test uses the password as typed; it is
stored only when you press **Save**, and it follows the broker if you later change its address,
port or user. This is what the
[ambient humidity tracking](beancave.md) and any [MQTT-fed device](the-window.md) depend on.

**TLS** encrypts the link to a broker that asks for it — see [TLS](glossary.md#tls). Ticking it
moves the port from 1883 to 8883, the usual pair, unless you have entered a port of your own, in
which case yours is kept. The broker's certificate has to come from a recognised authority; a
certificate the broker issued to itself is refused and the connection fails.

**Protocol** is the version spoken to the broker: **MQTT v3.1**, **MQTT v3.1.1** or **MQTT v5**.
Leave it on v3.1.1, which every broker accepts, unless yours states otherwise.

**Timeout** is how long the broker is given to accept the connection before it is declared
unreachable — a broker on the other side of the internet, or an encrypted one whose handshake
takes a moment, needs more than the three seconds used by default. **Keepalive** is the idle time
after which the connection is checked; see [keepalive](glossary.md#keepalive).

Below the broker settings, **Sensors** lists the individual readings taken from that broker. Each
line names one sensor: an **ID** to refer to it by — each sensor has its own, two lines cannot share
one — the **Topic** it is published on, the
**Command** — the field to read inside the message when the message carries several values —
a **Multiplier** and **Divider** to bring the raw figure into the unit you want, and the **Unit**
that figure is then expressed in. Every cell is edited directly in the list.

**Unit** is where you declare that a sensor publishes a temperature: **°C**, **°F**, **W** for a
power reading, or the dash for anything else — humidity, fan speed, pressure. A power sensor named
**roaster** or **extractor** with the unit **W** feeds the [Energy](energy.md) view; for a line whose
topic ends in *Power*, the buttons **⚡ Use as roaster** and **💨 Use as extractor** under the list
set both at once, and **Extractor is plugged into the roaster meter** says that one meter counts
both — see [Energy](energy.md#setting-up-a-meter-step-by-step). The line the Energy view uses shows
⚡ (roaster) or 💨 (extractor) in place of its line number. Below the list, **Without a meter**
says where the roaster's energy comes from when no meter is set, and offers **Heater power** when
TilauScope has no power figures of its own for the roaster — see [Energy](energy.md#where-the-estimate-comes-from). A temperature is converted on
arrival into the unit the application is working in, so a probe publishing in Celsius reads
correctly during a Fahrenheit session and the other way round. Multiplier and divider are applied
first, the conversion second: a probe sending tenths of a degree needs a divider of 10 *and* its
unit set. A sensor left on the dash is recorded exactly as published, whatever the session unit. **Add sensor** appends a line, **Delete** removes the selected one,
and **Check sensor** reads the selected sensor once from the broker and reports the value it
obtained. A sensor whose topic happens to be silent at that moment is still kept — the check is
there to confirm a reading, not to grant permission.

The list is saved along with the rest of the settings when the window is closed with **Save**, and
discarded on Cancel. An ID that another line already carries turns red, with a note under the list,
and **Save** is refused until one is renamed — capitals and spaces around the name do not make two
names different. **Save** is also refused for a line that has a topic but no ID. It can be edited whether or not the broker is reachable; only **Check
sensor** needs a live connection.

A sensor only ever shows what its publisher sends. Two settings on the publishing side decide
whether a reading is there when a roast starts: messages have to be published as
[retained readings](glossary.md#retained-reading), so the last known value is handed over the
moment TilauScope subscribes, and the publication interval has to be short enough to be useful —
thirty seconds or less. Without the retained flag a channel stays empty until the publisher
speaks of its own accord, which on a home automation gateway can take several minutes. When that
happens the channel reads nothing, and the topics still silent half a minute after connecting
are named in the diagnostic log.

**Poll request topic** and **Poll every** cover the other half of the problem, for a sensor that
reports too slowly rather than not at all. Rather than wait,
[polling](glossary.md#polling) asks the gateway for a reading. Fill in the topic the gateway
accepts requests on — a Z-Wave gateway typically publishes it as
`zwave/_CLIENTS/ZWAVE_GATEWAY-<name>/api/pollValue/set` — and choose how often, or leave the
topic empty to never request anything. Below ten seconds the network cannot keep up, so ten
seconds is used instead.

What to ask for is worked out from each sensor's own topic, so there is nothing else to fill in.
A sensor whose topic does not identify a device and a value that way is left alone, and so is
one the gateway refuses or one that never answers — a battery sensor sleeps between its own
reports and cannot be reached in between. Each of those cases is named once in the diagnostic
log, and the sensor is dropped from the rotation rather than asked again every cycle.

![the INTEGRATIONS tab, MQTT Broker group with TLS](assets/configuration-4.11.png)

<!-- CAPTURE 4.11 [scene:config_integrations] — the INTEGRATIONS tab, MQTT Broker group with TLS ticked (port showing 8883),
Protocol on MQTT v3.1.1, Timeout and Keepalive visible, the Poll request topic and Poll every
fields filled in, two sensors in the list, one row selected, and the Unit column showing °C on
one of them. -->


### AI Provider

A status line states whether a provider is configured, and **Configure AI Provider…** opens the
picker. This is what
[filling a bean record from a supplier's page](beancave.md#filling-a-record-from-the-suppliers-page)
needs — nothing that reads or writes a bean record silently sends data anywhere without this
being set up first.

What is sent is the roast, brew or bean data the feature is about, and it is cleaned first:
e-mail addresses, telephone numbers, bank details, file paths, network and device identifiers,
and the operator and organisation names set in Artisan are removed from the request before it
leaves — including from anything you typed yourself in a notes field. The provider is the one
configured here, and TilauScope sends nothing to any AI provider until you configure it.


Your key is not kept in TilauScope's settings. It is handed to the keychain your system already
runs — Keychain Access on macOS, Credential Manager on Windows — and TilauScope asks for it when
it needs it. This matters beyond your own machine: exporting your settings writes *every*
setting into the file, which is how a machine setup is shared between roasters, and a key kept
in the settings would leave with it. One key is remembered per provider, so switching provider
and back does not mean typing it again. An installation that still had its key in the settings
moves it across on the next launch, without asking.

The same is true of the **broker password** above.


### Privacy

Before the very first request to a provider, TilauScope names it and says what the request
carries, what is stripped out of it on the way, and what never leaves the machine at all — your
provider key, your roast files and your bean library stay here. The provider may be outside the
European Union and keeps requests for its own retention period. Answering **Not now** cancels
that request and nothing is sent; answering **Send to …** lets it go and does not ask again for
that provider. Changing the provider, or the model, brings the notice back: what it names is who
receives your data, so a new recipient is announced rather than inheriting an answer given about
someone else. The notice is never raised with a batch in the drum — a request made mid-roast is
refused with an explanation instead, and works normally once the roast is over.

**Location lookup** covers the one place TilauScope needs to know where you are: the online
weather of the [roast setup sheet](preparing-a-roast.md#what-the-coffee-and-the-room-are-doing),
offered when no ambient probe is configured. It reads the temperature, humidity, pressure and
altitude of your town. Finding your town means handing your internet address to a lookup service outside the
European Union, over a connection that is not encrypted, so the first time you use it TilauScope says so and lets you choose between
looking it up and typing the three values yourself — choosing to type them puts the cursor in the
first of the three.

Both answers are shown here with an **Ask me again** button, which forgets the answer so the
notice appears once more the next time the feature is used. A line reading *not asked yet* means
nothing has been granted, and there is nothing to forget.

<!-- CAPTURE 4.13b [scene:config_privacy] — the INTEGRATIONS tab, Privacy group: AI provider disclosure showing
"acknowledged for Gemini" with its Ask me again button enabled, and Location lookup showing
"not asked yet" with its button greyed out. -->

![The Privacy group: the AI notice acknowledged with Ask me again available, Location lookup not asked yet.](assets/configuration-4.13b.png)

![the AI Provider status line, configured](assets/configuration-4.10.png)

---

## 🖨 PRINTING — labels

**Label size** picks the physical size the [green bean and roasted bean labels](labels-and-qr.md)
are generated at: **10 × 15 cm** (a standard pochette) or **7 × 9 cm** (a compact one). The PDF
is built at exactly that size, so the printer should be set to print at 100% — no "fit to page" —
for it to come out at the size chosen here.

**Roasted bean label — Niimbot 50 × 30 mm** shows the five templates of the small Niimbot roast
label, each drawn as it prints on a sample coffee: **Essential**, **Rest**, **Flavours**,
**Gift** and **Roaster**. Click one to choose it (a violet frame marks it); its tooltip says what
it is for. The choice applies from the next label printed. What each template shows is in
[The 30 mm roast label](labels-and-qr.md#the-30-mm-roast-label).

After a thin rule, a sixth thumbnail shows the **Blend** label. It is not a choice: it prints from
the **Roasts** tab when two or three roasts are selected — see
[The blend label](labels-and-qr.md#the-blend-label).

<!-- CAPTURE 4.12 [scene:config_printing] — the PRINTING tab: the Label size dropdown, and under it the five roasted bean label templates with Essential framed in violet, then a thin rule and the Blend thumbnail (two roasts, 60 % and 40 %). -->

![The PRINTING tab: its Label size choice and the five roasted bean label templates.](assets/configuration-4.12.png)

---

## ☕ BEANCAVE — files and currency

**Directories** sets where the green-bean database and the roast files are kept. **Choose…**
accepts only an existing folder TilauScope can write to.

**Currency** sets the currency of green-coffee prices in [BeanCave](beancave.md#price-and-screen-size),
and of the stock values and roast costs worked out from them. Until one is chosen, the system's
currency is used. Amounts follow the system's number format, so the symbol may sit before or
after the figure.

<!-- CAPTURE 4.13c [scene:config_beancave] — the BEANCAVE tab: the Directories group, then the Currency section. -->

![The BEANCAVE tab with the Directories group and the Currency section.](assets/configuration-4.13c.png)

---

## 💾 Back up and restore — Help menu

Artisan's **Help → Save Settings...** keeps Artisan's own settings only. **Help → Back up
TilauScope...** keeps everything in one file: every roast, the BeanCave (coffees, tastings, brew
journal), what TilauScope has learned from your roasts and preheats, and all the settings. They
are saved together because they belong together: the roast plan and the BeanCave are built from
that list of roasts.

Passwords and API keys are not in the [backup](glossary.md#backup): they stay in the system
keychain. Phone pairings and log files are not in it either. Both entries are greyed out during a
roast.

### Back up now

**BACKUP FOLDER** is where backups go, **Documents › TilauScope Backups** until another folder is
chosen. **Back up now** writes a file named after the day, ending in `.tilaubackup`. TilauScope
stays usable meanwhile, and **Cancel** stops the run without leaving a half-written file. A backup
made this way is never deleted by TilauScope.

<!-- CAPTURE 4.15 [scene:backup_window] — Help → Back up TilauScope..., the window as it opens: the four counters, the
BACKUP FOLDER row, Back up now, and AUTOMATIC BACKUP set to On with an extra copy folder marked
Reachable. -->

![Back up TilauScope: what is saved, the backup folder with Back up now, and the automatic backup on with an extra copy on a network share.](assets/configuration-4.15.png)

### Automatic backup

With **AUTOMATIC BACKUP** on, TilauScope makes a backup when it closes, if a roast was saved since
the last automatic one. It never runs during a roast. A small window shows the progress while
TilauScope closes; **Skip this time** closes at once, and the backup is made at the next closing.

**Extra copy — network or cloud folder** adds a second copy of each automatic backup, for example
on a network drive or in a folder your cloud service synchronises. The folder has to be reachable
when TilauScope closes: on macOS, connect to the network share in the Finder first. When it is not
reachable, the local copy is still made and TilauScope says so at the next start; **Check folder**
opens this window. **✕** removes the extra copy.

**Copies to keep** — 3, 5 or 10 — is how many automatic backups stay in each folder; the oldest
go first.

### Restore

**Help → Restore TilauScope...** asks for a backup file, then shows what it holds beside what is
on this computer now. Restoring is all or nothing: everything on this computer is replaced by the
backup, because a BeanCave or a learned plan only makes sense with the roasts it was built from.
Roasts made since the backup no longer appear, but they are not lost: TilauScope first saves the
current state as a [safety copy](glossary.md#safety-copy) in the backup folder, and that file can be
restored the same way.

**Roasts go to** is the folder the roasts are put back in: the one in use on this computer, or the
one they came from on a new computer. **Change...** accepts an empty folder or the roast folder
already in use, never a folder holding other files, since restoring replaces its content. The
BeanCave goes back with the roasts when it lived in the same folder.

**Restore and restart** checks the file, makes the safety copy, then closes TilauScope and opens it
again with the backup in place. A message confirms the date of the backup restored; enter your
passwords and API keys again (AI assistant, MQTT) from **Open settings**.

The restore happens only if TilauScope really closes. Answering **Cancel** when it asks to save
the roast on screen, or starting a roast while the safety copy is being made, cancels it: nothing
is restored, and the roasts made since are kept. Restore again once the roast is over.

A file that is damaged or incomplete is refused, as is a backup made by a newer version of
TilauScope: update first. In both cases nothing is changed.

<!-- CAPTURE 4.16 [scene:restore_preview] — Help → Restore TilauScope..., the preview of a backup: the file and its date,
the IN THE BACKUP / ON THIS COMPUTER counts with "1 more" on Roasts, the replacement warning, the
Roasts go to row, and Restore and restart. -->

![Restore TilauScope: the backup beside this computer, the replacement warning, where the roasts go, and Restore and restart.](assets/configuration-4.16.png)

### Restore on a tablet or a phone

The Android, iPad and iPhone apps read the same file, so that the coffees and roasts of the computer
can be used there. A backup made by the BeanCave application works too.

1. On the computer, make a backup with **Help → Back up TilauScope...**, then **Back up now**.
2. Bring the `.tilaubackup` file to the device: by AirDrop, by cable (into **Downloads** on Android)
   or through a cloud folder such as iCloud Drive or Google Drive.
3. In the app, open **Settings › BeanCave**, touch **Restore a backup…** and choose the file.
4. The app shows what the device holds beside what the backup holds, and how many roasts would be
   added. Nothing changes until **Restore** is touched.

<!-- CAPTURE 4.17 [scene:tablet_restore] — Settings › BeanCave › Restore a backup… on a tablet, a backup just read: ON THIS
DEVICE beside IN THE BACKUP, roasts to add and already here, Send first… and Restore. -->

![Restore a backup on a tablet: the coffees held here beside those of the backup, the roasts to add, and Restore.](assets/configuration-4.17.png)

The coffees, tastings and brews of the device are replaced by those of the backup: **Send first…**
sends a copy of them elsewhere beforehand. Roasts are only added: those made on the device stay, and
one already there is not added twice. [Saved blends](after-the-roast.md#saved-blends) made on the device stay as
well. The settings of the computer are not applied to the app. A file that is damaged, or made by a
newer version, is refused and nothing changes.

---

## Artisan settings TilauScope keeps fixed

Artisan's **View** and **Roast** menus and six entries of its **Config** menu — **Sampling...**,
**Curves...**, **Phases...**, **Axes...**, **Autosave...** and **Batch...** — are not offered,
and their keyboard shortcuts do not open them either. Neither is Artisan's dashboard view.
In the TilauScope window, **Space**, **Enter** and **P** do not reach Artisan: there they would
turn monitoring or recording off, mark an event or switch Artisan's own PID mode in the middle of
a roast. The roast menu's background and profile
switch are covered by TilauScope's own background curve. **Config → Events...** opens without
its **Config** tab: the [CONTROLS](#-controls--control-names-and-milestone-commands) tab replaces
it.

Two of them are set by TilauScope:

- **Sampling** — one reading per second. Monitoring does not switch itself back on after it is
  turned off, and a finished roast is not sent to a separate viewer.
- **Curves** — Artisan's own graph shows bean temperature, its
  [projection](glossary.md#projection) and its [rate of rise](glossary.md#ror--rate-of-rise).
  Environmental temperature is still recorded and still available to the PID and to alarms; it is
  simply not drawn there. The TilauScope roasting curve is not affected: on a machine with an air
  probe, air temperature can still be traced from its right-click menu.

The other four keep the values already in place: phases, axis limits, autosave, and the batch
counter, which still advances at [DROP](glossary.md#drop).

Artisan's DROP button is always kept shown. Artisan marks DROP by itself whenever that button
is hidden, even with automatic DROP turned off in the roast setup.

A settings or machine file loaded later is brought back to these values as it opens; the file
itself is not modified.

---

## Next

- What each setting here changes on the ground: [BeanCave](beancave.md),
  [Preparing a roast](preparing-a-roast.md), [The guided roast](the-guided-roast.md).
- The one-time wizard that sets the essentials automatically: see
  [Getting started](getting-started.md#first-time-setup).
- Each device — pairing, limits: see [Hardware and peripherals](hardware.md).
