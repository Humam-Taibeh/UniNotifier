// A friend's record, read once, and the transcript views.
"use strict";

// ------------------------------------------------------------------ a friend's record, once (web/guest.py)

const guestForm = { user: "", password: "", code: "", custom: "" };     // this page only: the password never leaves memory

function guestReset() {
  guestForm.password = ""; guestForm.code = ""; guestForm.custom = "";
}

function guestLeave() {
  /* Away from the screen: what was typed and the friend's record leave the page (the server keeps the session). */
  guestReset();
  app.guest = null;
  app.guestTarget = null;
  clearTimeout(app.guestTimer);
}

async function guestAct(payload, after) {
  if (app.busy.guest) return;
  app.busy.guest = true;
  render();
  try {
    const answer = await post("/api/guest", payload);
    if (answer.ok) {
      const before = app.guest && app.guest.state;
      app.guest = answer.body;
      guestStepped(before);
      app.changedAt.guest = Date.now();
      if (after) after();
    } else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  } finally {
    app.busy.guest = false;
    render();
  }
}

function guestStart() {
  const user = guestForm.user.trim(), password = guestForm.password;
  if (!user || !password) { notify(t("guestNeedId")); return; }
  guestForm.password = "";                                 // gone from the page the moment it is sent
  app.guestTarget = null; app.guestTab = "overview"; app.guestPlanHours = null;
  guestAct({ action: "start", user, password });
}

function guestEnd(said) {
  guestReset();
  app.guestTarget = null;
  guestAct({ action: "end" }, () => { if (said) notify(t("guestSignedOut")); });
}

async function guestTarget(value) {
  if (app.busy.guestTarget) return;
  app.busy.guestTarget = true;
  app.guestTarget = { value, result: app.guestTarget && app.guestTarget.value === value ? app.guestTarget.result : null };
  render();
  try {
    const answer = await post("/api/guest", { action: "target", target: value });
    if (answer.ok) app.guestTarget = { value, result: answer.body };
    else if (answer.status !== 401) { notify(answer.body.error || t("actionFailed")); if (answer.status === 400) await loadTab("guest"); }
  } catch (e) {
    notify(t("offline"));
  } finally {
    app.busy.guestTarget = false;
    render();
  }
}

function guestWatch() {
  /* While the sign-in runs or waits for its code, look again every 2 s (only on this screen). */
  clearTimeout(app.guestTimer);
  const g = app.guest;
  if (app.tab !== "guest" || !g || (g.state !== "signing" && g.state !== "code")) return;
  app.guestTimer = setTimeout(async () => {
    const before = g.state;
    await loadTab("guest");
    guestStepped(before);
    if (typing()) app.stale = true; else render();
  }, 2000);
}

function guestStepped(before) {
  /* A new step (the code field, the record, a failure) comes in as a screen does the first time. */
  if (app.guest && app.guest.state !== before) app.seen.guest = false;
}

function guestField(props, key) {
  const el = h("input", Object.assign({ class: "field", autocomplete: "off", autocapitalize: "off", spellcheck: "false" }, props));
  el.value = guestForm[key];
  el.addEventListener("input", () => { guestForm[key] = el.value; });
  return el;
}

function targetRows(r) {
  const first = r.in_progress ? t("thisTermN") : t("nextTermN");
  const label = { 1: first, 2: t("plusOne", { x: first }), 3: t("plusTwo", { x: first }) };
  return r.rows.map((x) => {
    const tone = x.verdict === "out" ? " danger" : x.verdict === "secured" || x.verdict === "pass" ? " olive-text" : "";
    const answer = x.verdict === "ok" ? fmtNumber(Math.ceil(x.needed * 10) / 10, 1) : t("v_" + x.verdict, { x: fmtNumber(Math.ceil(x.needed * 10) / 10, 1) });
    return h("div", { class: "line kv" },
      h("span", { class: "grow" }, h("span", { text: label[x.terms] }), h("span", { class: "muted small", text: hours(num(x.hours)) })),
      x.verdict === "ok" ? h("b", { class: "num", text: answer }) : h("span", { class: "small strong-word" + tone, text: answer }));
  });
}

