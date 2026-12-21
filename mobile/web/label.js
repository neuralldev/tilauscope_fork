// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

// The Niimbot labels (B21S, B1) drawn on the tablet. The roast label is laid out by the core
// (tilaucore.label_30mm, the template chosen in Settings › Devices) as a list of shapes on the
// 384 × 240 dot label; the desktop paints the same list with Pillow. Text is DejaVu Sans with each
// character placed on Pillow's own advance (label-metrics.js), so it lands where the desktop prints it.
// Every label is then kept black or white: the preview is what prints. Needs label-metrics.js.
"use strict";
var Label = (function () {
  var W = 384, H = 240; // 30 mm at 203 dpi; the print head is 384 dots wide
  var fonts = null, probe = document.createElement("canvas").getContext("2d");

  /** The desktop's label fonts (copied into the app at build time), loaded once. */
  function ready() {
    if (!fonts) {
      fonts = Promise.all([new FontFace("LabelSans", "url(fonts/DejaVuSans.ttf)"),
                           new FontFace("LabelSans", "url(fonts/DejaVuSans-Bold.ttf)", { weight: "700" })]
        .map(function (face) { document.fonts.add(face); return face.load(); }));
    }
    return fonts;
  }

  // A face of the core's layout: "b24" is bold 24 px, "14" regular 14 px.
  function font(key) {
    var bold = key.charAt(0) === "b", size = bold ? key.slice(1) : key;
    return { css: (bold ? "700 " : "") + size + "px LabelSans", ascent: LABEL_METRICS.ascent[key], glyphs: LABEL_METRICS.glyphs[key] };
  }
  // The pen's advance of a character; one Pillow was not asked about is measured here.
  function advance(ch, f) {
    if (f.glyphs[ch]) return f.glyphs[ch][0];
    probe.font = f.css;
    return Math.round(probe.measureText(ch).width);
  }
  // Each character where Pillow puts it: at the pen, on the baseline one ascent below the top.
  function text(g, s, x, y, f) {
    g.font = f.css;
    for (var ch of s) { g.fillText(ch, x, y + f.ascent); x += advance(ch, f); }
  }

  /** The 30 mm roast label from the core's layout ({w, h, ops}); a QR (desktop only) is left out. */
  function roast30(layout) {
    var c = document.createElement("canvas"), g = c.getContext("2d");
    c.width = layout.w; c.height = layout.h;
    g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height);
    g.textBaseline = "alphabetic";
    layout.ops.forEach(function (op) {
      var ink = op.ink ? "#fff" : "#000";
      g.fillStyle = ink; g.strokeStyle = ink;
      if (op.op === "text") text(g, op.text, op.x, op.y, font(op.font));
      else if (op.op === "rect") g.fillRect(op.x, op.y, op.w, op.h);
      else if (op.op === "ellipse") {
        g.lineWidth = op.line; g.beginPath();
        g.ellipse(op.x + op.w / 2, op.y + op.h / 2, (op.w - op.line) / 2, (op.h - op.line) / 2, 0, 0, 2 * Math.PI);
        g.stroke();
      } else if (op.op === "line") {
        g.lineWidth = op.line; g.lineJoin = "round"; g.beginPath();
        op.points.forEach(function (p, i) { if (i) g.lineTo(p[0], p[1]); else g.moveTo(p[0], p[1]); });
        g.stroke();
      }
    });
    return c;
  }

  /** Keeps the canvas black or white; the rows are 48 bytes each, most significant bit on the left, 1 = ink. */
  function oneBit(c) {
    var g = c.getContext("2d"), img = g.getImageData(0, 0, c.width, c.height), px = img.data;
    var rows = new Uint8Array(c.width / 8 * c.height);
    for (var i = 0; i < c.width * c.height; i++) {
      var ink = px[i * 4] * 0.299 + px[i * 4 + 1] * 0.587 + px[i * 4 + 2] * 0.114 < 128 && px[i * 4 + 3] > 127;
      px[i * 4] = px[i * 4 + 1] = px[i * 4 + 2] = ink ? 0 : 255; px[i * 4 + 3] = 255;
      if (ink) rows[i >> 3] |= 0x80 >> (i & 7);
    }
    g.putImageData(img, 0, 0);
    return { url: c.toDataURL(), rows: rows };
  }

  function base64(bytes) { var s = ""; for (var i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]); return btoa(s); }

  var PRINTER_ICON = "M7 9V3h10v6M7 17H4v-7h16v7h-3M7 14h10v7H7z", PRINTED_ICON = "M6 13.5l4.5 4.5L20 8";
  var NOT_FOUND = tr("Label printer not found: turn it on, TilauScope finds it by itself");
  var NO_LABELS = tr("No labels left on the roll: load a new roll");
  var PROBLEMS = {
    cover_open: tr("The printer cover is open: close it, then touch the printer again"),
    no_answer: tr("The printer did not answer, nothing was printed: touch the printer again"),
    unconfirmed: tr("Check the label, it may be blank: touch the printer to print again")
  };

  /** The label printer seen from a page: looked for while its icon shows, so the icon says whether
   *  it is there, then one roast label at a time. onChange() redraws the icon; toast() says a problem. */
  function printer(onChange, toast) {
    var link = {}, jobSeen = false, watching = false, release = false, ctl = { device: null, state: null };
    function set(state) {
      ctl.state = state;
      if (PROBLEMS[state]) toast(PROBLEMS[state]);
      if (release && state !== "working") { release = false; ctl.watch(false); return; } // let go once the label is out
      onChange();
    }
    function found() { return link.state === "connected"; }
    /** Looks for the printer while [on] (the link reconnects by itself), lets it go otherwise. */
    ctl.watch = function (on) {
      on = !!(on && ctl.device);
      // A label being printed is never cut: the printer is let go once it is out.
      if (!on && watching && ctl.state === "working") { release = true; return; }
      release = false;
      if (on === watching) return;
      watching = on; link = {}; ctl.state = null;
      send(on ? "printer_connect" : "printer_disconnect", on ? ctl.device.address : "");
      onChange();
    };
    /** True when a label can be asked for now; says why not otherwise. */
    ctl.start = function () {
      if (ctl.state === "working") return false;
      if (!found()) { toast(NOT_FOUND); return false; }
      if (link.labels_left === 0) { toast(NO_LABELS); return false; } // as the desktop: an empty roll prints nothing
      jobSeen = false;
      set("working");
      return true;
    };
    /** The core's layout of the label asked for (null when it could not make it). */
    ctl.print = function (layout, why) {
      if (!layout) { set(null); toast(why || tr("No label for this roast: it needs its coffee in the BeanCave and Dry end, First crack and Drop marked")); return; }
      ready().then(function () {
        if (!found()) { set(null); toast(NOT_FOUND); return; }
        send("printer_print", base64(oneBit(roast30(layout)).rows));
      }, function () { set(null); toast(tr("The label could not be drawn")); });
    };
    /** The printer's model once it has answered ("B1", "B21S"), else "". */
    ctl.model = function () { return link.model || ""; };
    /** The icon: grey until the printer is found, then its state. */
    ctl.icon = function (enabled) {
      var colour = !enabled || (!found() && ctl.state !== "working" && !PROBLEMS[ctl.state]) ? "#6C7086"
        : ctl.state === "printed" ? "#A6E3A1" : PROBLEMS[ctl.state] ? "#FAB387" : "#CBA6F7";
      return { colour: colour, path: ctl.state === "printed" ? PRINTED_ICON : PRINTER_ICON, working: ctl.state === "working" };
    };
    window.onPrinter = function (s) {
      link = s;
      if (ctl.state === "working") {
        if (s.state === "connected" && (s.print === "sending" || s.print === "printing")) jobSeen = true;
        else if (s.state === "connected" && jobSeen && s.print) // an earlier label's outcome is not this one's
          return set(s.print === "printed" ? "printed" : s.print === "failed" ? (s.failure === "cover_open" ? "cover_open" : "no_answer") : "unconfirmed");
        else if (s.state !== "connected") {
          if (jobSeen) return set("unconfirmed");
          toast(NOT_FOUND);
          return set(null);
        }
      }
      onChange();
    };
    return ctl;
  }

  return { W: W, H: H, ready: ready, roast30: roast30, oneBit: oneBit, base64: base64, printer: printer };
})();
