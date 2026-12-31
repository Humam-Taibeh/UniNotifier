// Register for me: the Courses tab (your courses, what you can take, every section). The rest is in 90-register.js.
"use strict";

const SEC_LETTER = { "ح": "Sun", "ن": "Mon", "ث": "Tue", "ر": "Wed", "خ": "Thu", "س": "Sat" };
const SEC_HELD = { "و": "campus", "ن": "activity", "م": "blended", "ك": "online" };
// the word shown beside a day with no lecture at the university: "" for a day you go
const regHeldTag = (held) => (held === "activity" ? t("activity") : held === "online" ? t("onlineTag") : "");
const isLab = (activity) => /عملي|مختبر|lab/i.test(activity || "") && !/نظري|lecture/i.test(activity || "");   // نظري/عملي is a lecture

function secDays(text) {
  /* "[ 09:30_11:00 ] ح (و) ث (ن)" -> { Sun: "campus", Tue: "activity" }: how each day of a section is held. */
  const out = {};
  for (const m of String(text || "").matchAll(/([سحنثرخ])\s*\(\s*([ونمك])\s*\)/g)) out[SEC_LETTER[m[1]]] = SEC_HELD[m[2]];
  return out;
}

function secRange(text) {
  /* The time range of a section, read left to right in both languages: "9:30–11:00". */
  return [...String(text || "").matchAll(/\[\s*(\d{1,2}):(\d{2})\s*_\s*(\d{1,2}):(\d{2})\s*\]/g)]
    .map((m) => `${Number(m[1])}:${m[2]}–${Number(m[3])}:${m[4]}`).join(" · ");
}

const REG_SHORT = { en: { Sun: "Sun", Mon: "Mon", Tue: "Tue", Wed: "Wed", Thu: "Thu", Sat: "Sat" },
                    ar: { Sun: "أحد", Mon: "اثنين", Tue: "ثلاثاء", Wed: "أربعاء", Thu: "خميس", Sat: "سبت" } };

function regDayBoxes(text) {
  /* The six days of the week as boxes: filled on campus, dashed for an activity or online, ringed for the blended day. */
  const days = REG_DAYS[prefs.lang] || REG_DAYS.en, short = REG_SHORT[prefs.lang] || REG_SHORT.en, map = secDays(text);
  const word = { campus: t("regDayCampus"), activity: t("activity"), online: t("regDayOnline"), blended: t("regDayBlended") };
  return h("div", { class: "reg-dayboxes", role: "img", "aria-label": REG_ORDER.filter((d) => map[d]).map((d) => `${days[d]}: ${word[map[d]]}`).join(", ") },
    REG_ORDER.map((d) => h("span", { class: "reg-daybox " + (map[d] || "none"), "aria-hidden": "true", text: short[d] || d })));
}

function regNote(d, code, sec) {
  return ((d && d.notes) || {})[`${code}|${sec.activity}|${sec.number}`] || null;
}

function regFits(note) {
  return !!note && !note.firm && !note.clash.length && !note.breaks.length;
}

function regSeatTag(sec, mine) {
  /* Yours, N left, Open (no count given), Full (open, no seat) or Closed (shut by the department). */
  if (mine) return [mine.confirmed === false ? t("regUnconfirmedTag") : t("regYours"), mine.confirmed === false ? "unconfirmed" : "yours"];
  if (sec.open) return [sec.seats === null || sec.seats === undefined ? t("regOpenWord") : t("regLeft", { n: sec.seats }), "open"];
  return sec.seats === 0 ? [t("regFull"), "full"] : [t("regClosedSec"), "shut"];
}

