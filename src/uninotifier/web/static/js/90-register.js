// Register for me.
"use strict";

// ------------------------------------------------------------------ Register for me (the helper: web/register.py)

/* One question at a time. The choices are a draft kept here (a screen redraws itself, so a field's value lives in
   `reg.draft`, not in the page). Nothing reaches the portal from here except "Start watching" and "Register this one",
   each after a clear "what changes"; checking only reads, practice only plays on a made-up portal. Every part that
   needs explaining has an (i): it opens a short note instead of a line of text under it. */
const reg = { tab: "", began: false, draft: null, busy: "", sure: -1, timer: null, watch: 24, openCourse: new Set(), showBlocked: false, view: {}, filter: "all", fitOnly: false };
const REG_DAYS = { en: { Sun: "Sun", Mon: "Mon", Tue: "Tue", Wed: "Wed", Thu: "Thu", Sat: "Sat" },
                   ar: { Sun: "الأحد", Mon: "الاثنين", Tue: "الثلاثاء", Wed: "الأربعاء", Thu: "الخميس", Sat: "السبت" } };
const REG_TIMES = (() => { const out = []; for (let m = 7 * 60; m <= 19 * 60; m += 30) out.push(`${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`); return out; })();

function infoButton(key) {
  return h("button", { type: "button", class: "info-btn", "aria-label": t("regInfo"),
    onClick: (e) => { e.stopPropagation(); openSheet({ kind: "info", title: t(key), text: t(key + "Info") }); }, text: "i" });
}

async function regChooseSection(req) {
  /* Make a section your choice. When it clashes with a course you hold, ask what to do with that course (move it to
     another of its sections, drop it, or cancel), one course at a time; nothing is registered here: each choice is
     added to your new week (one option in Schedule), and its button asks once more before anything starts. */
  const a = await regAct({ ...req, keep: true }, "choose");
  if (!a) { render(); return; }
  if (a.clash) { openSheet({ kind: "regclash", req, clash: a.clash }); render(); return; }
  if (app.sheet && (app.sheet.kind === "regclash" || app.sheet.kind === "regcell")) closeSheet();
  regTake(a); render();
  if (reg.tab !== "schedule") notify(t("regAddedToWeek"));        // the week is built in Schedule: say where it went
}

let regNames = {};                        // portal code -> English name, where one is known (the server's names_en)
let regAlso = {};                         // course list code -> the other name your registered schedule gives it (also_named)
const ARABIC = /[؀-ۿ]/;

function regName(code, name, bare) {
  /* A course in the app's language: English on the English app where its English name is known; otherwise the
     portal's Arabic name, as it is. A course the schedule calls by another name has that name in brackets (not when
     `bare`: the caller shows it on a line of its own). */
  const shown = prefs.lang === "ar" ? (name || code || "") : (regNames[code] || name || code || "");
  const other = regAlso[code];
  return !bare && other && other !== shown && !shown.includes(`(${other})`) ? `${shown} (${other})` : shown;
}

function regNameDir(text) {
  /* An Arabic name on the English app reads and sits right to left. */
  return prefs.lang !== "ar" && ARABIC.test(text || "") ? "rtl" : "auto";
}

function sheetRegClash(s) {
  const c = { ...s.clash, name: regName(s.clash.code, s.clash.name) }, first = c.with[0];
  const other = { ...first, name: regName(first.code, first.name) };
  const pick = (answer) => regChooseSection({ ...s.req, resolve: [...(s.req.resolve || []), { code: other.code, ...answer }] });
  const busy = regBusy() || null;
  return { label: t("regClashTitle", { y: other.name }), el: h("div", { class: "sheet-body reg-clash" },
    h("h2", { dir: "auto", text: t("regClashTitle", { y: other.name }) }),
    h("p", { class: "info-text", dir: "auto", text: t("regClashText", { x: c.name, s: c.section, y: other.name }) }),
    h("p", { class: "muted small", dir: "auto" }, h("strong", { text: other.name + " · " }), regWhen(other.now)),
    other.moves.length ? h("span", { class: "label", text: t("regClashMove") }) : null,
    other.moves.map((m) => h("button", { type: "button", class: "btn reg-move", disabled: busy, onClick: () => pick({ do: "move", section: m.section }) },
      h("strong", { dir: "auto", text: regWhen({ sections: [m.section], slots: m.slots }) }),
      h("span", { class: "muted small", dir: "auto", text: [m.teacher, m.seats === null || m.seats === undefined ? "" : t("regSeats", { n: m.seats })].filter(Boolean).join(" · ") }))),
    other.moves.length ? null : h("p", { class: "muted small", dir: "auto", text: t("regClashNoMove", { y: other.name }) }),
    h("button", { type: "button", class: "btn danger-btn", disabled: busy, onClick: () => pick({ do: "drop" }),
      text: t("regClashDrop", { y: other.name, n: other.hours }) }),
    h("button", { type: "button", class: "btn", onClick: closeSheet, text: t("cancel") })) };
}

