// Register for me: the rules that must hold (never a day, a time kept free, wishes made firm), the wishes about waits
// and teachers, and a live count of the weeks that fit. The other questions are in 90-register.js.
"use strict";

/* The planner's sentences about a rule (regplanner._measure and firm_reason), each as its own pattern: on the Arabic
   app they are said in Arabic, never mixed into the page in English. A sentence no pattern knows stays as it is. */
const REG_RULE_WORDS = [
  [/^(\w{3}) has a (\d+:\d{2}) break, and you asked for no breaks$/, "regVNoBreak", ["d", "x"]],
  [/^(\w{3}) has a (\d+:\d{2}) wait, more than (\d+:\d{2})$/, "regVWait", ["d", "x", "y"]],
  [/^(\w{3}) starts (\d+:\d{2}), before (\d+:\d{2})$/, "regVStart", ["d", "x", "y"]],
  [/^(\w{3}) ends (\d+:\d{2}), after (\d+:\d{2})$/, "regVEnd", ["d", "x", "y"]],
  [/^on campus on (\w{3})$/, "regVDay", ["d"]],
  [/^(\d+) days on campus, more than (\d+)$/, "regVDays", ["x", "y"]],
  [/^(.+) section (\S+) is taught by (.+)$/, "regVTeacher", ["c", "s", "p"]],
  [/^it is on (\w{3}), a day you never come$/, "regFNever", ["d"]],
  [/^it is on (\w{3}), a day you made a must to skip$/, "regFSkip", ["d"]],
  [/^it starts (\d+:\d{2}), before (\d+:\d{2}), a must of yours$/, "regFStart", ["x", "y"]],
  [/^it ends (\d+:\d{2}), after (\d+:\d{2}), a must of yours$/, "regFEnd", ["x", "y"]],
  [/^it takes (\w{3}) (\d+:\d{2})-(\d+:\d{2}), a time you keep free$/, "regFFree", ["d", "x", "y"]],
  [/^(.+) is taken instead of a course you chose$/, "regVInstead", ["c"]],            // autoregister.bends (the yes card)
  [/^(.+) is not in it \((.*)\)$/, "regVMissing", ["c", "r"]],
];

function regRuleWords(text) {
  if (prefs.lang !== "ar" || !text) return text || "";
  const days = REG_DAYS.ar;
  for (const [pattern, key, names] of REG_RULE_WORDS) {
    const m = String(text).match(pattern);
    if (!m) continue;
    const values = {};
    names.forEach((n, i) => { const v = m[i + 1]; values[n] = n === "d" ? days[v] || v : /^\d+:\d{2}$/.test(v) ? `⁦${v}⁩` : v; });
    return t(key, values);
  }
  return text;
}

function regFirmToggle(p, keys, label, info) {
  /* A wish made firm: never broken by a new section (a section you hold stays until you change it). */
  const on = keys.every((k) => (p.firm || []).includes(k));
  return regLine(label, info, h("button", { type: "button", role: "switch", class: "switch" + (on ? " on" : ""), "aria-checked": String(on), "aria-label": label,
    onClick: () => { const set = new Set(p.firm || []); keys.forEach((k) => (on ? set.delete(k) : set.add(k))); p.firm = [...set]; render(); } },
    h("span", { class: "knob", "aria-hidden": "true" })));
}

function regFreeTimes(p) {
  /* Times kept free of any class: a list, and a row to add one (a day, from, to). */
  const days = REG_DAYS[prefs.lang] || REG_DAYS.en;
  reg.freeNew = reg.freeNew || { day: "Mon", from: "12:30", to: "14:00" };
  const f = reg.freeNew;
  const select = (value, options, set, label) => {
    const el = h("select", { class: "field reg-mini-select", "aria-label": label }, options.map(([v, text]) => h("option", { value: v, text, selected: v === value || null })));
    el.addEventListener("change", () => { set(el.value); render(); });       // Add follows at once: off while "to" is not after "from"
    return el;
  };
  const full = (p.free || []).length >= 6;
  const can = f.from < f.to && !(p.free || []).some((x) => x.day === f.day && x.from === f.from && x.to === f.to);   // a time once
  return h("div", { class: "reg-free" },
    (p.free || []).map((x, i) => h("div", { class: "reg-free-item" },
      h("span", { dir: "auto", text: `${days[x.day] || x.day} \u2066${x.from}–${x.to}\u2069` }),
      h("button", { type: "button", class: "mini-btn", "aria-label": t("regRemove"), onClick: () => { p.free.splice(i, 1); render(); }, text: "×" }))),
    full ? null : h("div", { class: "reg-free-add" },
      select(f.day, REG_ORDER.map((d) => [d, days[d]]), (v) => { f.day = v; }, t("regFreeDay")),
      select(f.from, REG_TIMES.map((x) => [x, x]), (v) => { f.from = v; }, t("regFreeFrom")),
      select(f.to, REG_TIMES.map((x) => [x, x]), (v) => { f.to = v; }, t("regFreeTo")),
      h("button", { type: "button", class: "mini-btn", disabled: !can || null, onClick: () => {
        if (!can) return;
        p.free = [...(p.free || []), { day: f.day, from: f.from, to: f.to }]; render(); }, text: t("regAdd1") })));
}

