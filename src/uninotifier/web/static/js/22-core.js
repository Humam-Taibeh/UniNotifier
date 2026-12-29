// This device's preferences, safe element building, formatting.
"use strict";

// ------------------------------------------------------------------ preferences (this device only)

/* What this device keeps (preferences, the last screens seen, when Updates were last read), in IndexedDB. Never in
   localStorage: on the iPhone a read of it stops the whole page until the phone answers, and at the Home Screen
   app's start it answered after exactly 60 seconds, every time. IndexedDB answers later instead, never stopping
   the page, and the app never waits on it more than STORE_WAIT: storage that is slow or blocked only means it
   opens as on a first visit. */
const STORE_WAIT = 500;          // ms: the most an opening waits for what this device keeps

const store = (() => {
  const opened = new Promise((resolve) => {
    try {
      const request = indexedDB.open("uninotifier", 1);
      request.onupgradeneeded = () => request.result.createObjectStore("kv");
      request.onsuccess = () => resolve(request.result);
      request.onerror = request.onblocked = () => resolve(null);
    } catch (e) { resolve(null); }                   // no IndexedDB (a private window): nothing kept, as before
  });
  const run = (mode, act) => opened.then((db) => new Promise((resolve) => {
    if (!db) { resolve(undefined); return; }
    try {
      const request = act(db.transaction("kv", mode).objectStore("kv"));
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => resolve(undefined);
    } catch (e) { resolve(undefined); }
  }));
  return {
    read: (key) => run("readonly", (kv) => kv.get(key)),
    get: (key, wait) => Promise.race([run("readonly", (kv) => kv.get(key)),
      new Promise((resolve) => setTimeout(() => resolve(undefined), wait))]),
    set: (key, value) => { run("readwrite", (kv) => kv.put(value, key)); },
    del: (key) => { run("readwrite", (kv) => kv.delete(key)); },
  };
})();

function loadPrefs(saved) {
  saved = saved && typeof saved === "object" ? saved : {};
  const lang = saved.lang || ((navigator.language || "").startsWith("ar") ? "ar" : "en");
  const theme = saved.theme === "midnight" ? "dark" : saved.theme;            // the first version's name for it
  return { lang: lang === "ar" ? "ar" : "en", theme: ["dark", "light", "auto"].includes(theme) ? theme : "auto",
           motion: saved.motion === "reduce" ? "reduce" : "full" };
}
let prefs = loadPrefs({});          // the device's own are read at the start (boot), without stopping the page
let prefsChanged = false;

function savePrefs() {
  prefsChanged = true;
  store.set("prefs", Object.assign({}, prefs));
  applyPrefs();
  render();
}

function applyPrefs() {
  const root = document.documentElement;
  root.lang = prefs.lang;
  root.dir = prefs.lang === "ar" ? "rtl" : "ltr";
  const dark = prefs.theme === "dark" || (prefs.theme === "auto" && matchMedia("(prefers-color-scheme: dark)").matches);
  root.dataset.theme = dark ? "dark" : "light";
  root.dataset.motion = prefs.motion;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", dark ? "#10140D" : "#F3F5EE");
}

let voice = "";                                     // "_f" while a friend's plan is drawn: "they", never "you"

