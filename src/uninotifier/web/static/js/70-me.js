// Me and the places reached from it (grades, plan, reminders, attendance).
"use strict";

// ------------------------------------------------------------------ Me and its places

function viewMe(d) {
  const g = d.gpa || {};
  const deg = app.degree && app.degree.available ? app.degree.progress : null;
  const left = deg ? Math.max(deg.term > 0 ? deg.after : deg.remaining, 0) : null;
  const head = pageHead(t("me"), t("meSub"));
  const me = d.me || {};
  const who = me.name ? enter(card({ class: "card me-card" },
    avatar(me, 64),
    h("div", { class: "grow" }, h("strong", { class: "me-name", dir: "auto", text: me.name }),
      h("span", { class: "muted small", text: t("meUni") }))), 1) : null;
  const gpaKnown = g.cumulative !== null && g.cumulative !== undefined;
  const stats = enter(card({ class: "card stats" },
    h("div", { class: "stat" }, h("b", { class: "num", text: fmtNumber(g.cumulative, 2) }),     // two lines, like its neighbour
      h("span", { class: "cap" }, t("gpaNow"), gpaKnown ? " · " : "", ofFour(g.cumulative))),
    h("div", { class: "stat" }, h("b", { class: "num", dir: "ltr" }, deg ? String(deg.passed) : "—", deg ? h("small", { text: ` / ${deg.degree}` }) : null),
      h("span", { text: deg ? t(deg.term > 0 ? "hoursDoneAfter" : "hoursDone", { n: left }) : t("notYet") }))), 1);
  const list = (items) => card({ class: "card list" }, items.map(([name, sub]) =>
    row({ href: "#" + name }, h("span", { class: "tile" }, icon(name, 18)), rowText(t(name), sub), chevron())));
  return h("div", { class: "page narrow" }, head, who, stats,
    enter(h("section", { class: "stack" }, h("h2", { class: "group-title", text: t("meAcademic") }),
      list([["plan", left !== null ? t(deg.term > 0 ? "hoursLeftAfter" : "hoursLeft", { n: left }) : t("notYet")], ["record", t("recordSub")]])), 2),
    enter(h("section", { class: "stack" }, h("h2", { class: "group-title", text: t("meTools") }),
      list([["register", t("registerSub")], ["guest", t("guestSub")]])), 3),
    enter(list([["settings", t("settingsSub")]]), 4));
}

let photoTried = null;

function photoSrc(me) {
  /* Your photo from this device's copy, whole at once (never drawn line by line as it arrives); a new one (its
     version changed) is fetched by itself and replaces it once whole. Until there is a copy, your initials. */
  const kept = pictures.photo;
  if ((!kept || kept.v !== me.v) && !asking.photo && photoTried !== me.v) {
    photoTried = me.v;                                   // asked once per version: a failure is not asked on every draw
    freshPicture("photo", `/api/photo?v=${me.v}`, me.v).then(() => render()).catch(() => null);
  }
  return kept ? kept.url : null;
}

function initials(name) {
  /* The first letters of the first and last word of a name: what stands in for a photo there is none of. */
  const words = String(name || "").trim().split(/\s+/).filter(Boolean);
  return words.length ? (words[0][0] + (words.length > 1 ? words[words.length - 1][0] : "")).toUpperCase() : "";
}

function viewGrades(gr) {
  const parts = [pageHead(t("grades"), t("gradesSub")), coursesSwitch()];
  parts.push(enter(card({ class: "card summary" },
    h("div", { class: "grow" }, h("span", { class: "label" }, t("gpaNow"), infoButton("gpaNow")), h("b", { class: "big num", text: fmtNumber(gr.cumulative, 2) }), ofFour(gr.cumulative)),
    h("a", { href: "#need", class: "btn primary inline", text: t("need") })), 1));
  const rows = gr.courses.map((c) => {
    const [mark] = marksSummary(c);
    const sofar = c.parts && c.parts.sofar;                // the site's coursework, else every part known added up
    const base = c.grade !== null && c.grade !== undefined ? c.grade : sofar ? sofar.got : c.midterm ? c.midterm.got : null;
    const outOf = c.grade !== null && c.grade !== undefined ? 100 : sofar ? sofar.out_of : c.midterm ? c.midterm.out_of : null;
    const pct = base !== null && outOf ? Math.max(0, Math.min(100, (base / outOf) * 100)) : 0;
    const low = base !== null && outOf && base / outOf < 0.5;
    return h("a", { href: courseHref(c.page || c.name), class: "row bar-row" },
      h("span", { class: "body" }, h("span", { class: "title", dir: "auto", text: inLang(c.name, c.name_ar) }),
        h("span", { class: "bar" + (low ? " amber" : "") }, h("i", { style: `width:${pct.toFixed(0)}%` }))),
      h("span", { class: "end num" + (base === null ? " muted" : low ? " amber" : ""), text: base === null ? t("notYet") : mark }));
  });
  parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("termMarks"), infoButton("termMarks")),
    card({ class: "card list" }, rows.length ? rows : h("p", { class: "empty", text: t("noMarks") }))), 2));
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
      h("span", { class: "grow muted", text: x.need <= 0 ? "—" : t("needs", { x: frac(num(Math.max(x.need, 0)), num(x.weight)) }) }),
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

