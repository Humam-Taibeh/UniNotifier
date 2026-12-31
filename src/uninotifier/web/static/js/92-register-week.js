// Register for me: Edit my week. The week you are building as a grid: tap a class to move it to another of its
// sections or drop it, tap a free time to see every section that meets then. Each step builds on the one before (one
// option, every change); nothing reaches the portal until you register that option in Schedule, after its sheet.
"use strict";

const regClock = (text) => { const [hh, mm] = String(text).split(":"); return Number(hh) * 60 + Number(mm); };

function regSlots(time) {
  /* A section's time cell as slots: [{ start, end, days: { Mon: "campus", ... } }]. */
  return [...String(time || "").matchAll(/\[\s*(\d{1,2}:\d{2})\s*_\s*(\d{1,2}:\d{2})\s*\]([^\[]*)/g)]
    .map((m) => ({ start: regClock(m[1]), end: regClock(m[2]), days: secDays(m[3]) }));
}

function regDraftOption(d) {
  return ((d.look && d.look.options) || []).find((o) => o.custom && o.new) || null;
}

function regWeekNow(d) {
  /* The week being edited: the option you are building, else what you hold, as one entry per class per day. */
  const draft = regDraftOption(d);
  if (draft) return draft.new;
  const out = [];
  ((d.look && d.look.rows) || []).forEach((r) => regSlots(r.time).forEach((s) => Object.entries(s.days).forEach(([day, held]) =>
    out.push({ code: r.code, name: r.name, section: r.section, day, start: s.start, end: s.end, held, lab: isLab(r.activity) }))));
  return out;
}

function regWeekEditor(d) {
  const look = d.look;
  if (!look || !(look.catalog || []).length || !d.editable) return null;     // only when choose and drop would work
  const week = regWeekNow(d), draft = regDraftOption(d);
  const days = REG_DAYS[prefs.lang] || REG_DAYS.en;
  const times = new Map(), meets = new Set(week.map((e) => e.day));
  week.forEach((e) => times.set(`${e.start}-${e.end}`, [e.start, e.end]));
  const usable = (c) => !regFixed(look, c.code) && (week.some((e) => e.code === c.code)
    || (c.allowed !== false && !(d.held_back || {})[c.code] && ((look.courses || []).find((x) => x.code === c.code) || {}).allowed !== false));
  // the times of a course you cannot take are no row and no column: nothing could be put there
  (look.catalog || []).filter(usable).forEach((c) => (c.sections || []).forEach((s) => regSlots(s.time).forEach((x) => {
    times.set(`${x.start}-${x.end}`, [x.start, x.end]);
    Object.keys(x.days || {}).forEach((day) => meets.add(day));
  })));
  const blocks = [...times.values()].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  // a day no section meets on has nothing to add or move: no column (the others get the room for whole words)
  const cols = REG_ORDER.filter((day) => meets.has(day) || (day !== "Sat" && !meets.size));
  const cell = (day, b) => {
    const here = week.filter((e) => e.day === day && e.start < b[1] && b[0] < e.end);
    const exact = here.find((e) => e.start === b[0] && e.end === b[1]);
    if (here.length && !exact) return h("td", { class: "wk-cover", "aria-hidden": "true" });       // a longer class is drawn in its own row
    if (exact) {
      return h("td", { class: "wk-tap" + (exact.lab ? " wk-lab" : "") }, h("button", { type: "button", class: "wk-cell", dir: "auto",
        "aria-label": `${regName(exact.code, exact.name)}, ${days[day]} ${regMin(b[0])}`,
        onClick: () => openSheet({ kind: "regcell", entry: exact, day, block: b }) },
        h("span", { class: "wk-name", text: regName(exact.code, exact.name, true) }),
        regAlso[exact.code] ? h("span", { class: "wk-also", text: `(${regAlso[exact.code]})` }) : null,      // the schedule's other name
        h("span", { class: "wk-online", text: regHeldTag(exact.held) ? regHeldTag(exact.held) : exact.lab ? t("regLabWord") : t("regSecMark", { s: exact.section }), dir: "auto" })));
    }
    return h("td", { class: "wk-free" }, h("button", { type: "button", class: "wk-cell free", "aria-label": `${t("regFreeAt")} ${days[day]} ${regMin(b[0])}`,
      onClick: () => openSheet({ kind: "regcell", day, block: b }), text: "+" }));
  };
  // folded to one row until opened (it opens by itself at each step of building a week); the week you build is picked in
  // the list below and registered from the bar at the foot of the screen, so the editor has only Undo all
  const n = draft ? (draft.changes || []).length : 0;
  return h("details", { class: "card reg-week-edit", "data-key": "regEdit", open: draft ? "open" : null },
    h("summary", {}, h("span", { class: "tile small olive", "aria-hidden": "true" }, icon("week", 16)),
      h("span", { class: "grow reg-edit-name" }, h("strong", { text: draft ? t("regEditingTitle") : t("regEditTitle") }),
        h("span", { class: "muted small", text: draft ? (n === 1 ? t("regOneChange") : t("regNChanges", { n })) : t("regEditSub") })),
      icon("down", 18)),
    h("div", { class: "reg-edit-body" },
      h("div", { class: "reg-name" }, h("span", { class: "muted small", text: t("regEditHint") }), infoButton("regEditTitle")),
      h("div", { class: "week-wrap" }, h("table", { class: "week-table compare edit" },
        h("thead", {}, h("tr", {}, h("th", {}), cols.map((day) => h("th", { text: days[day] || day })))),
        h("tbody", {}, blocks.map((b) => h("tr", {}, h("th", { class: "time", dir: "ltr", text: `${regMin(b[0])}–${regMin(b[1])}` }), cols.map((day) => cell(day, b))))))),
      draft ? h("button", { type: "button", class: "mini-btn reg-undo", disabled: regBusy() || null,
        onClick: async () => { const a = await regAct({ action: "clear" }, "clear"); if (a) { reg.pick = ""; listsLeft.set("register|regEdit", true); } regTake(a); render(); } }, icon("undo", 16), t("regUndoAll")) : null));
}   // Undo all keeps the editor open under your finger, though nothing is being built any more

function regEditFollow() {
  /* Each step of building a week (a choice, a drop) lets Edit my week follow it again: open while a week is being
     built, even when you had closed it before. Closed by you, it stays closed until the next step. */
  listsLeft.delete("register|regEdit");
}

function regDraftBar(d) {
  /* On Courses, at the foot of the screen: the new week your choices are building (each choice adds to it), how many
     changes, Undo all, and Review, which opens it in Schedule (picked) where it is registered. Nothing while there is
     no choice. */
  const o = regDraftOption(d);
  if (!o || !d.editable) return null;                // switched on (or an old look): the week cannot be changed from here
  const n = (o.changes || []).length;
  const review = () => {
    reg.tab = "schedule"; reg.pick = ""; render();
    whenDrawn(() => { const el = document.querySelector(".reg-option.custom"); if (el) el.scrollIntoView({ behavior: lessMotion() ? "auto" : "smooth", block: "start" }); });
  };
  return h("div", { class: "reg-save reg-draft", role: "status" },
    h("span", { class: "reg-go-what" }, h("strong", { text: t("regDraftTitle") }),
      h("span", { class: "muted small", text: n === 1 ? t("regOneChange") : t("regNChanges", { n }) })),
    h("button", { type: "button", class: "mini-btn reg-undo", disabled: regBusy() || null,
      onClick: async () => { const a = await regAct({ action: "clear" }, "clear"); if (a) reg.pick = ""; regTake(a); render(); } }, icon("undo", 16), t("regUndoShort")),
    h("button", { type: "button", class: "btn primary", onClick: review, text: t("regReviewShort") }));
}

function sheetRegCell(s) {
  /* A class: its other sections (each saying what it clashes with or breaks) and Drop it. A free time: every section of
     a course you may take that meets exactly then. */
  const d = app.register || {}, look = d.look || {}, days = REG_DAYS[prefs.lang] || REG_DAYS.en;
  const busy = regBusy() || null;
  const when = `${days[s.day] || s.day} \u2066${regMin(s.block[0])}–${regMin(s.block[1])}\u2069`;
  const pickBtn = (c, sec, label) => {
    const note = regNote(d, c.code, sec), warn = note ? [...(note.firm ? [t("regFirmNote", { x: regRuleWords(note.firm) })] : []), ...note.clash.map((x) => t("regClashNote", { x: regName(x.code, x.name) })), ...note.breaks.map((x) => t("regBreaks", { x: regRuleWords(x) }))] : [];
    const [tag, tone] = regSeatTag(sec, null);
    return h("button", { type: "button", class: "btn reg-move", disabled: busy || (note && note.firm) || null,
      onClick: () => regChooseSection({ action: "choose", code: c.code, section: sec.number, activity: sec.activity, resolve: [], keep: true }) },
      h("strong", { dir: "auto", text: label }),
      h("span", { class: "muted small", dir: "auto", text: [secTime(sec.time), sec.teacher].filter(Boolean).join(" · ") }),
      h("span", { class: "reg-seat " + tone, text: tag }),
      warn.length ? h("span", { class: "small danger-text", dir: "auto", text: warn.join(" · ") }) : null);
  };
  const close = h("button", { type: "button", class: "btn", onClick: closeSheet, text: t("cancel") });
  if (s.entry) {
    const e = s.entry, fixed = regFixed(look, e.code), c = fixed ? null : (look.catalog || []).find((x) => x.code === e.code);
    const others = c ? c.sections.filter((x) => x.number !== e.section && (!e.lab === !isLab(x.activity))) : [];
    return { label: regName(e.code, e.name), el: h("div", { class: "sheet-body reg-clash" },
      h("h2", { dir: "auto", text: regName(e.code, e.name) }),
      h("p", { class: "muted small", dir: "auto", text: `${t("regSection", { s: e.section })} · ${when}` }),
      others.length ? h("span", { class: "label", text: t("regMoveTo") })
        : h("p", { class: "muted small", dir: "auto", text: fixed ? t("regLockedHold") : c ? t("regNoOtherSection") : t("regNotOnList") }),
      others.map((x) => pickBtn(c, x, t("regSwapTo", { s: x.number }))),
      c ? h("button", { type: "button", class: "btn danger-btn", disabled: busy, text: t("regDropIt", { y: regName(e.code, e.name) }),
        onClick: async () => { const a = await regAct({ action: "drop", code: e.code, keep: true }, "drop"); if (a) { closeSheet(); reg.pick = ""; regEditFollow(); regTake(a); } render(); } }) : null,
      close) };
  }
  const inWeek = new Set(regWeekNow(d).map((x) => x.code));
  const fits = [], moves = [];             // a course of your week meeting then too: it can move here (another section)
  (look.catalog || []).forEach((c) => {
    const course = (look.courses || []).find((x) => x.code === c.code);
    const mine = inWeek.has(c.code);
    if (regFixed(look, c.code) || (!mine && (c.allowed === false || (course && course.allowed === false) || (d.held_back || {})[c.code]))) return;
    c.sections.forEach((sec) => { if (regSlots(sec.time).some((x) => x.start === s.block[0] && x.end === s.block[1] && x.days[s.day])) (mine ? moves : fits).push([c, sec]); });
  });
  fits.sort((a, b) => (b[1].open - a[1].open) || (regFits(regNote(d, b[0].code, b[1])) - regFits(regNote(d, a[0].code, a[1]))));
  return { label: t("regFreeAt") + " " + when, el: h("div", { class: "sheet-body reg-clash" },
    h("h2", { dir: "auto", text: t("regFreeAt") + " " + when }),
    fits.length || moves.length ? h("p", { class: "muted small", text: t("regFreeHint") }) : h("p", { class: "muted small", text: t("regFreeNone") }),
    moves.map(([c, sec]) => pickBtn(c, sec, t("regMoveHere", { x: regName(c.code, c.name), s: sec.number }))),
    fits.map(([c, sec]) => pickBtn(c, sec, `${regName(c.code, c.name)} · ${t("regSection", { s: sec.number })}`)),
    close) };
}