function sheetRegConfirm(s) {
  /* The last step before anything reaches the portal: every change in words, what happens to a full seat, how long to
     watch, and Yes or Cancel. */
  const o = s.option;
  const go = async () => {
    const a = await regAct({ action: "use", option: s.index, hours: reg.watch }, "use");
    if (a) { closeSheet(); regTake(a); notify(o.waits ? t("regWatching") : t("regOn")); }
    render(); renderSheet();
  };
  const title = o.waits ? t("regConfirmWatch") : t("regConfirmNow");
  return { label: title, el: h("div", { class: "sheet-body reg-confirm" },
    h("h2", { text: title }),
    regChangeList(o),
    h("p", { class: "info-text", dir: "auto", text: !o.waits ? t("regNowHow") : t(regWaitKey(o, "regSeatHow")) }),
    o.waits ? h("span", { class: "label", text: t("regWatch") }) : null,
    o.waits ? segmented(t("regWatch"), [[8, t("regH8")], [24, t("regD1")], [72, t("regD3")], [168, t("regD7")]], reg.watch,
      (v) => { reg.watch = v; renderSheet(); }) : null,
    h("button", { type: "button", class: "btn primary", disabled: regBusy() || null, onClick: go,
      text: reg.busy === "use" ? "…" : o.waits ? t("regYesWatch") : t("regSure") }),
    h("button", { type: "button", class: "btn", onClick: closeSheet, text: t("cancel") })) };
}

function sheetInfo(s) {
  return { label: s.title, el: h("div", { class: "sheet-body" }, h("h2", { dir: "auto", text: s.title }),
    h("p", { class: "info-text", dir: "auto", text: s.text }), h("button", { type: "button", class: "btn primary", onClick: closeSheet, text: t("close") })) };
}

function regDraft(d) {
  if (!reg.draft) {
    const g = d && d.goal;
    reg.draft = g ? JSON.parse(JSON.stringify(g)) : { pick_for_me: true, ask_first: true, wants: [], hours: [12, 18], mode: "fill", until: "",
      prefs: { earliest: "", latest: "", max_days: null, style: "", avoid_days: [], prefer_days: [], never_days: [], free: [], max_gap: null,
        avoid_teachers: [], firm: [] } };
  }
  return reg.draft;
}

async function regAct(payload, busy) {
  if (reg.busy) return null;
  reg.busy = busy; render();
  let answer = null;
  try {
    const res = await post("/api/register", payload);
    if (res.ok) answer = res.body;
    else if (res.status !== 401) notify(res.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  }
  reg.busy = "";
  return answer;
}

function regTake(answer) {
  if (!answer || !answer.status) return;
  app.register = answer;
  app.changedAt.register = Date.now();
}

function regWatch() {
  /* While it checks, waits or works, the screen asks again by itself: the answer appears without a refresh. One
     question pending at a time, never put off by a redraw (taps redraw often: the answer must still come). */
  const d = app.register;
  if (app.tab !== "register" || !d || !(d.looking || d.armed)) { clearTimeout(reg.timer); reg.timer = null; return; }
  const gap = d.looking ? 3000 : 10000;
  if (reg.timer && reg.timerGap <= gap) return;      // one already asks as soon as needed (a read just began: sooner)
  clearTimeout(reg.timer);
  reg.timerGap = gap;
  reg.timer = setTimeout(async () => {
    try { if (app.tab === "register") await loadTab("register"); } catch (e) { /* asked again below */ }
    reg.timer = null;
    if (app.tab === "register" && !typing()) renderSoft();
    regWatch();
  }, gap);
}

function regBusy() {
  /* Something is under way on the portal: a step of yours, or a read of it (which holds the portal until done). */
  return !!reg.busy || !!reg.looking;
}

function regReady(d) {
  /* A look to show: kept on the screen while a new one is read (the screen never empties), unless it found
     registration shut. */
  const look = d.look;
  return !!look && !(d.watch && d.watch.open === false) && !["closed", "unavailable", "error"].includes(look.state);
}

function weekTable(lines) {
  /* A week written as a text table (| Time | Sun | ... |) drawn as a real table: a row per time, a column per day. */
  const rows = (lines || []).filter((l) => l.trim().startsWith("|")).map((l) => l.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
  const body = rows.filter((r) => !r.every((c) => /^:?-{2,}:?$/.test(c)));
  if (body.length < 2) return null;
  const days = REG_DAYS[prefs.lang] || REG_DAYS.en;
  const cell = (c) => {
    if (c === "X" || c === "") return h("td", { class: "none", text: "·" });
    const online = c.endsWith("(online)");
    return h("td", { dir: "auto" }, online ? c.slice(0, -8).trim() : c, online ? h("span", { class: "wk-online", text: t("onlineTag") }) : null);
  };
  return h("div", { class: "week-wrap" }, h("table", { class: "week-table" },
    h("thead", {}, h("tr", {}, body[0].map((c, i) => h("th", { text: i === 0 ? "" : days[c] || c })))),
    h("tbody", {}, body.slice(1).map((r) => h("tr", {}, r.map((c, i) => i === 0 ? h("th", { class: "time", dir: "ltr", text: c }) : cell(c)))))));
}

function regGrid(lines) {
  return weekTable(lines) || h("p", { class: "muted small", text: (lines || []).join(" ") });
}

function regLine(title, key, end) {
  /* A row of a card: its name, an (i) when it needs explaining, and what you set on the right. */
  return h("div", { class: "reg-line" }, h("span", { class: "reg-name" }, h("span", { dir: "auto", text: title }), key ? infoButton(key) : null), end);
}

function regChoice(title, key, on, pick) {
  const go = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } };
  return h("div", { class: "reg-choice" + (on ? " on" : ""), role: "radio", tabindex: "0", "aria-checked": String(on), onClick: pick, onKeydown: go },
    h("span", { class: "reg-radio", "aria-hidden": "true" }), h("strong", { dir: "auto", text: title }), infoButton(key));
}

