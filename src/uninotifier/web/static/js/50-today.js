// Parts several screens share, Today and Week.
"use strict";

// ------------------------------------------------------------------ the parts screens share

function pageHead(title, sub, actions) {
  const r = ROUTES[app.tab] || {};
  // a computer's sidebar lists the screen already: no Back link there, and its title starts where the others do
  const listed = !phoneBar() && (DESK.includes(app.tab) || app.tab === "settings");
  const back = r.back && !listed ? h("a", { href: "#" + r.back, class: "back" }, icon("backArrow", 18), t(r.back)) : null;
  return enter(h("header", { class: "page-head" }, back,
    h("div", { class: "head-line" },
      h("div", { class: "head-text" }, sub && !back ? h("div", { class: "over", text: sub }) : null,
        h("h1", { text: title }), sub && back ? h("div", { class: "under", text: sub }) : null),
      actions ? h("div", { class: "head-actions" }, actions) : null)), 0);
}

function iconButton(name, label, onClick, cls) {
  return h("button", { type: "button", class: "icon-btn" + (cls ? " " + cls : ""), "aria-label": label, title: label, onClick }, icon(name, 20));
}

function plusButton() {
  return iconButton("plus", t("newReminder"), () => remindSheet(""), "ink");
}

function taskRow(task, now) {
  const seconds = task.due ? task.due - now : null;
  const urgent = task.late || (seconds !== null && seconds < 24 * 3600);
  const end = task.late ? t("overdue") : task.opens > now ? t("opens", { x: fmtSpan(task.opens - now) }) : seconds !== null ? fmtLeft(seconds) : "";
  return row({ href: safeUrl(task.url) },
    h("span", { class: "tile" + (urgent ? " amber" : "") }, icon(task.kind === "quiz" ? "clock" : "task", 18)),
    rowText(task.name, inLang(task.course, task.course_ar)),
    h("span", { class: "end" + (urgent ? " amber" : ""), text: end }));
}

function joinButton(url, cls) {
  /* The online lecture's meeting link, as the bot saved it from Moodle; nothing when there is none yet. */
  const href = safeUrl(url);
  return href ? h("a", { class: cls || "btn primary join", href, target: "_blank", rel: "noopener noreferrer" }, icon("out", 16), t("join")) : null;
}

function remindButton(note, dueAt) {
  return h("button", { type: "button", class: "mini-btn", onClick: (e) => { e.preventDefault(); remindSheet(note, dueAt); } }, t("remindMe"));
}

function absenceCells(a) {
  return h("span", { class: "cells state-" + a.state, role: "img", "aria-label": t("absOf", { n: a.count, m: a.allowed }) },
    Array.from({ length: Math.max(a.allowed, a.count) }, (_, n) => h("i", { class: n < a.count ? (n < a.allowed ? "used" : "over") : "" })));
}

function absenceText(a) {
  return t("abs_" + a.state, { n: a.left });
}

function stepper(course, a) {
  const busy = !!app.busy["abs:" + course];
  return h("div", { class: "stepper" },
    h("button", { type: "button", "aria-label": t("absLess"), title: t("absLess"), disabled: busy || a.count === 0 || null,
      onClick: () => changeAbsence(course, -1) }, icon("minus", 18)),
    h("button", { type: "button", "aria-label": t("absMore"), title: t("absMore"), disabled: busy || null,
      onClick: () => changeAbsence(course, 1) }, icon("plus", 18)));
}

function marksSummary(m) {
  if (!m) return ["—", t("noMarks")];
  if (m.grade !== null && m.grade !== undefined && !m.typed) return [num(m.grade), m.official ? t("finalMark") : t("yourMark")];
  const sofar = m.parts && m.parts.sofar;                // the site's coursework, else every part known added up
  if (sofar) return [`${num(sofar.got)}/${num(sofar.out_of)}`, t("soFar")];
  if (m.coursework) return [`${num(m.coursework.got)}/${num(m.coursework.out_of)}`, t("soFar")];
  if (m.midterm) return [`${num(m.midterm.got)}/${num(m.midterm.out_of)}`, t("midterm")];
  if (m.grade !== null && m.grade !== undefined) return [num(m.grade), t("typedMark")];
  return ["—", t("noMarks")];
}

