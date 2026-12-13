// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

// One wheel for the values set by hand over a short range: a lever, a weight, the moisture… Scroll, then
// touch a value; a touch outside closes it and keeps nothing. Over the whole page, or over a host (the
// roast screen's right panel) when one is given. A long range (colour, altitude, density…) stays typed.
"use strict";
var Wheel = (function () {
  var ITEM = 48, veil = null, list = null, opts = null, values = [];

  function build() {
    veil = document.createElement("div");
    veil.className = "wh-veil hidden";
    veil.innerHTML = '<div class="wh-card"><div class="wh-head"><i class="wh-dot"></i><span class="wh-name"></span><span style="flex:1"></span>' +
      '<span class="wh-now num"></span></div><div class="wh-box"><div class="wh-band"></div><div class="wh-list"></div></div></div>';
    list = veil.querySelector(".wh-list");
    veil.onclick = close;
    veil.querySelector(".wh-card").onclick = function (e) { e.stopPropagation(); };
    list.addEventListener("scroll", highlight);
  }

  function decimals(step) { var s = String(step), i = s.indexOf("."); return i < 0 ? 0 : s.length - i - 1; }

  function highlight() {
    if (!opts) return;
    var at = Math.round(list.scrollTop / ITEM);
    list.querySelectorAll("button").forEach(function (b, i) {
      var d = Math.abs(i - at);
      b.className = "num" + (d === 0 ? " sel" : d === 1 ? " near" : "");
    });
  }

  function close() {
    if (!opts) return;
    var done = opts.onClose;
    opts = null;
    veil.classList.add("hidden");
    if (done) done();
  }

  /** {name, color, min, max, step, now, unit, clear, pick(value), onClose, host}. With clear, the
   *  first value is "—": pick(null) empties the field. */
  function open(o) {
    if (!veil) build();
    if (opts) close();
    opts = o;
    var host = o.host || document.body, d = decimals(o.step);
    if (veil.parentNode !== host) host.appendChild(veil);
    veil.classList.toggle("wh-over", !!o.host);
    veil.querySelector(".wh-dot").style.background = o.color;
    veil.querySelector(".wh-name").textContent = o.name;
    veil.querySelector(".wh-now").textContent = o.now == null ? "" : "now " + Number(o.now).toFixed(d) + (o.unit ? " " + o.unit : "");
    var band = veil.querySelector(".wh-band");
    band.style.borderColor = o.color;
    band.style.background = o.color + "1f";
    values = o.clear ? [null] : [];
    // a value held outside the usual range (an old crop, a batch the roaster does not declare) stays on the wheel:
    // the range widens to reach it, whole steps from the usual end
    var min = o.now != null && o.now < o.min ? o.min - Math.ceil((o.min - o.now) / o.step) * o.step : o.min;
    var max = o.now != null && o.now > o.max ? o.max + Math.ceil((o.now - o.max) / o.step) * o.step : o.max;
    var n = Math.round((max - min) / o.step);
    for (var i = 0; i <= n; i++) values.push(+(min + i * o.step).toFixed(d));
    list.innerHTML = '<div class="wh-pad"></div>' + values.map(function (v, k) {
      return '<button class="num" data-i="' + k + '" data-v="' + (v == null ? "" : v.toFixed(d)) + '">' + (v == null ? "—" : v.toFixed(d)) + "</button>";
    }).join("") + '<div class="wh-pad"></div>';
    list.querySelectorAll("button").forEach(function (b) {
      b.onclick = function (e) { e.stopPropagation(); var pick = opts.pick, v = values[+b.dataset.i]; close(); pick(v); };
    });
    veil.classList.remove("hidden");
    // on the value held, else on a likely one (start), else on the first
    var from = o.now != null ? o.now : o.start;
    list.scrollTop = from == null ? 0 : (Math.round((Math.max(min, Math.min(max, from)) - min) / o.step) + (o.clear ? 1 : 0)) * ITEM;
    highlight();
  }

  /** A number field set on the wheel instead of the keyboard: `spec` as open()'s options (or a function
   *  giving them), its pick written into the field as text and announced as typed (an input event). */
  function field(input, spec) {
    input.readOnly = true;
    input.setAttribute("inputmode", "none");
    input.onclick = function () {
      var o = typeof spec === "function" ? spec() : spec, raw = input.value.replace(",", ".").trim(), now = raw === "" ? null : Number(raw);
      Wheel.open({ name: o.name, color: o.color || "#89B4FA", min: o.min, max: o.max, step: o.step, unit: o.unit, clear: o.clear !== false,
        now: now == null || isNaN(now) || (now === 0 && o.clear !== false) ? null : now, start: o.start,
        pick: function (v) {
          input.value = v == null ? "" : v.toFixed(decimals(o.step));
          input.dispatchEvent(new Event("input", { bubbles: true }));
        } });
    };
  }

  return { open: open, close: close, field: field, isOpen: function () { return !!opts; } };
})();