function regSectionRow(d, c, sec, held, holding) {
  /* One section as a card: its number, teacher, room and part, the days it meets and how, the seats, what it would do
     to your week, and the one thing you can do with it. */
  const rows = (d.look && d.look.rows) || [];
  const heldHere = held.some((x) => x.code === c.code && x.section === sec.number && (!x.activity || x.activity === sec.activity));
  const mine = heldHere ? (rows.find((r) => r.code === c.code && r.section === sec.number && (!r.activity || r.activity === sec.activity)) || { confirmed: true }) : null;
  const [tag, tone] = regSeatTag(sec, mine);
  const note = regNote(d, c.code, sec);
  const busy = !!reg.busy || reg.looking;
  const lab = isLab(sec.activity);
  const warn = [];
  if (!mine && note) {
    if (note.firm) warn.push(t("regFirmNote", { x: regRuleWords(note.firm) }));
    note.clash.forEach((x) => warn.push(t("regClashNote", { x: regName(x.code, x.name) })));
    note.breaks.forEach((x) => warn.push(t("regBreaks", { x: regRuleWords(x) })));
  }
  // a course you hold is "registered already" on the portal's list: its other sections still move or are watched,
  // unless the section you hold is not on the list (locked): the app cannot move it, the portal can
  const locked = rows.some((r) => r.code === c.code && r.locked);
  if (locked && !mine) warn.push(t("regLockedHold"));
  const action = mine || locked || (c.allowed === false && !holding) ? null : sec.open ? (holding ? t("regSwapTo", { s: sec.number }) : t("regChoose"))
    : sec.seats === 0 ? t("regWatchIt") : t("regWatchForOpen");
  return h("div", { class: "reg-sec" + (mine ? " mine" : "") },
    h("div", { class: "reg-sec-top" },
      h("span", { class: "reg-badge" + (mine ? " on" : ""), dir: "auto", text: t(lab ? "regLabMark" : "regSecMark", { s: sec.number }) }),
      h("div", { class: "reg-sec-main" },
        h("strong", { dir: "auto", text: sec.teacher || t("regNoTeacher") }),
        h("span", { class: "muted small", dir: "auto", text: [sec.room, lab ? t("regLab") : t("regLecture")].filter(Boolean).join(" · ") })),
      h("span", { class: "reg-seat " + tone, text: tag })),
    regDayBoxes(sec.time),
    // what to know before choosing it comes before its button, never under it
    warn.length ? h("ul", { class: "reg-warn" }, warn.map((x) => h("li", { dir: "auto", text: x }))) : null,
    lab ? h("p", { class: "muted small reg-lab-note", text: t("regLabNote") }) : null,
    // its time and the one thing to do with it on one line: no button row of its own under every section
    h("div", { class: "reg-sec-foot" }, h("span", { class: "reg-sec-time", dir: "ltr", text: secRange(sec.time) }),
      action ? h("button", { type: "button", class: "mini-btn reg-act" + (sec.open ? " go" : " wait"), disabled: busy || !d.editable || (note && note.firm) || null,
        onClick: () => regChooseSection({ action: "choose", code: c.code, section: sec.number, activity: sec.activity, resolve: [] }),
        text: action }) : null));
}

function regLocked(d) {
  /* Why sections cannot be chosen or moved right now (the buttons are off and Edit my week is not shown): it is on,
     no portal login, or what was read is too old to choose from. Nothing when they can, and nothing while changes wait
     to be confirmed on the portal (their own card above says so). Registration shut shows no Courses at all. */
  if (d.editable || (!d.armed && d.look && d.look.state === "unconfirmed")) return null;
  const why = d.armed ? "regLockedOn" : !d.login ? "regLockedLogin" : "regLockedOld";
  return h("p", { class: "reg-waits", role: "status", dir: "auto", text: t(why) });
}

function regMain(rows) {
  /* A held course's rows that say when you come: its lecture's, or its lab's when it is only a lab. */
  const lectures = rows.filter((r) => !isLab(r.activity));
  return lectures.length ? lectures : rows;
}

function regHeldHours(rows) {
  /* The hours you hold: once per course, whichever of its rows says them (a lab's row says 0). */
  const by = new Map();
  rows.forEach((r) => by.set(r.code, Math.max(by.get(r.code) || 0, Number(r.hours) || 0)));
  return [...by.values()].reduce((a, b) => a + b, 0);
}

function regUnlisted(look, listed) {
  /* The courses you hold that no list shows (the portal stops listing one): still yours, taken from your schedule, with
     no section to choose. */
  const known = new Set(listed.map((c) => c.code));
  const rows = (look.rows || []).filter((r) => !known.has(r.code));
  return [...new Set(rows.map((r) => r.code))].map((code) => {
    const mine = rows.filter((r) => r.code === code);
    return { code, name: regMain(mine)[0].name, hours: Math.max(...mine.map((r) => Number(r.hours) || 0)),
      allowed: true, sections: [], unlisted: true };
  });
}

