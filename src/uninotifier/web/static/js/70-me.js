// Me and the places reached from it (grades, plan, reminders, attendance).
"use strict";

// ------------------------------------------------------------------ Me and its places

function viewMe(d) {
  const g = d.gpa || {};
  const deg = app.degree && app.degree.available ? app.degree.progress : null;
  const left = deg ? Math.max(deg.term > 0 ? deg.after : deg.remaining, 0) : null;
  const head = pageHead(t("me"), t("meSub"));
  const stats = enter(card({ class: "card stats" },
    h("div", { class: "stat" }, h("b", { class: "num", text: fmtNumber(g.cumulative, 2) }), ofFour(g.cumulative), h("span", { text: t("gpaNow") })),
    h("div", { class: "stat" }, h("b", { class: "num" }, deg ? String(deg.passed) : "—", deg ? h("small", { text: ` / ${deg.degree}` }) : null),
      h("span", { text: deg ? t("hoursDone", { n: left }) : t("notYet") }))), 1);
  const list = (items) => card({ class: "card list" }, items.map(([name, sub]) =>
    row({ href: "#" + name }, h("span", { class: "tile" }, icon(name, 18)), rowText(t(name), sub), chevron())));
  return h("div", { class: "page narrow" }, head, stats,
    enter(h("section", { class: "stack" }, h("h2", { class: "group-title", text: t("meAcademic") }),
      list([["plan", left !== null ? t("planSub", { n: left }) : t("notYet")], ["record", t("recordSub")]])), 2),
    enter(h("section", { class: "stack" }, h("h2", { class: "group-title", text: t("meTools") }),
      list([["register", t("registerSub")], ["guest", t("guestSub")]])), 3),
    enter(list([["settings", t("settingsSub")]]), 4));
}

function viewGrades(gr) {
  const f = gr.finals;
  const parts = [pageHead(t("grades"), t("gradesSub")), coursesSwitch()];
  parts.push(enter(card({ class: "card summary" },
    h("div", { class: "grow" }, h("span", { class: "label", text: t("gpaNow") }), h("b", { class: "big num", text: fmtNumber(gr.cumulative, 2) }), ofFour(gr.cumulative),
      h("span", { class: "muted", text: t("gpaWith", { x: fmtNumber(gr.projected, 2) + " (≈ " + (Number(gr.projected) / 25).toFixed(2) + " / 4)" }) })),
    h("a", { href: "#need", class: "btn primary inline", text: t("need") })), 1));
  const rows = gr.courses.map((c) => {
    const [mark] = marksSummary(c);
    const base = c.grade !== null && c.grade !== undefined ? c.grade : c.coursework ? c.coursework.got : c.midterm ? c.midterm.got : null;
    const outOf = c.grade !== null && c.grade !== undefined ? 100 : c.coursework ? c.coursework.out_of : c.midterm ? c.midterm.out_of : null;
    const pct = base !== null && outOf ? Math.max(0, Math.min(100, (base / outOf) * 100)) : 0;
    const low = base !== null && outOf && base / outOf < 0.5;
    return h("a", { href: courseHref(c.page || c.name), class: "row bar-row" },
      h("span", { class: "body" }, h("span", { class: "title", dir: "auto", text: inLang(c.name, c.name_ar) }),
        h("span", { class: "bar" + (low ? " amber" : "") }, h("i", { style: `width:${pct.toFixed(0)}%` }))),
      h("span", { class: "end num" + (base === null ? " muted" : low ? " amber" : ""), text: base === null ? t("notYet") : mark }));
  });
  parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("termMarks")),
    card({ class: "card list" }, rows.length ? rows : h("p", { class: "empty", text: t("noMarks") })),
    rows.length ? h("button", { type: "button", class: "btn dashed", onClick: () => openMarks(null), text: "+ " + t("addMark") }) : null), 2));
  if (f) {
    const busy = !!app.busy.FINALS_WATCH;
    const finals = (f.courses || []).map((c) => {
      const mark = c.mark === null || c.mark === undefined ? null : Number(c.mark);
      const passed = mark !== null && mark >= f.pass_mark;
      return h("div", { class: "row" },
        h("span", { class: "tile" + (mark === null ? "" : passed ? " olive" : " amber") }, icon(mark === null ? "clock" : passed ? "check" : "cross", 16)),
        rowText(inLang(c.name_en, c.name_ar), mark === null ? t("notPublished") : passed ? t("passedMark") : t("belowPass", { p: f.pass_mark })),
        mark === null ? null : h("span", { class: "end num" + (passed ? "" : " amber"), text: `${num(mark)} / 100` }));
    });
    parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("finalsTitle")),
      card({ class: "card padded" },
        h("div", { class: "line" }, h("div", { class: "grow" }, h("strong", { text: t("finalsWatch") }),
          h("span", { class: "muted", text: f.on ? t("finalsOn", { n: f.interval_minutes }) : t("finalsOff") })),
          switchButton(f.on, t("finalsWatch"), busy, () => flip("FINALS_WATCH", !f.on))),
        f.window && f.window.from ? h("span", { class: "muted small", text: t("finalsWindow", { a: f.window.from, b: f.window.to }) }) : null,
        f.complete ? h("span", { class: "muted small", text: t("finalsComplete") }) : null),
      finals.length ? card({ class: "card list" }, finals) : emptyCard(t("gradesNotRead")),
      h("button", { type: "button", class: "btn", onClick: checkGrades }, icon("refresh", 18), t("checkGrades"))), 3));
  }
  return h("div", { class: "page narrow" }, parts);
}

