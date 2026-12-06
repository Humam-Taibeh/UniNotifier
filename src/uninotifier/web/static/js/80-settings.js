// Phone notifications and Settings.
"use strict";

// ------------------------------------------------------------------ phone notifications (web/push.py)

function pushSupported() {
  return "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
}

function needsHomeScreen() {
  return /iPhone|iPad/.test(navigator.userAgent) && !navigator.standalone;      // iOS: only an app on the Home Screen
}

function keyBytes(text) {
  const raw = atob(text.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (text.length % 4)) % 4));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}

async function readPush() {
  if (!pushSupported()) { app.push = { state: "unsupported" }; return; }
  if (needsHomeScreen()) { app.push = { state: "homescreen" }; return; }
  if (Notification.permission === "denied") { app.push = { state: "denied" }; return; }
  const registration = await navigator.serviceWorker.ready;
  const sub = await registration.pushManager.getSubscription();
  if (sub) {                                          // the PC must know it too (it may have forgotten it): tell it again
    const json = sub.toJSON();
    const answer = await post("/api/push/subscribe", { endpoint: json.endpoint, keys: json.keys });
    // only a subscription the PC refuses (400) is dropped; a passing failure or a sign-out leaves it as it is
    if (answer.status === 400) { await sub.unsubscribe(); app.push = { state: "off" }; return; }
  }
  app.push = { state: sub ? "on" : "off" };
}

async function enablePush() {
  app.busy.push = true; render();
  try {
    if (await Notification.requestPermission() !== "granted") { notify(t("pushDenied")); return; }
    const registration = await navigator.serviceWorker.ready;
    const sub = await registration.pushManager.subscribe({ userVisibleOnly: true,
      applicationServerKey: keyBytes(app.settings.push.public_key) });
    const json = sub.toJSON();
    const answer = await post("/api/push/subscribe", { endpoint: json.endpoint, keys: json.keys });
    if (!answer.ok) await sub.unsubscribe();       // never "on" here while the PC does not know this device
    notify(answer.ok ? t("pushOnNow") : answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("actionFailed"));
  } finally {
    app.busy.push = false;
    await readPush();
    render();
  }
}

async function disablePush() {
  app.busy.push = true; render();
  try {
    const registration = await navigator.serviceWorker.ready;
    const sub = await registration.pushManager.getSubscription();
    if (sub) {
      await post("/api/push/unsubscribe", { endpoint: sub.endpoint });
      await sub.unsubscribe();
    }
    notify(t("pushOffNow"));
  } catch (e) {
    notify(t("actionFailed"));
  } finally {
    app.busy.push = false;
    await readPush();
    render();
  }
}

async function testPush() {
  try {
    const answer = await post("/api/push/test");
    notify(answer.ok && answer.body.sent ? t("pushTestSent") : t("pushTestNone"));
  } catch (e) {
    notify(t("offline"));
  }
}

function pushRows(s) {
  /* This device's notifications, then quiet hours (for every device: shown whatever this one says). */
  return [...deviceRows(s), ...(s && s.push ? quietRows(s.push.quiet) : []), ...chatRows(s)];
}

function chatRows(s) {
  /* Pause Slack's notifications (web/push.py chat_paused): the bot's own alerts come to this app only; it still
     answers in Slack, and an error alert still reaches Slack. Offered once a device gets notifications. */
  if (!s || !s.push || !s.push.devices) return [];
  const on = !!s.push.chat_paused, busy = !!app.busy.chat;
  const flip = async () => {
    if (app.busy.chat) return;
    app.busy.chat = true; render();
    try {
      const answer = await post("/api/push/chat", { on: !on });
      if (answer.ok) { app.settings = answer.body; app.changedAt.settings = Date.now(); notify(!on ? t("chatPausedNow") : t("chatBackNow")); }
      else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
    } catch (e) {
      notify(t("offline"));
    } finally {
      app.busy.chat = false; render();
    }
  };
  return [h("div", { class: "row" }, rowText(t("chatPause"), on ? t("chatPausedSub") : t("chatPauseSub")),
    switchButton(on, t("chatPause"), busy, flip))];
}

function deviceRows(s) {
  const p = app.push || { state: "loading" };
  const busy = !!app.busy.push;
  if (p.state === "unsupported") return [h("div", { class: "row" }, rowText(t("pushThisDevice"), t("pushUnsupported")))];
  if (p.state === "homescreen") return [h("div", { class: "warn", text: t("pushHomeScreen") })];
  if (p.state === "denied") return [h("div", { class: "warn", text: t("pushBlocked") })];
  if (p.state === "loading" || !s) return [h("div", { class: "row" }, rowText(t("pushThisDevice"), "…"))];
  if (!s.push) return [h("div", { class: "warn", text: t("pushKeyBroken") })];
  return [h("div", { class: "row" }, rowText(t("pushThisDevice"), p.state === "on" ? t("pushOnSub") : t("pushOffSub")),
      switchButton(p.state === "on", t("pushThisDevice"), busy, () => (p.state === "on" ? disablePush() : enablePush()))),
    p.state === "on" ? h("div", { class: "row" }, h("button", { type: "button", class: "text-btn", onClick: testPush }, icon("bell", 16), t("pushTest"))) : null];
}