function needBase(c) {
  /* The mark before the final that Need starts from: the one Grades shows (the site's coursework, else every part known
     added up: a midterm and a quiz together), else the midterm alone. */
  return c ? (c.parts && c.parts.sofar) || c.coursework || c.midterm || null : null;
}

function gpaVaries(r) {
  /* The courses need different marks (one that lost marks gives what it can, the others make up): `needed` is then an
     average, and each course's own mark is in the table below. */
  return new Set(Object.values(r.each || {}).map((v) => Math.round(v * 1e4))).size > 1;
}

function viewNeed(gr, wanted) {
  const courses = gr.courses;
  if (!app.need || (wanted && app.need.from !== wanted)) {
    const c = courses.find((x) => x.name === wanted) || courses.find((x) => x.grade === null || x.grade === undefined) || courses[0];
    const base = needBase(c);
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
      const base = needBase(c);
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
          r.needed !== null && r.needed !== undefined && r.status !== "secured" ? h("p", { text: t(gpaVaries(r) ? "eachVaries" : "eachNeeds", { x: num(Math.ceil(r.needed)) }) }) : null,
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

function courseRow(c, choice, nm) {
  const failed = c.status === "failed";
  return h("div", { class: "row slim" },
    failed ? h("span", { class: "tag", text: choice ? t("failedBefore") : t("retake") }) : h("span", { class: "bullet", "aria-hidden": "true" }),
    h("span", { class: "title grow", dir: "auto", text: nm ? nm(c) : inLang(c.name_en, c.name_ar || c.name) }),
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
        h("span", { class: "muted small", text: left <= 0 ? t("gradHere") : take ? t("leftAfter", { n: Number.isInteger(left) ? countOf(left, "hour") : t("hrs", { h: num(left) }) }) : t("skippedTerm") })),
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

/* The bot's own fixed headings, as an entry in Updates is titled on the Arabic app. The bot writes them in English;
   what follows a colon (a course, a mark) is kept as it is. A heading not listed here shows as the bot wrote it. */
const TITLES_AR = {
  "New Assignment": "واجب جديد", "New File": "ملف جديد", "New Quiz / Exam": "اختبار جديد",
  "New Announcement": "إعلان جديد", "New Page": "صفحة جديدة", "New Course Info": "معلومة جديدة عن المادة",
  "New Section Description": "وصف قسم جديد", "New Online Lecture": "محاضرة أونلاين جديدة",
  "Attendance Check-in": "تسجيل الحضور", "New Content": "محتوى جديد", "Content Updated": "تعدّل المحتوى",
  "Grade Posted": "نزلت علامة", "Marks Detected": "نزلت علامات", "New Forum Reply": "رد جديد بالمنتدى",
  "New Forum Topic": "موضوع جديد بالمنتدى", "New Moodle Message": "رسالة جديدة على Moodle",
  "New Moodle Notification": "إشعار جديد على Moodle",
  "Submission Received": "وصل تسليمك", "Instructor Feedback": "ملاحظة من المدرّس",
  "New on Moodle": "جديد على Moodle", "Changed on Moodle": "تعديل على Moodle",
  "Time Changed": "تغيّر الموعد", "Times Changed": "تغيّرت المواعيد",
  "Reminder": "تذكير", "Reminder — 1 hour to go": "تذكير — باقي ساعة",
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

async function planPair(code, plan) {
  /* Say which course of your study plan a course you hold under an older name is (plan null: take it back). */
  try {
    const res = await post("/api/register", { action: "pair", code, plan });
    if (!res.ok) { if (res.status !== 401) notify(res.body.error || t("actionFailed")); return; }
    closeSheet();
    await loadTab("degree");
    notify(t("saved"));
  } catch (e) { notify(t("offline")); }
  render();
}

function sheetPlanPair(s) {
  /* Which plan course a registered course is: every plan course still to take with the same hours, and Cancel. */
  const c = s.course, title = t("planPairTitle", { x: s.name || c.name });
  const nm = oneLang(c.choices, (x) => x.name_en, (x) => x.name_ar || x.name);
  return { label: title, el: h("div", { class: "sheet-body" },
    h("h2", { dir: "auto", text: title }),
    h("p", { class: "info-text", dir: "auto", text: t("planPairHint") }),
    c.choices.length ? c.choices.map((x) => h("button", { type: "button", class: "btn reg-move", onClick: () => planPair(c.portal_code, x.code) },
      h("strong", { dir: "auto", text: nm(x) }),
      h("span", { class: "muted small", dir: "ltr", text: `${x.code} · ${hours(x.hours)}` })))
      : h("p", { class: "muted small", text: t("planPairNone") }),
    h("button", { type: "button", class: "btn", onClick: closeSheet, text: t("cancel") })) };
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
  const next = Math.min(Number(g.next) || 0, left);     // registered for next term: its own colour, never this term's
  parts.push(enter(card({ class: "card padded progress" },
    h("div", { class: "line" }, h("b", { class: "big", text: term ? t("hoursLeftAfter", { n: left }) : t("hoursLeft", { n: left }) }),
      h("span", { class: "muted", text: t("ofDegree", { a: g.passed, b: g.degree }) })),
    h("div", { class: "stackbar", role: "img", "aria-label": `${g.passed} ${t("passed")}, ${counted} ${t("thisTermShort")}, ${next ? `${next} ${t("nextTermShort")}, ` : ""}${left - next} ${t("leftShort")}` },
      h("span", { class: "s-pass", style: `flex:${Number(g.passed) || 0}` }), term ? h("span", { class: "s-term", style: `flex:${counted}` }) : null,
      next ? h("span", { class: "s-next", style: `flex:${next}` }) : null,
      h("span", { class: "s-left", style: `flex:${left - next || 0.001}` })),
    h("div", { class: "legend" },
      h("span", {}, h("i", { class: "s-pass" }), `${t("passed")} ${g.passed}`),
      term ? h("span", {}, h("i", { class: "s-term" }), `${t("thisTermShort")} ${counted}`) : null,
      next ? h("span", {}, h("i", { class: "s-next" }), `${t("nextTermShort")} ${next}`) : null,
      h("span", {}, h("i", { class: "s-left" }), `${t("leftShort")} ${left - next}`)),
    d.read_at ? h("span", { class: "muted small", text: t("readOn", { x: fmtSpan(d.read_at - Date.now() / 1000) }) }) : null), i++));
  if (d.graduation) parts.push(enter(gradPlanner(d.graduation, hoursKey) || graduationCard(d.graduation), i++));

  const ahead = d.next_term || [];
  const nm = oneLang([...d.this_term, ...ahead, ...d.groups.flatMap((g) => g.courses)], (c) => c.name_en, (c) => c.name_ar || c.name);
  if (d.this_term.length) {
    parts.push(h("details", { class: "more", open: "open", "data-key": "thisTerm" }, h("summary", {}, t("thisTermTitle"), icon("down", 16)),
      h("p", { class: "foot", text: t("thisTermNote") }),
      card({ class: "card list" }, d.this_term.map((c) => h("div", { class: "row slim" }, h("span", { class: "bullet now", "aria-hidden": "true" }),
        rowText(nm(c), prefs.lang === "ar" ? c.group_ar : c.group), h("span", { class: "end num", text: hours(c.hours) })))),
      d.completes.length ? h("p", { class: "foot", text: `${t("completes")}: ${d.completes.map((c) => (prefs.lang === "ar" ? c.title_ar : c.title)).join(" · ")}` }) : null));
  }
  if (ahead.length) {                                  // what you registered for next term (Register's last look)
    const after = Math.max(left - (Number(g.next) || 0), 0);
    parts.push(h("details", { class: "more", open: "open", "data-key": "nextTerm" }, h("summary", {}, t("nextTermTitle"), icon("down", 16)),
      h("p", { class: "foot", text: t("nextTermNote") }),
      // a course your registration calls by another name has that name in brackets
      // an older name nothing ties to your plan: you say which plan course it is (yours only), or take a pair back
      card({ class: "card list" }, ahead.map((c) => {
        const ask = !c.paired && Array.isArray(c.choices);
        const tie = hoursKey !== "planHours" ? null
          : c.paired ? h("button", { type: "button", class: "mini-btn", onClick: () => planPair(c.portal_code, null), text: t("planUnpair") })
          : ask ? h("button", { type: "button", class: "mini-btn", onClick: () => openSheet({ kind: "planpair", course: c, name: nm(c) }), text: t("planPairAsk") }) : null;
        const sub = [prefs.lang === "ar" ? c.group_ar : c.group, c.paired ? t("planPaired") : "", ask ? t("planNotTied") : ""].filter(Boolean).join(" · ");
        const text = rowText(c.also ? `${nm(c)} (${c.also})` : nm(c), sub);
        if (tie) text.append(h("span", { class: "row-actions plan-tie" }, tie));
        return h("div", { class: "row slim" }, h("span", { class: "bullet next", "aria-hidden": "true" }), text, h("span", { class: "end num", text: hours(c.hours) }));
      })),
      h("p", { class: "foot", text: [t("leftAfterNext", { n: countOf(after, "hour") }),
        ...((d.completes_next || []).length ? [`${t("completesNext")}: ${d.completes_next.map((c) => (prefs.lang === "ar" ? c.title_ar : c.title)).join(" · ")}`] : [])].join(" · ") })));
  }
  if (d.groups.length) {
    parts.push(h("details", { class: "more", "data-key": "stillToTake" }, h("summary", {}, t("stillToTake"), icon("down", 16)),
      d.groups.map((grp) => {
        const label = grp.choice ? (grp.pick === 1 ? t("pickOne") : grp.pick ? t("pickN", { n: countOf(grp.pick, "course") }) : t("pickH", { h: grp.left })) : hours(grp.left);
        return card({ class: "card list group" },
          h("div", { class: "group-head" }, h("strong", { dir: "auto", text: prefs.lang === "ar" ? grp.title_ar : grp.title }), h("span", { class: "muted small", text: label })),
          grp.courses.map((c) => courseRow(c, grp.choice, nm)));
      })));
  }
  if (d.placement) {
    parts.push(h("details", { class: "more", "data-key": "placement" }, h("summary", {}, `${t("placementTitle")} · +${d.placement.extra}${d.placement.left ? "" : " · " + t("placementDone")}`, icon("down", 16)),
      card({ class: "card list" }, d.placement.exams.map(examLine))));
  }
  return parts;
}

function reminderBody(r) {
  /* The rest of a reminder's note, its own lines kept, the whole of it behind "Read more". */
  const rest = r.note.split("\n").slice(1).join("\n").trim();
  return rest ? h("div", { class: "reminder-note" }, clampedText("reminder|" + r.id, "", rest)) : null;
}

function viewReminders(d) {
  const now = d.now;
  const endOfDay = new Date(now * 1000); endOfDay.setHours(24, 0, 0, 0);
  const soon = d.reminders.filter((r) => r.due < endOfDay.getTime() / 1000);
  const later = d.reminders.filter((r) => r.due >= endOfDay.getTime() / 1000);
  const reminderRow = (r) => h("div", { class: "row-wrap" }, h("div", { class: "row reminder-row" },
    h("span", { class: "when" }, h("b", { text: fmtTime(r.due) }), h("span", { text: fmtWeekday(r.due) })),
    rowText(r.note.split("\n")[0], [fmtLeft(r.due - now), r.course].filter(Boolean).join(" · ")),
    h("div", { class: "row-actions" },
      iconButton("edit", t("editReminder"), () => openSheet({ kind: "reminder", id: r.id, note: r.note, due: r.due, pick: true, dueAt: null }), "small"),
      iconButton("snooze", t("snooze"), () => reminderAction({ action: "snooze", id: r.id }, t("snoozed")), "small"),
      iconButton("trash", t("delete"), () => openSheet({ kind: "ask", title: t("deleteConfirm"), yesText: t("delete"),
        text: `${r.note.split("\n")[0]} · ${fmtWeekday(r.due)} ${fmtTime(r.due)}`,
        yes: () => reminderAction({ action: "delete", id: r.id }, t("deleted")) }), "small danger"))), reminderBody(r));
  let i = 1;
  const parts = [pageHead(t("reminders"), d.reminders.length ? t("comingUpN", { n: d.reminders.length }) : "", [plusButton()])];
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

function attendanceHead(list) {
  /* The line under Attendance: [string key, values]. A course over its limit is said as that, never as "close". */
  const total = list.reduce((sum, a) => sum + a.count, 0);
  const over = list.filter((a) => a.state === "deprived").length;
  if (over) return [over === 1 ? "attendanceOver1" : over === 2 ? "attendanceOver2" : "attendanceOver", { n: total, k: over }];
  if (list.some((a) => a.state !== "ok")) return ["attendanceClose", { n: total }];
  return [total === 1 ? "attendanceSum1" : "attendanceSum", { n: total }];
}

function viewAttendance(w) {
  const parts = [pageHead(t("attendance"), t(...attendanceHead(w.attendance))), coursesSwitch()];
  let i = 1;
  if (w.question) parts.push(enter(attendCard(w.question, w.now), i++));
  parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("everyCourse"), infoButton("everyCourse")),
    card({ class: "card list" }, w.attendance.length ? w.attendance.map((a) => h("div", { class: "row abs-row state-" + a.state },
      h("span", { class: "body" },
        h("span", { class: "line" }, h("span", { class: "title", dir: "auto", text: inLang(a.course, a.course_ar) }),
          h("span", { class: "count", text: frac(a.count, a.allowed) })),
        absenceCells(a), h("span", { class: "sub", text: absenceText(a) })),
      stepper(a.course, a))) : h("p", { class: "empty", text: t("noAbsences") }))), i++));
  if ((w.history || []).length) {
    parts.push(enter(attendByCourse(w), i++));
    parts.push(enter(attendByWeek(w), i++));
  }
  return h("div", { class: "page narrow" }, parts);
}

const ATTEND_MARK = { present: "✓", absent: "✗", unknown: "?" };

function attendMark(state) {
  return h("span", { class: "att-mark " + state, role: "img", "aria-label": t("att_" + state), text: ATTEND_MARK[state] || "?" });
}

function attendShortDate(stamp) {
  return new Intl.DateTimeFormat(locale(), { day: "numeric", month: "short" }).format(new Date(isoDay(stamp) * 1000));
}

function attendByCourse(w) {
  /* Each course, lecture by lecture: the date, the day and whether you were there (as you answered the bot). */
  const name = new Map(w.attendance.map((a) => [a.course, inLang(a.course, a.course_ar)]));
  const courses = w.attendance.map((a) => a.course);
  return h("section", { class: "stack" }, sectionTitle(t("attByCourse"), infoButton("attByCourse")),
    card({ class: "card list" }, courses.map((course) => {
      const days = w.history.map((d) => [d.day, (d.courses.find((c) => c.course === course) || {}).state]).filter(([, s]) => s);
      const missed = days.filter(([, s]) => s === "absent").length;
      return h("details", { class: "term att-course" },
        h("summary", {}, h("span", { class: "grow", dir: "auto", text: name.get(course) || course }),
          h("span", { class: "muted small", text: t("attLectures", { n: countOf(days.length, "lecture"), m: missed }) }), icon("down", 14)),
        days.length ? h("table", { class: "att-table" },
          h("thead", {}, h("tr", {}, h("th", { text: t("attDate") }), h("th", { text: t("attDay") }), h("th", { text: t("attHere") }))),
          h("tbody", {}, days.map(([day, state]) => h("tr", { class: state },
            h("td", { class: "num", text: attendShortDate(day) }), h("td", { text: fmtWeekday(isoDay(day)) }), h("td", {}, attendMark(state))))))
          : h("p", { class: "muted small", text: t("attNone") }));
    })));
}

function attendByWeek(w) {
  /* Week by week (Sunday first), newest open: each day with its courses and whether you were there. */
  const name = new Map(w.attendance.map((a) => [a.course, inLang(a.course, a.course_ar)]));
  const weeks = [];
  for (const d of w.history) {
    const at = new Date(isoDay(d.day) * 1000);
    const sunday = new Date(at.getFullYear(), at.getMonth(), at.getDate() - at.getDay()).getTime() / 1000;
    if (!weeks.length || weeks[weeks.length - 1].start !== sunday) weeks.push({ start: sunday, days: [] });
    weeks[weeks.length - 1].days.push(d);
  }
  return h("section", { class: "stack" }, sectionTitle(t("attByWeek")),
    card({ class: "card list terms" }, weeks.map((wk, n) => {
      const all = wk.days.flatMap((d) => d.courses), here = all.filter((c) => c.state === "present").length;
      return h("details", { class: "term", open: n === 0 || null },
        h("summary", {}, h("span", { class: "grow", text: t("attWeekOf", { x: attendShortDate(localStamp(wk.start)) }) }),
          h("span", { class: "muted small", text: t("attHereOf", { n: here, m: all.length }) }), icon("down", 14)),
        h("table", { class: "att-table week" }, h("tbody", {}, wk.days.slice().reverse().map((d) => h("tr", {},
          h("td", { class: "att-day" }, h("strong", { text: fmtWeekday(isoDay(d.day)) }), h("span", { class: "muted small num", text: attendShortDate(d.day) })),
          h("td", {}, h("div", { class: "att-chips" }, d.courses.map((c) => h("span", { class: "att-chip " + c.state },
            attendMark(c.state), h("span", { dir: "auto", text: name.get(c.course) || c.course }))))))))));
    })));
}

function localStamp(ts) {
  const d = new Date(ts * 1000), pad = (x) => String(x).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function recordReadButton(r) {
  /* Read from the portal: the transcript and the balance, read now (the portal may ask for a code: its sheet comes). */
  const busy = !!(app.busy.recordRead || (r.reading && r.reading.since));
  return h("button", { type: "button", class: "mini-btn strong", disabled: busy || null, onClick: readRecord },
    icon("refresh", 15), busy ? t("recordReading") : t("recordRead"));
}

function viewRecord(r) {
  const parts = [pageHead(t("record"), t("recordSub"), recordReadButton(r))];
  const read = r.reading || {};
  if (read.error && !read.since) parts.push(h("div", { class: "note amber", dir: "auto", text: t("recordReadFailed", { x: read.error }) }));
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
      for (const c of term.courses) if (c.passed === false && !c.repeated) failed.push(termNames(r.transcript.terms)(c));
    }
    parts.push(enter(termsSection(r.transcript.terms), i++));
    if (failed.length) parts.push(enter(h("div", { class: "note amber", text: t("failedNote", { x: joinNames(Array.from(new Set(failed))) }) }), i++));
  }
  return h("div", { class: "page narrow" }, parts);
}