function needCalc(n) {
  const got = Number(n.got), outOf = Number(n.out_of);
  if (n.got === "" || n.out_of === "" || !Number.isFinite(got) || !Number.isFinite(outOf) || outOf <= 0 || outOf >= 100 || got > outOf || got < 0) return null;
  const weight = 100 - outOf;
  return (target) => ({ need: target - got, weight });
}

function needResult(n) {
  const calc = needCalc(n);
  if (!calc) return h("div", { class: "result" }, h("p", { class: "muted", text: t("typeMarks") }));
  const r = calc(n.target);
  let line;
  if (r.need <= 0) line = h("p", { text: t("secured") });
  else if (r.need > r.weight) line = h("p", { text: t("outOfReach", { w: num(r.weight) }) });
  else line = h("p", { text: t("needPct", { p: Math.round((r.need / r.weight) * 100) }) });
  const table = [90, 80, 70, 60, 50].map((target) => {
    const x = calc(target);
    const share = x.need / x.weight;
    const word = x.need <= 0 ? t("safe") : share > 1 ? t("outOfReach", { w: num(x.weight) }) : share > 0.85 ? t("hard") : share > 0.7 ? t("stretch") : t("reachable");
    const tone = share > 1 || share > 0.85 ? "danger" : share > 0.7 ? "amber" : "";
    return h("div", { class: "line kv" }, h("b", { text: String(target) }),
      h("span", { class: "grow muted", text: x.need <= 0 ? "—" : t("needs", { x: `${num(Math.max(x.need, 0))} / ${num(x.weight)}` }) }),
      h("span", { class: "small " + tone, text: word }));
  });
  return h("div", { class: "result-wrap" },
    h("div", { class: "result" }, h("span", { class: "label", text: t("needInFinal", { t: num(n.target) }) }),
      h("div", { class: "big-line" }, h("b", { class: "num", text: r.need <= 0 ? "0" : num(r.need) }), h("span", { text: t("ofFinal", { w: num(r.weight) }) })),
      line),
    h("h2", { class: "group-title", text: t("atGlance") }),
    card({ class: "card padded table" }, table));
}

async function gpaPlan() {
  const n = app.need;
  if (app.busy.gpaPlan) return;
  app.busy.gpaPlan = true;
  try {
    const answer = await post("/api/gpa-plan", { target: Number(n.gtarget), scope: n.scope });
    if (answer.ok) n.result = answer.body;
    else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  } finally {
    app.busy.gpaPlan = false;
    render();
  }
}

