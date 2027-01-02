// The app's state, loading data from the PC, and the actions.
"use strict";

// ------------------------------------------------------------------ data

let dataVersion = 0;                  // grows whenever a value the screens read is replaced by another object (see render)
const NOT_DRAWN = new Set(["sheet", "guestTimer"]);   // the open sheet is drawn apart (renderSheet); a timer is not drawn
const app = new Proxy({ tab: "today", arg: "", data: null, failed: {}, filter: "all", paired: null, error: false, loadedAt: 0,
              notice: "", busy: {}, changedAt: {}, seen: {}, prefetched: false, inbox: null, degree: null, settings: null,
              tasks: null, week: null, courses: null, grades: null, record: null, planHours: null,
              weekDay: null, attendPick: null, sheet: null, need: null, guest: null,
              guestTarget: null, guestTimer: null, guestTab: "overview", guestPlanHours: null,
              seenAt: 0, seenMarked: false, readIds: new Set() }, {   // seenAt: everything up to it is read (Mark all read);
  set(target, key, value) {                                          // readIds: updates read one by one since
    const before = target[key];
    if (before !== value && !NOT_DRAWN.has(key) && ((before && typeof before === "object") || (value && typeof value === "object"))) dataVersion++;
    target[key] = value;
    return true;
  } });

const CLOCK_KEYS = ["now", "generated"];             // stamped on every answer: not news

function adopt(key, value) {
  /* A new answer of the PC. When it says the same as the one shown (its clock aside), the object shown stays, with the
     new clock: nothing is drawn again for nothing, and the buttons on the screen keep the object they act on. */
  const old = app[key];
  const bare = (o) => { const copy = Object.assign({}, o); CLOCK_KEYS.forEach((k) => delete copy[k]); return JSON.stringify(copy); };
  try {
    if (old && value && typeof old === "object" && typeof value === "object" && !Array.isArray(value) && bare(old) === bare(value)) {
      CLOCK_KEYS.forEach((k) => { if (k in value) old[k] = value[k]; });
      return;
    }
  } catch (e) { /* not comparable: taken as new */ }
  app[key] = value;
}
let booted = false;                   // nothing is drawn before what this device keeps is read (STORE_WAIT at most)

function deviceKind(agent) {
  const ua = String(agent || "");
  return /iPhone|Android.*Mobile/.test(ua) ? "phone" : /iPad|Android/.test(ua) ? "tablet" : "computer";
}

function deviceName(agent) {
  /* What the browser says it is. An iPhone never tells its model; the Home Screen app is told apart from Safari
     (it does not name Safari). A name you give a device (Settings) is shown instead. */
  const ua = String(agent || "");
  const apple = /iPhone|iPad/.test(ua);
  const system = /iPhone/.test(ua) ? "iPhone" : /iPad/.test(ua) ? "iPad" : /Android/.test(ua) ? "Android"
    : /Windows/.test(ua) ? "Windows" : /Mac OS X/.test(ua) ? "Mac" : /Linux/.test(ua) ? "Linux" : "";
  const browser = /Edg(e|A|iOS)?\//.test(ua) ? "Edge" : /CriOS|Chrome\//.test(ua) ? "Chrome" : /Firefox|FxiOS/.test(ua) ? "Firefox"
    : /Safari\//.test(ua) ? "Safari" : apple ? t("homeScreenApp") : "";
  return [system, browser].filter(Boolean).join(" · ") || ua.slice(0, 40) || "?";
}

const API_TIMEOUT = 15000;           // ms: a request that hangs (a phone waking, a network changing) never holds the app

const POST_TIMEOUT = 90000;          // ms: an action may wait on Moodle or GitHub (with retries); still never forever

async function post(path, payload) {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), POST_TIMEOUT);
  try {
    const response = await fetch(path, { method: "POST", credentials: "same-origin", signal: stop.signal,
      headers: { "Content-Type": "application/json", Accept: "application/json", "X-Language": prefs.lang },
      body: JSON.stringify(payload || {}) });
    if (response.status === 401) { app.paired = false; dropSaved(); render(); return { ok: false, status: 401, body: {} }; }
    let body = {};
    try { body = await response.json(); } catch (e) { body = {}; }
    return { ok: response.ok, status: response.status, body };
  } finally {
    clearTimeout(timer);
  }
}

async function api(path, options) {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), API_TIMEOUT);
  try {
    const response = await fetch(path, Object.assign({ credentials: "same-origin", headers: { Accept: "application/json", "X-Language": prefs.lang },
      signal: stop.signal }, options || {}));
    if (response.status === 401) { app.paired = false; dropSaved(); return null; }
    if (!response.ok) throw new Error("HTTP " + response.status);
    app.paired = true;
    return await response.json();
  } finally {
    clearTimeout(timer);
  }
}