function regTeachers(d, p) {
  /* The teachers of the courses the last look read, to avoid: a wish, broken only when nothing else fits. */
  const names = [...new Set(((d.look && d.look.catalog) || []).flatMap((c) => (c.sections || []).map((s) => (s.teacher || "").trim())).filter(Boolean))].sort();
  const chosen = new Set(p.avoid_teachers || []);
  if (!names.length && !chosen.size) return h("p", { class: "muted small", text: t("regNoTeachers") });
  return h("div", { class: "chips reg-days reg-teachers" }, [...new Set([...chosen, ...names])].map((name) => h("button", { type: "button",
    class: "chip" + (chosen.has(name) ? " on" : ""), "aria-pressed": String(chosen.has(name)), dir: "auto",
    onClick: () => { chosen.has(name) ? chosen.delete(name) : chosen.add(name); p.avoid_teachers = [...chosen].slice(0, 10); render(); }, text: name })));
}

function regRulesBody(d, g) {
  const p = g.prefs;
  p.never_days = p.never_days || []; p.free = p.free || []; p.firm = p.firm || []; p.avoid_teachers = p.avoid_teachers || [];
  return [
    card({ class: "card padded reg-lines" }, regLine(t("regNever"), "regNever"), regChips("never_days", p, t("regNoDay"))),
    card({ class: "card padded reg-lines" }, regLine(t("regKeepFree"), "regKeepFree"), regFreeTimes(p)),
    card({ class: "card padded reg-lines" }, regLine(t("regMaxGap"), "regMaxGap"),
      segmented(t("regMaxGap"), [["", t("regLetApp")], ["0", t("regNoBreaks")], ["90", "1:30"], ["180", "3:00"]],
        p.max_gap != null ? String(p.max_gap) : "", (v) => { p.max_gap = v === "" ? null : Number(v); render(); })),
    card({ class: "card padded reg-lines" }, regLine(t("regAvoidTeachers"), "regAvoidTeachers"), regTeachers(d, p)),
    card({ class: "card padded reg-lines" },
      regFirmToggle(p, ["earliest", "latest"], t("regFirmTimes"), "regFirmTimes"),
      regFirmToggle(p, ["max_days", "avoid_days"], t("regFirmDays"), "regFirmDays"),
      regFirmToggle(p, ["max_gap"], t("regFirmGap"), "regFirmGap"))];
}

function regFitLine(d, g) {
  /* How many weeks fit the choices on the page right now, from the last look: asked again a moment after a change. */
  if (!d.look || !(d.look.catalog || []).length) return null;
  const key = JSON.stringify(g);
  if (key !== reg.fitKey) {
    reg.fitKey = key;
    clearTimeout(reg.fitTimer);
    reg.fitTimer = setTimeout(async () => {
      try {
        const res = await post("/api/register", { action: "count", goal: g });
        reg.fit = res.ok ? res.body : { error: (res.body && res.body.error) || "" };
      } catch (e) { reg.fit = null; }
      if (app.tab === "register" && reg.tab === "choices" && !typing()) render();
    }, 600);
  }
  const f = reg.fit;
  if (!f || f.fits === null || f.fits === undefined) return h("p", { class: "muted small reg-fit", text: f && f.error ? f.error : t("regFitCounting") });
  const text = f.fits >= f.most ? t("regFitMany", { n: f.most }) : f.fits === 1 ? t("regFitOne") : f.fits ? t("regFitN", { n: f.fits })
    : f.close ? t("regFitClose", { n: f.close }) : t("regFitNone");
  return h("p", { class: "reg-fit" + (f.fits ? " ok" : " warn"), dir: "auto", text });
}