function nextText(lec, now) {
  if (!lec) return "";
  const where = modeText(lec.mode, lec.place);
  const sameDay = new Date(lec.starts * 1000).toDateString() === new Date(now * 1000).toDateString();
  const when = sameDay ? t("todayAt", { x: fmtTime(lec.starts) }) : `${fmtWeekday(lec.starts)} ${fmtTime(lec.starts)}`;
  return sameDay ? `${when} · ${where}` : t("nextOn", { x: `${when} · ${where}` });
}

// ------------------------------------------------------------------ Today

function attendCard(q, now) {
  if (!q || !q.courses.length) return null;
  const isToday = new Date(isoDay(q.day) * 1000).toDateString() === new Date(now * 1000).toDateString();
  const picking = app.attendPick && app.attendPick.day === q.day;
  const busy = !!app.busy.attend;
  const names = q.courses.map((c) => courseName(c));
  const parts = [h("h2", { text: isToday ? t("attendQ") : t("attendQOn", { d: fmtWeekday(isoDay(q.day)) }) }),
    h("p", { class: "muted", dir: "auto", text: picking ? t("attendPick") : joinNames(names) })];
  if (picking) {
    parts.push(h("div", { class: "chips" }, q.courses.map((c) => {
      const on = app.attendPick.absent.includes(c.course);
      return h("button", { type: "button", class: "chip" + (on ? " missed" : ""), "aria-pressed": String(on), onClick: () => {
        const list = app.attendPick.absent;
        app.attendPick.absent = on ? list.filter((x) => x !== c.course) : list.concat(c.course);
        render();
      } }, on ? icon("cross", 14) : null, courseName(c));
    })));
    parts.push(h("button", { type: "button", class: "btn primary", disabled: busy || null,
      onClick: () => recordDay(q.day, app.attendPick.absent), text: t("attendSave") }));
  } else {
    parts.push(h("div", { class: "btn-row three" },
      h("button", { type: "button", class: "btn soft", disabled: busy || null, onClick: () => recordDay(q.day, []), text: t("attendAll") }),
      h("button", { type: "button", class: "btn", disabled: busy || null, onClick: () => { app.attendPick = { day: q.day, absent: [] }; render(); }, text: t("attendSome") }),
      h("button", { type: "button", class: "btn", disabled: busy || null, onClick: () => recordDay(q.day, q.courses.map((c) => c.course)), text: t("attendNone") })));
  }
  return card({ class: "card attend", "aria-label": t("attendance") }, parts);
}

