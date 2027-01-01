# Hardware and peripherals

!!! abstract "Artisan does / TilauScope adds"
    **Artisan does** — talks to a roaster, a scale, and whatever generic serial or Bluetooth
    device its own device dialog can be pointed at.

    **TilauScope adds** — recognition of a set of specific devices by name, so pairing one
    is a search-and-confirm step rather than a manual device-dialog configuration, plus a
    place in **Configuration → SENSORS** to see, add or remove every paired device at once,
    and a [Devices](devices.md) window for what reads the roaster and which extra devices
    feed the counters.

Every device fiche below follows the same shape: what it adds, how it pairs, what changes on
screen once it is paired, and its known limits. Setup fields for a device live in
[Configuration](configuration.md#-sensors--every-device-by-role); this chapter is the
reference for what each device *is*.

!!! note
    Pairing any Bluetooth device here can be done from the first-time setup wizard's
    Hardware step (see [Getting started](getting-started.md#first-time-setup)) or later from
    **Configuration → SENSORS** — both use the same scan. A device removed from SENSORS is
    unpaired immediately.

---

## Roaster link

**What it adds.** A live, two-way link to the roaster: readings in, control levers out. Set
once as the [machine profile](preparing-a-roast.md#telling-tilauscope-which-machine-it-is);
everything downstream — the roast plan, the guided recommendations, the slider labels —
follows from it.

**Pairing.** TilauScope's own roaster link (used by the Skywalker range) connects by USB
cable by default, and needs no pairing beyond plugging it in and selecting the model.
Connecting it over Bluetooth instead is also supported — select the model and pair it like
any other Bluetooth device — and TilauScope switches to that link automatically once paired.

**Checking it.** [Check the roaster](devices.md#check-the-roaster), in **TilauScope → Devices...**,
tests the link, each probe, the air, the drum and the burner, and says what to fix.

**What changes on screen.** Every control slider follows the machine's own range and step,
and the guided assistant's recommendations name gestures that machine actually has.

**Known limits.** A roaster without a supported control link still works in
[read-only mode](preparing-a-roast.md#machines-tilauscope-cannot-drive): readings only, no
sliders, guidance becomes advice rather than a control to move.

**If the Bluetooth link drops.** The roaster cuts its own burner when it loses the link, except with
some [boxes](#what-to-expect-from-it).
TilauScope records the missing readings as gaps in the curve rather than repeating the last
value, keeps reconnecting on its own, and says so on screen. On the Skywalker V2, the burner,
air and drum sliders and the setpoint are greyed out while the link is down, since nothing they
send can reach the roaster; the extractor slider stays usable. This holds for a TilauScope window
opened while the link is already down, and for the guidance buttons that set a lever in one
touch: while the link is down they change nothing and record nothing. Once the link is back,
heat is not re-applied: the sliders come back once the roaster has confirmed its burner output,
the burner slider shows that actual output, and resuming heat or pressing STOP is your decision. A preheat running when the link drops stops, with a message: start it
again once the roaster is back. A burner that does not confirm it is off when the link opens, or that runs
above its command, is also reported on screen.

**If the temperatures stop moving.** On the Skywalker V2 over Bluetooth, the link can stay up while the
readings repeat themselves. When the bean and drum temperatures both stand still for 10 seconds with
the burner on, a message asks you to check the roaster connection. It shows at most once a minute and
does not change the heat: lowering the burner or pressing STOP is your decision. During a TilauPID
preheat, the [preheat protections](preparing-a-roast.md) still apply.

A roaster switched on after monitoring has started is found on its own: TilauScope keeps trying
to connect and says once that the roaster does not answer. Its sliders stay greyed out until it
does.

The Skywalker V1 and the Cubean have no link of their own: each needs a box, described in
[Skywalker V1 box](#skywalker-v1-box).

<!-- CAPTURE 9.1 — the roaster model picker, list open. -->

![The roaster model picker, list open.](assets/hardware-9.1.png)

---

## Skywalker V1 box

**What it adds.** The Skywalker V1 and the Cubean (200 g) have no link of their own. Each reaches the
computer, the tablet or the phone through a small [box](glossary.md#box) plugged into the roaster,
running a program made by the community, its *firmware*.

**Which box.** The first-time setup asks which one you have (see
[Getting started](getting-started.md#first-time-setup)):

| Box | Link | Firmware |
|---|---|---|
| ESP32 for the V1 | Bluetooth | [SkiBeanCommunity](https://github.com/MagnmCI/SkiBeanCommunity/releases), **1.3.0 or later** |
| ESP32 for the V1, Trident | Bluetooth | [SkywalkerRoasterLab](https://github.com/galangl/SkywalkerRoasterLab/tree/main/Trident) |
| Arduino (Leonardo, Micro, Nano) for the V1 | USB cable to the computer | [SkywalkerRoaster](https://github.com/jmoore52/SkywalkerRoaster) |
| ESP32 for the Cubean | Bluetooth | SkywalkerRoasterLab, Cubean version |

A Bluetooth box needs no cable to the computer; it is found nearby once the roaster is on. Some ESP32
boxes can also be reached by USB, directly or through the Bluetooth bridge: a second ESP32, plugged
into the computer, that talks to the box over Bluetooth. The tablet and phone apps use Bluetooth only.

!!! warning "Recent Skywalker V1 roasters"
    Recent V1 roasters have a new main board, known as v3.6. With a SkiBeanCommunity box older than
    1.3.0, they may not receive its orders properly: the heat can cut out while TilauScope still
    shows the burner setting you chose. Version 1.3.0 works with both the old and the new board. The
    Arduino and Trident boxes have not been confirmed on the new board.

**When the box is too old.** TilauScope reads the version of a SkiBeanCommunity box when it connects.
If it is older than 1.3.0, a card says so over the curve, before CHARGE only. Nothing is blocked.
**See how** opens this page, **Later** hides the card until TilauScope is opened again, and
**Don't show again** hides it for good for that version of the box: the choice for a V1 with the old
board that heats well. The tablet and phone apps show the same card, and
[Check the roaster](devices.md#check-the-roaster) reports the version too. A Trident, Arduino or USB
box has no version TilauScope can place, so no card is shown for it.

<!-- CAPTURE 9.10 [scene:box_version_card] — the card shown when the Bluetooth box of a Skywalker V1 is too old. -->

![The card asking to update the box: your box runs 1.2.4, 1.3.0 is needed.](assets/hardware-9.10.png)

### Updating the box

These steps are for an ESP32 box running SkiBeanCommunity.

1. Switch the roaster off and unplug the box from it.
2. On the [releases page](https://github.com/MagnmCI/SkiBeanCommunity/releases), download the `.bin`
   file of the latest version made for **exactly** your ESP32 board, for example
   `esp32-s3-zero.bin`. A file made for another board does not work.
3. Hold the board's **BOOT** button while plugging it into the computer, then release it. The board is
   ready to be written.
4. Open a web installer such as [web.esphome.io](https://web.esphome.io/) in Chrome or Edge, connect
   to the board and install the file.
5. Unplug the board: its light alternates red and blue once it is powered again. Plug it back into the
   roaster and switch the roaster on.
6. Run [Check the roaster](devices.md#check-the-roaster): its **Link** line gives the new version.

!!! tip "The cable matters"
    The cable between the box and the roaster must carry **power and data**. Many thin charging
    cables carry power only: the box lights up and connects, but every temperature reads zero. On an
    ESP32 board with two USB sockets, use the one marked **USB**, not **UART**.

### What to expect from it

**Controls.** The burner and air sliders and their buttons drive the roaster. The V1 takes its burner
in steps of 5 %, so TilauScope rounds the roast plan, the preheat and the slider to the nearest step.
The drum only runs or stops: TilauScope starts it with monitoring (over Bluetooth as soon as the box
is linked, and again after a dropout). The cooling starts at DROP and stops at COOL END, and OFF turns
the box off. There is no environment probe, so no ET is shown. The Cubean's roast plan uses general
values until roasts on it are measured.

**If the Bluetooth link drops.** What the roaster does depends on the box:

| Box | When the link drops |
|---|---|
| SkiBeanCommunity 1.3.0 or later | Everything stops at once. |
| SkiBeanCommunity before 1.3.0 | Everything stops after 10 seconds. |
| Trident, Cubean | **The heat, drum and air stay on** until the link is back. |

!!! danger "Trident and Cubean: stay beside the roaster"
    Nothing cuts the burner of these boxes while the link is down. Keep the computer, tablet or phone
    close to the roaster. If the link does not come back, empty the drum if beans are inside, then
    switch the roaster off by hand: switching it off stops the drum. TilauScope says so on screen
    while the link is down, on the computer and in the tablet and phone apps.

**On the computer, over Bluetooth**, a banner on top of the curve tells what to do while a Trident or
Cubean box is out of reach, during a preheat, a roast up to DROP, or whenever the burner was left on:

| Banner | What it means |
|---|---|
| **Orange**, as soon as the link drops | The roaster may still be heating: stay beside it. The banner counts how long the link has been lost. |
| **Red**, after 30 seconds | Switch the roaster off by hand, after emptying the drum if beans are inside. |
| **Green**, for 10 seconds once the link is back | The burner level the box reports. After a preheat, it also reminds you to start the preheat again. |

The banner blocks nothing and closes by itself once the link is back. It does not appear when the
link drops after DROP, while the roaster cools.

If you switch monitoring off while the link is down, TilauScope stops reconnecting and cannot turn
the burner off. The banner turns red at once and stays: switch the roaster off by hand, after
emptying the drum if beans are inside, then press **It is off** to close the banner. If you switch
monitoring on again instead, TilauScope goes back to reconnecting. Closing TilauScope also removes
the banner, so check the roaster itself before you walk away.

**In the tablet and phone apps**, a card over the curve gives the same warning while the link is down.
If you touch **Stop** during the outage, the app stops reconnecting and cannot turn the burner off. A
red card then stays on screen: switch the roaster off by hand, after emptying the drum if beans are
inside, then touch **It is off**. After DROP, the card appears only if the burner was left on. You can still save the roast or prepare the next one
with the card on screen. The card also closes when a new roast connects to the same roaster, whose
burner is then put to 0. If you close the app, the card is there again when you reopen it. It also
appears when you reopen the app after it closed in the middle of a roast, before DROP.

On every box, the burner and air sliders are greyed out while the link is down, and once it is back
they show what the box is really doing. A preheat cut by a dropout stops, and TilauScope turns the
burner off as soon as the link returns, so the box does not keep heating with nothing in control. On
the tablet and phone apps, the burner is always put back to 0 when the link returns.

---

## AirWave — smoke extractor

**What it adds.** Extracts smoke and, above roughly 30% output, cools the drum — see
[The guided roast](the-guided-roast.md#airflow) for how airflow is used through a
roast.

**Pairing.** Bluetooth, found and confirmed the same way as any other paired device.

**What changes on screen.** The damper slider is claimed automatically for AirWave control
the moment it is paired, and stays available even on a read-only roaster, since the extractor
is a separate device from the roaster link itself. Every move it makes is recorded on the curve
at the exact value sent, marked as the extractor's own rather than as a gesture of yours.

**At a milestone.** The roast plan switches the extractor into the mode it has chosen for the
phase ahead, and sets the output for that phase. Cooling at DROP is the same mechanism, with a
much higher setting.

**Protecting the duct.** Whenever the extractor is connected and running — during preheat and
monitoring as well as during a roast — its inlet temperature is watched, and if the duct goes over its limit
the fan is slowed until it comes back down, then returned to the setting it came from. It only
ever slows the extractor, never speeds it up, and it does not wait for a roast to be recording.
The limit is set per phase and the pace of that correction once for the extractor, both in
[Configuration → SENSORS](configuration.md#-sensors--every-device-by-role).

**Known limits.** Fan output below its practical minimum has little effect; the useful range
starts around 30%. Changing mode makes the extractor briefly adopt that mode's own default
speed before the requested speed is applied — a short blip that comes from the device itself,
and it is visible at every milestone where the plan changes mode.

---

## Omniflux — colour and crack sensor

**What it adds.** Reads roast colour and listens for cracks acoustically, feeding
[automatic first-crack marking](preparing-a-roast.md#automating-the-start) and the
[after-the-roast colour record](after-the-roast.md#weight-colour-and-notes).

**Pairing.** Two distinct paths exist, and they behave differently:

- **A genuine Omniflux unit** connects over a wired sensor link and needs its channels set up
  once in Artisan's own generic sensor configuration, matched to a specific register layout —
  this is the one device in this chapter that is not set up from
  [Configuration → SENSORS](configuration.md#-sensors--every-device-by-role). TilauScope
  detects it automatically once that configuration matches, and quietly does nothing if it
  doesn't.
- **An AirWave can be switched into emulating one**, from a checkbox in the AirWave's own
  SENSORS entry, so a roasting phase feed reaches whatever is listening for it without a
  second physical sensor.

**What changes on screen.** Colour readings and crack detection feed the same milestones and
records as a real Omniflux, whichever path supplies them.

**Known limits.** The wired setup path has no TilauScope screen of its own — it depends on
Artisan's generic sensor configuration being entered correctly, with no on-screen confirmation
if it is not.

---

## TilauAmbient — ambient probe

**What it adds.** Room temperature, humidity and pressure during roasting (the
[AMBIENT window](preparing-a-roast.md#what-the-coffee-and-the-room-are-doing)), and an
acoustic source for [automatic first-crack marking](preparing-a-roast.md#automating-the-start).

**Pairing.** Bluetooth, found and confirmed the same way as any other paired device.

**What changes on screen.** The AMBIENT window appears during roast preparation; crack
detection gains a second possible source alongside Omniflux. Its temperature, humidity and
pressure become the room conditions recorded with each roast once chosen as ambient sources —
one button in [Devices → AMBIENT](devices.md#ambient--where-room-conditions-come-from).

**Known limits.** This is TiLau's own probe design — it needs its own firmware installed
before it will be found at all, unlike the off-the-shelf devices in this chapter. Its
crack-listening sensitivity is a setting of its own, independent of the general first-crack
detection settings in [Configuration → DETECTION](configuration.md#-detection--how-milestones-get-marked-automatically).
The probe is read in the background, once a second: if it stops answering, its channels show no
reading after three seconds while the rest of the recording carries on, and the crack count can
lag the curve by up to one second. A probe built without its room sensor still counts cracks and
watches the drop door; the AMBIENT window then says *no sensor*.

---

## Govee room sensors

**What it adds.** In the Android, iPad and iPhone apps, the temperature and humidity of the roasting
room, read from a Govee Bluetooth thermometer-hygrometer in place of a TilauAmbient. The computer
does not read Govee sensors.

**Which ones.** H5051, H5052, H5071, H5072, H5074, H5075, H5100 to H5105, H5108, H5110, H5174, H5177
and H5179. Govee meat thermometers are not offered.

**Pairing.** None: the sensor broadcasts its readings and the app listens. In **Settings → Devices**, or
in the last step of the first setup, touch the **Room probe** line. The list shows every probe heard
nearby, each Govee with what it reads now, which tells the roasting room's from the living room's. Touch
the right one. There is one room probe at a time: a TilauAmbient or a Govee.

<!-- CAPTURE 9.11 [scene:tablet_room_probe] — Settings › Devices › Room probe on a tablet: a TilauAmbient and two Govee
sensors heard, each Govee with its temperature and humidity. -->

![The room probes heard by a tablet: a TilauAmbient, then two Govee sensors with the temperature and humidity each one reads.](assets/hardware-9.11.png)

**What changes on screen.** The room's temperature and humidity show in the header of the roast screen and
in Roast Setup, serve the plan, and are kept with the roast at CHARGE. A reading stays valid for one
minute, since these sensors broadcast at irregular intervals; after that, a dash replaces it.

**Known limits.**

- **On Android, it needs Android 11 or earlier.** From Android 12 on, the system hides these sensors
  from apps that do not ask for your location, and TilauScope does not ask for it. The Room probe list
  says so on those versions. On an iPad or an iPhone, there is no such limit.
- On an iPad or an iPhone, keep TilauScope on screen: in the background, the readings may stop.
- On Android 10 and 11, keep TilauScope on screen too: after a few minutes in the background, the
  readings may stop. They come back when you return to TilauScope. The roast itself goes on.
- A Govee does not measure air pressure. The preheat counts on standard pressure, which is not
  written to the roast. A [network sensor](#network-sensors-mqtt) set as the room's pressure completes it.
- It does not hear cracks and has no drop door contact: **Crack detection** needs a TilauAmbient.
- Support is based on recorded Govee broadcasts; it has not yet been tried with a real sensor.

---

## Drop door contact

**What it adds.** A switch on the roaster's drop door, wired to the TilauAmbient probe, so
[DROP](glossary.md#drop) is marked the moment the door opens instead of being found from the curve
about 25 seconds later. It marks DROP even when automatic DROP is turned off in
[Configuration → DETECTION](configuration.md#charge-and-drop): it measures the drop rather than
guessing it. While the contact counts in a roast, DROP is no longer looked for on the curve. See
[drop door contact](glossary.md#drop-door-contact).

**Fitting it.** The door is never opened during a roast, so its first opening after CHARGE is the
drop. Parts:

| Part | What it is for |
|---|---|
| Magnetic door sensor, *normally open* type, with a matching magnet (for example a Littelfuse 59135-1 sensor with its 57135-000 actuator) | The magnet goes on the door, the sensor on a fixed bracket beside it. The sensor closes when the magnet is near, so the circuit is closed while the door is shut. |
| 10 kΩ resistor, 1 kΩ resistor, 100 nF capacitor | A firm pull-up and a noise filter, needed on a cable of half a metre beside the motor. |
| Twisted pair, silicone-sheathed near the door, and a 2-pin connector | Runs the 40–50 cm from the door to the probe and unplugs for service. |

Wiring on the probe: the 10 kΩ from **GPIO 10** to **3V3**, the 1 kΩ in series between GPIO 10 and
the connector, the 100 nF from GPIO 10 to **GND**, and the connector's second pin to GND. The probe
then needs its firmware updated to read the door.

!!! warning "Measure the heat first"
    Off-the-shelf magnetic door sensors are rated to about 150 °C. Before buying, tape a contact
    thermocouple where the sensor would sit and read its peak over a full roast. If it is too hot,
    move the sensor further from the glass, or use a high-temperature roller-lever switch pressed by
    the door instead, wired on its *normally open* terminals.

**What changes on screen.** Nothing new during the roast: the door marks DROP exactly as the DROP
button would, placed on the moment it opened. Its state shows in
[Configuration → SENSORS](configuration.md#-sensors--every-device-by-role) under the probe, and
under the automatic DROP box in [Configuration → DETECTION](configuration.md#charge-and-drop):

| State | Meaning |
|---|---|
| **Closed** | Door shut: DROP will be marked when it opens. |
| **Open** | Door open; after a roast, the line gives the roast time of the DROP it marked. |
| **Not wired** | No closed contact seen since the probe connected: DROP comes from the curve. |
| **Offline** | The probe is not connected, which is the case outside monitoring (ON). |
| **Update** | The probe's firmware cannot read a door contact. |

<!-- CAPTURE 9.9 [scene:config_sensors_door] — Configuration → SENSORS, the TilauAmbient group during monitoring with the probe
connected and the door shut: the Drop door line showing Closed. -->

![The TilauAmbient group in SENSORS, its Drop door line reading Closed.](assets/hardware-9.9.png)

**Known limits.** The contact counts once it has been seen closed since the probe connected, so one
that is missing or unplugged never marks a false DROP; DROP then comes from the curve as before. A
cable cut during a roast cannot be told from the door opening, and marks DROP at that moment; undo
it with the DROP button. If the probe restarts during a roast, the contact sits that roast out, and if
the probe is silent for more than 30 seconds the contact waits for it to come back: in both cases
automatic DROP, when it is on, reads the curve again. A contact stuck closed marks nothing: press the
DROP button.

---

## Bluetooth scale

**What it adds.** Live weight capture wherever a weight is entered — batch weight, stock,
brew dosing — instead of a typed approximation.

**Supported scales.** Acaia scales, the Decent Scale (and Half Decent Scale) and the Bookoo
Themis Mini. Acaia is the scale TilauScope is developed and tested with. Decent and Bookoo
support is built from each manufacturer's published Bluetooth protocol and has not yet been
confirmed on the scales themselves.

**Pairing.** Bluetooth, found and confirmed the same way as any other paired device, in the
**Scale** group of [Configuration → SENSORS](configuration.md#-sensors--every-device-by-role).
The list shows every supported scale found nearby, without naming its brand; when several are
in range, each is told apart by its identifier. The scale paired there is the one every weight
capture reads.

**If a Decent or Bookoo scale misbehaves.** Open **TilauScope → TilauScope Debug** (shown in
Expert mode) before anything else, then repeat the steps — open the SENSORS tab, then capture a
weight — and choose **Save snapshot to file**: the snapshot records whether the scale was seen,
recognised and connected, and what it sent. Anything that happened before the window was opened
is not in it.

**What changes on screen.** A small floating scale reading appears next to any field that
accepts a captured weight; clicking the value writes it in.

**Known limits.** TilauScope pairs one scale. A second scale, or an Acaia connected by cable,
is set up in Artisan's own device settings.

---

## Niimbot printer

**What it adds.** Prints roast, bean and sack labels — see
[Labels and QR](labels-and-qr.md#printing-on-the-niimbot).

**Pairing.** Bluetooth. Once paired, TilauScope remembers this exact printer and reconnects
to it directly next time, rather than searching again.

**What changes on screen.** A live printer status indicator appears wherever a label can be
printed. Screens and messages about printing name the printer connected — **Niimbot B1**,
**Niimbot B21S** — and keep that name while it is switched off.

**Known limits.** Supported models: Niimbot B21S, B21 and B1. The B1 Pro and other Niimbot
models are not. See [Labels and QR](labels-and-qr.md#printing-on-the-niimbot) for paper sizes and
constraints.

---

## AquaGauge — water activity meter

**What it adds.** A direct water activity reading for a coffee's storage record — see
[Sacks, stock and conservation](sacks-and-storage.md#measuring-water-activity).

**Pairing.** Bluetooth, found and confirmed the same way as any other paired device.

**What changes on screen.** A floating live reading appears next to the water activity field
whenever it is being edited.

**Known limits.** One coffee at a time — there is no batch-measurement mode.

---

## Moisture & density meter

**What it adds.** A direct green bean reading — moisture, density and bean temperature — feeding
the same fields you would otherwise type or measure with the scale, before a roast and on a
coffee's record.

**Supported meters.** The DiFluid CoffMeter M1.

**The key.** The M1 protects its Bluetooth link, and DiFluid does not publish how to read it, so
TilauScope needs the meter's own device key. Open the DiFluid app, copy the key it shows (32
characters), and paste it in the **Key** field of the **Green beans** group of
[Configuration → SENSORS](configuration.md#-sensors--every-device-by-role). **Verify** connects
to the meter, asks for a measurement on it, and shows the reading to confirm the key. The key stays on this computer and is sent
nowhere. Without it, the meter is detected but not read, and the green bean's density is
measured with the scale as before.

**In the tablet and phone apps.** The meter and its key are set in **Settings → Devices**, and the
key stays on that device. Once the key is complete and the meter is on and nearby, **Test**
connects to it and waits for a measurement started on the meter. *Connected* alone does not prove
the key: with a wrong one, the meter connects but its measurements cannot be read. If nothing has
come after 90 seconds, **No reading** appears; **Check the key** goes back to **Devices**, where
the key can be corrected. The app keeps listening meanwhile, and a measurement that arrives later
is shown as usual.

**Pairing.** Bluetooth, found and confirmed the same way as any other paired device. The list
shows every supported moisture meter found nearby, without naming its brand.

**What changes on screen.** Once the meter is paired and its key is set, a **MOISTURE & DENSITY**
card appears beside the green bean's density and moisture fields: on its own in **Roast Setup**,
and from a **🌾 Measure** button in BeanCave's bean editor and the new-sack assistant. Fill the
meter's cup with green beans and measure on the meter itself, as usual: the card fills with the
three values, and a tap on it writes them into the fields. A value outside a field's range is
left out and said so, and values already there are replaced after one confirmation.

**Known limits.** Only green beans are read. The meter can also measure roasted beans, parchment
and dried cherries, but TilauScope reads them as green and does not use those modes. The
measurement is started on the meter, not from TilauScope.

---

## Colour meter

**What it adds.** A direct roast-colour reading, feeding the same colour fields as a typed or
judged value in the [after-the-roast record](after-the-roast.md#weight-colour-and-notes).

**Supported colour meters.** The Lebrew RoastSee C1 and the DiFluid Omni. The RoastSee C1 is
the meter TilauScope is developed and tested with. Omni support is built from DiFluid's
published Bluetooth protocol, needs Omni firmware V016 or later, and has not yet been confirmed
on the meter itself.

**Pairing.** Bluetooth, found and confirmed the same way as any other paired device, in the
**Color Meter** group of [Configuration → SENSORS](configuration.md#-sensors--every-device-by-role).
The list shows every supported colour meter found nearby, without naming its brand.

**What changes on screen.** Once the meter is paired, a **◉ Colour meter** button sits next to
the colour fields of the roast result form and opens the colour card beside it. Choose
**Whole bean** or **Ground** first, then how many readings to average, from 1 to 5 (the number
is remembered). Measure on the meter itself, as usual: each reading fills the next slot, and the
card shows their average in large type with its roast level, the **spread** (half the gap
between the highest and the lowest reading) and a band from darker to lighter where each reading
is a tick and the average is framed. Click a reading to take it again: the next reading
replaces it in its slot, and until then it still counts in the average. Once every slot is
filled, the next reading replaces the first one, then the second, and so on.

**Save as ground** (or **Save as whole bean**) writes the average into the matching field.
Until **Whole bean** or **Ground** is chosen, the button reads **Choose whole bean or ground**
and stays greyed: the card never assumes the sample. **Cancel**, or closing the form, keeps
nothing. After a save, the next reading starts a new series, and the sample is chosen again.
An Omni states whether the sample was whole bean or ground, and the card selects it by
itself.

**The Omni's scale.** Each time it connects, TilauScope sets the Omni to the SCA Agtron
standard, the scale of TilauScope's colour fields. The setting stays on the meter, so the
DiFluid app shows SCA values afterwards as well.

**If an Omni misbehaves.** Open **TilauScope → TilauScope Debug** (shown in Expert mode) before
anything else, then repeat the steps — open the SENSORS tab, open the roast result form, take a
measurement — and choose **Save snapshot to file**: the snapshot records whether the meter was
seen, recognised and connected, and what it sent. Anything that happened before the window was
opened is not in it.

**Known limits.** Only the Omni's roast colour is read: its colour distribution and its
particle-size analysis are not. The Omni is a bench colour meter, a different product from
Omniflux above, and a different pairing — having one does not register the other.

---

## Network sensors (MQTT)

**What it adds.** A way to bring in a reading from any sensor able to publish to a shared
network broker, rather than only Bluetooth devices TilauScope recognises by name — used today
for [storage-room humidity tracking](sacks-and-storage.md#storage-room-humidity), and for a power
meter on the roaster or the extractor, which feeds the [Energy](energy.md) view.

**Pairing.** Not Bluetooth: a broker address is set once in
[Configuration → INTEGRATIONS](configuration.md#-integrations--outside-services), then each
reading is picked out by naming which topic carries it.

**What changes on screen.** Wherever a network reading is used, a **⚙ configure** control
sets or tests which topic and value feed it.

**In the tablet and phone apps.** The broker and its sensors are set in **Settings → Network**. Each
sensor feeds one reading: the temperature, humidity or pressure of the roasting room, the temperature
or humidity of the [storage room](sacks-and-storage.md#storage-room-humidity), or the power of the
roaster or the extractor. For the roasting room, the room probe
(a TilauAmbient or a [Govee sensor](#govee-room-sensors)) comes first while it reads.

**Known limits.** Read-only: TilauScope reads a value a sensor publishes, it does not
configure or control the sensor itself.

---

## Pairing and scanning, in general

Every Bluetooth device above is found the same way: TilauScope scans continuously in short
bursts while a pairing screen is open, so a device can be turned on after the screen is
already open and still be found. **Configuration → SENSORS** lists what is currently paired
per device family, with a control to unassign one — done immediately, with no confirmation
step to undo it.

Devices seen nearby but not recognised, or recognised but not yet assigned to a role, are
listed separately in the same screen, so a device that isn't working can be told apart from a
device that was never found at all.

<!-- CAPTURE 9.8 [scene:config_sensors] — the SENSORS tab, an assigned device and an "other hardware nearby" entry
both visible. -->

![The SENSORS tab with an assigned device.](assets/hardware-9.8.png)

---

## Alarms: sentences and badges

Alarms appear in two different places, each answering a different question:

- Written as **rule sentences**, they say *when* an alarm fires — see
  [The guided roast](the-guided-roast.md#alarms-written-as-sentences).
- As **colour-coded badges** in the live column, they say *what just fired* — see
  [The TilauScope window](the-window.md).

---

## Next

- Setting up a paired device's parameters: see [Configuration](configuration.md).
- The window controls a paired device ends up driving: see [The TilauScope window](the-window.md).
- Any unfamiliar term: see the [Glossary](glossary.md).
