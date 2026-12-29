// Courses, one course, and Updates.
"use strict";

// ------------------------------------------------------------------ Courses and one course

function courseTone(c, now) {
  const a = c.absences;
  if (a && a.state === "deprived") return "danger";
  if (a && a.state === "limit") return "amber";
  if ((c.tasks || []).some((task) => task.late || (task.due && task.due - now < 24 * 3600))) return "amber";
  return "olive";
}

function courseNote(c, now) {
  const a = c.absences;
  if (a && a.state !== "ok") return [`${t("absOf", { n: a.count, m: a.allowed })}: ${absenceText(a)}`, a.state === "deprived" ? "danger" : a.state === "limit" ? "amber" : ""];
  const task = (c.tasks || [])[0];
  if (task) {
    const seconds = task.due ? task.due - now : null;
    const end = task.late ? t("overdue") : task.opens > now ? t("opens", { x: fmtSpan(task.opens - now) }) : seconds !== null ? fmtLeft(seconds) : "";
    return [[task.name, end].filter(Boolean).join(" · "), seconds !== null && seconds < 24 * 3600 ? "amber" : ""];
  }
  return [t("nothingDue"), ""];
}

function courseHref(name) {
  return "#course/" + encodeURIComponent(name);
}

function coursesSwitch() {
  /* Courses, their marks and their absences are one place with three views. */
  const here = app.tab === "grades" ? "grades" : app.tab === "attendance" ? "attendance" : "courses";
  return enter(h("div", { class: "seg wide phone-switch", role: "tablist", "aria-label": t("courses") },
    [["courses", t("courses")], ["grades", t("marksTab")], ["attendance", t("absences")]].map(([name, label]) =>
      h("a", { href: "#" + name, role: "tab", "aria-selected": String(here === name), text: label }))), 1);
}

function viewCourses(cs) {
  const now = cs.now;
  const head = pageHead(t("yourCourses"), t("termLine", { n: cs.courses.length }));
  if (!cs.courses.length) return h("div", { class: "page" }, head, coursesSwitch(), enter(emptyCard(t("noCourses")), 2));
  const rows = cs.courses.map((c) => {
    const [note, noteTone] = courseNote(c, now);
    const [mark, markLabel] = marksSummary(c.marks);
    return h("a", { href: courseHref(c.name), class: "course-row tone-" + courseTone(c, now) },
      h("span", { class: "tone-bar", "aria-hidden": "true" }),
      h("span", { class: "body" },
        h("span", { class: "title", dir: "auto" }, inLang(c.name, c.name_ar),
          c.absences && c.absences.state === "deprived" ? h("span", { class: "barred", text: t("barred") }) : null),
        c.next ? h("span", { class: "sub", text: nextText(c.next, now) }) : null,
        h("span", { class: "cnote " + noteTone, dir: "auto", text: note })),
      h("span", { class: "mark" }, h("b", { text: mark }), h("span", { text: markLabel })));
  });
  return h("div", { class: "page" }, head, coursesSwitch(), enter(card({ class: "card list courses-list" }, rows), 2));
}