function dayRail(d) {
  const now = d.now;
  const endOfDay = new Date(now * 1000); endOfDay.setHours(24, 0, 0, 0);
  const events = [];
  for (const lec of d.today || []) events.push({ at: lec.starts, end: lec.ends, kind: "lecture", lec });
  for (const task of d.tasks || []) {
    if (task.due && task.due < endOfDay.getTime() / 1000 && task.due > now - 3600) events.push({ at: task.due, kind: "task", task });
  }
  for (const r of d.reminders_today || []) events.push({ at: r.due, kind: "reminder", r });
  events.sort((a, b) => a.at - b.at);
  const upcoming = events.find((e) => e.kind === "lecture" && e.end > now);
  const items = [];
  let nowShown = false;
  const nowMark = () => h("li", { class: "rail-item now-mark" }, h("span", { class: "rail-time", text: fmtTime(now) }),
    h("span", { class: "rail-dot", "aria-hidden": "true" }), h("span", { class: "now-label", text: t("now") }));
  for (const e of events) {
    const past = (e.end || e.at) <= now;
    if (!nowShown && !past && e.at > now) { items.push(nowMark()); nowShown = true; }
    if (e === upcoming) {
      const live = e.at <= now;
      const mins = Math.round((e.at - now) / 60);
      const when = live ? t("liveNow") : mins < 60 ? t("inMin", { n: mins }) : mins < 1440 ? t("inHours", { h: Math.floor(mins / 60), m: mins % 60 })
        : fmtSpan(mins * 60);                                         // a day or more away: days and hours
      if (live && !nowShown) nowShown = true;
      items.push(h("li", { class: "rail-item next" + (live ? " live" : "") },
        h("span", { class: "rail-time", text: fmtTime(e.at) }), h("span", { class: "rail-dot", "aria-hidden": "true" }),
        h("div", { class: "next-card" },
          h("span", { class: "next-when", text: `${when} · ${modeText(e.lec.mode, e.lec.place)}` }),
          h("strong", { dir: "auto", text: courseName(e.lec) }),
          h("span", { class: "muted", text: [`${fmtTime(e.lec.starts)} – ${fmtTime(e.lec.ends)}`, e.lec.section ? t("section", { s: e.lec.section }) : ""].filter(Boolean).join(" · ") }),
          joinButton(e.lec.join))));
      continue;
    }
    const kindClass = e.kind === "task" ? " task" : e.kind === "reminder" ? " reminder" : "";
    let title, sub;
    if (e.kind === "lecture") { title = courseName(e.lec); sub = modeText(e.lec.mode, e.lec.place); }
    else if (e.kind === "task") { title = t("due", { x: e.task.name }); sub = inLang(e.task.course, e.task.course_ar); }
    else { title = e.r.note.split("\n")[0]; sub = t("reminderAt"); }
    items.push(h("li", { class: "rail-item" + kindClass + (past ? " past" : "") },
      h("span", { class: "rail-time", text: fmtTime(e.at) }), h("span", { class: "rail-dot", "aria-hidden": "true" }),
      h("div", { class: "rail-text" }, h("span", { class: "title", dir: "auto", text: title }), h("span", { class: "sub", dir: "auto", text: sub }))));
  }
  if (!events.length || !events.some((e) => (e.end || e.at) > now)) {
    if (events.length) items.push(nowMark());          // the day's lectures stay, faded; then the next one to come
    const next = d.next;
    if (next) {
      items.push(h("li", { class: "rail-item next" },
        h("span", { class: "rail-time", text: dayShort(new Date(next.starts * 1000).getDay()) }), h("span", { class: "rail-dot", "aria-hidden": "true" }),
        h("div", { class: "next-card" },
          h("span", { class: "next-when", text: `${t("nextClass")} · ${modeText(next.mode, next.place)}` }),
          h("strong", { dir: "auto", text: courseName(next) }),
          h("span", { class: "muted", text: `${fmtDay(next.starts)} · ${fmtTime(next.starts)}` }))));
    } else {
      items.push(h("li", { class: "rail-item" }, h("span", { class: "rail-time" }), h("span", { class: "rail-dot", "aria-hidden": "true" }),
        h("div", { class: "rail-text" }, h("span", { class: "sub", text: t("noLectures") }))));
    }
  } else if (!nowShown) items.push(nowMark());
  return h("ol", { class: "rail", "aria-label": t("today") }, items);
}

function leftToday(d) {
  const endOfDay = new Date(d.now * 1000); endOfDay.setHours(24, 0, 0, 0);
  const end = endOfDay.getTime() / 1000;
  const n = (d.today || []).filter((l) => l.ends > d.now).length
    + (d.tasks || []).filter((task) => task.due && task.due > d.now && task.due < end).length
    + (d.reminders_today || []).filter((r) => r.due > d.now).length;
  return n === 0 ? t("nothingLeftToday") : n === 1 ? t("oneLeftToday") : t("leftToday", { n });
}

function todayWeekSwitch() {
  return h("div", { class: "seg small phone-switch", role: "tablist", "aria-label": t("week") },
    h("a", { href: "#today", role: "tab", "aria-selected": String(app.tab === "today"), text: t("today") }),
    h("a", { href: "#week", role: "tab", "aria-selected": String(app.tab === "week"), text: t("week") }));
}

function topActions() {
  return [];                       // a new reminder is made from Reminders (or from an update), not from the top of Today
}

const COMING_SHOWN = 8;                // the rows Coming up has room for; an exam is one of them however far ahead
const COMING_OTHERS = 3;               // and these many stay for the rest, however many exams there are