function regFixed(look, code) {
  /* A course you hold that the app cannot change (`locked`), by the list's code or the schedule's: no move, no drop. */
  return (look.rows || []).some((r) => r.locked && (r.code === code || r.portal_code === code));
}

const NO_TIMETABLE = /مشروع التخرج|تدريب ميداني|منهجية بناء مشروع|العلوم العسكرية|graduation project|field training|military science/i;

function regSummary(look) {
  /* What you hold now, read back from the portal: hours, how many are confirmed, days you come (a lab day does not count). */
  const rows = look.rows || [];
  if (!rows.length) return null;
  const hoursHeld = regHeldHours(rows);
  const codes = [...new Set(rows.map((r) => r.code))];
  const confirmed = codes.filter((code) => rows.filter((r) => r.code === code).every((r) => r.confirmed !== false)).length;
  const days = new Set();
  // a lab beside its lecture is not a day you come; a course that is only a lab is
  rows.filter((r) => !isLab(r.activity) || !rows.some((x) => x.code === r.code && !isLab(x.activity))).forEach((r) => Object.entries(secDays(r.time)).forEach(([day, how]) => { if (how !== "online") days.add(day); }));
  const box = (v, k, warn, dir) => h("div", { class: "reg-stat" + (warn ? " warn" : "") }, h("strong", { dir: dir || "ltr", text: v }), h("span", { text: t(k) }));
  return h("div", { class: "reg-stats reg-summary" }, box(hours(hoursHeld), "regSumHours", false, "auto"), box(`${confirmed} / ${codes.length}`, "regSumConfirmed", confirmed < codes.length),
    box(String(days.size), "regSumDays"));
}