function viewNeed(gr, wanted) {
  const courses = gr.courses;
  if (!app.need || (wanted && app.need.from !== wanted)) {
    const c = courses.find((x) => x.name === wanted) || courses.find((x) => x.grade === null || x.grade === undefined) || courses[0];
    const base = c && (c.coursework || c.midterm);
    app.need = { from: wanted, mode: "course", course: c ? c.name : "", got: base ? base.got : "", out_of: base ? base.out_of : "",
                 target: 70, scope: "cgpa", gtarget: gr.cumulative ? Math.ceil(gr.cumulative) : 75, result: null };
  }
  const n = app.need;
  const parts = [pageHead(t("need"), t("needSub")),
    enter(segmented(t("need"), [["course", t("inOneCourse")], ["gpa", t("forGpa")]], n.mode, (v) => { n.mode = v; render(); }), 1)];
  if (n.mode === "course") {
    if (!courses.length) return h("div", { class: "page narrow single" }, parts, emptyCard(t("noMarks")));
    const select = h("select", { class: "field", "aria-label": t("course") },
      courses.map((c) => h("option", { value: c.name, text: inLang(c.name, c.name_ar), selected: c.name === n.course || null })));
    select.addEventListener("change", () => {
      n.course = select.value;
      const c = courses.find((x) => x.name === n.course);
      const base = c && (c.coursework || c.midterm);
      n.got = base ? base.got : ""; n.out_of = base ? base.out_of : "";
      render();
    });
    const result = h("div", { id: "need-result" }, needResult(n));
    const update = () => result.replaceChildren(needResult(n));
    const got = h("input", { type: "number", inputmode: "decimal", class: "field", min: 0, max: 99, step: "0.5", "aria-label": t("beforeFinal") });
    const outOf = h("input", { type: "number", inputmode: "decimal", class: "field", min: 1, max: 99, step: "1", "aria-label": t("outOf") });
    got.value = n.got; outOf.value = n.out_of;
    got.addEventListener("input", () => { n.got = got.value; update(); });
    outOf.addEventListener("input", () => { n.out_of = outOf.value; update(); });
    const targets = h("div", { class: "chips" }, [50, 60, 70, 80, 90].map((v) => h("button", { type: "button",
      class: "chip" + (n.target === v ? " on" : ""), "aria-pressed": String(n.target === v), onClick: () => { n.target = v; render(); }, text: String(v) })));
    parts.push(enter(card({ class: "card padded form" },
      h("label", { class: "label" }, t("course"), select),
      h("span", { class: "label", text: t("beforeFinal") }),
      h("div", { class: "pair-fields" }, got, h("span", { class: "muted", text: t("outOf") }), outOf),
      h("span", { class: "label", text: t("wantMark") }), targets), 2), enter(result, 3));
  } else {
    const target = h("input", { type: "number", inputmode: "decimal", class: "field", min: 1, max: 100, step: "0.1", "aria-label": t("targetGpa") });
    target.value = n.gtarget;
    target.addEventListener("input", () => { n.gtarget = target.value; });
    parts.push(enter(card({ class: "card padded form" },
      segmented(t("targetGpa"), [["cgpa", t("cumulativeScope")], ["semester", t("thisTermScope")]], n.scope, (v) => { n.scope = v; n.result = null; render(); }),
      h("label", { class: "label" }, t("targetGpa"), target),
      h("button", { type: "button", class: "btn primary", disabled: app.busy.gpaPlan || null, onClick: gpaPlan, text: t("calculate") })), 2));
    const r = n.result;
    if (r) {
      const names = Object.fromEntries(courses.map((c) => [c.name, inLang(c.name, c.name_ar)]));
      const each = Object.entries(r.each || {}).map(([name, mark]) => h("div", { class: "line kv" },
        h("span", { class: "grow", dir: "auto", text: names[name] || name }),
        h("b", { class: "num", text: mark <= 0 ? t("anything") : mark > (r.ceilings || {})[name] ? t("maxIs", { x: num(r.ceilings[name]) }) : num(Math.ceil(mark)) })));
      parts.push(enter(h("div", { class: "result-wrap" },
        h("div", { class: "result" + (r.status === "out_of_reach" ? " bad" : "") },
          h("strong", { text: t("st_" + r.status) }),
          r.needed !== null && r.needed !== undefined && r.status !== "secured" ? h("p", { text: t("eachNeeds", { x: num(Math.ceil(r.needed)) }) }) : null,
          r.semester !== null && r.semester !== undefined ? h("p", { class: "muted", text: t("endsAt", { s: fmtNumber(r.semester, 1) + " (≈ " + (Number(r.semester) / 25).toFixed(2) + " / 4)", c: fmtNumber(r.cgpa, 2) + " (≈ " + (Number(r.cgpa) / 25).toFixed(2) + " / 4)" }) }) : null),
        each.length ? card({ class: "card padded table" }, each) : null), 3));
    }
  }
  return h("div", { class: "page narrow" }, parts);
}

function reasonText(e) {
  if (e.reason === "senior") return t("reason_senior");
  if (e.reason === "military") return t("reason_military");
  if (e.reason === "status") return t("reason_status");
  const waits = (e.waits || []).map((w) => inLang(w.name_en, w.name_ar)).filter(Boolean);
  const joined = waits.join(prefs.lang === "ar" ? " و" : " and ");
  if (e.state === "if") return waits.length ? t("reason_if", { x: joined }) : "";
  return waits.length ? t("reason_prereq", { x: joined }) : "";
}