function quietRows(q) {
  /* Quiet hours (web/push.py): the phone stays silent in them; a reminder still comes; the rest waits. */
  if (!q) return [];
  const busy = !!app.busy.quiet;
  const save = async (on, from, to) => {
    if (app.busy.quiet) return;
    app.busy.quiet = true;
    try {
      const answer = await post("/api/push/quiet", { on, from, to });
      if (answer.ok) { app.settings = answer.body; app.changedAt.settings = Date.now(); notify(t("saved")); }
      else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
    } catch (e) {
      notify(t("offline"));
    } finally {
      app.busy.quiet = false;
      render();
    }
  };
  const time = (value, label, pick) => {
    const el = h("input", { type: "time", class: "field time-field", value, "aria-label": label, disabled: busy || null });
    el.addEventListener("change", () => { if (el.value) pick(el.value); });
    return el;
  };
  return [h("div", { class: "row" }, rowText(t("quietHours"), q.on ? t("quietOnSub", { a: clock(q.from), b: clock(q.to) }) : t("quietOffSub")),
      switchButton(q.on, t("quietHours"), busy, () => save(!q.on, q.from, q.to))),
    q.on ? h("div", { class: "row quiet-times" },
      h("label", { class: "label" }, t("quietFrom"), time(q.from, t("quietFrom"), (v) => save(true, v, q.to))),
      h("label", { class: "label" }, t("quietTo"), time(q.to, t("quietTo"), (v) => save(true, q.from, v)))) : null];
}

const SWITCH_TEXT = { AUTO_CHECK_IN: ["autoCheckIn", "autoCheckInSub"], AUTO_MARK_DONE: ["autoMarkDone", "autoMarkDoneSub"], AUTO_REGISTER: ["autoRegister", "autoRegisterSub"],
                      MIDTERM_WATCH: ["midtermWatch", "midtermSub"], FINALS_WATCH: ["finalsWatch", "finalsSub"] };

function switchRow(s) {
  const [name, sub] = SWITCH_TEXT[s.name] || [s.name, ""];
  return h("div", { class: "row" }, rowText(t(name), t(sub)),
    switchButton(s.on, t(name), app.busy[s.name], () => flip(s.name, !s.on)));
}

function viewSettings(s) {
  if (!app.push) readPush().then(render).catch(() => { app.push = { state: "unsupported" }; render(); });
  const switches = (s && s.switches) || [];
  const help = switches.filter((x) => x.name === "AUTO_CHECK_IN" || x.name === "AUTO_MARK_DONE" || x.name === "AUTO_REGISTER");
  const watches = switches.filter((x) => x.name === "MIDTERM_WATCH" || x.name === "FINALS_WATCH");
  const devices = (s && s.devices) || [];
  const group = (title, kids, n) => enter(h("section", { class: "stack" }, h("h2", { class: "group-title", text: title }), card({ class: "card list" }, kids)), n);
  return h("div", { class: "page narrow" },
    pageHead(t("settings")),
    enter(card({ class: "card status-card" },
      h("span", { class: "status-dot" + (s && s.checking ? " pulse" : ""), "aria-hidden": "true" }),
      h("div", { class: "grow" }, h("strong", { text: s && s.checking ? t("checking") : t("allRunning") }), h("span", { class: "muted small", text: t("statusSub") }))), 1),
    group(t("pushTitle"), pushRows(s), 2),
    help.length ? group(t("helpTitle"), help.map(switchRow), 3) : null,
    watches.length ? group(t("watchesTitle"), watches.map(switchRow), 4) : null,
    group(t("look"), [
      h("div", { class: "row" }, rowText(t("language")), segmented(t("language"), [["en", "English"], ["ar", "العربية"]], prefs.lang, (v) => { prefs.lang = v; savePrefs(); })),
      h("div", { class: "row" }, rowText(t("theme")), segmented(t("theme"), [["auto", t("auto")], ["light", t("light")], ["dark", t("dark")]], prefs.theme, (v) => { prefs.theme = v; savePrefs(); })),
      h("div", { class: "row" }, rowText(t("motion"), t("motionSub")),
        switchButton(prefs.motion === "reduce", t("motion"), false, () => { prefs.motion = prefs.motion === "reduce" ? "full" : "reduce"; savePrefs(); }))], 5),
    group(t("devices"), deviceList(s, devices), 6),
    group(t("versionTitle"), versionRows(), 7),
    h("p", { class: "foot", text: `${t("signOutSub")} ${t("footNote")}` }));
}

