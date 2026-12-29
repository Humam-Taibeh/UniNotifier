// The navigation: the phone's tab bar and a computer's sidebar.
"use strict";

let navDrawn = "";

function avatar(me, size) {
  // your photo, or your initials until it is here
  return me.photo && photoSrc(me) ? h("img", { class: "me-photo", src: photoSrc(me), alt: "", width: size, height: size, decoding: "sync" })
    : h("span", { class: "me-photo initials", "aria-hidden": "true", text: initials(me.name) });
}

function renderNav() {
  /* One bar, two shapes (the stylesheet shows each its own links): the phone's four places, and a computer's sidebar,
     every screen under its group, with you and Settings at the bottom. The sidebar never moves: only the mark on the
     screen you are on changes. */
  const nav = document.getElementById("nav");
  nav.hidden = app.paired === false || (!app.paired && !app.data);        // data kept on this device is enough: the bar stays
  const place = (ROUTES[app.tab] || ROUTES.today).place;
  const unread = unreadCount();
  const badge = (name) => name === "updates" && unread ? h("span", { class: "badge", text: unread > 99 ? "99+" : String(unread) }) : null;
  const phone = PLACES.map((name) => h("a", { href: "#" + name, class: "phone-only", draggable: "false", "aria-current": name === place ? "page" : null },
    icon(name), h("span", { text: t(name) }), badge(name)));
  const here = (name) => name === app.tab || (name === "courses" && app.tab === "course") || (name === "grades" && app.tab === "need");
  const link = (name) => h("a", { href: "#" + name, class: "desk-only", "aria-current": here(name) ? "page" : null },
    icon(name), h("span", { text: t(name) }), badge(name));
  const desk = DESK_GROUPS.flatMap(([title, names]) => [h("span", { class: "desk-only nav-group", text: t(title) }), ...names.map(link)]);
  const me = (app.data && app.data.me) || {};
  const who = h("a", { href: "#me", class: "desk-only nav-me", "aria-current": app.tab === "me" ? "page" : null },
    me.name ? avatar(me, 34) : icon("me"),
    h("span", { class: "nav-who" }, h("span", { class: "nav-name", dir: "auto", text: me.name || t("me") })));
  const s = app.settings;
  const checking = !!(s && s.checking);
  const glass = lensEl(nav);                         // the glass lens stays in the bar: its motion is never cut
  const kids = [h("div", { class: "brand" }, h("img", { src: "/icon.svg", alt: "", width: 30, height: 30 }), "UniNotifier"),
    ...phone, ...desk,
    h("div", { class: "grow" }),
    who, link("settings"),
    // with the PC not answering, the page says so: the last thing heard about it is not said beside that
    app.error ? null : h("div", { class: "desk-only status" }, h("span", { class: "dot" + (checking ? " busy" : ""), "aria-hidden": "true" }),
      h("span", { class: "small", text: checking ? t("checking") : t("allRunning") }))].filter(Boolean);
  const key = kids.map(shapeOf).join("");
  if (key === navDrawn && glass.parentNode) return;  // the same bar: its tabs keep their state and their transitions
  navDrawn = key;
  for (const kid of [...nav.children]) if (kid !== glass) kid.remove();
  if (!glass.parentNode) nav.prepend(glass);
  requestAnimationFrame(() => placeLens(true));
  nav.append(...kids);
}
