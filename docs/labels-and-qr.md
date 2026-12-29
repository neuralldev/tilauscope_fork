# Labels and QR

!!! abstract "Artisan does / TilauScope adds"
    **Artisan does** — nothing here. Artisan has no concept of a printed label or a
    scannable record.

    **TilauScope adds** — printed labels for a roast, a coffee or a storage sack, each
    carrying a QR code, and two ways to scan one back open: a webcam in BeanCave, or a
    phone's own camera.

Labels are covered here as **objects that get printed and scanned**. What a sack label
tracks — the pool of ids, assigning and releasing one — is covered in
[Sacks, stock and conservation](sacks-and-storage.md).

---

## What each label carries

| Label | Printed from | What it shows | Its QR opens |
|---|---|---|---|
| **Roast label** | The Roasts tab → the **Label (PDF)** or **Print label** icon | Bean, origin, roast date, key roast figures, flavour notes, a QR | The roast's record |
| **Green bean label** | A coffee's record → the **Print a label** icon | Supplier, crop, process, variety, altitude, moisture, water activity, cupping notes, a QR | The coffee's record |
| **Sack label** | The sack labels tool (see [Sacks, stock and conservation](sacks-and-storage.md)) | A label id and a QR — nothing else | Whichever coffee currently holds that id |

Roast and bean labels print as a PDF sized to the label itself — 10×15 cm by default, or 7×9 cm
for a compact pochette, set once in [Configuration → 🖨 Printing](configuration.md) — so any
printer set to print at 100% (no "fit to page") puts it straight onto a sleeve of that size, no
cutting needed. Sack labels print directly to a Niimbot thermal printer, sized for its 50×30 mm
roll.

In the Roasts tab, select a roast and click the **Label (PDF)** icon, then choose where to
save it. The label uses that roast's saved data and linked coffee, independently of the curve preview.

Labels are printed from BeanCave only, once a coffee or a roast is selected there. At the end
of a roast, save the result form first: the roast then appears in the Roasts tab, with the
weight and colour just entered.

When the coffee is a blend, both the roast label and the green bean label carry a blend
chip followed by its composition: each component with its share, or its name alone when
no share is recorded.

<!-- CAPTURE 4.1 — a printed roast label PDF, new light treatment: no dark header
     band, the coffee name in deep brown ink on the paper, an accent rule under the
     masthead, the bean mark alone in the top corner. Print a roast label for a blend
     so the MELANGE chip and its ratios show. -->

![A roast label in the light treatment: the blend chip with its composition, the flavour notes, and the green and roasted weights.](assets/labels-and-qr-4.1.png)
<!-- CAPTURE 4.1b — the same treatment on a green bean label: print one from a
     coffee's record, blend, with cupping notes filled in. -->

![A green bean label in the light treatment: the blend chip with its composition, and the cupping notes.](assets/labels-and-qr-4.1b.png)

---

## Printing on the Niimbot