function planEntryRow(e, open) {
  const notes = [hours(e.hours), e.kind !== "compulsory" && e.kind !== "retake" ? t("kind_" + e.kind) : "",
    e.approval ? t("approval") : "", e.state === "if" ? reasonText(e) : "", (e.unknown || []).length ? t("unknownPrereq") : ""].filter(Boolean);
  return h("div", { class: "row" },
    open ? h("span", { class: "tick", "aria-hidden": "true" }, icon("check", 13)) : h("span", { class: "tile small amber", "aria-hidden": "true" }, icon("clock", 14)),
    rowText(inLang(e.name_en, e.name_ar), open ? notes.join(" · ") : reasonText(e), open ? "" : "amber"),
    e.kind === "retake" ? h("span", { class: "tag", text: t("retake") }) : null);
}

function courseRow(c, choice) {
  const failed = c.status === "failed";
  return h("div", { class: "row slim" },
    failed ? h("span", { class: "tag", text: choice ? t("failedBefore") : t("retake") }) : h("span", { class: "bullet", "aria-hidden": "true" }),
    h("span", { class: "title grow", dir: "auto", text: inLang(c.name_en, c.name_ar || c.name) }),
    h("span", { class: "end num", text: hours(c.hours) }));
}

function examLine(exam) {
  const words = { exempt: t("exempt"), passed: t("tookPassed"), in_progress: t("takingNow"), failed: t("mustRetake") }[exam.status] || t("toTake");
  const done = exam.status === "exempt" || exam.status === "passed";
  return h("div", { class: "row slim" },
    h("span", { class: "tile small" + (done ? " olive" : " amber") }, icon(done ? "check" : "clock", 14)),
    rowText(inLang(exam.subject, exam.subject_ar), words),
    exam.status === "exempt" ? null : h("span", { class: "end num", text: hours(exam.hours) }));
}

function viewPlan(d, p) {
  const parts = [pageHead(t("yourDegree"), t("plan"))];
  if (!d || !d.available) return h("div", { class: "page narrow single" }, parts, emptyCard(t("degreeMissing")));
  return h("div", { class: "page narrow" }, parts, planParts(d, p, "planHours"));
}

function graduationCard(gr) {
  /* When the degree may be finished (data.graduation): this term's courses counted as passed, the most each term may
     take — without summer terms, and with them when that is sooner. */
  if (!gr) return null;
  if (!gr.left) {
    return card({ class: "card padded grad" }, h("span", { class: "label", text: t("gradTitle") }),
      h("strong", { class: "grad-term", dir: "auto", text: gr.done ? termName(gr.done) : t("gradComplete") }),
      gr.done ? h("span", { class: "muted small", text: t("gradThisTerm") }) : null);
  }
  const plain = gr.no_summer, fast = gr.fastest;
  return card({ class: "card padded grad" },
    h("span", { class: "label", text: t("gradTitle") }),
    h("strong", { class: "grad-term", dir: "auto", text: plain ? termName(plain.term) : t("notWithin") }),
    h("span", { class: "muted small", text: t("gradLeft", { n: num(gr.left) }) }),
    fast && (!plain || fast.term !== plain.term) ? h("div", { class: "line grad-alt" }, icon("week", 16),
      h("span", { dir: "auto", text: t("gradFast", { x: termName(fast.term) }) })) : null);
}

function termOptions(kind, left, rules) {
  /* The hours a term may take with `left` still to pass (registration.py's rules): 0 (not this term), the usual
     loads, and — only when it can be the last term — all that is left, up to 21 (12 in a summer). */
  const summer = kind === "summer";
  const usual = summer ? rules.summer : rules.regular, top = summer ? rules.summer_top : rules.regular_top;
  const options = new Set([0, ...usual]);
  if (left > 0 && left <= top) options.add(left);
  return [...options].filter((hrs) => hrs <= left).sort((a, b) => a - b);
}

