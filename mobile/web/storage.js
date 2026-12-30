// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

// BeanCave › Storage (android/CAVE-SPEC.md §9): the desktop's Storage tab, the coffee to look after first at the top.
// The core reads each coffee (tilaucore.storage_advisor); the page only says it, and the gesture it calls for.
"use strict";
var StorageTab = (function () {
  var data = null, selected = null, kind = "aw", shown = false, timer = null, broker = null, roomOpen = false;
  var openCoffee = null, newCoffee = null; // the BeanCave page's: the record's editor, a new coffee
  var REFRESH_MS = 10000; // the room's humidity arrives by MQTT whenever its sensor publishes
  var ZONE = { mold_risk: [trh("Mould risk"), "var(--red)"], watch: [trh("Ages fast"), "var(--yellow)"], too_dry: [trh("Too dry"), "var(--peach)"],
    optimal: [trh("Optimal"), "var(--green)"], unknown: [trh("Not measured"), "var(--sub)"] };
  // The desktop's advice (beancave_storage_tab._verdict_html), told shorter
  var ACTION = { mold_risk: trh("Roast it first, or move it into a sealed bag in a room below 60 % humidity."),
    watch: trh("Woody, papery notes are likely within a few months. Roast it soon and keep it sealed and cool."),
    too_dry: trh("It can taste flat. Roast it soon and keep it sealed so it dries no further."), optimal: trh("Well kept. Nothing to do.") };
  // The desktop's conditionings, in its words (beancave_storage_tab.conditioning_label); sealed ones hold their aw
  var KEPT = [["vacuum", tr("Vacuum-sealed")], ["grainpro", tr("GrainPro (valve)")], ["ecotact", tr("Ecotact bag")], ["bocal", tr("Sealed jar")], ["toile", tr("Open cloth bag")]];
  var GAUGE = { lo: 0.30, hi: 0.75 }; // the zones' bounds come with the coffees (storage.zones): never a copy of them here
  function bands() { var z = data.zones; return [[z.dry, "var(--peach)"], [z.warn, "var(--green)"], [z.risk, "var(--yellow)"], [GAUGE.hi, "var(--red)"]]; }
  var ICON = {
    drop: '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3c3.5 4.2 6 7.4 6 10.6A6 6 0 0 1 6 13.6C6 10.4 8.5 7.2 12 3z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>',
    probe: '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 3h6M10 3v6.5L5.5 18a2 2 0 0 0 1.8 3h9.4a2 2 0 0 0 1.8-3L14 9.5V3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><path d="M7.5 15h9" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
    lock: '<svg width="26" height="26" viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2" fill="none" stroke="currentColor" stroke-width="2.2"/><path d="M8 11V8a4 4 0 0 1 8 0v3" fill="none" stroke="currentColor" stroke-width="2.2"/></svg>',
    small_lock: '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2" fill="none" stroke="currentColor" stroke-width="2.4"/><path d="M8 11V8a4 4 0 0 1 8 0v3" fill="none" stroke="currentColor" stroke-width="2.4"/></svg>',
    up: '<svg width="28" height="28" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    down: '<svg width="28" height="28" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M6 13l6 6 6-6" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    flat: '<svg width="28" height="28" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>',
    plus: '<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>',
    box: '<svg width="44" height="44" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8l8-4 8 4v8l-8 4-8-4z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><path d="M4 8l8 4 8-4M12 12v8" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>'
  };

  function day(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
    return m ? new Date(+m[1], +m[2] - 1, +m[3]).toLocaleDateString(LANG, { day: "numeric", month: "short" }) : "";
  }
  function stock(g) { return g >= 1000 ? (g / 1000).toFixed(1) + " kg" : Math.round(g) + " g"; } // a residue reads in grams, never "0.0 kg"
  function keptWord(key) { var k = KEPT.filter(function (x) { return x[0] === key; })[0]; return k ? k[1] : tr("Not set"); }
  function awText(aw) { return aw == null ? "—" : aw.toFixed(2); }
  function current() { return data && data.coffees.filter(function (c) { return c.uuid === selected; })[0]; }

  // Where its moisture is heading, and why, in the operator's words
  function trend(c) {
    var room = data.room;
    if (c.trend === "sealed") return ["lock", trh("Sealed"), tr("The room barely reaches it: its water activity holds."), "var(--teal)"];
    if (c.trend === "gaining") return ["up", trh("Gaining moisture"), trt("The room ({0} %) is damper than the bean.", Math.round(room.rh)), "var(--yellow)"];
    if (c.trend === "drying") return ["down", trh("Slowly drying"), trt("The room ({0} %) is drier than the bean.", Math.round(room.rh)), "var(--blue)"];
    if (c.trend === "stable") return ["flat", trh("Stable"), trt("The bean and the room ({0} %) are in balance.", Math.round(room.rh)), "var(--green)"];
    if (c.aw == null) return ["flat", trh("Not known yet"), tr("Measure its water activity to see where it is heading."), "var(--sub)"];
    if (!room.name) return ["flat", trh("Room not known"), tr("Pick the storage room's sensor at the top."), "var(--sub)"];
    return ["flat", trh("Waiting for the room"), trt("No reading from {0} yet.", room.name), "var(--sub)"];
  }

  function gauge(c) {
    var span = GAUGE.hi - GAUGE.lo, from = GAUGE.lo;
    var bar = bands().map(function (b) { var w = (b[0] - from) / span * 100; from = b[0]; return '<i style="width:' + w.toFixed(1) + "%;background:" + b[1] + '"></i>'; }).join("");
    var mark = c.aw == null ? "" : '<span class="st-mark" style="left:' + (Math.max(0, Math.min(1, (c.aw - GAUGE.lo) / span)) * 100).toFixed(1) + '%"></span>';
    var z = data.zones, f2 = function (v) { return v.toFixed(2); };
    var scale = [[z.dry, trh("Too dry")], [z.warn, f2(z.dry) + " · " + trh("Optimal")], [z.risk, f2(z.warn)], [GAUGE.hi, f2(z.risk) + " · " + trh("Mould")]], at = GAUGE.lo;
    return '<div class="st-gauge' + (c.aw == null ? " off" : "") + '"><div class="st-bar">' + bar + "</div>" + mark + "</div>" +
      '<div class="st-scale num">' + scale.map(function (s) { var w = (s[0] - at) / span * 100; at = s[0]; return '<span style="width:' + w.toFixed(1) + '%">' + s[1] + "</span>"; }).join("") + "</div>";
  }

  // The dated values of one kind, by date: the line, the thresholds of the aw dashed, value above its date.
  function history(c) {
    var kinds = Object.keys(c.history);
    if (!kinds.length) return "";
    var drawn = kinds.indexOf(kind) < 0 ? kinds[0] : kind; // the operator's choice stays for the next coffee
    var pts = c.history[drawn], aw = drawn === "aw";
    var when = pts.map(function (p) { var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(p[0]); return new Date(+m[1], +m[2] - 1, +m[3]).getTime(); });
    var vals = pts.map(function (p) { return p[1]; });
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
    if (aw) { lo = Math.min(lo - 0.02, data.zones.dry - 0.02); hi = Math.max(hi + 0.02, data.zones.risk + 0.02); } else { lo -= 0.5; hi += 0.5; }
    var t0 = when[0], t1 = when[when.length - 1] > t0 ? when[when.length - 1] : t0 + 1;
    var X = function (i) { return 2 + (when[i] - t0) / (t1 - t0) * 96; }, Y = function (v) { return 6 + (1 - (v - lo) / (hi - lo)) * 88; };
    var lines = aw ? [[data.zones.dry, "var(--peach)"], [data.zones.warn, "var(--yellow)"], [data.zones.risk, "var(--red)"]].map(function (l) { // the gauge's bounds
      return '<line x1="0" x2="100" y1="' + Y(l[0]).toFixed(1) + '" y2="' + Y(l[0]).toFixed(1) + '" stroke="' + l[1] + '" stroke-dasharray="3 4" vector-effect="non-scaling-stroke" opacity=".7"/>';
    }).join("") : "";
    var line = '<polyline points="' + pts.map(function (p, i) { return X(i).toFixed(1) + "," + Y(p[1]).toFixed(1); }).join(" ") +
      '" fill="none" stroke="var(--blue)" stroke-width="2.5" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>';
    var dots = pts.map(function (p, i) { return '<i class="st-dot" style="left:' + X(i).toFixed(1) + "%;top:" + Y(p[1]).toFixed(1) + '%"></i>'; }).join("");
    var shown = pts.length <= 5 ? pts.map(function (p, i) { return i; }) : [0, Math.round((pts.length - 1) / 4), Math.round((pts.length - 1) / 2), Math.round((pts.length - 1) * 3 / 4), pts.length - 1];
    var ticks = shown.map(function (i) {
      var x = X(i), side = x < 12 ? "l" : x > 88 ? "r" : "";
      return '<span class="st-tick ' + side + '" style="left:' + x.toFixed(1) + '%"><b class="num">' + (aw ? pts[i][1].toFixed(2) : pts[i][1].toFixed(1) + " %") + "</b><small>" + day(pts[i][0]) + "</small></span>";
    }).join("");
    // Both kinds always shown; one with fewer than two dated values has no line to draw: greyed (Tilau, 2026-11-29)
    var seg = '<div class="st-seg">' + [["aw", "aw"], ["moisture", trh("Moisture")]].map(function (k) {
      return '<button data-k="' + k[0] + '"' + (k[0] === drawn ? ' class="on"' : "") + (kinds.indexOf(k[0]) < 0 ? " disabled" : "") + ">" + k[1] + "</button>";
    }).join("") + "</div>";
    return '<div class="zone st-hist"><div class="zh">' + trh("OVER TIME") + seg + '</div><div class="st-chart" role="img" aria-label="' + (aw ? trh("Water activity over time") : trh("Moisture over time")) + '">' +
      '<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">' + lines + line + "</svg>" + dots + '</div><div class="st-ticks">' + ticks + "</div></div>";
  }

  function roomPill() {
    var r = data && data.room, b = $("st-room");
    if (!r) return;
    b.classList.remove("hidden");
    b.classList.toggle("set", !!r.name);
    var value = !r.name ? tr("Not set") : r.rh == null ? "…" : Math.round(r.rh) + " %" + (r.whole != null ? " · " + r.whole + " " + deg() : "");
    b.innerHTML = ICON.drop + "<span>" + trh("Room") + "</span><b class=\"num\">" + esc(value) + "</b><span class=\"zcue\">›</span>";
  }

  function render() {
    if (!shown || !data) return;
    roomPill();
    var view = $("storeview"), coffees = data.coffees;
    if (!coffees.length) {
      view.innerHTML = '<div class="empty st-empty"><span class="st-big">' + ICON.box + "</span><b>" + trh("No coffee in stock") + "</b><p>" + trh("Coffees with green beans left show here, the one to look after first at the top.") + "</p>" +
        (data.editable ? '<button class="add" id="st-new">+ ' + trh("New coffee") + "</button>" : "") + "</div>";
      if ($("st-new")) $("st-new").onclick = function () { newCoffee(); };
      if (roomOpen) roomSheet();
      return;
    }
    if (!current()) selected = coffees[0].uuid;
    var c = current(), z = ZONE[c.zone], t = trend(c);
    var rows = coffees.map(function (x) {
      var zx = ZONE[x.zone];
      return '<button class="it' + (x.uuid === selected ? " sel" : "") + '" data-u="' + esc(x.uuid) + '"><span class="ld" style="background:' + zx[1] + '"></span>' +
        '<span class="n"><b>' + esc(x.name) + "</b><small>" + esc(stock(x.stock_g) + " · " + keptWord(x.conditioning)) + "</small></span>" +
        '<span class="s num">' + awText(x.aw) + '<small style="color:' + zx[1] + '">' + zx[0] + "</small></span></button>";
    }).join("");
    var asks = data.room.warm || c.conditioning === "toile" || c.trend === "gaining"; // a line below asks for something
    var action = c.zone === "unknown" ? (data.editable ? trh("Tap to measure it with the AquaGauge, or type it.") : trh("Not measured yet."))
      : c.zone === "optimal" && asks ? trh("Water activity is in range.") : ACTION[c.zone];
    var awZone = '<div class="zone st-awz' + (c.zone === "mold_risk" ? " risk" : "") + '"' + (data.editable ? ' id="st-aw" role="button"' : "") + ">" +
      '<div class="zh">' + trh("WATER ACTIVITY") + (data.editable ? '<span class="st-measure">' + ICON.probe + trh("Measure") + "</span>" : "") + "</div>" +
      '<div class="st-aw"><b class="num">' + awText(c.aw) + '</b><span class="st-word" style="color:' + z[1] + '">' + z[0] + "</span>" +
      (c.aw_date ? '<span class="st-date">' + trf("measured {0}", esc(day(c.aw_date))) + "</span>" : "") + "</div>" + gauge(c) + '<div class="st-do">' + action + "</div>" +
      (c.zone !== "unknown" && data.room.warm ? '<div class="st-do st-more">' + trf("The room is warm ({0}): below {1} the coffee keeps longer, sealed or not.", data.room.whole + " " + deg(), data.room.limit + " " + deg()) + "</div>" : "") +
      (c.zone !== "unknown" && c.conditioning === "toile" ? '<div class="st-do st-more">' + trh("A cloth bag follows the room: beyond two months, a sealed bag keeps it better. A desiccant only helps inside a sealed bag.") + "</div>" : "") +
      "</div>";
    var kept = '<div class="zone"><div class="zh">' + trh("KEPT IN") + '</div><div class="st-chips">' + KEPT.map(function (k) {
      var sealed = k[0] !== "toile";
      return '<button class="st-chip' + (c.conditioning === k[0] ? " on" : "") + '" data-c="' + k[0] + '"' + (data.editable ? "" : " disabled") + ">" + (sealed ? ICON.small_lock : "") + esc(k[1]) + "</button>";
    }).join("") + "</div>" + (data.editable ? "" : '<span class="sb">' + trh("The computer keeps these coffees: change how this one is kept there.") + "</span>") + "</div>";
    var heading = '<div class="zone"><div class="zh">' + trh("HEADING") + '</div><div class="st-trend"><span class="st-ti" style="color:' + t[3] + '">' + ICON[t[0]] +
      '</span><span class="st-tt"><b>' + t[1] + "</b><span>" + esc(t[2]) + "</span></span></div></div>";
    view.innerHTML = '<div class="st-list">' + rows + '</div><div class="st-detail"><div class="st-title"><span>' + esc(c.name) + "</span><small>" +
      esc([c.country, c.process].filter(Boolean).join(" · ")) + '</small></div><div class="st-cols"><div class="st-col">' + awZone + kept +
      '</div><div class="st-col">' + heading + history(c) + "</div></div></div>";
    view.querySelectorAll(".st-list .it").forEach(function (b) { b.onclick = function () { selected = b.dataset.u; render(); }; });
    view.querySelectorAll(".st-chip").forEach(function (b) {
      // touching the chip already on clears it: back to Not set
      b.onclick = function () { send("save_storage", JSON.stringify({ uuid: c.uuid, conditioning: b.dataset.c === c.conditioning ? "" : b.dataset.c })); };
    });
    view.querySelectorAll(".st-seg button").forEach(function (b) { b.onclick = function () { kind = b.dataset.k; render(); }; });
    if ($("st-aw")) $("st-aw").onclick = function () { openCoffee(c.uuid); };
    if (roomOpen) roomSheet();
  }

  // The storage room: one of the humidity sensors declared in Settings › Network, or none.
  function roomSheet() {
    var r = data.room, old = $("st-sheet");
    var rows = r.sensors.map(function (s, i) {
      return '<button class="st-sensor' + (s.on ? " on" : "") + '" data-i="' + i + '"><span class="st-radio"></span><span class="st-sn"><b>' + esc(s.name) + "</b><small>" + esc(s.topic) + "</small></span>" +
        '<b class="num">' + (s.rh == null ? "…" : Math.round(s.rh) + " %") + "</b></button>";
    }).join("");
    // A sensor declared for the storage is the room unless another is picked: None is offered without one only.
    if (!r.sensors.some(function (s) { return s.storage; })) rows += '<button class="st-sensor' + (r.name ? "" : " on") + '" data-i="-1"><span class="st-radio"></span><span class="st-sn"><b>' + trh("None") + "</b><small>" + trh("No trend without the room") + "</small></span></button>";
    var inner = '<div class="tsheet st-rs"><div class="st-rh"><h3>' + trh("Storage room") + '</h3><button class="gl" id="st-add" aria-label="' + trh("Add a sensor in Settings › Network") + '">' + ICON.plus + "</button></div>" +
      (r.sensors.length ? "" : '<p class="sb">' + trh("No humidity sensor yet: add one in Settings › Network, feeding the storage humidity.") + "</p>") + rows +
      (r.emc != null ? '<p class="sb">' + trf("An open bag kept here settles near {0} % moisture.", r.emc.toFixed(1)) + "</p>" : "") + "</div>";
    var s = old || document.createElement("div");
    s.id = "st-sheet"; s.className = "ce-scrim";
    s.innerHTML = inner;
    s.onclick = function (e) { if (e.target === s) closeRoom(); }; // touching elsewhere closes it: no X
    if (!old) document.body.appendChild(s);
    s.querySelectorAll(".st-sensor").forEach(function (b) {
      b.onclick = function () {
        var picked = r.sensors[+b.dataset.i];
        send("save_storage", JSON.stringify({ sensor: picked ? { topic: picked.topic, field: picked.field } : null }));
      };
    });
    $("st-add").onclick = function () { go("settings.html#network"); };
  }
  function closeRoom() { roomOpen = false; var s = $("st-sheet"); if (s) s.remove(); }

  function connect() { // the broker's sensors, as the roast screen asks for them
    if (!broker || !broker.sensors.length) return;
    var topics = [];
    broker.sensors.forEach(function (x) { if (topics.indexOf(x.topic) < 0) topics.push(x.topic); });
    send("mqtt_connect", JSON.stringify({ host: broker.host, port: broker.port, user: broker.user, password: broker.password, tls: broker.tls, topics: topics }));
  }

  return {
    init: function (open, create) {
      openCoffee = open; newCoffee = create;
      $("st-room").onclick = function () { if (data) { roomOpen = true; roomSheet(); } };
    },
    setBroker: function (mqtt) { var first = !broker; broker = mqtt || null; if (first && shown) connect(); },
    show: function () {
      shown = true;
      send("get_storage"); connect();
      if (!timer) timer = setInterval(function () { if (shown) send("get_storage_room"); }, REFRESH_MS);
    },
    hide: function () { shown = false; closeRoom(); $("st-room").classList.add("hidden"); if (timer) { clearInterval(timer); timer = null; } },
    refresh: function () { if (shown) send("get_storage"); },
    reply: function (method, d) {
      if (!d) { if (method === "save_storage") toast(tr("This could not be saved")); return; }
      if (method === "get_storage_room") { if (!data) return; data.room = d.room; } // coffees read the room's humidity: their trend waits for the next full reply
      else data = d;
      if (!heldWhilePressed(document.body, render)) render(); // the room sheet too: a finger on it keeps its row
    }
  };
})();
