# Devices

!!! abstract "Artisan does / TilauScope adds"
    **Artisan does** — sets what reads the roaster, its extra devices and its ambient sources in
    one large dialog built for every machine and every sensor family, applying most changes as
    they are clicked.

    **TilauScope adds** — the part of that dialog a home roaster uses, in three tabs: what reads
    the roaster, the [extra devices](glossary.md#extra-device) behind the counters, and where
    room conditions come from. Nothing is written until **Save**; **Cancel** leaves everything as
    it was.

Open it from **TilauScope → Devices...**. The entry is greyed out while the roaster is being
read: devices can only change while nothing is sampling them.

What the window does not cover — the connection of a Modbus or network meter, Phidget options,
formulas and curve colours — stays in Artisan's own device settings, one button away from the
tab that needs it.

<!-- CAPTURE 14.1 [scene:devices_roaster] — the Devices window, ROASTER tab, Meter selected with a USB meter and its
port showing. -->

![Devices window with a USB temperature meter and its port selected.](assets/devices-14.1.png)

---

## ROASTER — what reads the temperatures

Choose **Meter** or **TC4 board**.

**Meter** is a list of every [meter](glossary.md#meter) Artisan supports, with TilauScope's own
roaster links first. What appears under it depends on the meter chosen:

- a Bluetooth roaster link (Skywalker V2, SkyCommand V1, Cubean) needs no port — which link to use is
  chosen in [Configuration → SENSORS](configuration.md#-sensors--every-device-by-role);
- a meter on a USB cable shows **USB port**, listing the ports found on this computer;
- a Modbus, S7 or WebSocket meter shows **Open Artisan port settings**, where its connection
  is set.

Choosing the meter already in use keeps the connection settings it has.

**[TC4 board](glossary.md#tc4-board)** shows the **USB port**, the board channel each probe is
wired to — bean temperature, environment temperature and the board's own ambient sensor — and
**Board runs PID firmware**. **Signal smoothing** per channel is folded away: the defaults suit
most boards.

If the roaster is read through a PID controller or an external program, neither option is lit
and the window says so. Nothing changes unless Meter or TC4 board is chosen.

<!-- CAPTURE 14.2 [scene:devices_tc4] — ROASTER tab with TC4 board selected and Signal smoothing open. -->

![The ROASTER tab with TC4 board selected and Signal smoothing open.](assets/devices-14.2.png)

---

## Check the roaster

**Check the roaster**, on the ROASTER tab, tests the whole chain before the first roast: the link,
each temperature probe, the air, the drum and the burner. It takes about three minutes and turns
monitoring on and off by itself, so monitoring and the simulator must be off when it starts. The
roaster must be on, cold, and its drum **empty**. If the window holds unsaved changes, it asks
to save them first.

1. **Link.** TilauScope connects to the roaster and makes sure its burner is off. On a Skywalker V1
   with a Bluetooth box, it also reads the version of the [box](hardware.md#skywalker-v1-box) and says
   when it must be updated.
2. **Temperatures.** For about twenty seconds it counts the readings of the bean probe and, on a
   roaster that has one, of the drum probe (environment temperature). Each is judged on its own:
   missing readings, a probe stuck at zero, two probes that always read the same, or two cold
   probes more than 3 °C apart. With a TilauScope ambient probe connected, each is also compared
   with the room.
3. **Controls.** The air goes from 30 to 60 %, then the drum from 60 to 80 %, and each is put back.
   Each time, say whether you heard or saw the change.
4. **Heat.** Only after you agree: the burner runs at 60 % for one minute, or at the roaster's own
   limit if it is lower, then goes off while the probes are followed for thirty more seconds. Both
   must climb. **Stay beside the roaster.** The step can be skipped.

!!! warning "What protects the roaster"
    Heat is not offered when the air or the drum did not respond, nor when the roaster is already
    above 100 °C. It stops above 150 °C, or if the bean temperature stops arriving. However the
    check ends — finished, stopped, or its window closed — the burner is set to 0 and monitoring
    is turned off. Alarms are held while it runs.

A control the roaster does not have, or that TilauScope cannot drive, is left out. On a
[read-only](configuration.md#machine-profile) roaster, only the link and the temperatures are checked.

The result gives one line per part and, when something is wrong, the first thing to do about it:
*Your roaster is ready*, *It works, one thing to check*, or *Not ready yet*. A roaster used within
the last hour can show its probes apart: let it cool and test again before blaming a probe.

**Compare with last time** puts today's figures beside those of the last check that passed on this
roaster and link: time to connect, readings lost, gap between the probes at rest, rise when heated.
A probe that slowly drifts shows there first.

**Save the report** writes the full record as a text file: the setup, every reading and what was
exchanged with the roaster. The last ten checks are also part of
[Export Logs](getting-started.md#version-and-bug-reports), so a report of a roaster that misbehaves
is best sent right after a check.

The tablet and phone apps have the same check, with the same limits: in their first setup, and with
**Test** on the roaster in **Settings › Devices**.

<!-- CAPTURE 14.5 [scene:roaster_check] — Check the roaster, the result with one thing to check: the two probes read
apart at rest. -->

![The result of a roaster check: everything passes except the bean probe, which reads 5.6 °C from the drum probe at rest.](assets/devices-14.5.png)

---

## EXTRA DEVICES — the counters under the curve

The tab works like the alarm editor: the commands in the bar at the top act on the selected
card, and a card is moved by dragging its grip (⠿).

Each extra device is a card: its name, then one line per reading it provides — the name shown
on its counter, and **Show counter** to put that reading in the
[extra counters](the-window.md#the-readouts) row. Clicking a card selects it.

- **Add ▾** groups what can be added by use — TilauScope hardware, roaster controls, TC4 board
  channels, network sensors and calculated channels — and **Other Artisan device…** searches
  every extra device Artisan knows. Each addition starts with the reading names TilauScope
  expects. Ten devices fit; the count is shown at the end of the bar.
- **Change device ▾** says what the selected card really is. The readings already recorded
  through it and the names you typed stay as they are; only a reading still carrying a
  placeholder name takes the new device's name.
- **Delete** removes the selected card.

Dragging a card moves its recorded readings with it. The order of the cards is the order of the
counters.

An alarm, or a slider set to follow a reading, keeps watching that reading when cards are dragged
or deleted. One watching a reading of a deleted device is switched off when you save.

Formulas, written in Artisan's device settings, keep using the same readings when cards are
dragged or deleted. **Delete** refuses a device whose readings a formula still uses and names
that formula: change the formula first. Artisan calculates the cards from the top, so a card
whose formula uses a reading that has its own formula belongs below that reading's card — a card
placed above it says so.

When the PID regulates on a reading of an extra device, it keeps that reading when cards are
dragged, and **Delete** refuses that device until another PID input is chosen.

Some names do more than label a counter. A reading named for the crack count is the one
automatic first-crack detection listens to: the card says **Used for first crack detection**
under that name, and warns if an edit makes it lose that role.

Each reading has a name of its own. A name another reading already carries — capitals and spaces
around it do not count — is flagged under it with the card that has it, and **Save** refuses to
save until one is renamed. The names Artisan gives a reading it knows nothing about (*Extra 1*,
*Extra 2*) are not names, and may repeat.

TilauAmbient pressure and altitude are read through its temperature and humidity device, so that
card has to sit above them. Adding pressure adds temperature and humidity first, deleting
temperature and humidity deletes pressure too after asking, and a pressure card dragged above
them says it reads nothing.

!!! tip "A roast whose devices look wrong"
    A roast saved by an older version can open with its extra devices showing the wrong type:
    the readings are right, but a card carries another device's name. Select each such card,
    give it its real device with **Change device**, save, then save the roast itself so the
    file keeps the corrected devices.

Settings — the ones TilauScope keeps between sessions, settings files (.aset) and machine presets —
remember which TilauScope device the meter and each extra device are, so they open with the right
devices after an update renumbers them. Settings saved by an older version cannot: if the meter or a
card shows the wrong device after loading them, give it its real device, save, and save the settings
once; they open correctly from then on.

Removing a device that has readings in the roast currently open removes those readings as well;
**Save** asks before doing it.

<!-- CAPTURE 14.3 [scene:devices_extras] — EXTRA DEVICES tab: the command bar, a selected card, one card showing
"Used for first crack detection", and a card being dragged with the insertion line visible. -->

![The EXTRA DEVICES tab with the command bar and device cards.](assets/devices-14.3.png)

---

## AMBIENT — where room conditions come from

Room temperature, humidity and pressure are saved with every roast, so roasts from different
seasons can be compared. Each is taken from one reading of an extra device, or from none.

When a TilauAmbient probe is paired, **Use it for temperature, humidity and pressure** sets all
three in one step and adds the devices it needs.

A reading Artisan takes from a sensor of its own — a Phidget or Yocto humidity or pressure
sensor — is shown as set in Artisan's device settings, and left as it is.

<!-- CAPTURE 14.4 [scene:devices_ambient] — AMBIENT tab with the TilauAmbient probe banner showing, then the same tab
with the three sources set on TilauAmbient. -->

![The AMBIENT tab with an ambient probe configured.](assets/devices-14.4.png)

---

## Next

- Pairing the Bluetooth devices themselves: see
  [Configuration](configuration.md#-sensors--every-device-by-role).
- What each device adds: see [Hardware and peripherals](hardware.md).
- Any unfamiliar term: see the [Glossary](glossary.md).