function gradPlanner(gr, key) {
  /* Split the hours left over the terms ahead yourself: each term's choice, the hours left after it, and the term it
     ends in. Starts from the quickest plan without summer terms; nothing is saved. */
  if (!gr || !gr.left || !gr.terms.length) return null;
  app.gradPlans = app.gradPlans || {};
  const preset = (p) => gr.terms.map((_, n) => (p && p.hours[n] !== undefined ? p.hours[n] : gr.terms[n].kind === "summer" ? 0 : 18));
  if (!app.gradPlans[key] || app.gradPlans[key].length !== gr.terms.length) app.gradPlans[key] = preset(gr.no_summer || gr.fastest);
  const plan = app.gradPlans[key];
  const set = (values) => { app.gradPlans[key] = values; render(); };
  let left = gr.left, end = null, used = 0;
  const rows = [];
  for (let n = 0; n < gr.terms.length && left > 0; n++) {
    const term = gr.terms[n], options = termOptions(term.kind, left, gr.rules);
    let take = plan[n] || 0;
    if (!options.includes(take)) take = options.filter((o) => o <= take).pop() || 0;
    plan[n] = take;
    left -= take;
    if (take) used++;
    if (left <= 0) end = term;
    rows.push(h("div", { class: "plan-row" + (left <= 0 ? " last" : "") + (take ? "" : " skipped") },
      h("div", { class: "plan-term" }, h("strong", { dir: "auto", text: termName(term.term) }),
        h("span", { class: "muted small", text: left <= 0 ? t("gradHere") : take ? t("leftAfter", { n: num(left) }) : t("skippedTerm") })),
      h("div", { class: "chips" }, options.map((o) => h("button", { type: "button", class: "chip" + (o === take ? " on" : ""),
        "aria-pressed": String(o === take), onClick: () => { plan[n] = o; set(plan.slice()); }, text: o ? num(o) : t("skipTerm") })))));
  }
  return card({ class: "card padded planner" },
    h("div", { class: "line" }, h("div", { class: "grow" }, h("span", { class: "label", text: t("plannerTitle") }),
      h("strong", { class: "grad-term", dir: "auto", text: end ? termName(end.term) : t("notWithin") }),
      end ? h("span", { class: "muted small", text: used === 1 ? t("termsUsed1") : t("termsUsed", { n: used }) }) : null)),
    h("div", { class: "chips" },
      gr.no_summer ? h("button", { type: "button", class: "chip", onClick: () => set(preset(gr.no_summer)), text: t("presetNoSummer") }) : null,
      gr.fastest ? h("button", { type: "button", class: "chip", onClick: () => set(preset(gr.fastest)), text: t("presetFast") }) : null),
    h("div", { class: "plan-rows" }, rows),
    h("p", { class: "muted small", text: t("plannerHint") }));
}

/* The bot's own fixed headings, as an entry in Updates is titled on the Arabic app. The bot writes them in English
   (they go to the chat too); what follows a colon (a course, a mark) is kept as it is. A heading not listed here
   shows as the bot wrote it. */
const TITLES_AR = {
  "New Assignment": "واجب جديد", "New File": "ملف جديد", "New Quiz / Exam": "اختبار جديد",
  "New Announcement": "إعلان جديد", "New Page": "صفحة جديدة", "New Course Info": "معلومة جديدة عن المادة",
  "New Section Description": "وصف قسم جديد", "New Online Lecture": "محاضرة أونلاين جديدة",
  "Attendance Check-in": "تسجيل الحضور", "New Content": "محتوى جديد", "Content Updated": "تعدّل المحتوى",
  "Grade Posted": "نزلت علامة", "Marks Detected": "نزلت علامات", "New Forum Reply": "رد جديد بالمنتدى",
  "New Forum Topic": "موضوع جديد بالمنتدى", "New Moodle Message": "رسالة جديدة على Moodle",
  "New Moodle Notification": "إشعار جديد على Moodle", "Reminder": "تذكير", "Reminder — 1 hour to go": "تذكير — باقي ساعة",
  "Checked In — Attendance Recorded": "انسجل حضورك", "Class Ended — Cambridge One": "خلصت الحصة — Cambridge One",
  "Overdue — still accepted": "متأخر — لسا بيقبل", "Midterm Watch": "مراقبة الميد", "Registration": "التسجيل",
  "Microsoft Sign-in Approval": "موافقة دخول Microsoft", "Portal Verification": "كود تحقق البوابة",
  "Finals Watch needs a verification code": "مراقبة الفاينل بدها كود تحقق", "The bot is back": "البوت رجع",
  "The bot isn't responding": "البوت مش عم يرد", "Back to normal": "رجع كل اشي طبيعي",
  "Courses Taken": "المواد اللي أخذتها", "Updates": "تحديثات",
};

function feedTitle(e) {
  /* An entry's title in the app's language: the bot's fixed heading in Arabic, what follows its colon as it is. */
  const title = String((e && e.title) || "");
  if (prefs.lang !== "ar") return title;
  if (TITLES_AR[title]) return TITLES_AR[title];
  const cut = title.indexOf(":");
  const head = cut > 0 ? title.slice(0, cut).trim() : "";
  return head && TITLES_AR[head] ? `${TITLES_AR[head]}: ${title.slice(cut + 1).trim()}` : title;
}