const WEEK_INDEX = { sun: 0, mon: 1, tue: 2, wed: 3, thu: 4 };      // dayName / dayShort count from Sunday
const SPAN_FROM = 8 * 60, SPAN_TO = 20 * 60;                          // freetime.DAY_FROM … DAY_TO

function hm(text) {
  const [a, b] = String(text).split(":").map(Number);
  return a * 60 + b;
}

function duration(minutes) {
  const h_ = Math.floor(minutes / 60), m = minutes % 60;
  return h_ && m ? t("durationHM", { h: h_, m }) : h_ ? t("durationH", { h: h_ }) : t("durationM", { m });
}

function nextAt(day, hhmm) {
  /* The next time this weekday and time comes (this week, or next week when it has passed). */
  const now = new Date(), at = new Date(now);
  const [hh, mm] = String(hhmm).split(":").map(Number);
  at.setHours(hh, mm, 0, 0);
  at.setDate(at.getDate() + ((WEEK_INDEX[day] - now.getDay() + 7) % 7));
  if (at <= now) at.setDate(at.getDate() + 7);
  return at.getTime() / 1000;
}

function spanBar(from, to, cls, label) {
  const start = Math.max(hm(from), SPAN_FROM), end = Math.min(hm(to), SPAN_TO);
  if (end <= start) return null;
  const pos = ((start - SPAN_FROM) / (SPAN_TO - SPAN_FROM)) * 100, width = ((end - start) / (SPAN_TO - SPAN_FROM)) * 100;
  return h("span", { class: "span " + cls, title: label || null, style: `inset-inline-start:${pos.toFixed(2)}%;width:${width.toFixed(2)}%` });
}

function togetherWeek(tg) {
  /* Sunday to Thursday as three lanes over 8 am – 8 pm: you, them, and the time you are both free. */
  const ticks = [8, 12, 16, 20].map((hour) => h("span", { class: "tick-label", style: `inset-inline-start:${(((hour * 60) - SPAN_FROM) / (SPAN_TO - SPAN_FROM) * 100).toFixed(2)}%`,
    text: clock(`${hour}:00`).replace(":00", "") }));
  const best = tg.best;
  const rows = tg.days.filter((d) => d.mine.length || d.theirs.length).map((d) => h("div", { class: "tw-row" + (d.kind === "both" ? " both" : "") },
    h("span", { class: "tw-day", text: dayShort(WEEK_INDEX[d.day]) }),
    h("span", { class: "tw-track" },
      d.free.filter((f) => f.campus).map((f) => spanBar(f.from, f.to, "free campus", `${clock(f.from)} – ${clock(f.to)}`)),
      best && best.why === "edge" && best.day === d.day ? spanBar(best.from, best.to, "free edge", `${clock(best.from)} – ${clock(best.to)}`) : null,
      h("span", { class: "lane mine" }, d.mine.map((x) => spanBar(x.from, x.to, x.campus ? "lec" : "lec online"))),
      h("span", { class: "lane theirs" }, d.theirs.map((x) => spanBar(x.from, x.to, x.campus ? "lec" : "lec online"))))));
  return card({ class: "card padded tw" },
    h("div", { class: "tw-legend" },
      h("span", {}, h("i", { class: "dot mine" }), t("you")), h("span", {}, h("i", { class: "dot theirs" }), t("them")),
      h("span", {}, h("i", { class: "dot free" }), t("freeKey"))),
    rows, h("div", { class: "tw-ticks" }, h("span", { class: "tw-day" }), h("span", { class: "tw-track" }, ticks)));
}