/* The last screens seen, kept on this device: the app opens and moves between screens at once with them, and the
   fresh data replaces them a moment later. A friend's record is never kept (it is forgotten after 15 minutes), and
   everything kept is wiped when this device is signed out or unpaired. */
const SAVED_KEY = "uninotifier-screens-v1";
const SAVED_DAYS = 3;
const NOT_SAVED = ["guest", "register"];

function saveScreens() {
  try {
    const keep = { data: app.data };
    for (const key of Object.keys(EXTRA)) if (!NOT_SAVED.includes(key) && app[key]) keep[key] = app[key];
    store.set(SAVED_KEY, JSON.stringify({ at: Date.now(), keep }));
  } catch (e) { /* the app simply loads as before */ }
}

function loadSaved(text) {
  /* The screens kept, as read at the start: they fill only what fresh data has not filled already. */
  try {
    const saved = JSON.parse(typeof text === "string" ? text : "null");
    if (!saved || !saved.keep || Date.now() - saved.at > SAVED_DAYS * 86400000) return;
    for (const [key, value] of Object.entries(saved.keep)) if (value && !NOT_SAVED.includes(key) && !app[key]) app[key] = value;
  } catch (e) { dropSaved(); }
}

function dropSaved() {
  store.del(SAVED_KEY);
  for (const name of ["photo", "timetable"]) { store.del("pic:" + name); delete pictures[name]; }   // your pictures leave with you
  store.del(LEGACY_DONE);                            // the old copy, if still there, goes the next time the app is left
  if (legacyWiped === true) legacyWiped = false;
}

/* What the app kept in localStorage before (the screens, preferences, when Updates were read) is wiped once, and
   only when the app is left (hidden): touching localStorage can stop the iPhone's page, and a page nobody looks at
   loses nothing by it. Done once per device (LEGACY_DONE), again after signing out or being unpaired. */
const LEGACY_DONE = "legacy-wiped";
let legacyWiped = null;              // read at the start; true once done

function wipeLegacy() {
  if (legacyWiped !== false || !document.hidden) return;
  legacyWiped = true;
  try { for (const key of [SAVED_KEY, "prefs", "seenUpdates"]) localStorage.removeItem(key); } catch (e) { /* none */ }
  store.set(LEGACY_DONE, true);
}

async function loadTab(tab) {
  /* One kind of data (a key of EXTRA), stored under the key that asked for it. Never throws. */
  const asked = Date.now();
  if (!EXTRA[tab]) return;
  try {
    const extra = await api(EXTRA[tab]);
    if (!extra || (app.changedAt[tab] || 0) > asked) return;          // a change landed meanwhile: this answer is older
    adopt(tab, extra);
    if (extra.this_device) app.thisDevice = extra.this_device;       // Settings: which listed device is this one
    app.failed[tab] = false;
  } catch (e) {
    app.failed[tab] = true;
  }
}

function needsOf(route) {
  const r = ROUTES[route] || ROUTES.today;
  return r.needs.concat(r.optional || []);
}

function paint() {
  if (typing()) app.stale = true;                   // never under someone's fingers: shown when they leave the field
  else render();
}

const opening = { screen: 0, fresh: 0, stored: 0, sent: false };   // this opening's times, ms since it began

function reportOpening(fresh) {
  /* Once per opening, the PC is told how long its parts took (numbers only; the PC logs them): what makes the app
     slow to open on the phone is then read in the log, not guessed. */
  if (opening.sent || !app.paired || !booted) return;      // told once the first screen is drawn (boot calls again)
  opening.sent = true;
  const nav = (performance.getEntriesByType && performance.getEntriesByType("navigation")[0]) || {};
  const ended = (path) => {
    const entry = performance.getEntriesByName && performance.getEntriesByName(location.origin + path)[0];
    return Math.round((entry && entry.responseEnd) || 0);
  };
  const scripts = Array.from(document.scripts).filter((el) => el.src).map((el) => new URL(el.src).pathname);
  post("/api/timing", { page: Math.round(nav.responseEnd || 0), script: Math.max(0, ...scripts.map(ended)), css: ended("/app.css"),
    font: ended("/fonts/ReadexPro.ttf"), ready: Math.round(nav.domInteractive || 0), boot: Math.round(BOOT),
    origin: Math.round(performance.timeOrigin || 0),
    stored: Math.round(opening.stored), screen: Math.round(opening.screen), fresh: fresh < 0 ? -1 : Math.round(fresh),
    worker: Boolean(navigator.serviceWorker && navigator.serviceWorker.controller),
    fetched: (nav.transferSize || 0) > 0 }).catch(() => null);
}

