// The frame, the tab bar, the wide-screen layout and the start-up.
"use strict";

// ------------------------------------------------------------------ the frame

function renderNav() {
  const nav = document.getElementById("nav");
  nav.hidden = app.paired === false || (!app.paired && !app.data);        // data kept on this device is enough: the bar stays
  const place = (ROUTES[app.tab] || ROUTES.today).place;
  const unread = unreadCount();
  const badge = (name) => name === "updates" && unread ? h("span", { class: "badge", text: unread > 99 ? "99+" : String(unread) }) : null;
  const phone = PLACES.map((name) => h("a", { href: "#" + name, class: "phone-only", draggable: "false", "aria-current": name === place ? "page" : null },
    icon(name), h("span", { text: t(name) }), badge(name)));
  const desk = DESK.map((name) => name === null ? h("span", { class: "desk-only sep", "aria-hidden": "true" })
    : h("a", { href: "#" + name, class: "desk-only", "aria-current": name === app.tab || (name === "courses" && app.tab === "course")
      || (name === "grades" && app.tab === "need") ? "page" : null }, icon(name), h("span", { text: t(name) }), badge(name)));
  const s = app.settings;
  const glass = lensEl(nav);                         // the glass lens stays in the bar: its motion is never cut
  const kids = [h("div", { class: "brand" }, h("img", { src: "/icon.svg", alt: "", width: 30, height: 30 }), "UniNotifier"),
    ...phone, ...desk,
    h("div", { class: "grow" }),
    h("a", { href: "#settings", class: "desk-only", "aria-current": app.tab === "settings" ? "page" : null }, icon("settings"), h("span", { text: t("settings") })),
    h("div", { class: "desk-only status" }, h("span", { class: "muted small", text: s && s.checking ? t("checking") : t("allRunning") }))];
  const key = kids.map(shapeOf).join("");
  if (key === navDrawn && glass.parentNode) return;  // the same bar: its tabs keep their state and their transitions
  navDrawn = key;
  for (const kid of [...nav.children]) if (kid !== glass) kid.remove();
  if (!glass.parentNode) nav.prepend(glass);
  requestAnimationFrame(() => placeLens(true));
  nav.append(...kids);
}

let navDrawn = "";

// ------------------------------------------------------------------ the glass tab bar (phone)
/* One glass lens marks the screen you are on. Tapping another tab, it flows there, stretching as it goes. Pressing
   lifts it into a clear lens under your finger; dragging, it follows (stretched by your speed) and the tab beneath it
   grows; letting go opens that tab and the lens settles on it. Links stay links: keyboard and screen readers use them
   as before. With motion reduced it simply moves. */
const lens = { el: null, x: null, w: 0, drag: null, swallow: false, rest: 0 };

function phoneBar() { return !matchMedia("(min-width: 960px)").matches; }
function lessMotion() { return prefs.motion === "reduce" || matchMedia("(prefers-reduced-motion: reduce)").matches; }

function lensEl(nav) {
  if (lens.el) return lens.el;
  lens.el = h("span", { class: "nav-lens", "aria-hidden": "true" });
  nav.addEventListener("pointerdown", lensDown);
  nav.addEventListener("pointermove", lensMove);
  nav.addEventListener("pointerup", lensUp);
  nav.addEventListener("pointercancel", lensCancel);
  nav.addEventListener("lostpointercapture", lensCancel);
  nav.addEventListener("dragstart", (e) => { if (phoneBar()) e.preventDefault(); });   // a press is never a link dragged away
  nav.addEventListener("click", (e) => { if (lens.swallow) { e.preventDefault(); e.stopPropagation(); } }, true);
  if (window.ResizeObserver) new ResizeObserver(() => placeLens(false)).observe(nav);   // the bar shrinks while you scroll
  const drop = () => { if (lens.drag) { lensEnd(nav); lens.x = null; placeLens(false); } };   // an iOS swipe away mid-press
  document.addEventListener("visibilitychange", drop);
  window.addEventListener("blur", drop);
  return lens.el;
}

