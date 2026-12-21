// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

// BeanCave › Library, and the sheet a .tilaucoffee opens on (a file from another app, or a coffee of the library).
// The pages never name a path: the app keeps the file it staged, the page only asks to preview or import it.
"use strict";
var LibraryTab = (function () {
  var ICON = {
    down: '<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11m0 0l-4.5-4.5M12 15l4.5-4.5M5 20h14" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    send: '<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12l16-7-6 16-3-7-7-2z" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"/></svg>',
    warn: '<svg width="30" height="30" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4l9 16H3z" fill="none" stroke="#F9E2AF" stroke-width="2" stroke-linejoin="round"/><path d="M12 10v5m0 2.5v.5" stroke="#F9E2AF" stroke-width="2.2" stroke-linecap="round"/></svg>',
    cloud: '<svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 18a4.5 4.5 0 0 1-.6-9A6 6 0 0 1 18 9.5a4 4 0 0 1-1 8.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><path d="M12 20v-8M9 15l3-3 3 3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    machine: '<svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="7.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 4.5v15M4.5 12h15" stroke="currentColor" stroke-width="1.4"/></svg>'
  };
  // Their tasting in the desktop's words (library_tab.verdict_sentence)
  var VERDICT = { yes: trh("Liked it · would roast it the same way"), almost: trh("Almost · would change a little"), no: trh("Did not like it · would roast it differently") };
  var grain = "var(--text)"; // the bean temperature colour of the roast screen (the shared display colours), set once Settings answers
  var phase = "idle";          // idle, loading, ready, error
  var failure = "";            // the library's error kind, when phase is error
  var cards = [], total = 0, machine = "", selected = null, getting = null, mine = false; // My machine: off until the operator turns it on
  var next = "", more = "";    // the relay's cursor to the page after the last one shown; more: "", loading, failed
  var seq = 0, waiting = 0, appending = false, typed = null; // the page call awaited (older replies are dropped), the search's debounce
  var roastOf = {}, failed = {}, asked = []; // a card's roast as the Roasts tab draws it, its last failure, the cards being read
  var theirs = {};             // a coffee's shared roast by uuid, asked once
  var seen = null;             // the sheet on screen, for its Import
  var own = false, mineCount = 0; // Mine: only the coffees this tablet published, and how many it did
  var withdrawing = null;      // the coffee being withdrawn: one request at a time

  // Why a roast cannot be published, and what to correct (the desktop's library_tab.card_refusal; Tilau, 2026-11-24:
  // a tablet publishes only the roasts it recorded).
  var REFUSAL = {
    computer: tr("This roast was recorded on the computer: publish it from the computer."),
    shared: tr("This roast was shared by another roaster: it is theirs to publish."),
    unreadable: tr("This roast file cannot be read now. Open the roast again, then try once more."),
    no_coffee: tr("Only a real roast of a coffee of your BeanCave can be published: the library lists a roast under its coffee."),
    unmarked: tr("This roast has no Charge or no Drop marked, so the library cannot show its curve."),
    crop: tr("The library takes a crop year between 1990 and 2100. Correct the crop year in the coffee's BeanCave record, or leave it empty, then publish again."),
    batch_g: tr("The library takes batches up to 5 kg, so this roast cannot be published."),
    total_s: tr("From Charge to Drop, this roast lasts less than a minute or more than an hour, so it cannot be published."),
    after_fc_s: tr("First crack is marked after Drop, or more than 30 minutes before it, so this roast cannot be published."),
    drop_c: tr("The bean temperature at Drop must be between 100 and 300 °C for the library, so this roast cannot be published.")
  };
  // What happened and what to do, for a library error while publishing or withdrawing (library_tab.failure_sentence).
  function sendFailure(kind) {
    if (kind === "offline") return tr("The library cannot be reached. Check the internet connection, then try again.");
    if (kind === "rate") return tr("The library takes a limited number of coffees from each device per day. Try again tomorrow.");
    if (kind === "local") return tr("TilauScope could not write the coffee on this device. Check the free space, then try again.");
    if (kind === "too_large") return tr("This roast is too large for the library and cannot be published.");
    if (kind === "not_mine") return tr("This device has no record of publishing this coffee, so it cannot withdraw it. Withdraw it from the device that published it.");
    return tr("The library did not accept the request. Check that this device's date and time are correct, then try again.");
  }

  function mmss(s) { return Math.floor(s / 60) + ":" + ("0" + Math.round(s % 60)).slice(-2); }
  function dayOf(iso) {
    var d = new Date(iso);
    return isNaN(d) ? "" : caps(d.toLocaleDateString(LANG, { day: "numeric", month: "short" }));
  }

  // The roast curve of a card: bean temperature CHARGE to DROP, first crack dashed.
  function curve(c, w, h) {
    var lo = 80, hi = 210, pad = 8;
    c.curve.forEach(function (p) { lo = Math.min(lo, p[1] - 5); hi = Math.max(hi, p[1] + 5); });
    var pts = c.curve.map(function (p) {
      return (pad + p[0] / c.total_s * (w - 2 * pad)).toFixed(1) + "," + (h - pad - (p[1] - lo) / (hi - lo) * (h - 2 * pad)).toFixed(1);
    }).join(" ");
    var fx = pad + (c.total_s - c.after_fc_s) / c.total_s * (w - 2 * pad);
    return '<svg class="curve" viewBox="0 0 ' + w + " " + h + '" role="img" aria-label="' + trf("Roast curve of {0}", esc(c.name)) + '">' +
      (c.after_fc_s > 0 ? '<line x1="' + fx.toFixed(1) + '" y1="' + pad + '" x2="' + fx.toFixed(1) + '" y2="' + (h - pad) + '" style="stroke:var(--line)" stroke-width="1" stroke-dasharray="3 4"/>' : "") +
      '<polyline points="' + pts + '" fill="none" style="stroke:' + grain + '" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/></svg>';
  }
  function tiles(c) {
    return '<div class="tl num" style="grid-template-columns:repeat(4,minmax(0,1fr))">' + tile(c.batch_g + " g", tr("Batch")) + tile(mmss(c.total_s), tr("Roast")) +
      tile(c.after_fc_s > 0 ? mmss(c.after_fc_s) : "—", tr("After first crack")) + tile(Math.round(shownT(c.drop_c)) + " " + deg(), tr("Drop")) + "</div>";
  }
  // As the desktop's: another machine is a curve to read, not to copy.
  function machineLine(c) {
    if (!c.roaster) return "";
    var name = esc(c.roaster_name || c.roaster);
    if (c.other_machine) return '<div class="mach other">' + ICON.machine + "<span>" + trf("Roasted on a {0}. Use it as a curve to read, not to copy.", name) + "</span></div>";
    return '<div class="mach">' + ICON.machine + "<span>" + (c.same_machine ? trf("Roasted on a {0}, like yours", name) : trf("Roasted on a {0}", name)) + "</span></div>";
  }
  function roastDay(iso) { // the operator's short date; the day as written, whatever the time zone
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || "");
    return m ? new Date(+m[1], +m[2] - 1, +m[3]).toLocaleDateString(LANG, { day: "numeric", month: "short", year: "numeric" }) : "";
  }
  function where(c) { return [c.country, c.process, c.crop ? trt("crop {0}", c.crop) : ""].filter(Boolean).join(" · "); }
  function chipsOf(list) { return list.length ? '<div class="chips">' + list.map(function (f) { return "<span>" + esc(f) + "</span>"; }).join("") + "</div>" : ""; }

  // ── the sheet ──────────────────────────────────────────────────────────────
  function closeSheet(dismiss) {
    var s = $("cs");
    if (s) s.remove();
    if (dismiss && seen) send("coffee_dismiss");
    seen = null;
  }
  function openSheet(inner) {
    closeSheet(false);
    var s = document.createElement("div");
    s.id = "cs"; s.className = "ce-scrim";
    s.innerHTML = inner;
    s.onclick = function (e) { if (e.target === s) closeSheet(true); }; // touching elsewhere closes it: no X
    document.body.appendChild(s);
  }
  function sheet(r) {
    if (!r || r.state !== "ok") { // damaged, or written by a newer TilauScope
      var newer = r && r.state === "newer";
      openSheet('<div class="tsheet" style="align-items:center;text-align:center;gap:16px;padding:30px 36px">' + ICON.warn +
        "<h3>" + (newer ? trh("This file needs a newer TilauScope") : trh("This file cannot be read")) + "</h3>" +
        "<p class=\"sb\" style=\"font-size:15px\">" + (newer ? trh("Update the app, then open the file again.") : trh("It is damaged or incomplete. Nothing was changed.")) + "</p>" +
        (newer ? "" : '<p class="sb" style="font-size:15px">' + trh("Ask the roaster to send it again.") + "</p>") + "</div>");
      seen = {}; // a staged file to drop when the sheet is closed
      return;
    }
    var c = r.card, computer = r.owner === "computer";
    var counts = [r.roasts === 1 ? tr("1 roast") : trt("{0} roasts", r.roasts)];
    if (r.tastings) counts.push(r.tastings === 1 ? tr("Its tasting") : trt("{0} tastings", r.tastings));
    if (r.settings) counts.push(r.settings === 1 ? tr("1 brew setting") : trt("{0} brew settings", r.settings));
    openSheet('<div class="tsheet" role="dialog" aria-label="' + esc(r.name) + '"><h3>' + esc(r.name) + ' <span class="blendtag">' + (r.mode === "move" ? trh("MOVED") : trh("SHARED")) + "</span></h3>" +
      '<div class="sb" style="font-size:15px">' + esc(where(r)) + "</div>" + (c ? curve(c, 590, 150) + tiles(c) + machineLine(c) : "") +
      chipsOf(counts) +
      (computer ? '<div class="mach other">' + trh("On this device only: the next exchange with your computer removes it.") + "</div>" : "") +
      '<div class="tacts" style="justify-content:space-between">' +
      (computer ? '<button class="btn ico" id="cs-send">' + ICON.send + trh("Send the file to the computer") + "</button>" : '<span class="sb" style="font-size:15px">' + trh("Nothing here is replaced.") + "</span>") +
      '<button class="go ico" id="cs-import">' + ICON.down + trh("Import") + "</button></div>" +
      "</div>");
    seen = r;
    $("cs-import").onclick = function () { this.disabled = true; send("coffee_import"); };
    if ($("cs-send")) $("cs-send").onclick = function () { send("coffee_file_send"); };
  }

  // ── a coffee that came with a roast: the zone THEIR ROAST of its sheet ──────
  function theirsZone(c) {
    var t = theirs[c.uuid];
    if (!t) { theirs[c.uuid] = { asked: true }; send("coffee_theirs", c.uuid); }
    var card = t && t.card;
    return '<div class="zone acc" id="theirs"><div class="zh acc">' + trh("THEIR ROAST") + "</div>" +
      (card ? curve(card, 700, 190) + tiles(card) + machineLine(card) : '<span class="dim">' + (t && !t.asked ? trh("Their roast cannot be read") : trh("Reading their roast…")) + "</span>") + "</div>";
  }
  function theirsDay(c) { var t = theirs[c.uuid]; return t && t.shared_on ? " " + dayOf(t.shared_on) : ""; }
  function theirsArrived(r) { if (r && r.uuid) theirs[r.uuid] = r; }
  function forgetTheirs() { theirs = {}; }

  // ── the Library tab ────────────────────────────────────────────────────────
  // A page of the relay's search: the first one replaces the list, a cursor's is added below it.
  function ask(cursor) {
    waiting = ++seq; appending = !!cursor;
    send("library_page", JSON.stringify({ text: $("lb-search").value, mine: mine, own: own, cursor: cursor, seq: seq }));
  }
  function first() { phase = "loading"; draw(); ask(""); }
  function search() { clearTimeout(typed); more = ""; ask(""); }
  function loadMore() {
    if (phase !== "ready" || !next || waiting) return;
    more = "loading"; ask(next); draw();
  }
  function nearEnd() { var r = $("lb-rows"); return r.scrollHeight > 0 && r.scrollTop + r.clientHeight >= r.scrollHeight - 240; }
  function pick() { return cards.filter(function (c) { return c.id === selected; })[0]; }

  function state(title, text, retry) {
    $("lb-browse").classList.add("hidden");
    $("lb-state").classList.remove("hidden");
    $("lb-state").innerHTML = '<div class="empty"><b' + (phase === "loading" ? ' class="pulse"' : "") + ">" + title + "</b>" + (text ? "<p>" + text + "</p>" : "") +
      (retry ? '<button class="btn" id="lb-retry">' + trh("Try again") + "</button>" : "") + "</div>";
    if (retry) $("lb-retry").onclick = first;
  }

  // The desktop's sentences for a roast card that could not be loaded (library_tab.failure_sentence, "card").
  function cardFailure(kind) {
    if (kind === "offline") return tr("The roast card could not be loaded: the library cannot be reached. Check the internet connection, then select the roast again.");
    if (kind === "unknown") return tr("The roast card could not be loaded: its author withdrew this roast from the library.");
    return tr("The roast card could not be loaded. Select the roast again to try once more.");
  }
  function row(c) {
    return '<button class="lb-row' + (c.id === selected ? " sel" : "") + '" data-id="' + esc(c.id) + '"><span class="l1"><b>' + esc(c.name) + '</b><span class="d">' +
      esc(roastDay(c.roasted)) + '</span></span><span class="l2">' + esc([c.country, c.process].filter(Boolean).join(" · ")) + '</span><span class="l3">' +
      esc(c.roaster_name || c.roaster || "") + "</span>" + (c.mine ? '<span class="mtag">' + trh("MINE") + "</span>" : "") + "</button>";
  }
  // The selected card's roast: the Roasts tab's own picture once its package is read, a sentence until then or in its place.
  function roastZone(c) {
    var d = roastOf[c.id];
    if (d) return '<div class="mini">' + RoastsTab.curve(d, 760, 330) + "</div>" + RoastsTab.tiles(d);
    if (failed[c.id]) return '<div class="mini lb-msg">' + esc(cardFailure(failed[c.id])) + "</div>";
    if (asked.indexOf(c.id) < 0) { asked.push(c.id); send("library_card", c.id); }
    return '<div class="mini lb-msg">' + trh("Loading the roast card…") + "</div>";
  }
  function detail(c) {
    var verdict = VERDICT[c.verdict];
    $("lb-side").innerHTML = '<div><h3>' + esc(c.name) + '</h3><span class="when">' + esc([c.country, c.process, roastDay(c.roasted)].filter(Boolean).join(" · ")) + "</span></div>" +
      roastZone(c) + '<div class="lb-bar"><div class="lb-said"><div class="zh">' + trh("THEIR TASTING") + "</div>" +
      '<div class="lb-verdict' + (verdict ? "" : " not") + '">' + (verdict || trh("Not tasted")) + "</div>" + chipsOf(c.flavours) + "</div>" +
      (c.mine ? '<button class="btn danger-o" id="lb-withdraw"' + (withdrawing ? " disabled" : "") + ">" + trh("Withdraw from the library") + "</button></div>" +
        '<div class="lb-pub">' + trf("Published {0} · other roasters can import it now.", esc(roastDay(c.published))) + "<small>" + trh("Published from this device: only this device can withdraw it.") + "</small></div>"
        : '<button class="go ico" id="lb-import"' + (getting ? " disabled" : "") + ">" + ICON.down + trh("Import this coffee") + "</button></div>" + machineLine(c));
    if (c.mine) $("lb-withdraw").onclick = function () { withdrawSheet(c); };
    else $("lb-import").onclick = function () { getting = c.id; draw(); send("library_get", c.id); };
  }

  function draw() {
    if (phase === "loading") { state(trh("Loading the library…")); return; }
    if (phase === "error") {
      if (failure === "offline") state(trh("The library cannot be reached"), trh("Check the internet connection. Your own coffees and roasts are not affected."), true);
      else state(trh("The library cannot answer now"), trh("Try again in a few minutes. Your own coffees and roasts are not affected."), true);
      return;
    }
    if (phase !== "ready") return;
    $("lb-state").classList.add("hidden");
    $("lb-browse").classList.remove("hidden");
    var mineChip = $("lb-own");
    mineChip.classList.toggle("hidden", !mineCount && !own); // shown once this tablet has published
    mineChip.classList.toggle("on", own);
    mineChip.setAttribute("aria-pressed", String(own));
    mineChip.textContent = trt("Mine · {0}", mineCount);
    var chip = $("lb-mine"), on = mine && !!machine;
    chip.classList.toggle("on", on);
    chip.setAttribute("aria-pressed", String(on));
    chip.disabled = !machine; // no machine set in Settings: nothing to match
    $("lb-count").textContent = total == null ? tr("Newest first") : total === 1 ? tr("1 roast · newest first") : trt("{0} roasts · newest first", total); // null: a search over many of Mine
    var rows = $("lb-rows"), top = rows.scrollTop;
    if (!cards.length) {
      rows.innerHTML = "";
      $("lb-side").innerHTML = own && !$("lb-search").value.trim() ? '<div class="empty"><b>' + trh("You have not published a roast yet") + "</b><p>" + trh("Open one of your roasts in the Roasts tab, then touch the cloud.") + "</p></div>"
        : $("lb-search").value.trim() || on || own ? '<div class="empty"><b>' + trh("No coffee matches") + "</b><p>" + (own ? trh("Clear the search, or turn off My machine and Mine.") : trh("Clear the search, or turn off My machine.")) + "</p></div>"
        : '<div class="empty"><b>' + trh("No roast in the library yet") + "</b></div>";
      return;
    }
    rows.innerHTML = cards.map(row).join("") + (more === "loading" ? '<div class="lb-more" id="lb-more">' + trh("Loading more…") + "</div>" :
      more === "failed" ? '<button class="lb-more" id="lb-more">' + trh("Could not load more. Touch to try again.") + "</button>" : "");
    rows.scrollTop = top;
    rows.querySelectorAll(".lb-row").forEach(function (b) {
      b.onclick = function () { selected = b.dataset.id; delete failed[selected]; draw(); }; // touching the row again after a failure retries
    });
    if (more === "failed") $("lb-more").onclick = loadMore;
    detail(pick());
  }

    function setColours(c) { if (c && c.grain) { grain = c.grain; if (phase === "ready") draw(); } }

  // Nothing of the library is asked before the tab is first shown; then its first page, once (Try again asks it again).
  function show() { if (phase === "idle") first(); }

  function reply(method, r) {
    if (method === "library_page") {
      if (r ? r.seq !== waiting : !waiting) return; // a page asked before the search changed (no answer at all: the one awaited)
      waiting = 0;
      if (!r || r.error) {
        if (appending) more = "failed"; // said in the list's last row: the roasts shown stay
        else { phase = "error"; failure = r && r.error || "unknown"; }
        draw();
        return;
      }
      if (!appending) { cards = []; $("lb-rows").scrollTop = 0; }
      cards = cards.concat(r.cards); total = r.total; next = r.next || ""; machine = r.machine; more = ""; phase = "ready"; mineCount = r.mine || 0;
      if (!pick()) selected = cards.length ? cards[0].id : null;
      draw();
      if (nearEnd()) loadMore(); // a page that does not fill the list: the next one at once
    } else if (method === "library_card") { // kept whichever roast is selected now, drawn only when it still is
      var id = r && r.id || asked[0]; // no answer at all: the oldest call, the app runs them in turn
      asked = asked.filter(function (a) { return a !== id; });
      if (r && r.detail) roastOf[id] = r.detail; else failed[id] = r && r.error || "local";
      if (id === selected && phase === "ready") draw();
    } else if (method === "library_publish") { // packed on the worker: now sent
      if (r && r.ready) send("library_send", r.token); // its own package, whatever else is being published
      else if (r && r.refused) publishSheet(r);
      else toast(sendFailure(r && r.error));
    } else if (method === "library_send") { // the library opens on it, under Mine, nothing else filtering it
      if (r && r.id) {
        toast(trt("Published: {0}", r.name)); own = true; mine = false; $("lb-search").value = ""; selected = r.id;
        first(); showTab("library");
      } else toast(sendFailure(r && r.error));
    } else if (method === "library_withdraw") {
      withdrawing = null;
      if (!r || !r.id) { toast(sendFailure(r && r.error)); draw(); return; }
      var gone = cards.filter(function (c) { return c.id === r.id; })[0];
      cards = cards.filter(function (c) { return c.id !== r.id; }); if (total != null) total = Math.max(0, total - 1); mineCount = Math.max(0, mineCount - 1);
      if (!pick()) selected = cards.length ? cards[0].id : null;
      toast(gone ? trt("Withdrawn: {0}", gone.name) : tr("Withdrawn"));
      draw();
    } else if (method === "library_get") {
      getting = null; draw();
      if (r && r.path) { send("coffee_opened"); return; }
      toast(!r ? tr("This coffee could not be downloaded") : r.error === "offline" ? tr("No connection: the coffee was not downloaded") :
        r.error === "unknown" ? tr("This coffee is no longer in the library") : tr("This coffee could not be downloaded"));
    }
  }

  // ── publishing a roast of this tablet (Tilau, 2026-11-24) ─────────────────
  // The roast's sheet asked library_publish_check: what goes, what stays, the agreement, then Publish; or why it cannot.
  function publishSheet(r) {
    if (!r || r.refused) {
      openSheet('<div class="tsheet" style="align-items:center;text-align:center;gap:14px;padding:30px 36px">' + ICON.warn +
        "<h3>" + trh("This roast cannot be published") + "</h3><p class=\"sb\" style=\"font-size:15px\">" + esc(r ? REFUSAL[r.refused] ||
          tr("This roast holds a value the library does not accept, so it cannot be published.") : tr("This roast cannot be read now. Try again.")) + "</p></div>");
      return;
    }
    var goes = [tr("The coffee: origin, process, flavours"), tr("This roast and its curve")].concat(r.tasting ? [tr("Your tasting")] : [], r.brewing ? [tr("Brew settings")] : []);
    var stays = [tr("Your name and organisation"), tr("Stock, sacks, price"), tr("Room conditions, altitude"), tr("File locations, alarms")];
    function list(items) { return items.map(function (t) { return "<span>" + esc(t) + "</span>"; }).join(""); }
    openSheet('<div class="tsheet pub" role="dialog" aria-label="' + trh("Publish to the library") + '"><div class="pub-h"><span class="pub-ic">' + ICON.cloud + "</span><div><h3>" + trf("Publish this roast of {0}", esc(r.coffee)) +
      '</h3><span class="sb">' + esc([roastDay(r.day), r.batch_g + " g", r.machine].filter(Boolean).join(" · ")) + "</span></div></div>" +
      '<div class="pub-cols"><div class="pub-go"><div class="zh">' + trh("GOES TO THE LIBRARY") + "</div>" + list(goes) + '</div><div class="pub-stay"><div class="zh">' + trh("STAYS ON THIS DEVICE") + "</div>" + list(stays) + "</div></div>" +
      '<p class="sb" style="font-size:14px">' + trh("Withdrawing it later removes it from the library, not from the roasters who already imported it.") + "</p>" +
      '<button class="pub-ok" id="pub-ok" role="switch" aria-checked="false"><span class="sw"></span>' + trh("Any roaster may use this coffee and adapt it.") + "</button>" +
      '<div class="tacts" style="justify-content:flex-end;align-items:center;gap:14px"><span class="sb">' + trh("Touch outside to cancel") + '</span><button class="go" id="pub-go" disabled>' + trh("Publish") + "</button></div></div>");
    $("pub-ok").onclick = function () {
      var on = this.getAttribute("aria-checked") !== "true";
      this.setAttribute("aria-checked", String(on)); this.classList.toggle("on", on); $("pub-go").disabled = !on;
    };
    $("pub-go").onclick = function () {
      closeSheet(false);
      send("library_publish", JSON.stringify({ origin: r.origin, name: r.name }));
      toast(trt("Publishing {0}…", r.coffee));
    };
  }
  function withdrawSheet(c) {
    openSheet('<div class="tsheet" style="gap:14px"><h3>' + trf("Withdraw {0} from the library?", esc(c.name)) + "</h3>" +
      '<p class="sb" style="font-size:15px">' + trh("Roasters who already imported it keep their copy.") + "</p>" +
      '<div class="tacts" style="justify-content:flex-end;align-items:center;gap:14px"><span class="sb">' + trh("Touch outside to cancel") + '</span><button class="btn danger" id="wd-go">' + trh("Withdraw") + "</button></div></div>");
    $("wd-go").onclick = function () {
      closeSheet(false);
      if (withdrawing) return; // one request at a time: a second would only be refused
      withdrawing = c.id; draw(); send("library_withdraw", c.id);
    };
  }

  function init() {
    $("lb-search").oninput = function () { clearTimeout(typed); if (phase === "ready") typed = setTimeout(search, 400); };
    $("lb-mine").onclick = function () { mine = !mine; if (phase === "ready") search(); };
    $("lb-own").onclick = function () { own = !own; if (phase === "ready") search(); };
    $("lb-rows").onscroll = function () { if (nearEnd()) loadMore(); };
  }

  return { setColours: setColours, init: init, show: show, reply: reply, sheet: sheet, publishSheet: publishSheet, closeSheet: closeSheet, theirsZone: theirsZone, theirsDay: theirsDay,
           theirsArrived: theirsArrived, forgetTheirs: forgetTheirs, ICON: ICON };
})();
