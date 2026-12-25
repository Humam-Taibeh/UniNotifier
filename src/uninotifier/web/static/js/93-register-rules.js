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
  [/^its lab starts (\d+:\d{2}), before (\d+:\d{2}), the earliest you want a lab$/, "regFLabStart", ["x", "y"]],
  [/^its lab ends (\d+:\d{2}), after (\d+:\d{2}), the latest you want a lab$/, "regFLabEnd", ["x", "y"]],
  [/^it takes (\w{3}) (\d+:\d{2})-(\d+:\d{2}), a time you keep free$/, "regFFree", ["d", "x", "y"]],
  [/^it is taught by (.+), a teacher you made a must to avoid$/, "regFTeacher", ["p"]],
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
    h("button", { type: "button", class: "mini-btn", "aria-label": "−", disabled: value <= min || null, onClick: () => { set(value - 1); regRedraw(); }, text: "−" }),
    h("strong", { class: "num", "aria-label": label, text }),
    h("button", { type: "button", class: "mini-btn", "aria-label": "+", disabled: value >= max || null, onClick: () => { set(value + 1); regRedraw(); }, text: "+" }));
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

function regLabsClash(p) {
  /* The first lab time is not before the last: no lab fits (in minutes, as regTimesClash). */
  const minutes = (x) => { const [hh, mm] = String(x).split(":").map(Number); return hh * 60 + (mm || 0); };
  return !!(p.lab_from && p.lab_to && minutes(p.lab_from) >= minutes(p.lab_to));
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

function regFirmRow(p, keys, label, info) {
  /* A wish made firm: never broken by a new section (a section you hold stays until you change it). A row of its
     card with a switch, as Settings has. */
  const on = keys.every((k) => (p.firm || []).includes(k));
  return h("div", { class: "row reg-firm" }, rowText(label), infoButton(info),
    switchButton(on, label, false, () => { const set = new Set(p.firm || []); keys.forEach((k) => (on ? set.delete(k) : set.add(k))); p.firm = [...set]; regRedraw(); }));
}

function regFreeTimes(p) {
  /* Times kept free of any class: a list, and a row to add one (a day, from, to). */
  const days = REG_DAYS[prefs.lang] || REG_DAYS.en;
  reg.freeNew = reg.freeNew || { day: "Mon", from: "12:30", to: "14:00" };
  const f = reg.freeNew;
  const select = (value, options, set, label) => {
    const el = h("select", { class: "field reg-mini-select", "aria-label": label }, options.map(([v, text]) => h("option", { value: v, text, selected: v === value || null })));
    el.addEventListener("change", () => { set(el.value); regRedraw(); });       // Add follows at once: off while "to" is not after "from"
    return el;
  };
  const full = (p.free || []).length >= 6;
  const can = () => !!f.from && f.from < f.to && !(p.free || []).some((x) => x.day === f.day && x.from === f.from && x.to === f.to);   // a time once
  const add = h("button", { type: "button", class: "mini-btn", disabled: !can() || null, onClick: () => {
    if (!can()) return;
    p.free = [...(p.free || []), { day: f.day, from: f.from, to: f.to }];
    if (f.fromOther || f.toOther) reg.freeNew = null;                    // the slots are offered again
    regRedraw(); }, text: t("regAdd1") });
  const clock = (end, slots, label) => {      // a lecture slot, or "Another time": then the list gives way to the picker
    if (f[end + "Other"]) return regTimeInput(f[end], label, (v) => {
      f[end] = v || (end === "from" ? "12:30" : "14:00");
      if (!v) delete f[end + "Other"];                                   // cleared: back to the slots
      add.disabled = !can();
    });
    return select(f[end], [...slots.map((x) => [x, x]), ["other", t("regOtherTime")]],
      (v) => { if (v === "other") f[end + "Other"] = true; else f[end] = v; }, label);
  };
  return h("div", { class: "reg-free" },
    (p.free || []).map((x, i) => h("div", { class: "reg-free-item" },
      h("span", { dir: "auto", text: `${days[x.day] || x.day} \u2066${x.from}–${x.to}\u2069` }),
      h("button", { type: "button", class: "mini-btn", "aria-label": t("regRemove"), onClick: () => { p.free.splice(i, 1); regRedraw(); }, text: "×" }))),
    full ? null : h("div", { class: "reg-free-add" },
      select(f.day, REG_ORDER.map((d) => [d, days[d]]), (v) => { f.day = v; }, t("regFreeDay")),
      clock("from", REG_STARTS, t("regFreeFrom")),
      clock("to", REG_ENDS, t("regFreeTo")),
      add));
}

function regTeachers(d, p) {
  /* The teachers of the courses the last look read, to avoid: a wish, broken only when nothing else fits. */
  const names = [...new Set(((d.look && d.look.catalog) || []).flatMap((c) => (c.sections || []).map((s) => (s.teacher || "").trim())).filter(Boolean))].sort();
  const chosen = new Set(p.avoid_teachers || []);
  if (!names.length && !chosen.size) return h("p", { class: "muted small", text: t("regNoTeachers") });
  return h("div", { class: "chips reg-days reg-teachers" }, [...new Set([...chosen, ...names])].map((name) => h("button", { type: "button",
    class: "chip" + (chosen.has(name) ? " on" : ""), "aria-pressed": String(chosen.has(name)), dir: "auto",
    onClick: () => { chosen.has(name) ? chosen.delete(name) : chosen.add(name); p.avoid_teachers = [...chosen].slice(0, 10); regRedraw(); }, text: name })));
}

// ------------------------------------------------------------------ the Choices page: a list, each choice a sheet

function regRedraw() {
  /* A choice changed: the page behind (each row's value, the count of weeks) and the sheet it is changed in follow. */
  render();
  const picking = document.activeElement && document.activeElement.matches("#sheet input[type=time]");   // drawing would close it
  if (app.sheet && app.sheet.kind === "regpref" && !picking) renderSheet();
}

const REG_PREFS_EMPTY = { earliest: "", latest: "", max_days: null, style: "", avoid_days: [], prefer_days: [], never_days: [], free: [],
  max_gap: null, avoid_teachers: [], firm: [], lab_from: "", lab_to: "" };

function regGoalKey(g) {
  /* A goal as text, its missing choices filled in as the app's own: the same goal reads the same, however it was saved
     and in whatever order its lists were tapped (a course by its code alone: the name it is kept under may differ). */
  if (!g) return "";
  const p = { ...REG_PREFS_EMPTY, ...(g.prefs || {}) };
  const sorted = (xs) => [...(xs || [])].map((x) => (typeof x === "string" ? x : JSON.stringify(x))).sort();
  for (const k of ["avoid_days", "prefer_days", "never_days", "free", "avoid_teachers", "firm"]) p[k] = sorted(p[k]);
  return JSON.stringify({ ...g, prefs: p, wants: sorted((g.wants || []).map((w) => `${w.code}|${!!w.must}`)) });
}

function regGapText(v) {
  return v === 0 ? t("regNoBreaks") : `⁦${Math.floor(v / 60)}:${String(v % 60).padStart(2, "0")}⁩`;
}

function regCoursesEdit(d, g) {
  /* The app chooses, or you do: then every course you may take, a tick to want it and a star to make it a must. */
  const held = new Set(((d.look && d.look.held) || []).map((x) => x.code));      // registered on the portal now
  const list = (d.courses || []).map((c) => {
    const want = g.wants.find((w) => w.code === c.code);
    return h("div", { class: "reg-course" },
      h("button", { type: "button", class: "reg-tick" + (want ? " on" : ""), role: "checkbox", "aria-checked": String(!!want), "aria-label": c.name,
        onClick: () => { if (want) g.wants.splice(g.wants.indexOf(want), 1); else g.wants.push({ code: c.code, name: c.name, must: false }); regRedraw(); } },
        want ? icon("check", 16) : null),
      h("span", { class: "reg-name grow" }, h("strong", { dir: "auto", text: regName(c.code, inLang(c.name, c.name_ar || c.name)) }),
        h("span", { class: "muted small", text: [hours(c.hours), held.has(c.code) ? t("regYours") : ""].filter(Boolean).join(" · ") })),
      want ? h("button", { type: "button", class: "mini-btn" + (want.must ? " strong" : ""), "aria-pressed": String(want.must),
        onClick: () => { want.must = !want.must; regRedraw(); }, text: "★ " + t("regMust") }) : null);
  });
  return [h("div", { class: "stack", role: "radiogroup" },
      regChoice(t("regAuto"), "regAuto", g.pick_for_me, () => { g.pick_for_me = true; regRedraw(); }),
      regChoice(t("regMine"), "regMine", !g.pick_for_me, () => { g.pick_for_me = false; regRedraw(); })),
    !g.pick_for_me ? h("div", { class: "reg-courses" }, list.length ? list : h("p", { class: "empty", text: t("regNoCourses") })) : null];
}

function regPrefSpecs(d, g) {
  /* Each choice as a row of the page: its title, its note, what it is set to now (`set`: not left to the app) and
     its editor, drawn in a sheet. */
  const p = g.prefs, days = REG_DAYS[prefs.lang] || REG_DAYS.en, mine = t("regValApp");
  for (const [k, v] of Object.entries(REG_PREFS_EMPTY)) if (p[k] === undefined) p[k] = Array.isArray(v) ? [] : v;
  const sep = prefs.lang === "ar" ? "، " : ", ";
  const dayList = (xs) => REG_ORDER.filter((x) => xs.includes(x)).map((x) => days[x] || x).join(sep);
  const time = (x) => `⁦${x}⁩`;
  const musts = g.wants.filter((w) => w.must).length;
  const counted = !!(d.look && (d.look.catalog || []).length);      // then the count under the editor says it already
  const clash = () => (counted ? null : regTimesClash(p) ? h("p", { class: "reg-waits", role: "status", dir: "auto", text: t("regTimesClash") }) : null);
  const days_ = (key, title, info, none) => ({ title, info, set: p[key].length > 0, value: p[key].length ? dayList(p[key]) : none || mine,
    edit: () => [regChips(key, p, none)] });
  return {
    courses: { title: "reg1Title", info: "reg1Title", set: !g.pick_for_me,
      value: g.pick_for_me ? t("regAuto") : [countOf(g.wants.length, "course"), musts ? `★ ${musts}` : ""].filter(Boolean).join(" · "),
      edit: () => regCoursesEdit(d, g) },
    prefer_days: days_("prefer_days", "regRowLike", "reg2Title"),
    avoid_days: days_("avoid_days", "regRowSkip", "reg3Title"),
    never_days: days_("never_days", "regNever", "regNever", t("regNoDay")),
    max_days: { title: "regMaxDays", info: "regMaxDays", set: !!p.max_days, value: p.max_days ? countOf(p.max_days, "day") : mine,
      edit: () => [h("div", { class: "reg-line" }, h("span", { class: "reg-name", dir: "auto", text: t("regMaxDays") }),
        regStepper(p.max_days || 6, 1, 6, (v) => { p.max_days = v >= 6 ? null : v; }, t("regMaxDays"), p.max_days ? String(p.max_days) : t("regLetApp")))] },
    style: { title: "regStyle", info: "regStyle", set: !!p.style, value: p.style === "few" ? t("regStyleFew") : p.style === "light" ? t("regStyleLight") : mine,
      edit: () => [segmented(t("regStyle"), [["", t("regLetApp")], ["few", t("regStyleFew")], ["light", t("regStyleLight")]], p.style || "",
        (v) => { p.style = v; regRedraw(); })] },
    earliest: { title: "regFirst", info: "regFirst", set: !!p.earliest, warn: regTimesClash(p), value: p.earliest ? time(p.earliest) : mine,
      edit: () => [regTimeChips(p, "earliest"), clash()] },
    latest: { title: "regLast", info: "regLast", set: !!p.latest, warn: regTimesClash(p), value: p.latest ? time(p.latest) : mine,
      edit: () => [regTimeChips(p, "latest"), clash()] },
    lab_from: { title: "regLabFrom", info: "regLabFrom", set: !!p.lab_from, warn: regLabsClash(p), value: p.lab_from ? time(p.lab_from) : t("regNoLimit"),
      edit: () => [regTimeChips(p, "lab_from", t("regNoLimit")), regLabsClash(p) ? h("p", { class: "reg-waits", role: "status", dir: "auto", text: t("regLabsClash") }) : null] },
    lab_to: { title: "regLabTo", info: "regLabTo", set: !!p.lab_to, warn: regLabsClash(p), value: p.lab_to ? time(p.lab_to) : t("regNoLimit"),
      edit: () => [regTimeChips(p, "lab_to", t("regNoLimit")), regLabsClash(p) ? h("p", { class: "reg-waits", role: "status", dir: "auto", text: t("regLabsClash") }) : null] },
    free: { title: "regKeepFree", info: "regKeepFree", set: p.free.length > 0,
      value: p.free.length ? p.free.map((x) => `${days[x.day] || x.day} ${time(x.from + "–" + x.to)}`).join(sep) : t("regValNone"),
      edit: () => [regFreeTimes(p)] },
    max_gap: { title: "regMaxGap", info: "regMaxGap", set: p.max_gap != null, value: p.max_gap != null ? regGapText(p.max_gap) : mine,
      edit: () => [segmented(t("regMaxGap"), [["", t("regLetApp")], ["0", t("regNoBreaks")], ["90", "1:30"], ["180", "3:00"]],
        p.max_gap != null ? String(p.max_gap) : "", (v) => { p.max_gap = v === "" ? null : Number(v); regRedraw(); })] },
    teachers: { title: "regAvoidTeachers", info: "regAvoidTeachers", set: p.avoid_teachers.length > 0,
      value: p.avoid_teachers.length === 1 ? p.avoid_teachers[0] : p.avoid_teachers.length ? t("regNTeachers", { n: p.avoid_teachers.length }) : t("regValNone"),
      edit: () => [regTeachers(d, p)] },
  };
}

function sheetRegPref(s) {
  /* One choice changed in a sheet: its note, its editor, how many weeks fit now, and Done. What you change is your
     draft at once (the page behind follows); Save on the page keeps it. */
  const d = app.register;
  const spec = d && regPrefSpecs(d, regDraft(d))[s.field];
  if (!spec) return { label: "", el: h("div", { class: "sheet-body" }, h("button", { type: "button", class: "btn", onClick: closeSheet, text: t("close") })) };
  const title = t(spec.title);
  return { label: title, el: h("div", { class: "sheet-body reg-pref-sheet" },
    h("h2", { dir: "auto", text: title }),
    h("p", { class: "info-text", dir: "auto", text: t(spec.info + "Info") }),
    h("div", { class: "reg-pref-edit" }, spec.edit()),
    regFitLine(d, regDraft(d)),
    h("button", { type: "button", class: "btn primary", onClick: closeSheet, text: t("regPrefDone") })) };
}

function regChoicesPage(d) {
  /* Every choice on one page as a list (as Settings is): a group per subject, each row says what it is set to and
     opens a sheet to change it; the hours, the switches and the last question change in place. A bar keeps the count
     of weeks that fit and Save in reach; saving shows the options for these choices in Schedule at once. */
  if (d.armed) return h("div", { class: "reg-body" }, card({ class: "card padded" }, h("p", { text: t("regLocked") }),
    h("button", { type: "button", class: "btn danger-btn", disabled: !!reg.busy || null, text: t("regTurnOff"),
      onClick: async () => { regTake(await regAct({ action: "stop" }, "stop")); render(); } })));
  const g = regDraft(d), specs = regPrefSpecs(d, g), p = g.prefs, hoursNow = g.hours[1];
  const ok = g.pick_for_me || g.wants.length;
  const changed = !d.goal || regGoalKey(g) !== regGoalKey(d.goal);
  const rowOf = (key) => {
    const s = specs[key];
    return h("button", { type: "button", class: "row row-btn reg-pref", "data-pref": key, "aria-haspopup": "dialog",
      onClick: () => openSheet({ kind: "regpref", field: key }) },
      rowText(t(s.title), s.value, s.warn ? "warn" : s.set ? "accent" : null), chevron());
  };
  const group = (title, info, ...rows) => h("section", { class: "reg-list-group" },
    h("div", { class: "reg-head" }, h("h2", { class: "reg-title", dir: "auto", text: title }), info ? infoButton(info) : null),
    card({ class: "card list" }, rows));
  const note = regHoursNote(d, hoursNow);
  return h("div", { class: "reg-body reg-choices" },
    group(t("regGroupCourses"), null, rowOf("courses"),
      h("div", { class: "row reg-hours" }, rowText(t("regHoursTitle")), infoButton("regHoursTitle"),
        regStepper(hoursNow, 3, (d.hours_rule || {}).hard || 21, (v) => { g.hours = [Math.min(12, v), v]; }, t("regHoursTitle"), hours(hoursNow))),
      note ? h("div", { class: "row reg-hours-note" }, note) : null),
    group(t("regGroupDays"), null, ...["prefer_days", "avoid_days", "never_days", "max_days", "style"].map((k) => rowOf(k))),
    group(t("regGroupTimes"), null, ...["earliest", "latest", "lab_from", "lab_to", "free", "max_gap"].map((k) => rowOf(k))),
    group(t("regGroupTeachers"), null, rowOf("teachers")),
    group(t("regMustTitle"), "regMustTitle",
      regFirmRow(p, ["earliest", "latest"], t("regFirmTimes"), "regFirmTimes"),
      regFirmRow(p, ["max_days", "avoid_days"], t("regFirmDays"), "regFirmDays"),
      regFirmRow(p, ["max_gap"], t("regFirmGap"), "regFirmGap"),
      regFirmRow(p, ["avoid_teachers"], t("regFirmTeachers"), "regFirmTeachers")),
    group(t("reg5Title"), "reg5Title", h("div", { class: "row reg-ask" },
      segmented(t("reg5Title"), [[true, t("regAsk")], [false, t("regGo")]], !!g.ask_first, (v) => { g.ask_first = v; regRedraw(); }))),
    h("div", { class: "reg-save" }, regFitLine(d, g), h("button", { type: "button", class: "btn primary",
      disabled: !ok || !changed || !!reg.busy || regLabsClash(p) || null,
      onClick: async () => {
        const a = await regAct({ action: "save", goal: g }, "save");
        regTake(a);
        if (a) {          // the options for these choices are worked out already (replan): show them, scrolled to
          reg.draft = null; reg.tab = "schedule"; notify(t("regSavedOptions"));
          whenDrawn(() => {
            const first = document.querySelector(".reg-notes, .reg-option:not(.custom)");
            if (first) first.scrollIntoView({ block: "start", behavior: lessMotion() ? "auto" : "smooth" });
          });
        }
        render();
      }, text: reg.busy === "save" ? "…" : changed ? t("save") : t("regSavedState") })));
}

function regFitLine(d, g) {
  /* How many weeks fit the choices on the page right now, from the last look: asked again a moment after a change. */
  if (!d.look || !(d.look.catalog || []).length) return null;
  if (regTimesClash(g.prefs)) return h("p", { class: "reg-fit warn", role: "status", dir: "auto", text: t("regTimesClash") });
  if (regLabsClash(g.prefs)) return h("p", { class: "reg-fit warn", role: "status", dir: "auto", text: t("regLabsClash") });
  const key = JSON.stringify(g);
  if (key !== reg.fitKey) {
    reg.fitKey = key;
    clearTimeout(reg.fitTimer);
    reg.fitTimer = setTimeout(async () => {
      try {
        const res = await post("/api/register", { action: "count", goal: g });
        reg.fit = res.ok ? res.body : { error: (res.body && res.body.error) || "" };
      } catch (e) { reg.fit = null; }
      if (app.tab === "register" && reg.tab === "choices" && !typing()) regRedraw();
    }, 600);
  }
  const f = reg.fit;
  if (!f || f.fits === null || f.fits === undefined) return h("p", { class: "muted small reg-fit", text: f && f.error ? f.error : t("regFitCounting") });
  const text = f.kept ? t("regFitKept") : f.fits >= f.most ? t("regFitMany", { n: f.most, x: countOf(f.most, "week") }) : f.fits === 1 ? t("regFitOne")
    : f.fits ? t("regFitN", { n: f.fits, x: countOf(f.fits, "week") })
    : f.close ? t("regFitClose", { n: f.close }) : t("regFitNone");
  return h("p", { class: "reg-fit" + (f.fits ? " ok" : " warn"), dir: "auto", text });
}