function lensSet(x, sx = 1, sy = 1, instant = false) {
  const el = lens.el;
  if (el.getAnimations) el.getAnimations().forEach((a) => a.cancel());    // a slide still running never fights the finger
  if (instant) el.style.transition = "none";
  el.style.width = lens.w + "px";
  el.style.transform = `translateX(${x.toFixed(1)}px) scale(${sx.toFixed(3)}, ${sy.toFixed(3)})`;
  if (instant) { void el.offsetWidth; el.style.transition = ""; }
  lens.x = x;
}

function placeLens(animate) {
  /* The lens to the tab of this screen: flowing there after a tap, at once when the bar changes size. */
  const nav = document.getElementById("nav");
  if (!lens.el || lens.drag || !phoneBar()) return;
  const here = nav.querySelector("a.phone-only[aria-current='page']");
  if (!here || nav.hidden) { lens.el.classList.remove("shown"); return; }
  const x = here.offsetLeft, w = here.offsetWidth;
  if (x === lens.x && w === lens.w && lens.el.classList.contains("shown")) return;
  const from = lens.x;
  lens.w = w;
  if (!animate || from === null || !lens.el.classList.contains("shown") || lessMotion() || !lens.el.animate) {
    lensSet(x, 1, 1, true);
    lens.el.classList.add("shown");
    return;
  }
  lensSet(x, 1, 1, true);
  const d = x - from, s = Math.min(0.32, Math.abs(d) / 420);
  lens.el.animate([
    { transform: `translateX(${from}px) scale(1, 1)` },
    { transform: `translateX(${from + d * 0.62}px) scale(${1 + s}, ${1 - s * 0.45})`, offset: 0.42 },
    { transform: `translateX(${x + d * 0.05}px) scale(${1 - s * 0.18}, ${1 + s * 0.12})`, offset: 0.74 },
    { transform: `translateX(${x}px) scale(1, 1)` }],
    { duration: 540, easing: "cubic-bezier(.3, .7, .25, 1)" });
}

function tabAt(nav, center) {
  /* The tab whose middle is nearest the lens's middle. */
  let best = null, gap = Infinity;
  for (const a of nav.querySelectorAll("a.phone-only")) {
    const d = Math.abs(a.offsetLeft + a.offsetWidth / 2 - center);
    if (d < gap) { gap = d; best = a; }
  }
  return best;
}

function lensFollow(nav, clientX, now) {
  const drag = lens.drag, rect = nav.getBoundingClientRect();
  const dt = Math.max(1, now - drag.t), v = (clientX - drag.lastX) / dt;          // px per ms
  drag.v = drag.v * 0.6 + v * 0.4;
  drag.lastX = clientX; drag.t = now;
  const x = Math.min(Math.max(clientX - rect.left - lens.w / 2, 4), rect.width - 4 - lens.w);
  const s = lessMotion() ? 0 : Math.min(0.28, Math.abs(drag.v) * 0.22);
  const grow = lessMotion() ? 1 : 1.16;
  lensSet(x, grow + s, grow - s * 0.55);
  const under = tabAt(nav, x + lens.w / 2);
  for (const a of nav.querySelectorAll("a.phone-only")) a.classList.toggle("under", a === under);
  drag.under = under && under.getAttribute("href");      // by its address: the bar may be redrawn while you hold it
  clearTimeout(lens.rest);                            // the finger rests: the stretch eases away
  lens.rest = setTimeout(() => { if (lens.drag === drag) { drag.v = 0; lensSet(lens.x, grow, grow); } }, 90);
}

function lensDown(e) {
  const nav = e.currentTarget;
  if (lens.drag && !(nav.hasPointerCapture && nav.hasPointerCapture(lens.drag.id))) lensEnd(nav);   // a press lost on the way
  if (!phoneBar() || lens.drag || (e.pointerType === "mouse" && e.button !== 0)) return;
  const a = e.target.closest && e.target.closest("a.phone-only");
  if (!a || !lens.el.classList.contains("shown")) return;
  try { nav.setPointerCapture(e.pointerId); } catch (err) { /* the press still works as a plain tap */ }
  lens.drag = { id: e.pointerId, lastX: e.clientX, t: e.timeStamp, v: 0, under: a.getAttribute("href") };
  nav.classList.add("pressing");
  lensFollow(nav, e.clientX, e.timeStamp);
}

