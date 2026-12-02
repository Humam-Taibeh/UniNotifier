// UniNotifier web app. No framework, no build step: every element is made with createElement and every text goes
// in with textContent, so nothing read from Moodle can ever run as code (the server's CSP forbids inline script too).
"use strict";

const STRINGS = {
  en: {
    today: "Today", inbox: "Inbox", grades: "Grades", degree: "Degree", settings: "Settings",
    morning: "Good morning", afternoon: "Good afternoon", evening: "Good evening",
    nextUp: "Next up", liveNow: "On now", inMin: "in {n} min", inHours: "in {h} h {m} min",
    online: "Online", inPerson: "In person", noLectures: "No more lectures this week.",
    dueSoon: "Due soon", allTasks: "All tasks", noTasks: "Nothing due. Enjoy it.",
    left: "{x} left", overdue: "Overdue, still accepted", opens: "Opens {x}",
    gpa: "Cumulative GPA", thisTerm: "This term so far", projected: "With this term",
    outOf: "of 100", notYet: "Not known yet",
    soonTitle: "Coming in the next update", soonInbox: "Your Moodle messages, files and notifications will live here.",
    soonDegree: "Your degree plan and remaining courses will live here.",
    language: "Language", theme: "Theme", midnight: "Midnight", light: "Light", auto: "Auto",
    motion: "Reduce motion", motionSub: "Fewer animations",
    appearance: "Appearance & language", device: "This device", signOut: "Sign out of this device",
    signOutSub: "You will need a new pairing link to come back.",
    pairTitle: "Pair this device", pairLead: "UniNotifier only opens on devices you paired yourself.",
    pairStep1: "On your PC, run: .venv\\Scripts\\python -m uninotifier.web pair",
    pairStep2: "Open the link it prints on this device within 10 minutes, then press Pair.",
    pairStep3: "That's it — add the app to your Home Screen for notifications.",
    offline: "Can't reach your PC right now. Showing nothing rather than old data.", retry: "Try again",
    updated: "Updated {x}",
  },
  ar: {
    today: "اليوم", inbox: "الإشعارات", grades: "العلامات", degree: "خطتي", settings: "الإعدادات",
    morning: "صباح الخير", afternoon: "مساء الخير", evening: "مساء الخير",
    nextUp: "المحاضرة الجاية", liveNow: "هسا", inMin: "بعد {n} دقيقة", inHours: "بعد {h} س و{m} د",
    online: "أونلاين", inPerson: "وجاهي", noLectures: "ما في محاضرات زيادة هالأسبوع.",
    dueSoon: "قريب التسليم", allTasks: "كل المهام", noTasks: "ما في إشي مطلوب. استمتع.",
    left: "باقي {x}", overdue: "متأخر، بس لسا بينقبل", opens: "بيفتح {x}",
    gpa: "المعدل التراكمي", thisTerm: "هالفصل لحد هسا", projected: "مع هالفصل",
    outOf: "من 100", notYet: "لسا مش معروف",
    soonTitle: "جاي بالتحديث الجاي", soonInbox: "رسائل الدكاترة وملفات وإشعارات Moodle رح تكون هون.",
    soonDegree: "خطتك الدراسية والمواد الضايلة رح تكون هون.",
    language: "اللغة", theme: "الشكل", midnight: "غامق", light: "فاتح", auto: "تلقائي",
    motion: "تقليل الحركة", motionSub: "أنيميشن أقل",
    appearance: "الشكل واللغة", device: "هالجهاز", signOut: "سجّل خروج من هالجهاز",
    signOutSub: "رح تحتاج رابط ربط جديد عشان ترجع.",
    pairTitle: "اربط هالجهاز", pairLead: "UniNotifier بيفتح بس على الأجهزة يلي إنت ربطتها بنفسك.",
    pairStep1: "على كمبيوترك شغّل: .venv\\Scripts\\python -m uninotifier.web pair",
    pairStep2: "افتح الرابط يلي بيطلع على هالجهاز خلال 10 دقايق، واكبس اربط.",
    pairStep3: "خلص! ضيف التطبيق للشاشة الرئيسية عشان الإشعارات.",
    offline: "مش قادر أوصل لكمبيوترك هسا. ما رح أعرض بيانات قديمة.", retry: "جرّب كمان مرة",
    updated: "تحدّث {x}",
  },
};