function togetherSection(g) {
  const tg = g.record.together;
  if (!tg || !tg.available) return [sectionTitle(t("together")), h("p", { class: "muted small", text: t("noTheirTimetable") })];
  const days = (list) => joinNames(list.map((d) => dayName(WEEK_INDEX[d])));
  const parts = [sectionTitle(t("together"))];
  const b = tg.best;
  if (b) {
    parts.push(card({ class: "card padded best-card" },
      h("span", { class: "label", text: t("bestTime") }),
      h("div", { class: "line" }, h("strong", { class: "best-when grow", text: `${dayName(WEEK_INDEX[b.day])} · ${clock(b.from)} – ${clock(b.to)}` }),
        h("span", { class: "pill", text: duration(b.minutes) })),
      h("span", { class: "muted small", text: b.why === "campus" ? t("bestCampus") : t("bestEdge") }),
      h("button", { type: "button", class: "btn soft", onClick: () => openSheet({ kind: "reminder", note: t("meetNote"),   // never their ID: a reminder is kept
        due: nextAt(b.day, b.from), pick: true, dueAt: null }) }, icon("reminders", 18), t("remindMe"))));
  } else {
    parts.push(emptyCard(t("noTogether")));
  }
  parts.push(h("p", { class: "muted small together-facts", text: tg.both_days.length ? t("bothDays", { d: days(tg.both_days) }) : t("noBothDays") }),
    togetherWeek(tg));
  if (tg.shared && tg.shared.length) {
    const nm = oneLang(tg.shared, (c) => c.name_en, (c) => c.name_ar);
    parts.push(sectionTitle(t("sharedTitle")), card({ class: "card list" }, tg.shared.map((c) => h("div", { class: "row" },
      h("span", { class: "tile olive" }, icon("courses", 16)),
      rowText(nm(c) || c.code,
        c.same_section === true ? t("sameSection") : c.same_section === false ? t("otherSection") : null)))));
  }
  return parts;
}

function thisTermCard(r) {
  /* This term's courses with their marks as published (the results page over the transcript), like Grades. */
  const term = r.terms && r.terms[0] && r.terms[0].in_progress ? r.terms[0] : null;
  if (!term) return null;
  const out = term.courses.filter((c) => c.mark !== null && c.mark !== undefined);
  const weight = out.reduce((s, c) => s + (Number(c.hours) || 0), 0);
  const avg = weight ? out.reduce((s, c) => s + Number(c.mark) * (Number(c.hours) || 0), 0) / weight : null;
  return h("section", { class: "stack" },
    sectionTitle(t("termMarksTitle")),
    h("p", { class: "muted small together-facts", text: t("publishedOf", { a: out.length, b: term.courses.length })
      + (avg !== null ? " · " + t("avgSoFar", { x: fmtNumber(avg, 1) + " (≈ " + (avg / 25).toFixed(2) + " / 4)" }) : "") }),
    card({ class: "card list" }, term.courses.map((c, _n, all) => {
      const nm = oneLang(all, (x) => x.name_en, (x) => x.name_ar);
      const has = c.mark !== null && c.mark !== undefined;
      const low = has && Number(c.mark) < (r.pass_mark || 50);
      return h("div", { class: "row bar-row" },
        h("span", { class: "body" }, h("span", { class: "title", dir: "auto", text: nm(c) }),
          h("span", { class: "bar" + (low ? " amber" : "") }, h("i", { style: `width:${has ? Math.max(0, Math.min(100, Number(c.mark))) : 0}%` }))),
        h("span", { class: "end num" + (!has ? " muted" : low ? " danger" : ""), text: has ? num(c.mark) : t("notOut") }));
    })));
}