function lensMove(e) {
  if (lens.drag && e.pointerId === lens.drag.id) lensFollow(e.currentTarget, e.clientX, e.timeStamp);
}

function lensEnd(nav) {
  clearTimeout(lens.rest);
  nav.classList.remove("pressing");
  for (const a of nav.querySelectorAll("a.phone-only.under")) a.classList.remove("under");
  lens.drag = null;
}

function lensUp(e) {
  const drag = lens.drag, nav = e.currentTarget;
  if (!drag || e.pointerId !== drag.id) return;
  const target = drag.under && nav.querySelector(`a.phone-only[href="${drag.under}"]`);
  lensEnd(nav);
  lens.swallow = true;                                // this press opens the tab itself; the link's own click is dropped
  setTimeout(() => { lens.swallow = false; }, 450);
  if (target) {
    lens.w = target.offsetWidth;
    lensSet(target.offsetLeft);                       // settles with the bar's spring (app.css)
    const name = target.getAttribute("href");
    if (name && name.slice(1) !== app.tab) location.hash = name;   // another screen (or this tab's own top screen)
    else if (!navPending) window.scrollTo({ top: 0, behavior: lessMotion() ? "auto" : "smooth" });   // the tab you are on: back to its top
  }
}

function lensCancel(e) {
  if (!lens.drag || (e.pointerId !== undefined && e.pointerId !== lens.drag.id)) return;
  lensEnd(e.currentTarget);
  lens.x = null;
  placeLens(false);
}

// ------------------------------------------------------------------ two columns on a wide screen
const WIDE = matchMedia("(min-width: 1280px)");
const SPANS = ".page-head, .seg, .wide, .foot, .btn, details, .back";

function titleLift(block) {
  /* How far a block's card sits below its top: the height of its own title (0 for a card without one). */
  const first = block && block.firstElementChild, second = first && first.nextElementSibling;
  if (!second || !first.matches(".section-head, .group-title")) return 0;
  return second.getBoundingClientRect().top - block.getBoundingClientRect().top;
}

function flowColumns() {
  /* On a wide screen each run of cards between the page's title, tabs and anything .wide goes into two balanced
     columns (cards stay whole, in their order); when one column starts with a titled section and the other with a
     card, the card moves down by the title's height, so the two first cards stand level. A page of one thing
     (.single) and a narrower screen keep one column. */
  const page = document.querySelector("#main > .page.narrow:not(.single)");
  if (!page || !WIDE.matches) return;
  let run = [];
  const flush = () => {
    if (run.length > 1) {
      const heights = run.map((b) => b.getBoundingClientRect().height);
      const total = heights.reduce((a, b) => a + b, 0);
      let sum = 0, cut = 1, best = Infinity;
      for (let i = 1; i < run.length; i++) {
        sum += heights[i - 1];
        const worst = Math.max(sum, total - sum);
        if (worst < best) { best = worst; cut = i; }
      }
      const left = h("div", { class: "flow-col" }), right = h("div", { class: "flow-col" });
      run[0].before(h("div", { class: "flow-pair" }, left, right));
      left.append(...run.slice(0, cut));
      right.append(...run.slice(cut));
      const a = titleLift(left.firstElementChild), b = titleLift(right.firstElementChild);
      if (a && !b) right.firstElementChild.style.marginTop = a + "px";
      else if (b && !a) left.firstElementChild.style.marginTop = b + "px";
    }
    run = [];
  };
  for (const kid of [...page.children]) {
    if (kid.matches(SPANS)) flush();
    else run.push(kid);
  }
  flush();
}

WIDE.addEventListener("change", () => { if (!typing()) render(); });     // into or out of two columns

let drawn = "";                                      // what #main shows now, as text (see drawnKey)
let navPending = false;                              // a screen change is waiting for the browser's picture of the old one

