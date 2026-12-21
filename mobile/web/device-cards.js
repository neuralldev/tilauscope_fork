// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

// Device cards beside a field the device fills, as the desktop's floating readings:
// the scale (a weight, or a density over a known volume). Shared by the coffee
// editor and Roast Setup.
"use strict";
var DeviceCards = (function () {
  var VOLUMES = [50, 100, 200, 250, 500];
  // The moisture & density meter's link decodes no result yet (MoistureLink): until it does, Measure keeps
  // the scale's density beside the meter. true once the result frame is decoded.
  var MOISTURE_READS = false;
  function card(cls, eyebrow, status, body) {
    return '<div class="ce-dev' + (cls ? " " + cls : "") + '"><div class="ce-eb">' + eyebrow + (status ? '<span class="st">' + status + "</span>" : "") + "</div>" + body + "</div>";
  }
  function dot(c) { return '<span class="ce-dot" style="background:' + c + '"></span>'; }
  function ready(sc) { return !!sc && sc.ready && sc.weight_g != null; }
  return {
    card: card, dot: dot, ready: ready,
    // o: {configured, use, hint, missing, typing}; onUse(grams) once the weight is stable
    scale: function (el, sc, o, onUse) {
      if (heldWhilePressed(el, function () { DeviceCards.scale(el, sc, o, onUse); })) return;
      var SCALE = "⚖ " + trh("SCALE");
      if (!o.configured) el.innerHTML = card("wait", SCALE, "", '<div class="ce-hint">' + o.missing + "</div>");
      else if (!ready(sc)) el.innerHTML = card("wait", SCALE, dot("var(--muted)") + trh("Connecting…"), '<div class="ce-read dim">–– <small>g</small></div><div class="ce-hint">' + trh("Switch the scale on.") + " " + o.typing + "</div>");
      else el.innerHTML = card("", SCALE, dot(sc.stable ? "var(--green)" : "var(--yellow)") + (sc.stable ? trh("stable") : trh("settling")),
        '<div class="ce-read num">' + Math.round(sc.weight_g) + ' <small>g</small></div><button class="ce-use"' + (sc.stable ? "" : " disabled") + ">" + o.use + "</button>" +
        (o.hint ? '<div class="ce-hint">' + o.hint + "</div>" : ""));
      var b = el.querySelector(".ce-use"); if (b) b.onclick = function () { onUse(Math.round(sc.weight_g)); };
    },
    // the net weight in a container of `volume` ml, as the desktop's density window
    density: function (el, sc, configured, volume, onVolume, onUse) {
      if (heldWhilePressed(el, function () { DeviceCards.density(el, sc, configured, volume, onVolume, onUse); })) return;
      var net = ready(sc) ? sc.weight_g : null, dens = net > 0 ? Math.round(net * 1000 / volume) : null;
      var DENSITY = "⚖ " + trh("DENSITY");
      el.innerHTML = !configured ? card("wait", DENSITY, "", '<div class="ce-hint">' + trh("No scale in Settings › Devices: pair it there to measure density.") + "</div>") :
        card("", DENSITY, ready(sc) ? dot("var(--green)") + trf("net {0} g", Math.round(net)) : dot("var(--muted)") + trh("Connecting…"),
          '<div class="ce-read num' + (dens ? "" : " dim") + '">' + (dens || "–––") + ' <small>g/l</small></div><div class="ce-vols">' + VOLUMES.map(function (v) {
            return '<button data-vol="' + v + '"' + (v === volume ? ' class="on"' : "") + ">" + v + " ml</button>";
          }).join("") + '</div><div class="ce-row"><span class="ce-hint">' + trh("Tare the empty container, then fill it to the line.") + '</span><button class="ce-tare">' + trh("TARE") + "</button></div>" +
          '<button class="ce-use"' + (dens ? "" : " disabled") + ">" + trh("Use as density") + "</button>");
      el.querySelectorAll("[data-vol]").forEach(function (b) { b.onclick = function () { onVolume(+b.dataset.vol); }; });
      var t = el.querySelector(".ce-tare"); if (t) t.onclick = function () { send("scale_tare"); };
      var u = el.querySelector(".ce-use"); if (u && dens) u.onclick = function () { onUse(dens); };
    },
    // The moisture & density meter's last reading (onMoisture's state). The measurement starts on the meter;
    // onUse({moisture, density, temp_c}) hands the values over. temp_c stays °C: each page converts what it shows.
    // Measure shows the scale's density card: no meter, or a meter that cannot read yet and a scale to do it.
    scaleDensity: function (devices) { return !devices.moisture || (!MOISTURE_READS && !!devices.scale); },
    moisture: function (el, m, onUse) {
      if (heldWhilePressed(el, function () { DeviceCards.moisture(el, m, onUse); })) return;
      var up = !!m && m.state === "connected";
      var has = !!m && m.reading_id > 0 && (m.moisture != null || m.density != null || m.temp_c != null);
      var status = up ? dot("var(--green)") + (has ? trh("Result") : trh("connected"))
        : m && (m.state === "lost" || m.state === "bluetooth_off") ? dot("var(--yellow)") + trh("Meter disconnected")
        : dot("var(--muted)") + trh("Connecting…");
      function cell(v, digits, unit) {
        return "<div><b" + (has && up ? "" : ' class="dim"') + ">" + (has && v != null ? Number(v).toFixed(digits) : "––") + "</b><small>" + unit + "</small></div>";
      }
      var body = '<div class="ce-mm num">' + cell(has ? m.moisture : null, 1, trh("% moisture")) + cell(has ? m.density : null, 0, "g/l") +
        cell(has && m.temp_c != null ? shownT(m.temp_c) : null, 1, trf("{0} bean", deg())) + "</div>";
      body += has ? '<button class="ce-use">' + trh("Use these values") + "</button>"
        : '<div class="ce-hint">' + (up ? trh("Fill the cup and press the button on the meter.") : trh("Switch the meter on. You can type the values meanwhile.")) + "</div>";
      el.innerHTML = card("", trh("MOISTURE & DENSITY"), status, body);
      var u = el.querySelector(".ce-use");
      if (u) u.onclick = function () { onUse({ moisture: m.moisture, density: m.density, temp_c: m.temp_c }); };
    },
    // A meter reading into the page's fields, by the desktop's rule (moisture_window.apply_reading): a value outside
    // its field's bounds is not written, and said so; fields already holding another value are replaced only after
    // one confirmation for all of them, and nothing is written when it is refused.
    // fields: [{label, unit, digits, bounds: [lo, hi] | null, current, value, write(v)}]; say(text) tells the refusals.
    applyReading: function (fields, say, done) {
      var usable = [], refused = [];
      fields.forEach(function (f) {
        if (f.value == null) return;
        var v = Number(Number(f.value).toFixed(f.digits));
        if (f.bounds && (v < f.bounds[0] || v > f.bounds[1])) {
          refused.push(f.label + " " + v.toFixed(f.digits) + " " + f.unit + " (" + f.bounds[0] + "–" + f.bounds[1] + " " + f.unit + ")");
          return;
        }
        usable.push([f, v]);
      });
      if (refused.length) say(trt("Not used, outside the field's range: {0}", refused.join(", ")));
      function write() { usable.forEach(function (u) { u[0].write(u[1]); }); if (done) done(); }
      var changed = usable.filter(function (u) {
        var c = Number(u[0].current);
        return c && Number(c.toFixed(u[0].digits)) !== u[1];
      });
      if (!changed.length) { write(); return; }
      var el = document.createElement("div");
      el.className = "rr-scrim";
      el.innerHTML = '<div class="ecard rr-card"><b>' + trh("Replace values?") + "</b>" + changed.map(function (u) {
        return "<p>" + esc(u[0].label) + " <b>" + Number(u[0].current).toFixed(u[0].digits) + "</b> → <b>" + u[1].toFixed(u[0].digits) + "</b> " + u[0].unit + "</p>";
      }).join("") + '<div class="rr-a"><button class="rr-no">' + trh("Cancel") + '</button><button class="rr-go">' + trh("Replace") + "</button></div></div>";
      el.onclick = function (e) { if (e.target === el) el.remove(); }; // touching outside keeps the typed values
      el.querySelector(".rr-no").onclick = function () { el.remove(); };
      el.querySelector(".rr-go").onclick = function () { el.remove(); write(); };
      document.body.appendChild(el);
    }
  };
})();
