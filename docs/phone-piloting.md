# Piloting from a phone

!!! abstract "Artisan does / TilauScope adds"
    **Artisan does** — nothing here. A roast is piloted from the computer, full stop.

    **TilauScope adds** — an optional way to pair a phone and pilot the same roast from it:
    the same sliders, the same milestones, the same start and stop, from wherever standing
    at the machine is more convenient than standing at the screen.

This feature is off by default and needs turning on before it can be used at all — see
[Configuration → Remote access](configuration.md#remote-access). Once enabled and the
application restarted, everything below becomes available.

---

## Pairing a phone

**TilauScope Config → Remote access → Pair a phone…** opens a QR code and a link, both
valid for a short time, and only while the dialog is open: closing it ends the code. A fresh
code is a tap away if it expires before it's used. The code carries the computer's address on
your home network — also while a VPN is on, whose address no phone at home could reach.

Opening that link on a phone, on the same network as the computer, pairs it: the phone shows
up in the pairing dialog's device list right away, named automatically from what kind of
phone it is. Each entry says when that phone last connected, so the one you use every roast
is easy to tell apart from one you have stopped using. From there it can be **renamed**, or
**revoked** — revoking takes effect immediately, the next time that phone tries to reach
TilauScope.

A phone that has not connected for **a month** stops being paired on its own and drops off
the list. Nothing is lost: opening **Pair a phone…** and scanning the code again takes a few
seconds. This is what keeps a phone you have sold, lost or simply forgotten from staying
able to reach your roaster indefinitely.

A newly paired phone can watch the roast, but cannot yet steer it — see **Taking control**
below.

!!! note "This is a trust-on-sight pairing, not a login"
    A phone pairs by being shown the code, once, on the same home network — there is no
    account and no password. That is deliberate: it is a convenience for piloting from
    across the room, not a way to control a roast from outside the house. Treat the pairing
    link the way you would a house key.

    TilauScope enforces that rather than trusting it: a phone can only pair, connect or open
    a record page **from an address on your own network**. Anything reaching the port from
    elsewhere — a forwarded port on your router, a network that hands out public addresses —
    is refused outright, whatever code or token it presents. Remote access through a VPN
    service is refused on the same grounds. The page must also be asked for by the computer's
    address, by a `.local` name, or by the name your home router gives the computer (a bare
    name, or one ending in `.lan`, `.home`, `.internal` or `.localdomain`): a page from the
    internet renamed to point at this computer gets nothing.

<!-- CAPTURE 10.1 [scene:pairing] — the Pair a phone dialog, QR and countdown visible. CAPTURE 10.2 [scene:pairing_paired] — the
paired-devices list with one phone paired. -->

![The Pair a phone dialog with its QR code and countdown.](assets/phone-piloting-10.1.png)

![The paired devices list with one phone on it.](assets/phone-piloting-10.2.png)

### Installing it as an app

The phone screen can be added to the home screen like any other bookmark, and opens without
a browser's address bar around it once installed that way. On an iPhone, if the installed
icon asks to paste a pairing link rather than reconnecting on its own, that is expected the
first time — an installed home-screen app keeps its own separate pairing from the browser it
was installed from. Copying the link again from **Pair a phone…** and pasting it in settles
it permanently.

<!-- CAPTURE 10.4 [scene:phone_pair] — the paste-a-link form, first launch from the
home screen. (Add to Home Screen itself is the phone's own share sheet — nothing
TilauScope draws, so nothing it can shoot.) -->

![The pairing form on the phone, asking for the pairing link.](assets/phone-piloting-10.4.png)

---

## Taking control

A paired phone starts as an **observer**: it sees the live curve and readouts, but every
control is greyed out. **Take control** requests it.

In control, the phone follows the computer's rule, never a looser one: a lever greyed out on
the computer is greyed out on the phone too. Every lever is greyed out while monitoring is off
at the computer, and the burner, air and drum while the link to the roaster is down; the
extractor stays usable. The emergency heat cut does not lock the levers, on the phone as on the
computer.

If nobody else is piloting, control passes immediately. If another phone already has it, the
computer is asked to confirm the handover — *"'\<phone\>' wants to take over piloting"* — and
the request is automatically declined if nobody answers within a few seconds. Piloting is
never handed to a phone silently.

**Release control** hands it back to being an observer, so someone else can take it — or the
computer can pilot the rest of the roast directly.

<!-- CAPTURE 10.5 [scene:control_request] — the "Take control" request confirmation shown on the desktop.
CAPTURE 10.6 [scene:phone_roles] — a phone in control vs. an observer phone, side by side. -->

![The Take control request shown on the desktop.](assets/phone-piloting-10.5.png)

![A phone in control beside an observer phone: one offers Take control, the other pilots.](assets/phone-piloting-10.6.png)

---

## The curve

The phone draws the same graph as the computer, on the same scales: identical temperature and
rate-of-rise bounds, identical gridlines, identical curve colours. A height read on the phone
is the same height on the desktop, which is the point — a rate that looks like it is near the
top of the frame has to mean the same thing on both screens.

Readings are shown in whichever temperature unit the application is set to, and labelled with
it. Nothing is converted along the way: the phone displays the computer's own figures.

---

## Controls

Whichever sliders are visible on the desktop appear on the phone, in the same order, with the
same labels and the same limits — hide one on the desktop and it disappears from the phone
too. The list is read afresh each time a phone connects, so a control renamed, re-bounded or
hidden between two connections arrives correct rather than as it stood when the application
started. Dragging a bar moves it live on the phone; letting go is what actually sends the change.
Tapping the value instead opens a scrollable picker, for landing on an exact number rather
than a drag.

If the machine clamps or rounds a value on its way through, the phone's bar snaps to what
was actually applied — unless a finger is still on it, so a correction never fights a live
drag.

<!-- CAPTURE 10.7 [scene:phone_controls] — the control grid, one bar mid-drag. CAPTURE 10.8 [scene:phone_wheel] — the tap-to-enter
picker open on one channel. -->

![The control grid on the phone, one lever being dragged.](assets/phone-piloting-10.7.png)

![The value picker open on one channel, with Cancel and Confirm.](assets/phone-piloting-10.8.png)

---

## Milestones

Rather than a fixed row of buttons, the phone shows where the roast stands in its own
sequence: a line of dots for CHARGE, dry end, first crack and DROP, each filled in once
marked. One big button always offers to mark whichever comes next; a smaller one undoes the
last mark, if it was placed by mistake. Both stay disabled until recording has actually
started — there is nothing yet to attach a milestone to before then.

<!-- CAPTURE 10.9 [scene:phone_miles] — the milestone row mid-roast, two marked, one next. -->

![The milestone row mid-roast: charge and dry end marked, first crack next.](assets/phone-piloting-10.9.png)

---

## Starting and stopping

**Start recording** begins the roast exactly as pressing the button on the desktop would.
Once recording, the same button turns into **STOP**, and stopping opens a choice rather than
ending the roast outright:

- **Save** — ends and saves the roast. Available only once CHARGE and DROP are both marked.
- **Finish on Artisan** — ends the recording without saving, leaving the roast on the desktop
  screen to be completed there — weight, colour and notes still need entering at the
  computer either way; see [After the roast](after-the-roast.md).

- **Discard this roast** — stops, and nothing is saved. Offered only once DROP is marked, and a
  second tap confirms it, since nothing brings the roast back.

When [Batch mode](the-guided-roast.md#several-batches-in-a-row) was chosen on the desktop, the roast
is saved by itself and the sheet offers the same two choices as the desktop:

- **Run new batch** — once DROP is marked, preheats again with the same coffee. If the drum is still
  too hot, it leaves by itself once it has cooled, and the button becomes **Cancel the new batch**.
- **Stop** — ends the series.

<!-- CAPTURE 10.10 [scene:phone_stop] — the stop sheet after DROP: Save enabled, Finish on Artisan, Discard this roast. -->

![The stop sheet on the phone after DROP, with Save, Finish on Artisan and Discard this roast.](assets/phone-piloting-10.10.png)

---

## If the connection drops

Losing the connection does not hand control to anyone else right away. For about ten
seconds, the phone that was piloting keeps its hold on the machine — nothing moves on its
own, and nobody else can take over — while it tries to reconnect. The screen shows this
plainly: a frozen view of the last known readings, a **Reconnect** button, and, for the phone
that was in control, a countdown of how long its hold still has left.

If it reconnects within that window, piloting resumes exactly as it was, with no need to
request control again. If it doesn't, the hold is released and control is free for whoever
asks for it next: the other phones are told at once and offer **Take control** again. The roast itself is never affected either way, since the machine simply
stops receiving new instructions rather than doing anything unexpected.

An **observer** phone that loses connection sees a plainer message — the roast carries on
regardless, since it was never the one steering it.

A phone that leaves the Wi-Fi without closing its connection (out of range, put to sleep) stops
taking messages: the computer lets it go within a few seconds, which frees control, and the other
phones never wait behind it.

!!! note
    A phone showing "view frozen" when monitoring has simply been turned off at the desktop
    is a different, unrelated message from the one above — that one means nothing is
    currently being measured, not that the connection was lost.

---

## Landscape and tablets

Turning the phone sideways moves the curve and the controls side by side instead of stacked.
On a large-enough screen — a tablet, held in landscape — the same layout also shows an extra
reading (the gap between BT and ET) that a phone screen leaves out for space. On a machine
without an air probe, neither ET nor that gap is shown.

<!-- CAPTURE 10.13 [scene:phone_landscape] — the phone in landscape. CAPTURE 10.14 [scene:phone_tablet] — the tablet layout, both zones
visible. -->

![The phone client in landscape, curve and controls side by side.](assets/phone-piloting-10.13.png)

![The tablet layout, with both zones visible at once.](assets/phone-piloting-10.14.png)

---

## Next

- Turning the feature on and its port setting: see [Configuration](configuration.md#remote-access).
- What happens at the end of a roast either way it was stopped: see [After the roast](after-the-roast.md).
- Any unfamiliar term: see the [Glossary](glossary.md).
