// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

// BeanCave › Planning: the desktop's rest calendar (Planning icon) for a finger. Each roast is a bar across the days
// since it was roasted: resting, ready, then drink soon, with ❄ where its window closes. A roast follows what it was
// roasted for: one bar for filter or espresso, two for omni (filter above espresso). The core reads every
// roast's windows (tilaucore.rest_window, through planning.py); the page only draws them and the roast's sheet.
"use strict";
var PlanningTab = (function () {
  var data = null, shown = false, picked = null, onDetails = null;
  var DW = 24, PITCH = 84, HEAD = 36, GUTTER = 36, BEFORE = 3, AFTER = 10; // a day's width, a line's height, the card's edge before its first day, days drawn around the roasts
  var STATE = { fresh: [tr("Resting"), "var(--accent)"], optimal: [tr("Ready"), "var(--green)"],
    near_peak: [tr("Drink soon"), "var(--yellow)"], stale: [tr("Past its best"), "var(--peach)"] };
  var ICON = {
    bean: function (size, colour) {
      var fill = colour ? 'fill="' + colour + '"' : 'fill="none" stroke="var(--muted)" stroke-width="1.6"';
      return '<svg width="' + size + '" height="' + size + '" viewBox="0 0 24 24" aria-hidden="true"><g transform="rotate(-28 12 12)"><ellipse cx="12" cy="12" rx="7" ry="10" ' + fill +
        '/><path d="M9 4c3 4 3 12 6 16" fill="none" stroke="var(--bg)" stroke-width="1.6" stroke-linecap="round"/></g></svg>';
    },
    snow: function (size) {
      return '<svg width="' + size + '" height="' + size + '" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2v20M3.5 7l17 10M20.5 7l-17 10M9 4l3 2 3-2M9 20l3-2 3 2" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>';
    },
    cup: '<svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9h12v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM16 11h2a2 2 0 0 1 0 4h-2M8 3c0 2 2 2 2 4M12 3c0 2 2 2 2 4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
    star: '<svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>',
    filter: '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16l-6 7v5l-4 2v-7z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>',
    omni: '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M12 3.5v17" fill="none" stroke="currentColor" stroke-width="1.8"/></svg>',
    espresso: '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 8h11v5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5zM16 10h2a2 2 0 0 1 0 4h-2M8 3v2M11 3v2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
    info: '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 11v6M12 7.5v.5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>',
    today: '<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="2.5" fill="currentColor"/></svg>',
    pin: '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7-6.5-7-12a7 7 0 0 1 14 0c0 5.5-7 12-7 12z" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="9" r="2.5" fill="currentColor"/></svg>',
    drop: '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3s6 7 6 11a6 6 0 0 1-12 0c0-4 6-11 6-11z" fill="none" stroke="currentColor" stroke-width="2"/></svg>',
    roasted: '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 18l6-9 4 5 3-4 5 8z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>',
    details: '<svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="3" width="13" height="18" rx="2.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M8 8h5M8 12h5M8 16h3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><path d="M17 12h4m-2-2l2 2-2 2" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    calendar: '<svg width="48" height="48" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="3" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M3 10h18M8 3v4M16 3v4M7 14h4M7 17h7" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>'
  };

  // Days are counted from the core's today, never the tablet's clock: the bars and the words agree.
  function dateAt(off) { var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(data.today); return new Date(+m[1], +m[2] - 1, +m[3] + off); }
  function shortDate(off) { return dateAt(off).toLocaleDateString(LANG, { day: "numeric", month: "short" }); }
  function methods(r) { return Object.keys(r.windows); } // filter first, espresso under it
  function last(r) { var m = methods(r); return r.windows[m[m.length - 1]]; } // the window that closes last (espresso for omni)
  function key(r) { return r.origin + "/" + r.name; }
  function current() { return data && data.roasts.filter(function (r) { return key(r) === picked; })[0]; }
  function range() { // the days drawn, from before the oldest roast to after the last window closes
    var start = -BEFORE, end = AFTER;
    data.roasts.forEach(function (r) { start = Math.min(start, -r.day - BEFORE); end = Math.max(end, -r.day + last(r).tail + AFTER); });
    return [start, end];
  }

  var DESTINATION = { filter: tr("Filter"), espresso: tr("Espresso"), omni: tr("Omni") };
  var TINT = { filter: "var(--blue)", espresso: "var(--accent)" }; // each way of brewing keeps its colour, bar and legend
  function tint(hex, a) { // the roast's colour, faded into its card
    var m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex || "#6C7086") || [0, "6c", "70", "86"];
    return "rgba(" + parseInt(m[1], 16) + "," + parseInt(m[2], 16) + "," + parseInt(m[3], 16) + "," + a + ")";
  }
  function toolbar() {
    var legend = [[trh("Resting"), "var(--bg);box-shadow:inset 0 0 0 1px var(--line)"], [trh("Ready"), "var(--green)"], [trh("Drink soon"), "rgba(249,226,175,.55)"]].map(function (l) {
      return '<span><i style="background:' + l[1] + '"></i>' + l[0] + "</span>";
    }).join("") + '<span class="pl-frz">' + ICON.snow(14) + trh("Freeze by") + "</span><i class=\"pl-sep\"></i>" +
      ["filter", "espresso", "omni"].map(function (d) { return '<span class="pl-dest"><b style="color:' + (TINT[d] || "var(--sub)") + '">' + ICON[d] + "</b>" + esc(DESTINATION[d]) + "</span>"; }).join("");
    return '<div class="pl-bar"><span class="pl-legend">' + legend + "</span>" +
      '<button class="pl-info" id="pl-info" aria-label="' + trh("About these windows") + '">' + ICON.info + "</button><span style=\"flex:1\"></span>" +
      '<button class="pl-today" id="pl-today">' + ICON.today + trh("Today") + "</button></div>";
  }

  function bars(from) {
    // Each roast is a card in its colour: its name, then one line per way it is brewed, the filter or cup ahead of it
    return data.roasts.map(function (r) {
      var top = HEAD + r.lane * PITCH; // the core puts the newest roasts on the first lines
      var past = methods(r).every(function (m) { return r.windows[m].status === "stale"; });
      var lines = methods(r).map(function (m) { // each line as long as its own window
        var v = r.windows[m];
        return '<span class="pl-l"><span class="pl-li" style="color:' + TINT[m] + '">' + ICON[m] + "</span>" +
          '<span class="pl-b" style="width:' + v.tail * DW + 'px"><i class="w" style="left:' + v.ready * DW + "px;width:" + (v.end - v.ready) * DW + 'px"></i>' +
          '<i class="f" style="left:' + v.end * DW + "px;width:" + (v.tail - v.end) * DW + 'px"></i><i class="p" style="left:' + v.peak * DW + 'px"></i>' +
          '<b class="pl-x" style="left:' + v.end * DW + 'px">' + ICON.snow(10) + "</b></span></span>"; // its own freeze day
      }).join("");
      var colour = r.swatch || "#6C7086";
      return '<button class="pl-r' + (past ? " past" : "") + (key(r) === picked ? " on" : "") + '" data-k="' + esc(key(r)) +
        '" style="top:' + top + "px;left:" + ((-r.day - from) * DW - GUTTER) + "px;border-left-color:" + colour +
        ";background:linear-gradient(90deg," + tint(colour, 0.38) + "," + tint(colour, 0.1) + " 55%,rgba(49,50,68,.55))" + '">' +
        '<span class="pl-n">' + ICON.bean(13, r.swatch) + esc(r.coffee) + "</span>" +
        '<span class="pl-ls' + (methods(r).length > 1 ? " two" : "") + '">' + lines + "</span>" +
        "</button>";
    }).join("");
  }

  function render() {
    if (!shown || !data) return;
    var view = $("planview");
    if (!data.roasts.length) {
      view.innerHTML = '<div class="empty"><span class="pl-big">' + ICON.calendar + "</span><b>" + trh("No roasts to plan yet") + "</b>" +
        "<p>" + trh("Each roast shows up here with the day it is ready to brew, its best days, and when to freeze what you won't drink in time.") + "</p>" +
        '<button class="pl-go" id="pl-go">' + trh("Go to Roast") + "</button></div>";
      $("pl-go").onclick = function () { go("roast.html"); };
      return;
    }
    var old = $("pl-scroll"), keepX = old ? old.scrollLeft : null, keepY = old ? old.scrollTop : 0;
    var span = range(), from = span[0], lanes = Math.max(1, data.lanes);
    var weeks = "";
    for (var d = from; d <= span[1]; d++) {
      if (dateAt(d).getDay() !== 1) continue; // a line each Monday
      weeks += '<i class="pl-wk" style="left:' + (d - from) * DW + 'px"></i><span class="pl-wl" style="left:' + (d - from) * DW + 'px">' +
        esc(dateAt(d).toLocaleDateString(LANG, { weekday: "short", day: "numeric", month: "short" })) + "</span>";
    }
    var width = (span[1] - from) * DW, height = HEAD + lanes * PITCH + 230; // room under the last line for the sheet
    view.innerHTML = toolbar() + '<div class="pl-frame"><div class="pl-scroll" id="pl-scroll"><div class="pl-canvas" style="width:' + width + "px;height:" + height + 'px">' +
      weeks + '<i class="pl-now" style="left:' + -from * DW + 'px"></i><span class="pl-np" style="left:' + -from * DW + 'px">' + trh("Today") + "</span>" + bars(from) +
      '</div></div><div class="pl-sheet" id="pl-sheet"></div></div>';
    var scroll = $("pl-scroll");
    scroll.scrollTop = keepY;
    scroll.scrollLeft = keepX != null ? keepX : todayLeft(from, scroll);
    $("pl-today").onclick = function () { scroll.scrollTo({ left: todayLeft(from, scroll), behavior: "smooth" }); };
    $("pl-info").onclick = info;
    view.querySelectorAll(".pl-r").forEach(function (b) { b.onclick = function (e) { e.stopPropagation(); open(b.dataset.k); }; });
    scroll.onclick = close; // touching elsewhere closes the sheet: no X
    sheet(false);
  }
  function todayLeft(from, scroll) { return Math.max(0, -from * DW - scroll.clientWidth * 0.7); } // today at seven tenths: the days to come in view

  function open(k) {
    picked = k;
    document.querySelectorAll("#planview .pl-r").forEach(function (b) { b.classList.toggle("on", b.dataset.k === k); });
    sheet(true);
  }
  function close() {
    if (!picked) return;
    picked = null;
    document.querySelectorAll("#planview .pl-r.on").forEach(function (b) { b.classList.remove("on"); });
    var s = $("pl-sheet");
    if (s) s.classList.remove("up");
  }

  // The rings: the whole life of the roast, resting then ready then drink soon, today a dot on each.
  // One ring for filter or espresso; omni has two, filter outside and espresso inside.
  function rings(r) {
    var one = methods(r).length === 1;
    return '<svg width="176" height="176" viewBox="0 0 176 176" aria-hidden="true">' + methods(r).map(function (m, k) {
      var w = r.windows[m], R = one ? 74 : k === 0 ? 78 : 60, width = one ? 16 : 12, C = 2 * Math.PI * R, span = Math.max(w.tail, r.day + 1);
      function arc(d) { return d / span * C; }
      function seg(colour, opacity, start, length) {
        return '<circle cx="88" cy="88" r="' + R + '" fill="none" stroke="' + colour + '" stroke-opacity="' + opacity + '" stroke-width="' + width + '" stroke-dasharray="' +
          arc(length).toFixed(1) + " " + C.toFixed(1) + '" stroke-dashoffset="' + (-arc(start)).toFixed(1) + '" transform="rotate(-90 88 88)"/>';
      }
      var a = r.day / span * 2 * Math.PI - Math.PI / 2;
      return '<circle cx="88" cy="88" r="' + R + '" fill="none" stroke="var(--line)" stroke-width="' + width + '"/>' +
        seg("var(--green)", 1, w.ready, w.end - w.ready) + seg("var(--yellow)", 0.55, w.end, w.tail - w.end) +
        '<circle cx="' + (88 + R * Math.cos(a)).toFixed(1) + '" cy="' + (88 + R * Math.sin(a)).toFixed(1) + '" r="' + (one ? 12 : 9) + '" fill="var(--text)" stroke="var(--overlay)" stroke-width="3"/>';
    }).join("") + "</svg>";
  }

  function first(r, w) { // the tile that answers "can I brew it now?"
    var left = w.end - r.day;
    if (w.status === "fresh") return [shortDate(-r.day + w.ready), trh("Ready on")];
    if (w.status === "optimal") return left === 0 ? [tr("Today"), trh("Last good day")] : [left === 1 ? tr("1 day") : trt("{0} days", left), trh("Left to enjoy it")];
    if (w.status === "near_peak") return [tr("Now"), trh("Drink it soon")];
    return [tr("Flat"), trh("Past its best")];
  }
  function freezeWords(r, w) {
    if (w.freeze === "before") return trt("Won't finish it by {0}? Freeze it", shortDate(-r.day + w.end));
    if (w.freeze === "now") return tr("Freeze what's left now");
    if (w.freeze === "next_time") return tr("Next time, freeze it sooner");
    return "";
  }

  function sheet(slide) {
    var s = $("pl-sheet"), r = current();
    if (!s) return;
    if (!r) { picked = null; s.classList.remove("up"); return; }
    var w = last(r), single = methods(r).length === 1, st = STATE[w.status], frz = freezeWords(r, w);
    var freeze = [ICON.snow(20), "", shortDate(-r.day + w.end), trh("Freeze by"), "var(--teal)"];
    // [icon, tag, value, caption, colour]: one destination tells its state, its best day and when to freeze;
    // omni tells the state of each way it is brewed, then when to freeze
    var rows = single ? [[ICON.cup, st[0]].concat(first(r, w), [st[1]]), [ICON.star, "", shortDate(-r.day + w.peak), trh("Best day"), "var(--yellow)"], freeze]
      : methods(r).map(function (m) {
        var v = r.windows[m], sv = STATE[v.status];
        return [ICON[m], DESTINATION[m]].concat(first(r, v), [sv[1]]);
      }).concat([freeze]);
    var tiles = rows.map(function (t) {
      return '<span class="pl-t"><span class="pl-th"><span class="pl-ti" style="color:' + t[4] + '">' + t[0] + "</span>" +
        (t[1] ? '<em style="color:' + t[4] + '">' + esc(t[1]) + "</em>" : "") + '</span><b class="num">' + esc(t[2]) + "</b><small>" + t[3] + "</small></span>";
    }).join("");
    var chips = '<span class="pl-dc">' + (r.destination ? ICON[r.destination] + (r.destination === "omni" ? trh("Omni · filter and espresso") : esc(DESTINATION[r.destination])) : trh("Destination not set")) + "</span>" +
      [[ICON.pin, r.country], [ICON.roasted, trt("Roasted {0}", shortDate(-r.day))]].filter(function (c) { return c[1]; })
        .map(function (c) { return "<span>" + c[0] + esc(c[1]) + "</span>"; }).join("");
    s.innerHTML = '<span class="pl-grip"></span><div class="pl-sb">' +
      '<div class="pl-id"><div class="pl-who"><span class="pl-bean">' + ICON.bean(40, r.swatch) + '</span><span><b>' + esc(r.coffee) + "</b><small>" +
      (r.colour ? esc(r.level) + " · Agtron " + Math.round(r.colour) : trh("Colour not measured yet")) + '</small></span></div><div class="pl-chips">' + chips + "</div>" +
      (r.destination_from === "coffee" ? '<span class="pl-from">' + trh("Destination taken from the coffee: this roast did not record one.") + "</span>" : "") + "</div>" +
      '<div class="pl-ring' + (single ? "" : " two") + '">' + rings(r) + '<span><small>' + trh("DAY") + '</small><b class="num">' + r.day + "</b>" +
      (single ? '<em style="color:' + st[1] + '">' + esc(st[0]) + "</em>" : "") + "</span></div>" +
      '<div class="pl-mid"><div class="pl-tiles">' + tiles + "</div>" + (frz ? '<span class="pl-fz">' + ICON.snow(16) + esc(frz) + "</span>" : "") + "</div>" +
      '<div class="pl-acts"><button class="pl-brew" disabled>' + ICON.cup + trh("Brew") + "</button>" +
      '<button class="pl-det" id="pl-det">' + ICON.details + trh("Details") + "</button></div></div>";
    s.onclick = function (e) { e.stopPropagation(); };
    $("pl-det").onclick = function () { onDetails(r.origin, r.name); };
    swipeDown(s);
    if (slide) { s.classList.remove("up"); void s.offsetHeight; } // a new roast slides in from the bottom
    s.classList.add("up");
  }

  // A finger pulling the sheet down sends it away; a short pull lets it settle back.
  function swipeDown(s) {
    var y0 = null, dy = 0;
    s.onpointerdown = function (e) { if (e.target.closest("button")) return; y0 = e.clientY; dy = 0; s.style.transition = "none"; s.setPointerCapture(e.pointerId); };
    s.onpointermove = function (e) { if (y0 === null) return; dy = Math.max(0, e.clientY - y0); s.style.transform = "translateY(" + dy + "px)"; };
    s.onpointerup = s.onpointercancel = function () {
      if (y0 === null) return;
      y0 = null; s.style.transition = ""; s.style.transform = "";
      if (dy > 70) close();
    };
  }

  function info() { // the windows' assumption, one tap away rather than always on screen
    var scrim = document.createElement("div");
    scrim.className = "ce-scrim";
    scrim.innerHTML = '<div class="tsheet pl-about"><h3>' + trh("About these windows") + "</h3><p>" + trh("Windows assume an opened bag at room temperature. Frozen coffee and unopened valve bags age far more slowly.") +
      "</p><p>" + trf("{0} marks the day to freeze, in sealed portions, what you won't drink in time.", ICON.snow(16)) + "</p></div>";
    scrim.onclick = function (e) { if (e.target === scrim) scrim.remove(); }; // touching elsewhere closes it: no X
    document.body.appendChild(scrim);
  }

  return {
    init: function (details) { onDetails = details; },
    show: function () { shown = true; send("get_planning"); },
    hide: function () { shown = false; picked = null; },
    reply: function (d) { if (!d) return; data = d; if (!heldWhilePressed(document.body, render)) render(); }
  };
})();
