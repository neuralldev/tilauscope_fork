// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

// The guided roaster check, shared by the first setup and Settings: a drawn roaster whose parts light up one
// after the other, one question at a time beside it, then a verdict; a part touched then tells its measures.
// The session runs it (tilauscope_mobile/roaster_check.py) on the roaster link's states and answers with the
// view drawn here. Leaving, or "Stop heating", lets the link go directly: burner off without waiting for the session.
// Needs common.js and an esc() helper on the page, which hands it the session's replies (Check.reply).
"use strict";
var Check = (function () {
  var box = null, roaster = null, machine = "", view = null, link = {}, waiting = false, picked = "", away = false;
  var TINT = { ok: "var(--green)", warn: "var(--yellow)", bad: "var(--red)", on: "var(--blue)", idle: "var(--line)" };
  var CLOCK = '<svg width="24" height="24" viewBox="0 0 20 20" aria-hidden="true" style="flex:none"><circle cx="10" cy="10" r="8.5" fill="none" stroke="#F9E2AF" stroke-width="1.8"/><path d="M10 5.5V10l3 2" fill="none" stroke="#F9E2AF" stroke-width="1.8" stroke-linecap="round"/></svg>';
  var SHARE = '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 15V3M7.5 7L12 2.8 16.5 7M5 12v8h14v-8"/></svg>';
  // Each part of the roaster: its name, its side and height on the drawing, the line that joins it.
  var PARTS = {
    link: [tr("Link"), 0, 0, "M120 58H230V176"], bt: [tr("Beans"), 0, 1, "M120 280H282"], burner: [tr("Burner"), 0, 2, "M120 462H240"],
    et: [tr("Drum probe"), 1, 0, "M520 58H410V214H346"], air: [tr("Air"), 1, 1, "M450 280H520"], drum: [tr("Drum"), 1, 2, "M520 462H452V340H394"]
  };
  var ROWS = ["4%", "43%", "74%"];

  function ended() { return !!view && view.step === "end"; }
  function finding(part) { return view.findings.filter(function (f) { return f.part === (part === "burner" ? "heat" : part); })[0]; }
  function temp(v) { return v == null ? "–" : shownT(v).toFixed(1) + " <small>" + deg() + "</small>"; }
  function gap(v, signed) { return v == null ? "–" : (signed && v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(shownD(v)).toFixed(1) + " " + deg(); }
  function seconds(v) { return v == null ? "–" : (+v).toFixed(1).replace(/\.0$/, "") + " s"; }
  function word(text) { return '<span class="rc-w">' + text + "</span>"; }
  function sentence(text) { return text.charAt(0).toLocaleUpperCase() + text.slice(1); }

  // ── the drawing ────────────────────────────────────────────────────────
  /** [state, value] of a part, the value as HTML. */
  function zone(part) {
    if (ended()) return verdictZone(part);
    var step = view.step, lever = view.levers[part];
    if (part === "link") return step === "link" ? ["on", "…"] : ["ok", esc(seconds(view.connect_s))];
    if (part === "bt" || part === "et") {
      if (step === "link") return ["idle", "–"];
      return [step === "readings" || step === "heat" ? "on" : view[part] == null ? "idle" : "ok", temp(view[part])];
    }
    if (part === "burner") {
      if (step === "link") return ["on", "…"];
      if (view.burner_on) return ["on", view.heat_pct + " <small>%</small>"];
      return [step === "heat_ask" || step === "heat" ? "on" : "ok", word(trh("Off"))];
    }
    if (step === part) return ["on", (view.raised ? lever.target : lever.start) + " <small>%</small>"];
    if (lever.answer === "yes") return ["ok", lever.took != null ? esc(seconds(lever.took)) : word(part === "drum" ? trh("Turns") : trh("Heard"))];
    return lever.answer === "no" ? ["bad", word(trh("No change"))] : ["idle", "–"];
  }

  function verdictZone(part) {
    var f = finding(part), v = f ? f.values : {}, m = view.measures;
    if (!f || f.level === "skipped") return ["idle", word(trh("Not tested"))];
    var rise = m[part + "_rise"];
    if (part === "link") return [f.level, f.level === "ok" || f.level === "warn" ? esc(seconds(v.took)) : word(f.code === "dropped" ? trh("Lost") : f.code === "burner_not_off" ? trh("Burner on") : trh("No answer"))];
    if (part === "bt" || part === "et") return [f.level, rise != null ? esc(gap(rise, true)).replace(deg(), "<small>" + deg() + "</small>") : v.value != null ? temp(v.value) : word(trh("No reading"))];
    if (part === "burner") return [f.level, word(f.level === "ok" ? trh("Heats") : trh("No heat"))];
    if (f.level === "bad") return ["bad", word(trh("No change"))];
    return [f.level, v.took != null ? esc(seconds(v.took)) : word(part === "drum" ? trh("Turns") : trh("Heard"))];
  }

  function mark(state) {
    if (state === "ok") return '<svg width="18" height="18" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="10" fill="#A6E3A1"/><path d="M5.5 10.5l3 3 6-6.5" fill="none" stroke="#1E1E2E" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    if (state === "warn" || state === "bad") return '<svg width="18" height="18" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="10" fill="' + (state === "warn" ? "#F9E2AF" : "#F38BA8") +
      '"/><path d="M10 5v6" stroke="#1E1E2E" stroke-width="2.4" stroke-linecap="round"/><circle cx="10" cy="14.6" r="1.4" fill="#1E1E2E"/></svg>';
    return state === "on" ? '<svg class="pulse" width="18" height="18" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="5" fill="#89B4FA"/></svg>' : "";
  }

  function parts() { return Object.keys(PARTS).filter(function (p) { return p === "et" ? view.has_et : p === "drum" || p === "air" ? view.levers[p] : true; }); }

  function drawing(states) {
    var turning = view.step !== "link" && !ended(), fast = view.step === "drum" && view.raised, has = function (p) { return p in states; };
    var tint = function (p) { return TINT[states[p]] || TINT.idle; }, i, html = '<svg viewBox="0 0 640 560" aria-hidden="true">' +
      '<path d="M262 84h116l-26 52h-64z" fill="#313244"/><rect x="288" y="132" width="64" height="26" fill="#45475A"/>' +
      '<rect x="206" y="154" width="228" height="254" rx="30" fill="#313244"/><rect x="206" y="396" width="228" height="82" rx="16" fill="#282838"/>' +
      '<rect x="226" y="478" width="24" height="26" rx="4" fill="#45475A"/><rect x="390" y="478" width="24" height="26" rx="4" fill="#45475A"/>' +
      '<circle cx="320" cy="278" r="98" fill="#45475A"/><circle cx="320" cy="278" r="84" fill="#11111B" stroke="' + tint("drum") + '" stroke-width="5"/>' +
      '<g class="' + (turning ? "rc-spin" + (fast ? " fast" : "") : "") + '"><circle cx="320" cy="278" r="80" fill="none"/>';
    for (i = 0; i < 6; i++) html += '<path transform="rotate(' + i * 60 + ' 320 278)" d="M320 202v24" stroke="#6C7086" stroke-width="7" stroke-linecap="round"/>';
    html += "</g>";
    for (i = 0; i < 5; i++) html += '<path d="M' + (252 + i * 34) + ' 464c-13-9-8-22 0-34c8 12 13 25 0 34z" fill="' + (view.burner_on ? "#FAB387" : "#45475A") + '"' + (view.burner_on ? ' class="pulse" style="animation-delay:' + i * 0.2 + 's"' : "") + "/>";
    html += '<path d="M434 238h16v72h-16z" fill="#45475A"/>';
    Object.keys(states).forEach(function (p) { html += '<path d="' + PARTS[p][3] + '" fill="none" stroke="' + tint(p) + '" stroke-width="2.5"/>'; });
    return html + '<circle cx="284" cy="280" r="9" fill="#89B4FA"/>' + (has("et") ? '<circle cx="344" cy="214" r="9" fill="#F38BA8"/>' : "") +
      '<circle cx="230" cy="178" r="7" fill="' + tint("link") + '"/></svg>';
  }

  // ── beside it ──────────────────────────────────────────────────────────
  function fan() {
    var html = '<svg class="rc-ic" viewBox="-30 -30 60 60" aria-hidden="true"><g class="rc-spin fast">';
    [0, 90, 180, 270].forEach(function (a) { html += '<path transform="rotate(' + a + ')" d="M0 -4C-14 -12 -12 -28 2 -27C12 -24 10 -10 0 -4Z" fill="#89B4FA"/>'; });
    return html + '<circle r="27" fill="none"/></g><circle r="5" fill="#89B4FA"/></svg>';
  }
  function drumIcon() {
    var html = '<svg class="rc-ic" viewBox="-30 -30 60 60" aria-hidden="true"><g class="rc-spin fast"><circle r="25" fill="none" stroke="#89B4FA" stroke-width="4"/>';
    [0, 120, 240].forEach(function (a) { html += '<path transform="rotate(' + a + ')" d="M0 -24V-12" stroke="#89B4FA" stroke-width="5" stroke-linecap="round"/>'; });
    return html + "</g></svg>";
  }

  function leverSide(part) {
    var v = view.levers[part], air = part === "air";
    if (!view.raised) return "<h1>" + (air ? trh("Listen to the fan") : trh("Watch the drum")) + "</h1>" +
      '<div class="rc-lvl">' + (air ? fan() : drumIcon()) + "<span>" + v.start + "</span><span>→</span><span>" + v.target + " %</span></div>";
    return "<h1>" + (air ? trh("Do you hear the fan speed up?") : trh("Does the drum turn faster?")) + "</h1>" +
      '<div class="rc-lvl">' + (air ? fan() : drumIcon()) + "<span>" + v.start + "</span><span>→</span>" + v.target + " %" + (v.took != null ? "<small>" + trh("received") + "</small>" : "") + "</div>" +
      '<div class="rc-row"><button class="ck-btn" id="ck-no"' + (view.answered_lever ? " disabled" : "") + ">" + trh("No") + '</button><button class="ck-btn primary" id="ck-yes"' + (view.answered_lever ? " disabled" : "") + ">" +
      (air ? trh("Yes, I hear it") : trh("Yes, it does")) + "</button></div>";
  }

  function heatSide() {
    var first = view.curve[0] || [0, null, null], last = view.curve[view.curve.length - 1] || first, W = 440, H = 150, all = [];
    var rise = function (i) { return last[i] == null || first[i] == null ? null : last[i] - first[i]; };
    view.curve.forEach(function (p) { [1, 2].forEach(function (i) { if (p[i] != null) all.push(p[i]); }); });
    var low = Math.min.apply(null, all), high = Math.max(Math.max.apply(null, all), low + 6);
    var line = function (i, colour) {
      var points = view.curve.filter(function (p) { return p[i] != null; }).map(function (p) { return (10 + p[0] / view.heat_s * (W - 20)).toFixed(1) + "," + (H - 14 - (p[i] - low) / (high - low) * (H - 28)).toFixed(1); });
      return points.length > 1 ? '<polyline points="' + points.join(" ") + '" fill="none" stroke="' + colour + '" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>' : "";
    };
    var off = (10 + view.burner_s / view.heat_s * (W - 20)).toFixed(1);
    return "<h1>" + (view.burner_on ? trh("Stay beside the roaster") : trh("Burner off, a last look")) + "</h1>" +
      '<div class="rc-rise"><div><b style="color:var(--blue)">' + esc(gap(rise(1), true)) + "</b>" + trh("Beans") + "</div>" + (view.has_et ? '<div><b style="color:var(--red)">' + esc(gap(rise(2), true)) + "</b>" + trh("Drum probe") + "</div>" : "") + "</div>" +
      '<svg class="rc-plot" viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="none" aria-hidden="true"><path d="M' + off + ' 8V' + (H - 8) + '" stroke="#6C7086" stroke-width="2" stroke-dasharray="4 6" vector-effect="non-scaling-stroke"/>' + line(2, "#F38BA8") + line(1, "#89B4FA") + "</svg>" +
      '<div class="ck-bar" style="flex:none"><i style="background:var(--peach);width:' + Math.min(100, 100 * view.heat_at / view.heat_s).toFixed(0) + '%"></i></div>' +
      "<p>" + (view.burner_on ? trf("Burner off in {0} s", view.burner_left) : trh("The probes keep climbing for a few seconds.")) + "</p>" +
      (view.burner_on ? '<div class="rc-row rc-stay"><button class="ck-btn rc-stop" id="ck-stop">' + trh("Stop heating") + "</button></div>" : "");
  }

  function side() {
    var step = view.step, dots = "";
    if (away) return "<h1>" + trh("Check stopped") + "</h1><p>" + trh("TilauScope left the screen: the roaster was stopped.") + "</p>" + again(true);
    if (ended()) return picked ? partSide(picked) : verdictSide();
    if (step === "link") return "<h1>" + trh("Reaching the roaster") + "</h1><p>" + trh("The burner is switched off before anything else.") + "</p>";
    if (step === "readings") {
      for (var i = 0; i < view.expected; i++) dots += '<i class="' + (i < view.got ? "g" : "") + '"></i>';
      return "<h1>" + trh("Leave the roaster alone for a moment") + "</h1><p>" + trh("TilauScope checks that every reading arrives and makes sense.") + '</p><div class="rc-dots">' + dots + "</div><p>" + trf("{0} of {1} readings", view.got, view.expected) + "</p>";
    }
    if (step === "air" || step === "drum") return leverSide(step);
    if (step === "heat_ask") return "<h1>" + trh("Is the drum empty?") + "</h1><p>" + trf("TilauScope heats it at {0} % for one minute, to see the temperature climb. Stay beside the roaster.", view.heat_pct) +
      '</p><div class="rc-row"><button class="ck-btn" id="ck-skip">' + trh("Skip heat") + '</button><button class="ck-btn rc-heat" id="ck-warm">' + trh("It is empty, warm it up") + "</button></div>";
    if (step === "heat") return heatSide();
    return "<h1>" + trh("Letting go of the roaster") + "</h1><p>" + trh("Burner off. The link is closing.") + "</p>";
  }

  // ── the verdict ────────────────────────────────────────────────────────
  function again(main) {
    return '<div class="rc-row"><button class="ck-btn' + (main ? " primary" : "") + '" id="ck-again">' + trh("Test again") + "</button>" +
      (view.report ? '<button class="ck-btn rc-share" id="ck-share" aria-label="' + trh("Share the report") + '">' + SHARE + "</button>" : "") + "</div>";
  }

  function verdictSide() {
    var hot = finding("burner"), title, text;
    if (view.main) { var a = advice(view.main); title = a[0]; text = a[1]; }
    else {
      title = view.stopped ? trh("Check stopped") : view.outcome === "partial" ? trh("It works, heat not tested") : trh("Your roaster is ready");
      text = trh("Burner off, link closed.") + " " + (hot && hot.code === "too_hot" ? trh("The roaster is already hot: let it cool to test the heat.") :
        view.previous ? trh("Touch a part of the roaster to compare it with last time.") : trh("Touch a part of the roaster to see its measures."));
    }
    var how = view.main && view.main.code === "old_box" ? '<button class="ck-link" id="ck-how">' + trh("See how") + "</button>" : "";
    return "<h1>" + title + "</h1><p>" + text + "</p>" + how + again(!!view.main || view.stopped);
  }

  var MEASURES = { link: ["connect_s"], bt: ["lost", "bt_minus_et", "bt_minus_room", "bt_rise", "first_move_s"], et: ["bt_minus_et", "et_minus_room", "et_rise"], air: ["air_s"], drum: [], burner: ["bt_rise", "et_rise", "first_move_s"] };
  function measureName(key) {
    return { connect_s: trh("Time to connect"), lost: trh("Readings lost"), bt_minus_et: trh("Beans minus drum, at rest"), bt_minus_room: trh("Beans minus room, at rest"),
      et_minus_room: trh("Drum minus room, at rest"), air_s: trh("Air order to report"), bt_rise: trh("Beans, rise when heated"), et_rise: trh("Drum, rise when heated"), first_move_s: trh("Burner on to first rise") }[key];
  }
  function measure(key, v) { return v == null ? "–" : key === "lost" ? String(v) : /_s$/.test(key) ? seconds(v) : gap(v, true); }

  function partSide(part) {
    var f = finding(part), now = view.measures, before = view.previous && view.previous.measures, rows = "";
    MEASURES[part].forEach(function (key) {
      if (now[key] == null && !(before && before[key] != null)) return;
      rows += "<span>" + measureName(key) + "</span><b>" + esc(measure(key, now[key])) + "</b>" + (before ? '<b class="old">' + esc(measure(key, before[key])) + "</b>" : "");
    });
    var table = rows && '<div class="rc-then' + (before ? " two" : "") + '"><em></em><em>' + trh("Today") + "</em>" + (before ? "<em>" + esc(new Date(view.previous.started.replace(" ", "T")).toLocaleDateString(LANG, { day: "numeric", month: "short" })) + "</em>" : "") + rows + "</div>";
    return "<h1>" + (part === "bt" ? trh("Bean probe") : part === "burner" ? trh("Heat") : esc(PARTS[part][0])) + "</h1><p>" + (f ? sentence(detail(f)) : trh("not tested")) + ".</p>" + table +
      (f && (f.level === "warn" || f.level === "bad") ? "<p>" + advice(f).join(". ") + "</p>" : "") + '<div class="rc-row"><button class="ck-btn" id="ck-result">' + trh("Back to the result") + "</button></div>";
  }

  /** What was seen of one part, on one line (HTML). */
  function detail(f) {
    var v = f.values, extra = "", count;
    if (f.code === "not_tested") return trh("not tested");
    if (f.part === "link") return f.code === "dropped" ? trh("answered, then went silent") : f.code === "burner_not_off" ? trh("answers, but its burner does not go to 0") :
      v.box ? trf("answers in {0} s, box version {1}", v.took, v.box) : f.level === "ok" ? trf("answers in {0} s, burner off confirmed", v.took) : trh("no answer");
    if (f.part === "bt" || f.part === "et") {
      count = trf("{0} of {1} readings", v.got, v.expected);
      if (f.code === "zeros") extra = trh("all at zero");
      else if (f.code === "twin") extra = trh("always equal to the other probe");
      else if (f.code === "no_rise") extra = trh("does not follow the heat");
      else if (f.code === "warm") extra = trh("roaster still warm");
      else if (f.code === "off_room") extra = trf("{0} from the room", gap(v.off, true));
      else if (f.code === "apart") extra = trf("{0} from the drum probe", gap(v.off, true));
      return count + (extra ? ", " + extra : "");
    }
    if (f.part === "air" || f.part === "drum") return f.code === "ok" ? trf("received in {0} s, noticed by you", v.took) : f.code === "noticed" ? trh("noticed by you") :
      f.code === "not_noticed" ? trf("received in {0} s, not noticed", v.took) : f.code === "not_reported" ? trf("noticed by you, the roaster still reports {0}", v.reported) : trh("no change");
    if (f.code === "skipped") return trh("skipped");
    if (f.code === "stopped") return trh("stopped before the end");
    if (f.code === "too_hot") return trh("not tested, the roaster is already hot");
    return v.et == null ? trf("beans {0}", gap(v.bt, true)) : trf("beans {0}, drum {1}", gap(v.bt, true), gap(v.et, true));
  }

  /** [the gesture, why] for a finding the operator acts on (HTML). */
  function advice(f) {
    var v = f.values, key = f.part + " " + f.code;
    if (f.part === "link") {
      if (f.code === "bluetooth_off") return [trh("Turn Bluetooth on, then test again"), trh("This roaster is linked by Bluetooth and it is off.")];
      if (f.code === "denied") return [trh("TilauScope needs permission to connect"), trh("Allow it to connect to Bluetooth devices, then try again.")];
      if (f.code === "not_found") return [trh("Switch the roaster on, close to you"), trh("Bluetooth works but the roaster did not answer. Close any other app, phone or tablet using it, then test again.")];
      if (f.code === "old_box") return [trh("Update the box, then test again"), trf("Your box runs version {0}. On newer Skywalker V1 roasters, versions before {1} can make the heat cut out.", v.box, v.needed)];
      if (f.code === "dropped") return [trh("Bring the roaster closer, then test again"), trh("The link was lost during the check. In a roast, the temperatures would stop.")];
      if (f.code === "burner_not_off") return [trh("Switch the roaster off now, then on again"), trh("It still reports heat after the order to stop heating. Do not roast until this check passes.")];
      return [trh("Switch the roaster off and on, then test again"), trh("The roaster did not answer in time, so TilauScope let go of it and sent nothing else.")];
    }
    if (f.code === "zeros") return [trh("Check the cable between the box and the roaster"), trh("The box answers but every temperature reads zero: no roaster behind it. The roaster must be on, and the cable of the box must carry power and data.")];
    if (key === "bt silent") return [trh("Check the bean probe and its cable"), trh("The roaster answers but no bean temperature comes.")];
    if (key === "et silent") return [trh("Check the drum probe and its cable"), trh("This roaster has a drum probe but no value came from it.")];
    if (f.code === "lost" || f.code === "some_lost") return [trh("Check the cable, or bring the roaster closer"), trf("Only {0} readings of {1} arrived: the curve would have holes.", v.got, v.expected)];
    if (f.code === "twin") return [trh("Check the cables of the two probes"), trh("Beans and drum always read the same: one probe is probably read twice.")];
    if (f.code === "no_rise") return [trh("Check that this probe is in place and connected"), trf("The other probe climbed with the heat, this one moved by {0}.", gap(v.rise))];
    if (f.code === "off_room") return [trh("Was the roaster used in the last hour?"), trf("If so, let it cool and test again. If not, this probe reads {0} away from the room temperature.", gap(v.off, true))];
    if (f.code === "apart") return [trh("Was the roaster used in the last hour?"), trf("If so, let it cool and test again. If not, one of the two probes is off: at rest, beans read {0} from the drum.", gap(v.off, true))];
    if (f.code === "not_reported") return [trh("Test again, and watch the value the roaster reports"), trh("You noticed the change but the roaster still reports the old level.")];
    if (f.part === "air" || f.part === "drum") return [trh("Switch the roaster off and on, then test again"), trh("The order went out but nothing changed for you. Heat was not tested: never heat without air and a turning drum.")];
    return [trh("Check that the burner is allowed to heat on the roaster"), trh("The burner was on for a minute and no temperature climbed.")];
  }

  // ── the screen ─────────────────────────────────────────────────────────
  // The last roast still cools the roaster: its link is the roast's until the roaster has stopped.
  function cooling() {
    return '<div class="ck"><div class="ck-left"><h1>' + trh("Check the roaster") + '</h1><div class="ck-pill warn"><span class="ck-dot pulse" style="background:var(--yellow)"></span><span><b>' + trh("Cooling the last roast") + "</b><small>" +
      trh("Burner off. The roaster cools the beans, then stops by itself.") + '</small></span></div><div class="ck-temps"><div class="ck-trow"><span>' + trh("Beans") + '</span><b class="num" style="font-size:44px;color:var(--blue)">' + temp(link.bt) + "</b></div></div></div>" +
      '<div class="ck-right"><div class="ck-card warn"><div style="display:flex;align-items:center;gap:12px">' + CLOCK + "<b>" + trh("The roaster is still cooling the last roast") + "</b></div><small>" +
      trh("To roast back to back, start the next roast from the roast screen: the preheat starts from where the roaster is. Otherwise the check starts by itself once the roaster has stopped.") + "</small></div></div></div>";
  }

  /** Only what changed is written again: a drum redrawn each second would never finish a turn. */
  function put(el, html) { if (el.kept !== html) { el.kept = html; el.innerHTML = html; } }

  function draw() {
    if (!box || heldWhilePressed(box, draw)) return;
    if (waiting) { box.innerHTML = cooling(); return; }
    if (!view) { box.innerHTML = ""; return; }
    var stage = box.querySelector(".rc-stage");
    if (!stage) {
      box.innerHTML = '<div class="rc"><div class="rc-stage"><div class="rc-draw"></div><div class="rc-zones"></div></div><div class="rc-side"></div></div>';
      stage = box.querySelector(".rc-stage");
    }
    var states = {}, zones = "";
    parts().forEach(function (p) {
      var z = zone(p), at = PARTS[p];
      if (away) z = ["idle", "–"];
      states[p] = z[0];
      zones += '<button class="rc-z ' + z[0] + (p === "bt" || p === "et" ? " " + p : "") + (picked === p && ended() ? " touched" : "") + '" data-part="' + p + '"' + (ended() && !away ? "" : " disabled") + ' style="' + (at[1] ? "right" : "left") + ":3%;top:" + ROWS[at[2]] + '">' +
        '<span class="n"><span>' + esc(at[0]) + "</span>" + mark(z[0]) + '</span><span class="v num">' + z[1] + "</span></button>";
    });
    put(stage.firstChild, drawing(states));
    put(stage.lastChild, zones);
    put(box.querySelector(".rc-side"), side());
    stage.querySelectorAll("[data-part]").forEach(function (b) { b.onclick = function () { picked = picked === b.dataset.part ? "" : b.dataset.part; draw(); }; });
    var on = function (id, fn) { var el = document.getElementById(id); if (el) el.onclick = fn; };
    on("ck-again", start);
    on("ck-how", function () { send("open_box_help"); });
    on("ck-share", function () { send("check_share", view.report); });
    on("ck-result", function () { picked = ""; draw(); });
    on("ck-yes", function () { send("check_answer", "yes"); });
    on("ck-no", function () { send("check_answer", "no"); });
    on("ck-skip", function () { send("check_heat", "skip"); });
    on("ck-warm", function () { send("check_heat", "yes"); });
    on("ck-stop", stop);
  }

  function stop() { send("link_disconnect"); }
  function changed() { if (Check.onChange) Check.onChange(); }
  function start() {
    view = null; link = {}; picked = ""; waiting = away = false;
    send("check_start", JSON.stringify({ machine: machine, name: roaster.name || "" }));
    send("link_connect", roaster.address);
    draw(); changed();
  }

  // The session runs the check on the link's states; here, only the wait for a roaster still cooling.
  window.onLink = function (d) {
    if (!box) return;
    if (waiting && d.state === "idle") { start(); return; } // the roaster has stopped: the check now
    link = d;
    if (d.state === "cooling" || waiting) { waiting = d.state === "cooling"; draw(); }
  };

  // Out of sight, the app lets the roaster go; its session may not be there to say so.
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden || !box || waiting || !view || ended()) return;
    stop(); away = true; draw();
  });

  return {
    onChange: null,
    open: function (container, chosen, key) { box = container; box.innerHTML = ""; roaster = chosen; machine = key; start(); },
    close: function () { if (box) stop(); box = null; },
    /** True when the reply was the check's. Without an answer from the session, nothing is left heating. */
    reply: function (method, d) {
      if (method.indexOf("check_") !== 0) return false;
      if (!box) return true;
      if (!d) { stop(); return true; }
      if (!d.reply || away) return true;
      view = d.reply; draw(); changed();
      return true;
    },
    /** To its end with nothing broken: a doubt or an untested heat does not hold the setup. */
    passed: function () { return ended() && !away && !view.stopped && view.outcome !== "bad"; }
  };
})();