function regBrowse(d, look) {
  /* Your courses, then every course you can take (open or full, with Watch), then the ones you cannot and why. A course
     opens to every section: its days, seats, what it clashes with and which rule it breaks. Choosing a section makes it
     an option in Schedule; nothing changes on the portal until you register it there. */
  const catalog = look.catalog || [], held = look.held || [];
  const byCode = new Map(catalog.map((c) => [c.code, c]));
  const listed = (look.courses && look.courses.length) ? look.courses : catalog;
  const rows = listed.filter((c) => !c.done && !c.taken || held.some((x) => x.code === c.code)).map((c) => ({ ...c, ...(byCode.get(c.code) || {}), sections: (byCode.get(c.code) || {}).sections || [] }))
    .concat(regUnlisted(look, listed));
  if (!rows.length) return null;
  const mine = (c) => held.some((x) => x.code === c.code);
  /* Courses the portal allows that your study plan holds back (the server's held_back: training and the project before
     90 passed hours, military science before the graduation term), and those with no sections to choose from: not
     offered as available, and none of their sections can be chosen or watched (the server refuses them too). */
  const back = d.held_back || {};
  const passed = typeof d.passed_hours === "number" ? d.passed_hours : null;
  rows.forEach((c) => {
    if (c.allowed === false || mine(c)) return;
    if (back[c.code]) { c.allowed = false; c.reason = back[c.code] === "senior" && passed !== null ? t("regNeed90", { x: passed }) : t("reason_" + back[c.code]); }
    else if (NO_TIMETABLE.test(c.name || "") && look.deep && !c.sections.length) { c.allowed = false; c.reason = t("regNoTimetable"); }
  });
  const wanted = new Set(((d.goal && d.goal.wants) || []).map((w) => w.code));
  const openCount = (c) => c.sections.filter((x) => x.open).length;
  const isFull = (c) => c.sections.length > 0 && !openCount(c);
  const rank = (c) => (mine(c) ? 0 : c.allowed === false ? 4 : wanted.has(c.code) ? 1 : c.sections.length ? 2 : 3);   // yours, your choices, the rest
  rows.sort((a, b) => rank(a) - rank(b));
  const yours = rows.filter(mine), can = rows.filter((c) => c.allowed !== false && !mine(c)), blocked = rows.filter((c) => c.allowed === false && !mine(c));
  const filter = reg.filter || "all";
  const shownCan = can.filter((c) => filter === "all" || (filter === "open" && openCount(c) > 0) || (filter === "full" && isFull(c)));
  // Open: a course of yours with another open section is one too (you can move to it)
  const otherOpen = (c) => c.sections.filter((s) => s.open && !held.some((x) => x.code === c.code && x.section === s.number && (!x.activity || x.activity === s.activity))).length;
  const shownYours = filter === "all" || filter === "mine" ? yours : filter === "open" ? yours.filter((c) => otherOpen(c) > 0) : [];
  const lookRows = look.rows || [];

  const sections = (c) => {
    const holding = mine(c);
    const fit = reg.fitOnly && !holding;
    const list = c.sections.filter((s) => !fit || regFits(regNote(d, c.code, s)) || held.some((x) => x.code === c.code && x.section === s.number));
    const heldRows = lookRows.filter((r) => r.code === c.code);
    return h("div", { class: "reg-secs" },
      heldRows.length ? h("p", { class: "reg-hold", dir: "auto" }, h("strong", { text: t("regHoldSec", { s: heldRows.filter((r) => !isLab(r.activity)).map((r) => r.section).join(", ") || heldRows[0].section }) }),
        " · ", heldRows.every((r) => r.confirmed !== false) ? t("regConfirmedTag") : t("regUnconfirmedTag")) : null,
      h("div", { class: "reg-secs-head" }, h("span", { class: "muted small", text: t("regSecCount", { n: countOf(c.sections.length, "section"), m: openCount(c) }) }),
        holding ? null : segmented(t("regFitOnly"), [["all", t("regFiltAll")], ["fit", t("regFitOnly")]], reg.fitOnly ? "fit" : "all", (v) => { reg.fitOnly = v === "fit"; render(); })),
      list.length ? list.map((x) => regSectionRow(d, c, x, held, holding)) : h("p", { class: "muted small", text: t("regNoneFits") }));
  };

  const watchFull = (c) => {
    /* Watch a course whose every section is full: the section that fits your week best (no clash, no broken rule),
       the lecture part; the server picks a lab with it when the course has one. */
    const parts = c.sections.filter((s) => !isLab(s.activity));
    const pool = parts.length ? parts : c.sections;
    const pick = pool.find((s) => regFits(regNote(d, c.code, s))) || pool.find((s) => { const n = regNote(d, c.code, s); return n && !n.clash.length; }) || pool[0];
    if (pick) regChooseSection({ action: "choose", code: c.code, section: pick.number, activity: pick.activity, resolve: [] });
  };

  const course = (c) => {
    const open = reg.openCourse.has(c.code), count = openCount(c), holding = mine(c);
    const heldRows = lookRows.filter((r) => r.code === c.code);
    const twoParts = new Set(c.sections.map((s) => s.activity)).size > 1;
    const notes = c.sections.map((s) => [s, regNote(d, c.code, s)]);
    const clash = notes.find(([s, n]) => s.open && n && n.clash.length);
    const fits = notes.some(([s, n]) => s.open && regFits(n));
    let state, tone;
    if (c.unlisted) { state = t("regUnlistedTag"); tone = "yours"; }
    else if (holding) {
      const others = c.sections.filter((s) => s.open && !held.some((x) => x.code === c.code && x.section === s.number && (!x.activity || x.activity === s.activity))).length;
      state = others === 1 ? t("regOneOtherOpen") : others ? t("regOthersOpen", { n: others }) : t("regNoOtherOpen"); tone = "yours";
    } else if (c.allowed === false) { state = ""; tone = "shut"; }
    else if (!c.sections.length) { state = t("regNoSections"); tone = "none"; }
    else if (!count) { state = t("regAllFull"); tone = "full"; }
    else { state = t("regNOfM", { n: count, m: c.sections.length }); tone = "open"; }
    const sub = holding ? regMain(heldRows).map((r) => secTime(r.time)).join(" · ")
      : c.allowed === false ? (c.reason || "") : [hours(c.hours), fits ? t("regFits") : clash ? t("regClashesWith", { s: clash[0].number, x: regName(clash[1].clash[0].code, clash[1].clash[0].name) }) : ""].filter(Boolean).join(" · ");
    const name = regName(c.code, c.name);
    return h("div", { class: "rb-course" + (open ? " open" : "") + (holding ? " held" : "") },
      h("button", { type: "button", class: "rb-course-head", "aria-expanded": String(open), disabled: (!c.sections.length && c.allowed !== false && !c.unlisted) || null,
        onClick: () => { if (open) reg.openCourse.delete(c.code); else reg.openCourse.add(c.code); render(); } },
        holding ? h("span", { class: "reg-badge on", dir: "auto", text: t("regSecMark", { s: (heldRows.find((r) => !isLab(r.activity)) || heldRows[0] || {}).section }) }) : null,
        h("span", { class: "rb-course-name", dir: regNameDir(regName(c.code, c.name)) }, h("strong", { text: name }), h("span", { class: "muted small", dir: "auto", text: holding ? sub : sub || hours(c.hours) })),
        h("span", { class: "rb-tags" },
          !holding && c.allowed !== false && wanted.has(c.code) ? h("span", { class: "reg-seat pick", text: t("regInChoices") }) : null,
          twoParts ? h("span", { class: "reg-seat lab", text: t("regPlusLab") }) : null,
          holding && heldRows.some((r) => r.confirmed === false) ? h("span", { class: "reg-seat unconfirmed", text: t("regUnconfirmedTag") }) : null,
          state ? h("span", { class: "reg-seat " + tone, text: state }) : null)),
      !holding && c.allowed !== false && c.sections.length && !count ? h("div", { class: "rb-actions" },
        h("button", { type: "button", class: "mini-btn reg-watch-all", disabled: !!reg.busy || reg.looking || null, onClick: () => watchFull(c), text: t("regWatchBtn") })) : null,
      open ? (c.sections.length ? sections(c) : h("div", { class: "reg-secs" },
        h("p", { class: "muted small", dir: "auto", text: c.unlisted ? t("regNotOnList") : c.reason || t("regNoSections") }))) : null);
  };

  const counts = { all: yours.length + can.length, mine: yours.length, open: can.filter((c) => openCount(c) > 0).length + yours.filter((c) => otherOpen(c) > 0).length,
    full: can.filter((c) => c.sections.length && !openCount(c)).length };
  const chips = h("div", { class: "chips reg-filter", role: "radiogroup", "aria-label": t("regBrowse") },
    [["all", "regFiltAll"], ["mine", "regFiltMine"], ["open", "regFiltOpen"], ["full", "regFiltFull"]].map(([id, k]) =>
      h("button", { type: "button", role: "radio", class: "chip" + (filter === id ? " on" : ""), "aria-checked": String(filter === id),
        onClick: () => turn(() => { reg.filter = id; }, ".reg-filter") }, t(k), h("span", { class: "chip-n", text: String(counts[id]) }))));
  const heldHours = regHeldHours(lookRows);
  return h("section", { class: "stack reg-browse" },
    h("div", { class: "reg-head" }, h("h2", { class: "group-title", text: t("regBrowse") }), infoButton("regBrowse")),
    regSummary(look), look.at ? h("p", { class: "reg-read", text: t("regReadAgo", { x: fmtSpan(look.at - Date.now() / 1000) }) }) : null,
    regLocked(d), chips,
    shownYours.length ? h("div", { class: "reg-group-head" }, h("h3", { text: t("regMineTitle") }),
      h("span", { class: "muted small", text: t("regMineSub", { x: hours(heldHours) }) })) : null,
    shownYours.length ? card({ class: "card list" }, shownYours.map(course)) : null,
    filter !== "mine" && shownCan.length ? h("div", { class: "reg-group-head" }, h("h3", { text: t("regCanTitle") }), h("span", { class: "muted small", text: t("regCanSub") })) : null,
    filter !== "mine" && shownCan.length ? card({ class: "card list" }, shownCan.map(course)) : null,
    filter !== "mine" && filter !== "all" && !shownCan.length && !shownYours.length ? h("p", { class: "empty", text: t("regFilterEmpty") }) : null,
    blocked.length ? h("button", { type: "button", class: "text-btn reg-blocked-toggle", "aria-expanded": String(reg.showBlocked),
      onClick: () => { reg.showBlocked = !reg.showBlocked; render(); }, text: t("regCantTake", { n: blocked.length }) }) : null,
    blocked.length && reg.showBlocked ? card({ class: "card list" }, blocked.map(course)) : null);
}