function regStepper(value, min, max, set, label, text) {
  return h("div", { class: "reg-stepper" },
    h("button", { type: "button", class: "mini-btn", "aria-label": "−", disabled: value <= min || null, onClick: () => { set(value - 1); render(); }, text: "−" }),
    h("strong", { class: "num", "aria-label": label, text }),
    h("button", { type: "button", class: "mini-btn", "aria-label": "+", disabled: value >= max || null, onClick: () => { set(value + 1); render(); }, text: "+" }));
}

function regChips(key, p, noneLabel) {
  const days = REG_DAYS[prefs.lang] || REG_DAYS.en;
  const none = !(p[key] || []).length;
  return h("div", { class: "chips reg-days" }, h("button", { type: "button", class: "chip app" + (none ? " on" : ""), "aria-pressed": String(none),
    onClick: () => { p[key] = []; render(); }, text: noneLabel || t("regLetApp") }), (app.register.days || []).map((day) => h("button", { type: "button",
    class: "chip" + ((p[key] || []).includes(day) ? " on" : ""), "aria-pressed": String((p[key] || []).includes(day)),
    onClick: () => { const set = new Set(p[key] || []); set.has(day) ? set.delete(day) : set.add(day); p[key] = [...set]; render(); }, text: days[day] || day })));
}

function regTimeSelect(p, key, label, info) {
  const el = h("select", { class: "field reg-select", "aria-label": label },
    h("option", { value: "", text: t("regLetApp") }), REG_TIMES.map((x) => h("option", { value: x, text: x, selected: p[key] === x || null })));
  el.addEventListener("change", () => { p[key] = el.value; render(); });        // drawn again: the count of weeks follows
  return regLine(label, info, el);
}

function regRules(g, d) {
  /* The choices in plain sentences. */
  const days = REG_DAYS[prefs.lang] || REG_DAYS.en;
  const p = g.prefs, list = (xs) => xs.map((x) => days[x] || x).join(", ");
  const known = new Map(((d && d.courses) || []).map((c) => [c.code, regName(c.code, inLang(c.name, c.name_ar || c.name))]));
  const rules = [g.pick_for_me ? t("regRuleAuto", { n: g.hours[1] })
    : t("regRuleMine", { n: g.hours[1], x: g.wants.map((w) => (w.must ? "★ " : "") + (known.get(w.code) || w.name || w.code)).join(", ") }),
    g.ask_first ? t("regRuleAsk") : t("regRuleGo")];
  const wishes = [];
  if (p.prefer_days.length) wishes.push(t("regRulePrefer", { x: list(p.prefer_days) }));
  if (p.avoid_days.length) wishes.push(t("regRuleAvoid", { x: list(p.avoid_days) }));
  if (p.max_days) wishes.push(t("regRuleMax", { n: p.max_days }));
  if (p.style) wishes.push(t(p.style === "few" ? "regRuleFew" : "regRuleLight"));
  if (p.earliest) wishes.push(t("regRuleFirst", { x: p.earliest }));
  if (p.latest) wishes.push(t("regRuleLast", { x: p.latest }));
  const ul = (xs) => h("ul", { class: "reg-rules" }, xs.map((x) => h("li", { dir: "auto", text: x })));
  return h("div", { class: "reg-groups" },
    h("div", { class: "reg-group" }, h("span", { class: "reg-tag firm", text: t("regTagRules") }), ul(rules)),
    h("div", { class: "reg-group" }, h("span", { class: "reg-name" }, h("span", { class: "reg-tag", text: t("regTagWishes") }), infoButton("regWishes")),
      wishes.length ? ul(wishes) : h("p", { class: "muted small", text: t("regNoWishes") })));
}