function versionRows() {
  /* Settings → New version, as /update in the chat: look when asked; a version found can be installed, and the app
     waits for the bot to come back on it, then reloads itself. */
  const v = app.version || {};
  const look = async () => {
    if (v.busy) return;
    app.version = { busy: true }; render();
    try {
      const answer = await post("/api/update", { action: "look" });
      app.version = answer.ok ? answer.body : null;
      if (!answer.ok && answer.status !== 401) notify(answer.body.error || t("actionFailed"));
    } catch (e) {
      app.version = null; notify(t("offline"));
    }
    render();
  };
  const install = async () => {
    if (v.busy) return;
    v.busy = true; render();
    try {
      const answer = await post("/api/update", { action: "install", sha: v.sha });
      if (answer.ok) { app.version = { state: "installing" }; render(); waitForNewVersion(Date.now(), v.running); return; }
      if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
    } catch (e) {
      notify(t("offline"));
    }
    v.busy = false; render();
  };
  const sub = v.busy ? t("versionLooking") : v.state === "current" ? t("versionCurrent")
    : v.state === "unavailable" ? (v.clone === false ? t("versionZip") : t("versionOffline"))
    : v.state === "ready" ? t("versionReady", { n: v.behind }) : v.state === "installing" ? t("versionInstalling")
    : v.state === "failed" ? t("versionFailed") : v.state === "late" ? t("versionLate") : t("versionSub");
  const rows = [h("div", { class: "row" }, rowText(t("versionRow"), sub, v.state === "ready" ? "accent" : null),
    v.state === "installing" ? h("span", { class: "spinner small", "aria-hidden": "true" })
      : v.state === "ready" ? null
      : h("button", { type: "button", class: "mini-btn strong", disabled: v.busy || null, onClick: look, text: t("versionLook") }))];
  if (v.state === "ready") {
    const said = (v.news || []).length ? v.news.map((e) => h("li", {}, h("strong", { dir: "auto", text: e.title }),
      e.text ? h("p", { class: "muted small", dir: "auto", text: e.text }) : null))
      : (v.subjects || []).map((x) => h("li", { dir: "auto", text: x }));
    rows.push(h("div", { class: "row version-news" }, h("ul", { class: "plain-list" }, said,
      v.more ? h("li", { class: "muted small", text: t("versionMore", { n: v.more }) }) : null)));
    rows.push(h("div", { class: "row version-install" }, h("p", { class: "muted small", text: t("versionNote") }),
      h("button", { type: "button", class: "btn primary", disabled: v.busy || null, onClick: install, text: t("versionInstall") })));
  }
  return rows;
}

let reloading = false;
function reloadOnce() {
  /* A new version: the app reloads once, however many signs of it arrive (its worker taking over, a time limit). */
  if (!reloading) { reloading = true; location.reload(); }
}

function waitForNewVersion(started, before) {
  /* The bot installs, then restarts on the new version: reload once it answers running another version than before.
     Not updating any more and still the old version: it was not updated (the chat says why). While it restarts it
     does not answer: keep looking, five minutes at most. */
  setTimeout(async () => {
    let now = null;
    try {
      const answer = await post("/api/update", { action: "status" });
      now = answer.ok ? answer.body : null;
    } catch (e) { /* restarting */ }
    if (now && now.running && now.running !== before) {
      // the new version's worker brings its files and, once it takes over, the app reloads once (controllerchange);
      // a phone without one, or a worker that never comes, reloads from the network after 20 s
      if ("serviceWorker" in navigator && navigator.serviceWorker.controller) {
        navigator.serviceWorker.getRegistration().then((r) => r && r.update()).catch(() => null);
        setTimeout(reloadOnce, 20000);
      } else reloadOnce();
      return;
    }
    if (now && !now.updating) { app.version = { state: "failed" }; render(); return; }
    if (Date.now() - started > 5 * 60000) { app.version = { state: "late" }; render(); return; }
    waitForNewVersion(started, before);
  }, 3000);
}

function deviceTitle(d) {
  return d.name || deviceName(d.device);
}

