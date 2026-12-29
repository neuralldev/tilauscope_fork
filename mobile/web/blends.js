// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

// BeanCave › Roasts › Blends: the saved blends, as the desktop's. The list with each blend's split, one
// blend beside it with how it tasted, its roasts, its label and each time it was made; Make it again proposes
// the roasts (the core's choice, tilaucore.blends). The list, the bin and the label printer are the Roasts
// tab's (roasts.js), which hands them over; the split bar and its quick splits serve both.
"use strict";
var BlendsTab = (function () {
  var HUES = ["#CBA6F7", "#94E2D5", "#A6E3A1"];
  var EVEN = { 2: [50, 50], 3: [34, 33, 33] }, QUICK = { 2: [[50, 50], [60, 40], [70, 30]], 3: [[34, 33, 33], [50, 25, 25], [40, 30, 30]] };
  var GRIP = '<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l-5 6 5 6M15 6l5 6-5 6" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  function icon(path, size) { return '<svg width="' + size + '" height="' + size + '" viewBox="0 0 24 24" aria-hidden="true"><path d="' + path + '" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'; }
  var CUP = "M5 10h11v5a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4zM16 11h2a2 2 0 0 1 0 5h-2M8 4v3M12 4v3", PEN = "M5 19l1-4L16 5l3 3L9 18z", AGAIN = "M20 12a8 8 0 1 1-2.34-5.66M20 4v4h-4";
  var BEANS = "M11.7 4.5A5 8 20 1 1 6.3 19.5A5 8 20 1 1 11.7 4.5zM17.7 4.5A5 8 20 1 1 12.3 19.5A5 8 20 1 1 17.7 4.5z";
  var host = null; // the Roasts tab's list, bin and printer
  var data = { blends: [], verdicts: [] }, selected = "", madeAt = "", shown = false;
  var url = null, urlOf = ""; // the label drawn, and of which mix
  var waiting = null; // {done, failed}: the change sent, until it is answered
  var sheet = null, make = null; // the sheet open; make: {p: the proposal, shares, picked, open, url}

  // ---------- the split ----------
  /** The first word of each coffee, once: the core's suggested_name. */
  function suggested(names) {
    var words = names.map(function (n) { return n.trim().split(/\s+/)[0]; }).filter(Boolean);
    return words.filter(function (w, i) { return words.indexOf(w) === i; }).join(" + ").slice(0, 60).trim();
  }
  function bar(names, shares, handles) {
    var n = shares.length;
    return '<div class="bl-bar">' + shares.map(function (s, i) {
      return '<div class="bl-seg' + (i === n - 1 ? " last" : "") + '" style="background:' + HUES[i] + ";width:" + s + '%"><b>' + s + "%</b><span>" + esc(names[i]) + "</span></div>";
    }).join("") + (handles ? shares.slice(1).map(function (s, h) { return '<button class="bl-h" data-h="' + h + '" aria-label="' + trh("Move the split") + '">' + GRIP + "</button>"; }).join("") : "") + "</div>";
  }
  /** The bar with its handles and the quick splits, in `el`. `shares` is changed in place, then `changed` called. */
  function split(el, names, shares, changed) {
    var n = shares.length;
    el.className = "bl-split";
    el.innerHTML = bar(names, shares, true) + '<div class="bl-pre">' + QUICK[n].map(function (q, i) { return '<button data-q="' + i + '">' + q.join("/") + "</button>"; }).join("") + "</div>";
    var box = el.querySelector(".bl-bar"), segs = el.querySelectorAll(".bl-seg"), handles = el.querySelectorAll(".bl-h");
    function draw() {
      var at = 0;
      shares.forEach(function (share, i) {
        segs[i].style.width = share + "%"; segs[i].querySelector("b").textContent = share + "%";
        at += share;
        if (handles[i]) handles[i].style.left = at + "%";
      });
      el.querySelectorAll("[data-q]").forEach(function (b) { b.classList.toggle("on", QUICK[n][+b.dataset.q].join() === shares.join()); });
    }
    el.querySelectorAll("[data-q]").forEach(function (b) {
      b.onclick = function () { QUICK[n][+b.dataset.q].forEach(function (s, i) { shares[i] = s; }); draw(); changed(); };
    });
    // A handle moves the share between the two roasts on either side of it; each keeps 1 % at least.
    handles.forEach(function (handle) {
      var h = +handle.dataset.h;
      handle.addEventListener("pointerdown", function (e) { handle.setPointerCapture(e.pointerId); });
      handle.addEventListener("pointermove", function (e) {
        if (!handle.hasPointerCapture || !handle.hasPointerCapture(e.pointerId)) return;
        var r = box.getBoundingClientRect();
        if (!r.width) return;
        var before = shares.slice(0, h).reduce(function (a, b) { return a + b; }, 0), pair = shares[h] + shares[h + 1];
        var mine = Math.max(1, Math.min(pair - 1, Math.round((e.clientX - r.left) / r.width * 100) - before));
        if (mine === shares[h]) return;
        shares[h] = mine; shares[h + 1] = pair - mine;
        draw(); changed();
      });
    });
    draw();
  }

  // ---------- the list and one blend ----------
  function plainText(t) { return (t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, ""); }
  function date(iso, long) {
    if (!iso) return "";
    return new Date(iso.slice(0, 10) + "T12:00").toLocaleDateString(LANG, long ? { weekday: "long", day: "numeric", month: "long", year: "numeric" } : { day: "numeric", month: "short", year: "numeric" });
  }
  function thumb(verdict) { var v = data.verdicts.filter(function (x) { return x[0] === verdict; })[0]; return v ? v[1].split(" ")[0] : ""; }
  function names(made) { return made.roasts.map(function (r) { return r.name; }); }
  function byId(id) { return data.blends.filter(function (b) { return b.uuid === id; })[0]; }
  function current() { return byId(selected); }
  function madeOf(b) { return b.made.filter(function (m) { return m.uuid === madeAt; })[0] || b.made[0]; }
  function label(b) { return { blend: b.uuid, made: madeOf(b).uuid }; }

  function list() {
    var q = plainText(host.words()).trim();
    var found = data.blends.filter(function (b) {
      return b.made.length && (!q || plainText(b.name + " " + b.made.map(function (m) { return names(m).join(" "); }).join(" ")).indexOf(q) >= 0);
    });
    $("rlist").innerHTML = found.map(function (b) {
      var m = b.made[0];
      return '<div class="rlane"><button class="rbin" aria-label="' + trh("Delete the blend") + '">' + host.bin() + "</button>" +
        '<button class="rr' + (b.uuid === selected ? " sel" : "") + '" data-k="' + esc(b.uuid) + '"><span class="rt"><span class="l1"><span>' + esc(b.name) + "</span></span>" +
        '<span class="bs-mini">' + m.roasts.map(function (r, i) { return '<i style="width:' + r.share + "%;background:" + HUES[i] + '"></i>'; }).join("") + "</span>" +
        '<span class="l2"><span>' + esc(suggested(names(m)) + " · " + date(m.date)) + '</span></span></span><span class="bs-th">' + thumb(m.verdict) + "</span></button></div>";
    }).join("") || (data.blends.length ? '<div class="none">' + trh("No blend matches") + "</div>" : "");
    $("rlist").querySelectorAll(".rlane").forEach(function (lane) { host.swipe(lane, askDelete); });
    $("rlist").querySelectorAll(".rr").forEach(function (b) { b.onclick = function () { if (b.dataset.k !== selected) { selected = b.dataset.k; madeAt = ""; draw(); } }; });
  }
  function draw() { list(); detail(); }

  function chips(notes) { return '<span class="bs-chips">' + notes.map(function (n) { return "<span>" + esc(n) + "</span>"; }).join("") + "</span>"; }
  function colour(r) { return r.colour > 0 ? '<span class="rdot" style="background:' + r.swatch + '"></span><small class="num">' + Math.round(r.colour) + "</small>" : "<small>" + trh("no colour") + "</small>"; }
  function detail() {
    var b = current();
    if (!b) {
      host.preview(null);
      $("rdetail").innerHTML = '<div class="bl"><div class="bl-wait"><span style="color:var(--yellow)">' + icon(BEANS, 72) + "</span>" + trh("No blend yet") + '<button class="bs-again" id="bspick">' + trh("Pick 2 or 3 roasts") + "</button></div></div>";
      $("bspick").onclick = host.pick;
      return;
    }
    var m = madeOf(b);
    if (urlOf !== m.uuid) { url = null; urlOf = m.uuid; }
    var tasted = m.verdict || m.tasted_notes.length || m.notes;
    $("rdetail").innerHTML = '<div class="bs-head"><h3>' + esc(b.name) + '</h3><button class="bs-again" id="bsagain">' + icon(AGAIN, 20) + trh("Make it again") + "</button>" +
      (host.hasPrinter() ? '<button class="rprint" id="bsprint" style="margin-left:0" aria-label="' + trh("Print label") + '"><svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true"><path id="bsprinticon" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>' : "") +
      '<button class="bs-ic taste" id="bscup" aria-label="' + trh("Taste…") + '">' + icon(CUP, 24) + '</button><button class="bs-ic" id="bsname" aria-label="' + trh("Rename the blend") + '">' + icon(PEN, 24) + "</button></div>" +
      '<div class="bs-body">' + bar(names(m), m.roasts.map(function (r) { return r.share; })) + '<div class="bs-two"><div class="bs-col"><button class="bs-card bs-taste" id="bstaste">' +
      (tasted ? '<span style="font-size:32px">' + thumb(m.verdict) + "</span><span>" + (m.tasted_notes.length ? chips(m.tasted_notes) : "") + (m.notes ? "<p>" + esc(m.notes) + "</p>" : "") + '</span><span class="tchev" style="margin-left:auto">›</span>'
        : "<span>" + trh("How did it taste?") + '</span><span class="go2">' + trh("Taste…") + "</span>") + "</button>" +
      '<div class="bs-card">' + m.roasts.map(function (r, i) {
        return '<div class="bs-r"><i style="background:' + HUES[i] + '"></i><span class="n"><b>' + esc(r.name) + "</b>" + (r.date ? "<small>" + trf("Roasted {0}", esc(date(r.date))) + "</small>" : "") + "</span>" + colour(r) + "</div>";
      }).join("") + '</div></div><div class="bl-prev"><img id="bsprev" alt="' + trh("The blend label as it will print") + '"' + (url ? ' src="' + url + '"' : "") + "></div></div>" +
      '<div class="bs-card"><span class="bs-cap">' + (b.made.length === 1 ? trh("Made once") : trf("Made {0} times", b.made.length)) + "</span>" + b.made.map(function (x) {
        return '<button class="bs-r' + (x === m && b.made.length > 1 ? " on" : "") + '" data-made="' + esc(x.uuid) + '"><span class="n"><b>' + esc(date(x.date, true)) + '</b></span><small class="num">' + x.roasts.map(function (r) { return r.share; }).join(" / ") + '</small><span class="bs-th">' + thumb(x.verdict) + "</span></button>";
      }).join("") + "</div></div>";
    $("bsagain").onclick = function () { ask({ op: "propose", blend: b.uuid }, null, tr("The roasts could not be read")); };
    $("bscup").onclick = $("bstaste").onclick = function () { taste(b, m); };
    $("bsname").onclick = function () { rename(b); };
    if ($("bsprint")) $("bsprint").onclick = function () { host.print(label(b), showLabel); };
    $("rdetail").querySelectorAll("[data-made]").forEach(function (x) { x.onclick = function () { madeAt = x.dataset.made; detail(); }; });
    host.fresh(); drawPrint();
    host.preview(label(b), showLabel);
  }
  function showLabel(drawn) { url = drawn; if ($("bsprev")) $("bsprev").src = drawn; }
  function drawPrint() {
    if ($("bsprint")) host.drawPrintIcon($("bsprint"), $("bsprinticon"));
    if ($("bmprint")) host.drawPrintButton($("bmprint"));
  }

  // ---------- what changes a blend ----------
  function ask(request, done, failed) {
    if (waiting) return; // one change at a time: a second touch on Save would make it twice
    waiting = { done: done, failed: failed };
    send("blends", JSON.stringify(request));
  }
  function save(request, done) { ask(request, done, tr("This blend could not be saved")); }
  function reply(answer) {
    var was = waiting;
    waiting = null;
    if (!answer) { if (was) toast(was.failed); return; }
    if (answer.proposal) { if (shown && answer.proposal.blend === selected) makeAgain(answer.proposal); return; }
    data = answer;
    if (answer.at) selected = answer.at;
    if (was && was.done) was.done();
    if (!current()) { selected = data.blends.length ? data.blends[0].uuid : ""; madeAt = ""; }
    if (shown) draw();
  }
  function askDelete(id) {
    var b = byId(id);
    if (b) host.askDelete(trh("Delete this blend?"), b.name, "<p>" + trh("Its tastings go with it. The roasts stay.") + "</p>", function () {
      ask({ op: "delete", blend: id }, null, tr("This blend could not be deleted"));
    });
  }
  function openSheet() {
    closeSheet();
    var el = sheet = document.createElement("div");
    el.className = "ce-scrim";
    el.onclick = function (e) { if (e.target === el) closeSheet(); }; // touching outside closes
    document.body.appendChild(el);
    return el;
  }
  function closeSheet() {
    if (make) { // the sheet's label took the place of the blend's, asked again if it was not drawn yet
      make = null;
      var b = shown && !url ? current() : null;
      host.preview(b ? label(b) : null, showLabel);
    }
    if (sheet) { sheet.remove(); sheet = null; }
  }
  function rename(b) {
    var el = openSheet();
    el.innerHTML = '<div class="tsheet"><h3>' + trh("Rename the blend") + '</h3><input class="bl-name" id="bsnew" maxlength="60" autocomplete="off" aria-label="' + trh("Name of the blend") + '" value="' + esc(b.name) + '"><div class="tacts"><button class="bl-save" id="bsok">✓ ' + trh("Save") + "</button></div></div>";
    $("bsok").onclick = function () { save({ op: "rename", blend: b.uuid, name: $("bsnew").value }, closeSheet); };
  }
  // How this mix was; the recipe shows the latest one. It never reaches a coffee's roast plan.
  function taste(b, m) {
    var st = { verdict: m.verdict, tasted: m.tasted_notes.slice(), notes: m.notes }, el = openSheet();
    function keep() { if ($("bsnotes")) st.notes = $("bsnotes").value; }
    function render() {
      el.innerHTML = '<div class="tsheet"><h3>' + esc(b.name) + '</h3><span class="tsub">' + esc(date(m.date, true)) + '</span><span class="tq">' + trh("Would you make it again?") + '</span><div class="tvrow">' + data.verdicts.map(function (v) {
          return '<button class="tvb' + (st.verdict === v[0] ? " on" : "") + '" data-v="' + v[0] + '">' + esc(v[1]) + "</button>"; }).join("") + "</div>" +
        '<span class="tq">' + trh("What did you taste?") + "<small>" + trh("optional") + '</small></span><div class="bs-chips">' + st.tasted.map(function (n, i) { return '<button data-n="' + i + '">' + esc(n) + " ✕</button>"; }).join("") +
        '<button class="add2" id="bswheel">+ ' + trh("Flavour wheel") + '</button></div><textarea id="bsnotes" class="tnotes" placeholder="' + trh("Notes") + '">' + esc(st.notes) + '</textarea><div class="tacts"><button class="bl-save" id="bsok"' + (st.verdict ? "" : " disabled") + ">✓ " + trh("Save") + "</button></div></div>";
      el.querySelectorAll("[data-v]").forEach(function (x) { x.onclick = function () { keep(); st.verdict = x.dataset.v; render(); }; });
      el.querySelectorAll("[data-n]").forEach(function (x) { x.onclick = function () { keep(); st.tasted.splice(+x.dataset.n, 1); render(); }; });
      $("bswheel").onclick = function () {
        keep();
        FlavourDial.open(cave.wheel, st.tasted.join(", "), b.name, function (text) { st.tasted = text ? text.split(", ") : []; if (sheet === el) render(); });
      };
      $("bsok").onclick = function () {
        keep();
        save({ op: "taste", blend: b.uuid, made: m.uuid, verdict: st.verdict, tasted_notes: st.tasted.join(", "), notes: st.notes }, closeSheet);
      };
    }
    render();
  }
  // The recipe with today's roasts: the core proposes one for each coffee, a touch on it shows the others.
  function makeAgain(p) {
    var el = openSheet();
    make = { p: p, shares: p.shares.slice(), picked: p.picked.slice(), open: p.picked.indexOf(null) };
    var mine = make;
    function ready() { return mine.picked.every(Boolean); }
    function request() { return { roasts: mine.picked.map(host.roastOf), shares: mine.shares }; }
    function show(drawn) { if (make === mine && $("bmprev")) $("bmprev").src = drawn; }
    function preview() { host.preview(ready() ? request() : null, show); }
    function row(k, missing) {
      var r = k && p.roasts[k];
      return '<span class="n"><b>' + esc(r ? r.name : missing) + "</b><small>" + (r ? (r.epoch ? trf("Roasted {0}", esc(new Date(r.epoch * 1000).toLocaleDateString(LANG, { day: "numeric", month: "short", year: "numeric" }))) : "") : trh("No roast left. Choose another one.")) + "</small></span>" + (r ? colour(r) : "");
    }
    function render() {
      var at = el.querySelector(".tsheet") ? el.querySelector(".tsheet").scrollTop : 0;
      el.innerHTML = '<div class="tsheet bs-make"><h3>' + esc(p.name) + '</h3><div class="bs-two"><div class="bs-col"><div id="bmsplit"></div>' + mine.picked.map(function (k, i) {
          var others = p.choices[i].filter(function (c) { return c === k || mine.picked.indexOf(c) < 0; });
          return '<div class="bs-pick' + (k ? "" : " miss") + '"><button class="bs-r" data-i="' + i + '"><i style="background:' + HUES[i] + '"></i>' + row(k, p.wanted[i]) + '<span class="tchev" style="transform:rotate(' + (mine.open === i ? -90 : 90) + 'deg)">›</span></button>' +
            (mine.open === i ? '<div class="bs-alt">' + (others.map(function (c) { return '<button class="bs-r' + (c === k ? " on" : "") + '" data-c="' + esc(c) + '">' + row(c) + "</button>"; }).join("") || '<div class="none">' + trh("No roast on this device") + "</div>") + "</div>" : "") + "</div>";
        }).join("") + '</div><div class="bl-prev"><img id="bmprev" alt="' + trh("The blend label as it will print") + '"></div></div>' +
        '<div class="bs-act">' + host.printButton("bmprint") + '<button class="bl-save" id="bmsave"' + (ready() ? "" : " disabled") + ">✓ " + trh("Save") + "</button></div></div>";
      el.querySelector(".tsheet").scrollTop = at;
      split($("bmsplit"), mine.picked.map(function (k, i) { return k ? p.roasts[k].name : p.wanted[i]; }), mine.shares, preview);
      el.querySelectorAll("[data-i]").forEach(function (x) { x.onclick = function () { mine.open = mine.open === +x.dataset.i ? -1 : +x.dataset.i; render(); }; });
      el.querySelectorAll("[data-c]").forEach(function (x) { x.onclick = function () { mine.picked[mine.open] = x.dataset.c; mine.open = mine.picked.indexOf(null); render(); }; });
      $("bmsave").onclick = function () { save(Object.assign({ op: "save", blend: p.blend }, request()), function () { madeAt = ""; closeSheet(); }); };
      if ($("bmprint")) {
        $("bmprint").disabled = !ready();
        $("bmprint").onclick = function () { host.print(request(), show); };
      }
      drawPrint(); preview();
    }
    render();
  }

  return {
    HUES: HUES,
    even: function (n) { return (EVEN[n] || []).slice(); },
    suggested: suggested,
    split: split,
    save: save,
    list: list,
    drawPrint: drawPrint,
    reply: reply,
    init: function (tab) { host = tab; },
    show: function () { shown = true; url = null; if (data.blends.length) draw(); ask({ op: "list" }, null, tr("The blends could not be read")); },
    close: function () { shown = false; closeSheet(); }
  };
})();