function termName(term) {
  /* "Second semester 2027/2028" in the app's language. */
  if (prefs.lang !== "ar") return term;
  const year = (String(term).match(/\d{4}\/\d{4}/) || [""])[0];
  const kind = /summer/i.test(term) ? "الفصل الصيفي" : /second/i.test(term) ? "الفصل الثاني" : /first/i.test(term) ? "الفصل الأول" : null;
  return kind ? `${kind} ${year}`.trim() : term;
}

function planParts(d, p, hoursKey) {
  /* The Degree plan's content, for yours and a friend's: progress, when they may graduate, next term's plan, what is
     still to take, this term's courses, placement exams. hoursKey: where the chosen number of hours is kept. */
  const parts = [];
  let i = 1;
  const g = d.progress;
  const term = g.term > 0;
  const counted = Number(g.term_counted ?? g.term) || 0;
  const left = Math.max(term ? g.after : g.remaining, 0);
  parts.push(enter(card({ class: "card padded progress" },
    h("div", { class: "line" }, h("b", { class: "big", text: term ? t("hoursLeftAfter", { n: left }) : t("hoursLeft", { n: left }) }),
      h("span", { class: "muted", text: t("ofDegree", { a: g.passed, b: g.degree }) })),
    h("div", { class: "stackbar", role: "img", "aria-label": `${g.passed} ${t("passed")}, ${counted} ${t("thisTermShort")}, ${left} ${t("leftShort")}` },
      h("span", { class: "s-pass", style: `flex:${Number(g.passed) || 0}` }), term ? h("span", { class: "s-term", style: `flex:${counted}` }) : null,
      h("span", { class: "s-left", style: `flex:${left || 0.001}` })),
    h("div", { class: "legend" },
      h("span", {}, h("i", { class: "s-pass" }), `${t("passed")} ${g.passed}`),
      term ? h("span", {}, h("i", { class: "s-term" }), `${t("thisTermShort")} ${counted}`) : null,
      h("span", {}, h("i", { class: "s-left" }), `${t("leftShort")} ${left}`)),
    d.read_at ? h("span", { class: "muted small", text: t("readOn", { x: fmtSpan(d.read_at - Date.now() / 1000) }) }) : null), i++));
  if (d.graduation) parts.push(enter(gradPlanner(d.graduation, hoursKey) || graduationCard(d.graduation), i++));

  if (p && p.available) {
    if (!p.left) parts.push(enter(emptyCard(t("planDone")), i++));
    else {
      const offers = p.proposals || [];
      const chosen = offers.find((o) => o.hours === app[hoursKey]) || offers[0];
      const byCode = Object.fromEntries(p.entries.map((e) => [e.code, e]));
      const held = p.entries.filter((e) => e.state === "blocked");
      parts.push(enter(h("section", { class: "stack" },
        sectionTitle(t("nextTerm"), h("span", { class: "muted small", dir: "auto", text: termName(p.term) })),
        offers.length ? h("div", { class: "chips" }, h("span", { class: "muted small", text: t("hours") }),
          offers.map((o) => h("button", { type: "button", class: "chip" + (o === chosen ? " on" : ""), "aria-pressed": String(o === chosen),
            onClick: () => { app[hoursKey] = o.hours; render(); }, text: String(o.hours) }))) : null,
        chosen ? card({ class: "card list" }, chosen.codes.map((code) => byCode[code] ? planEntryRow(byCode[code], true) : null)) : null,
        chosen && chosen.short ? h("span", { class: "muted small", text: t("planShort", { h: chosen.total }) }) : null), i++));
      if (held.length) {
        parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("notYetWhy")),
          card({ class: "card list" }, held.map((e) => planEntryRow(e, false)))), i++));
      }
    }
  }
  if (d.portal_url && safeUrl(d.portal_url)) {
    parts.push(enter(h("a", { class: "btn primary", href: d.portal_url, target: "_blank", rel: "noopener noreferrer" }, t("openPortal"), icon("out", 16)), i++));
  }
  parts.push(h("p", { class: "foot", text: t("planNote") }));
  if (d.groups.length) {
    parts.push(h("details", { class: "more" }, h("summary", {}, t("stillToTake"), icon("down", 16)),
      d.groups.map((grp) => {
        const label = grp.choice ? (grp.pick === 1 ? t("pickOne") : grp.pick ? t("pickN", { n: grp.pick }) : t("pickH", { h: grp.left })) : hours(grp.left);
        return card({ class: "card list group" },
          h("div", { class: "group-head" }, h("strong", { dir: "auto", text: prefs.lang === "ar" ? grp.title_ar : grp.title }), h("span", { class: "muted small", text: label })),
          grp.courses.map((c) => courseRow(c, grp.choice)));
      })));
  }
  if (d.this_term.length) {
    parts.push(h("details", { class: "more" }, h("summary", {}, t("thisTermTitle"), icon("down", 16)),
      card({ class: "card list" }, d.this_term.map((c) => h("div", { class: "row slim" }, h("span", { class: "bullet now", "aria-hidden": "true" }),
        rowText(inLang(c.name_en, c.name_ar || c.name), prefs.lang === "ar" ? c.group_ar : c.group), h("span", { class: "end num", text: hours(c.hours) })))),
      d.completes.length ? h("p", { class: "foot", text: `${t("completes")}: ${d.completes.map((c) => (prefs.lang === "ar" ? c.title_ar : c.title)).join(" · ")}` }) : null));
  }
  if (d.placement) {
    parts.push(h("details", { class: "more" }, h("summary", {}, `${t("placementTitle")} · +${d.placement.extra}${d.placement.left ? "" : " · " + t("placementDone")}`, icon("down", 16)),
      card({ class: "card list" }, d.placement.exams.map(examLine))));
  }
  return parts;
}

