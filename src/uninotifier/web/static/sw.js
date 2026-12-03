// The app's service worker: keeps the app's own files so it opens at once (and offline, with the last view).
// Data (/api/...) is never cached here: it always comes fresh from your PC.
const CACHE = "uninotifier-shell-v4";
const SHELL = ["/", "/app.css", "/app.js", "/icon.svg", "/icon-192.png", "/manifest.webmanifest", "/fonts/ReadexPro.ttf"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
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
  // The phone's own copy answers at once (a launch never waits for the network, which is the slow part: your PC,
  // through the tunnel); a newer copy is fetched behind it and is what the next launch shows.
  const key = url.pathname === "/" || event.request.mode === "navigate" ? "/" : event.request;
  event.respondWith(caches.match(key).then((kept) => {
    const fresh = fetch(event.request).then((response) => {
      if (response.ok) { const copy = response.clone(); caches.open(CACHE).then((cache) => cache.put(key, copy)); }
      return response;
    });
    if (!kept) return fresh;
    event.waitUntil(fresh.catch(() => null));
    return kept;
  }));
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