function prefetchTabs() {
  /* The screens' data is fetched once, soon after the first, so moving between them is at once and smooth: no
     screen drawn half (Me without your plan, Courses without the marks) and then again when the rest arrives, and no
     wait on a first visit. The four places first, then the screens behind Me. */
  if (app.prefetched || !app.paired) return;
  app.prefetched = true;
  const fetchMissing = (keys) => keys.forEach((key) => { if (!app[key] && !document.hidden) loadTab(key); });
  setTimeout(() => fetchMissing(["week", "courses", "inbox", "tasks", "degree", "grades"]), 1200);
  setTimeout(() => fetchMissing(["settings", "record", "register"]), 3500);
}

let retryTimer = null;
function retrySoon() {
  /* The PC could not be reached (a phone waking up, a network changing): ask again in a few seconds, once at a time,
     and paint what is known meanwhile so the bar and the last data stay. */
  if (retryTimer || document.hidden) return;
  retryTimer = setTimeout(() => { retryTimer = null; refresh(); }, 4000);
}

async function refresh() {
  /* Each answer is shown as soon as it arrives, never all of them waited for: the screen asked for first, the rest
     after it. Every request has its time limit (api), so the app never waits on one that hangs. */
  const route = app.tab;                              // the screen asked for, even if another is open when it answers
  const today = api("/api/today").then((data) => {
    if (data) { adopt("data", data); app.error = false; clearTimeout(retryTimer); retryTimer = null; app.loadedAt = Date.now(); prefetchTabs(); offerCode(data.code, app.wantCode); offerSignin(data.signin, app.wantSignin); app.wantCode = app.wantSignin = false; }
    if (data && !opening.fresh) opening.fresh = performance.now();
    // kept at once, not after every other answer: an app closed a moment later still opens at once next time
    if (data && booted && app.paired) saveScreens();
  }).catch(() => { app.error = true; if (!opening.fresh) opening.fresh = -1; retrySoon(); });
  const screen = Promise.all(needsOf(route).map(loadTab));
  today.then(paint).then(() => { if (opening.fresh) reportOpening(opening.fresh); });   // after it is on the screen
  screen.then(paint);
  await Promise.all([today, screen]);
  await loadTab("inbox");
  paint();
  if (app.paired && app.data) saveScreens();
  if (!app.prefetched && app.paired) {
    prefetch();
    // this device's notifications, told to the PC again under this device's name (so signing it out stops them)
    if (!app.push) readPush().then(() => { if (!typing()) render(); }).catch(() => { app.push = null; });   // Settings looks again
  }
}

async function prefetch() {
  /* Every other screen's data, quietly, once: moving between screens then shows them at once. */
  app.prefetched = true;
  await Promise.all(Object.keys(EXTRA).filter((key) => !needsOf(app.tab).includes(key) && key !== "inbox").map(loadTab));
  if (!typing() && !app.sheet) render();
  saveScreens();
}

function typing() {
  const el = document.activeElement;
  return !!el && /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) && document.getElementById("main").contains(el);
}

let noticeTimer = null;
function notify(text) {
  app.notice = text;
  showToast();                                      // only the toast: a full render would close the phone's keyboard
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { app.notice = ""; showToast(); }, 5000);
}

function showToast() {
  /* The note at the bottom: the same note stays as it is (a screen drawn again never makes it rise twice); a note that
     goes fades out. */
  const shown = [...document.querySelectorAll(".toast:not(.leaving)")];
  if (app.notice && shown.length === 1 && shown[0].textContent === app.notice) return;
  shown.forEach((old) => {
    old.classList.add("leaving");
    old.addEventListener("animationend", () => old.remove(), { once: true });
    setTimeout(() => old.remove(), 400);                               // motion reduced: no animation ends
  });
  if (app.notice) document.body.append(h("div", { class: "toast", role: "status", "aria-live": "polite", text: app.notice }));
}

function isUnread(e) {
  return e.at > app.seenAt && !app.readIds.has(e.id);
}

function unreadCount() {
  const items = (app.inbox && app.inbox.items) || [];
  return items.filter(isUnread).length;
}