function regBodies(d, g) {
  const p = g.prefs, hoursNow = g.hours[1];
  const held = new Set(((d.look && d.look.held) || []).map((x) => x.code));      // registered on the portal now
  return {
    1: () => {
      const list = (d.courses || []).map((c) => {
        const want = g.wants.find((w) => w.code === c.code);
        return h("div", { class: "reg-course" },
          h("button", { type: "button", class: "reg-tick" + (want ? " on" : ""), role: "checkbox", "aria-checked": String(!!want), "aria-label": c.name,
            onClick: () => { if (want) g.wants.splice(g.wants.indexOf(want), 1); else g.wants.push({ code: c.code, name: c.name, must: false }); render(); } },
            want ? icon("check", 16) : null),
          h("span", { class: "reg-name grow" }, h("strong", { dir: "auto", text: regName(c.code, inLang(c.name, c.name_ar || c.name)) }),
            h("span", { class: "muted small", text: [hours(c.hours), held.has(c.code) ? t("regYours") : ""].filter(Boolean).join(" · ") })),
          want ? h("button", { type: "button", class: "mini-btn" + (want.must ? " strong" : ""), "aria-pressed": String(want.must),
            onClick: () => { want.must = !want.must; render(); }, text: "★ " + t("regMust") }) : null);
      });
      return [h("div", { class: "stack", role: "radiogroup" },
          regChoice(t("regAuto"), "regAuto", g.pick_for_me, () => { g.pick_for_me = true; render(); }),
          regChoice(t("regMine"), "regMine", !g.pick_for_me, () => { g.pick_for_me = false; render(); })),
        !g.pick_for_me ? card({ class: "card padded reg-courses" }, list.length ? list : h("p", { class: "empty", text: t("regNoCourses") })) : null,
        card({ class: "card padded" }, regLine(t("regHoursTitle"), "regHoursTitle",
          regStepper(hoursNow, 3, 21, (v) => { g.hours = [Math.min(12, v), v]; }, t("regHoursTitle"), hours(hoursNow))))];
    },
    2: () => [card({ class: "card padded" }, regChips("prefer_days", p))],
    3: () => [card({ class: "card padded" }, regChips("avoid_days", p)),
      card({ class: "card padded reg-lines" },
        regLine(t("regMaxDays"), "regMaxDays",
          regStepper(p.max_days || 6, 1, 6, (v) => { p.max_days = v >= 6 ? null : v; }, t("regMaxDays"), p.max_days ? String(p.max_days) : t("regLetApp"))),
        regLine(t("regStyle"), "regStyle"),
        segmented(t("regStyle"), [["", t("regLetApp")], ["few", t("regStyleFew")], ["light", t("regStyleLight")]], p.style || "", (v) => { p.style = v; render(); }))],
    4: () => [card({ class: "card padded reg-lines" }, regTimeSelect(p, "earliest", t("regFirst"), "regFirst"), regTimeSelect(p, "latest", t("regLast"), "regLast"))],
    6: () => regRulesBody(d, g),
    5: () => [h("div", { class: "stack", role: "radiogroup" },
      regChoice(t("regAsk"), "regAsk", g.ask_first, () => { g.ask_first = true; render(); }),
      regChoice(t("regGo"), "regGo", !g.ask_first, () => { g.ask_first = false; render(); }))],
  };
}

function regChoicesPage(d) {
  /* Every question on one page, each with its own title: change any of them and save; no steps to walk back through. */
  if (d.armed) return h("div", { class: "reg-body" }, card({ class: "card padded" }, h("p", { text: t("regLocked") }),
    h("button", { type: "button", class: "btn danger-btn", disabled: !!reg.busy || null, text: t("regTurnOff"),
      onClick: async () => { regTake(await regAct({ action: "stop" }, "stop")); render(); } })));
  const g = regDraft(d), bodies = regBodies(d, g);
  const ok = g.pick_for_me || g.wants.length;
  return h("div", { class: "reg-body" },
    [1, 2, 3, 4, 6, 5].map((n) => h("section", { class: "reg-section" },
      h("div", { class: "reg-head" }, h("h2", { class: "reg-title", dir: "auto", text: t(n === 6 ? "regMustTitle" : "reg" + n + "Title") }),
        infoButton(n === 6 ? "regMustTitle" : "reg" + n + "Title")),
      h("div", { class: "reg-body" }, bodies[n]()))),
    h("div", { class: "reg-save" }, regFitLine(d, g), h("button", { type: "button", class: "btn primary", disabled: !ok || !!reg.busy || null,
      onClick: async () => {
        const a = await regAct({ action: "save", goal: g }, "save");
        regTake(a);
        if (a) { reg.draft = null; reg.tab = "courses"; notify(t("saved")); }
        render();
      }, text: t("save") })));
}

const SEC_DAY = { "ح": 0, "ن": 1, "ث": 2, "ر": 3, "خ": 4, "س": 6 };                    // the portal's day letters, Sunday = 0