function shapeOf(node) {
  /* A part of the screen as plain text (tags, attributes, words), without its one-time entrance marks: the same part
     drawn again gives the same text. Read only: nothing is ever made from it. */
  if (node.nodeType === 3) return node.data;
  if (node.nodeType !== 1) return "";
  let out = "<" + node.tagName;
  for (const a of node.attributes) {
    let v = a.value;
    if (a.name === "class") v = v.split(" ").filter((x) => x && x !== "enter").join(" ");
    else if (a.name === "style") v = v.replace(/--i: ?\d+;? ?/g, "").trim();
    if (v || (a.name !== "class" && a.name !== "style")) out += " " + a.name + "=" + JSON.stringify(v);
  }
  out += ">";
  for (const kid of node.childNodes) out += shapeOf(kid);
  return out + "</>";
}

function drawnKey(view) {
  return shapeOf(view) + "|" + WIDE.matches;
}

// A redraw puts a new switch or choice where the old one was: one whose state changed moves from the old look (its
// knob slides, its colour fades) instead of jumping to the new one, and a move the redraw cut halfway carries on, on the
// same clock, as if nothing was redrawn. Only on the same screen, and never with motion off.
const MOVING = ".switch, [role=radio], [role=tab]";
let drawnTab = "";

function movingKey(el) {
  const group = el.closest("[role=radiogroup], [role=tablist]");
  return (el.getAttribute("role") || "") + "|" + (group && group.getAttribute("aria-label") || "") + "|"
    + (el.getAttribute("aria-label") || el.textContent);
}

function movingState(el) { return el.getAttribute("aria-checked") || el.getAttribute("aria-selected") || ""; }

function knobOf(el) { return el.classList.contains("switch") ? el.firstElementChild : null; }

function moves(el) {                                     // the moves under way on an element, to carry over
  if (!el || !el.getAnimations) return [];
  return el.getAnimations().filter((a) => a.playState === "running" && a.effect && a.startTime !== null)
    .map((a) => ({ frames: a.effect.getKeyframes(), timing: a.effect.getTiming(), start: a.startTime }));
}

function holdMoving(main) {
  if (lessMotion() || drawnTab !== app.tab || !main.firstChild) return () => {};
  const before = new Map();
  try {
    for (const el of main.querySelectorAll(MOVING)) {
      const look = getComputedStyle(el), knob = knobOf(el);
      before.set(movingKey(el), { on: movingState(el), bg: look.backgroundColor, color: look.color,
        knob: knob ? getComputedStyle(knob).transform : null, moves: moves(el), knobMoves: moves(knob) });
    }
  } catch (e) { return () => {}; }                       // only looks: the screen is drawn whatever happens
  const carry = (el, list) => list.forEach((m) => { el.animate(m.frames, m.timing).startTime = m.start; });
  return () => { try { moveAll(main, before, carry); } catch (e) { /* only looks: the screen is drawn whatever happens */ } };
}

function moveAll(main, before, carry) {
  for (const el of main.querySelectorAll(MOVING)) {
    const was = before.get(movingKey(el)), knob = knobOf(el);
    if (!was) continue;
    if (was.on === movingState(el)) {                  // the same state: what was moving goes on moving
      carry(el, was.moves);
      if (knob) carry(knob, was.knobMoves);
      continue;
    }
    const look = getComputedStyle(el);
    el.animate([{ backgroundColor: was.bg, color: was.color }, { backgroundColor: look.backgroundColor, color: look.color }],
      { duration: 220, easing: "ease" });
    const at = (v) => v === "none" ? "translateX(0px)" : v;   // "none" at one end blinks on the last frame
    if (knob && was.knob) knob.animate([{ transform: at(was.knob) }, { transform: at(getComputedStyle(knob).transform) }],
      { duration: 250, easing: "cubic-bezier(.2, .8, .2, 1)" });
  }
}

// ------------------------------------------------------------------ lists that open (details)
/* A list you opened stays open, and one you closed stays closed: when a refresh or a change draws the screen anew,
   and when you come back to the screen. Opening pours its content in (the list grows, its cards rise one after
   another); closing folds it away. With motion reduced it simply opens and closes. */
const listsLeft = new Map();                           // screen|list -> open, as you left it