function viewCourse(cs, name) {
  const c = cs.courses.find((x) => x.name === name);
  if (!c) return h("div", { class: "page" }, pageHead(t("courses")), emptyCard(t("courseMissing")));
  const now = cs.now;
  const slots = c.slots || [];
  const section = (slots.find((s) => s.section) || {}).section;
  const sub = [(c.teachers || []).join(" / "), Array.from(new Set(slots.map((s) => dayShort(["sun", "mon", "tue", "wed", "thu", "fri", "sat"].indexOf(s.day))))).join(prefs.lang === "ar" ? "، " : ", "),
    section ? t("section", { s: section }) : "", c.marks && c.marks.hours ? hours(c.marks.hours) : ""].filter(Boolean).join(" · ");
  let i = 1;
  const parts = [pageHead(inLang(c.name, c.name_ar), sub)];
  if (c.next) {
    parts.push(enter(card({ class: "card next-class", "aria-label": t("nextClass") },
      h("div", { class: "grow" }, h("span", { class: "label", text: t("nextClass") }),
        h("strong", { text: `${fmtWeekday(c.next.starts)} ${fmtTime(c.next.starts)} – ${fmtTime(c.next.ends)}` }),
        h("span", { class: "muted", text: modeText(c.next.mode, c.next.place) })),
      h("div", { class: "row-actions" }, joinButton(c.next.join, "mini-btn strong"), h("a", { href: "#week", class: "mini-btn", text: t("week") }))), i++));
  }
  const a = c.absences;
  if (a) {
    parts.push(enter(card({ class: "card absence-card state-" + a.state, "aria-label": t("absences") },
      h("div", { class: "line" },
        h("div", { class: "grow" }, h("strong", { text: t("absOf", { n: a.count, m: a.allowed }) }), h("span", { text: absenceText(a) })),
        stepper(c.name, a)),
      absenceCells(a),
      h("button", { type: "button", class: "text-btn limit-btn", onClick: () => openSheet({ kind: "limit", course: c.name, allowed: a.allowed, rule: a.rule, label: inLang(c.name, c.name_ar) }),
        text: t("changeLimit") })), i++));
  }
  const m = c.marks;
  if (m) {
    const lines = marksLines(m);
    const mismatch = m.parts && m.parts.mismatch;
    parts.push(enter(card({ class: "card marks-card", "aria-label": t("marksSoFar") },
      h("div", { class: "line head" }, h("strong", {}, t("marksSoFar"), infoButton("marksSoFar")),
        h("button", { type: "button", class: "text-btn", onClick: () => openMarks(m.key), text: t("changeMarks") })),
      (m.parts && m.parts.ask || []).map((q) => h("div", { class: "note quiz-ask" },
        h("p", { text: t("partsAsk", { typed: q.typed, name: q.name, mark: frac(num(q.got), num(q.out_of)) }) }),
        h("div", { class: "btn-row" },
          h("button", { type: "button", class: "mini-btn strong", onClick: () => answerQuiz(m.key, q.key, "same"), text: t("partsSame") }),
          h("button", { type: "button", class: "mini-btn", onClick: () => answerQuiz(m.key, q.key, "separate"), text: t("partsSeparate") })))),
      m.parts && m.parts.suspect && m.coursework ? h("p", { class: "note amber", text: t("partsSuspect", { x: frac(num(m.coursework.got), num(m.coursework.out_of)) }) }) : null,
      mismatch ? h("p", { class: "note amber", text: t("partsMismatch", { own: frac(num(mismatch.own), num(mismatch.own_out)), site: frac(num(mismatch.site), num(mismatch.site_out)) }) }) : null,
      lines.length ? lines.map(([k, v], n) => h("div", { class: "line kv" }, h("span", { text: k }), h("span", { class: "num", text: v }),
        m.typed && n === lines.length - 1 ? h("button", { type: "button", class: "text-btn", onClick: () => removeTyped(m.key), text: t("removeTyped") }) : null))
        : h("p", { class: "muted", text: t("noMarks") }),
      h("div", { class: "line foot-line" }, h("span", {}, `${t("bestReach")}: `, h("b", { text: num(m.ceiling) })),
        link("#need/" + encodeURIComponent(m.key), t("need")))), i++));
  }
  if (c.quizzes && c.quizzes.length) {
    parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("quizzesTitle"), infoButton("quizzesTitle")),
      card({ class: "card list quiz-list" }, c.quizzes.map((q) => row({ href: safeUrl(q.url) },
        h("span", { class: "tile " + (q.got === null ? "" : "olive") }, icon("check", 18)),
        rowText(q.name, q.got === null ? t("quizNotMarked") : frac(num(q.got), num(q.out_of))))))), i++));
  }
  parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("toDo")),
    card({ class: "card list" }, c.tasks.length ? c.tasks.map((task) => h("div", { class: "row-wrap" }, taskRow(task, now),
      h("div", { class: "row-actions" }, remindButton(`${task.name} · ${inLang(c.name, c.name_ar)}`, task.due))))
      : h("p", { class: "empty", text: t("nothingDue") }))), i++));
  if (c.updates.length) {
    parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("latest")),
      card({ class: "card list" }, c.updates.map((e) => row({ href: safeUrl(e.url) },
        feedTile(e),
        rowText(feedTitle(e), fmtSpan(e.at - Date.now() / 1000)))))), i++));
  }
  return h("div", { class: "page narrow" }, parts);
}