function secTime(text) {
  /* "[ 09:30_11:00 ] ح (و) ث (ن)" -> "Sun, Tue (online) 9:30–11:00": when a section meets, in words. */
  const out = [];
  for (const m of String(text || "").matchAll(/\[\s*(\d{1,2}):(\d{2})\s*_\s*(\d{1,2}):(\d{2})\s*\]([^\[]*)/g)) {
    const days = [...m[5].matchAll(/([سحنثرخ])\s*\(\s*([ونم])\s*\)/g)]
      .map((d) => dayShort(SEC_DAY[d[1]]) + (d[2] === "ن" ? ` (${t("onlineTag")})` : ""));
    out.push(`${days.join(prefs.lang === "ar" ? "، " : ", ")} \u2066${Number(m[1])}:${m[2]}–${Number(m[3])}:${m[4]}\u2069`);   // the time reads left to right
  }
  return out.join(" · ");
}

const REG_ORDER = ["Sun", "Mon", "Tue", "Wed", "Thu", "Sat"];
const regMin = (m) => (m === null || m === undefined ? "–" : `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`);
const regEntryId = (e) => `${e.code}|${e.section}|${e.day}|${e.start}|${e.end}`;

function regWhen(side) {
  /* One side of a change in words: "Section 2 · Mon (online), Wed 11:00–12:30". */
  const days = REG_DAYS[prefs.lang] || REG_DAYS.en;
  const comma = prefs.lang === "ar" ? "، " : ", ";
  const times = (side.slots || []).map((s) => s.days.map(([d, held]) => (days[d] || d) + (held === "online" ? ` (${t("onlineTag")})` : "")).join(comma)
    + " \u2066" + regMin(s.start) + "–" + regMin(s.end) + "\u2069");          // the time range always reads left to right
  const parts = [(side.sections || []).length ? t("regSection", { s: side.sections.join(", ") }) : "",
    (side.labs || []).length ? t("regLabSec", { s: side.labs.join(", ") }) : ""].filter(Boolean);
  return [...parts, ...times].join(" · ");
}

function regCompareGrid(o, view) {
  /* The week you hold, the new one, or the new one with what changed marked: a row per time, a column per day of either
     week. A new class is filled with the accent and says what was there; a class that leaves is struck through. */
  const days = REG_DAYS[prefs.lang] || REG_DAYS.en;
  const all = [...o.now, ...o.new];
  const cols = REG_ORDER.filter((d) => all.some((e) => e.day === d));
  const blocks = [...new Map(all.map((e) => [`${e.start}-${e.end}`, [e.start, e.end]])).values()].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (!cols.length) return h("p", { class: "muted small", text: t("regEmptyWeek") });
  const nowIds = new Set(o.now.map(regEntryId)), newIds = new Set(o.new.map(regEntryId));
  const at = (list, d, b) => list.filter((e) => e.day === d && e.start === b[0] && e.end === b[1]);
  const online = (e) => (e.held === "online" ? h("span", { class: "wk-online", text: t("onlineTag") })
    : e.lab ? h("span", { class: "wk-online", text: t("regLabWord") }) : null);
  const cell = (d, b) => {
    const shown = at(view === "now" ? o.now : o.new, d, b);
    const gone = view === "diff" ? at(o.now, d, b).filter((e) => !newIds.has(regEntryId(e))) : [];
    if (!shown.length && !gone.length) return h("td", { class: "none", text: "·" });
    if (!shown.length) return h("td", { class: "wk-gone", dir: "auto" }, h("s", { text: regName(gone[0].code, gone[0].name) }), h("span", { class: "wk-note", text: t("regLeaves") }));
    const e = shown[0];
    const changed = view === "now" ? !newIds.has(regEntryId(e)) : !nowIds.has(regEntryId(e));
    if (!changed) return h("td", { dir: "auto" }, regName(e.code, e.name), online(e));
    const was = gone[0];
    const note = view === "now" ? t("regLeaves") : !was ? t("regNew")
      : t("regWas", { x: was.code === e.code ? t("regSection", { s: was.section }) : regName(was.code, was.name) });
    return h("td", { class: view === "now" ? "wk-gone" : "wk-new", dir: "auto" }, regName(e.code, e.name), online(e), h("span", { class: "wk-note", dir: "auto", text: note }));
  };
  return h("div", { class: "week-wrap" }, h("table", { class: "week-table compare" },
    h("thead", {}, h("tr", {}, h("th", {}), cols.map((d) => h("th", { text: days[d] || d })))),
    h("tbody", {}, blocks.map((b) => h("tr", {}, h("th", { class: "time", dir: "ltr", text: `${regMin(b[0])}–${regMin(b[1])}` }), cols.map((d) => cell(d, b)))))));
}

function regStats(o) {
  const a = o.stats.now, b = o.stats.new;
  const pair = (x, y, f) => (x === y ? f(y) : `${f(x)} → ${f(y)}`);
  return h("div", { class: "reg-stats" }, [
    [t("regStatHours"), pair(a.hours, b.hours, String)], [t("regStatDays"), pair(a.days, b.days, String)],
    [t("regStatStart"), pair(a.first, b.first, regMin)], [t("regStatEnd"), pair(a.last, b.last, regMin)]]
    .map(([k, v]) => h("div", { class: "reg-stat" }, h("span", { text: k }), h("strong", { dir: "ltr", text: v }))));
}

function regLegend() {
  return h("div", { class: "reg-legend" }, [["", "regLegSame"], ["wk-new", "regLegNew"], ["wk-gone", "regLegGone"]]
    .map(([c, k]) => h("span", {}, h("i", { class: "swatch " + c, "aria-hidden": "true" }), t(k))));
}

function regPartNow(o) {
  /* An option that waits for a seat while part of it is made at once (the server worked out the helper's first round). */
  return !!o.waits && Array.isArray(o.at_once) && o.at_once.length > 0;
}

function regWaitKey(o, base) {
  /* What to say about an option that waits: part now (marked), nothing before the seat (the first round changes
     nothing), or, when that could not be worked out, only that part of it waits: never a promise it may not keep. */
  return regPartNow(o) ? base + "Part" : Array.isArray(o.at_once) ? base : base + "Maybe";
}

function regChangeList(o) {
  const part = regPartNow(o);
  return h("ol", { class: "reg-changes" }, o.changes.map((c, i) => h("li", {}, h("strong", { dir: "auto", text: regName(c.code, c.name) }),
    part ? h("span", { class: "reg-seat " + (o.at_once.includes(i) ? "open" : "full"), text: t(o.at_once.includes(i) ? "regAtOnce" : "regAtSeat") }) : null,
    c.kind === "swap" ? h("span", { class: "muted small", dir: "auto" }, h("s", { text: regWhen(c.from) }), " → ", regWhen(c.to))
      : h("span", { class: "muted small", dir: "auto", text: t(c.kind === "add" ? "regJoins" : "regLeavesWeek") + " · " + regWhen(c.kind === "add" ? c.to : c.from) }))));
}

function regLabel(o) {
  const ch = o.choice;
  return ch ? (ch.drop ? t("regDropLabel", { x: regName(ch.code, ch.name) }) : `${regName(ch.code, ch.name)} · ${t("regSection", { s: ch.section })}`) : o.label;
}

function regOptionCard(o, i) {
  /* One schedule: its totals now and new, the week (now / new / changes), each change in words, the rules it keeps or
     breaks, and the one button. A week identical to yours says so and has nothing to press. */
  if (!o.now || !o.new || !o.stats || !o.changes) return regOptionCardOld(o, i);         // a look saved by an older version
  const view = o.same ? "new" : (reg.view[i] || "diff"), n = o.changes.length;
  return card({ class: "card padded reg-option" + (o.custom ? " custom" : "") },
    h("div", { class: "reg-head" }, h("strong", { class: "grow", dir: "auto", text: o.custom ? (n > 1 ? t("regYourWeek") : t("regYourChoice", { x: regLabel(o) })) : t("regOption", { n: i + 1 }) }),
      h("span", { class: "reg-seat" + (o.same ? "" : " open"), text: o.same ? t("regSame") : n === 1 ? t("regOneChange") : t("regNChanges", { n }) }),
      infoButton("regChanges")),
    o.waits ? h("p", { class: "reg-waits", text: t(regPartNow(o) ? "regWaitsPart" : Array.isArray(o.at_once) ? "regWaitsNote" : "regWaitsMaybe") }) : null,
    regStats(o),
    o.same ? null : segmented(t("regWhichWeek"), [["now", t("regViewNow")], ["new", t("regViewNew")], ["diff", t("regViewDiff")]], view,
      (v) => { reg.view[i] = v; render(); }),
    regCompareGrid(o, view),
    o.same ? null : regLegend(),
    o.same ? h("p", { class: "muted", text: t("regNoChange") }) : regChangeList(o),
    o.gives_up.length ? h("ul", { class: "reg-rules broken" }, o.gives_up.map((x) => h("li", { dir: "auto", text: t("regBreaks", { x: regRuleWords(x) }) })))
      : h("p", { class: "reg-ok small", text: t("regRulesHold") }),
    o.short ? h("p", { class: "reg-waits", text: t("regShort", { n: o.short }) }) : null,
    o.same || o.short ? h("button", { type: "button", class: "btn", disabled: true, text: o.short ? t("regAddFirst") : t("regNothingToDo") })
      : h("button", { type: "button", class: "btn primary", disabled: regBusy() || null,
        onClick: () => openSheet({ kind: "regconfirm", option: o, index: i }), text: o.waits ? t("regWatchSwap") : t("regUse") }));
}

function regOptionCardOld(o, i) {
  const sure = reg.sure === i;
  const changes = o.drops.length || o.adds.length;
  return card({ class: "card padded reg-option" + (o.custom ? " custom" : "") },
    h("div", { class: "reg-head" }, h("strong", { dir: "auto", text: o.custom ? t("regYourChoice", { x: o.label }) : t("regOption", { n: i + 1 }) }), infoButton("regChanges")),
    o.waits ? h("p", { class: "reg-waits", text: t("regWaitsNote") }) : null,
    h("span", { class: "muted small", dir: "auto", text: o.summary }), regGrid(o.grid),
    h("ul", { class: "reg-rules" }, changes
      ? [...o.drops.map((x) => h("li", { dir: "auto", text: t("regDrop", { x }) })), ...o.adds.map((x) => h("li", { dir: "auto", text: t("regAdd", { x }) }))]
      : [h("li", { text: t("regNoChange") })]),
    o.gives_up.length ? h("p", { class: "muted small", dir: "auto", text: t("regGives", { x: o.gives_up.map(regRuleWords).join("; ") }) }) : null,
    changes ? h("button", { type: "button", class: "btn danger-btn" + (sure ? " sure" : ""), disabled: regBusy() || null,
      onClick: async () => {
        if (!sure) { reg.sure = i; render(); return; }
        reg.sure = -1;
        const a = await regAct({ action: "use", option: i }, "use"); regTake(a); if (a) notify(t("regOn")); render();
      }, text: sure ? t("regSure") : o.waits ? t("regWatchSwap") : t("regUse") }) : null);
}

function regWatchCard(d) {
  /* What the minute-by-minute watch last saw on the portal's registration page, with its picture: nothing to press. */
  const w = d.watch;
  if (!w || !w.seen) return null;
  const ago = t("regCheckedAt", { x: fmtSpan(w.seen - Date.now() / 1000) });
  return card({ class: "card padded reg-watch" },
    h("div", { class: "line" }, h("div", { class: "grow" }, h("strong", { text: w.open ? t("regWatchOpen") : t("regClosed") }),
      h("span", { class: "muted small", text: ago })),
      h("span", { class: "tile " + (w.open ? "olive" : "amber") }, icon(w.open ? "check" : "clock", 16))),
    // in a sheet of the app, never a link out: a phone's home-screen app does not share its sign-in with the browser
    w.picture ? h("button", { type: "button", class: "btn soft reg-picture",
      onClick: () => openSheet({ kind: "feedpic", path: "/api/registration.png?v=" + Math.floor(w.seen), title: t("regWatchShow") }) },
      icon("image", 16), t("regWatchShow")) : null);
}

function regAutoLook(d) {
  /* Registration open and the courses not read lately: read them once, by itself, as the page opens (never a button). */
  const w = d.watch || {};
  const old = !d.look || !d.look.at || Date.now() / 1000 - d.look.at > 180;
  if (!w.open || !d.login || d.looking || d.busy || reg.busy || !old || (reg.autoAt && Date.now() - reg.autoAt < 120000)) return;
  reg.autoAt = Date.now();
  setTimeout(async () => { regTake(await regAct({ action: "look", deep: true }, "look")); renderSoft(); }, 300);
}

function regShut(d) {
  const look = d.look;
  if (d.watch && d.watch.open === false) return true;           // the minute-by-minute watch saw it closed
  return !!look && !d.looking && (look.state === "closed" || look.state === "unavailable" || look.state === "error");
}

function regCoursesTab(d) {
  const look = d.look, kids = [];
  if (regReady(d)) {
    kids.push(regDraftBar(d), regBrowse(d, look));
  } else if (!regShut(d) && (d.looking || reg.busy === "look" || (d.watch && d.watch.open))) {
    kids.push(card({ class: "card padded" }, h("div", { class: "line" }, h("span", { class: "spinner small", "aria-hidden": "true" }), h("strong", { text: t("regReading") }))));
  } else if (regShut(d) && look && look.state === "error") {
    kids.push(card({ class: "card padded" }, h("strong", { text: t("regNoAnswer") }), look.text ? h("p", { class: "muted", text: look.text }) : null));
  }
  if (!look || regShut(d)) {                              // nothing read yet, or registration is shut: what your study plan lets you take
    kids.push(h("section", { class: "stack" }, h("h2", { class: "group-title", text: t("regYouMayTake") }),
      card({ class: "card list" }, (d.courses || []).length ? d.courses.map((c) => row({}, rowText(inLang(c.name, c.name_ar || c.name), hours(c.hours))))
        : h("p", { class: "empty", text: t("regNoCourses") }))));
  }
  return h("div", { class: "reg-body" }, kids);
}

function regScheduleTab(d) {
  const g = regDraft(d), look = d.look, kids = [];
  if (regReady(d)) {
    kids.push(regWeekEditor(d));
    (look.options || []).forEach((o, i) => kids.push(regOptionCard(o, i)));
    if (!(look.options || []).length && look.state !== "unconfirmed") kids.push(card({ class: "card padded" }, h("strong", { text: t("regNothing") }),
      (look.help || []).length ? h("p", { class: "muted", text: t("regTry") }) : null,
      (look.help || []).map((x) => h("div", { class: "reg-option" }, h("span", { dir: "auto", text: x.text }), regGrid(x.grid))),
      (look.missing || []).map((m) => h("p", { class: "muted small", dir: "auto", text: `${m.want}: ${m.reason}` }))));
  }
  if (regShut(d) && d.armed) {                       // already on: nothing to start again, only the way to stop it
    // shut by the watch: it starts when registration opens; a look that failed while it is open: it is simply on
    kids.push(card({ class: "card padded reg-armed" }, h("p", { text: t(d.watch && d.watch.open === false ? "regArmedShut" : "regOn") }),
      h("button", { type: "button", class: "btn danger-btn", disabled: !!reg.busy || null, text: t("regTurnOff"),
        onClick: async () => { regTake(await regAct({ action: "stop" }, "stop")); render(); } })));
  } else if (regShut(d)) {
    kids.push(look && look.state === "error" ? card({ class: "card padded" }, h("strong", { text: t("regNoAnswer") }),
        look.text ? h("p", { class: "muted", text: look.text }) : null) : null,
      card({ class: "card padded" }, regLine(t("regWatch"), "regWatch"),
        segmented(t("regWatch"), [[8, t("regH8")], [24, t("regD1")], [72, t("regD3")], [168, t("regD7")]], reg.watch, (v) => { reg.watch = v; render(); })),
      h("button", { type: "button", class: "btn primary", disabled: !!reg.busy || !d.login || !(g.pick_for_me || g.wants.length) || null,
        onClick: async () => {
          const end = new Date(Date.now() + reg.watch * 3600 * 1000), pad = (n) => String(n).padStart(2, "0");
          g.until = `${end.getFullYear()}-${pad(end.getMonth() + 1)}-${pad(end.getDate())}T${pad(end.getHours())}:${pad(end.getMinutes())}:00`;
          const a = await regAct({ action: "start", goal: g }, "start"); regTake(a); if (a) { reg.draft = null; notify(t("regOn")); } render();
        }, text: reg.busy === "start" ? "…" : t("regStart") }));
  }
  if (!look) kids.push(emptyCard(t("regNoLookYet")));
  kids.push(regHistoryCard(d.history));
  return h("div", { class: "reg-body" }, kids);
}

const REG_DID = { started: "regDidStarted", closed: "regDidClosed", unavailable: "regDidUnavailable", same: "regDidSame",
  registered: "regDidRegistered", asks: "regDidAsks", done: "regDidDone", "stopped by you": "regDidStopped",
  "deadline reached": "regEnded", "confirm failed": "regFailed", "stopped after errors": "regErrors" };

function regHistoryCard(lines) {
  /* What the helper did, newest first: when, what, and the schedule it registered. Nothing when it never ran. */
  if (!(lines || []).length) return null;
  const bad = ["confirm failed", "stopped after errors"];
  return card({ class: "card padded reg-history" }, h("strong", { text: t("regDidTitle") }),
    h("ul", { class: "reg-did" }, lines.map((x) => h("li", { class: bad.includes(x.kind) ? "st-bad" : x.kind === "registered" ? "st-good" : "" },
      h("span", { class: "reg-read", text: fmtSpan(x.at - Date.now() / 1000) }),
      h("span", { text: REG_DID[x.kind] ? t(REG_DID[x.kind]) : x.kind }),
      x.note && x.kind !== "started" ? h("span", { class: "muted small", dir: "auto", text: x.note }) : null))));
}

function regStatusCard(d) {
  const label = { waiting: t("regWaiting"), working: t("regWorking"), asks: t("regAsks"), done: t("regDone"), off: t("regOff"),
    failed: t("regFailed"), errors: t("regErrors"), ended: t("regEnded") }[d.status];
  const tone = d.status === "failed" ? " st-bad" : d.status === "errors" ? " st-warn" : "";
  return card({ class: "card status-card reg-status" + tone }, h("span", { class: "status-dot" + (d.armed ? " pulse" : "") + tone, "aria-hidden": "true" }),
    h("div", { class: "grow" }, h("strong", { dir: "auto", text: label })),
    h("button", { type: "button", class: "info-btn", "aria-label": t("regInfo"),
      onClick: (e) => { e.stopPropagation(); openSheet({ kind: "info", title: label, text: t("regSt_" + d.status) }); }, text: "i" }));
}

function regStateCard(d) {
  /* What the last look found that needs saying before anything else: changes on the portal nobody confirmed (left alone,
     nothing offered on top), the portal not answering, or nothing held yet this term. */
  const look = d.look;
  if (!look || (d.looking && !regReady(d))) return null;
  if (look.state === "unconfirmed") {
    const rows = (look.rows || []).filter((r) => r.confirmed === false);
    return card({ class: "card padded reg-state st-warn" }, h("strong", { text: rows.length === 1 ? t("regUnconfOne") : t("regUnconfTitle", { n: rows.length }) }),
      h("p", { class: "muted small", text: t("regUnconfText") }),
      h("ul", { class: "reg-rules" }, rows.map((r) => h("li", { dir: "auto", text: `${regName(r.code, r.name)} · ${t("regSection", { s: r.section })}` }))));
  }
  if (look.state === "unavailable") return card({ class: "card padded reg-state st-warn" }, h("strong", { text: t("regDownTitle") }),
    h("p", { class: "muted small", text: t("regDownText") }));
  if ((look.state === "would" || look.state === "same") && !(look.rows || []).length && reg.tab !== "schedule") {
    return card({ class: "card padded reg-state st-info" }, h("strong", { text: t("regNoneHeldTitle") }), h("p", { class: "muted small", text: t("regNoneHeldText") }),
      h("button", { type: "button", class: "btn primary", onClick: () => { reg.tab = "schedule"; render(); }, text: t("regSeeWeeks") }));
  }
  return null;
}

function regAskCard(d) {
  const w = (d.run && d.run.waiting) || null;
  if (d.status !== "asks" || !w) return null;
  return card({ class: "card padded reg-option" }, h("strong", { text: t("regAsks") }),
    h("span", { class: "muted small", dir: "auto", text: w.summary }), regGrid(w.grid),
    h("p", { class: "muted small", dir: "auto", text: t("regGives", { x: String(w.why || "").split("; ").map(regRuleWords).join("; ") }) }),
    h("div", { class: "reg-nav" },
      h("button", { type: "button", class: "btn primary", disabled: !!reg.busy || null, text: t("regYes"),
        onClick: async () => { regTake(await regAct({ action: "approve" }, "approve")); render(); } }),
      h("button", { type: "button", class: "btn", disabled: !!reg.busy || null, text: t("regNo"),
        onClick: async () => { regTake(await regAct({ action: "stop" }, "stop")); render(); } })));
}

function viewRegister(d) {
  regNames = d.names_en || {};
  regAlso = d.also_named || {};
  reg.looking = !!d.looking;
  regWatch();
  const head = pageHead(t("register"), t("registerSub"));
  if (!d.goal && !reg.began) {
    return h("div", { class: "page narrow" }, head, h("div", { class: "reg-body" },
      card({ class: "card padded" }, h("div", { class: "reg-head" }, h("strong", { text: t("regIntro") }), infoButton("regIntro"))),
      h("button", { type: "button", class: "btn primary reg-begin", text: t("regBegin"), onClick: () => { reg.began = true; reg.tab = "choices"; render(); } })));
  }
  const tab = reg.tab || (d.goal ? "courses" : "choices");
  const content = tab === "choices" ? regChoicesPage(d) : tab === "schedule" ? regScheduleTab(d) : regCoursesTab(d);
  regAutoLook(d);
  return h("div", { class: "page narrow" }, head, h("div", { class: "reg-body" },
    h("div", { class: "reg-tabs" }, segmented(t("register"), [["courses", t("regTabCourses")], ["schedule", t("regTabSchedule")], ["choices", t("regTabChoices")]], tab,
      (v) => { reg.tab = v; reg.sure = -1; render(); })),
    d.status === "off" ? null : regStatusCard(d), regAskCard(d), regWatchCard(d), tab === "choices" ? null : regStateCard(d),
    d.looking && regReady(d) && tab !== "choices" ? h("div", { class: "reg-updating", role: "status" },
      h("span", { class: "spinner small", "aria-hidden": "true" }), h("span", { text: t("regUpdating") })) : null,
    content));
}

function viewError() {
  return h("section", { class: "pair" },
    h("h1", { text: "UniNotifier" }),
    h("p", { class: "muted", text: t("offline") }),
    h("button", { type: "button", class: "btn primary", onClick: refresh, text: t("retry") }));
}

function viewLoading() {
  return h("div", { class: "loading", "aria-live": "polite" }, h("span", { class: "spinner" }));
}