function termNames(terms) {
  return oneLang(terms.flatMap((term) => term.courses), (c) => c.name_en, (c) => c.name_ar);
}

function termsSection(terms) {
  /* Every term of a transcript, newest open: each course with its mark (a fail in red). Yours and a guest's. Its
     names in one language: English only when every course has an English name. */
  const nm = termNames(terms);
  const rows = terms.map((term, n) => h("details", { class: "term", open: n === 0 || null },
    h("summary", {}, h("span", { class: "grow", dir: "auto", text: termName(term.term) }),
      term.postponed ? h("span", { class: "pill", text: t("postponed") })
        : term.in_progress ? h("span", { class: "muted small", text: t("inProgress") })
        : [h("span", { class: "stack-tight" }, h("b", { class: "num", text: fmtNumber(term.average, 1) }), ofFour(term.average)),
          h("span", { class: "stack-tight" }, h("span", { class: "muted num", text: fmtNumber(term.cumulative, 2) }), ofFour(term.cumulative))],
      icon("down", 14)),
    term.courses.map((c) => h("div", { class: "line kv" }, h("span", { class: "grow", dir: "auto", text: nm(c) }),
      h("b", { class: "num" + (c.passed === false ? " danger" : ""), text: c.mark === null || c.mark === undefined ? "—" : num(c.mark) })))));
  return h("section", { class: "stack" }, sectionTitle(t("everyTerm"), h("span", { class: "muted small" }, t("termGpa"), infoButton("everyTerm"))),
    rows.length ? card({ class: "card list terms" }, rows) : card({ class: "card padded" }, h("p", { class: "muted small", text: t("noTermsYet") })));
}