const ICONS = {
  today: ["M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"],
  inbox: ["M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9", "M13.73 21a2 2 0 0 1-3.46 0"],
  grades: ["M3 3v18h18", "M7 15l4-4 3 3 5-6"],
  degree: ["M22 10L12 5 2 10l10 5 10-5z", "M6 12v5c3 2 9 2 12 0v-5"],
  settings: ["M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", "M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"],
  file: ["M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z", "M14 2v6h6"],
  clock: ["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M12 7v5l3 2"],
  book: ["M4 19.5A2.5 2.5 0 0 1 6.5 17H20", "M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"],
  bell: ["M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"],
};

const TABS = ["today", "inbox", "grades", "degree", "settings"];
const REFRESH_MS = 60 * 1000;

// ------------------------------------------------------------------ preferences (this device only)

function loadPrefs() {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem("prefs") || "{}") || {}; } catch (e) { saved = {}; }
  const lang = saved.lang || ((navigator.language || "").startsWith("ar") ? "ar" : "en");
  return { lang: lang === "ar" ? "ar" : "en", theme: ["midnight", "light", "auto"].includes(saved.theme) ? saved.theme : "midnight",
           motion: saved.motion === "reduce" ? "reduce" : "full" };
}
let prefs = loadPrefs();

function savePrefs() {
  try { localStorage.setItem("prefs", JSON.stringify(prefs)); } catch (e) { /* private mode: kept for this visit */ }
  applyPrefs();
  render();
}

function applyPrefs() {
  const root = document.documentElement;
  root.lang = prefs.lang;
  root.dir = prefs.lang === "ar" ? "rtl" : "ltr";
  const dark = prefs.theme === "midnight" || (prefs.theme === "auto" && matchMedia("(prefers-color-scheme: dark)").matches);
  root.dataset.theme = dark ? "midnight" : "light";
  root.dataset.motion = prefs.motion;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", dark ? "#07090D" : "#F5F7FA");
}

function t(key, vars) {
  let text = (STRINGS[prefs.lang] || STRINGS.en)[key] || STRINGS.en[key] || key;
  for (const [name, value] of Object.entries(vars || {})) text = text.replace("{" + name + "}", String(value));
  return text;
}

// ------------------------------------------------------------------ building elements safely

function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [name, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (name === "class") el.className = value;
    else if (name === "text") el.textContent = value;
    else if (name === "style") el.style.cssText = value;
    else if (name.startsWith("on")) el.addEventListener(name.slice(2).toLowerCase(), value);
    else el.setAttribute(name, value === true ? "" : String(value));
  }
  for (const kid of kids.flat()) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