function guestSummary(g) {
  const r = g.record, deg = r.degree && r.degree.progress;
  const facts = [[t("statusLabel"), inLang(r.status, r.status_ar)], [t("major"), r.major]].filter(([, v]) => v);
  return card({ class: "card padded wide" },
    h("div", { class: "line" }, h("span", { class: "tile olive" }, icon("guest", 18)), h("strong", { class: "grow", dir: "auto", text: t("guestOf", { u: g.user }) })),
    h("div", { class: "stats inline-stats" },
      h("div", { class: "stat" }, h("b", { class: "num", text: fmtNumber(r.cgpa, 2) }), ofFour(r.cgpa), h("span", { text: t("cgpaNow") })),
      h("div", { class: "stat" }, h("b", { class: "num", dir: "ltr" }, num(deg ? deg.passed : r.passed_hours), deg ? h("small", { text: ` / ${num(deg.degree)}` }) : null),
        h("span", { text: t("passedHours") }))),
    r.portal_cgpa !== null && r.portal_cgpa !== undefined && r.cgpa !== r.portal_cgpa
      ? h("span", { class: "muted small", text: t("portalShows", { x: fmtNumber(r.portal_cgpa, 2) }) }) : null,
    facts.map(([k, v]) => h("div", { class: "line kv" }, h("span", { class: "grow muted", text: k }), h("span", { dir: "auto", text: v }))));
}

function guestRecord(g) {
  /* A friend's page, as yours: a summary, then Overview (this term, graduation, a target), Degree (their plan),
     Transcript (failed courses, every term) and Free time (with you). */
  const r = g.record;
  const tab = ["overview", "degree", "terms", "together", "register"].includes(app.guestTab) ? app.guestTab : "overview";
  const tabs = segmented(t("guest"), [["overview", t("tabOverview")], ["degree", t("tabDegree")], ["terms", t("tabTerms")], ["together", t("tabTogether")], ["register", t("tabRegister")]],
    tab, (v) => { app.guestTab = v; app.seen.guest = false; moveTo(render); });
  tabs.classList.add("fit");                           // five tabs stay on one row, also on a narrow phone
  const parts = [enter(guestSummary(g), 1), enter(tabs, 2)];
  let i = 3;
  if (tab === "degree") {
    voice = "_f";
    try {
      parts.push(...(r.degree ? planParts(r.degree, r.registration, "guestPlanHours") : [emptyCard(t("noPlan"))]));
    } finally {
      voice = "";
    }
  } else if (tab === "terms") {
    if (r.owed && r.owed.length) {
      parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("owedTitle")),
        card({ class: "card list" }, r.owed.map((c, _n, all) => h("div", { class: "row" },
          h("span", { class: "tile amber" }, icon("cross", 16)),
          rowText(oneLang(all, (x) => x.name_en, (x) => x.name_ar)(c), [termName(c.term || ""), c.retaking ? t("retakingNow") : ""].filter(Boolean).join(" · ")),
          h("span", { class: "end num danger", text: num(c.mark) }))))), i++));
    }
    parts.push(enter(termsSection(r.terms), i++));
  } else if (tab === "together") {
    parts.push(enter(h("section", { class: "stack" }, togetherSection(g)), i++));
  } else if (tab === "register") {
    parts.push(enter(h("div", { class: "stack" }, guestNextTerm(r.next_registered), guestRegister(r.register, r.fees)), i++));
  } else {
    const term = thisTermCard(r);
    if (term) parts.push(enter(term, i++));
    if (r.degree && r.degree.graduation) parts.push(enter(graduationCard(r.degree.graduation), i++));
    parts.push(...guestTargetParts(i));
  }
  parts.push(h("button", { type: "button", class: "btn danger-btn", disabled: app.busy.guest || null, onClick: () => guestEnd(true) },
    icon("signout", 18), t("guestSignOut")));
  if (g.forget_at) parts.push(h("p", { class: "foot", text: t("guestForgets", { x: fmtTime(g.forget_at) }) }));
  return parts;
}