function viewReminders(d) {
  const now = d.now;
  const endOfDay = new Date(now * 1000); endOfDay.setHours(24, 0, 0, 0);
  const soon = d.reminders.filter((r) => r.due < endOfDay.getTime() / 1000);
  const later = d.reminders.filter((r) => r.due >= endOfDay.getTime() / 1000);
  const reminderRow = (r) => h("div", { class: "row reminder-row" },
    h("span", { class: "when" }, h("b", { text: fmtTime(r.due) }), h("span", { text: fmtWeekday(r.due) })),
    rowText(r.note.split("\n")[0], [fmtLeft(r.due - now), r.course ? r.course : r.note.split("\n").slice(1).join(" ")].filter(Boolean).join(" · ")),
    h("div", { class: "row-actions" },
      iconButton("edit", t("editReminder"), () => openSheet({ kind: "reminder", id: r.id, note: r.note, due: r.due, pick: true, dueAt: null }), "small"),
      iconButton("snooze", t("snooze"), () => reminderAction({ action: "snooze", id: r.id }, t("snoozed")), "small"),
      iconButton("trash", t("delete"), () => { if (confirm(t("deleteConfirm"))) reminderAction({ action: "delete", id: r.id }, t("deleted")); }, "small danger")));
  let i = 1;
  const parts = [pageHead(t("reminders"), t("comingUpN", { n: d.reminders.length }), [plusButton()])];
  if (!d.reminders.length) {                          // titled like Open tasks beside it, so the two stand level
    parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("yourReminders")),
      emptyCard(t("noReminders"))), i++));
  }
  if (soon.length) parts.push(enter(h("section", { class: "stack" }, h("h2", { class: "group-title", text: t("groupToday") }), card({ class: "card list" }, soon.map(reminderRow))), i++));
  if (later.length) parts.push(enter(h("section", { class: "stack" }, h("h2", { class: "group-title", text: t("later") }), card({ class: "card list" }, later.map(reminderRow))), i++));
  parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("openTasks")),
    card({ class: "card list" }, d.tasks.length ? d.tasks.map((task) => h("div", { class: "row-wrap" }, taskRow(task, now),
      h("div", { class: "row-actions" }, remindButton(`${task.name} · ${inLang(task.course, task.course_ar)}`, task.due))))
      : h("p", { class: "empty", text: t("noTasks") }))), i++));
  return h("div", { class: "page narrow" }, parts);
}