function t(key, vars) {
  if (voice && STRINGS.en[key + voice]) key += voice;
  let text = (STRINGS[prefs.lang] || STRINGS.en)[key] || STRINGS.en[key] || key;
  for (const [name, value] of Object.entries(vars || {})) text = text.split("{" + name + "}").join(String(value));     // every place it appears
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

let skipStagger = false;                           // a screen change animates as a whole: its cards do not also rise one by one
let animating = false;                              // only a screen's first showing animates in

/* The browser's own screen change (View Transitions) only where its engine copes with it. On Safari, and so on every
   iPhone browser (they all use its engine), leaving a long screen through one crashed the page: it reloaded at once,
   so a tap seemed lost and the app would not answer. There the app moves the screen itself (swapScreen). */
const SMOOTH_SWAP = !!document.startViewTransition &&
  !(/AppleWebKit/.test(navigator.userAgent) && !/Chrome\/|Chromium\//.test(navigator.userAgent));

function swapScreen(show, ease) {
  /* A screen change made by the app: the new screen is drawn at once, then (with motion on) it fades in as a whole
     from the side it comes from, the same look as the browser's change. */
  if (!ease) { show(); return; }
  skipStagger = true;
  try { show(); } finally { skipStagger = false; }
  const main = document.getElementById("main");
  if (!main.animate) return;
  const x = parseFloat(document.documentElement.style.getPropertyValue("--vt-x")) || 0;
  main.animate([{ opacity: 0, transform: `translate(${x}px, 8px)` }, { opacity: 1, transform: "none" }],
    { duration: 280, easing: "cubic-bezier(.16, 1, .3, 1)" });
}

/* A computer's motion. The sidebar is never part of it: the old screen leaves quickly, and the new one settles into
   place in two beats, the title and then everything under it together. Never one card after another: that reads as a
   page loading. */
const DESK_EASE = "cubic-bezier(.16, 1, .3, 1)";

function easeIn(parts) {
  parts.forEach((el) => {
    if (!el.animate) return;
    const head = el.matches(".page-head");
    // a bar fixed to the window must not travel with what holds it
    const rise = el.matches(".reg-save") || el.querySelector(".reg-save") ? 0 : head ? 10 : 18;
    el.animate([{ opacity: 0, transform: rise ? `translateY(${rise}px)` : "none" }, { opacity: 1, transform: "none" }],
      { duration: head ? 340 : 420, delay: head ? 0 : 55, easing: DESK_EASE, fill: "backwards" });
  });
}

function fadeThrough(show) {
  const main = document.getElementById("main");
  if (!main.animate) { navSeq++; navPending = false; show(); return; }
  const from = getComputedStyle(main).opacity;         // a change on top of a change goes on from where that one is
  main.getAnimations().forEach((a) => a.cancel());
  const id = ++navSeq;
  navPending = true;                                    // nothing else draws until the old screen has left
  const out = main.animate([{ opacity: from }, { opacity: 0 }], { duration: 90, easing: "cubic-bezier(.4, 0, 1, 1)", fill: "forwards" });
  const swap = () => {
    if (id !== navSeq || !navPending) return;
    navPending = false; skipStagger = true;
    try { show(); } finally { skipStagger = false; out.cancel(); }
    const page = main.querySelector(":scope > .page");
    easeIn([...(page || main).children]);
  };
  out.onfinish = swap;
  setTimeout(swap, 250);                                // a browser that never finishes it still shows the screen
}

function turn(change, control) {
  /* The same screen turned to another view (a day, a filter, a tab): on a computer what follows the control eases in. */
  change();
  render();
  if (!phoneBar() && !lessMotion()) easeIn([...document.querySelectorAll(`#main ${control} ~ *`)]);
}

function enter(el, index) {
  if (!animating || !el) return el;            // nothing to show (a card with nothing to say) is drawn as nothing
  el.classList.add("enter");
  el.style.setProperty("--i", String(Math.min(index, 6)));
  return el;
}

const drawnHooks = [];

function whenDrawn(fn) {
  /* Run once the screen is in place and before it is painted (a measure that changes the layout then never shows as
     a jump); for a part drawn elsewhere (a sheet), at the next frame at the latest. */
  drawnHooks.push(fn);
  if (drawnHooks.length === 1) requestAnimationFrame(runDrawn);
}

function runDrawn() {
  for (const fn of drawnHooks.splice(0)) { try { fn(); } catch (e) { /* a measure never breaks the screen */ } }
}

function card(props, ...kids) {
  return h("section", Object.assign({ class: "card" }, props), ...kids);
}

function sectionTitle(text, extra) {
  return h("div", { class: "section-head" }, h("h2", { text }), extra || null);
}

function link(href, text, cls) {
  return h("a", { href, class: cls || "small-link", text });
}

function row(props, ...kids) {
  const href = props && props.href;
  const external = href && /^https:/.test(href);
  return h(href ? "a" : "div", Object.assign({}, props, { class: "row" + (props && props.class ? " " + props.class : ""),
    target: external ? "_blank" : null, rel: external ? "noopener noreferrer" : null }), ...kids);
}

function rowText(title, sub, subClass) {
  return h("span", { class: "body" }, h("span", { class: "title", dir: "auto", text: title }),
    sub ? h("span", { class: "sub" + (subClass ? " " + subClass : ""), dir: "auto", text: sub }) : null);
}

function chevron() {
  return h("span", { class: "chev" }, icon("chevron", 16));
}

function switchButton(on, label, busy, onClick) {
  return h("button", { type: "button", class: "switch", role: "switch", "aria-checked": String(!!on), "aria-label": label,
    "aria-busy": busy ? "true" : null, disabled: busy || null, onClick }, h("span", {}));
}

function segmented(label, options, current, pick) {
  return h("div", { class: "seg", role: "radiogroup", "aria-label": label },
    options.map(([value, text]) => h("button", { type: "button", role: "radio", "aria-checked": String(value === current),
      onClick: () => pick(value) }, text)));
}

function emptyCard(text) {
  return card({ class: "card empty" }, h("p", { text }));
}

// ------------------------------------------------------------------ formatting

function locale() {
  return prefs.lang === "ar" ? "ar-JO-u-nu-latn" : "en-GB";
}

function fmtTime(ts) {
  return new Intl.DateTimeFormat(locale(), { hour: "numeric", minute: "2-digit", hour12: true }).format(new Date(ts * 1000));
}

function fmtDay(ts) {
  return new Intl.DateTimeFormat(locale(), { weekday: "long", day: "numeric", month: "long" }).format(new Date(ts * 1000));
}

function fmtWeekday(ts) {
  return new Intl.DateTimeFormat(locale(), { weekday: "long" }).format(new Date(ts * 1000));
}

function fmtWhen(ts) {
  return new Intl.DateTimeFormat(locale(),
    { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true }).format(new Date(ts * 1000));
}

function countOf(n, unit) {
  /* "3 days", "1 hour"; in Arabic as it is said: يوم، يومين، 3 أيام، 11 يوم (ساعة، ساعتين، 3 ساعات، 11 ساعة). */
  if (prefs.lang !== "ar") return `${n} ${unit}${n === 1 ? "" : "s"}`;
  const [one, two, few] = { day: ["يوم", "يومين", "أيام"], hour: ["ساعة", "ساعتين", "ساعات"],
    lecture: ["محاضرة", "محاضرتين", "محاضرات"], section: ["شعبة", "شعبتين", "شعب"], course: ["مادة", "مادتين", "مواد"],
    week: ["أسبوع", "أسبوعين", "أسابيع"] }[unit];
  return n === 1 ? one : n === 2 ? two : n <= 10 ? `${n} ${few}` : `${n} ${one}`;
}

function frac(got, of) {
  /* "22 / 30" read left to right on the Arabic app too (an isolate: the sentence around it keeps its side) */
  return `\u2066${got} / ${of}\u2069`;
}

function fmtSpan(seconds) {
  /* How long ago or until: minutes under an hour, hours under a day, then days and hours ("1 day 16 hours ago",
     never "40 hours ago"). */
  const rtf = new Intl.RelativeTimeFormat(prefs.lang, { numeric: "auto" });
  const abs = Math.abs(seconds);
  if (Math.round(abs / 60) < 60) return rtf.format(Math.round(seconds / 60), "minute");
  const whole = Math.round(abs / 3600);
  if (whole < 24) return rtf.format(Math.sign(seconds) * whole, "hour");
  const days = Math.floor(whole / 24), hrs = whole % 24, ar = prefs.lang === "ar";
  const span = !hrs ? countOf(days, "day") : ar ? `${countOf(days, "day")} و${countOf(hrs, "hour")}` : `${countOf(days, "day")} ${countOf(hrs, "hour")}`;
  return seconds < 0 ? (ar ? `قبل ${span}` : `${span} ago`) : (ar ? `بعد ${span}` : `in ${span}`);
}

function remaining(seconds) {
  /* Time left, exact: "2 d 5 h" from a day on, "5 h 20 min" under a day, "12 min" under an hour. */
  const total = Math.max(Math.floor(seconds / 60), 0);                 // whole minutes; never negative
  const d = Math.floor(total / 1440), h = Math.floor((total % 1440) / 60), m = total % 60;
  const ar = prefs.lang === "ar";
  if (d > 0) return ar ? `${d} يوم${h ? ` و${h} س` : ""}` : `${d} d${h ? ` ${h} h` : ""}`;
  if (h > 0) return ar ? `${h} س${m ? ` و${m} د` : ""}` : `${h} h${m ? ` ${m} min` : ""}`;
  return ar ? `${Math.max(m, 1)} د` : `${Math.max(m, 1)} min`;
}

function fmtLeft(seconds) {
  return t("left", { x: remaining(seconds) });
}

function dayName(index) {
  return new Intl.DateTimeFormat(locale(), { weekday: "long" }).format(new Date(2026, 10, 29 + index));   // 29 Nov 2026 is a Sunday
}

function dayShort(index) {
  return new Intl.DateTimeFormat(locale(), { weekday: "short" }).format(new Date(2026, 10, 29 + index));
}

function clock(hhmm) {
  const [hh, mm] = String(hhmm).split(":").map(Number);
  return fmtTime(new Date(2026, 0, 1, hh, mm).getTime() / 1000);
}

function isoDay(stamp) {
  const [y, m, d] = String(stamp).split("-").map(Number);
  return new Date(y, m - 1, d).getTime() / 1000;
}

// A name in the language of the app: English on the English app, Arabic on the Arabic one. Only when the other is
// all there is (a course Moodle has never shown, with no English name yet) does it stand in.
function inLang(en, ar) {
  return prefs.lang === "ar" ? (ar || en || "") : (en || ar || "");
}

function oneLang(items, en, ar) {
  /* Names of one list in one language, never mixed: English on the English app when every one of them has an English
     name; otherwise the Arabic of each (what the portal calls them). */
  const english = prefs.lang !== "ar" && items.length > 0 && items.every((x) => en(x));
  return (x) => (english ? en(x) : (ar(x) || en(x) || ""));
}

function courseName(item) {
  return inLang(item.course, item.course_ar);
}

function hours(n) {
  /* "3 hrs"; in Arabic as it is said (ساعة، ساعتين، 3 ساعات، 18 ساعة) for a whole number. */
  if (prefs.lang === "ar" && Number.isInteger(Number(n))) return countOf(Number(n), "hour");
  return Number(n) === 1 ? t("hr") : t("hrs", { h: n });
}

function safeUrl(url) {
  try { return new URL(url).protocol === "https:" ? url : null; } catch (e) { return null; }
}

function fmtNumber(value, digits) {
  return value === null || value === undefined ? "—" : Number(value).toFixed(digits === undefined ? 1 : digits);
}

/* The same average on the 4-point scale, a small line under the 100-point figure: value / 100 * 4. */
function ofFour(value) {
  if (value === null || value === undefined) return null;
  return h("small", { class: "four num", dir: "ltr", text: "≈ " + (Number(value) / 25).toFixed(2) + " / 4" });   // reads left to right in Arabic too
}

function num(value) {
  if (value === null || value === undefined) return "—";
  const n = Number(value);
  return Number.isInteger(n) ? String(n) : n.toFixed(1).replace(/\.0$/, "");
}

function modeText(mode, place) {
  if (/online/i.test(mode || "")) return t("online");
  if (/activity/i.test(mode || "")) return t("activity");
  return place ? String(place).replace(/^Room\s+/, t("roomWord") + " ") : t("onCampus");     // "Room 9147" is "قاعة 9147" in Arabic
}

function modeClass(mode) {
  return /online/i.test(mode || "") ? "online" : /activity/i.test(mode || "") ? "activity" : "campus";
}

function joinNames(list) {
  return list.join(prefs.lang === "ar" ? "، " : ", ");
}

// iOS Safari shows :active (a pressed row darkening) only on a page that listens to touches: an empty, passive one
document.addEventListener("touchstart", () => {}, { passive: true });