function guestFees(fees) {
  /* Whether they owe the university anything: a student with fees due can be stopped at registration. */
  if (!fees || typeof fees.due !== "number") return null;
  const due = fees.due, text = due > 0 ? t("gFeesDue", { n: Math.round(due * 100) / 100 }) : due < 0 ? t("gFeesCredit", { n: Math.round(-due * 100) / 100 }) : t("gFeesClear");
  return card({ class: "card padded" }, h("div", { class: "reg-line" }, h("span", { text: t("gFees") }),
    h("strong", { class: due > 0 ? "danger-text" : "", dir: "auto", text })));
}

function guestNextTerm(n) {
  /* What they registered for the term ahead, from their transcript: shown whether registration is open or closed. */
  if (!n || !n.courses.length) return null;
  const nm = oneLang(n.courses, (c) => c.name_en, (c) => c.name_ar);
  return h("section", { class: "stack" }, h("h2", { class: "group-title", dir: "auto", text: `${t("gRegNext")} · ${termName(n.term)}` }),
    card({ class: "card list" }, n.courses.map((c) => h("div", { class: "row slim" }, h("span", { class: "bullet next", "aria-hidden": "true" }),
      rowText(nm(c) || c.code), h("span", { class: "end num", text: hours(c.hours) })))));
}

function guestRegister(x, fees) {
  /* A friend's registration, read only: what they hold now, and what their open courses would allow. */
  const note = h("p", { class: "foot", text: t("gRegNote") });
  const money = guestFees(fees);
  if (!x || x.error || !["closed", "unavailable", "ready"].includes(x.state)) return h("div", { class: "stack" }, money, emptyCard(t("gRegNone")), note);
  if (x.state !== "ready") return h("div", { class: "stack" }, money, emptyCard(x.state === "closed" ? t("gRegClosed") : t("gRegNone")), note);
  const held = (x.held || []).length
    ? card({ class: "card list" }, x.held.map((c) => h("div", { class: "row slim" },
      rowText(c.name, `${hours(c.hours)} · ${c.confirmed ? "" : t("gRegUnconfirmed")}`.replace(/ · $/, "")))))
    : emptyCard(t("gRegEmpty"));
  const options = (x.options || []).length
    ? (x.options || []).map((o, i) => card({ class: "card padded reg-option" }, h("strong", { text: t("regOption", { n: i + 1 }) }),
      h("span", { class: "muted small", dir: "auto", text: o.summary }), regGrid(o.grid),
      o.drops.length || o.adds.length ? h("ul", { class: "reg-rules" }, [...o.adds.map((v) => h("li", { dir: "auto", text: t("regAdd", { x: v }) }))]) : null))
    : [emptyCard(t(x.no_plan ? "noPlan" : x.options_failed ? "gRegOptionsFailed" : "gRegNoOptions"))];
  return h("div", { class: "stack" }, money, h("h2", { class: "group-title", text: t("gRegHeld") }), held,
    h("h2", { class: "group-title", text: t("gRegCould") }), options, note);
}

function guestTargetParts(i) {
  const parts = [];
  const chosen = app.guestTarget && app.guestTarget.value;
  const chips = [70, 75, 80, 85, 90].map((v) => h("button", { type: "button", class: "chip" + (chosen === v ? " on" : ""),
    "aria-pressed": String(chosen === v), disabled: app.busy.guestTarget || null, onClick: () => guestTarget(v), text: String(v) }));
  const custom = guestField({ type: "number", inputmode: "decimal", min: 40, max: 100, step: "0.1", placeholder: t("otherTarget"),
    "aria-label": t("otherTarget"), class: "field short" }, "custom");
  const go = h("button", { type: "button", class: "btn inline", disabled: app.busy.guestTarget || null, text: t("calculate"),
    onClick: () => { const v = Number(guestForm.custom); if (guestForm.custom !== "" && Number.isFinite(v)) guestTarget(v); else notify(t("typeTarget")); } });
  const result = app.guestTarget && app.guestTarget.result;
  parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("targetTitle")),
    card({ class: "card padded form" }, h("div", { class: "chips" }, chips), h("div", { class: "pair-fields" }, custom, go)),
    result ? h("div", { class: "result-wrap" }, h("p", { class: "label", text: t("targetLead", { x: num(result.target) }) }),
      card({ class: "card padded table" }, targetRows(result))) : null,
    h("p", { class: "foot", text: t("guestRule") })), i));
  return parts;
}