function viewAttendance(w) {
  const total = w.attendance.reduce((sum, a) => sum + a.count, 0);
  const close = w.attendance.some((a) => a.state !== "ok");
  const parts = [pageHead(t("attendance"), close ? t("attendanceClose", { n: total }) : total === 1 ? t("attendanceSum1") : t("attendanceSum", { n: total })), coursesSwitch()];
  let i = 1;
  if (w.question) parts.push(enter(attendCard(w.question, w.now), i++));
  const recent = w.recent || [];
  if (recent.length) {
    if (!app.recordPick || !recent.some((day) => day.day === app.recordPick.day)) {
      const first = recent[0];
      app.recordPick = { day: first.day, absent: first.courses.filter((c) => c.absent).map((c) => c.course) };
    }
    const pick = app.recordPick;
    const day = recent.find((x) => x.day === pick.day);
    const busy = !!app.busy.attend;
    parts.push(enter(card({ class: "card padded", "aria-label": t("recordDay") },
      h("div", { class: "line" }, h("strong", { text: t("recordDay") }),
        day.answered ? h("span", { class: "muted small", text: t("answered_" + day.answered) }) : null),
      h("div", { class: "chips scroll" }, recent.map((x) => h("button", { type: "button", class: "chip" + (x.day === pick.day ? " on" : ""),
        "aria-pressed": String(x.day === pick.day), onClick: () => {
          app.recordPick = { day: x.day, absent: x.courses.filter((c) => c.absent).map((c) => c.course) }; render();
        } }, `${dayShort(new Date(isoDay(x.day) * 1000).getDay())} ${new Date(isoDay(x.day) * 1000).getDate()}`))),
      h("p", { class: "muted", text: t("recordDayHint") }),
      h("div", { class: "chips" }, day.courses.map((c) => {
        const on = pick.absent.includes(c.course);
        return h("button", { type: "button", class: "chip" + (on ? " missed" : ""), "aria-pressed": String(on), onClick: () => {
          pick.absent = on ? pick.absent.filter((x) => x !== c.course) : pick.absent.concat(c.course); render();
        } }, on ? icon("cross", 14) : null, courseName(c));
      })),
      h("button", { type: "button", class: "btn primary", disabled: busy || null, onClick: () => recordDay(pick.day, pick.absent),
        text: pick.absent.length === 0 ? t("attendedAll") : pick.absent.length === 1 ? t("saveAbsence") : t("saveAbsences", { n: pick.absent.length }) })), i++));
  }
  parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("everyCourse")),
    card({ class: "card list" }, w.attendance.length ? w.attendance.map((a) => h("div", { class: "row abs-row state-" + a.state },
      h("span", { class: "body" },
        h("span", { class: "line" }, h("span", { class: "title", dir: "auto", text: inLang(a.course, a.course_ar) }),
          h("span", { class: "count", text: `${a.count} / ${a.allowed}` })),
        absenceCells(a), h("span", { class: "sub", text: absenceText(a) })),
      stepper(a.course, a))) : h("p", { class: "empty", text: t("noAbsences") }))), i++));
  return h("div", { class: "page narrow" }, parts);
}

function viewRecord(r) {
  const parts = [pageHead(t("record"), t("recordSub"))];
  if (!r.transcript && !r.balance) return h("div", { class: "page narrow single" }, parts, emptyCard(t("recordMissing")));
  let i = 1;
  if (r.balance) {
    const total = Number(r.balance.total);
    const text = Math.abs(total) < 0.005 ? t("nothingDue") : total > 0 ? t("amountDue", { x: total.toFixed(2) }) : t("credit", { x: Math.abs(total).toFixed(2) });
    parts.push(enter(card({ class: "card padded" + (total > 0.005 ? " amber-card" : "") },
      h("div", { class: "line" }, h("strong", { text: t("balance") }), h("span", { class: "muted small", text: t("balanceUpdated", { x: fmtSpan(r.balance.at - Date.now() / 1000) }) })),
      h("b", { class: "big", text })), i++));
  }
  if (r.transcript) {
    const failed = [];
    for (const term of r.transcript.terms) {
      for (const c of term.courses) if (c.passed === false && !c.repeated) failed.push(inLang(c.name_en, c.name_ar));
    }
    parts.push(enter(termsSection(r.transcript.terms), i++));
    if (failed.length) parts.push(enter(h("div", { class: "note amber", text: t("failedNote", { x: joinNames(Array.from(new Set(failed))) }) }), i++));
  }
  return h("div", { class: "page narrow" }, parts);
}

function termsSection(terms) {
  /* Every term of a transcript, newest open: each course with its mark (a fail in red). Yours and a guest's. */
  const rows = terms.map((term, n) => h("details", { class: "term", open: n === 0 || null },
    h("summary", {}, h("span", { class: "grow", dir: "auto", text: termName(term.term) }),
      term.in_progress ? h("span", { class: "muted small", text: t("inProgress") })
        : [h("span", { class: "stack-tight" }, h("b", { class: "num", text: fmtNumber(term.average, 1) }), ofFour(term.average)),
          h("span", { class: "stack-tight" }, h("span", { class: "muted num", text: fmtNumber(term.cumulative, 2) }), ofFour(term.cumulative))],
      icon("down", 14)),
    term.courses.map((c) => h("div", { class: "line kv" }, h("span", { class: "grow", dir: "auto", text: inLang(c.name_en, c.name_ar) }),
      h("b", { class: "num" + (c.passed === false ? " danger" : ""), text: c.mark === null || c.mark === undefined ? "—" : num(c.mark) })))));
  return h("section", { class: "stack" }, sectionTitle(t("everyTerm"), h("span", { class: "muted small", text: t("termGpa") })),
    card({ class: "card list terms" }, rows));
}
