// The bottom sheets (a reminder, a mark, a picture, a code, a device, an info).
"use strict";

const REMINDER_DAYS = 400;            // a reminder is set at most this far ahead (actions.MAX_AHEAD)

// ------------------------------------------------------------------ sheets (a reminder, a check, a mark)

function openSheet(sheet) {
  app.sheet = sheet;
  renderSheet();
  // never a field (that would open the phone's keyboard); a question before a delete: Cancel, never the red answer
  const first = document.querySelector(sheet.kind === "ask" ? "#sheet .ask .btn:not(.danger-btn)" : "#sheet button");
  if (first) first.focus({ preventScroll: true });
}

function closeSheet() {
  // a note opened from inside a sheet goes back to that sheet, as it was
  const back = app.sheet && app.sheet.back;
  if (back) { openSheet(back); return; }
  app.sheet = null;
  renderSheet();
  if (app.stale) { app.stale = false; render(); }
}

let sheetShown = null, sheetToken = 0;              // the sheet on the screen; which closing is the latest

function renderSheet() {
  const holder = document.getElementById("sheet");
  document.body.classList.toggle("sheet-open", !!app.sheet);
  document.querySelector(".shell").inert = !!app.sheet;      // the page behind is out of reach, by keyboard too
  if (!app.sheet) { leaveSheet(holder); return; }
  const s = app.sheet;
  const body = s.kind === "marks" ? sheetMarks(s) : s.kind === "picture" ? sheetPicture(s)
    : s.kind === "code" ? sheetCode(s) : s.kind === "signin" ? sheetSignin(s) : s.kind === "device" ? sheetDevice(s) : s.kind === "info" ? sheetInfo(s) : s.kind === "regclash" ? sheetRegClash(s) : s.kind === "feedpic" ? sheetFeedPicture(s) : s.kind === "regconfirm" ? sheetRegConfirm(s) : s.kind === "regcell" ? sheetRegCell(s) : s.kind === "planpair" ? sheetPlanPair(s) : s.kind === "regpref" ? sheetRegPref(s) : s.kind === "limit" ? sheetLimit(s) : s.kind === "ask" ? sheetAsk(s) : sheetReminder(s);
  const box = holder.querySelector(".sheet:not(.leaving)");
  if (box && sheetShown === s) {
    // the same sheet changed (a time picked, a quiz added): its content changes in place; it does not slide up again
    // nor go back to its top
    const top = box.scrollTop;
    box.setAttribute("aria-label", body.label);
    box.replaceChildren(h("span", { class: "grabber", "aria-hidden": "true" }), body.el);
    box.scrollTop = top;
    return;
  }
  sheetShown = s;
  sheetToken++;
  holder.replaceChildren(
    h("div", { class: "scrim", onClick: closeSheet }),
    h("section", { class: "sheet", role: "dialog", "aria-modal": "true", "aria-label": body.label },
      h("span", { class: "grabber", "aria-hidden": "true" }), body.el));
}

function leaveSheet(holder) {
  /* A sheet closing slides away and its shade fades (at once with motion reduced); what is behind is usable at once. */
  sheetShown = null;
  const token = ++sheetToken;
  const parts = [...holder.children];
  if (!parts.length) return;
  // the focus leaves with it: a key pressed again on the button that closed it never acts a second time
  if (holder.contains(document.activeElement)) document.getElementById("main").focus({ preventScroll: true });
  if (lessMotion()) { holder.replaceChildren(); return; }
  parts.forEach((el) => { el.classList.add("leaving"); el.inert = true; });   // seen leaving, no longer usable
  setTimeout(() => { if (token === sheetToken) holder.replaceChildren(); }, 240);
}

function quickTimes(s) {
  const now = Date.now() / 1000;
  const at = (days, hour) => { const d = new Date(); d.setDate(d.getDate() + days); d.setHours(hour, 0, 0, 0); return d.getTime() / 1000; };
  const times = [["in1h", Math.ceil((now + 3600) / 300) * 300]];
  if (at(0, 21) > now + 1800) times.push(["tonight", at(0, 21)]);
  times.push(["tomorrow", at(1, 8)]);
  if (s.dueAt && s.dueAt - 3 * 3600 > now + 600) times.push(["beforeDue", s.dueAt - 3 * 3600]);
  const c = (app.tasks && app.tasks.choices) || {};
  if (c.campus && c.campus > now) times.push(["campusDay", c.campus]);
  if (c.lecture && c.lecture.at > now) times.push(["beforeLecture", c.lecture.at]);
  return times.slice(0, 6);
}