function icon(name, size) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  for (const [k, v] of Object.entries({ width: size || 22, height: size || 22, viewBox: "0 0 24 24", fill: "none",
    stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) {
    svg.setAttribute(k, v);
  }
  for (const d of ICONS[name] || []) {
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}

function enter(el, index) {
  el.classList.add("enter");
  el.style.setProperty("--i", String(index));
  return el;
}

// ------------------------------------------------------------------ formatting

function fmtTime(ts) {
  return new Intl.DateTimeFormat(prefs.lang === "ar" ? "ar-JO" : "en-GB", { hour: "numeric", minute: "2-digit", hour12: true })
    .format(new Date(ts * 1000));
}

function fmtDay(ts) {
  return new Intl.DateTimeFormat(prefs.lang === "ar" ? "ar-JO" : "en-GB", { weekday: "long", day: "numeric", month: "long" })
    .format(new Date(ts * 1000));
}

function fmtSpan(seconds) {
  const rtf = new Intl.RelativeTimeFormat(prefs.lang, { numeric: "auto" });
  const abs = Math.abs(seconds);
  if (abs < 3600) return rtf.format(Math.round(seconds / 60), "minute");
  if (abs < 48 * 3600) return rtf.format(Math.round(seconds / 3600), "hour");
  return rtf.format(Math.round(seconds / 86400), "day");
}

function fmtLeft(seconds) {
  const hours = Math.floor(seconds / 3600);
  if (hours < 48) return t("left", { x: prefs.lang === "ar" ? `${hours} س` : `${hours} h` });
  return t("left", { x: prefs.lang === "ar" ? `${Math.floor(hours / 24)} يوم` : `${Math.floor(hours / 24)} days` });
}

function courseName(item) {
  return prefs.lang === "ar" && item.course_ar ? item.course_ar : item.course;
}

function safeUrl(url) {
  try { return new URL(url).protocol === "https:" ? url : null; } catch (e) { return null; }
}

function greeting(now) {
  const hour = new Date(now * 1000).getHours();
  return t(hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening");
}

function fmtNumber(value, digits) {
  return value === null || value === undefined ? "—" : Number(value).toFixed(digits === undefined ? 1 : digits);
}

// ------------------------------------------------------------------ data

const app = { tab: "today", data: null, paired: null, error: false, loadedAt: 0 };

async function api(path, options) {
  const response = await fetch(path, Object.assign({ credentials: "same-origin", headers: { Accept: "application/json" } }, options || {}));
  if (response.status === 401) { app.paired = false; return null; }
  if (!response.ok) throw new Error("HTTP " + response.status);
  app.paired = true;
  return response.json();
}

async function refresh() {
  try {
    const data = await api("/api/today");
    if (data) { app.data = data; app.error = false; app.loadedAt = Date.now(); }
  } catch (e) {
    app.error = true;
  }
  render();
}

// ------------------------------------------------------------------ views

function viewToday(d) {
  let i = 0;
  const parts = [];
  parts.push(enter(h("header", { class: "header" },
    h("div", {}, h("div", { class: "over", text: fmtDay(d.now) }), h("h1", { class: "display", text: greeting(d.now) })),
    h("a", { class: "icon-btn", href: "#settings", "aria-label": t("settings") }, icon("settings", 20))), i++));

  const next = d.next;
  if (next) {
    const when = next.live ? t("liveNow") : next.in_minutes < 60 ? t("inMin", { n: next.in_minutes })
      : next.in_minutes < 24 * 60 ? t("inHours", { h: Math.floor(next.in_minutes / 60), m: next.in_minutes % 60 })
      : fmtDay(next.starts);
    const mode = /online/i.test(next.mode) ? t("online") : next.place || t("inPerson");
    parts.push(enter(h("section", { class: "hero", "aria-label": t("nextUp") },
      h("div", { class: "glow", "aria-hidden": "true" }),
      h("span", { class: "pill" + (next.live || next.in_minutes < 60 ? " pulse" : "") }, h("span", { class: "dot" }), `${t("nextUp")} · ${when}`),
      h("div", {}, h("h2", { class: "display", dir: "auto", text: courseName(next) }),
        h("div", { class: "muted num", text: `${fmtTime(next.starts)} – ${fmtTime(next.ends)} · ${mode}` }))), i++));
  } else {
    parts.push(enter(h("section", { class: "hero" }, h("h2", { class: "display", text: t("noLectures") })), i++));
  }

  const rows = d.tasks.map((task) => {
    const seconds = task.due ? task.due - d.now : null;
    const urgent = task.late || (seconds !== null && seconds < 24 * 3600);
    const end = task.late ? t("overdue") : seconds !== null ? fmtLeft(seconds)
      : task.opens ? t("opens", { x: fmtSpan(task.opens - d.now) }) : "";
    const link = safeUrl(task.url);
    const tag = link ? "a" : "div";
    return h(tag, { class: "row", href: link, target: link ? "_blank" : null, rel: link ? "noopener noreferrer" : null },
      h("div", { class: "tile" + (urgent ? " urgent" : task.kind === "quiz" ? "" : " calm") }, icon(task.kind === "quiz" ? "clock" : "file", 20)),
      h("div", { class: "body" }, h("span", { class: "title", dir: "auto", text: task.name }),
        h("span", { class: "sub", dir: "auto", text: task.course })),
      h("span", { class: "end" + (urgent ? " urgent" : ""), text: end }));
  });
  parts.push(enter(h("section", { class: "section" },
    h("div", { class: "section-head" }, h("h3", { text: t("dueSoon") }),
      d.task_count > d.tasks.length ? h("span", { class: "small", text: `+${d.task_count - d.tasks.length}` }) : null),
    h("div", { class: "card list" }, rows.length ? rows : h("div", { class: "empty", text: t("noTasks") }))), i++));

  parts.push(enter(gpaCard(d.gpa), i++));
  return h("div", { class: "grid" }, parts.map((p, n) => (n < 2 ? (p.classList.add("wide"), p) : p)));
}

function gpaCard(g) {
  const value = g.cumulative;
  const radius = 54, length = 2 * Math.PI * radius;
  const ring = h("div", { class: "ring" });
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("width", "120"); svg.setAttribute("height", "120"); svg.setAttribute("viewBox", "0 0 128 128");
  svg.setAttribute("role", "img"); svg.setAttribute("aria-label", `${t("gpa")} ${fmtNumber(value)}`);
  for (const cls of ["track", "value"]) {
    const c = document.createElementNS(ns, "circle");
    c.setAttribute("class", cls); c.setAttribute("cx", "64"); c.setAttribute("cy", "64"); c.setAttribute("r", String(radius));
    if (cls === "value") {
      c.setAttribute("stroke-dasharray", String(length));
      c.setAttribute("stroke-dashoffset", String(length));
      requestAnimationFrame(() => requestAnimationFrame(() =>
        c.setAttribute("stroke-dashoffset", String(length * (1 - Math.min(Math.max((value || 0) / 100, 0), 1))))));
    }
    svg.append(c);
  }
  ring.append(svg, h("div", { class: "label" }, h("b", { class: "num display", text: fmtNumber(value) }), h("span", { class: "small", text: t("outOf") })));
  return h("section", { class: "card gpa", "aria-label": t("gpa") }, ring,
    h("div", { style: "display:flex;flex-direction:column;gap:12px" },
      h("div", { class: "stat" }, h("span", { class: "small", text: t("gpa") }), h("b", { class: "num", text: value === null ? t("notYet") : fmtNumber(value, 2) })),
      h("div", { class: "stat" }, h("span", { class: "small", text: t("thisTerm") }), h("b", { class: "num", text: fmtNumber(g.semester) })),
      h("div", { class: "stat" }, h("span", { class: "small", text: t("projected") }), h("b", { class: "num", style: "color:var(--accent)", text: fmtNumber(g.projected, 2) }))));
}

function viewGrades(d) {
  return h("div", { class: "grid" },
    enter(h("header", { class: "header wide" }, h("h1", { class: "display", text: t("grades") })), 0),
    enter(gpaCard(d.gpa), 1));
}

function viewSoon(title, text) {
  return h("div", { class: "grid" },
    enter(h("header", { class: "header wide" }, h("h1", { class: "display", text: title })), 0),
    enter(h("section", { class: "card soon wide" }, h("span", { class: "pill", text: t("soonTitle") }), h("p", { class: "muted", text })), 1));
}

function segmented(label, options, current, pick) {
  return h("div", { class: "seg", role: "radiogroup", "aria-label": label },
    options.map(([value, text]) => h("button", { type: "button", role: "radio", "aria-checked": String(value === current),
      onClick: () => pick(value) }, text)));
}

function viewSettings() {
  return h("div", { class: "grid" },
    enter(h("header", { class: "header wide" }, h("h1", { class: "display", text: t("settings") })), 0),
    enter(h("section", { class: "section" }, h("h2", { class: "group-title", text: t("appearance") }),
      h("div", { class: "card" },
        h("div", { class: "setting" }, h("span", { class: "name", text: t("language") }),
          segmented(t("language"), [["en", "English"], ["ar", "العربية"]], prefs.lang, (v) => { prefs.lang = v; savePrefs(); })),
        h("div", { class: "setting" }, h("span", { class: "name", text: t("theme") }),
          segmented(t("theme"), [["midnight", t("midnight")], ["light", t("light")], ["auto", t("auto")]], prefs.theme,
            (v) => { prefs.theme = v; savePrefs(); })),
        h("div", { class: "setting inline" },
          h("div", { class: "stat" }, h("span", { class: "name", text: t("motion") }), h("span", { class: "small", text: t("motionSub") })),
          h("button", { type: "button", class: "switch", role: "switch", "aria-checked": String(prefs.motion === "reduce"), "aria-label": t("motion"),
            onClick: () => { prefs.motion = prefs.motion === "reduce" ? "full" : "reduce"; savePrefs(); } }, h("span", {}))))), 1),
    enter(h("section", { class: "section" }, h("h2", { class: "group-title", text: t("device") }),
      h("div", { class: "card" }, h("div", { class: "setting" },
        h("button", { type: "button", class: "btn", style: "color:var(--danger)", onClick: signOut, text: t("signOut") }),
        h("span", { class: "small", text: t("signOutSub") })))), 2));
}

function viewPair() {
  return h("section", { class: "pair" },
    enter(h("h1", { class: "display", text: t("pairTitle") }), 0),
    enter(h("p", { class: "muted", text: t("pairLead") }), 1),
    enter(h("ol", {}, h("li", { dir: "auto", text: t("pairStep1") }), h("li", { text: t("pairStep2") }), h("li", { text: t("pairStep3") })), 2),
    enter(segmented(t("language"), [["en", "English"], ["ar", "العربية"]], prefs.lang, (v) => { prefs.lang = v; savePrefs(); }), 3));
}

function viewError() {
  return h("section", { class: "pair" },
    h("p", { class: "muted", text: t("offline") }),
    h("button", { type: "button", class: "btn primary", style: "flex:0", onClick: refresh, text: t("retry") }));
}

async function signOut() {
  try {
    await fetch("/api/sign-out", { method: "POST", credentials: "same-origin" });
  } finally {
    app.paired = false; app.data = null; render();
  }
}

// ------------------------------------------------------------------ the frame

function renderNav() {
  const nav = document.getElementById("nav");
  nav.hidden = !app.paired;
  nav.replaceChildren(
    h("div", { class: "brand" }, h("img", { src: "/icon.svg", alt: "", width: 32, height: 32 }), "UniNotifier"),
    ...TABS.filter((tab) => tab !== "settings").map((tab) => h("a", { href: "#" + tab, "aria-current": tab === app.tab ? "page" : null },
      icon(tab), h("span", { text: t(tab) }))),
    h("div", { class: "grow" }),
    h("a", { href: "#settings", "aria-current": app.tab === "settings" ? "page" : null }, icon("settings"), h("span", { text: t("settings") })));
}

function render() {
  const main = document.getElementById("main");
  renderNav();
  let view;
  if (app.paired === false) view = viewPair();
  else if (app.error && !app.data) view = viewError();
  else if (!app.data) return;
  else if (app.tab === "settings") view = viewSettings();
  else if (app.tab === "grades") view = viewGrades(app.data);
  else if (app.tab === "inbox") view = viewSoon(t("inbox"), t("soonInbox"));
  else if (app.tab === "degree") view = viewSoon(t("degree"), t("soonDegree"));
  else view = viewToday(app.data);
  main.replaceChildren(view);
}

function route() {
  const tab = location.hash.replace("#", "");
  app.tab = TABS.includes(tab) ? tab : "today";
  render();
  document.getElementById("main").focus({ preventScroll: true });
  window.scrollTo(0, 0);
}

applyPrefs();
window.addEventListener("hashchange", route);
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (prefs.theme === "auto") applyPrefs(); });
document.addEventListener("visibilitychange", () => { if (!document.hidden && Date.now() - app.loadedAt > REFRESH_MS / 2) refresh(); });
setInterval(() => { if (!document.hidden) refresh(); }, REFRESH_MS);
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
app.tab = TABS.includes(location.hash.replace("#", "")) ? location.hash.replace("#", "") : "today";
refresh();
