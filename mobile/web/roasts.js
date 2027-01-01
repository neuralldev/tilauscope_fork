// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

// The Roasts tab, as the desktop's: roasts on two lines under day or coffee
// headings, the desktop's three sorts, the selected roast beside the list with the
// shared summary tiles, and the roast full screen. Read only, but for the roast label
// (label.js), printed from the printer icon at the end of the actions, a roast
// deleted from the bin a swipe to the right shows, and the blends: the blend icon beside
// the search picks 2 or 3 roasts, numbered in the list, and the panel beside it splits them, names
// the blend, saves it and prints its label; Roasts | Blends shows the saved ones (blends.js).
"use strict";
var RoastsTab = (function () {
  var SORTS = [["recent", tr("Most recent")], ["oldest", tr("Oldest first")], ["coffee", tr("Coffee A–Z")]];
  var rows = [], sort = "recent", filter = null, query = "", selected = null, wanted = null, detail = null, box = null, onOpenCoffee = null;
  var side = "roasts"; // or "blends": what the list shows
  var labelPrinter = Label.printer(drawPrint, function (text) { toast(text); });
  var cardSharer = RoastCard.sharer(function (m, a) { send(m, a); }, function (text) { toast(text); }); // the roast card's icon, beside the share

  function plainText(t) { return (t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, ""); }
  function key(r) { return r.origin + "/" + r.name; }
  function day(epoch) { return new Date(epoch * 1000).toLocaleDateString(LANG, { weekday: "short", day: "numeric", month: "short", year: "numeric" }); }
  function time(epoch) { return new Date(epoch * 1000).toLocaleTimeString(LANG, { hour: "2-digit", minute: "2-digit" }); }

  function shown() {
    var q = plainText(query).trim();
    var list = rows.filter(function (r) {
      return (!filter || r.bean_uuid === filter.uuid) && (!q || plainText(r.title + " " + r.coffee).indexOf(q) >= 0);
    });
    list.sort(function (a, b) {
      if (sort === "oldest") return a.epoch - b.epoch;
      if (sort === "coffee") return a.coffee.localeCompare(b.coffee) || b.epoch - a.epoch;
      return b.epoch - a.epoch;
    });
    return list;
  }

  function tag(r) {
    if (r.simulated) return '<span class="tag sim">' + trh("simulated · not used by plans") + '</span>';
    if (r.origin === "shared") return '<span class="tag pc">' + trh("shared") + '</span>'; // outside learning by default: its origin is the news
    if (r.excluded) return '<span class="tag exc">' + trh("excluded from learning") + '</span>';
    return r.origin === "computer" ? '<span class="tag pc">' + trh("from the computer") + '</span>' : '<span class="tag">' + trh("made here") + '</span>';
  }
  function dot(r) {
    if (!r.swatch) return '<span class="rdot ring" style="border-color:var(--muted)"></span>';
    return r.ground ? '<span class="rdot" style="background:' + r.swatch + '"></span>' : '<span class="rdot ring" style="border-color:' + r.swatch + '"></span>';
  }
  function row(r) {
    var pick = blend ? blend.picked.indexOf(key(r)) : -1;
    var byCoffee = sort === "coffee", w = r.weight_in_g > 0 ? Math.round(r.weight_in_g) + " g" : "";
    if (byCoffee && w && r.weight_out_g > 0) w += " → " + Math.round(r.weight_out_g) + " g";
    var first = byCoffee ? day(r.epoch) : r.title || r.coffee;
    var second = (byCoffee ? [r.process, w] : [r.process, r.crop || "", w]).filter(Boolean).join(" · ");
    return '<div class="rlane"><button class="rbin" aria-label="' + trh("Delete the roast") + '">' + BIN + "</button>" +
      '<button class="rr' + (!blend && key(r) === selected ? " sel" : "") + (r.simulated ? " rdim" : "") + (pick >= 0 ? " rpick" : "") +
      (blend && pick < 0 && blend.picked.length >= BLEND_MAX ? " roff" : "") + '" data-k="' + esc(key(r)) + '"' +
      (pick >= 0 ? ' style="outline:2px solid ' + HUES[pick] + ';outline-offset:-2px"' : "") + ">" + dot(r) +
      '<span class="rt"><span class="l1"><span>' + esc(first) + '</span><span class="w num">' + time(r.epoch) + '</span></span><span class="l2"><span>' +
      esc(second) + "</span>" + tag(r) + "</span></span>" + (blend ? '<span class="rnum"' + (pick >= 0 ? ' style="background:' + HUES[pick] +
      ";border-color:" + HUES[pick] + '"' : "") + ">" + (pick >= 0 ? pick + 1 : "") + "</span>" : "") + "</button></div>";
  }

  // A row swiped to the right shows the bin behind it; touching anywhere else closes it.
  var BIN = '<svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M5 7l1 12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-12M9 7V4h6v3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  var OPEN_PX = 84, opened = null;
  function closeSwipe() { if (opened) { opened.classList.remove("open"); opened.querySelector(".rr").style.transform = ""; opened = null; } }
  function swipe(lane, onBin) {
    var b = lane.querySelector(".rr"), start = null, dx = 0, moved = false;
    b.addEventListener("pointerdown", function (e) { start = { x: e.clientX, y: e.clientY }; dx = 0; moved = false; });
    b.addEventListener("pointermove", function (e) {
      if (!start) return;
      var x = e.clientX - start.x, y = e.clientY - start.y;
      if (!moved && (Math.abs(x) < 10 || Math.abs(x) < Math.abs(y))) return;
      if (!moved) { moved = true; if (opened !== lane) closeSwipe(); b.setPointerCapture(e.pointerId); lane.classList.add("open"); }
      dx = Math.max(0, Math.min(OPEN_PX, (lane === opened ? OPEN_PX : 0) + x));
      b.style.transition = "none"; b.style.transform = "translateX(" + dx + "px)";
    });
    b.addEventListener("pointerup", function () {
      if (!start) return;
      start = null; b.style.transition = "";
      if (!moved) return;
      if (dx > OPEN_PX / 2) { b.style.transform = "translateX(" + OPEN_PX + "px)"; opened = lane; } else { opened = lane; closeSwipe(); }
    });
    b.addEventListener("pointercancel", function () { start = null; b.style.transition = ""; if (opened !== lane) { lane.classList.remove("open"); b.style.transform = ""; } });
    b.addEventListener("click", function (e) { // the swipe's own release is not a touch on the row
      if (moved) { e.stopImmediatePropagation(); moved = false; return; }
      if (opened === lane) { e.stopImmediatePropagation(); closeSwipe(); }
    }, true);
    lane.querySelector(".rbin").onclick = function () { onBin(b.dataset.k); };
  }
  document.addEventListener("pointerdown", function (e) { if (opened && !opened.contains(e.target)) closeSwipe(); }, true);

  // The bin asks first; touching outside the card keeps what it would delete. `body`: HTML.
  function askDelete(title, what, body, run) {
    var el = document.createElement("div");
    el.className = "ce-scrim";
    el.innerHTML = '<div class="ecard rdel"><div class="rdh"><span class="rdi">' + BIN + "</span><span><b>" + title + "</b><small>" + esc(what) + "</small></span></div>" + body +
      '<div class="rda"><button class="rdgo" id="rdgo">' + BIN + trh("Delete") + "</button></div></div>";
    el.onclick = function (e) { if (e.target === el) el.remove(); };
    document.body.appendChild(el);
    $("rdgo").onclick = function () { el.remove(); opened = null; run(); };
  }
  function confirmDelete(k) {
    var r = byKey(k);
    if (!r) return;
    askDelete(trh("Delete this roast?"), (r.coffee || r.title) + " · " + day(r.epoch) + " · " + time(r.epoch),
      "<p>" + trh("The roast file is removed from this device. The green stock does not change.") + "</p>" +
      (r.origin === "computer" ? '<p class="rdn">' + trh("For a roast from the computer: only this device's copy goes; the computer keeps its file.") + '</p>' : ""), function () {
        if (key(r) === selected) { selected = null; $("rdetail").innerHTML = ""; }
        send("delete_roast", JSON.stringify({ origin: r.origin, name: r.name }));
      });
  }

  // Roasts | Blends above the list: the saved blends take the list and the panel beside it.
  function drawSide() {
    $("rside").querySelectorAll("button").forEach(function (b) { b.classList.toggle("on", b.dataset.v === side); });
    var blends = side === "blends";
    $("rsorts").classList.toggle("hidden", blends);
    $("rblend").classList.toggle("hidden", blends);
    $("rsearch").placeholder = blends ? tr("Search a blend, a coffee…") : tr("Search a coffee, a title…");
  }
  function showSide(which) {
    if (which === side) return;
    leaveBlend(true); closeSwipe(); BlendsTab.close();
    side = which; query = ""; $("rsearch").value = "";
    $("rfilter").innerHTML = ""; $("rlist").innerHTML = ""; $("rdetail").innerHTML = "";
    drawSide();
    if (side === "blends") {
      if (labelPrinter.state !== "working") labelPrinter.state = null;
      labelPrinter.watch(true);
      BlendsTab.show();
    } else {
      var back = selected;
      renderList();
      if (back && !blend) select(back);
    }
  }

  function renderList() {
    if (side === "blends") return;
    var list = shown(), html = "", head = null;
    var counts = {};
    if (sort === "coffee") list.forEach(function (r) { counts[r.coffee] = (counts[r.coffee] || 0) + 1; });
    list.forEach(function (r) {
      var h = sort === "coffee" ? r.coffee : day(r.epoch);
      if (h !== head) { head = h; html += '<div class="gh">' + esc(h) + (sort === "coffee" ? "<small>" + counts[h] + "</small>" : "") + "</div>"; }
      html += row(r);
    });
    $("rlist").innerHTML = html || '<div class="none">' + (rows.length ? trh("No roast matches") : trh("No roast on this device yet. Roasts saved after a roast, and those imported from the computer in Settings › BeanCave, show here.")) + "</div>";
    opened = null;
    $("rlist").querySelectorAll(".rr").forEach(function (b) { b.onclick = function () { if (blend) pickRoast(b.dataset.k); else select(b.dataset.k); }; });
    if (!blend) $("rlist").querySelectorAll(".rlane").forEach(function (lane) { swipe(lane, confirmDelete); }); // no bin while roasts are picked for a blend
    $("rsorts").innerHTML = SORTS.map(function (s) { return '<button data-s="' + s[0] + '"' + (s[0] === sort ? ' class="on"' : "") + ">" + esc(s[1]) + (s[0] === sort ? "\u00a0↓" : "") + "</button>"; }).join("");
    $("rsorts").querySelectorAll("button").forEach(function (b) { b.onclick = function () { sort = b.dataset.s; remember(); renderList(); }; });
    $("rfilter").innerHTML = filter ? '<button class="filt" id="rclear">' + esc(filter.name) + ' ✕</button><span class="sb">' + (list.length === 1 ? trt("{0} roast", list.length) : trt("{0} roasts", list.length)) + "</span>" : "";
    if ($("rclear")) $("rclear").onclick = function () { filter = null; renderList(); };
    if (wanted) { // asked for by another tab: selected and brought into view
      var k = wanted, b = [].filter.call($("rlist").querySelectorAll(".rr"), function (x) { return x.dataset.k === k; })[0];
      wanted = null;
      if (b) { select(k); if (b.scrollIntoView) b.scrollIntoView({ block: "center" }); return; }
    }
    if (!selected && list.length && !blend) select(key(list[0]));
  }
  function remember() { try { localStorage.setItem("roastSort", sort); } catch (e) { /* the sort is a convenience */ } }

  function select(k) {
    selected = k; detail = null;
    $("rlist").querySelectorAll(".rr").forEach(function (b) { b.classList.toggle("sel", b.dataset.k === k); });
    var i = k.indexOf("/");
    send("get_roast", JSON.stringify({ origin: k.slice(0, i), name: k.slice(i + 1) }));
    $("rdetail").innerHTML = '<div class="none">' + trh("Reading the roast…") + '</div>';
  }

  // ---------- one roast ----------
  // A roast of this tablet takes its roasted weight and colour again: those tiles open the shared panels
  // (measure-sheets.js). A copy of a computer roast and a roast of the library stay read only.
  var MEASURED = { "Roasted weight": "weigh", "Colour": "colour" };
  // A figure and its unit never part at a line end: "182 °C", "412 g", "13 %"
  function glued(text) { return esc(text).replace(/(\d) (°[CF]|g\b|%|kWh)/g, "$1\u00a0$2"); }
  function tiles(d, editable) {
    return '<div class="tiles">' + d.tiles.map(function (t) {
      var sw = t.swatch ? '<i class="' + (t.filled ? "" : "ring") + '" style="background:' + t.swatch + ";border-color:" + t.swatch + '"></i>' : "";
      if (editable && MEASURED[t.key])
        return '<button class="tile mtap" data-m="' + MEASURED[t.key] + '"><span class="cap">' + esc(t.caption) +
          '<svg width="11" height="11" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg></span>' +
          '<span class="val num">' + sw + esc(t.value) + '</span><span class="sub">' + glued(t.sub) + "</span></button>";
      if (t.key === "Energy" && t.value !== "—") // the roast's energy: the tile opens its sheet, as the desktop's ›
        return '<button class="tile etap" aria-label="' + trh("Energy of the roast") + '"><span class="cap">' + esc(t.caption) +
          '<svg width="11" height="11" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg></span>' +
          '<span class="val num">' + esc(t.value.replace(" kWh", "")) + '<small>kWh</small></span><span class="sub">' + glued(t.sub) + "</span></button>";
      return '<div class="tile' + (t.value === "—" ? " nr" : "") + '"><span class="cap">' + esc(t.caption) + '</span><span class="val num">' + sw + esc(t.value) +
        '</span><span class="sub">' + glued(t.sub) + "</span></div>";
    }).join("") + "</div>";
  }
  document.addEventListener("click", function (e) {
    if (!selected || !e.target.closest || !e.target.closest(".etap")) return;
    var i = selected.indexOf("/");
    send("get_roast_energy", JSON.stringify({ origin: selected.slice(0, i), name: selected.slice(i + 1) }));
  });
  // Woken by a panel: let go when it closes. A device already connected (the coffee editor's scale) stays.
  var devices = {}, woke = { scale: false, colour: false }, live = { scale: false, colour: false }, seenReading = null;
  // Only the tablet's own roasts: a change to its copy of a computer roast would never reach the computer.
  function editable(d) { return d.origin === "tablet"; }
  function wake(kind, message, argument) {
    if (!live[kind]) { woke[kind] = true; send(message, argument); }
  }
  function letGo(kind) { if (woke[kind]) { woke[kind] = false; send(kind + "_disconnect"); } }
  function edit(d, field, value) {
    send("edit_roast", JSON.stringify({ origin: d.origin, name: d.name, field: field, value: value }));
  }
  document.addEventListener("click", function (e) {
    var tile = detail && e.target.closest && e.target.closest(".mtap");
    if (!tile) return;
    var d = detail;
    if (tile.dataset.m === "weigh") {
      var scale = devices.scale;
      if (scale) wake("scale", "scale_connect", JSON.stringify({ address: scale.address, name: scale.name }));
      MeasureSheets.weigh({ configured: !!scale, saved: tile.querySelector(".val").textContent,
        onUse: function (g) { edit(d, "roasted", g); },
        onClose: function () { letGo("scale"); } }); // as the desktop: the scale it woke is let go
    } else {
      var meter = devices.colour;
      if (meter) wake("colour", "colour_connect", meter.address);
      MeasureSheets.colour({ levels: d.colour_levels || [], configured: !!meter,
        onSave: function (basis, v) { edit(d, basis, v); }, onClose: function () { letGo("colour"); } });
    }
  });
  window.onColour = function (s) {
    live.colour = s.state === "connected";
    MeasureSheets.meter(s);
    if (s.reading_id == null) return;
    if (seenReading == null) seenReading = s.reading_id; // older than this screen
    else if (s.reading_id !== seenReading) { seenReading = s.reading_id; MeasureSheets.reading(s.reading); }
  };
  var scaleBefore = window.onScale; // the coffee editor's stock and density cards read the scale too
  window.onScale = function (s) { live.scale = s.state === "connected"; MeasureSheets.scale(s); if (scaleBefore) scaleBefore(s); };
  function curve(d, W, H) {
    var c = d.colours, pts = d.curve, end = Math.max(60, (d.marks.drop || (pts.length ? pts[pts.length - 1][0] : 600)) + 60);
    var levers = Object.keys(d.lanes).filter(function (k) { return c.levers[k]; }), laneH = 30, gap = 6;
    // The lanes' names stand in the left margin, never on a line: it widens for the longest one
    var names = levers.map(function (k) { return caps(LEVER_NAMES[k] || k); });
    var L = Math.max.apply(null, [40].concat(names.map(function (n) { return Math.ceil(nameWidth(n)) + 12; })));
    var R = 40, T = 54, B = 22 + levers.length * (laneH + gap), pw = W - L - R, ph = H - T - B; // two rows of chips above
    function X(t) { return L + Math.max(0, t) / end * pw; }
    function Y(v) { return T + (1 - (v - 50) / 200) * ph; }
    function RY(r) { return T + (1 - r / 25) * ph; }
    var svg = "", bt = "", et = "", ror = "";
    // The curve is °C; its ticks are round values of the unit shown
    (UNIT === "F" ? [200, 300, 400] : [100, 150, 200, 250]).forEach(function (v) { var y = Y(typedT(v)); svg += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y + '" y2="' + y + '" stroke="#313244"/><text x="' + (L - 6) + '" y="' + (y + 4) + '" text-anchor="end" font-size="11" fill="#6C7086">' + v + "</text>"; });
    (UNIT === "F" ? [10, 20, 30, 40] : [5, 10, 15, 20, 25]).forEach(function (r) { svg += '<text x="' + (W - R + 6) + '" y="' + (RY(r / shownD(1)) + 4) + '" font-size="11" fill="' + c.grain_rise + '">' + r + "</text>"; }); // RoR scale, per minute
    for (var m = 0; m <= end; m += 120) svg += '<text x="' + X(m) + '" y="' + (T + ph + 15) + '" text-anchor="middle" font-size="11" fill="#6C7086">' + Math.floor(m / 60) + ":" + ("0" + m % 60).slice(-2) + "</text>";
    var bands = [["charge", "dry_end", "rgba(137,220,235,.07)"], ["dry_end", "first_crack", "rgba(249,226,175,.07)"], ["first_crack", "drop", "rgba(243,139,168,.08)"]];
    bands.forEach(function (b) { if (d.marks[b[0]] != null && d.marks[b[1]] != null) svg += '<rect x="' + X(d.marks[b[0]]) + '" y="' + T + '" width="' + (X(d.marks[b[1]]) - X(d.marks[b[0]])) + '" height="' + ph + '" fill="' + b[2] + '"/>'; });
    pts.forEach(function (p) {
      if (p[0] < 0 || p[0] > end) return;
      if (p[1] != null) bt += (bt ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1);
      if (p[2] != null) et += (et ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[2]).toFixed(1);
    });
    // Rate of rise for the picture only: the bean temperature over the last 30 s, from the turning point to the drop
    for (var i = 0, j = 0; i < pts.length; i++) {
      while (j < i && pts[i][0] - pts[j][0] > 30) j++;
      if (pts[i][0] < 60 || (d.marks.drop != null && pts[i][0] > d.marks.drop) || pts[i][1] == null || pts[j][1] == null || pts[i][0] - pts[j][0] < 20) continue;
      var r = (pts[i][1] - pts[j][1]) / (pts[i][0] - pts[j][0]) * 60;
      if (r < 0 || r > 30) continue;
      ror += (ror ? "L" : "M") + X(pts[i][0]).toFixed(1) + " " + RY(r).toFixed(1);
    }
    var points = (d.points || []).filter(function (p) { return p.t >= 0 && p.t <= end; });
    points.forEach(function (p) { // the turning point dotted: computed, not marked
      svg += '<line x1="' + X(p.t) + '" x2="' + X(p.t) + '" y1="' + (T - 4) + '" y2="' + (T + ph) + '" stroke="' + (p.key === "tp" ? "#A6ADC8" : "#7F849C") +
        '" stroke-dasharray="' + (p.key === "tp" ? "1.5 3" : "4 3") + '"/>';
    });
    svg += '<path d="' + ror + '" fill="none" stroke="' + c.grain_rise + '" stroke-width="1.8"/><path d="' + et + '" fill="none" stroke="' + c.air + '" stroke-width="1.8" opacity=".85"/>' +
      '<path d="' + bt + '" fill="none" stroke="' + c.grain + '" stroke-width="3"/>' + milestoneChips(points, X, Y, L, W - R, T, c);
    levers.forEach(function (k, n) {
      var top = T + ph + 22 + n * (laneH + gap), steps = d.lanes[k].slice().sort(function (a, b) { return a[0] - b[0]; }), held = null, path = "";
      steps.forEach(function (s) { if (s[0] <= 0) held = s[1]; });
      var seq = (held != null ? [[0, held]] : []).concat(steps.filter(function (s) { return s[0] > 0 && s[0] <= end; }));
      seq.forEach(function (s, i) { var y = top + laneH - s[1] / 100 * laneH; path += (i ? " H" + X(s[0]).toFixed(1) + " V" : "M" + X(s[0]).toFixed(1) + " ") + y.toFixed(1); });
      if (seq.length) path += " H" + X(d.marks.drop != null ? d.marks.drop : end).toFixed(1);
      svg += '<rect x="' + L + '" y="' + top + '" width="' + pw + '" height="' + laneH + '" rx="6" fill="#1E1E2E"/><path d="' + path + '" fill="none" stroke="' + c.levers[k] + '" stroke-width="1.8"/>' +
        '<text class="lane" x="' + (L - 6) + '" y="' + (top + laneH / 2 + 4) + '" text-anchor="end" font-size="10" font-weight="700" fill="' + c.levers[k] + '">' + names[n] + "</text>";
    });
    return '<svg viewBox="0 0 ' + W + " " + H + '" width="100%" height="100%" preserveAspectRatio="xMidYMid meet">' + svg + "</svg>";
  }
  // As the desktop's curve: a dot where each milestone happened, and a chip naming it with its bean temperature
  // and time; chips that would overlap take the second row, then give up their time, then their temperature.
  var MILESTONE_NAMES = { charge: tr("CHARGE"), tp: tr("TP"), dry_end: tr("DRY END"), first_crack: tr("FIRST CRACK"), drop: tr("DROP") };
  var LEVER_NAMES = { burner: tr("Burner"), air: tr("Air"), drum: tr("Drum"), extractor: tr("Extractor") };
  // At most: bold capitals of 10 px, a Chinese, Japanese or Korean character being square
  function nameWidth(name) { return Array.from(name).reduce(function (w, ch) { return w + (ch > "\u2E7F" ? 10 : 7.8); }, 0); }
  function milestoneChips(points, X, Y, left, right, T, c) {
    var svg = "", rows = [left - 1, left - 1];
    points.forEach(function (p) {
      var name = MILESTONE_NAMES[p.key], reading = Math.round(shownT(p.bt)) + " " + deg();
      var s = Math.round(p.t), clock = Math.floor(s / 60) + ":" + ("0" + s % 60).slice(-2), placed = null;
      [name + "  " + reading + "  " + clock, name + "  " + reading, name].some(function (text) {
        var w = text.length * 6.6 + 18, x = X(p.t) + 3;
        if (x + w > right) x = X(p.t) - 3 - w; // near the right edge the chip hangs left
        for (var row = 0; row < 2; row++) if (x > rows[row] + 3) { placed = { text: text, w: w, x: x, row: row }; return true; }
        return false;
      });
      if (!placed) placed = { text: name, w: name.length * 6.6 + 18, x: X(p.t) + 3, row: rows[0] <= rows[1] ? 0 : 1 };
      rows[placed.row] = placed.x + placed.w;
      var y = 4 + placed.row * 24;
      svg += '<rect x="' + placed.x.toFixed(1) + '" y="' + y + '" width="' + placed.w.toFixed(1) + '" height="20" rx="10" fill="#313244"/>' +
        '<text x="' + (placed.x + 9).toFixed(1) + '" y="' + (y + 14) + '" font-size="11" font-weight="700" fill="#CDD6F4" xml:space="preserve">' + esc(placed.text) + "</text>";
      var cy = Y(p.bt);
      if (cy >= T && cy <= T + (Y(50) - T))
        svg += '<circle cx="' + X(p.t).toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="6" fill="#11111B"/><circle cx="' + X(p.t).toFixed(1) + '" cy="' + cy.toFixed(1) +
          '" r="4" fill="' + (p.key === "tp" ? "#A6ADC8" : c.grain) + '"/>';
    });
    return svg;
  }
  function when(d) { return d.epoch ? day(d.epoch) + " · " + time(d.epoch) : ""; }
  // The tasting, as the desktop recalls it above a roast; red when it found a defect.
  function tasted(d) {
    return d.tasted ? ' · <span style="color:' + (d.defects.length ? "var(--red)" : "var(--green)") + '">' + trf("Tasted: {0}", esc(d.tasted)) + "</span>" : "";
  }
  function actions(d) {
    var hasCoffee = d.bean_uuid && onOpenCoffee && onOpenCoffee(d.bean_uuid, true);
    return '<div class="acts">' + (hasCoffee ? '<button class="btn" id="rcoffee">' + trh("Open the coffee") + '</button>' : "") +
      (!d.tasting && d.roast_uuid ? '<button class="btn" id="rtaste">' + trh("Taste…") + '</button>' : "") +
      '<button class="rsim" id="rsim" aria-label="' + trh("Replay as a simulation") + '"><svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.34-5.66M20 4v4h-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><path d="M10 9l5 3-5 3z" fill="currentColor"/></svg></button>' +
      '<button class="rfollow" id="rfollow" aria-label="' + trh("Follow this roast") + '"><svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.34-5.66M20 4v4h-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>' +
      (printable(d) ? '<button class="rprint" id="rprint" aria-label="' + trh("Print label") + '"><svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">' +
        '<path id="rprinticon" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>' : "") +
      // A roast this tablet recorded goes to the library from here; the computer's, from the computer (Tilau, 2026-11-24)
      (d.origin === "tablet" ? '<button class="rpub" id="rpub" aria-label="' + trh("Publish to the library") + '">' + LibraryTab.ICON.cloud + "</button>" : "") +
      '<button class="rcard" id="rcard" aria-label="' + trh("Share the roast card") + '">' + RoastCard.ICON + "</button>" +
      '<button class="rshare" id="rshare" aria-label="' + trh("Share the roast") + '"><svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><circle cx="18" cy="5" r="2.6" fill="none" stroke="currentColor" stroke-width="2"/>' +
      '<circle cx="6" cy="12" r="2.6" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="18" cy="19" r="2.6" fill="none" stroke="currentColor" stroke-width="2"/>' +
      '<path d="M8.3 10.8l7.4-4.4M8.3 13.2l7.4 4.4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button></div>';
  }
  // A label needs the roast's coffee in the BeanCave and a label printer in the devices.
  function printable(d) { return !!(d.coffee && labelPrinter.device); }
  // Grey until the printer is found, then what it is doing.
  function drawPrint() {
    if ($("bprint")) drawPrintButton($("bprint"));
    BlendsTab.drawPrint();
    if ($("rprint")) drawPrintIcon($("rprint"), $("rprinticon"));
  }
  function drawPrintIcon(button, path) {
    var icon = labelPrinter.icon(true);
    button.classList.toggle("working", icon.working);
    button.style.borderColor = icon.colour;
    button.style.background = icon.colour + "1f";
    path.setAttribute("stroke", icon.colour);
    path.setAttribute("d", icon.path);
  }
  /** The wide Print of a blend being made: grey until the printer is found, its model under the word. */
  function drawPrintButton(button) {
    var icon = labelPrinter.icon(true);
    button.classList.toggle("off", icon.colour === "#6C7086");
    button.classList.toggle("working", icon.working);
    button.querySelector("small").textContent = labelPrinter.model() ? "Niimbot " + labelPrinter.model() : "Niimbot";
  }
  /** That button, with a label printer in the devices; nothing without. */
  function printButton(id) {
    return labelPrinter.device ? '<button class="bl-print" id="' + id + '">' + PRINTER + "<span><b>" + trh("Print") + "</b><small></small></span></button>" : "";
  }
  // ---------- a blend being made ----------
  // As the desktop's: 2 or 3 roasts mixed after roasting, their shares in whole percents of 1 to 99 adding up to 100,
  // laid out by the core (tilaucore.label_30mm.blend_layout). One label a touch on Print; no copies on a tablet.
  var BLEND_MAX = 3, HUES = BlendsTab.HUES;
  var blend = null; // {picked: ["origin/name"], shares, name, named, url}
  var onScreen = false; // the tab is on screen: a roast read after it was left is not drawn (it would watch the printer again)
  var PRINTER = '<svg width="30" height="30" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 9V3h10v6M7 17H4v-7h16v7h-3M7 14h10v7H7z" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';

  /** The blend icon; touched again, it leaves the blend and the list is the list again. */
  function toggleBlend() {
    if (blend) { leaveBlend(); return; }
    closeSwipe();
    blend = { picked: [], shares: [], name: "", named: false, url: null };
    $("rblend").classList.add("on"); $("rblend").setAttribute("aria-pressed", "true");
    $("roastsview").classList.add("blending");
    if (labelPrinter.state !== "working") labelPrinter.state = null;
    labelPrinter.watch(true);
    renderList(); drawBlend();
  }
  /** [leaving] the tab or the roasts: nothing is drawn or asked again; hide() lets the printer go. */
  function leaveBlend(leaving) {
    if (!blend) return;
    blend = null; preview(null);
    $("rblend").classList.remove("on"); $("rblend").setAttribute("aria-pressed", "false");
    $("roastsview").classList.remove("blending");
    if (leaving) return;
    // The printer stays watched: a blend label being printed is not cut, the roast shown next sets the watch.
    var back = selected;
    renderList(); // selects the first roast when none was shown
    if (back) select(back); // the roast shown before comes back
    else if (!selected) { labelPrinter.watch(false); $("rdetail").innerHTML = ""; } // no roast listed
  }
  function byKey(k) { return rows.filter(function (r) { return key(r) === k; })[0]; }
  function pickRoast(k) {
    var i = blend.picked.indexOf(k);
    if (i >= 0) blend.picked.splice(i, 1);
    else if (byKey(k) && blend.picked.length < BLEND_MAX) blend.picked.push(k); // a coffee not in the BeanCave goes under the roast's title, as on the desktop
    else return;
    pickedChanged();
    renderList();
  }
  function pickedChanged() {
    blend.shares = BlendsTab.even(blend.picked.length);
    blend.url = null;
    drawBlend(); askPreview();
  }
  function blendName(k) { var r = byKey(k); return r ? r.coffee || r.title : ""; }
  function roastOf(k) { var i = k.indexOf("/"); return { origin: k.slice(0, i), name: k.slice(i + 1) }; }
  function drawBlend() {
    var n = blend.picked.length;
    if (n < 2) {
      var slots = [0, 1, 2].map(function (k) {
        return '<div class="bl-slot"' + (k < n ? ' style="border-style:solid;border-color:' + HUES[k] + ";background:" + HUES[k] + ';color:#11111B"' : "") + ">" + (k < n ? k + 1 : "+") + "</div>";
      }).join("");
      $("rdetail").innerHTML = '<div class="bl"><div class="bl-wait"><div class="bl-slots">' + slots + "</div>" + trh("Tap 2 or 3 roasts") + "</div></div>";
      return;
    }
    var names = blend.picked.map(blendName);
    if (!blend.named) blend.name = BlendsTab.suggested(names); // follows the roasts picked until it is typed
    $("rdetail").innerHTML = '<div class="bl"><input class="bl-name" id="bname" maxlength="60" autocomplete="off" aria-label="' + trh("Name of the blend") + '" placeholder="' + trh("Name your blend") + '" value="' + esc(blend.name) + '">' +
      '<div id="bsplit"></div><div class="bl-foot"><div class="bl-prev"><img id="bprev" alt="' + trh("The blend label as it will print") + '"' + (blend.url ? ' src="' + blend.url + '"' : "") + "></div>" +
      '<div class="bl-do"><button class="bl-save" id="bsave">✓ ' + trh("Save") + "</button>" + printButton("bprint") + "</div></div></div>";
    BlendsTab.split($("bsplit"), names, blend.shares, askPreview);
    $("bname").oninput = function () { blend.name = this.value; blend.named = !!this.value.trim(); };
    $("bsave").onclick = function () {
      BlendsTab.save({ op: "save", name: blend.name, roasts: blend.picked.map(roastOf), shares: blend.shares }, function () { if (blend) showSide("blends"); });
    };
    if ($("bprint")) $("bprint").onclick = function () { printBlend(blendRequest(), showBlend); };
    drawPrint();
  }
  function blendRequest() { return { roasts: blend.picked.map(roastOf), shares: blend.shares }; }
  function showBlend(url) { if (blend) { blend.url = url; if ($("bprev")) $("bprev").src = url; } }
  function askPreview() { preview(blend && blend.picked.length >= 2 ? blendRequest() : null, showBlend); }

  // The label of a blend, being made or saved: asked of the core, its drawing given to who asked last.
  var asked = null, askSeq = 0, askTimer = null; // {seq, draw}
  var blendPrinting = false; // a blend label asked of the core: it still prints once the blend is left
  /** The label as it will print, asked a moment after the last change; null: nothing is awaited any more. */
  function preview(request, draw) {
    clearTimeout(askTimer); asked = null;
    if (request) askTimer = setTimeout(function () { askLabel(request, draw, false); }, 150);
  }
  function askLabel(request, draw, print) {
    asked = { seq: ++askSeq, draw: draw };
    send("blend_label", JSON.stringify(Object.assign({}, request, { seq: askSeq, print: print })));
  }
  function printBlend(request, draw) {
    if (!labelPrinter.start()) return;
    clearTimeout(askTimer); // the preview it overtakes is drawn from it
    blendPrinting = true;
    askLabel(request, draw, true);
  }
  /** The core's answer: a print goes to the printer, the latest layout (preview or print) to who asked. */
  function blendReply(reply) {
    if (!reply) { // the session refused: a roast file gone
      if (blendPrinting) { blendPrinting = false; labelPrinter.print(null, tr("No blend label: a roast could not be read")); }
      return;
    }
    if (reply.print) { blendPrinting = false; labelPrinter.print(reply.layout); }
    if (!asked || reply.seq !== asked.seq) return; // left, or overtaken by a later change
    Label.ready().then(function () {
      if (asked && reply.seq === asked.seq) asked.draw(Label.oneBit(Label.roast30(reply.layout)).url);
    });
  }
  // What the saved blends borrow from this tab: its list, its bin, its label printer.
  BlendsTab.init({
    roastOf: roastOf, swipe: swipe, askDelete: askDelete, bin: function () { return BIN; }, words: function () { return query; },
    preview: preview, print: printBlend, printButton: printButton, drawPrintButton: drawPrintButton, drawPrintIcon: drawPrintIcon,
    hasPrinter: function () { return !!labelPrinter.device; },
    fresh: function () { if (labelPrinter.state !== "working") labelPrinter.state = null; }, // "printed" was another blend's label
    pick: function () { showSide("roasts"); if (!blend) toggleBlend(); }
  });
  // The desktop's banner above a tasted roast: what was tasted, and Edit.
  function banner(d) {
    if (!d.tasting) return "";
    // The whole banner opens the tasting: a touch screen needs no Edit button.
    return '<button class="tban" id="rtaste"><span>' + trf("Tasted: {0}", '<b style="color:' + (d.defects.length ? "var(--red)" : "var(--green)") + '">' + esc(d.tasted) + "</b>") +
      '</span><span style="flex:1"></span>' + (d.is_reference ? '<span class="tstar">★ ' + trh("Reference") + '</span>' : "") + '<span class="tchev">›</span></button>';
  }
  // The desktop's tasting form: verdict, what was off, notes, what the next roast changes; the reference star on a Yes.
  function tasteSheet(d) {
    var w = d.words, t = d.tasting || { verdict: "", defects: [], notes: "" };
    var st = { verdict: t.verdict, defects: t.defects.slice(), star: d.is_reference, confirm: false };
    var el = document.createElement("div");
    el.className = "ce-scrim";
    el.onclick = function (e) { if (e.target === el) el.remove(); }; // touching outside closes
    document.body.appendChild(el);
    function next() {
      var hit = w.defects.filter(function (x) { return st.defects.indexOf(x[0]) >= 0; })[0];
      if (hit) return [hit[2], hit[3]];
      if (st.verdict === "yes") return w.same;
      return st.verdict ? w.tick : null;
    }
    function render() {
      var nx = next(), starShown = d.bean_uuid && (st.verdict === "yes" || d.is_reference);
      el.innerHTML = '<div class="tsheet"><h3>' + trh("Tasting") + '</h3><span class="tsub">' + esc([d.coffee || d.title, d.epoch ? trt("Roasted {0}", day(d.epoch)) : "",
          d.rest_days != null ? (d.rest_days === 1 ? trt("{0} day of rest", d.rest_days) : trt("{0} days of rest", d.rest_days)) : ""].filter(Boolean).join(" · ")) + "</span>" +
        '<span class="tq">' + trh("Would you roast it the same way again?") + '</span><div class="tvrow">' + w.verdicts.map(function (v) {
          return '<button class="tvb' + (st.verdict === v[0] ? " on" : "") + '" data-v="' + v[0] + '">' + esc(v[1]) + "</button>"; }).join("") +
        (starShown ? '<button class="tstarb' + (st.star ? " on" : "") + '" id="tstar" aria-label="' + esc(st.star ? tr("Reference roast") : tr("Make it the reference roast")) + '">' + (st.star ? "★" : "☆") + "</button>" : "") + "</div>" +
        '<span class="tq">' + trh("What was off?") + '<small>' + trh("optional") + '</small></span><div class="tdgrid">' + w.defects.map(function (x) {
          return '<button class="tdb' + (st.defects.indexOf(x[0]) >= 0 ? " on" : "") + '" data-d="' + x[0] + '">' + esc(x[1]) + "</button>"; }).join("") + "</div>" +
        '<textarea id="tnotes" class="tnotes" placeholder="' + trh("Notes — e.g. lovely body, fruit fades fast") + '">' + esc(t.notes) + "</textarea>" +
        (nx ? '<div class="tnext"><span>' + esc(caps(tr("Next time"))) + '</span><b>' + esc(nx[0]) + "</b><small>" + esc(nx[1]) + "</small></div>" : "") +
        (st.confirm ? '<div class="tconfirm">' + trh("Replace the reference roast with this one?") + '<span style="flex:1"></span><button class="btn" id="tno">' + trh("Keep the ★ one") + '</button><button class="btn pri" id="tyes">' + trh("Replace") + '</button></div>'
          : '<div class="tacts"><button class="btn pri" id="tsave">✓ ' + trh("Save") + '</button></div>') + "</div>";
      el.querySelectorAll("[data-v]").forEach(function (b) { b.onclick = function () { keepNotes(); st.verdict = st.verdict === b.dataset.v ? "" : b.dataset.v; render(); }; });
      el.querySelectorAll("[data-d]").forEach(function (b) { b.onclick = function () {
        keepNotes(); var i = st.defects.indexOf(b.dataset.d); if (i >= 0) st.defects.splice(i, 1); else st.defects.push(b.dataset.d); render(); }; });
      if ($("tstar")) $("tstar").onclick = function () { keepNotes(); st.star = !st.star; render(); };
      if ($("tsave")) $("tsave").onclick = function () {
        keepNotes();
        if (starShown && st.star && d.has_reference && !d.is_reference) { st.confirm = true; render(); return; }
        save(starShown);
      };
      if ($("tno")) $("tno").onclick = function () { st.star = false; save(true); }; // saved, the reference stays
      if ($("tyes")) $("tyes").onclick = function () { save(true); };
    }
    function keepNotes() { if ($("tnotes")) t.notes = $("tnotes").value; }
    function save(starShown) {
      send("save_tasting", JSON.stringify({ origin: d.origin, name: d.name, verdict: st.verdict, defects: st.defects,
        notes: t.notes, reference: starShown ? st.star : null }));
      el.remove();
    }
    render();
  }
  function wireActions(d) {
    if ($("rtaste")) $("rtaste").onclick = function () { tasteSheet(d); };
    if ($("rcoffee")) $("rcoffee").onclick = function () { closeFull(); onOpenCoffee(d.bean_uuid); };
    $("rdetail").querySelectorAll("#rviews button").forEach(function (b) { b.onclick = function () { view = b.dataset.v; showDetail(d); }; });
    $("rshare").onclick = function () { send("roast_share", d.origin + "/" + d.name); };
    $("rcard").onclick = function () { cardSharer.ask(this, JSON.stringify({ origin: d.origin, name: d.name })); };
    if ($("rpub")) $("rpub").onclick = function () { send("library_publish_check", JSON.stringify({ origin: d.origin, name: d.name })); };
    $("rsim").onclick = function () { send("simulate", JSON.stringify({ origin: d.origin, name: d.name })); };
    $("rfollow").onclick = function () { send("set_follow", JSON.stringify({ origin: d.origin, name: d.name })); };
    if ($("rprint")) $("rprint").onclick = function () {
      if (labelPrinter.start()) send("roast_label", JSON.stringify({ origin: d.origin, name: d.name }));
    };
  }
  // The roast drawn over the plan it kept, the values of both at each milestone; `view` stays from one roast to the next.
  var view = "curve";
  function clock(s) { s = Math.round(s); return Math.floor(s / 60) + ":" + ("0" + s % 60).slice(-2); }
  function planned(d) { return view === "plan" && !!d.beside; }
  // At most: a Chinese, Japanese or Korean character is square
  function wide(text, size) { return Array.from(text).reduce(function (w, ch) { return w + (ch > "\u2E7F" ? 1 : ch === " " ? 0.3 : 0.6) * size; }, 0); }
  // The same texts, in order, moved as little as needed to clear one another between low and high
  function spread(items, low, high) {
    items.forEach(function (it, i) { it.x = Math.max(it.x, i ? items[i - 1].x + items[i - 1].w + 7 : low); });
    for (var i = items.length - 1, edge = high; i >= 0; i--) { items[i].x = Math.min(items[i].x, edge - items[i].w); edge = items[i].x - 7; }
    return items;
  }
  function planPicture(d, W, H) {
    var roast = d.beside.roast, plan = d.beside.plan, TEXT = "#CDD6F4", SUB = "#A6ADC8", ROAST = "#89B4FA", PLAN = "#B4BEFE";
    var KEYS = ["charge", "turning_point", "dry_end", "first_crack", "drop"];
    var NAMES = { charge: tr("Charge"), turning_point: tr("Turning point"), dry_end: tr("Dry end"), first_crack: tr("First crack"), drop: tr("Drop") };
    var bands = [["heater", tr("Burner"), "#F38BA8"], ["airflow", tr("Air"), "#89DCEB"]].filter(function (b) {
      return Object.keys(roast.levels[b[0]]).length || Object.keys(plan.levels[b[0]]).length;
    });
    var bandH = 74, gap = 6, L = Math.max.apply(null, [64].concat(bands.map(function (b) { return Math.ceil(wide(b[1], 14)) + 22; }))), R = 64;
    var T = 82, B = H - bands.length * (bandH + gap), end = Math.max(roast.marks.drop[0], plan.marks.drop[0]), all = [], svg = "";
    [roast, plan].forEach(function (c) {
      c.curve.forEach(function (p) { all.push(p[1]); });
      KEYS.forEach(function (k) { if (c.marks[k]) all.push(c.marks[k][1]); });
    });
    var low = Math.min.apply(null, all), high = Math.max.apply(null, all);
    function X(t) { return L + t / end * (W - L - R); }
    function Y(v) { return B - 28 - (v - low) / Math.max(1, high - low) * (B - T - 50); }
    function text(x, y, size, weight, fill, words, ground) { // ringed with its ground: a line passing behind never crosses it
      return '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" font-size="' + size + '" font-weight="' + weight + '" fill="' + fill + '" stroke="' + (ground || "var(--pg)") +
        '" stroke-width="5" stroke-linejoin="round" paint-order="stroke">' + esc(words) + "</text>";
    }
    function degrees(v) { return Math.round(shownT(v)) + "\u00a0" + deg(); }
    function line(points, stroke, width, dash) {
      return '<path d="' + points.map(function (p, i) { return (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1); }).join("") + '" fill="none" stroke="' + stroke +
        '" stroke-width="' + width + '" stroke-linejoin="round"' + (dash ? ' stroke-dasharray="7 5"' : "") + "/>";
    }
    // Each line with its name and its own colour figure, read together
    var right = W - 8, size = W < 560 ? 12 : 13;
    [[plan, tr("Planned"), PLAN, PLAN, 2, true], [roast, tr("This roast"), TEXT, ROAST, 3, false]].forEach(function (c) {
      function ending(x, weight, words) { return text(x, 16, size, weight, c[2], words).replace("<text", '<text text-anchor="end"'); } // held against what follows it
      var figure = c[0].colour ? c[0].colour.text : "—", words = c[1] + " · " + tr("Colour"), x = right - figure.length * size * 0.66;
      svg += ending(right, 700, figure);
      if (c[0].colour) { svg += '<circle cx="' + (x - 9).toFixed(1) + '" cy="11.5" r="6" fill="' + c[0].colour.swatch + '" stroke="' + SUB + '"/>'; x -= 16; }
      x -= 5;
      svg += ending(x, 500, words);
      x -= wide(words, size * 0.92);
      svg += line([[x - 32, 11.5], [x - 8, 11.5]], c[3], c[4], c[5]);
      right = x - 32 - (W < 560 ? 18 : 30);
    });
    [["charge", "dry_end", "#89DCEB"], ["dry_end", "first_crack", "#F9E2AF"], ["first_crack", "drop", "#F38BA8"]].forEach(function (b) {
      var from = roast.marks[b[0]], to = roast.marks[b[1]];
      if (from && to) svg += '<rect x="' + X(from[0]).toFixed(1) + '" y="' + T + '" width="' + (X(to[0]) - X(from[0])).toFixed(1) + '" height="' + (B - T) + '" fill="' + b[2] + '" opacity=".08"/>';
    });
    bands.forEach(function (b, n) {
      var top = B + gap + n * (bandH + gap), foot = top + bandH - 4;
      function steps(c) {
        var points = [], last = c.marks.drop[0];
        c.steps[b[0]].forEach(function (s) {
          var x = X(Math.min(s[0], last)), y = foot - s[1] * 0.3;
          if (points.length) points.push([x, points[points.length - 1][1]]);
          points.push([x, y]);
        });
        if (points.length) points.push([X(last), points[points.length - 1][1]]);
        return points;
      }
      var done = steps(roast), asked = steps(plan);
      svg += '<rect x="0" y="' + top + '" width="' + W + '" height="' + bandH + '" rx="10" fill="var(--pb)"/>';
      if (done.length) svg += '<path d="M' + done[0][0].toFixed(1) + " " + foot + done.map(function (p) { return "L" + p[0].toFixed(1) + " " + p[1].toFixed(1); }).join("") + "L" + done[done.length - 1][0].toFixed(1) + " " + foot +
        'Z" fill="' + b[2] + '" opacity=".14"/>' + line(done, b[2], 2.5);
      if (asked.length) svg += line(asked, PLAN, 2, true);
      svg += text(10, top + 21, 14, 700, b[2], b[1], "var(--pb)");
    });
    KEYS.forEach(function (k) {
      if (roast.marks[k]) { var x = X(roast.marks[k][0]).toFixed(1); svg += '<line x1="' + x + '" x2="' + x + '" y1="' + T + '" y2="' + H + '" stroke="#9399B2" stroke-width="1.2" stroke-dasharray="4 4"/>'; }
    });
    bands.forEach(function (b, n) { // the setting held on reaching each milestone, the planned one under it
      var top = B + gap + n * (bandH + gap);
      spread(KEYS.filter(function (k) { return k !== "turning_point" && roast.marks[k] && (roast.levels[b[0]][k] != null || plan.levels[b[0]][k] != null); }).map(function (k) {
        var pair = [roast, plan].map(function (c) { var v = c.levels[b[0]][k]; return v == null ? "—" : Math.round(v) + "\u00a0%"; });
        return { x: X(roast.marks[k][0]) + 7, w: Math.max(wide(pair[0], 16), wide(pair[1], 14)), pair: pair };
      }), L, W - 4).forEach(function (it) { svg += text(it.x, top + 19, 16, 700, TEXT, it.pair[0], "var(--pb)") + text(it.x, top + 36, 14, 500, PLAN, it.pair[1], "var(--pb)"); });
    });
    svg += line(plan.curve.map(function (p) { return [X(p[0]), Y(p[1])]; }), PLAN, 2, true) + line(roast.curve.map(function (p) { return [X(p[0]), Y(p[1])]; }), ROAST, 3);
    KEYS.forEach(function (k) { var m = roast.marks[k]; if (m) svg += '<circle cx="' + X(m[0]).toFixed(1) + '" cy="' + Y(m[1]).toFixed(1) + '" r="6.5" fill="' + ROAST + '" stroke="var(--pg)" stroke-width="2.5"/>'; });
    KEYS.forEach(function (k) { var m = plan.marks[k]; if (m) svg += '<circle cx="' + X(m[0]).toFixed(1) + '" cy="' + Y(m[1]).toFixed(1) + '" r="5" fill="var(--pg)" stroke="' + PLAN + '" stroke-width="2"/>'; });
    spread(KEYS.filter(function (k) { return roast.marks[k]; }).map(function (k) {
      var m = roast.marks[k], rows = [[NAMES[k], 13, 600, SUB, 38], [degrees(m[1]), 18, 700, TEXT, 58]].concat(k === "charge" ? [] : [[clock(m[0]), 14, 500, TEXT, 75]]);
      var w = Math.max.apply(null, rows.map(function (r) { return wide(r[0], r[1]); }));
      return { x: X(m[0]) - w / 2, w: w, rows: rows };
    }), 2, W - 2).forEach(function (it) {
      it.rows.forEach(function (r) { svg += text(it.x + it.w / 2, r[4], r[1], r[2], r[3], r[0]).replace("<text", '<text text-anchor="middle"'); });
    });
    // The planned values beside each hollow point, on the side away from the roast's curve
    var charge = plan.marks.charge, tp = plan.marks.turning_point;
    if (charge) svg += text(X(0) - 11, Y(charge[1]) + 5, 14, 500, PLAN, degrees(charge[1])).replace("<text", '<text text-anchor="end"');
    if (tp) svg += text(X(tp[0]) + 11, Y(tp[1]) + 20, 14, 500, PLAN, degrees(tp[1]) + " · " + clock(tp[0]));
    spread(["dry_end", "first_crack", "drop"].filter(function (k) { return plan.marks[k]; }).map(function (k) {
      var m = plan.marks[k], over = roast.curve.filter(function (p) { return p[0] >= m[0]; })[0];
      return { x: X(m[0]) + 4, w: wide(degrees(m[1]), 14), m: m, y: Y(m[1]) + (!over || over[1] >= m[1] ? 23 : -28) };
    }), L, W - 2).forEach(function (it) { svg += text(it.x, it.y, 14, 500, PLAN, degrees(it.m[1])) + text(it.x, it.y + 17, 14, 500, PLAN, clock(it.m[0])); });
    return '<svg viewBox="0 0 ' + W + " " + H + '" width="100%" height="100%" preserveAspectRatio="xMidYMid meet">' + svg + "</svg>";
  }
  function picture(el, d, W, H) { // the plan is drawn at the size of its place, so its figures keep theirs
    el.classList.toggle("plan", planned(d));
    el.innerHTML = planned(d) ? planPicture(d, Math.max(el.clientWidth - 20 || W, 460), Math.max(el.clientHeight - 20 || H, 360)) : curve(d, W, H);
  }
  function showDetail(d) {
    detail = d;
    $("rdetail").innerHTML = '<div class="rhead"><div><h3>' + esc(d.title) + '</h3><span class="when num">' + esc(when(d)) + "</span></div>" +
      (d.beside ? '<div class="seg" id="rviews">' + [["curve", tr("Curve")], ["plan", tr("Plan")]].map(function (v) {
        return '<button data-v="' + v[0] + '"' + (v[0] === view ? ' class="on"' : "") + ">" + esc(v[1]) + "</button>";
      }).join("") + "</div>" : "") + "</div>" + banner(d) + '<div class="mini"></div>' + tiles(d, editable(d)) + actions(d);
    var mini = $("rdetail").querySelector(".mini");
    picture(mini, d, 760, 330);
    wireActions(d);
    doubleTap(mini, function () { full(d); }); // the picture opens full screen
    if (labelPrinter.state !== "working") labelPrinter.state = null; // "printed" was another roast's label
    labelPrinter.watch(printable(d));
    drawPrint();
  }
  function full(d) {
    box = document.createElement("div");
    box.id = "rview";
    box.innerHTML = '<header><button class="back" id="rback">‹ ' + trh("Roasts") + '</button><span class="brand">' + esc(d.title) + '</span><span class="sb num">' + esc(when(d)) + tasted(d) +
      '</span><span style="flex:1"></span></header><div class="rvbody"><div class="mini big"></div>' + tiles(d) + "</div>";
    document.body.appendChild(box);
    picture(box.querySelector(".mini"), d, 1160, 470);
    $("rback").onclick = closeFull;
    doubleTap(box.querySelector(".mini"), closeFull); // and closes it the same way
  }
  // Two taps close in time and place, as a tablet zooms in and out.
  function doubleTap(el, run) {
    var last = null;
    el.addEventListener("pointerup", function (e) {
      if (last && e.timeStamp - last.t < 350 && Math.abs(e.clientX - last.x) < 40 && Math.abs(e.clientY - last.y) < 40) { last = null; run(); return; }
      last = { t: e.timeStamp, x: e.clientX, y: e.clientY };
    });
  }
  function closeFull() { if (box) { box.remove(); box = null; } }

  return {
    curve: curve, // the same picture for a roast of the library (library.js)
    tiles: tiles,
    init: function (openCoffee) {
      onOpenCoffee = openCoffee;
      try { sort = localStorage.getItem("roastSort") || "recent"; } catch (e) { sort = "recent"; }
      $("rsearch").oninput = function () { query = this.value; if (side === "blends") BlendsTab.list(); else renderList(); };
      $("rside").querySelectorAll("button").forEach(function (b) { b.onclick = function () { showSide(b.dataset.v); }; });
      $("rblend").onclick = toggleBlend;
    },
    show: function (coffee, roast) { onScreen = true; leaveBlend(true); BlendsTab.close();
      if (side === "blends") { query = ""; $("rsearch").value = ""; } // the blend searched for would hide the roasts asked for
      side = "roasts"; drawSide(); filter = coffee || null; selected = null; wanted = roast || null; send("get_roasts"); }, // roast: "origin/name", opened (Planning › Details)
    hide: function () { onScreen = false; leaveBlend(true); preview(null); BlendsTab.close(); labelPrinter.watch(false); MeasureSheets.close(); }, // a panel left open would save to a roast no longer shown
    setPrinter: function (device) { labelPrinter.device = device && device.enabled ? device : null; },
    setDevices: function (d) {
      devices = { scale: d.scale && d.scale.enabled ? d.scale : null, colour: d.colour && d.colour.enabled ? d.colour : null };
    },
    label: function (layout) { labelPrinter.print(layout); },
    blend: blendReply,
    card: function (card) { cardSharer.reply(card); },
    rows: function (list) {
      rows = list;
      if (blend) { // a roast deleted meanwhile leaves the blend
        var before = blend.picked.length;
        blend.picked = blend.picked.filter(byKey);
        if (blend.picked.length !== before) pickedChanged();
      }
      renderList();
    },
    roast: function (d) { if (blend || side === "blends" || !onScreen) return; if (d && d.origin + "/" + d.name === selected) showDetail(d); else if (!d) $("rdetail").innerHTML = '<div class="none">' + trh("This roast could not be read.") + '</div>'; }
  };
})();