function sheetReminder(s) {
  const note = h("textarea", { class: "field", rows: 2, maxlength: (app.tasks && app.tasks.note_limit) || 500, dir: "auto",
    placeholder: t("reminderPlaceholder"), "aria-label": t("newReminder") });
  note.value = s.note || "";
  note.addEventListener("input", () => { s.note = note.value; });
  const soon = Date.now() / 1000, farthest = soon + REMINDER_DAYS * 86400;     // the server's own limit (actions.MAX_AHEAD)
  const picker = h("input", { type: "datetime-local", class: "field", "aria-label": t("pickTime"), min: localInput(soon), max: localInput(farthest) });
  if (s.pick && s.due) picker.value = localInput(s.due);
  picker.addEventListener("change", () => {
    const [day, time] = picker.value.split("T");          // read as local time, in every browser
    const [y, mo, d] = (day || "").split("-").map(Number), [hh, mm] = (time || "").split(":").map(Number);
    const at = new Date(y, mo - 1, d, hh, mm).getTime() / 1000;
    s.due = Number.isFinite(at) ? at : null;
    submit.textContent = s.due ? t("setFor", { x: fmtWhen(s.due) }) : t("setReminder");
  });
  const chips = timeChips(s);
  const submit = h("button", { type: "button", class: "btn primary", disabled: app.busy.reminder || null,
    text: s.due ? t("setFor", { x: fmtWhen(s.due) }) : t("setReminder"),
    onClick: async () => {
      if (!(s.note || "").trim()) { notify(t("writeFirst")); return; }
      if (!s.due) { notify(t("pickFirst")); return; }
      if (s.due >= farthest) { notify(t("pickSooner", { n: REMINDER_DAYS })); return; }
      app.busy.reminder = true;
      const done = s.id
        ? await reminderAction({ action: "edit", id: s.id, note: s.note, due: s.due }, t("reminderChanged", { x: fmtWhen(s.due) }))
        : await reminderAction({ action: "add", note: s.note, due: s.due }, t("reminderSet", { x: fmtWhen(s.due) }));
      app.busy.reminder = false;
      if (done) closeSheet(); else renderSheet();
    } });
  const title = s.id ? t("editReminder") : t("newReminder");
  return { label: title, el: h("div", { class: "sheet-body" },
    h("h2", { text: title }), note,
    h("span", { class: "label", text: t("when") }),
    h("div", { class: "time-grid" }, chips),
    h("button", { type: "button", class: "text-btn" + (s.pick ? " on" : ""), onClick: () => { s.pick = true; s.due = null; renderSheet(); } }, t("pickTime")),
    s.pick ? picker : null, submit) };
}

function timeChips(s) {
  return quickTimes(s).map(([key, due]) => {
    const chosen = !s.pick && s.due === due;
    return h("button", { type: "button", class: "time-chip" + (chosen ? " on" : ""), "aria-pressed": String(chosen),
      onClick: () => { s.due = due; s.pick = false; renderSheet(); } },
      h("b", { text: t(key) }), h("span", { text: fmtWhen(due) }));
  });
}