function marksLines(m) {
  /* A course's marks part by part, as the university gives them: the coursework (as the site has it), the midterm or
     the quizzes typed for a course without one, participation (the rest of the coursework), the final exam (the
     course mark less the coursework) and the course mark. A part not known yet is left out. */
  const p = m.parts || {};
  const of = (x) => frac(num(x.got), num(x.out_of));
  const lines = [];
  if (m.coursework) lines.push([t("courseworkRow"), of(m.coursework)]);
  if (p.no_midterm) lines.push([t("partsMidterm"), t("partsNoMid")]);
  else if (m.midterm) lines.push([t("partsMidterm"), of(m.midterm)]);
  (p.quizzes || []).forEach((q) => lines.push([q.name, of(q)]));
  (p.online || []).forEach((q) => lines.push([t("partsOnline", { x: q.name }), of(q)]));
  if (p.participation) lines.push([t("partsParticipation"), of(p.participation)]);
  if (p.final) lines.push([t("partsFinal"), of(p.final)]);
  if (m.grade !== null && m.grade !== undefined) lines.push([m.official ? t("partsTotal") : m.typed ? t("typedMark") : t("yourMark"), `${num(m.grade)} / 100`]);
  return lines;
}

async function answerQuiz(course, key, answer) {
  /* "Is the quiz you typed this e-learning one?": same (counted once, as typed) or different (both count). */
  try {
    const answer_ = await post("/api/marks", { course, quiz: { key, answer } });
    if (answer_.ok) { app.changedAt.grades = Date.now(); await Promise.all([loadTab("courses"), loadTab("grades")]); notify(t("saved")); render(); }
    else if (answer_.status !== 401) notify(answer_.body.error || t("actionFailed"));
  } catch (e) { notify(t("offline")); }
}

async function removeTyped(key) {
  /* A final mark typed by hand is taken back: only the official one, from the portal, counts as a final mark. */
  try {
    const answer = await post("/api/marks", { course: key, clear_grade: true });
    if (answer.ok) { app.changedAt.grades = Date.now(); await Promise.all([loadTab("courses"), loadTab("grades")]); notify(t("saved")); render(); }
    else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
  } catch (e) { notify(t("offline")); }
}

function openMarks(key) {
  /* The marks sheet for one course of gpa.json (by its key there), or for the first when none is named. */
  if (!app.grades) { loadTab("grades").then(() => { if (app.grades) openMarks(key); }); return; }
  const list = app.grades.courses || [];
  const c = key ? list.find((x) => x.name === key) : list[0];
  if (!c) { notify(t("courseMissing")); return; }             // never a different course than the one tapped
  const base = c.coursework;               // never the midterm: saved here, it would become the whole coursework
  const p = c.parts || {};
  openSheet({ kind: "marks", course: c.name, got: base ? base.got : "", out_of: base ? base.out_of : "",
    got0: base ? base.got : "", out0: base ? base.out_of : "", ...midtermFields(c),
    no_midterm: !!p.no_midterm, quizzes: (p.quizzes || []).map((q) => ({ ...q })) });
}

function midtermFields(c) {
  /* The midterm mark you typed yourself for a course (empty when the site's is used), out of 30 unless you said. */
  const mine = c && c.typed_midterm;
  const got = mine ? mine.got : "", outOf = mine ? mine.out_of : 30;
  return { mid: got, mid_out: outOf, mid0: got, midOut0: outOf };
}

// ------------------------------------------------------------------ Updates

const FEED_ICON = { message: "chat", notification: "bell", moodle: "file", grade: "grades", reminder: "clock", lecture: "clock", alert: "lock", signin: "lock", other: "bell" };
const FEED_TONE = { message: "info", notification: "amber", moodle: "olive", grade: "amber", reminder: "", lecture: "info", alert: "danger", signin: "amber", other: "" };
// a Moodle item by the kind of page its address names, a notice of the bot by what it is about: each its own picture
const MOODLE_ICON = [["/mod/assign/", "task"], ["/mod/quiz/", "quiz"], ["/mod/forum/", "chat"], ["/mod/folder/", "folder"],
  ["/mod/page/", "record"], ["/mod/resource/", "file"], ["/mod/url/", "link"]];