function markRead() {
  /* Mark all read: everything up to now. Opening Updates never does this by itself. */
  const items = (app.inbox && app.inbox.items) || [];
  const newest = items.reduce((top, e) => Math.max(top, e.at || 0), 0);
  app.seenAt = Math.max(app.seenAt, newest, Date.now() / 1000);
  app.seenMarked = true;
  app.readIds = new Set();
  store.set("seenUpdates", app.seenAt);
  store.set("readUpdates", []);
}

function markOneRead(e) {
  /* One update read: a tap on it. Kept on this device (only the ids still in the feed). */
  if (!isUnread(e)) return;
  app.readIds.add(e.id);
  const live = new Set(((app.inbox && app.inbox.items) || []).map((x) => x.id));
  app.readIds = new Set([...app.readIds].filter((id) => live.has(id)));
  store.set("readUpdates", [...app.readIds]);
  render();
}

// ------------------------------------------------------------------ actions

async function flip(name, on) {
  if (app.busy[name]) return;                            // one change at a time per switch
  app.busy[name] = { on };                               // the switch moves at once; it moves back if the PC says no
  render();
  try {
    const answer = await post("/api/settings", { name, on });
    if (answer.ok) { app.settings = answer.body; notify(answer.body.note || t("saved")); }
    else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  } finally {
    app.busy[name] = false;
    if (name === "FINALS_WATCH") await loadTab("grades");       // the Grades screen shows the new state
    render();
  }
}

async function readRecord() {
  /* Transcript & balance → Read from the portal. The portal may ask for a verification code: its sheet comes. */
  if (app.busy.recordRead) return;
  app.busy.recordRead = true;
  render();
  try {
    const answer = await post("/api/record");
    if (answer.ok) { notify(t("recordReadStarted")); watchCode(40); watchRecord(Date.now()); }
    else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  } finally {
    app.busy.recordRead = false;
    await loadTab("record");
    render();
  }
}

function watchRecord(started) {
  /* While the portal is read: the record looked at again every few seconds (five minutes at most); then what depends
     on the transcript (Grades, the degree plan) is read again too. */
  setTimeout(async () => {
    await loadTab("record");
    const read = (app.record && app.record.reading) || {};
    if (read.since && Date.now() - started < 5 * 60000) { render(); watchRecord(started); return; }
    if (read.done && !read.error) notify(t("recordReadDone"));
    await Promise.all(["grades", "degree"].map(loadTab));
    render();
  }, 4000);
}

async function reminderAction(payload, done) {
  try {
    const answer = await post("/api/reminders", payload);
    if (answer.ok) {
      app.changedAt.tasks = Date.now();
      if (answer.body.tasks) app.tasks = answer.body;
      refresh();                                                 // Today and Me count them too
      notify(done);
      return true;
    }
    if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  }
  return false;
}

async function changeAbsence(course, delta) {
  const key = "abs:" + course;
  if (app.busy[key]) return;
  app.busy[key] = true;
  render();
  try {
    const answer = await post("/api/absences", { course, delta });
    if (answer.ok) {
      app.changedAt.week = Date.now();
      if (answer.body.days) app.week = answer.body;
      await loadTab("courses");
      notify(t("saved"));
    } else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
    refresh();                                      // it may have been saved: show what the PC has, never guess
  } finally {
    app.busy[key] = false;
    render();
  }
}

async function chooseLectures(what) {
  /* "I have finished my lectures" and back: Today and Week show what the PC kept. */
  if (app.busy.lectures) return;
  app.busy.lectures = true;
  render();
  try {
    const answer = await post("/api/lectures", { do: what });
    if (answer.ok) {
      if (what !== "later") notify(t(what === "stop" ? "lectStopped" : "lectResumed"));
    } else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  } finally {
    app.changedAt.week = Date.now() - 1;
    await Promise.all([loadTab("week"), refresh()]);
    app.busy.lectures = false;
    render();
  }
}

async function recordDay(day, absent) {
  if (app.busy.attend) return;
  app.busy.attend = true;
  render();
  try {
    const answer = await post("/api/attend-day", { day, absent });
    if (answer.ok) {
      app.changedAt.week = Date.now();
      if (answer.body.days) app.week = answer.body;
      app.attendPick = null;
      await Promise.all([loadTab("courses"), refresh()]);
      notify(t("attendSaved"));
    } else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
    refresh();
  } finally {
    app.busy.attend = false;
    render();
  }
}

async function signOut() {
  try {
    await fetch("/api/sign-out", { method: "POST", credentials: "same-origin" });
  } finally {
    dropSaved();                                      // nothing of yours stays on a device you signed out
    app.paired = false; app.data = null; render();
  }
}
