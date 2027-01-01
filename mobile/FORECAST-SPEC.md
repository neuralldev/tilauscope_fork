# Keeping the plan's forecast on the tablet and the phone — spec, 2026-12-31

> **Status: D1a, D2a and D3a decided by Tilau on 2026-12-31. Step 1 coded, validated and documented the same day.
> Step 2: first version validated on 2026-12-31, replaced on 2027-01-01 and validated the same day: in BeanCave › Roasts,
> a Curve / Plan choice puts the roast drawn over its plan in the curve's place, with the real and planned values at each
> milestone, burner, air and colour. It replaces the two bars and their panel of figures. D1a still holds: no verdict.**
> Continues [Expert-Forecast-Spec](../wiki/Expert-Forecast-Spec.md), delivered on the computer.
> One Python core and one set of pages: this covers Android, iPad and iPhone together.

## 1. What is missing

The apps compute the plan, draw it behind the roast and can follow it, but the saved roast keeps none
of it. The file holds only what the roast was for (filter, omni, espresso) and its style. So:

- nobody can tell whether the plan was right, on the device or on the computer;
- a tablet roast opened on the computer is set against typical ranges, even when it followed the plan;
- the Journal never says **Tried** for a tablet roast, even on AUTO.

Roasts already saved cannot be completed: a plan computed today has learned from them.

## 2. What the operator gets

Nothing to do, nothing to tick. At START, the app keeps what the plan announces; Save writes it into the
roast, next to what happened: time and temperature of dry end, first crack and drop, then the colour.

| START | Forecast kept | Counts as |
|---|---|---|
| **By hand**, plan ready | The plan at START | Shown, not followed: like Expert on the computer |
| **The plan** or **AUTO** | The plan at START, before any re-anchoring during the roast | Followed: like Guided on the computer (D3) |
| **Follow a roast** | None: it follows that roast, not the plan | — |
| No coffee, machine, level or green weight | None, as today | — |
| Preheat stopped, then START again | A new one, from the plan at that START | As above |
| Next batch | A new one for each batch | As above |
| App closed during the roast, then reopened | The same one: it is in the recovery journal | As above |
| Replay as a simulation | Kept too; the file stays marked simulated, so nothing learns from it | — |

**Next batch differs from the computer.** There, a batch driven by hand without going back through Roast
Setup has no forecast. The apps compute the plan at START, so they have one at no extra cost.

## 3. Rules that do not change

- By hand, a plan shown is not a plan followed: no **Tried** in the Journal, no link to the reference
  roast, not counted in the plan's average error.
- The forecast never changes once the roast has started.
- What a roast teaches the next plans stays as it is. Roasts made with a style still teach nothing.
- What the roast was for is still written as today; the rest calendar and the label do not change.
- A forecast that cannot be made never blocks or refuses a START by hand.

## 4. Steps

**Step 1 — Record, show nothing new on the device.** One visible effect: the computer's review of a tablet
roast shows the plan. By hand, in the Plan page of BeanCave; with the plan or AUTO, the usual verdict too.

**Step 2 — Show it on the device** (D1, D2). Visual mockup first, for a tablet and a phone; no code before
it is approved.

**Not included**: a reliability score for the plan (needs about ten measured roasts), and piloting the
computer from a phone, where the computer records the roast.

## 5. How step 1 is built

- **At START** (`Demo.start`): *The plan* and *AUTO* already compute the plan; by hand, compute it the
  same way (`_roast_plan`) in a `try` that leaves no forecast on failure. Freeze it with the shared
  `build_prediction_snapshot`, `mode="C"`, with this roast's id, coffee, green weight and the level's
  target colour. `origin` is `setup` by hand, `assistant` with the plan or AUTO.
- **During the roast**: `session.forecast` holds the frozen copy. `_replan` only touches the live plan.
- **Recovery journal**: one more key, `forecast`, on the first line. A journal without it still opens.
- **On save** (`Demo._profile`): `complete_prediction_snapshot`, written under the computer's key,
  `tilau_roast_plan_snapshot`. A colour or weight entered later needs nothing: every reader compares with
  the roast's own values, not with the copy in the snapshot.
- **On the computer**: nothing to change, it already reads this key and `origin`.
- **Cost**: about 1 KB per roast. On the Mac, with 51 roasts, the first plan takes 0.26 s and the next ones
  2 ms. The roast screen asks for the plan when it opens, so START normally finds it ready. On the tablet
  emulator, with 34 roasts, a START by hand answers in 92 ms, plan and forecast included.

**For step 2**, the two courses (`planned_course`, `roast_course`) stand in `tilaucore/roast_beside.py`, so
that both sides share one rule: no comparison when the charge is more than 10 % away from the planned one.
`Roasts.detail` hands it to the page in °C; the page converts, as for the curve.

**Tests**: one per row of §2. Also: the forecast is identical before and after re-anchoring; a recovered roast
saves the same forecast; the computer reads a tablet file (typical ranges by hand, verdict with the plan);
the next plan is identical with and without a by-hand forecast in the history.

**Checked by** the core's tests and a replayed roast on the Android emulator and the iPad simulator.

## 6. Decisions

**D1 — What does the device show?**
- **a. Planned and actual side by side for every roast that has a forecast, no verdict (recommended).** One
  picture to learn, light on a touch screen. The verdict of a roast that followed the plan stays on the computer.
- b. The same, plus the computer's verdict and "Next time" for *The plan* and *AUTO*.
- c. Nothing: record only, and step 2 goes away.

**D2 — Where?**
- **a. In the roast's page, BeanCave › Roasts (recommended).** The colour is entered there too, and roasts
  imported from the computer show theirs.
- b. Also on the *Roast complete* screen. It already asks for the weight and the colour, and a phone has
  little height left.

**D3 — Do *The plan* and *AUTO* count as a plan followed?**
- **a. Yes, as on the computer (recommended).** The Journal says **Tried**. It also changes one case for the next
  plan: a coffee with a reference roast, whose last roast was planned from it and tasted off. Today the app drops
  the correction the tasting asks for, because it cannot tell that the reference was followed. It would then apply it.
- b. No: treated as by hand. Safer for the next plans, but the same roast would count differently on the two devices.