function reminderLine(r) {
  const [title, ...rest] = String(r.note || "").split("\n");
  return row({ href: "#reminders" }, h("span", { class: "tile" }, icon("clock", 18)),
    rowText(title, [r.due ? `${fmtWeekday(r.due)} ${fmtTime(r.due)}` : "", rest.join(" ") || t("reminderWord")].filter(Boolean).join(" · ")),
    h("span", { class: "end" + (r.due && r.due - Date.now() / 1000 < 24 * 3600 ? " amber" : ""), text: r.due ? remaining(r.due - Date.now() / 1000) : "" }));
}

async function retrySignin() {
  /* Microsoft's approval was missed: look now (a check you start asks again at once, day or night). */
  if (app.busy.signinRetry) return;
  app.busy.signinRetry = true;
  render();
  try {
    const answer = await post("/api/check", {});
    if (answer.ok) notify(t("signinRetryStarted"));
    else if (answer.status === 409) notify(t("signinRetryBusy"));
    else if (answer.status !== 401) notify(t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  } finally {
    app.busy.signinRetry = false;
    render();
  }
}

function lectureButton(what, label, kind = "text-btn") {
  return h("button", { type: "button", class: kind, disabled: !!app.busy.lectures, onClick: () => chooseLectures(what), text: t(label) });
}

function viewToday(d) {
  let i = 0;
  const unread = unreadCount();
  const head = enter(h("header", { class: "page-head" },
    h("div", { class: "head-line" }, todayWeekSwitch(), h("div", { class: "head-actions" },
      d.next || (d.today || []).length ? iconButton("image", t("timetablePicture"), () => openSheet({ kind: "picture" })) : null, topActions())),
    h("div", { class: "head-text" }, h("div", { class: "over", text: fmtDay(d.now) }), h("h1", { text: leftToday(d) }))), i++);
  const later = (d.tasks || []).filter((task) => {
    const endOfDay = new Date(d.now * 1000); endOfDay.setHours(24, 0, 0, 0);
    return !task.due || task.due >= endOfDay.getTime() / 1000 || task.late;
  });
  const all = [...later.map((task) => ({ at: task.due || Infinity, task })), ...(d.reminders_later || []).map((r) => ({ at: r.due || Infinity, r }))]
    .sort((x, y) => x.at - y.at);
  const exam = (x) => x.r && x.r.exam;
  let room = Math.max(COMING_OTHERS, COMING_SHOWN - all.filter(exam).length);
  const coming = all.filter((x) => exam(x) || room-- > 0);
  const more = all.length - coming.length + Math.max(0, (d.task_count || 0) - (d.tasks || []).length);
  const main = h("div", { class: "col" },
    d.signin_missed ? enter(h("div", { class: "banner reg-banner signin-banner" },
      h("span", { class: "grow" }, h("strong", { text: t("signinMissedTitle") }), h("span", { class: "muted small", text: t("signinMissedSub") })),
      h("button", { type: "button", class: "text-btn", disabled: !!app.busy.signinRetry, onClick: retrySignin, text: t("signinTryNow") })), i++) : null,
    d.registration_open ? enter(h("a", { href: "#register", class: "banner reg-banner" },
      h("span", { class: "grow" }, h("strong", { text: t("regBannerTitle") }), h("span", { class: "muted small", text: t("regBannerSub") })),
      icon("chevron", 16)), i++) : null,
    d.lectures_ask ? enter(card({ class: "card attend lectures-ask", "aria-label": t("lectAskTitle") }, [
      h("h2", { text: t("lectAskTitle") }), h("p", { class: "muted", text: t("lectAskSub") }),
      h("div", { class: "btn-row" }, lectureButton("stop", "lectAskYes", "btn primary"), lectureButton("later", "lectAskNo", "btn"))]), i++) : null,
    d.lectures_off === "yours" ? enter(h("div", { class: "banner ask-banner lectures-stopped" },
      h("span", { class: "grow" }, h("strong", { text: t("lectOffTitle") }), h("span", { class: "muted small", text: t("lectOffSub") })),
      h("span", { class: "ask-actions" }, lectureButton("resume", "lectOn"))), i++) : null,
    d.lectures_off === "exams" ? enter(h("a", { href: "#grades", class: "banner term-done" },
      h("span", { class: "grow" }, h("strong", { text: t("examsTitle") }), h("span", { class: "muted small", text: t("examsSub") })),
      icon("chevron", 16)), i++) : null,
    d.term_done ? enter(h("a", { href: "#grades", class: "banner term-done" },
      h("span", { class: "grow" }, h("strong", { text: t("termDoneTitle") }), h("span", { class: "muted small", text: t("termDoneSub", { n: d.term_done.total }) })),
      icon("chevron", 16)), i++) : null,
    unread ? enter(h("a", { href: "#updates", class: "banner" }, h("span", { class: "dot", "aria-hidden": "true" }),
      h("span", { class: "grow", text: unread === 1 ? t("newUpdate") : t("newUpdates", { n: unread }) }), icon("chevron", 16)), i++) : null,
    enter(dayRail(d), i++));
  const side = h("div", { class: "col" },
    enter(attendCard(d.attend, d.now), i++),
    enter(h("section", { class: "stack" }, sectionTitle(t("comingUp"), link("#reminders", t("allTasks"))),
      card({ class: "card list" }, coming.length ? coming.map((x) => x.task ? taskRow(x.task, d.now) : reminderLine(x.r)) : h("p", { class: "empty", text: t("noTasks") }),
        more ? row({ href: "#reminders", class: "more-coming" }, h("span", { class: "grow muted small", text: t("moreComing", { n: more }) }), icon("chevron", 16)) : null)), i++));
  return h("div", { class: "page" }, head, h("div", { class: "cols" }, main, side));
}

// ------------------------------------------------------------------ Week (the timetable)

function viewWeek(w) {
  const days = w.days;
  const todayIndex = days.findIndex((day) => day.today);
  const shownDays = days.map((day, n) => ({ day, n })).filter(({ day }) => day.lectures.length || day.today);
  if (app.weekDay === null || !days[app.weekDay]) app.weekDay = todayIndex >= 0 ? todayIndex : (shownDays[0] || { n: 0 }).n;
  const chosen = days[app.weekDay];
  const courseCount = new Set(days.flatMap((day) => day.lectures.map((l) => l.course))).size;
  const head = enter(h("header", { class: "page-head" },
    h("div", { class: "head-line" }, todayWeekSwitch(), h("div", { class: "head-actions" },
      days.some((day) => day.lectures.length) ? iconButton("image", t("timetablePicture"), () => openSheet({ kind: "picture" })) : null,
      topActions())),
    h("div", { class: "head-text" }, h("div", { class: "over", text: t("termLine", { n: courseCount }) }), h("h1", { text: t("yourWeek") }))), 0);
  if (!days.some((day) => day.lectures.length)) return h("div", { class: "page" }, head, enter(emptyCard(t("noTimetable")), 1));
  const picker = enter(h("div", { class: "day-picker", role: "tablist", "aria-label": t("week") },
    shownDays.map(({ day, n }) => h("button", { type: "button", role: "tab", "aria-selected": String(n === app.weekDay),
      class: day.today ? "is-today" : null, onClick: () => turn(() => { app.weekDay = n; }, ".day-picker") },
      h("span", { class: "dn", text: dayShort(n) }), h("span", { class: "dc", text: String(day.lectures.length) })))), 1);
  const lectures = chosen.lectures.map((lec, n) => enter(h("div", { class: "slot" },
    h("span", { class: "slot-time" }, h("b", { text: clock(lec.start) }), h("span", { text: clock(lec.end) })),
    h("div", { class: "slot-card mode-" + modeClass(lec.mode) },
      h("strong", { dir: "auto", text: courseName(lec) }),
      h("span", { class: "muted", text: [modeText(lec.mode, lec.place), lec.section ? t("section", { s: lec.section }) : ""].filter(Boolean).join(" · ") }))), n + 2));
  return h("div", { class: "page" }, head, picker,
    h("h2", { class: "day-title", text: dayName(app.weekDay) }),
    lectures.length ? h("div", { class: "slots" }, lectures) : emptyCard(t("noClassesDay")),
    w.reminders_ended ? h("div", { class: "lectures-end" }, lectureButton("resume", "lectOn"), h("span", { class: "muted small", text: t("lectOffTitle") }))
      : w.can_end ? h("div", { class: "lectures-end" }, lectureButton("stop", "lectStop")) : null);
}