function listKey(el) {
  const head = el.querySelector(":scope > summary");
  return app.tab + "|" + (el.dataset.key || (head ? head.textContent.trim() : ""));
}

function keepLists(main) {
  for (const el of main.querySelectorAll("details")) {
    const open = listsLeft.get(listKey(el));
    if (open !== undefined && open !== el.open) el.open = open;      // as you left it, without moving
  }
}

function listParts(el) {
  const head = el.querySelector(":scope > summary");
  return { head, body: [...el.children].filter((c) => c !== head), top: head.offsetHeight + parseFloat(getComputedStyle(el).paddingTop || 0) };
}

function pourIn(el) {
  const { body, top } = listParts(el);
  el.style.overflow = "hidden";
  const grow = el.animate([{ height: top + "px" }, { height: el.offsetHeight + "px" }], { duration: 460, easing: "cubic-bezier(.16, 1, .3, 1)" });
  grow.onfinish = grow.oncancel = () => { el.style.overflow = ""; };
  body.forEach((part, n) => part.animate([{ opacity: 0, transform: "translateY(-14px) scale(.97)" }, { opacity: 1, transform: "none" }],
    { duration: 420, delay: 50 + Math.min(n * 55, 330), easing: "cubic-bezier(.16, 1, .3, 1)", fill: "backwards" }));
}

function foldAway(el) {
  const { body, top } = listParts(el);
  listsLeft.set(listKey(el), false);                 // asked closed now: a redraw while it folds keeps it closed
  el.dataset.folding = "1";
  el.classList.add("folding");
  el.style.overflow = "hidden";
  const fades = body.map((part) => part.animate([{ opacity: 1 }, { opacity: 0, transform: "translateY(-8px) scale(.98)" }],
    { duration: 200, easing: "cubic-bezier(.4, 0, 1, 1)", fill: "forwards" }));
  const shrink = el.animate([{ height: el.offsetHeight + "px" }, { height: top + "px" }], { duration: 320, easing: "cubic-bezier(.4, 0, .2, 1)", fill: "forwards" });
  const done = () => {
    el.open = false;
    [shrink, ...fades].forEach((a) => a.cancel());
    el.style.overflow = "";
    el.classList.remove("folding");
    delete el.dataset.folding;
  };
  shrink.finished.then(done, done);
}

document.addEventListener("click", (e) => {
  const head = e.target.closest && e.target.closest("#main details > summary");
  if (!head) return;
  const el = head.parentElement;
  if (el.dataset.folding) { e.preventDefault(); return; }
  if (!el.open) { el.dataset.asked = "1"; return; }               // opening: the toggle below pours it in
  if (lessMotion()) { listsLeft.set(listKey(el), false); return; }
  e.preventDefault();
  foldAway(el);
});

document.addEventListener("toggle", (e) => {
  const el = e.target;
  if (!(el instanceof HTMLDetailsElement) || !el.dataset.asked) return;   // only one you opened (not one drawn open)
  delete el.dataset.asked;
  listsLeft.set(listKey(el), el.open);
  if (el.open && !lessMotion()) pourIn(el);
}, true);

let softly = false;

function renderSoft() {
  /* render() for an answer that arrived by itself: unchanged, nothing moves; changed, the screen eases into it. */
  softly = true;
  try { render(); } finally { softly = false; }
}

