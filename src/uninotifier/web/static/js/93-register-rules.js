// Register for me: the rules that must hold (never a day, a time kept free, wishes made firm), the wishes about waits
// and teachers, and a live count of the weeks that fit. The other questions are in 90-register.js.
"use strict";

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
    el.addEventListener("change", () => set(el.value));
    return el;
  };
  const full = (p.free || []).length >= 6;
  return h("div", { class: "reg-free" },
    (p.free || []).map((x, i) => h("div", { class: "reg-free-item" },
      h("span", { dir: "auto", text: `${days[x.day] || x.day} \u2066${x.from}–${x.to}\u2069` }),
      h("button", { type: "button", class: "mini-btn", "aria-label": t("regRemove"), onClick: () => { p.free.splice(i, 1); render(); }, text: "×" }))),
    full ? null : h("div", { class: "reg-free-add" },
      select(f.day, REG_ORDER.map((d) => [d, days[d]]), (v) => { f.day = v; }, t("regFreeDay")),
      select(f.from, REG_TIMES.map((x) => [x, x]), (v) => { f.from = v; }, t("regFreeFrom")),
      select(f.to, REG_TIMES.map((x) => [x, x]), (v) => { f.to = v; }, t("regFreeTo")),
      h("button", { type: "button", class: "mini-btn", disabled: !(f.from < f.to) || null, onClick: () => {
        if (!(f.from < f.to)) return;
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
