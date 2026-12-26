// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

// BeanCave › Coffees on the world map: the desktop's Map view (tilauscope/beancave_map.py), played by touch.
// A country touched brings its part of the world closer and shows its coffees; the sea, or World, goes back.
// The core gives the outlines, and which countries a coffee belongs to (tilaucore.coffee_map).
"use strict";
var CoffeeMap = (function () {
  var data = null, cave = null, shown = false, asked = false, selected = "", view = null;
  var openCoffee = null, newCoffee = null; // the BeanCave page's: the coffee's sheet in the list, the editor
  var bySize = [], byName = {}, producers = {}, labels = [];
  // x, y, width, height in map units: the whole coffee belt, then what a touch brings closer
  var WORLD = [0, 0, 1360, 454], CENTRAL = [60, 150, 330, 150], SOUTH = [120, 225, 330, 220], AFRICA = [545, 140, 350, 262], ASIA = [920, 130, 440, 230];
  var TROPICS = [138.3, 368.5]; // Cancer and Capricorn, map units
  var SMALL = 44, REACH = 22;   // a country drawn smaller than a finger is also picked this close to its centre
  var LABEL_H = 36, EDGE = 6, CELL = 4;
  var TRIES = 384; // 24 directions, 16 distances: past some 110 px, a line no longer says whose label it is

  function stock(g) { return g >= 1000 ? (g / 1000).toFixed(1) + " kg" : Math.round(g) + " g"; }
  function left(c) { return Math.max(0, c.stock_g || 0); }
  /** Country → grams held; a blend is in each of its countries with its whole stock. */
  function origins() {
    var o = {};
    cave.coffees.forEach(function (c) { c.countries.forEach(function (n) { o[n] = (o[n] || 0) + left(c); }); });
    return o;
  }

  // ---------- geometry ----------
  function region(at) {
    if (at[0] < 330) return at[0] < 210 && at[1] < 245 || at[1] < 200 ? CENTRAL : SOUTH;
    return at[0] < 460 ? SOUTH : at[0] < 890 ? AFRICA : ASIA;
  }
  /** Map units → pixels of a w × h box: {s, x, y}. `at`: a point to keep well inside. */
  function fit(box, w, h, at) {
    var s = Math.min(w / box[2], h / box[3]), v = { s: s, x: w / 2 - (box[0] + box[2] / 2) * s, y: h / 2 - (box[1] + box[3] / 2) * s };
    if (at) {
      var mx = w / 5, my = h / 5, px = at[0] * s + v.x, py = at[1] * s + v.y;
      v.x += Math.max(mx, Math.min(w - mx, px)) - px; v.y += Math.max(my, Math.min(h - my, py)) - py;
    }
    return v;
  }
  function inside(rings, x, y) {
    var odd = false;
    rings.forEach(function (r) {
      for (var i = 0, j = r.length - 2; i < r.length; j = i, i += 2)
        if ((r[i + 1] > y) !== (r[j + 1] > y) && x < (r[j] - r[i]) * (y - r[i + 1]) / (r[j + 1] - r[i + 1]) + r[i]) odd = !odd;
    });
    return odd;
  }
  function extent(c, v) { return Math.max(c.box[2] - c.box[0], c.box[3] - c.box[1]) * v.s; }
  /** The country under the finger, or the small one right beside it. */
  function countryAt(px, py, v, held) {
    var x = (px - v.x) / v.s, y = (py - v.y) / v.s, under = null, i, c;
    var pick = bySize.filter(function (k) { return producers[k.name] || k.name in held; });
    for (i = pick.length - 1; i >= 0 && !under; i--) {
      c = pick[i];
      if (x >= c.box[0] && x <= c.box[2] && y >= c.box[1] && y <= c.box[3] && inside(c.rings, x, y)) under = c;
    }
    if (under && extent(under, v) < 2 * SMALL) return under.name; // aimed at: a neighbour's reach does not take it
    var near = under, nearest = REACH;
    pick.forEach(function (k) {
      if (extent(k, v) >= SMALL) return;
      var d = Math.hypot((k.box[0] + k.box[2]) / 2 * v.s + v.x - px, (k.box[1] + k.box[3]) / 2 * v.s + v.y - py);
      if (d < nearest) { near = k; nearest = d; }
    });
    return near ? near.name : "";
  }

  // ---------- labels ----------
  /** The countries to leave clear, on a coarse grid; answers whether a rectangle covers one. */
  function landTest(v, w, h, held) {
    var cols = Math.ceil(w / CELL), rows = Math.ceil(h / CELL), sum = new Int32Array((cols + 1) * (rows + 1)), grid = new Uint8Array(cols * rows);
    function fill(row, x0, x1) {
      for (var i = Math.max(0, Math.floor(x0 / CELL)), end = Math.min(cols - 1, Math.floor(x1 / CELL)); i <= end; i++) grid[row * cols + i] = 1;
    }
    bySize.forEach(function (c) {
      if (!producers[c.name] && !(c.name in held)) return;
      var small = extent(c, v) < SMALL, pad = small ? 4 : 0;
      var top = Math.max(0, Math.floor((c.box[1] * v.s + v.y - pad) / CELL)), bottom = Math.min(rows - 1, Math.floor((c.box[3] * v.s + v.y + pad) / CELL));
      for (var row = top; row <= bottom; row++) {
        if (small) { fill(row, c.box[0] * v.s + v.x - pad, c.box[2] * v.s + v.x + pad); continue; }
        var y = ((row + 0.5) * CELL - v.y) / v.s, xs = [];
        c.rings.forEach(function (r) {
          for (var i = 0, j = r.length - 2; i < r.length; j = i, i += 2)
            if ((r[i + 1] > y) !== (r[j + 1] > y)) xs.push((r[j] - r[i]) * (y - r[i + 1]) / (r[j + 1] - r[i + 1]) + r[i]);
        });
        xs.sort(function (a, b) { return a - b; });
        for (var k = 0; k + 1 < xs.length; k += 2) fill(row, xs[k] * v.s + v.x, xs[k + 1] * v.s + v.x);
      }
    });
    for (var r = 0; r < rows; r++) for (var q = 0; q < cols; q++)
      sum[(r + 1) * (cols + 1) + q + 1] = grid[r * cols + q] + sum[r * (cols + 1) + q + 1] + sum[(r + 1) * (cols + 1) + q] - sum[r * (cols + 1) + q];
    return function (b) {
      var x0 = Math.floor(b.x / CELL), y0 = Math.floor(b.y / CELL), x1 = Math.min(cols, Math.ceil((b.x + b.w) / CELL)), y1 = Math.min(rows, Math.ceil((b.y + b.h) / CELL));
      return sum[y1 * (cols + 1) + x1] - sum[y0 * (cols + 1) + x1] - sum[y1 * (cols + 1) + x0] + sum[y0 * (cols + 1) + x0] > 0;
    };
  }
  function edgePoint(b, p) { return [Math.max(b.x, Math.min(b.x + b.w, p[0])), Math.max(b.y, Math.min(b.y + b.h, p[1]))]; }
  function crosses(a, e, b) {
    for (var i = 0; i <= 24; i++) {
      var x = a[0] + (e[0] - a[0]) * i / 24, y = a[1] + (e[1] - a[1]) * i / 24;
      if (x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h) return true;
    }
    return false;
  }
  /** Each label on the nearest free spot that covers no country one can pick; without one near it the country keeps its dot.
   *  `kept`: rectangles already taken (the World button). */
  function placeLabels(v, w, h, held, widths, kept) {
    var covers = landTest(v, w, h, held), rects = kept.slice(), lines = [], out = [];
    Object.keys(held).filter(function (n) { return byName[n]; })
      .map(function (n) { var at = byName[n].at; return { name: n, at: [at[0] * v.s + v.x, at[1] * v.s + v.y] }; })
      .filter(function (l) { return l.at[0] >= EDGE && l.at[0] <= w - EDGE && l.at[1] >= EDGE && l.at[1] <= h - EDGE; })
      .sort(function (a, b) { return (b.name === selected) - (a.name === selected) || a.at[0] - b.at[0]; }) // the country shown is served first
      .forEach(function (l) {
        var lw = widths[l.name];
        out.push(l);
        for (var step = 0; step < TRIES; step++) {
          var reach = 20 + 6 * Math.floor(step / 24), angle = 2 * Math.PI * (step % 24) / 24;
          var b = { x: l.at[0] + Math.cos(angle) * (reach + lw / 2) - lw / 2, y: l.at[1] + Math.sin(angle) * (reach + LABEL_H / 2) - LABEL_H / 2, w: lw, h: LABEL_H };
          if (b.x < EDGE || b.y < EDGE || b.x + b.w > w - EDGE || b.y + b.h > h - EDGE || covers(b)) continue;
          var end = edgePoint(b, l.at);
          if (rects.some(function (o) { return b.x - 6 < o.x + o.w && o.x < b.x + b.w + 6 && b.y - 5 < o.y + o.h && o.y < b.y + b.h + 5 || crosses(l.at, end, o); })) continue;
          if (lines.some(function (o) { return crosses(o[0], o[1], b); })) continue;
          rects.push(b); lines.push([l.at, end]); l.box = b; l.end = end;
          return;
        }
      });
    return out;
  }

  // ---------- drawing ----------
  function build() {
    var svg = '<svg class="cm-svg" aria-hidden="true"><g id="cm-land"><rect class="cm-belt" x="-4000" y="' + TROPICS[0] + '" width="10000" height="' + (TROPICS[1] - TROPICS[0]) + '"/>';
    bySize.forEach(function (c, i) {
      svg += '<path data-i="' + i + '" d="' + c.rings.map(function (r) {
        var d = "M";
        for (var k = 0; k < r.length; k += 2) d += (k ? "L" : "") + r[k] + " " + r[k + 1];
        return d + "Z";
      }).join("") + '"/>';
    });
    $("mapview").innerHTML = '<div class="cm-box" id="cm-box">' + svg + '</g></svg><div id="cm-labels"></div>' +
      '<button class="cm-world hidden" id="cm-world"><svg width="20" height="20" viewBox="0 0 18 18" aria-hidden="true"><path d="M11 4L6 9l5 5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>' + trh("World") + "</button></div>" +
      '<div class="cm-side" id="cm-side"></div>';
    $("cm-box").onclick = function (e) {
      var label = e.target.closest("[data-c]"), box = $("cm-box").getBoundingClientRect();
      if (e.target.closest("#cm-world")) select("");
      else select(label ? label.dataset.c : countryAt(e.clientX - box.left, e.clientY - box.top, view, origins()));
    };
    new ResizeObserver(function () { if (shown && data && cave) draw(); }).observe($("cm-box"));
  }

  function draw() {
    var held = origins(), box = $("cm-box"), near = selected && byName[selected];
    var side = $("cm-side");
    side.classList.toggle("near", !!near);
    $("cm-world").classList.toggle("hidden", !near);
    var w = box.clientWidth, h = box.clientHeight; // after the side panel took its place
    if (!w || !h) return;
    // A neighbour touched while the map is already close: it stays where it is.
    var stay = near && view && view.near && view.w === w && view.h === h && (function () {
      var x = near.at[0] * view.s + view.x, y = near.at[1] * view.s + view.y;
      return x > w / 10 && x < w * 0.9 && y > h / 10 && y < h * 0.9;
    })();
    if (!stay) view = near ? fit(region(near.at), w, h, near.at) : fit(WORLD, w, h);
    view.near = !!near; view.w = w; view.h = h;
    var land = $("cm-land"), was = land.style.transform;
    land.style.transform = "matrix(" + [view.s, 0, 0, view.s, view.x, view.y].join(",") + ")";
    var moves = was && was !== land.style.transform;
    $("cm-land").querySelectorAll("path").forEach(function (p) {
      var n = bySize[p.dataset.i].name;
      p.setAttribute("class", n === selected ? "sel" : n in held ? (held[n] > 0 ? "has" : "out") : producers[n] ? "grows" : "");
    });
    // The labels are written once to be measured in the page's own font, then put in their place.
    var layer = $("cm-labels");
    layer.classList.remove("late");
    var names = Object.keys(held).filter(function (n) { return byName[n]; }), widths = {};
    layer.innerHTML = names.map(function (n) {
      return '<button class="cm-label' + (n === selected ? " sel" : "") + (held[n] > 0 ? "" : " out") + '" data-c="' + esc(n) + '"><span>' + esc(n) + '</span><b class="num">' + (held[n] > 0 ? stock(held[n]) : trh("empty")) + "</b></button>";
    }).join("");
    names.forEach(function (n, i) { widths[n] = Math.ceil(layer.children[i].offsetWidth) || 8 * (n.length + 7) + 30; });
    var world = $("cm-world");
    labels = placeLabels(view, w, h, held, widths, near ? [{ x: 0, y: h - 58, w: (world.offsetWidth || 110) + 16, h: 58 }] : []);
    var lines = "";
    var buttons = {};
    names.forEach(function (n, i) { buttons[n] = layer.children[i]; });
    names.forEach(function (n) {
      var l = labels.filter(function (x) { return x.name === n; })[0], b = buttons[n];
      if (l) lines += '<circle cx="' + l.at[0].toFixed(1) + '" cy="' + l.at[1].toFixed(1) + '" r="4"/>';
      if (!l || !l.box) { b.remove(); return; }
      b.style.left = l.box.x.toFixed(1) + "px"; b.style.top = l.box.y.toFixed(1) + "px";
      lines += '<path d="M' + l.at.map(Math.round).join(" ") + "L" + l.end.map(Math.round).join(" ") + '"/>';
    });
    layer.insertAdjacentHTML("afterbegin", '<svg class="cm-lines" aria-hidden="true">' + lines + "</svg>");
    if (moves) { void layer.offsetWidth; layer.classList.add("late"); } // shown once the map has arrived under them
    drawSide(held);
  }

  function drawSide(held) {
    var list = cave.coffees.filter(function (c) { return !selected || c.countries.indexOf(selected) >= 0; });
    list = list.filter(function (c) { return left(c) > 0; }).concat(list.filter(function (c) { return !left(c); }));
    var fullest = Math.max.apply(null, cave.coffees.map(left).concat(1)), empty = !cave.coffees.length;
    var countries = Object.keys(held).filter(function (n) { return held[n] > 0; }).length;
    var total = cave.coffees.reduce(function (s, c) { return s + left(c); }, 0);
    var html = '<div class="cm-head"><h2>' + (selected ? esc(selected) : empty ? trh("Where does your first coffee come from?") : trh("All my coffees")) + "</h2>" +
      (empty ? "" : '<span class="cm-tot"><b class="num">' + countries + "</b> " + (countries === 1 ? trh("country") : trh("countries")) + '</span><span class="cm-tot"><b class="num">' + stock(total) + "</b> " + trh("in the cave") + "</span>") + "</div>";
    if (list.length) {
      html += '<div class="cm-cards">' + list.map(function (c) {
        var sub = [selected ? "" : c.country, (c.process || "").split(" / ")[0], c.crop || ""].filter(Boolean).join(" · ");
        return '<button class="cm-card" data-u="' + esc(c.uuid) + '"><span class="n"><b>' + esc(c.name || "—") + "</b><small>" + esc(sub) + '</small></span><span class="g"><i style="width:' + Math.round(100 * left(c) / fullest) + '%"></i></span>' +
          (left(c) ? '<span class="s num">' + stock(left(c)) + "</span>" : '<span class="s out">' + trh("out of stock") + "</span>") + "</button>";
      }).join("") + "</div>";
    } else if (selected) {
      html += '<div class="cm-none"><span>' + trf("No coffee from {0} yet", esc(selected)) + "</span>" +
        (cave.editable ? '<button id="cm-new"><svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/></svg>' + (PHONE.matches ? trh("New coffee") : trf("New coffee from {0}", esc(selected))) + "</button>" : "") + "</div>";
    }
    $("cm-side").innerHTML = html;
    $("cm-side").querySelectorAll(".cm-card").forEach(function (b) { b.onclick = function () { openCoffee(b.dataset.u); }; });
    if ($("cm-new")) $("cm-new").onclick = function () { newCoffee(selected); };
  }

  function select(name) {
    if (name === selected) return;
    selected = name;
    draw();
  }
  function refresh() { if (shown && data && cave) draw(); }

  return {
    init: function (open, create) { openCoffee = open; newCoffee = create; },
    setCave: function (c) { cave = c; refresh(); },
    show: function () {
      shown = true;
      if (!data && !asked) { asked = true; send("get_coffee_map"); }
      refresh();
    },
    hide: function () { shown = false; },
    /** The coffee just created on the map: its country is the one shown. */
    focus: function (coffee) { if (coffee && coffee.countries.length && coffee.countries.indexOf(selected) < 0) selected = coffee.countries[0]; refresh(); },
    reply: function (d) {
      asked = false;
      if (!d) return; // asked again the next time the map opens
      data = d;
      d.producers.forEach(function (n) { producers[n] = true; });
      bySize = d.countries.map(function (c) {
        var b = [Infinity, Infinity, -Infinity, -Infinity];
        c.rings.forEach(function (r) {
          for (var i = 0; i < r.length; i += 2) { b[0] = Math.min(b[0], r[i]); b[1] = Math.min(b[1], r[i + 1]); b[2] = Math.max(b[2], r[i]); b[3] = Math.max(b[3], r[i + 1]); }
        });
        return byName[c.name] = { name: c.name, at: c.at, rings: c.rings, box: b };
      });
      function size(c) { return Math.max(c.box[2] - c.box[0], c.box[3] - c.box[1]); }
      bySize.sort(function (a, b) { return size(b) - size(a); }); // small countries last: drawn over their neighbours
      build(); refresh();
    }
  };
})();