function render() {
  if (!booted) return;                               // the start draws once what this device keeps is read
  // while a screen change waits for its picture of the old screen, drawing now would put the new screen in that
  // picture (the old screen vanishes, the new one fades into itself): the change draws the newest state itself
  if (navPending) return;
  const main = document.getElementById("main");
  const r = ROUTES[app.tab] || ROUTES.today;
  const missing = r.needs.filter((key) => !app[key]);
  const shown = !!(app.data && !missing.length);
  animating = shown && !app.seen[app.tab] && prefs.motion !== "reduce" && !skipStagger;
  if (shown) app.seen[app.tab] = true;
  renderNav();
  let view;
  if (app.paired === false) view = viewPair();
  else if (app.error && !app.data) view = viewError();
  else if (!app.data) return;
  else if (missing.some((key) => app.failed[key])) view = viewError();          // e.g. app.failed[app.tab]: its own error state
  else if (missing.length) view = viewLoading();
  else if (app.tab === "week") view = viewWeek(app.week);
  else if (app.tab === "courses") view = viewCourses(app.courses);
  else if (app.tab === "course") view = viewCourse(app.courses, app.arg);
  else if (app.tab === "updates") view = viewUpdates(app.inbox);
  else if (app.tab === "me") view = viewMe(app.data);
  else if (app.tab === "grades") view = viewGrades(app.grades);
  else if (app.tab === "need") view = viewNeed(app.grades, app.arg);
  else if (app.tab === "plan") view = viewPlan(app.degree, app.plan);
  else if (app.tab === "reminders") view = viewReminders(app.tasks);
  else if (app.tab === "attendance") view = viewAttendance(app.week);
  else if (app.tab === "record") view = viewRecord(app.record);
  else if (app.tab === "guest") view = viewGuest(app.guest);
  else if (app.tab === "register") view = viewRegister(app.register);
  else if (app.tab === "settings") view = viewSettings(app.settings);
  else view = viewToday(app.data);
  const kids = [...(app.error && app.data && app.paired !== false ? [h("div", { class: "stale-bar", role: "status" }, h("span", { class: "spinner small" }), t("staleBar"))] : []), view];
  const key = kids.map(drawnKey).join("") + "#" + dataVersion;    // new data objects: drawn again (their buttons hold them)
  // the same screen again (a quiet refresh with nothing new): left as it is, so nothing blinks, no picture loads again,
  // a row of chips keeps where it was scrolled and an animation is never cut
  if (key !== drawn || !main.firstChild) {
    drawn = key;
    const draw = () => {
      const moved = holdMoving(main);
      main.replaceChildren(...kids);
      keepLists(main);
      drawnTab = app.tab;
      flowColumns();
      moved();
      runDrawn();                                    // measures of the new screen, before it is painted
    };
    // news that came by itself (not a tap) changing the screen you look at: the screen eases into the new one
    if (softly && drawnTab === app.tab && main.firstChild && !app.sheet && !typing()) {
      document.documentElement.style.setProperty("--vt-x", "0px");
      moveTo(draw, true);
    } else draw();
  } else runDrawn();
  if (shown && !opening.screen) opening.screen = performance.now();     // the first real screen of this opening
  showToast();
  guestWatch();
}

let navSeq = 0;

function moveTo(show, quiet) {
  /* Going to another screen: the old one fades into the new and the bar's pill slides to its place, where the browser
     does it well (View Transitions); elsewhere the app fades the new screen in itself (news on the screen you look at
     simply shows), and with motion reduced it simply changes. */
  const reduce = prefs.motion === "reduce" || matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!SMOOTH_SWAP || reduce || document.hidden) { navSeq++; navPending = false; swapScreen(show, !reduce && !document.hidden && !quiet); return; }
  navPending = true;
  const id = ++navSeq;                                           // a newer change owns the screen: an older one is done
  const update = () => {
    if (id !== navSeq || !navPending) return;
    navPending = false; skipStagger = true;
    try { show(); } finally { skipStagger = false; }
  };
  setTimeout(update, 1000);                                      // a browser that never runs the change still shows it
  try { document.startViewTransition(update); } catch (e) { update(); }
}