function deviceList(s, devices) {
  /* This device first, then the others by when they were last used; each opens its own sheet (name, sign out). */
  const mine = app.thisDevice;
  const bells = new Set((s && s.push && s.push.sessions) || []);
  const sorted = devices.slice().sort((a, b) => (b.id === mine) - (a.id === mine));
  return sorted.map((d) => {
    const here = d.id === mine;
    const sub = here ? t("thisDevice") : t("seen", { x: fmtSpan(d.seen - Date.now() / 1000) });
    return h("button", { type: "button", class: "row row-btn device-row", "aria-label": `${deviceTitle(d)}, ${sub}`,
      onClick: () => openSheet({ kind: "device", id: d.id, name: d.name || "" }) },
      h("span", { class: "tile small" + (here ? " on" : "") }, icon(deviceKind(d.device), 16)),
      rowText(deviceTitle(d), sub, here ? "accent" : null),
      bells.has(d.id) ? h("span", { class: "device-bell", title: t("getsNotifications") }, icon("bell", 14)) : null,
      chevron());
  }).concat([h("div", { class: "row" }, h("button", { type: "button", class: "text-btn danger", onClick: signOut },
    icon("signout", 16), t("signOut")))]);
}

async function deviceAction(payload) {
  /* Sign another device out, or name one: the answer is the Settings data again. */
  if (app.busy.device) return false;
  app.busy.device = true;
  try {
    const answer = await post("/api/devices", payload);
    if (answer.ok) {
      app.settings = answer.body; app.changedAt.settings = Date.now();
      if (answer.body.this_device) app.thisDevice = answer.body.this_device;
      return true;
    }
    if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  } finally {
    app.busy.device = false;
    render();
  }
  return false;
}

function sheetDevice(s) {
  const d = ((app.settings && app.settings.devices) || []).find((x) => x.id === s.id);
  if (!d) return { label: t("devices"), el: h("div", { class: "sheet-body" }, h("h2", { text: t("deviceGone") }),
    h("button", { type: "button", class: "btn", onClick: closeSheet, text: t("close") })) };
  const here = d.id === app.thisDevice;
  const bells = new Set((app.settings.push && app.settings.push.sessions) || []);
  const field = h("input", { type: "text", class: "field", maxlength: 30, dir: "auto", "aria-label": t("deviceNameField"),
    placeholder: deviceName(d.device) });
  field.value = s.name;
  field.addEventListener("input", () => { s.name = field.value; });
  const saveName = async () => {
    if (await deviceAction({ action: "rename", id: d.id, name: s.name })) { notify(t("saved")); closeSheet(); }
  };
  field.addEventListener("keydown", (e) => { if (e.key === "Enter") saveName(); });
  const forget = async () => {
    if (!s.sure) { s.sure = true; renderSheet(); return; }
    if (await deviceAction({ action: "forget", id: d.id })) { notify(t("deviceSignedOut")); closeSheet(); }
  };
  const facts = [[t("deviceBrowser"), deviceName(d.device)],
    [t("devicePaired"), d.created ? fmtWhen(d.created) : "—"],
    [t("deviceUsed"), here ? t("now") : fmtSpan(d.seen - Date.now() / 1000)],
    [t("pushTitle"), bells.has(d.id) ? t("on") : t("off")]];
  return { label: deviceTitle(d), el: h("div", { class: "sheet-body" },
    h("div", { class: "device-head" }, h("span", { class: "tile" + (here ? " on" : "") }, icon(deviceKind(d.device), 22)),
      h("div", { class: "grow" }, h("h2", { dir: "auto", text: deviceTitle(d) }),
        h("span", { class: "muted small", text: here ? t("thisDevice") : t("anotherDevice") }))),
    h("dl", { class: "facts" }, facts.map(([k, v]) => h("div", {}, h("dt", { text: k }), h("dd", { dir: "auto", text: v })))),
    h("label", { class: "label" }, t("deviceNameField"), field),
    h("button", { type: "button", class: "btn primary", disabled: app.busy.device || null, onClick: saveName, text: t("saveName") }),
    here ? h("button", { type: "button", class: "btn danger-btn", onClick: () => { closeSheet(); signOut(); } }, icon("signout", 18), t("signOut"))
      : h("button", { type: "button", class: "btn danger-btn" + (s.sure ? " sure" : ""), disabled: app.busy.device || null, onClick: forget },
        icon("signout", 18), s.sure ? t("forgetSure") : t("forgetDevice")),
    here ? null : h("p", { class: "muted small", text: t("forgetSub") })) };
}

function viewPair() {
  return h("section", { class: "pair" },
    h("img", { src: "/icon.svg", alt: "", width: 64, height: 64 }),
    enter(h("h1", { text: t("pairTitle") }), 0),
    enter(h("p", { class: "muted", text: t("pairLead") }), 1),
    enter(h("ol", {}, h("li", { dir: "auto", text: t("pairStep1") }), h("li", { text: t("pairStep2") }), h("li", { text: t("pairStep3") })), 2),
    enter(segmented(t("language"), [["en", "English"], ["ar", "العربية"]], prefs.lang, (v) => { prefs.lang = v; savePrefs(); }), 3));
}
