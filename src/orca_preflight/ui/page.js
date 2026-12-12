(function () {
  "use strict";
  var LEVELS = ["standard", "hq", "uhq"];
  var SEVERITIES = ["blocking", "advised", "info"];
  var S = { ui: {}, level: "standard", profiles: [], analysis: null, stale: false, busy: false,
            selected: {}, tab: "check", rules: null, edits: {}, errors: {},
            standby: [], catalog: null, form: null, formErrors: {}, adding: false };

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
    $("add-setting").textContent = "+ " + t("btn_add_setting");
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
    var head = el("div", { cls: "title", text: title });
    if (f.custom) head.appendChild(el("span", { cls: "badge", text: t("badge_custom") }));
    return el("div", { cls: "finding" }, [box || el("span"), head].concat(changes).concat([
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
    if (!EDITABLE[row.kind]) {
      var b = row.levels[lv];
      td.textContent = !b ? "—" : row.custom ? enumText(row, b) : (b.propose ? "→ " + b.propose : "✓");
      return td;
    }
    // Multiples de buse : la règle stocke le multiple ; la 2e ligne permet de saisir la hauteur en mm, l'autre suit.
    if (part === "mm") td.appendChild(boundInputs(row, lv, S.rules.nozzle, 1000, " mm"));
    else td.appendChild(boundInputs(row, lv, 1, 1000));
    if (part === "ratio") return td;
    var err = errorFor(row.rule_id + "/" + lv);
    if (err) td.appendChild(el("span", { cls: "err", text: err }));
    return td;
  }

  function valueLabel(row, v) {
    var vals = row.values || [];
    for (var i = 0; i < vals.length; i++) if (vals[i].value === v) return vals[i].label;
    return v;
  }
  function enumText(row, b) {
    if (b.expect != null) return "= " + valueLabel(row, b.expect);
    if (b.propose != null) return (b.avoid || []).map(function (v) { return "≠ " + valueLabel(row, v); }).join(" ") +
      " → " + valueLabel(row, b.propose);
    return "✓";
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
      if (row.custom) label.appendChild(el("span", { cls: "badge", text: t("badge_custom") }));
      if (row.standby) label.appendChild(el("div", { cls: "standby", text: t("standby_state") }));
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
      on.disabled = !!row.standby;   // en veille : seul le bouton de réactivation la rallume
      var reset = (row.modified || S.edits[row.rule_id]) ? el("button", { cls: "icon", title: t("btn_reset_rule"), text: "↺",
        onclick: function () {
          if (S.edits[row.rule_id]) { delete S.edits[row.rule_id]; renderRules(); }
          else send({ cmd: "rules_reset", profile_id: r.profile_id, rule_id: row.rule_id });
        } }) : null;
      if (row.custom) reset = customActions(row, reset);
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
    if (S.adding) { S.adding = false; S.form = null; renderForm(); }
    setStandby(m.standby);
    renderRules();
  }

  // ------------------------------------------------------------------ règles perso
  function customActions(row, reset) {
    var key = row.key, pid = S.rules.profile_id;
    var box = el("span", { cls: "actions" }, [reset]);
    if (row.standby) {
      box.appendChild(el("button", { text: t("btn_reactivate"), onclick: function () {
        send({ cmd: "custom_reactivate", key: key, profile_id: pid }); } }));
    }
    box.appendChild(el("button", { text: t("btn_delete"), onclick: function () {
      if (window.confirm(t("delete_confirm", { label: row.label }))) send({ cmd: "custom_delete", key: key, profile_id: pid });
    } }));
    if (row.standby && S.standby.some(function (s) { return s.key === key; })) {
      box.appendChild(el("button", { text: t("btn_ack"), onclick: function () {
        send({ cmd: "custom_ack", key: key, profile_id: pid }); } }));
    }
    return box;
  }

  function setStandby(list) {
    if (list) S.standby = list;
    ["standby-check", "standby-rules"].forEach(function (id) {
      var b = $(id); b.innerHTML = ""; b.hidden = !S.standby.length;
      if (!S.standby.length) return;
      b.appendChild(el("span", { text: t("standby_banner", { n: S.standby.length,
        labels: S.standby.map(function (s) { return s.label; }).join(", ") }) }));
      if (id === "standby-check") b.appendChild(el("button", { text: t("standby_open"), onclick: function () { switchTab("rules"); } }));
    });
  }

  function formSetting() {
    var f = S.form, page = S.catalog && S.catalog.pages[f.page];
    if (!page) return null;
    for (var i = 0; i < page.settings.length; i++) if (page.settings[i].key === f.key) return page.settings[i];
    return null;
  }
  function formLine(label, children, errKey) {
    var line = el("div", { cls: "line" }, [el("span", { cls: "muted", text: label })].concat(children));
    var err = errKey && S.formErrors[errKey];
    return err ? el("div", {}, [line, el("span", { cls: "err", text: err })]) : line;
  }
  function numInput(field, placeholder) {
    var i = el("input", { type: "number", step: "any", placeholder: placeholder, onchange: function (e) {
      S.form[field] = e.target.value === "" ? null : Number(e.target.value); } });
    if (S.form[field] != null) i.value = String(S.form[field]);
    return i;
  }
  function valueSelect(setting, field) {
    var sel = el("select", { onchange: function (e) { S.form[field] = e.target.value; } });
    setting.values.forEach(function (v) { sel.appendChild(el("option", { value: v.value, text: v.label })); });
    if (S.form[field] == null) S.form[field] = setting.values.length ? setting.values[0].value : null;
    sel.value = S.form[field];
    return sel;
  }

  function renderForm() {
    var box = $("custom-form"), f = S.form;
    box.innerHTML = ""; box.hidden = !f;
    $("add-setting").disabled = !!f;
    if (!f) return;
    if (!S.catalog) { box.appendChild(el("p", { cls: "muted", text: t("analyzing") })); return; }
    var pages = el("select", { onchange: function (e) { f.page = Number(e.target.value); f.key = null; f.value = null; f.propose = null; renderForm(); } });
    S.catalog.pages.forEach(function (p, i) {
      pages.appendChild(el("option", { value: String(i), text: t(p.target === "process" ? "target_process" : "target_filament") + " › " + p.label }));
    });
    pages.value = String(f.page);
    var page = S.catalog.pages[f.page];
    if (!f.key && page.settings.length) f.key = page.settings[0].key;
    var settings = el("select", { onchange: function (e) { f.key = e.target.value; f.value = null; f.propose = null; renderForm(); } });
    var groups = {};
    page.settings.forEach(function (s) {
      var g = s.group || "";
      if (!groups[g]) { groups[g] = el("optgroup", { label: g || page.label }); settings.appendChild(groups[g]); }
      groups[g].appendChild(el("option", { value: s.key, text: s.label }));
    });
    settings.value = f.key;
    var setting = formSetting();
    box.appendChild(formLine(t("form_tab"), [pages]));
    box.appendChild(formLine(t("form_setting"), [settings], "key"));
    var boxes = S.catalog.groups.map(function (g) {
      var c = el("input", { type: "checkbox", onchange: function (e) {
        f.groups[g.id] = e.target.checked;
        if (e.target.checked) g.children.forEach(function (ch) { f.groups[ch] = true; });   // PLA coche PLA Silk
        renderForm();
      } });
      c.checked = !!f.groups[g.id];
      return el("label", {}, [c, " " + g.label]);
    });
    box.appendChild(formLine(t("form_filaments"), [el("span", { cls: "groups" }, boxes)], "groups"));
    if (setting && (setting.type === "enum" || setting.type === "bool")) {
      if (f.kind === "range") f.kind = "enum_expect";
      var kind = el("select", { onchange: function (e) { f.kind = e.target.value; renderForm(); } });
      ["enum_expect", "enum_avoid"].forEach(function (k) { kind.appendChild(el("option", { value: k, text: t("kind_" + k) })); });
      kind.value = f.kind;
      box.appendChild(formLine(t("form_check"), [kind, valueSelect(setting, "value")], "value"));
      if (f.kind === "enum_avoid") box.appendChild(formLine(t("propose_instead"), [valueSelect(setting, "propose")]));
    } else if (setting) {
      f.kind = "range";
      var unit = setting.type === "percent" ? "%" : (setting.unit || "");
      box.appendChild(formLine(t("form_check"), [el("span", { text: t("col_min") }), numInput("min", "≥"),
        el("span", { text: t("col_max") }), numInput("max", "≤"), el("span", { cls: "muted", text: unit })], "bounds"));
    }
    var sev = el("select", { onchange: function (e) { f.severity = e.target.value; } });
    SEVERITIES.forEach(function (s) { sev.appendChild(el("option", { value: s, text: t("sev_" + s) })); });
    sev.value = f.severity;
    box.appendChild(formLine(t("col_severity"), [sev], "severity"));
    var kindErr = S.formErrors.kind;
    if (kindErr) box.appendChild(el("span", { cls: "err", text: kindErr }));
    var add = el("button", { cls: "primary", text: t("btn_add"), onclick: submitForm });
    add.disabled = !setting;
    box.appendChild(el("div", { cls: "footer" }, [
      el("button", { text: t("btn_cancel"), onclick: function () { S.form = null; S.formErrors = {}; renderForm(); } }), add]));
  }

  function submitForm() {
    var f = S.form, bounds = {};
    if (f.kind === "range") {
      if (f.min != null) bounds.min = f.min;
      if (f.max != null) bounds.max = f.max;
    } else if (f.kind === "enum_expect") bounds.expect = f.value;
    else { bounds.avoid = [f.value]; bounds.propose = f.propose; }
    var groups = Object.keys(f.groups).filter(function (g) { return f.groups[g]; });
    S.formErrors = {}; S.adding = true;
    send({ cmd: "custom_add", key: f.key, kind: f.kind, groups: groups, bounds: bounds, severity: f.severity });
  }

  // ------------------------------------------------------------------ messages
  function onMessage(m) {
    if (typeof m === "string") { try { m = JSON.parse(m); } catch (e) { return; } }
    if (!m || !m.cmd) return;
    switch (m.cmd) {
      case "state":
        S.ui = m.ui; S.level = m.level; S.profiles = m.profiles; renderStatic(); renderAnalysis(); setStandby(m.standby); break;
      case "analysis": status(""); setStandby(m.standby); onAnalysis(m); break;
      case "catalog": S.catalog = m; renderForm(); break;
      case "custom_error": S.adding = false; S.formErrors = m.errors; renderForm(); break;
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
  // Orca 2.5.3 n'émet aucun événement quand une valeur de preset change : on sonde.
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
  $("add-setting").addEventListener("click", function () {
    S.form = { page: 0, key: null, groups: {}, kind: "range", min: null, max: null, value: null, propose: null,
               severity: "advised" };
    S.formErrors = {}; S.catalog = null; renderForm();
    send({ cmd: "catalog_get" });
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
