// The app's service worker: keeps the app's own files on the phone so it opens at once, whatever the network does
// (and offline, with the last view). Data (/api/...) is never cached here: it always comes fresh from your PC.
// The cache is named after this version's files (the server puts their hash in place of __BUILD__): a new version
// changes this file, so the phone installs a new worker, which fetches the new files and takes over (the app reloads).
const CACHE = "uninotifier-shell-__BUILD__";
const SHELL = ["/", "/app.css", "/js/10-strings.js", "/js/20-routes.js", "/js/22-core.js", "/js/30-data.js", "/js/40-sheets.js", "/js/45-sidebar.js", "/js/50-today.js", "/js/60-courses.js", "/js/70-me.js", "/js/72-guest.js", "/js/80-settings.js", "/js/90-register.js", "/js/91-register-courses.js", "/js/92-register-week.js", "/js/93-register-rules.js", "/js/94-register-schedule.js", "/js/95-frame.js", "/icon.svg", "/icon-180.png", "/icon-192.png", "/manifest.webmanifest",
  "/fonts/ReadexPro.ttf"];

self.addEventListener("install", (event) => {
  // { cache: "reload" }: straight from the PC, never an older copy from the browser's own HTTP cache
  event.waitUntil(caches.open(CACHE)
    .then((cache) => cache.addAll(SHELL.map((path) => new Request(path, { cache: "reload" }))))
    .then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin || url.pathname.startsWith("/api/")
      || url.pathname === "/pair") {
    return;
  }
  // The phone's copy first, at once: waiting on the network (a slow tunnel, a weak signal) was what made the app slow
  // to open. Only a file this version does not have yet goes to the PC, and is kept for next time.
  const key = event.request.mode === "navigate" ? "/" : event.request;
  event.respondWith(caches.open(CACHE).then((cache) => cache.match(key, { ignoreSearch: true }).then((hit) => hit
    || fetch(event.request).then((response) => {
      if (response.ok && response.type === "basic") cache.put(key, response.clone()).catch(() => null);
      return response;
    }))));
});

// A push from your PC (web/push.py): shown even when the app is closed. Its content was encrypted for this device.
self.addEventListener("push", (event) => {
  let note = {};
  try { note = event.data ? event.data.json() : {}; } catch (e) { note = {}; }
  event.waitUntil(self.registration.showNotification(String(note.title || "UniNotifier"), {
    body: String(note.body || ""), tag: String(note.tag || ""), icon: "/icon-192.png", badge: "/icon-192.png",
    data: { url: typeof note.url === "string" && /^\/(?![\/\\])/.test(note.url) ? note.url : "/" },   // this app only
  }));
});

// A tap opens the app where the notification points (an open window is reused).
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = (event.notification.data && event.notification.data.url) || "/";
  event.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
    for (const w of windows) {
      if (new URL(w.url).origin === self.location.origin && "focus" in w) {
        const go = "navigate" in w ? w.navigate(target).catch(() => null) : Promise.resolve(null);
        return go.then(() => w.focus());
      }
    }
    return self.clients.openWindow(target);
  }));
});

// The push service changed this device's address: tell the PC the new one (the old one stops working).
self.addEventListener("pushsubscriptionchange", (event) => {
  const key = event.oldSubscription && event.oldSubscription.options && event.oldSubscription.options.applicationServerKey;
  if (!key) return;
  event.waitUntil(self.registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key })
    .then((sub) => {
      const json = sub.toJSON();
      return fetch("/api/push/subscribe", { method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify({ endpoint: json.endpoint, keys: json.keys }) });
    }).catch(() => null));
});