function localInput(ts) {
  const d = new Date(ts * 1000), pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function offerCode(waiting, force) {
  /* Your sign-in waits for its verification code: the sheet opens by itself, once per wait (a refused code is a new
     wait); the notification's link (#code) opens it again. */
  if (!waiting || !waiting.since || (app.sheet && app.sheet.kind !== "code")) return;
  if (app.codeSeen === waiting.since && !force) return;
  app.codeSeen = waiting.since;
  if (app.sheet && app.sheet.kind === "code") { app.sheet.waiting = waiting; renderSheet(); return; }
  openSheet({ kind: "code", waiting, value: "" });
}

function watchCode(times) {
  /* After a code went: look a while longer — a refused one is asked again at once, and the sheet comes back. */
  if (times <= 0) return;
  setTimeout(async () => {
    try {
      const now = await api("/api/portal-code");
      if (now && now.waiting) { offerCode(now.waiting); return; }
    } catch (e) { /* offline a moment */ }
    watchCode(times - 1);
  }, 3000);
}

function sheetCode(s) {
  clearTimeout(app.codeTimer);
  app.codeTimer = setTimeout(async () => {               // answered on another device, or the wait ran out: the sheet goes
    if (app.sheet !== s) return;
    try {
      const now = await api("/api/portal-code");
      if (app.sheet !== s) return;
      if (now && !now.waiting) { closeSheet(); return; }
      if (now && now.waiting && now.waiting.since !== s.waiting.since) { s.waiting = now.waiting; app.codeSeen = now.waiting.since; renderSheet(); return; }
      const left = document.querySelector("#sheet .code-minutes");
      if (left) left.textContent = t("codeMinutes", { n: Math.max(0, Math.ceil((s.waiting.until - Date.now() / 1000) / 60)) });
    } catch (e) { /* offline a moment: the next look */ }
    sheetCode(s);
  }, 3000);
  const field = h("input", { type: "text", class: "field code-field", inputmode: "numeric", autocomplete: "one-time-code",
    maxlength: 14, "aria-label": t("codeField"), placeholder: "••••••" });
  field.value = s.value;
  field.addEventListener("input", () => { s.value = field.value; });
  const send = async () => {
    const code = s.value.trim();
    if (!code || s.busy) return;
    s.busy = true;
    try {
      const answer = await post("/api/portal-code", { code });
      if (answer.ok) { s.value = ""; notify(t("codeSent")); closeSheet(); watchCode(14); return; }
      if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
      if (answer.status === 409) closeSheet();
    } catch (e) {
      notify(t("offline"));
    } finally {
      s.busy = false;
    }
  };
  field.addEventListener("keydown", (e) => { if (e.key === "Enter") send(); });
  const minutes = Math.max(0, Math.ceil((s.waiting.until - Date.now() / 1000) / 60));
  return { label: t("codeTitle"), el: h("div", { class: "sheet-body" },
    h("h2", { text: t("codeTitle") }),
    h("p", { class: "muted", text: t("codeLead") }),
    s.waiting.rejected ? h("div", { class: "note amber", text: t("codeRejected") }) : null,
    field,
    h("span", { class: "muted small code-minutes", text: t("codeMinutes", { n: minutes }) }),
    h("div", { class: "btn-row" },
      h("button", { type: "button", class: "btn primary", onClick: send, text: t("codeSend") }),
      h("button", { type: "button", class: "btn", onClick: closeSheet, text: t("close") }))) };
}

function signinKey(w) { return w ? [w.since, w.step, w.expects].join(":") : ""; }     // step: each new question

function offerSignin(waiting, force) {
  /* A Microsoft sign-in waits for you: its sheet opens by itself, once per step (approve, then a code, then a refused
     code); the notification's link (#signin) opens it again. */
  if (!waiting || !waiting.since || (app.sheet && app.sheet.kind !== "signin")) return;
  if (app.signinSeen === signinKey(waiting) && !force) return;
  app.signinSeen = signinKey(waiting);
  if (app.sheet && app.sheet.kind === "signin") { app.sheet.waiting = waiting; renderSheet(); return; }
  openSheet({ kind: "signin", waiting, value: "" });
}

function watchSignin(times) {
  /* After an answer went: look a while longer — Microsoft may ask for a code next, or refuse one. */
  if (times <= 0) return;
  setTimeout(async () => {
    try {
      const now = await api("/api/signin");
      if (now && now.waiting && signinKey(now.waiting) !== app.signinSeen) { offerSignin(now.waiting); return; }
    } catch (e) { /* offline a moment */ }
    watchSignin(times - 1);
  }, 3000);
}

function sheetSignin(s) {
  clearTimeout(app.signinTimer);
  app.signinTimer = setTimeout(async () => {             // answered on another device, done, or the wait ran out: the sheet goes
    if (app.sheet !== s) return;
    try {
      const now = await api("/api/signin");
      if (app.sheet !== s) return;
      if (now && !now.waiting) { closeSheet(); return; }
      if (now && signinKey(now.waiting) !== signinKey(s.waiting)) { s.waiting = now.waiting; app.signinSeen = signinKey(now.waiting); renderSheet(); return; }
      const left = document.querySelector("#sheet .code-minutes");
      if (left) left.textContent = t("codeMinutes", { n: Math.max(0, Math.ceil((s.waiting.until - Date.now() / 1000) / 60)) });
    } catch (e) { /* offline a moment: the next look */ }
    sheetSignin(s);
  }, 3000);
  const answer = async (body, done) => {
    if (s.busy) return;
    s.busy = true;
    try {
      const reply = await post("/api/signin", body);
      if (reply.ok) { s.value = ""; notify(done); closeSheet(); watchSignin(40); return; }
      if (reply.status !== 401) notify(reply.body.error || t("actionFailed"));
      if (reply.status === 409) closeSheet();
    } catch (e) {
      notify(t("offline"));
    } finally {
      s.busy = false;
    }
  };
  const minutes = Math.max(0, Math.ceil((s.waiting.until - Date.now() / 1000) / 60));
  const left = h("span", { class: "muted small code-minutes", text: t("codeMinutes", { n: minutes }) });
  if (s.waiting.expects === "code") {
    const field = h("input", { type: "text", class: "field code-field", inputmode: "numeric", autocomplete: "one-time-code",
      maxlength: 12, "aria-label": t("codeField"), placeholder: "••••••" });
    field.value = s.value;
    field.addEventListener("input", () => { s.value = field.value; });
    const send = () => { if (s.value.trim()) answer({ code: s.value.trim() }, t("codeSent")); };
    field.addEventListener("keydown", (e) => { if (e.key === "Enter") send(); });
    return { label: t("signinTitle"), el: h("div", { class: "sheet-body" },
      h("h2", { text: t("signinTitle") }),
      h("p", { class: "muted", text: t("signinCodeLead") }),
      s.waiting.rejected ? h("div", { class: "note amber", text: t("signinRejected") }) : null,
      field, left,
      h("div", { class: "btn-row" },
        h("button", { type: "button", class: "btn primary", onClick: send, text: t("codeSend") }),
        h("button", { type: "button", class: "btn", onClick: closeSheet, text: t("close") }))) };
  }
  return { label: t("signinTitle"), el: h("div", { class: "sheet-body" },
    h("h2", { text: t("signinTitle") }),
    h("p", { class: "muted", text: s.waiting.number ? t("signinNumberLead") : t("signinApproveLead") }),
    left,
    h("div", { class: "btn-row" },
      h("button", { type: "button", class: "btn", onClick: () => answer({ choice: "sms" }, t("signinSmsSent")), text: t("signinSms") }),
      h("button", { type: "button", class: "btn primary", onClick: closeSheet, text: t("close") }))) };
}

async function fileAsDataUrl(path) {
  /* A file of the app as a data: URL (the page's rules allow those for pictures; a blob: URL is not allowed). */
  const response = await fetch(path, { credentials: "same-origin" });
  if (response.status === 401) { app.paired = false; render(); return null; }
  if (!response.ok) throw new Error("HTTP " + response.status);
  return blobAsDataUrl(await response.blob());
}

function blobAsDataUrl(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

/* Pictures kept on this device (your photo, the timetable): shown at once, whole, from the copy; the PC is asked
   with the copy's tag whether it changed (no body when it did not), and a new one replaces it once it is whole. */
const pictures = {};                                     // name -> { tag, url, v }

async function keptPicture(name) {
  if (!pictures[name]) {
    const saved = await store.read("pic:" + name);
    if (saved && typeof saved.url === "string" && saved.url.startsWith("data:image/") && !pictures[name]) pictures[name] = saved;
  }
  return pictures[name] || null;
}

const asking = {};                                       // name -> the question under way (one at a time)

function freshPicture(name, path, v) {
  /* The picture `name` as the PC has it now; the kept copy when it did not change. Resolves to its data: URL. */
  if (asking[name]) return asking[name];
  asking[name] = (async () => {
    const was = await keptPicture(name);
    const response = await fetch(path, { credentials: "same-origin", cache: "no-store",
      headers: was && was.tag ? { "If-None-Match": was.tag } : {} });
    if (response.status === 304 && was) { if (v !== undefined && was.v !== v) { was.v = v; store.set("pic:" + name, was); } return was.url; }
    if (response.status === 401) { app.paired = false; dropSaved(); render(); return null; }
    if (!response.ok) throw new Error("HTTP " + response.status);
    const url = await blobAsDataUrl(await response.blob());
    pictures[name] = { tag: response.headers.get("ETag") || "", url, v };
    store.set("pic:" + name, pictures[name]);
    return url;
  })().finally(() => { delete asking[name]; });
  return asking[name];
}

function sheetPicture(s) {
  /* The weekly timetable as a picture (press and hold to save it on a phone), and its PDF. */
  if (!s.started) {
    s.started = true;
    if (pictures.timetable) s.url = pictures.timetable.url;              // the kept copy at once; the PC asked meanwhile
    freshPicture("timetable", "/api/timetable.png").then((url) => { if (url !== s.url) { s.url = url; s.failed = !url; } })
      .catch(() => { if (!s.url) s.failed = true; }).finally(() => { if (app.sheet === s) renderSheet(); });
  }
  const savePdf = async () => {
    if (s.pdfBusy) return;
    s.pdfBusy = true;
    try {
      const url = await fileAsDataUrl("/api/timetable.pdf");
      if (url) h("a", { href: url, download: "Weekly Timetable.pdf" }).click();
    } catch (e) {
      notify(t("actionFailed"));
    } finally {
      s.pdfBusy = false;
    }
  };
  return { label: t("timetablePicture"), el: h("div", { class: "sheet-body" },
    h("h2", { text: t("timetablePicture") }),
    s.url ? h("img", { class: "timetable-img", src: s.url, alt: t("timetablePicture") })
      : s.failed ? h("p", { class: "muted", text: t("noTimetablePicture") }) : h("div", { class: "loading" }, h("span", { class: "spinner" })),
    s.url ? h("p", { class: "muted small", text: t("holdToSave") }) : null,
    h("div", { class: "btn-row" },
      s.url ? h("button", { type: "button", class: "btn primary", onClick: savePdf }, icon("file", 18), t("savePdf")) : null,
      h("button", { type: "button", class: "btn", onClick: closeSheet, text: t("close") }))) };
}

function sheetFeedPicture(s) {
  /* The picture an update was sent with, as the bot saw it (press and hold to save it on a phone); with `path`, another
     picture of the app (Register's look at the portal's page). */
  if (!s.started) {
    s.started = true;
    fileAsDataUrl(s.path || "/api/picture/" + encodeURIComponent(s.id)).then((url) => { s.url = url; s.failed = !url; })
      .catch(() => { s.failed = true; }).finally(() => { if (app.sheet === s) renderSheet(); });
  }
  return { label: t("showPicture"), el: h("div", { class: "sheet-body" },
    h("h2", { dir: "auto", text: s.title }),
    s.url ? h("img", { class: "timetable-img", src: s.url, alt: s.title })
      : s.failed ? h("p", { class: "muted", text: t("pictureGone") }) : h("div", { class: "loading" }, h("span", { class: "spinner" })),
    s.url ? h("p", { class: "muted small", text: t("holdToSave") }) : null,
    h("button", { type: "button", class: "btn", onClick: closeSheet, text: t("close") })) };
}

function sheetAsk(s) {
  /* A question before something that cannot be undone, in the app's own sheet (never the browser's grey box): what
     it is about, the red answer, and Cancel. */
  const yes = () => { closeSheet(); s.yes(); };
  return { label: s.title, el: h("div", { class: "sheet-body ask" }, h("h2", { text: s.title }),
    s.text ? h("p", { class: "info-text", dir: "auto", text: s.text }) : null,
    h("button", { type: "button", class: "btn danger-btn sure", onClick: yes, text: s.yesText }),
    h("button", { type: "button", class: "btn", onClick: closeSheet, text: t("cancel") })) };
}

function sheetLimit(s) {
  /* How many absences a course allows: the rule's number, unless your instructor says otherwise. */
  const save = async (limit) => {
    if (app.busy.limit) return;
    app.busy.limit = true;
    try {
      const answer = await post("/api/absences", { course: s.course, limit });
      if (answer.ok) { app.changedAt.week = Date.now(); if (answer.body.days) app.week = answer.body; await loadTab("courses"); notify(t("saved")); closeSheet(); render(); }
      else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
    } catch (e) { notify(t("offline")); } finally { app.busy.limit = false; }
  };
  const bump = (n) => { s.allowed = Math.min(12, Math.max(1, s.allowed + n)); renderSheet(); };
  return { label: t("changeLimit"), el: h("div", { class: "sheet-body" }, h("h2", { dir: "auto", text: s.label }),
    h("p", { class: "info-text", text: t("limitAbout", { n: s.rule }) }),
    h("div", { class: "limit-pick" },
      h("button", { type: "button", class: "mini-btn", "aria-label": t("absLess"), disabled: s.allowed <= 1 || null, onClick: () => bump(-1) }, icon("minus", 18)),
      h("strong", { class: "num", text: String(s.allowed) }),
      h("button", { type: "button", class: "mini-btn", "aria-label": t("absMore"), disabled: s.allowed >= 12 || null, onClick: () => bump(1) }, icon("plus", 18))),
    h("button", { type: "button", class: "btn primary", onClick: () => save(s.allowed), text: t("save") }),
    h("button", { type: "button", class: "btn", onClick: () => save(null), text: t("limitRule", { n: s.rule }) })) };
}

function sheetMarks(s) {
  const grades = app.grades && app.grades.courses || [];
  const select = h("select", { class: "field", "aria-label": t("course") },
    grades.map((c) => h("option", { value: c.name, text: inLang(c.name, c.name_ar), selected: c.name === s.course || null })));
  select.addEventListener("change", () => {
    s.course = select.value;
    const c = grades.find((x) => x.name === s.course);
    const base = c && c.coursework;
    s.got = s.got0 = base ? base.got : ""; s.out_of = s.out0 = base ? base.out_of : "";
    s.no_midterm = !!(c && c.parts && c.parts.no_midterm);
    s.quizzes = (c && c.parts && c.parts.quizzes || []).map((q) => ({ ...q }));
    Object.assign(s, midtermFields(c));
    renderSheet();
  });
  const got = h("input", { type: "number", inputmode: "decimal", class: "field", min: 0, max: 99, step: "0.5", "aria-label": t("beforeFinal") });
  const outOf = h("input", { type: "number", inputmode: "decimal", class: "field", min: 1, max: 99, step: "1", "aria-label": t("outOf") });
  got.value = s.got === undefined || s.got === null ? "" : s.got;
  outOf.value = s.out_of === undefined || s.out_of === null ? "" : s.out_of;
  got.addEventListener("input", () => { s.got = got.value; });
  outOf.addEventListener("input", () => { s.out_of = outOf.value; });
  const midGot = h("input", { type: "number", inputmode: "decimal", class: "field mid-field", min: 0, max: 100, step: "0.5", "aria-label": t("midtermMine") });
  const midOut = h("input", { type: "number", inputmode: "decimal", class: "field", min: 1, max: 100, step: "1", "aria-label": t("outOf") });
  midGot.value = s.mid === undefined || s.mid === null ? "" : s.mid;
  midOut.value = s.mid_out === undefined || s.mid_out === null ? "" : s.mid_out;
  midGot.addEventListener("input", () => { s.mid = midGot.value; });
  midOut.addEventListener("input", () => { s.mid_out = midOut.value; });
  const save = async (clear) => {
    if (app.busy.marks) return;
    const quizzes = (s.quizzes || []).map((q) => ({ name: q.name || "", got: Number(q.got), out_of: Number(q.out_of) }));
    if (!clear && (s.quizzes || []).some((q) => String(q.got).trim() === "" || String(q.out_of).trim() === "")) { notify(t("quizFill")); return; }
    const own = { no_midterm: !!s.no_midterm, quizzes };          // quizzes in any course: part of participation
    const empty = (v) => String(v === undefined || v === null ? "" : v).trim() === "";
    if (!clear && empty(s.got) !== empty(s.out_of)) { notify(t("markPair")); return; }
    if (!clear && !empty(s.mid) && empty(s.mid_out)) { notify(t("markPair")); return; }
    // the coursework goes only when you changed it: saving quizzes alone keeps a detailed syllabus as it is
    const typed = !empty(s.got) && (String(s.got) !== String(s.got0) || String(s.out_of) !== String(s.out0));
    const payload = clear ? { course: s.course, clear: true }
      : typed ? { course: s.course, got: Number(s.got), out_of: Number(s.out_of), parts: own } : { course: s.course, parts: own };
    // your own midterm mark goes only when it changed; Clear mine takes it back too
    const hadMid = !empty(s.mid0);
    const midChanged = String(s.mid) !== String(s.mid0) || (!empty(s.mid) && String(s.mid_out) !== String(s.midOut0));
    if (clear ? hadMid : midChanged) payload.midterm = clear || empty(s.mid) ? null : { got: Number(s.mid), out_of: Number(s.mid_out) };
    app.busy.marks = true;
    try {
      const answer = await post("/api/marks", payload);
      if (answer.ok) {
        app.changedAt.grades = Date.now();
        if (answer.body.courses) app.grades = answer.body;
        await loadTab("courses");
        notify(t("saved"));
        closeSheet();
        render();
      } else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
    } catch (e) {
      notify(t("offline"));
    } finally {
      app.busy.marks = false;
    }
  };
  return { label: t("changeMarks"), el: h("div", { class: "sheet-body" },
    h("h2", { text: t("changeMarks") }),
    h("label", { class: "label" }, t("course"), select),
    h("span", { class: "label", text: t("beforeFinal") }),
    h("div", { class: "pair-fields" }, got, h("span", { class: "muted", text: t("outOf") }), outOf),
    h("p", { class: "muted", text: t("needNote") }),
    segmented(t("partsMidterm"), [[false, t("partsHasMid")], [true, t("partsNoMid")]], !!s.no_midterm, (v) => { s.no_midterm = v; renderSheet(); }),
    s.no_midterm ? null : h("div", { class: "stack" },
      h("span", { class: "label", text: t("midtermMine") }),
      h("div", { class: "pair-fields" }, midGot, h("span", { class: "muted", text: t("outOf") }), midOut),
      h("p", { class: "muted small", text: t("midtermMineNote") })),
    quizFields(s),
    h("div", { class: "btn-row" },
      h("button", { type: "button", class: "btn primary", onClick: () => save(false), text: t("attendSave") }),
      h("button", { type: "button", class: "btn", onClick: () => save(true), text: t("clearMarks") }))) };
}

function quizFields(s) {
  /* The quizzes of a course without a midterm, typed by you (up to 10): a name, the mark, what it is out of. */
  s.quizzes = s.quizzes || [];
  const field = (q, key, attrs) => {
    const input = h("input", { class: "field", ...attrs });
    input.value = q[key] === undefined || q[key] === null ? "" : q[key];
    input.addEventListener("input", () => { q[key] = input.value; });
    return input;
  };
  return h("div", { class: "stack quiz-fields" }, h("span", { class: "label", text: t("partsQuizzes") }),
    h("p", { class: "muted small", text: t("partsQuizzesNote") }),
    s.quizzes.map((q, n) => h("div", { class: "pair-fields" },
      field(q, "name", { type: "text", maxlength: 40, "aria-label": t("partsQuizName"), placeholder: `${t("partsQuizName")} ${n + 1}` }),
      field(q, "got", { type: "number", inputmode: "decimal", min: 0, max: 100, step: "0.5", "aria-label": t("beforeFinal") }),
      h("span", { class: "muted", text: t("outOf") }),
      field(q, "out_of", { type: "number", inputmode: "decimal", min: 1, max: 100, step: "1", "aria-label": t("outOf") }),
      h("button", { type: "button", class: "text-btn", onClick: () => { s.quizzes.splice(n, 1); renderSheet(); }, text: t("partsRemove") }))),
    s.quizzes.length < 10 ? h("button", { type: "button", class: "mini-btn", onClick: () => { s.quizzes.push({ name: "", got: "", out_of: "" }); renderSheet(); },
      text: t("partsAddQuiz") }) : null);
}

function remindSheet(note, dueAt) {
  if (!app.tasks) {
    loadTab("tasks").then(() => {             // only the quick times change: the note being typed keeps its keyboard
      const grid = document.querySelector("#sheet .time-grid");
      if (grid && app.sheet && app.sheet.kind === "reminder") grid.replaceChildren(...timeChips(app.sheet));
    });
  }
  openSheet({ kind: "reminder", note: note || "", due: null, pick: false, dueAt: dueAt || null });
}
