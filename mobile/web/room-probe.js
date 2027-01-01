// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

// The room probe: a TilauAmbient, linked to, or a Govee room sensor, only listened to. One is chosen in a
// list of what is heard nearby, where a Govee shows the room it reads: that tells the roasting room's from
// the living room's. Shared by the first setup, Settings, Roast Setup and the roast screen.
"use strict";
var RoomProbe = (function () {
  var PROBE = "M14 14.8V5a2 2 0 00-4 0v9.8a4 4 0 104 0zM12 9v8", CRACK = "M4 12h3l2-6 3 12 3-9 2 3h3", DOOR = "M5 21V4h11v17M3 21h18M13 12v1";
  var overlay = null, kept = null, choose = null;
  function icon(size, colour, d) {
    return '<svg width="' + size + '" height="' + size + '" viewBox="0 0 24 24" aria-hidden="true"><path d="' + (d || PROBE) + '" fill="none" stroke="' + (colour || "currentColor") +
      '" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  }
  function is(h) { return h.kind === "device" && h.key === "ambient"; }
  function model(p) { return p.model || "TilauAmbient"; }
  function end(p) { return p.model ? p.end || (p.name.split("_").pop()) : p.name; }
  function bars(rssi) {
    var n = rssi > -60 ? 3 : rssi > -75 ? 2 : 1;
    return '<span class="rp-bars">' + [9, 15, 21].map(function (h, i) { return '<i style="height:' + h + "px" + (i < n ? ";background:var(--green)" : "") + '"></i>'; }).join("") + "</span>";
  }
  function card(p) {
    var facts = !p.model ? '<span class="rp-can">' + icon(24, "", CRACK) + trh("Cracks") + '</span><span class="rp-can">' + icon(24, "", DOOR) + trh("Door") + "</span>"
      : p.room ? '<span class="rp-t num">' + shownT(p.room.temperature_c).toFixed(1) + " " + deg() + '</span><span class="rp-h num">' + Math.round(p.room.humidity_pct) + " %</span>" : '<span class="rp-t">—</span>';
    return '<button class="rp-one' + (kept && kept.address === p.address ? " sel" : "") + '" data-a="' + esc(p.address) + '">' + icon(28) + '<span class="rp-n"><b>' + esc(model(p)) + "</b><small>" + esc(end(p)) + "</small></span>" + facts + bars(p.rssi) + "</button>";
  }
  // Android 12 (31) and later hide a Govee, which also broadcasts as a beacon, from an app that asks for no location
  function deaf() {
    try { return JSON.parse(TilauBridge.about()).sdk >= 31; } catch (e) { return false; }
  }
  function draw(heard) {
    var list = overlay.querySelector(".rp-list");
    if (heldWhilePressed(list, function () { if (overlay) draw(heard); })) return;
    // in a fixed order: a row never moves under the finger as the signal changes
    var found = heard.filter(is).sort(function (a, b) { return (model(a) === model(b) ? end(a) < end(b) : !a.model || (b.model && model(a) < model(b))) ? -1 : 1; });
    list.innerHTML = found.map(card).join("") || '<div class="rp-none">' + icon(40, "var(--muted)") + trh("No room probe heard nearby") + "</div>";
    overlay.querySelector(".rp-note").hidden = !deaf() || found.some(function (p) { return p.model; });
    list.querySelectorAll(".rp-one").forEach(function (b) {
      b.onclick = function () {
        var p = found.filter(function (h) { return h.address === b.dataset.a; })[0], device = { name: p.name || "", address: p.address, enabled: true }, done = choose;
        if (p.model) device.model = p.model;
        close();
        done(device);
      };
    });
  }
  function close() { if (overlay) overlay.remove(); overlay = null; }
  return {
    is: is, icon: icon,
    connect: function (p) {
      if (p.model) send("room_listen", JSON.stringify({ address: p.address, name: p.name })); else send("ambient_connect", p.address);
    },
    status: function (heard, p) {
      var near = heard.filter(is);
      if (p) return near.some(function (h) { return h.address === p.address; }) ? tr("Saved · heard now") : tr("Saved · not heard right now");
      return near.length ? tr("Found nearby") : tr("Not found");
    },
    // the chosen probe, tapped to choose another
    zone: function (p) {
      return '<button class="rp-zone" id="probezone"><span>' + (p ? esc(model(p)) + " <small>" + esc(end(p)) + "</small>" : trh("Choose")) + "</span><i>›</i></button>";
    },
    open: function (heard, current, onChoose) {
      close();
      kept = current; choose = onChoose;
      overlay = document.createElement("div");
      overlay.className = "rr-scrim";
      overlay.innerHTML = '<div class="rp-card" role="dialog"><h3>' + trh("Room probe") + '</h3><div class="rp-list"></div><div class="rp-note" hidden>' + trh("TilauScope cannot hear a Govee sensor on this Android version. It can on an iPad, an iPhone, or Android 11 and earlier.") + "</div></div>";
      overlay.onclick = function (e) { if (e.target === overlay) close(); };
      document.body.appendChild(overlay);
      draw(heard);
    },
    refresh: function (heard) { if (overlay) draw(heard); }
  };
})();
