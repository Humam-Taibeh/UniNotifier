// Register for me: the hours the term allows, the rules that must hold (never a day, a time kept free, wishes made
// firm), the wishes about waits and teachers, a live count of the weeks that fit, and what a look found about your
// hours (short, more than chosen, the rule to let go of). The other questions are in 90-register.js.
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

function regStepper(value, min, max, set, label, text) {
  return h("div", { class: "reg-stepper" },
    h("button", { type: "button", class: "mini-btn", "aria-label": "−", disabled: value <= min || null, onClick: () => { set(value - 1); render(); }, text: "−" }),
    h("strong", { class: "num", "aria-label": label, text }),
    h("button", { type: "button", class: "mini-btn", "aria-label": "+", disabled: value >= max || null, onClick: () => { set(value + 1); render(); }, text: "+" }));
}

function regStartHours(d) {
  /* The hours a first choice starts with: 12 to 18, never past what the term allows. */
  const most = Math.min(18, ((d && d.hours_rule) || {}).most || 18);
  return [Math.min(12, most), most];
}

const REG_SIDES = { prefer_days: ["avoid_days", "never_days"], avoid_days: ["prefer_days"], never_days: ["prefer_days"] };

function regOneSide(p, key, day, set) {
  /* A day is wanted or skipped, never both: choosing it on one side takes it off the other. */
  set.add(day);
  (REG_SIDES[key] || []).forEach((other) => { p[other] = (p[other] || []).filter((x) => x !== day); });
}

function regTimesClash(p) {
  /* The first start is not before the last end: no lecture fits. In minutes: a saved "9:30" is not after "12:30". */
  const minutes = (x) => { const [hh, mm] = String(x).split(":").map(Number); return hh * 60 + (mm || 0); };
  return !!(p.earliest && p.latest && minutes(p.earliest) >= minutes(p.latest));
}

function regHoursNote(d, n) {
  /* Under the hours: the term (the study plan's guess) and its rule, or the portal's own limits once a look read them.
     Past the rule a warning: the term is a guess and the rules cannot see your CGPA, so only the portal's most (or 21)
     is refused on saving; under the least a warning too. */
  const r = d.hours_rule;
  if (!r) return null;
  const rule = r.why === "portal" ? t("regHoursPortal", { a: hours(r.least), n: hours(r.most) })
    : r.why === "top" ? t(r.kind === "summer" ? "regHoursSummerTop" : "regHoursTop", { n: hours(r.most) })
    : r.why === "summer" ? t("regHoursSummer") : r.why === "regular" ? t("regHoursRegular") : t("regHoursUnknown");
  const warn = n > r.hard ? t("regHoursOver", { n: hours(r.hard) })
    : n > r.most ? t(r.kind !== "summer" ? "regHoursBendRegular" : r.why === "top" ? "regHoursBendLastSummer" : "regHoursBendSummer", { n: hours(n) })
    : n < r.least ? t("regHoursLow", { n: hours(r.least) }) : "";
  return h("div", { class: "reg-hours-rule" },
    h("p", { class: "muted small", dir: "auto", text: (r.term && r.why !== "portal" ? termName(r.term) + " · " : "") + rule }),
    warn ? h("p", { class: "reg-waits", role: "status", dir: "auto", text: warn }) : null);
}

function regLookNotes(look) {
  /* Above the options: nothing fits, or even the best week is short of the hours you asked for; you hold more than you
     chose (nothing you hold is dropped for you); and the one rule to let go of for a week that does work. */
  const opts = (look.options || []).filter((o) => !o.waits || o.custom), help = look.help || [];   // a week to wait for is not one that fits
  const none = !opts.length && look.state !== "unconfirmed";
  const asked = look.asked || [], best = opts.find((o) => !o.custom), short = best && best.asked;    // a week of yours comes first
  const value = (v) => (/^\d+:\d{2}$/.test(String(v)) ? `⁦${v}⁩` : v);
  const kids = [none ? h("strong", { text: t("regNothing") }) : null,
    short ? h("strong", { dir: "auto", text: t("regShortAll", { n: hours(best.hours), m: hours(best.asked) }) }) : null,
    look.over && asked[1] ? h("p", { class: "reg-waits", dir: "auto", text: t("regOver", { n: hours(look.over), m: hours(asked[1]) }) }) : null,
    help.length ? h("p", { class: "muted", text: t("regTry") }) : null,
    ...help.map((x) => h("div", { class: "reg-option" }, h("span", { dir: "auto",
      text: x.key ? t("regHelpGives", { x: t("regHelp_" + x.key, { x: value(x.x) }), n: hours(x.hours) }) : x.text }), regGrid(x.grid))),
    ...(none ? look.missing || [] : []).map((m) => h("p", { class: "muted small", dir: "auto", text: `${m.want}: ${m.reason}` }))].filter(Boolean);
  return kids.length ? card({ class: "card padded reg-notes" }, kids) : null;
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
  if (regTimesClash(g.prefs)) return h("p", { class: "reg-fit warn", role: "status", dir: "auto", text: t("regTimesClash") });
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
  const text = f.kept ? t("regFitKept") : f.fits >= f.most ? t("regFitMany", { n: f.most }) : f.fits === 1 ? t("regFitOne") : f.fits ? t("regFitN", { n: f.fits })
    : f.close ? t("regFitClose", { n: f.close }) : t("regFitNone");
  return h("p", { class: "reg-fit" + (f.fits ? " ok" : " warn"), dir: "auto", text });
}
