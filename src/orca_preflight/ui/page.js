(function () {
  "use strict";
  var LEVELS = ["standard", "hq", "uhq"];
  var SEVERITIES = ["blocking", "advised", "info"];
  var S = { ui: {}, level: "standard", profiles: [], analysis: null, stale: false, busy: false,
            selected: {}, tab: "check", rules: null, edits: {}, errors: {} };

  function $(id) { return document.getElementById(id); }
  function el(tag, attrs, children) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === "text") e.textContent = attrs[k];
      else if (k === "cls") e.className = attrs[k];
      else if (k.slice(0, 2) === "on") e.addEventListener(k.slice(2), attrs[k]);
      else e.setAttribute(k, attrs[k]);
    });
    (children || []).forEach(function (c) { if (c) e.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
    return e;
  }
  function t(key, fmt) {
    var s = S.ui[key] || key;
    Object.keys(fmt || {}).forEach(function (k) { s = s.split("{" + k + "}").join(String(fmt[k])); });
    return s;
  }
  function num(x) {   // 2 décimales au plus, séparateur décimal de la langue
    return String(Math.round(x * 100) / 100).replace(/\./, t("decimal_sep"));
  }
  function send(o) { window.orca.postMessage(o); }
  function profileLabel(id) {
    for (var i = 0; i < S.profiles.length; i++) if (S.profiles[i].id === id) return S.profiles[i].label;
    return id;
  }
  function status(text, isError) {
    var s = $("status");
    s.hidden = !text; s.textContent = text || ""; s.className = "status" + (isError ? " error" : "");
  }

  // ------------------------------------------------------------------ sous-onglets
  function dirty() { return Object.keys(S.edits).length > 0; }
  function switchTab(tab) {
    if (tab === S.tab) return;
    if (S.tab === "rules" && dirty()) {
      if (!window.confirm(t("unsaved_confirm"))) return;
      S.edits = {}; S.errors = {};
    }
    S.tab = tab;
    $("tab-check").classList.toggle("active", tab === "check");
    $("tab-rules").classList.toggle("active", tab === "rules");
    $("pane-check").hidden = tab !== "check";
    $("pane-rules").hidden = tab !== "rules";
    if (tab === "rules") send({ cmd: "rules_get", profile_id: S.rules ? S.rules.profile_id : null });
  }

  // ------------------------------------------------------------------ onglet check
  function renderStatic() {
    $("tab-check").textContent = t("tab_check");
    $("tab-rules").textContent = t("tab_rules");
    $("level-label").textContent = t("level");
    $("analyze").textContent = t("btn_analyze");
    $("profile-label").textContent = t("rules_profile");
    $("reset-profile").textContent = t("btn_reset_profile");
    $("cancel").textContent = t("btn_cancel");
    $("save").textContent = t("btn_save");
    $("stale").textContent = t("stale");
    var lv = $("levels"); lv.innerHTML = "";
    LEVELS.forEach(function (l) {
      var input = el("input", { type: "radio", name: "level", value: l, onchange: function () {
        S.level = l; send({ cmd: "set_level", level: l });
      } });
      input.checked = S.level === l;
      lv.appendChild(el("label", {}, [input, " " + t("level_" + l)]));
    });
    var sel = $("profile"); sel.innerHTML = "";
    S.profiles.forEach(function (p) { sel.appendChild(el("option", { value: p.id, text: p.label })); });
    var head = $("rules-head"), sub = $("rules-subhead"); head.innerHTML = ""; sub.innerHTML = "";
    [[t("col_rule"), 2], [t("level_standard"), 1], [t("level_hq"), 1], [t("level_uhq"), 1],
     [t("col_severity"), 2], [t("col_enabled"), 2], ["", 2]]
      .forEach(function (h) { head.appendChild(el("th", { text: h[0], rowspan: String(h[1]) })); });
    LEVELS.forEach(function () {
      sub.appendChild(el("th", { cls: "lv sub muted" }, [el("span", { cls: "bound", text: t("col_min") }),
        el("span", { cls: "bound", text: t("col_max") })]));
    });
  }

  function selectedCount() {
    if (!S.analysis) return 0;
    return S.analysis.findings.filter(function (f) { return f.checkable && S.selected[f.id]; }).length;
  }
  function renderApply() {
    var n = selectedCount();
    $("apply").textContent = t("btn_apply") + " (" + n + ")";
    $("apply").disabled = n === 0 || S.stale || S.busy || !S.analysis;
    $("analyze").disabled = S.busy;
    $("stale").hidden = !S.stale;
  }

  function renderFinding(f) {
    var box = null;
    if (f.checkable) {
      box = el("input", { type: "checkbox", onchange: function (e) { S.selected[f.id] = e.target.checked; renderApply(); } });
      box.checked = !!S.selected[f.id];
    }
    var title = (f.object_name ? "[" + f.object_name + "] " : "") + (f.filament ? "[" + f.filament + "] " : "") + f.title;
    var changes = (f.changes || []).map(function (c) { return el("div", { cls: "change", title: c.key, text: c.text }); });
    return el("div", { cls: "finding" }, [box || el("span"), el("div", { cls: "title", text: title })].concat(changes).concat([
      f.reason ? el("div", { cls: "reason muted", text: f.reason }) : null,
      f.note ? el("div", { cls: "note muted", text: f.note }) : null]));
  }

  function renderAnalysis() {
    var a = S.analysis, box = $("findings"), hd = $("header");
    box.innerHTML = ""; hd.innerHTML = "";
    if (!a) return renderApply();
    hd.appendChild(el("div", { text: t("header_process", { name: a.header.process }) }));
    a.header.slots.forEach(function (s) {
      hd.appendChild(el("div", { text: t("header_slot", { slot: s.slot, name: s.name, profile: s.profile_label }) }));
    });
    if (!a.findings.length) box.appendChild(el("p", { text: t("no_findings") }));
    SEVERITIES.forEach(function (sev) {
      var items = a.findings.filter(function (f) { return f.severity === sev; });
      if (!items.length) return;
      var h = el("h3", {}, [el("span", { cls: "dot" }), t("sev_" + sev) + " (" + items.length + ")"]);
      var list = items.map(renderFinding);
      if (sev === "info") {
        box.appendChild(el("details", { cls: "group sev-info" }, [el("summary", {}, [h])].concat(list)));
      } else {
        box.appendChild(el("div", { cls: "group sev-" + sev }, [h].concat(list)));
      }
    });
    renderApply();
  }

  function onAnalysis(m) {
    S.analysis = m; S.stale = false; S.busy = false; S.selected = {};
    if (m.level) {
      S.level = m.level;
      document.querySelectorAll("input[name=level]").forEach(function (i) { i.checked = i.value === m.level; });
    }
    m.findings.forEach(function (f) { if (f.checkable && f.checked) S.selected[f.id] = true; });
    renderAnalysis();
  }

  function onApplyResult(m) {
    var r = $("result"); r.innerHTML = ""; r.hidden = false;
    r.appendChild(el("div", { text: t("apply_done", { n: m.applied.length }) }));
    if (m.failed.length) {
      r.appendChild(el("div", { cls: "err", text: t("apply_failed", { n: m.failed.length }) }));
      r.appendChild(el("ul", {}, m.failed.map(function (f) { return el("li", { title: f.key, text: f.text }); })));
    }
    if (m.warnings.length) r.appendChild(el("ul", {}, m.warnings.map(function (w) { return el("li", { text: w }); })));
  }

  // ------------------------------------------------------------------ onglet rules
  var EDITABLE = { range: true, nozzle_ratio: true, shell_thickness: true, shell_layers: true };

  function editOf(rid) { return S.edits[rid] || (S.edits[rid] = {}); }
  function cleanEdit(rid) { if (S.edits[rid] && !Object.keys(S.edits[rid]).length) delete S.edits[rid]; }
  function boundValue(row, lv, which) {
    var e = S.edits[row.rule_id];
    if (e && e.levels && e.levels[lv] && which in e.levels[lv]) return e.levels[lv][which];
    return (row.levels[lv] || {})[which];
  }
  function errorFor(cell) { return S.errors[S.rules.profile_id + "/" + cell]; }

  var STEP = 0.01;   // pas des boutons − / + (dans l'unité affichée)

  // Champs min et max d'une cellule ; valeur affichée = borne × scale (arrondie à 1/round), saisie ramenée à la borne.
  function boundInputs(row, lv, scale, round, suffix) {
    var line = el("div", { cls: scale === 1 ? "bounds" : "bounds mm" });
    ["min", "max"].forEach(function (which, i) {
      var v = boundValue(row, lv, which);
      var input = el("input", { type: "number", step: "0.01", min: "0", placeholder: which === "min" ? "≥" : "≤",
        onchange: function (e) {
          var ed = editOf(row.rule_id); ed.levels = ed.levels || {}; ed.levels[lv] = ed.levels[lv] || {};
          var x = e.target.value === "" ? null : Number(e.target.value);
          if (x !== null && scale !== 1) x = Math.round(x / scale * 1e6) / 1e6;
          if (x === ((row.levels[lv] || {})[which] == null ? null : row.levels[lv][which])) {
            delete ed.levels[lv][which];
            if (!Object.keys(ed.levels[lv]).length) delete ed.levels[lv];
            if (!Object.keys(ed.levels).length) delete ed.levels;
            cleanEdit(row.rule_id);
          } else ed.levels[lv][which] = x;
          renderRules();
        } });
      input.value = v == null ? "" : String(Math.round(v * scale * round) / round);
      if (errorFor(row.rule_id + "/" + lv)) input.classList.add("invalid");
      function nudge(dir) {
        var cur = input.value === "" ? 0 : Number(input.value);
        var x = Math.max(0, Math.round((cur + dir * STEP) * 100) / 100);
        input.value = String(x);
        input.dispatchEvent(new Event("change"));
      }
      line.appendChild(el("span", { cls: "stepper" }, [
        el("button", { cls: "step", type: "button", text: "−", onclick: function () { nudge(-1); } }),
        input,
        el("button", { cls: "step", type: "button", text: "+", onclick: function () { nudge(1); } })
      ]));
    });
    if (suffix) line.appendChild(document.createTextNode(suffix));
    return line;
  }

  // part : undefined = cellule unique ; "ratio" / "mm" = 1re / 2e ligne d'une règle en multiples de buse.
  function levelCell(row, lv, part) {
    var td = el("td", { cls: "lv" });
    if (row.kind === "model") { td.textContent = row.levels[lv] ? "✓" : "—"; return td; }
    if (!EDITABLE[row.kind]) { td.textContent = row.levels[lv] ? (row.levels[lv].propose ? "→ " + row.levels[lv].propose : "✓") : "—"; return td; }
    // Multiples de buse : la règle stocke le multiple ; la 2e ligne permet de saisir la hauteur en mm, l'autre suit.
    if (part === "mm") td.appendChild(boundInputs(row, lv, S.rules.nozzle, 1000, " mm"));
    else td.appendChild(boundInputs(row, lv, 1, 1000));
    if (part === "ratio") return td;
    var err = errorFor(row.rule_id + "/" + lv);
    if (err) td.appendChild(el("span", { cls: "err", text: err }));
    return td;
  }

  function renderRules() {
    var r = S.rules, body = $("rules-body");
    body.innerHTML = "";
    if (!r) return;
    $("profile").value = r.profile_id;
    $("rules-subhead").hidden = !r.rows.some(function (row) { return EDITABLE[row.kind]; });
    $("chain").textContent = r.chain.length > 1 ? t("rules_chain", { chain: r.chain.join(" → ") }) : "";
    r.rows.forEach(function (row) {
      var ed = S.edits[row.rule_id] || {};
      // Multiples de buse avec buse connue : deux lignes de tableau, chaque commentaire en face de ses champs.
      var split = row.kind === "nozzle_ratio" && !!S.rules.nozzle;
      var label = el("td", split ? { cls: "split-top" } : {}, [row.label]);
      if (row.modified || S.edits[row.rule_id]) label.appendChild(el("span", { cls: "mark", title: t("modified"), text: "✎" }));
      var inherited = row.inherited_from ? el("div", { cls: "muted", text: t("inherited_from", { profile: profileLabel(row.inherited_from) }) }) : null;
      var label2 = null;
      if (split) {
        label.appendChild(el("div", { cls: "muted hint", text: t("unit_nozzle_ratio_now", { nozzle: num(S.rules.nozzle) }) }));
        label2 = el("td", { cls: "split-bottom" }, [el("div", { cls: "muted hint", text: t("unit_of", { unit: "mm" }) }), inherited]);
      } else {
        if (row.unit) label.appendChild(el("div", { cls: "muted unit", text: row.kind !== "nozzle_ratio" ? t("unit_of", { unit: row.unit }) : row.unit }));
        if (inherited) label.appendChild(inherited);
      }
      var sev = el("select", { onchange: function (e) {
        var x = editOf(row.rule_id);
        if (e.target.value === row.severity) delete x.severity; else x.severity = e.target.value;
        cleanEdit(row.rule_id); renderRules();
      } });
      SEVERITIES.forEach(function (s) { sev.appendChild(el("option", { value: s, text: t("sev_" + s) })); });
      sev.value = ed.severity || row.severity;
      var on = el("input", { type: "checkbox", onchange: function (e) {
        var x = editOf(row.rule_id);
        if (e.target.checked === row.enabled) delete x.enabled; else x.enabled = e.target.checked;
        cleanEdit(row.rule_id); renderRules();
      } });
      on.checked = "enabled" in ed ? ed.enabled : row.enabled;
      var reset = (row.modified || S.edits[row.rule_id]) ? el("button", { cls: "icon", title: t("btn_reset_rule"), text: "↺",
        onclick: function () {
          if (S.edits[row.rule_id]) { delete S.edits[row.rule_id]; renderRules(); }
          else send({ cmd: "rules_reset", profile_id: r.profile_id, rule_id: row.rule_id });
        } }) : null;
      var span = split ? { rowspan: "2" } : {};   // gravité, activation, ↺ : sur les deux lignes
      var sevTd = el("td", span, [sev]);
      var sevErr = errorFor(row.rule_id + "/severity");
      if (sevErr) sevTd.appendChild(el("span", { cls: "err", text: sevErr }));
      var tail = [sevTd, el("td", span, [on]), el("td", span, [reset])];
      if (!split) {
        body.appendChild(el("tr", {}, [label].concat(LEVELS.map(function (lv) { return levelCell(row, lv); })).concat(tail)));
        return;
      }
      body.appendChild(el("tr", {}, [label].concat(LEVELS.map(function (lv) {
        var td = levelCell(row, lv, "ratio"); td.classList.add("split-top"); return td;
      })).concat(tail)));
      body.appendChild(el("tr", {}, [label2].concat(LEVELS.map(function (lv) {
        var td = levelCell(row, lv, "mm"); td.classList.add("split-bottom"); return td;
      }))));
    });
    $("legend").textContent = "✎ " + t("modified") + " · ↺ " + t("btn_reset_rule");
    $("save").disabled = !dirty();
    $("cancel").disabled = !dirty();
  }

  function onRules(m) {
    S.rules = m; S.edits = {}; S.errors = {};
    renderRules();
  }

  // ------------------------------------------------------------------ messages
  function onMessage(m) {
    if (typeof m === "string") { try { m = JSON.parse(m); } catch (e) { return; } }
    if (!m || !m.cmd) return;
    switch (m.cmd) {
      case "state":
        S.ui = m.ui; S.level = m.level; S.profiles = m.profiles; renderStatic(); renderAnalysis(); break;
      case "analysis": status(""); onAnalysis(m); break;
      case "apply_result":
        onApplyResult(m); S.busy = true; status(t("analyzing"));
        send({ cmd: "analyze", level: S.level }); break;
      case "stale": S.stale = true; S.busy = false; renderApply(); break;
      case "rules": onRules(m); break;
      case "rules_saved":
        $("rules-msg").hidden = false; $("rules-msg").textContent = t("rules_saved"); break;
      case "rules_error":
        S.errors = m.errors; $("rules-msg").hidden = false; $("rules-msg").textContent = t("rules_invalid"); renderRules(); break;
      case "error": S.busy = false; status(m.message, true); renderApply(); break;
    }
  }

  // ------------------------------------------------------------------ fraîcheur
  // Orca 2.5.3 n'émet aucun événement quand une valeur change dans Traitement ou Filament : on sonde.
  function pollFresh() {
    if (S.analysis && !S.stale && !S.busy && !document.hidden) send({ cmd: "check_fresh" });
  }
  setInterval(pollFresh, 2000);
  window.addEventListener("focus", pollFresh);
  document.addEventListener("visibilitychange", pollFresh);

  // ------------------------------------------------------------------ actions
  $("tab-check").addEventListener("click", function () { switchTab("check"); });
  $("tab-rules").addEventListener("click", function () { switchTab("rules"); });
  $("analyze").addEventListener("click", function () {
    S.busy = true; status(t("analyzing")); $("result").hidden = true; renderApply();
    send({ cmd: "analyze", level: S.level });
  });
  $("apply").addEventListener("click", function () {
    var ids = S.analysis.findings.filter(function (f) { return f.checkable && S.selected[f.id]; })
      .map(function (f) { return f.id; });
    S.busy = true; status(t("applying")); renderApply();
    send({ cmd: "apply", analysis_id: S.analysis.id, finding_ids: ids });
  });
  $("profile").addEventListener("change", function (e) {
    if (dirty() && !window.confirm(t("unsaved_confirm"))) { e.target.value = S.rules.profile_id; return; }
    $("rules-msg").hidden = true;
    send({ cmd: "rules_get", profile_id: e.target.value });
  });
  $("save").addEventListener("click", function () {
    $("rules-msg").hidden = true;
    send({ cmd: "rules_save", profile_id: S.rules.profile_id, changes: S.edits });
  });
  $("cancel").addEventListener("click", function () { S.edits = {}; S.errors = {}; $("rules-msg").hidden = true; renderRules(); });
  $("reset-profile").addEventListener("click", function () {
    S.edits = {}; send({ cmd: "rules_reset", profile_id: S.rules ? S.rules.profile_id : $("profile").value });
  });

  window.orca.onMessage(onMessage);
  send({ cmd: "init" });
})();
