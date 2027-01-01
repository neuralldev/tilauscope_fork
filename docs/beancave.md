# BeanCave — your green coffee

!!! abstract "Artisan does / TilauScope adds"
    **Artisan does** — stores the coffee as free text in each roast file. Two roasts of the same
    bag are two unrelated strings, and nothing knows how much of that bag is left.

    **TilauScope adds** — BeanCave: a record per green coffee, with an identity that every roast
    of it points back to. That identity is what makes the rest possible — stock that goes down as
    you roast, a [roast plan](the-roast-plan.md) that learns from previous roasts of *this* coffee,
    and a history you can read.

BeanCave is where a TilauScope setup begins. It opens from **TilauScope → BeanCave**, and the
first time it opens it runs the
[first-time setup wizard](getting-started.md#first-time-setup).

<!-- CAPTURE 3.1 [scene:cave_beans] — the BeanCave window on the Green Beans tab, with several beans in the list and
the four tabs (Green Beans, Roasts, Storage, Library) visible; Roast and Plan on the bean record. -->

![The BeanCave window on the Green Beans tab, with several beans in the list](assets/beancave-3.1.png)

---

## The four tabs

| Tab | What it is for |
|---|---|
| **Green Beans** | The catalogue and the bean records. This chapter. |
| **Roasts** | Every roast, grouped by day and searchable, and reading one back — curve, statistics, tasting. See [After the roast](after-the-roast.md#the-roasts-tab). |
| **Storage** | How your coffee is keeping: [water activity](glossary.md#aw--water-activity), conditioning, sack labels — see [Sacks, stock and conservation](sacks-and-storage.md). |
| **Library** | Roasts other TilauScope roasters published, to read and import, and your own. See [The Library](#the-library). |

---

## The catalogue

The Green Beans tab is where you choose what to roast. The catalogue is a readable list, not a
spreadsheet: each coffee on three compact lines — its name, its origin, then what decides the
next roast.

**Search** — *Search name, country, farm…* filters as you type.

**Show** — *Show: in stock* narrows the list to what you can actually roast today; *Show: all
coffees* brings the rest back. A coffee you have finished stays in the database, with its history
intact: out-of-stock coffees always sit at the bottom of the list, and while only the stock is
shown they fold behind one line, *Out of stock · 6 coffees*, which brings them back.

**Sort** — *Sort: To roast first* puts on top the coffee that keeps worst: a
[water activity](glossary.md#aw--water-activity) flagged as a storage risk first, then the oldest
harvest, then the coffee left longest since its last roast — a coffee never roasted comes before
any. *Sort: Name* lists them alphabetically. Both choices are remembered.

When BeanCave opens, or when you come back to it, it selects the coffee loaded in TilauScope for
the current roast, if that coffee is in the catalogue. Otherwise the record shows the first
coffee of the list as filtered and sorted. If none matches, the record is empty.

**Double-click** a coffee to open the **Roasts** tab narrowed to its roasts. A single click only
selects it: the Roasts tab keeps whatever it was showing.

Each entry's third line reads the stock in grams and in **batches** — *≈ 2 batches*, at the weight
of the coffee's last roast — then when it was last roasted, or *not roasted yet*, and a dot for its
water activity: green when typical, amber or red when it sits outside the usual range, with the
word that says why, grey when it was never measured. Badges answer the remaining questions:
**TO TASTE** when the last roast has rested past its degassing and has not been tasted yet,
**BLEND**, and the year of a harvest two or more years old — *Harvest is 2 years old*.

!!! note
    An empty list after filtering says so — *No bean matches the current filter.* — rather than
    looking like an empty database.

### Your coffees on the world map

Two icons beside the search switch the tab between the list and a world map of the same coffees.
BeanCave always opens on the list.

- A country you have in stock is green, with the weight left. One whose coffees are all finished
  stays on the map, in grey, marked *empty*. The other coffee-growing countries of BeanCave's list are a darker
  grey, and can be picked too.
- **World**, **Central America**, **South America**, **Africa** and **Asia** bring a region closer.
  Pointing at a country shows its name at the top of the map.
- Click a country to keep only its coffees under the map; click it again, or *All countries*, to
  see them all. Click a coffee to open its record.
- A country you have no coffee from offers **New bean from …**, which opens the assistant with that
  country already chosen.

Above the map, on the right: the number of countries in stock and the total weight in the cave. The
search is shared with the list, but the map ignores *Show: in stock*. A coffee whose country is
*Other*, or not filled in, is not on the map; its card is still under it.

When a country is too crowded for its label to fit, it keeps a dot: point at it, or pick its region.

#### On the tablet and the phone

The Android, iPad and iPhone apps have the same map: in BeanCave, **Coffees** tab, touch the map icon at
the top right. Touch it again to go back to the list.

<!-- CAPTURE 3.16 [scene:tablet_map] — BeanCave › Coffees on a tablet with the map icon lit, no country picked: labels with the
     weights, one of them empty, and the coffees under the map. -->

![The coffees on the world map, on a tablet: each country with its weight, and the coffees under the map.](assets/beancave-3.16.png)

- Touch a country, or its label: the map moves closer and shows its coffees, under the map on a
  tablet, beside it on a phone. Small countries can be touched slightly to the side; if the wrong one
  is picked, touch the right one on the closer map.
- **World**, or a touch on the sea, goes back to the whole map.
- Touch a coffee to open its sheet in the list.
- A country without coffee offers **New coffee from …** (**New coffee** on a phone), with the
  country already filled in. The button is absent when the coffees are managed on the computer.

<!-- CAPTURE 3.17 [scene:phone_map] — the same on a phone, in landscape, with Ethiopia picked: the map closer to Africa, the two
     coffees of the country beside it. -->

![The map on a phone: Ethiopia picked and brought closer, its two coffees beside it.](assets/beancave-3.17.png)

The colours, the weights and the *empty* mark read as on the computer. The search stays in the
list, and a country without room for its label keeps a dot that can be touched.

<!-- CAPTURE 3.15 [scene:cave_map] — the Green Beans tab on the world map, World region, no country picked: labels with the weights, one of them empty, and the coffees under the map. -->

![Green Beans on the world map: the countries in stock in green with their weight, and the coffees under the map.](assets/beancave-3.15.png)

<!-- CAPTURE 3.2 [scene:cave_catalogue] — the catalogue with a search typed in, narrowed to the matching coffees. CAPTURE 3.3 [scene:cave_badges] — the catalogue rows, cropped, so the badges are legible: blend, old harvest, to taste, out of stock. -->

![The catalogue with the search field in use](assets/beancave-3.2.png)

![A blend entry and an
out-of-stock entry, cropped, so the badges are legible](assets/beancave-3.3.png)

If the library's file cannot be read when BeanCave opens — damaged, or not readable on this
computer — BeanCave says so and saves nothing over it until it is repaired or restored and
BeanCave reopened. Adding a coffee to an empty catalogue at that moment would otherwise replace
every coffee on file with that one. A folder that holds no library yet — the case of a first use —
simply opens on an empty catalogue.


---

## The bean record

A record opens **to be read**, not to be edited. It is laid out in two columns that fit whole
in a small window, and **each zone has its own ✎ Edit dialog** — so correcting an altitude does
not mean re-opening a form with forty fields in it. On a taller window the sheet spreads out
rather than leaving its zones cramped at the top.

| Zone | What it holds |
|---|---|
| **Essentials** | Name, origin, process and supplier; stock (with the batches it still makes), crop year, [SCA](glossary.md#sca-score) score and number of roasts as tiles; the coffee's intention; the flavour notes and the roasting memo. Hovering the stock shows what it is worth once a price is entered. The ✎ beside the flavour notes, or a click on the intention, edits the score, the intention, the notes and the memo. |
| **Roast memory** | The coffee's last roast — see [below](#the-roast-history-of-a-coffee). |
| **Characteristics** | Process, species, varieties and [screen size](glossary.md#screen-size); [density](glossary.md#density), [humidity](glossary.md#moisture-content) and water activity as tiles with their meaning; a blend's components as one bar; the [bean family](glossary.md#bean-family) and what it does to the pace of the roast. |
| **Provenance** | Farm, altitude, supplier, purchase price. |
| **Sacks** | The labels of this coffee's bags, when it has any, and **🌱 New crop** — see [Sacks, stock and conservation](sacks-and-storage.md). |

Under the record, **Roast this coffee** opens the [roast setup sheet](preparing-a-roast.md) for
it, and **Plan** opens the same sheet on its PLAN tab, to see — and compare — what a batch of it
would look like before roasting it. After them, a group of icons shares the coffee: **Print a
label** (a PDF label for its bag), **QR code**, **Shareable card (image)** and **Share this
coffee…**; resting the pointer on an icon names it with a line of help. The bin at the far end deletes the record, after asking, and gives its sack
labels back to the pool.

Each zone's edit button states what it covers — *Edit name, origin, year and stock*, *Edit farm,
supplier, altitude and price* — so there is no guessing which dialog holds which field. Editing a zone
changes **only** that zone: *Only this section is changed. Save writes the record immediately.*

<!-- CAPTURE 3.4 [scene:cave_record] — a complete bean record on a blend that has been roasted and tasted, with a price, a screen size and a sack: both columns visible, Roast memory showing its Next time line. -->

![a complete bean record, all zones visible](assets/beancave-3.4.png)

![One zone editor open,
ideally Essentials](assets/beancave-3.5.png)

### Weighing and measuring from the record

**Stock** accepts a live weight: with a scale configured, clicking the ⚖ reading captures the
exact figure instead of a typed approximation — *With a scale configured, click the ⚖ reading to
capture the exact weight.* The reading behaves as on the [Roast Setup sheet](preparing-a-roast.md#weighing-from-the-scale): a scale that has
gone idle is asked again for about a minute and tapping the empty value asks once more. When the
editor closes, a scale it woke is let go; a scale already connected stays connected. The weight
fields of **New sack** work the same way.

**Density** is entered in g/l, up to 900, and can be measured the same way, from a fixed-volume container, with **Measure**. If no
scale is set up, the dialog says so plainly — *No scale configured* — rather than offering a
button that does nothing. With a [moisture & density meter](hardware.md#moisture--density-meter)
paired and its key set, **Measure** instead reads the meter, which fills the density and moisture
together from a cup of green beans.

An unmeasured density now reads *not measured*, and the roast plan leaves the coffee's structure
alone rather than treating the empty field as a very light bean. Records saved before this
change carried 500 g/l for "empty"; they are cleared the first time the cave is opened, so a
coffee whose density you did measure at that figure needs entering again.

**Water activity** can be measured directly from the record with an AquaGauge. What the value
means for storage is in [Sacks, stock and conservation](sacks-and-storage.md).

**Density**, **Humidity** and **Water activity** each read back what the figure means, in plain
words, right after the value: *790 g/l (dense)*, *12.4 % (moist)*, *0.54 (typical)*. It appears
both in the *Characteristics* zone of the record and in the fields you edit. The comment turns
amber when the value sits outside the usual range, and red when a water activity is high enough
to be a storage risk. Humidity uses the roast plan's own bands: amber below 9.5 % (*dry — old
crop*) and above 11.5 % (*moist*). Water activity reads *bound water* below 0.50; above that, it
follows the zones of [BeanCave › Storage](sacks-and-storage.md), so the record and the Storage tab
agree on the same coffee: amber from 0.61 (*free water*), where *Ages fast* begins, and red from
0.70 (*free water — storage risk*), where mould risk begins. The brew advisor names the same
zones. An unmeasured value says nothing.

**Flavour notes** are entered on the flavour wheel rather than typed as free text, which keeps the
vocabulary consistent from one coffee to the next.

**Intention** is what the cup of this coffee should bring out: **Acidity & florals**,
**Sweetness** or **Body**, or **Not set**. It shows under 🎯 on the record, and the tasting of each
roast of the coffee asks whether the cup brought it out — see
[Tasting](after-the-roast.md#tasting). The intention changes nothing in the roast plan.

### Price and screen size

**Price** is what the green coffee cost per kg, in the currency chosen in
[Configuration](configuration.md#-beancave--files-and-currency). Once it is entered, hovering the
stock on the record shows what the remaining stock is worth, and each roast of this coffee shows what its green cost
— see [After the roast](after-the-roast.md). Leave it at 0 if you do not know it; nothing else
depends on it.

**Screen size** is picked from a short list — *Large — AA, Supremo, 17/18+*, *Medium — AB,
Excelso, 15/16*, *Small — 14/15 and below*, *Peaberry — PB* — using whatever the supplier's
sheet states. Leave it on *Unknown* when the sheet says nothing. When a roast of this coffee is
prepared, the size is written into the roast's properties, so it stays with the roast file. It
does not change the roast plan.

!!! info "Hardware"
    Live weighing needs a [Bluetooth scale](hardware.md#bluetooth-scale); density measurement needs a scale configured as scale 1 in
    Artisan; water activity needs an AquaGauge. Everything else on the record is typed.

![the flavour](assets/beancave-3.7.png)

![the flavour](assets/beancave-3.7.1.png)

---

## Adding a coffee

**Add — expert form**, in the menu of the **+ New bean** button at the top of the catalogue,
asks how you want to start: **From current fields**, which pre-fills from what
you have already typed, or **Blank bean**, which starts fresh. A full expert form follows, with
required fields named up front — *Fill the required fields (\*): name, country, category, process,
species, varieties* — and the reassurance that matters when a bag has just arrived: *Fill what you
know — everything can be refined later from the sheet.*

**Blends** are declared as such, with their components and ratios.

Origins, processes, varieties and blend components are picked from fixed lists, the same in
every editor. A process, variety or component the list does not carry — one typed freely in an
older record, or read from a supplier's page — is shown and saved as **Other**.

!!! tip "The guided way in"
    For a bag that has just arrived, a click on **+ New bean** itself is the better route: it opens
    the **New sack** assistant, which walks through registering a new coffee, restocking an existing one, or opening a new crop year, and
    reviews everything before saving. The expert form exists for when you know exactly what you
    are entering. See [Sacks, stock and conservation](sacks-and-storage.md) for the assistant in
    full.

    When the coffee is already in the catalogue and this is simply its next harvest, select it and
    use **🌱 New crop**, on the Sacks line of its record, instead: it inherits everything that does not change and asks only for the
    new year, the weight, the price and the measurements of the lot.

### Filling a record from the supplier's page

Rather than copying a dozen fields by hand, paste the supplier's URL — *Enter URL of supplier
here...* — and TilauScope fills the record from that page, blends, component ratios and screen
size included. The price is never filled in: a shop page often prices a 250 g bag, sometimes in
another currency, so it is left for you to enter.
The result is presented for review before anything is saved.

!!! note
    This needs an AI provider configured — see [Configuration](configuration.md#-integrations--outside-services).
    Extraction reads a web page written for humans, so **check the result**: it is a first draft
    to correct, not an authority.

The link is cleaned before it is used. Shops append a great deal to an address — campaign tags,
click identifiers, and sometimes a customer, order or session reference tying the page to you —
and all of that is removed: what is fetched and sent for extraction is the product page itself.
Paste the link as you copied it; there is nothing to tidy up by hand.

Only a public supplier page can be read. An address on your own network, or a link that is not
http or https, is refused with a message rather than fetched — that page would be handed to an
outside service, and nothing on your network belongs there. A link that looks public but leads to
your own network, by a redirection or by the name it points to, is refused on the same grounds.

The first time a supplier page is sent to a given AI provider, TilauScope names that provider and
says what the request carries before anything leaves — see [Configuration](configuration.md#privacy).

![the Add New Bean choice dialog](assets/beancave-3.8.png)

![the URL input.](assets/beancave-3.9.png)


---

## The roast history of a coffee

The **Roast memory** zone recalls the coffee's last roast: its date, the
level it ran at — read from how long it developed and how hot it was
dropped, not from its colour — and its weight, then its development, weight loss and colour.
What follows depends on where that roast stands:

- **Not roasted yet** — the first plan starts from the coffee's characteristics.
- **Rested, not tasted** — *Rested 6 days — how did it taste?* with **Taste…**, which opens the
  [tasting](after-the-roast.md#tasting) of that roast.
- **Tasted** — what was tasted, for example *Tasted 18 Sep: Flat, papery*, and the one change the
  next roast makes: *Next time: Burner one notch higher before first crack*.

When the coffee has a [reference roast](glossary.md#reference-roast), the zone opens on
**NEXT PLAN**: the ★ reference, its date and batch number, the level it ran at, its weight, and
its development, weight loss and colour. The last roast follows under **LAST ROAST**, with its
tasting — and with its own development, weight loss and colour whenever the reference is not
used. **NEXT PLAN** also says when the reference is not used, and why — *not used, tasted
Almost since*, *not used, excluded from learning*, or that its roast file was not found while the
roast folder cannot be reached — and turns orange when *the last roast followed it and was off*: the coffee may have changed. A new
harvest without roasts of its own shows the previous harvest's reference it starts from, for
example *★ 2025 crop · #31*. To mark a reference, see
[Marking the reference roast](after-the-roast.md#marking-the-reference-roast).

<!-- CAPTURE 3.10 [scene:cave_reference_memory] — Roast memory on a coffee with a reference roast: NEXT PLAN in its yellow
frame (★ date · batch, level · weight, development, loss and colour), then LAST ROAST with its
tasting line. -->

![Roast memory on a coffee with a reference roast: NEXT PLAN with the reference and its measured facts, then LAST ROAST with its tasting.](assets/beancave-3.10.png)

**All 4 roasts →** opens the **Roasts** tab narrowed to this coffee — curve, key events,
statistics and tasting; see [After the roast](after-the-roast.md) for what it shows. This is the
same history the [roast plan](the-roast-plan.md#how-history-becomes-a-plan) learns from,
which is why keeping records attached to the right coffee matters: a roast filed against the
wrong bag teaches the plan the wrong lesson.

---

## Sharing and printing

A bean record can be exported as a **landscape image sized for social networks**, and so can a
roast — green coffee, roast level, key figures and the curve on one card (see
[After the roast](after-the-roast.md#sharing-a-roast) for the roast card).

Labels for beans, roasts and sacks print from here — a bean's from the **Print a label** icon on its
record — each carrying a QR code that opens the
corresponding record. The **📷 SCAN** button reads those codes with the webcam; a phone camera
works too — see [Labels and QR](labels-and-qr.md) for printing and scanning in full.

!!! note
    Printing and scanning are optional throughout. A setup that never prints a label never sees a
    prompt about one.

---

## Sharing a coffee

A coffee can travel as one file, ending in `.tilaucoffee`: to another roaster who roasts the same
coffee, or to your own other computer. The **Share this coffee…** icon on its record opens
the window, and two tabs choose who it is for.

**With another roaster** packs a starting point: the coffee's record without its stock, bags or
price, its [reference roast](glossary.md#reference-roast), your tasting of that roast and your
brewing settings. Without a reference roast the package carries the record and the brewing
settings only: mark the roast you would roast again with a ★ to include it — see
[Marking the reference roast](after-the-roast.md#marking-the-reference-roast). The roast is
cleaned before it leaves: your name and organisation, the room's temperature, humidity and
pressure, the altitude, and every folder path, computer name or identifier written into the file
are removed, including from your notes. So are its alarms and the programs it would run: a shared
roast never moves a lever or starts anything on the roaster that opens it. The coffee's supplier
stays.

**To another of my computers** packs the coffee as it is here: the record with stock, bags and
price, every roast of it, their tastings, the brewing settings and the brewing journal. Nothing is
removed, and nothing is deleted from this computer. A coffee with too many roasts for one package
is refused with a message rather than written into a file that could not be opened again.

**Save package…** writes the file, by default in your Downloads folder; **Show in folder** then
finds it for sending.

<!-- CAPTURE 3.11 [scene:coffee_share] — the Share this coffee window on With another roaster: IN THE PACKAGE
listing the record without stock, bags or price, the ★ reference roast and its tasting, and the brewing settings; the
note on what is left out of the roast. -->

![Share this coffee, With another roaster: the record without stock, bags or price, the reference roast and its tasting, the brewing settings, and what is left out of the roast.](assets/beancave-3.11.png)

### Importing a coffee

**+ New bean ▾ › Import a coffee…** opens a `.tilaucoffee` file and shows what it brings before
anything changes: who it comes from, the date and the TilauScope version it was made with, then
**WHAT YOU GET**. On an empty BeanCave the **New bean** button sits under the empty-cellar message.
Double-clicking a `.tilaucoffee` file in the Finder or the Explorer opens the same window in
TilauScope.

- **The coffee is new here** — its record joins the catalogue.
- **The coffee is already here** — from another roaster, your record stays as it is and their
  roast joins it. From your other computer, the roasts you do not have yet are added and nothing
  is deleted or overwritten; tick **Replace my record of this coffee** to take that computer's
  record.
- **Every roast is already here** — the window says so, and **Import** stays unavailable: there is
  nothing to add. From your other computer, ticking **Replace my record of this coffee** makes it
  available again.
- **Roasted on another machine** — a warning names that machine: the curve is one to read, not
  to copy.

A file made by a newer TilauScope, a damaged one, or one far larger than any coffee package is
refused and nothing changes. Every imported roast arrives without alarms or programs, a coffee
moved from your other computer included, even if the file still held some. The roasts of a moved
coffee are not taken from stock here: your other computer already took them, whichever record
you keep.

<!-- CAPTURE 3.12 [scene:coffee_import] — the Import coffee window for a coffee shared by another roaster: the origin
line, WHAT YOU GET with their reference roast, their tasting and their brewing settings, and the caption on shared
roasts. -->

![Import coffee from another roaster: who it comes from, what you get, and the reminder that your roast plan does not learn from a shared roast.](assets/beancave-3.12.png)

### What a shared roast is

A roast that came from another roaster is a [shared roast](glossary.md#shared-roast). It is
listed in **Roasts** with a **Shared** badge, and it opens, reads and compares like any other
roast. To roast along with it, select it and use **Background** at the top of the roast: it
becomes the background curve of your next roast, which [Roast Replay](glossary.md#roast-replay)
can follow.

Its tasting line shows the sender's verdict as theirs — *Their tasting: Almost* — to read, not to
edit: it is their cup, not yours. A shared roast that came without a tasting says so, and never
asks you how it tasted.

Your roast plan does not learn from it until you choose to. A line above its figures says so,
with **Learn from this roast**: once a roast suits you — after replaying it, typically — that
button lets the plan learn from it like one of your own roasts. Its badge then reads
**Shared · learning**, and it can be marked as the coffee's
[reference roast](glossary.md#reference-roast) without a tasting of yours: you cannot taste the
sender's cup, so choosing to learn from it stands for your *Yes*. **Stop learning from this
roast** takes it back out; if it is the reference, a confirmation removes the ★ first.

Some things never change, learned from or not: it is never the coffee's last roast on its
record, the sender's tasting never sets the *Next time* change, and it takes nothing from your
stock, roast count or roasted weight — it was roasted elsewhere.

<!-- CAPTURE 3.13 [scene:cave_shared_learning] — the Roasts tab on a shared roast the plan learns from: the Shared · learning badge on its row, the
line above its figures with Stop learning from this roast, and the ★ on its tasting line. -->

![A shared roast the plan learns from: its Shared · learning badge and ★ in the list, the line with Stop learning from this roast, and the sender's tasting.](assets/beancave-3.13.png)

A roast made on another machine is not learned from at all: the line says *Roasted on a
Skywalker V1. Replay it on your roaster: the roast you make will teach your plan.* Follow it on
your own machine; the roast you make is yours, and that one teaches the plan.

Roasts brought from your own other computer are not shared roasts: they count as yours.

---

## The Library

The [Library](glossary.md#library) is where TilauScope roasters publish roasts for each other:
good ones to follow, bad ones so that others avoid the same mistake. It needs an internet
connection and no account. Your own coffees and roasts never depend on it.

<!-- CAPTURE 3.14 [scene:cave_library] — the Library tab: the list of roasts on the left with My machine off, a
roast selected, its roast card on the right, THEIR TASTING with flavours and Import this coffee below. -->

![The Library tab: the community roasts on the left with My machine off, the selected roast's card on the right, their tasting and Import this coffee below.](assets/beancave-3.14.png)

### Browsing

The list on the left shows every published roast, newest roast first: the coffee, the day it was
roasted, its origin and process, and the machine it was roasted on. It arrives ten roasts at a
time: scroll down for the next ones. Search by coffee, country, process or flavour; the search
runs in the library itself, so it finds roasts not yet shown. **My machine**, off by default,
keeps only the roasts made on the same roaster as yours; it fills in blue while it filters.
**Mine** shows the roasts you published. Nothing is downloaded until you open the tab.

Selecting a roast downloads it and shows its full roast card, the same as
[Roast card](after-the-roast.md#sharing-a-roast): key figures, the curve with its rate of
rise, the phases, the settings played and the key moments. The rate of rise is recalculated by
your TilauScope, so it can differ slightly from what its roaster saw. Below the card: their
tasting (or *Not tasted*) with its flavours, and the machine it was roasted on — on another
machine, the curve is one to read, not to copy.

**Import this coffee** brings the coffee and that roast into your BeanCave through the usual
[import window](#importing-a-coffee); it arrives as a [shared roast](#what-a-shared-roast-is).

### Publishing a roast

Any roast of a coffee in your BeanCave can be published, with or without a ★, successful or not.
Open it in **Roasts**, then click the **Publish to the library…** icon. The window lists what goes to the
library — the coffee's origin, process and flavours, this roast and its curve, your tasting, your
brewing settings — and what stays on this computer: your name and organisation, stock, sacks and
price, the room's conditions and altitude, file locations and alarms. The roast is cleaned as for
[another roaster](#sharing-a-coffee). Publishing means agreeing that any roaster may use this
coffee and adapt it. It appears in the library at once.

A roast cannot be published when:

- it came from another roaster — it is theirs to publish;
- its coffee is not in your BeanCave;
- CHARGE or DROP is not marked;
- the system keychain does not answer: TilauScope signs what it publishes with a key kept there.

The library takes a limited number of roasts from each computer per day.

### Withdrawing a roast

Under **Mine**, a roast you published shows **Withdraw from the library**. It leaves the library
at once; roasters who already imported it keep their copy.

### From the tablet

The Android and iPad apps publish too, but only the roasts recorded on the tablet itself: a roast
that came from the computer is published from the computer, so that it never appears twice. In
**BeanCave › Roasts**, open such a roast and touch the green cloud. The same sheet as on the
computer lists what goes and what stays on the tablet; turn on **Any roaster may use this coffee
and adapt it.**, then touch **Publish**. The Library tab opens on it, under **Mine**.

Each device signs with its own key: a roast published from the tablet is withdrawn from that
tablet, under its **Mine**, and a roast published from the computer from the computer. Removing the
app loses the tablet's key, and with it the way to withdraw what it published.

---

## BeanCave on its own, beside Artisan

BeanCave also exists as a program of its own, for macOS and Windows, for roasting with the
official Artisan rather than with TilauScope. It is meant for Artisan only: do not run it while
TilauScope is open.

**Installing and updating.** BeanCave is published with each TilauScope release, on the same
release page: `beancave-….dmg` for macOS, `beancave-…-setup.exe` for Windows. It looks for a newer
build a few seconds after it opens, and on demand from **BeanCave → Check for Updates**; it only
ever offers BeanCave's own installer.

**First launch.** Three steps: where Artisan saves your roasts (BeanCave finds it in Artisan's
settings), where your coffees live (a library already in that folder is kept), and which roaster
you use, so roast plans are built for that machine.

**Roasting a coffee.** **Prepare in Artisan** on a bean record opens the coffee's next roast in
Artisan, with its name, its batch weight, its alarms and its reference roast as the background
curve. Artisan may ask whether to load a profile that is not genuine: answer yes. Keep Artisan open
while BeanCave hands it roasts: started by BeanCave, Artisan reopens the roast it last had loaded
over the one asked for. Roast as usual
in Artisan. When Artisan saves the roast, BeanCave takes its green weight off the coffee's stock,
once per roast.

**After the roast.** In the **Roasts** tab, select the roast, then click the **Record result…** icon: the
roasted weight, colour, defects and notes are written into the roast file itself. Close that roast
in Artisan first: saving it there afterwards would put back what Artisan held.

**A roast made without Prepare in Artisan.** It arrives with no coffee, so it counts neither for
stock nor for the next plans. While such roasts are waiting, a banner at the top of the
**Roasts** tab counts them; **Link them…** opens **Roast Profile Maintenance** on the first one.
Once a roast is linked to its coffee, its green weight is taken from that coffee's stock, once.
Maintenance also opens from **BeanCave → Roast Profile Maintenance...**. Roasts that were already in
the folder when BeanCave first ran are not asked about. A roast recorded by TilauScope on the same
library is never taken from stock again: TilauScope took it when the roast started.

**Settings.** **⚙ Settings** in the header, or **BeanCave → Settings…** (⌘, on macOS), has three
tabs:

| Tab | What it sets |
|---|---|
| **DEVICES** | The scale, the colour meter, the AquaGauge, the ambient probe and the label printer. |
| **LIBRARY** | The library and roasts folders, the currency, the roaster, the label size and the [30 mm roast label's template](labels-and-qr.md#the-30-mm-roast-label). |
| **INTEGRATIONS** | The MQTT broker and the AI provider. |

BeanCave connects its devices when it starts: after you save another device, it offers to
restart now or later.

These settings belong to BeanCave. At its first launch it takes over the devices, MQTT and AI
TilauScope already knows on this computer; after that, a change in one program does not reach
the other.

**Backup and restore.** **BeanCave → Back up BeanCave…** saves the roasts, coffees, sacks,
tastings and BeanCave's settings together, by default into `Documents/BeanCave Backups`, as
`BeanCave-<date>.tilaubackup`. With automatic backup on, BeanCave also backs up when it closes
after new roasts, and an extra copy can go to a network or cloud folder. **BeanCave → Restore
BeanCave…** shows what a backup holds, keeps a safety copy of the current state, then BeanCave
restarts and applies it. A TilauScope backup is refused by BeanCave, and a BeanCave backup by
TilauScope: nothing is replaced. Passwords and API keys stay in the system keychain, and
Artisan's own settings are not in the backup. The
Android, iPad and iPhone apps take a backup of either program: see
[Restore on a tablet or a phone](configuration.md#restore-on-a-tablet-or-a-phone).

The **Use as reference in Artisan** button is not offered on its own: Artisan cannot receive a
background curve that way. The reference roast reaches Artisan through **Prepare in Artisan**.

---

## Roast files

Auditing incomplete roast files, linking one to a green coffee, and recomputing how many roasts
each coffee has is not a BeanCave tab — it opens from **TilauScope → Roast Profile
Maintenance…**. See [Repairing incomplete roast files](after-the-roast.md#repairing-incomplete-roast-files).

---

## Next

- What to configure so all of this works: see [Configuration](configuration.md).
- Tracking bags and keeping condition: see [Sacks, stock and conservation](sacks-and-storage.md).
- Printing and scanning labels: see [Labels and QR](labels-and-qr.md).
- Generating a plan for a coffee: see [The roast plan](the-roast-plan.md).
- Roasting it: see [Preparing a roast](preparing-a-roast.md).