Roast labels can also print directly to a paired Niimbot thermal printer, in two sizes: a
full spec sheet on an 80 mm roll, or a 50 × 30 mm label on a 30 mm roll, in the template
chosen in [Devices › Printing](configuration.md#-printing--labels). Sack labels and labels for a
bought coffee always use the 30 mm roll.

### The 30 mm roast label

Each template says one thing in large type. All five share the same frame: the country (and
farm) over the coffee's name in bold, and a black band at the foot with a bean, the
[roast level](glossary.md#roast-level) as a gauge and its name, and the roast date.

| Template | What it shows |
|---|---|
| **Essential** (the default) | The coffee's name in large type, its process and altitude, and a QR to the roast's record. |
| **Rest** | The day the coffee is ready to brew, in large type, then a bar from the roast to the end of its best window, with its best day and the day it stays good until. |
| **Flavours** | Three tasting notes in large type. |
| **Gift** | The name, country, farm and altitude, and the notes, centred, with no figures: to give a bag away. |
| **Roaster** | The country and the green coffee's density, then the colour, total time, development time and weight loss in four boxes, the drying and Maillard phases as a bar, and a QR. |

The notes are the first three found in the cup when the roast was
[tasted](after-the-roast.md#tasting), else the coffee's own notes. The dates of **Rest** come
from the same rest window as the [Planning](brew.md#when-a-coffee-is-ready) calendar: they depend on the roast's
colour, and a coffee roasted for espresso is ready 3 days later than one roasted for filter.
A roast without a colour reading prints no gauge and no level name; **Rest** then counts as for a
medium roast. A detail the coffee has no value for is left out rather than printed empty, and a
name too long for its line is set smaller, then cut with "…".

**🖨 Print label** is offered once the printer is ready and a single roast is selected. It
opens a preview with a copies count, then prints in the background. The label
is sent to the printer once, whatever the count, and the printer puts the copies out one by one.
Printing is refused, with a plain explanation rather than a silent failure, when the roll is
out of labels, when the loaded paper isn't recognised, when it doesn't match the size the
label needs, or while another label is still printing.

While BeanCave is open, the printer's status keeps itself current: an open cover shows within a
few seconds, and a printer that stops answering — switched off, or gone to sleep — shows
**Printer: Not responding — check it is on**. In the Roasts tab, the state is a dot on the
**Print label** icon, and its words are in the icon's tooltip. Every print button stays unavailable until the
printer answers again.

### The blend label

Roasts mixed after roasting — two or three of them, poured into one bag — get one label of their
own. Select the two or three roasts in the **Roasts** tab: the **Blend these roasts** icon, two
beans side by side, then appears at the end of the icons.

<!-- CAPTURE 4.20 [scene:cave_blend_icon] — the Roasts tab's head with two roasts compared: the
     two names and their colour chips, the comparison's icons with the blend icon last. -->

![Two roasts compared in the Roasts tab: the blend icon, two beans side by side, at the end of the icons.](assets/labels-and-qr-4.20.png)

It opens **Your blend**:

<!-- CAPTURE 4.21 [scene:cave_blend_dialog] — Your blend on two coffees split 60 / 40, named Morning espresso: the bar in the
     comparison's colours, the 60 / 40 split lit under it, the label as it will print, one copy, Print, Cancel and Save. -->

![Your blend: its name, the split bar at 60 / 40 in the curves' colours, three quick splits, the label as it will print, the copies, Print and Save.](assets/labels-and-qr-4.21.png)

- the blend's name, made from its coffees until you type your own. It names the blend in
  BeanCave and is not printed;
- a bar split into one segment per roast, in the colour its curve is drawn in, with its share in
  large type. Dragging a handle moves the share between the two roasts on either side of it, so
  the total always stays 100 %; any split from 1 % to 99 % is allowed. With the keyboard, Tab
  picks a handle and the arrow keys move it by 1 %. Three quick splits sit under the bar;
- the label as it will print, drawn again with every change;
- the number of copies, then **Print**. The window stays open, and the progress of the labels
  shows beside the buttons, with its ✕ to stop after the label being printed;
- **Save**, which keeps the blend — see [Saved blends](after-the-roast.md#saved-blends). A label
  can be printed without saving the blend, and a blend saved without printing.

The label gives each roast a row: its coffee's name and its share, then its country and its
notes — with three roasts, its notes alone. The notes come from the cup, as for the roast label.
A roast whose coffee is no longer in BeanCave takes its row under the roast's own title.
The black band at the foot gives the day the blend is ready to brew — the day its last roast is —
and the date of its youngest roast. The blend label needs the 30 mm roll, and is refused for the
same reasons as the roast label: no labels left, or a roll that was not recognised.

When TilauScope is still looking for another Bluetooth device that is switched off — an
AirWave turned off after the roast, for example — the printer takes a little longer to show as
ready, usually under half a minute.

### On the Android and iPad apps

The apps print the same labels on a Niimbot B21S or B1, declared in **Settings › Devices**. The
roast label prints from the printer icon at the end of a roast's actions, in **BeanCave › Roasts**,
and its dot says whether the printer is found. As on the computer, a roll with no labels left
prints nothing: the app says so, and asks for a new roll.

The blend label is there too. In **BeanCave › Roasts**, touch the blend icon — two beans side by
side, beside the search: it lights up, and each roast you then touch takes a number, 1 to 3, in
its colour. Touch a numbered roast again to take it out. From two roasts on, the panel beside the
list shows the blend's name, the same bar as on the computer, with a handle to drag between each
two roasts and three quick splits under it, then the label as it will print, **Save**, and
**Print** with the name of the printer under it. A roast whose coffee is no longer in BeanCave
goes on the label under the roast's own title, as on the computer. The apps print one label at a
time, with no count of copies. **Save** keeps the blend and shows it among your
[saved blends](after-the-roast.md#saved-blends). Touch the blend icon again to leave the blend:
the list and the roast shown before come back. A label already printing comes out in full, even if
you leave the blend or the Roasts tab meanwhile.

<!-- CAPTURE 4.22 [scene:tablet_blend] — BeanCave › Roasts on a tablet, the blend icon lit: two roasts numbered 1 and 2 in
     their colours, the blend's name, the bar at 60 / 40 with its handle, the label as it will print, Save, and Print for a
     Niimbot B1. -->

![The blend on a tablet: two roasts numbered in the Roasts list, the blend's name, the bar at 60 / 40, the label as it will print, Save and Print for the Niimbot B1.](assets/labels-and-qr-4.22.png)

On a phone, the list narrows while you pick, to leave the bar and the label room beside it.

<!-- CAPTURE 4.23 [scene:phone_blend] — the same on a phone, in landscape: the list narrowed to three numbered roasts,
     the blend's name, the bar with two handles at 50 / 25 / 25, the label, Save and Print. -->

![The blend on a phone: the list narrowed to three numbered roasts, its name, the bar with two handles at 50 / 25 / 25, the label, Save and Print.](assets/labels-and-qr-4.23.png)

### While a label is printing

Every print in TilauScope — a roast label, a recipe card, a batch of sack ids — reports the
same way: a small pill in the corner of the window, described in
[While the app is working](the-window.md#while-the-app-is-working). The window stays usable
throughout, and the printer's own state stays where it always is, so a print never hides
whether the printer is ready or how many labels are left on the roll.

A run of several labels counts them — *3 of 12* — and offers **✕**, which stops the run
**after the label currently coming out**: one already moving through the print head cannot be
recalled. The pill then reports how many were actually printed, and only those count against
the roll. Closing the window mid-run does the same thing: the run stops after that one label
rather than carrying on for a window that is no longer there.

A finished print says so in the pill and disappears on its own; nothing has to be clicked
away. A failed one turns red, names what to do, and stays until it is dismissed. The one
message that still interrupts is the roll running low, because that is a change of paper to
make before the next batch, not a result to read.

Now and then the printer receives a label but never reports it finished. The pill then turns
red with **Not confirmed — check the label**: the label may have come out correctly, or blank.
Look at it before printing again, so a good label is not printed twice; a run of several labels
stops at that one. For a sack label, its number counts as used either way, so it can never end
up on a second bag — if it came out blank, print it again from **Reprint**. A print that never
reached the printer — no answer, or the cover open — stops before anything is sent, and says
why.

!!! info "Hardware — Niimbot B21S or B1"
    Printing needs a paired Niimbot B21S (or B21) or B1. Its model is read from the printer
    itself, and the screens and messages about printing name it. The printer identifies its own paper roll
    automatically; recognising a roll it has never seen needs an internet connection the
    first time, after which that roll size is remembered.

![the print preview with the copies count](assets/labels-and-qr-4.4.png)
![a print blocked with a plain-language reason](assets/labels-and-qr-4.5.png)

---

## What a label can spell

Labels print the text as it was typed. Accents and other marks are kept, and a name written
in Greek, Cyrillic, Arabic, Hebrew, Chinese, Japanese, Korean or Vietnamese prints in its own
script — Arabic, Persian and Hebrew read right to left, as they should. Earlier versions
dropped accents and could leave a non-Latin name blank.

Thai is the one exception: it has no letterforms available and prints blank. Written in the
Latin alphabet, a Thai coffee prints normally.

---

## Scanning a label

A printed label can be opened back up two ways.

**From BeanCave, with a webcam.** **📷 SCAN** opens a live camera preview; holding a label
up to it decodes the QR and opens straight to what it points to — the roast card, or the
coffee's record. The camera runs only while this window is open, and stops the moment it
closes.

**From a phone, with its own camera app.** No app or pairing is needed: the label's QR is a
plain web address. Opening it on a phone already on the same network as TilauScope shows the
same record — bean details, or a roast's curve, figures and tasting notes — as a page in the
phone's browser. This path has to be switched on first: tick **Let a phone open records by
scanning a label** in [Configuration](configuration.md#remote-access) and restart. Until then
labels still print and the webcam scan above still works, but a phone scanning one reaches
nothing.

!!! note
    The phone needs to be on the same local network as the computer running TilauScope.
    Off that network, the page simply doesn't load — there is no remote access built into
    this feature.

A sack label works the same way as the other two: scanning it, from either path, opens
whichever coffee currently holds that label. A label not currently attached to any coffee
says so plainly rather than opening a blank or wrong record.

![a print blocked with a plain-language reason](assets/labels-and-qr-4.5.png)
![a bean record page open in a phone's browser](assets/labels-and-qr-4.7.png)

---

## Next

- What a sack label tracks, and managing the pool of ids: see
  [Sacks, stock and conservation](sacks-and-storage.md).
- The coffee records these labels point to: see [BeanCave](beancave.md).
- Any unfamiliar term: see the [Glossary](glossary.md).