function parseHash() {
  const raw = location.hash.replace(/^#/, "");
  const [head, ...rest] = raw.split("/");
  if (head === "code") app.wantCode = true;           // the code notification: its sheet opens even if closed before
  if (head === "signin") app.wantSignin = true;       // the Microsoft sign-in's, the same
  const name = ALIASES[head] || head;
  let arg = "";
  try { arg = decodeURIComponent(rest.join("/")); } catch (e) { arg = ""; }
  return ROUTES[name] ? { name, arg } : { name: "today", arg: "" };
}

function slideFor(before, name) {
  /* Which way the new screen enters: deeper and later tabs from the end side, going back and earlier tabs from the
     start side (mirrored in Arabic). 0: the same place, only a fade. */
  const from = ROUTES[before], to = ROUTES[name];
  if (!from || !to || before === name) return 0;
  let way = 1;
  const siblings = ["today", "week"];                              // the two sides of the same switch
  if (from.place !== to.place) way = PLACES.indexOf(to.place) > PLACES.indexOf(from.place) ? 1 : -1;
  else if (siblings.includes(before) && siblings.includes(name)) way = siblings.indexOf(name) > siblings.indexOf(before) ? 1 : -1;
  else if (from.back === name || (from.back && !to.back)) way = -1;
  return document.documentElement.dir === "rtl" ? -way : way;
}

let routeToken = 0;                                   // the latest screen asked for: an older one never moves the screen
const ROUTE_WAIT = 300;                               // ms a screen change waits for data it does not have yet

function route() {
  const { name, arg } = parseHash();
  const before = app.tab;
  const settled = !app.wantCode && !app.wantSignin && (ROUTES[name] || ROUTES.today).needs.every((key) => app[key]);
  if (name === before && arg === (app.lastArg || "") && booted && settled && document.getElementById("main").firstChild) {
    // the screen you are on (its tab tapped again, or the address written out the same): nothing moves, nothing fades
    // (a sign-in notification, or a screen still missing its data, goes on below: it has something to do)
    if (app.sheet) closeSheet();
    if (phoneBar()) renderNav();
    return;
  }
  app.tab = name;
  app.arg = arg;
  // opening Updates marks nothing read: a tap on an update does, or Mark all read
  if (name !== before || arg !== app.lastArg) app.need = null;            // the calculator starts afresh each visit
  if (before === "guest" && name !== "guest") guestLeave();               // a typed password never waits on another screen
  app.lastArg = arg;
  if (app.sheet) closeSheet();
  if (app.wantCode && app.paired) refresh();          // the code notification tapped in an open app: look now
  document.documentElement.style.setProperty("--vt-x", slideFor(before, name) * 28 + "px");
  // the phone's bar answers the tap at once (its lens flows there); a wide screen's pill slides with the change
  if (phoneBar()) renderNav();
  const token = ++routeToken;
  const loads = Promise.all(needsOf(name).map(loadTab));
  // a screen whose data is not here yet waits for it a moment, so the change goes straight to it (not to a spinner,
  // then the screen rising again under the fade); a slow answer shows the spinner after ROUTE_WAIT
  const missing = (ROUTES[name] || ROUTES.today).needs.some((key) => !app[key]);
  const ready = missing ? Promise.race([loads, new Promise((done) => setTimeout(done, ROUTE_WAIT))]) : Promise.resolve();
  // from the top; the old screen keeps its place while it fades (the scroll is part of the change)
  const started = ready.then(() => { if (token === routeToken) moveTo(() => { render(); window.scrollTo(0, 0); }); });
  Promise.all([loads, started]).then(() => { if (typing()) app.stale = true; else render(); });
  document.getElementById("main").focus({ preventScroll: true });
}

applyPrefs();
window.addEventListener("hashchange", route);
document.getElementById("main").addEventListener("focusout", () => setTimeout(() => {
  if (app.stale && !typing()) { app.stale = false; render(); }
}, 0));
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && app.sheet) closeSheet(); });
(() => {
  /* An app, not a web page: the iPhone zooms on a pinch even when the page says not to (its own gesture events),
     and a two-finger move can start one; neither ever zooms the app. On a touch screen a long press on the app's
     own words opens no menu (what you type and a message's words still do). The phone's own Zoom (Accessibility)
     is untouched. */
  const stop = (e) => e.preventDefault();
  for (const kind of ["gesturestart", "gesturechange", "gestureend"]) document.addEventListener(kind, stop, { passive: false });
  document.addEventListener("touchmove", (e) => { if (e.touches && e.touches.length > 1) e.preventDefault(); }, { passive: false });
  document.addEventListener("contextmenu", (e) => {
    if (matchMedia("(hover: none)").matches && !(e.target.closest &&
        e.target.closest("input, textarea, select, [contenteditable], .feed-text, .version-news p, .selectable, .timetable-img"))) {
      e.preventDefault();
    }
  });
})();
(() => {
  /* The phone's tab bar shrinks to its icons while you read down a page, and comes back as soon as you scroll up. */
  let last = window.scrollY, queued = false;
  window.addEventListener("scroll", () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => {
      queued = false;
      const y = window.scrollY, nav = document.getElementById("nav");
      if (y < 60 || y < last - 8) nav.classList.remove("compact");
      else if (y > last + 8 && y > 120) nav.classList.add("compact");
      if (Math.abs(y - last) > 8 || y < 60) last = y;
    });
  }, { passive: true });
})();
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (prefs.theme === "auto") applyPrefs(); });
document.addEventListener("visibilitychange", () => { if (!document.hidden && Date.now() - app.loadedAt > REFRESH_MS / 2) refresh(); });
window.addEventListener("pageshow", (e) => { if (e.persisted && Date.now() - app.loadedAt > REFRESH_MS / 2) refresh(); });
window.addEventListener("online", () => refresh());
setInterval(() => { if (!document.hidden && !app.sheet) refresh(); }, REFRESH_MS);
if ("serviceWorker" in navigator) {
  /* The app opens from the files the phone keeps (sw.js). A new version brings a new worker; once it takes over, the
     app reloads once to show it: at once if nothing is being typed or shown in a sheet, else when you leave the app.
     The first worker ever taking over is no new version: nothing to reload. */
  let hadWorker = Boolean(navigator.serviceWorker.controller);
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (!hadWorker) { hadWorker = true; return; }
    if (document.hidden || (!typing() && !app.sheet)) reloadOnce();
    else document.addEventListener("visibilitychange", () => { if (document.hidden) reloadOnce(); });
  });
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
({ name: app.tab, arg: app.arg } = parseHash());
app.lastArg = app.arg;
refresh();                                            // the PC at once; what this device keeps, read alongside
const keptAtOnce = (name) => Promise.race([keptPicture(name), new Promise((done) => setTimeout(done, STORE_WAIT))]);
Promise.all([store.get("prefs", STORE_WAIT), store.get("seenUpdates", STORE_WAIT), store.get(SAVED_KEY, STORE_WAIT),
  store.get("readUpdates", STORE_WAIT), keptAtOnce("photo"), keptAtOnce("timetable")])
  .then(([savedPrefs, seen, saved, readOnes]) => {
    if (Array.isArray(readOnes)) app.readIds = new Set(readOnes.filter((x) => typeof x === "string"));
    opening.stored = performance.now();
    if (savedPrefs) { prefs = loadPrefs(savedPrefs); applyPrefs(); }
    else store.read("prefs").then((late) => {        // slower than STORE_WAIT: still taken, unless changed meanwhile
      if (late && !prefsChanged) { prefs = loadPrefs(late); applyPrefs(); render(); }
    });
    app.seenAt = Number(seen) || 0;
    if (!app.seenAt) {
      // none in time: "now" for this visit only; written only once the store has truly answered it has none (a slow
      // answer must never mark everything since your last look as read)
      app.seenAt = Date.now() / 1000;
      store.read("seenUpdates").then((late) => {
        if (app.seenMarked) return;                  // marked read meanwhile: that is the newer answer, already kept
        if (Number(late)) { app.seenAt = Number(late); render(); }
        else if (late === undefined) store.set("seenUpdates", app.seenAt);
      });
    }
    store.read(LEGACY_DONE).then((done) => {
      legacyWiped = done === true;
      document.addEventListener("visibilitychange", wipeLegacy);
    });
    loadSaved(saved);                                 // (opening on Updates marks nothing read either)                                 // the last screens seen: on the screen at once ...
    if (app.data && app.paired) saveScreens();        // fresh data came first: kept now, merged with the rest
    booted = true;
    render();                                         // ... and the fresh data replaces them as it arrives
    // the timetable picture made ready meanwhile, so its button opens it at once (one small question when unchanged)
    setTimeout(() => { if (app.paired !== false && !document.hidden) freshPicture("timetable", "/api/timetable.png").catch(() => null); }, 2500);
    if (opening.fresh) reportOpening(opening.fresh);  // the fresh data came first: told now
  });