// a problem first (it may name what failed: "Auto Check-in Failed"), then its end ("I restarted it"), then the subject
const OTHER_ICON = [[/restarted it|is back|back to normal|fine again|reads normally/i, "check", "olive"],
  [/fail|isn't responding|not responding|is broken|needs attention|looks different|could not|absent/i, "warning", "amber"],
  [/balance/i, "wallet", ""], [/attendance|checked in|check-in/i, "attendance", "olive"],
  [/registration/i, "register", "olive"], [/open tasks/i, "task", ""], [/schedule|timetable/i, "week", ""]];

function feedLook(e) {
  /* [icon, tone] of an update. */
  const title = String(e.title || "");
  if (e.kind === "moodle") {
    if (/^new video/i.test(title)) return ["video", FEED_TONE.moodle];
    const url = String(e.url || ""), hit = MOODLE_ICON.find(([part]) => url.includes(part));
    return [hit ? hit[1] : "file", FEED_TONE.moodle];
  }
  const other = e.kind === "other" ? OTHER_ICON.find(([re]) => re.test(title)) : null;
  return other ? [other[1], other[2]] : [FEED_ICON[e.kind] || "bell", FEED_TONE[e.kind] || ""];
}

function feedTile(e) {
  const [name, tone] = feedLook(e);
  return h("span", { class: "tile " + tone }, icon(name, 18));
}
/* What each kind of update offers. A reminder: from a university notification, a doctor's message or a Moodle item,
   never from a problem of the bot, a lecture about to start, or a reminder itself. */
const FEED_REMIND = new Set(["message", "notification", "moodle", "grade", "other"]);
/* Moodle is what Moodle tells: its items and its own notifications (a submission received). Marks is every mark: the
   exams sites' (kind "grade"), and Moodle's, told by their headline (media.py, inbox.py): a grade posted, your mark
   found in a file, an instructor marking your work. */
const MARK_TITLE = /^(Grade Posted|Marks Detected|Instructor Feedback)/;
const FROM_MOODLE = ["moodle", "notification"];
const FILTERS = [["all", () => true], ["messages", (e) => e.kind === "message"], ["moodle", (e) => FROM_MOODLE.includes(e.kind)],
                 ["marksFilter", (e) => e.kind === "grade" || (FROM_MOODLE.includes(e.kind) && MARK_TITLE.test(e.title || ""))],
                 ["other", (e) => !["message", "grade", ...FROM_MOODLE].includes(e.kind)]];

const feedOpen = new Set();                 // the cards opened with "Read more": kept across redraws, forgotten on reload

function clampedText(key, cls, ...kids) {
  /* A text of at most four lines. When it is longer, "Read more" opens all of it and "Show less" folds it back. The
     button appears only if the text really is cut (measured once on the screen), so a short text never has one. */
  const open = feedOpen.has(key);
  const p = h("p", { class: cls + " feed-text" + (open ? " open" : ""), dir: "auto" }, ...kids);
  const more = h("button", { type: "button", class: "text-btn feed-more", hidden: !open || null, "aria-expanded": String(open),
    text: open ? t("showLess") : t("readMore"),
    onClick: () => { if (feedOpen.has(key)) feedOpen.delete(key); else feedOpen.add(key); render(); } });
  if (!open) whenDrawn(() => { if (p.isConnected && p.scrollHeight > p.clientHeight + 1) more.hidden = false; });
  return [p, more];
}

// an address in a text, with the site written before it when a link of a message reads "site (address)"
const TEXT_LINK = /(?:([\w.-]+) \()?(https:\/\/[^\s<>"]+)/g;

function feedWords(e, text) {
  /* The text of an update with its addresses as links that show the site, not the whole long address. Built as
     elements, nothing is read as HTML. A press opens it, and reads the update after (which redraws the card). */
  const out = [];
  let done = 0;
  for (const found of text.matchAll(TEXT_LINK)) {
    let address = found[2].replace(/[.,;:!?'\]]+$/, "");
    while (address.endsWith(")") && address.split("(").length < address.split(")").length) address = address.slice(0, -1);
    if (!safeUrl(address) || address.includes("…")) continue;                        // a cut one leads nowhere
    const site = new URL(address).hostname;
    let from = found.index + found[0].length - found[2].length, to = from + address.length;
    if (found[1] === site && text[to] === ")") { from = found.index; to += 1; }      // the site once, not twice
    out.push(text.slice(done, from), h("a", { class: "small-link", href: address, target: "_blank", rel: "noopener noreferrer",
      dir: "ltr", title: address, text: address.length <= 48 ? address.slice(8) : site + "/…",
      onClick: (ev) => { ev.stopPropagation(); setTimeout(() => markOneRead(e), 0); } }));
    done = to;
  }
  out.push(text.slice(done));
  return out;
}

function feedText(e) {
  /* The update's own text (clampedText), its timetable drawn under it. */
  // no divider lines; and no browser call log in an alert kept before it was left out of them
  const said = (e.kind === "alert" ? e.text.replace(/\n?Call log:.*(?:\n\s*(?:- |\d+ × ).*)*/g, "") : e.text).replace(/^━+\n?/gm, "");
  const lines = said.split("\n"), table = weekTable(lines);              // a timetable in the text is drawn, not typed
  const words = table ? lines.filter((l) => !l.trim().startsWith("|")).join("\n").trim() : said;
  // an item's update starts with its name: it stands out from the facts under it
  const named = ["moodle", "grade", "reminder"].includes(e.kind), end = named ? words.indexOf("\n") : -1;
  const [p, more] = clampedText(e.at + "|" + feedTitle(e), "",
    ...(end > 0 ? [h("span", { class: "feed-lead", dir: "auto" }, ...feedWords(e, words.slice(0, end))), ...feedWords(e, words.slice(end))]
      : feedWords(e, words)));
  p.hidden = !words;
  return [p, more, table];
}

function feedReminderNote(e) {
  /* A reminder made from an update holds all of it: its title and everything it says, so the reminder alone is enough
     (cut only at the note's own limit). */
  const limit = (app.tasks && app.tasks.note_limit) || 500;
  const said = String(e.text || "").replace(/^\u2501+\n?/gm, "").trim();
  const chars = Array.from(said ? feedTitle(e) + "\n" + said : feedTitle(e));       // an emoji is never cut in half
  return chars.length > limit ? chars.slice(0, limit - 1).join("") + "\u2026" : chars.join("");
}

function feedCard(e, now, fresh) {
  const url = safeUrl(e.url);
  const lecture = e.kind === "lecture", alert = e.kind === "alert";
  return h("article", { class: "card feed" + (fresh ? " fresh unread" : "") + (alert && e.danger ? " danger" : ""),
    onClick: () => markOneRead(e) },                         // a tap on an update reads it (opening Updates does not)
    feedTile(e),
    h("div", { class: "feed-body" },
      h("div", { class: "feed-top" }, h("strong", { dir: "auto", text: feedTitle(e) }), h("span", { class: "time", text: fmtSpan(e.at - now) })),
      e.text ? feedText(e) : null,
      h("div", { class: "feed-actions" },
        e.file_name ? h("button", { type: "button", class: "text-btn feed-file", title: e.file_name,
          "aria-label": t("openFile") + ": " + e.file_name, onClick: (ev) => openSaved(e, ev.currentTarget) }, icon("file", 15), t("openFile")) : null,
        e.picture && !lecture ? h("button", { type: "button", class: "text-btn feed-picture",
          onClick: () => openSheet({ kind: "feedpic", id: e.id, title: feedTitle(e) }) }, icon("file", 15), t("showPicture")) : null,
        url && !alert ? h("a", { class: "text-btn" + (lecture ? " feed-join" : ""), href: url, target: "_blank", rel: "noopener noreferrer" },
          icon("out", 15), t(lecture ? "join" : e.file_name ? "onMoodle" : "open")) : null,
        lecture ? h("a", { class: "text-btn", href: "#attendance" }, icon("check", 15), t("attendanceRecord")) : null,
        "done" in e ? doneButton(e) : null,
        FEED_REMIND.has(e.kind) ? h("button", { type: "button", class: "icon-btn small feed-remind", "aria-label": t("remindMe"), title: t("remindMe"),
          onClick: () => remindSheet(feedReminderNote(e)) }, icon("reminders", 18)) : null)));
}

const savedFiles = new Map();                 // a lecture file already fetched, so the next tap hands it over inside that tap

async function handOver(file) {
  /* The phone's own share sheet (Save to Files, Open in...), else a download. "again": the phone wants a fresh tap. */
  if (navigator.canShare && navigator.canShare({ files: [file] })) {
    try { await navigator.share({ files: [file], title: file.name }); return "ok"; }
    catch (err) {
      if (err && err.name === "AbortError") return "ok";               // closed by the person: nothing wrong
      if (err && err.name === "NotAllowedError") return "again";
    }
  }
  const url = URL.createObjectURL(file);
  const link = h("a", { href: url, download: file.name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  return "ok";
}

async function openSaved(e, button) {
  /* A lecture file the bot saved on the PC: fetched with this device's session and handed to the phone. Only the
     button's own words change meanwhile: the page is not redrawn and never leaves the screen it is on. */
  const say = (text) => { if (button && button.isConnected && button.lastChild) button.lastChild.textContent = text; };
  let file = savedFiles.get(e.id);
  if (!file) {
    if (e.opening) return;
    e.opening = true;
    if (button) button.disabled = true;
    say(t("openingFile"));
    try {
      const response = await fetch("/api/file/" + encodeURIComponent(e.id), { credentials: "same-origin" });
      if (response.status === 401) { app.paired = false; render(); return; }
      if (response.status === 413) { notify(t("fileTooBig")); return; }
      if (!response.ok) { notify(t("fileGone")); return; }
      const blob = await response.blob();
      file = new File([blob], e.file_name || "file", { type: blob.type || "application/octet-stream" });
      savedFiles.set(e.id, file);
    } catch (err) {
      notify(t("fileGone"));
      return;
    } finally {
      e.opening = false;
      if (button) button.disabled = false;
      say(t("openFile"));
    }
  }
  if ((await handOver(file)) === "again") say(t("tapToOpen"));
}

function doneButton(e) {
  /* Mark as done on Moodle: pressed, it says so while Moodle answers; a refusal is told. */
  const press = async () => {
    if (e.busy) return;
    e.busy = true;
    render();
    try {
      const answer = await post("/api/done", { id: e.id, done: !e.done });
      if (answer.ok) { e.done = answer.body.done; notify(e.done ? t("markedDone") : t("markedNotDone")); }
      else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
    } catch (err) {
      notify(t("offline"));
    } finally {
      e.busy = false;
      render();
    }
  };
  return h("button", { type: "button", class: "text-btn feed-done" + (e.done ? " on" : ""), "aria-pressed": String(!!e.done),
    disabled: e.busy || null, onClick: press }, icon(e.done ? "check" : "task", 15),
    e.busy ? t("markingDone") : e.done ? t("doneMark") : t("markDone"));
}

const MARK_WHAT = { midterm: "markMidterm", quiz: "markQuiz", assignment: "markAssignment" };

function marksList(course) {
  /* One course's marks, every one the bot knows (data.all_marks), each opening on Moodle when it has a page there. */
  return h("section", { class: "stack" }, h("h2", { class: "group-title", dir: "auto", text: inLang(course.course, course.course_ar) }),
    card({ class: "card list" }, course.rows.map((r) => row({ href: safeUrl(r.url) || null },
      rowText(r.name || t(MARK_WHAT[r.what]), r.name ? t(MARK_WHAT[r.what]) : ""),
      h("strong", { class: "mark-got", dir: "ltr", text: `${r.got} / ${r.out_of}` })))));
}

function viewUpdates(d) {
  const now = Date.now() / 1000;
  const pass = (FILTERS.find(([name]) => name === app.filter) || FILTERS[0])[1];
  const all = (d && Array.isArray(d.items) ? d.items : []);
  const items = all.filter(pass);
  const fresh = all.filter(isUnread).length;
  const startOfDay = new Date(); startOfDay.setHours(0, 0, 0, 0);
  const groups = [[t("groupNew"), items.filter(isUnread)],
    [t("groupToday"), items.filter((e) => !isUnread(e) && e.at >= startOfDay.getTime() / 1000)],
    [t("groupEarlier"), items.filter((e) => !isUnread(e) && e.at < startOfDay.getTime() / 1000)]];
  let i = 2;
  const head = pageHead(t("updates"), fresh ? t("nOfTotal", { n: fresh }) : t("allCaught"),
    fresh ? [h("button", { type: "button", class: "mini-btn", onClick: () => { markRead(); render(); }, text: t("markAllRead") })] : []);
  const filters = enter(h("div", { class: "chips filters", role: "tablist", "aria-label": t("updates") },
    FILTERS.map(([name]) => h("button", { type: "button", role: "tab", "aria-selected": String(app.filter === name),
      class: "chip" + (app.filter === name ? " on" : ""), onClick: () => turn(() => { app.filter = name; }, ".filters"), text: t(name) }))), 1);
  const marks = app.filter === "marksFilter" ? ((d && d.marks) || []).map((c) => enter(marksList(c), i++)) : [];
  const blocks = groups.filter(([, list]) => list.length).map(([title, list]) => enter(h("section", { class: "stack" },
    h("h2", { class: "group-title", text: title }),
    h("div", { class: "feed-list" }, list.map((e) => feedCard(e, now, isUnread(e))))), i++));
  return h("div", { class: "page narrow single" }, head, filters, marks,  // one list in time order: one column
    blocks.length || marks.length ? blocks : enter(emptyCard(t("inboxEmpty")), i),
    null);
}