function viewGuest(g) {
  const parts = [pageHead(t("guest"), t("guestSub"))];
  const busy = !!app.busy.guest;
  if (g.state === "done" && g.record) return h("div", { class: "page narrow" }, parts, guestRecord(g));
  if (g.state === "signing") {
    parts.push(enter(card({ class: "card padded center", "aria-live": "polite" },
      h("span", { class: "spinner" }), h("strong", { dir: "auto", text: t("guestSigning", { u: g.user }) }),
      h("p", { class: "muted", text: t("guestSigningSub") }),
      h("button", { type: "button", class: "btn", disabled: busy || null, onClick: () => guestEnd(false), text: t("guestCancel") })), 1));
  } else if (g.state === "code") {
    const field = guestField({ type: "text", inputmode: "numeric", autocomplete: "one-time-code", maxlength: 14, "aria-label": t("guestCode"),
      placeholder: t("guestCode") }, "code");
    field.addEventListener("keydown", (e) => { if (e.key === "Enter") sendCode(); });
    const sendCode = () => {
      const value = guestForm.code.trim();
      if (!value) return;
      guestForm.code = "";
      guestAct({ action: "code", code: value });
    };
    parts.push(enter(card({ class: "card padded form entry" },
      h("strong", { text: t("guestCodeTitle") }),
      h("p", { class: "muted", dir: "auto", text: t("guestCodeSub", { u: g.user }) }),
      g.rejected ? h("div", { class: "note amber", text: t("guestCodeRejected") }) : null,
      field,
      h("div", { class: "btn-row" },
        h("button", { type: "button", class: "btn primary", disabled: busy || null, onClick: sendCode, text: t("guestSendCode") }),
        h("button", { type: "button", class: "btn", disabled: busy || null, onClick: () => guestEnd(false), text: t("guestCancel") }))), 1));
  } else if (g.state === "failed") {
    parts.push(enter(card({ class: "card padded amber-card", role: "alert" },
      h("strong", { text: t("guestErr_" + g.error) }),
      g.detail ? h("p", { class: "muted small", dir: "auto", text: g.detail }) : null,
      h("button", { type: "button", class: "btn primary", disabled: busy || null, onClick: () => guestEnd(false), text: t("guestTryAgain") })), 1));
  } else {
    const user = guestField({ type: "text", inputmode: "numeric", name: "guest-id", maxlength: 20, "aria-label": t("guestId") }, "user");
    // A text field drawn as dots where the browser can: a password field would make it offer to save the friend's
    // password in YOUR keychain (it ignores autocomplete=off there). Elsewhere a real password field, never plain text.
    const masked = typeof CSS !== "undefined" && CSS.supports("-webkit-text-security", "disc");
    const password = guestField({ type: masked ? "text" : "password", class: "field" + (masked ? " masked" : ""),
      name: "guest-secret", maxlength: 128, inputmode: "text", "aria-label": t("guestPassword") }, "password");
    password.addEventListener("keydown", (e) => { if (e.key === "Enter") guestStart(); });
    parts.push(enter(card({ class: "card padded form entry" },
      h("p", { class: "muted", text: t("guestLead") }),
      h("label", { class: "label" }, t("guestId"), user),
      h("label", { class: "label" }, t("guestPassword"), password),
      h("button", { type: "button", class: "btn primary", disabled: busy || null, onClick: guestStart }, icon("guest", 18), t("guestStart"))), 1));
    parts.push(h("p", { class: "foot", text: t("guestPrivacy", { n: g.forget_minutes || 15 }) }));
  }
  return h("div", { class: "page narrow single" }, parts);
}
