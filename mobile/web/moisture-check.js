// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

// The moisture & density meter check from Settings: the tablet connects and listens. A measurement is
// started on the meter; its moisture, density and bean temperature appear once it sends them, and the
// check is then done. Nothing is sent to the meter and nothing is saved.
// Needs common.js, check styles (common.css), an esc() helper and the page's setup (get_setup reply).
"use strict";
var MoistureCheck = (function () {
  var box = null, address = "", key = "", name = "", link = {}, wasConnected = false;
  // No measurement this long after the first connection: the key may be wrong, a frame it cannot read is ignored.
  var SILENT_MS = 90000, timer = null, silent = false;
  var TICK = '<svg width="22" height="22" viewBox="0 0 20 20" aria-hidden="true" style="flex:none"><circle cx="10" cy="10" r="10" fill="#A6E3A1"/><path d="M5.5 10.5l3 3 6-6.5" fill="none" stroke="#1E1E2E" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  var ALERT = '<svg width="24" height="24" viewBox="0 0 20 20" aria-hidden="true" style="flex:none"><circle cx="10" cy="10" r="9" fill="none" stroke="#F38BA8" stroke-width="1.8"/><path d="M10 5.5v5.5" stroke="#F38BA8" stroke-width="2" stroke-linecap="round"/><circle cx="10" cy="14.2" r="1.2" fill="#F38BA8"/></svg>';
  var WARN = ALERT.replace(/#F38BA8/g, "#F9E2AF");
  var PROBLEMS = {
    lost: [tr("The meter could not be reached"), tr("Switch it on, keep it close by, then try again.")],
    bluetooth_off: [tr("Bluetooth is off"), tr("Turn it on, then try again.")],
    denied: [tr("TilauScope needs permission to connect"), tr("Allow it to connect to Bluetooth devices, then try again.")]
  };

  function measured() { return link.reading_id > 0 && (link.moisture != null || link.density != null || link.temp_c != null); }

  function pill() {
    if (measured()) return '<div class="ck-pill ok">' + TICK + "<span><b>" + trh("Check done") + "</b><small>" + trh("A full measurement came in.") + "</small></span></div>";
    if (link.state === "connected") return '<div class="ck-pill ok">' + TICK + "<span><b>" + trh("Connected") + "</b><small>" + trh("TilauScope listens to the meter.") + "</small></span></div>";
    if (link.state === "connecting") return '<div class="ck-pill"><span class="ck-dot pulse"></span><span><b>" + trh("Connecting…") + "</b></span></div>';
    return "";
  }

  function noReading() {
    return '<div class="ck-card warn"><div style="display:flex;align-items:center;gap:12px">' + WARN + "<b>" + trh("No reading") + '</b></div><div class="lede">' +
      trh("Check the key, and that the meter is on and nearby.") + '</div><button class="ck-btn primary" id="mk-key" style="align-self:flex-start">' + trh("Check the key") + "</button></div>";
  }

  function waiting() {
    return (silent ? noReading() : "") + '<div class="ck-card on"><b>' + trh("Measure a sample") + '</b><ol class="wc-steps"><li>' + trh("Fill the meter's cup with green beans.") + '</li>' +
      "<li>" + trh("Start a measurement on the meter.") + "</li><li>" + trh("The result appears here when the meter sends it.") + "</li></ol>" +
      '<div class="wc-wait"><span class="ck-dot pulse" style="background:var(--blue)"></span>' + trh("Waiting for the meter…") + '</div></div>' + (silent ? "" :
      '<div class="ck-card wait"><b style="color:var(--muted)">' + trh("Reading") + '</b><small>' + trh("No measurement yet.") + '</small></div>');
  }

  function cell(v, digits, unit) {
    return "<div><b>" + (v != null ? Number(v).toFixed(digits) : "––") + "</b><small>" + esc(unit) + "</small></div>";
  }

  function reading() {
    return '<div class="ck-card"><b>' + trh("Green beans") + '</b><div class="ce-mm num">' + cell(link.moisture, 1, tr("% moisture")) +
      cell(link.density, 0, "g/l") + cell(link.temp_c != null ? shownT(link.temp_c) : null, 1, trt("{0} bean", deg())) + "</div></div>" +
      '<div class="wc-note">' + trh("Not saved yet: the green coffee cave will keep it on the bean.") + '</div>';
  }

  function problem() {
    var p = link.state === "lost" && wasConnected ? [tr("The meter stopped answering"),
      tr("Switch the meter on and keep it close by: TilauScope reconnects by itself.")] : PROBLEMS[link.state];
    if (!p) return "";
    return '<div class="ck-card bad"><div style="display:flex;align-items:center;gap:12px">' + ALERT + "<b>" + esc(p[0]) + "</b></div><small>" + esc(p[1]) +
      '</small><button class="ck-btn primary" id="mk-retry" style="align-self:flex-start">' + trh("Try again") + '</button></div>';
  }

  function draw() {
    if (!box) return;
    var right = problem() || (link.state === "connected" ? (measured() ? reading() : waiting()) : "");
    box.innerHTML = '<div class="ck"><div class="ck-left"><h1>' + trh("Check the moisture & density meter") + '</h1><div class="lede">' +
      trf("TilauScope connects to {0} and shows each measurement it sends.", esc(name)) + "</div>" + pill() + (measured() ? '<div class="ck-card"><small>' + trh("Measure again on the meter to replace the reading.") + '</small></div>' : "") +
      '</div><div class="ck-right">' + right + "</div></div>";
    var retry = document.getElementById("mk-retry");
    if (retry) retry.onclick = connect;
    var key = document.getElementById("mk-key");
    if (key) key.onclick = function () { document.getElementById("ckback").click(); }; // Devices, where the key is
  }

  function forget() { clearTimeout(timer); timer = null; silent = false; }

  function connect() { forget(); link = { state: "connecting" }; wasConnected = false; send("moisture_connect", JSON.stringify({ address: address, key: key })); draw(); }

  window.onMoisture = function (d) {
    if (!box) return;
    // timed once: a meter that keeps reconnecting does not push the message back
    if (d.state === "connected" && !wasConnected) {
      wasConnected = true;
      timer = setTimeout(function () { silent = true; draw(); }, SILENT_MS);
    }
    link = d;
    if (measured()) forget();
    draw();
  };

  return {
    open: function (container, device) { box = container; address = device.address; key = device.key || ""; name = device.name || tr("the meter"); connect(); },
    close: function () { forget(); if (box) send("moisture_disconnect"); box = null; }
  };
})();
