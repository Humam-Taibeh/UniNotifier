// Register for me: the Schedule tab (the weeks to pick from, each change in words, and the one bar that registers
// the week picked). The rest is in 90-register.js.
"use strict";

function regWhen(side) {
  /* One side of a change in words: "Section 2 · Mon (activity), Wed 11:00–12:30". */
  const days = REG_DAYS[prefs.lang] || REG_DAYS.en;
  const comma = prefs.lang === "ar" ? "، " : ", ";
  const times = (side.slots || []).map((s) => s.days.map(([d, held]) => (days[d] || d) + (regHeldTag(held) ? ` (${regHeldTag(held)})` : "")).join(comma)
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
  const online = (e) => (regHeldTag(e.held) ? h("span", { class: "wk-online", text: regHeldTag(e.held) })
    : e.lab ? h("span", { class: "wk-online", text: t("regLabWord") }) : null);
  // a long course name in at most three lines (the list under the week has it whole), so no cell towers over the rest
  const name = (e, tag) => h(tag || "span", { class: "wk-name", title: regName(e.code, e.name), text: regName(e.code, e.name) });
  const cell = (d, b) => {
    const shown = at(view === "now" ? o.now : o.new, d, b);
    const gone = view === "diff" ? at(o.now, d, b).filter((e) => !newIds.has(regEntryId(e))) : [];
    if (!shown.length && !gone.length) return h("td", { class: "none", text: "·" });
    if (!shown.length) return h("td", { class: "wk-gone", dir: "auto" }, name(gone[0], "s"), h("span", { class: "wk-note", text: t("regLeaves") }));
    const e = shown[0];
    const changed = view === "now" ? !newIds.has(regEntryId(e)) : !nowIds.has(regEntryId(e));
    if (!changed) return h("td", { dir: "auto" }, name(e), online(e));
    const was = gone[0];
    const note = view === "now" ? t("regLeaves") : !was ? t("regNew")
      : t("regWas", { x: was.code === e.code ? t("regSection", { s: was.section }) : regName(was.code, was.name) });
    return h("td", { class: view === "now" ? "wk-gone" : "wk-new", dir: "auto" }, name(e), online(e), h("span", { class: "wk-note", dir: "auto", text: note }));
  };
  return h("div", { class: "week-wrap" }, h("table", { class: "week-table compare" },
    h("thead", {}, h("tr", {}, h("th", {}), cols.map((d) => h("th", { text: days[d] || d })))),
    h("tbody", {}, blocks.map((b) => h("tr", {}, h("th", { class: "time", dir: "ltr", text: `${regMin(b[0])}–${regMin(b[1])}` }), cols.map((d) => cell(d, b)))))));
}

function regWeekLine(o) {
  /* The new week in one line, under its name in the list: "3 hrs · 2 days on campus · 9:30–14:00". */
  const s = o.stats.new;
  const span = s.first === null || s.first === undefined ? "" : `\u2066${regMin(s.first)}–${regMin(s.last)}\u2069`;
  return [hours(s.hours), t("regOnCampus", { x: countOf(s.days, "day") }), span].filter(Boolean).join(" · ");
}

function regDeltas(o) {
  /* What the new week does to your totals, only those that change: "Days on campus 2 → 1". */
  const a = o.stats.now, b = o.stats.new;
  const moved = [["regStatHours", a.hours, b.hours, String], ["regStatDays", a.days, b.days, String],
    ["regStatStart", a.first, b.first, regMin], ["regStatEnd", a.last, b.last, regMin]].filter(([, x, y]) => x !== y);
  return moved.length ? h("div", { class: "reg-deltas" }, moved.map(([k, x, y, f]) => h("span", { class: "reg-delta" },
    h("span", { text: t(k) }), h("strong", { dir: "ltr", text: `${f(x)} → ${f(y)}` })))) : null;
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

const regIsNew = (o) => !!(o.now && o.new && o.stats && o.changes);     // an older version saved its looks without them
// the same week keeps its key from one look to the next; the week you build can be the same as an offered one, so
// it is told apart, or the two would open and close together
const regKey = (o, i) => (o.custom ? "c|" : "") + (o.key || "#" + i);

function regTitle(o, i) {
  const n = (o.changes || []).length;
  return o.custom ? (n > 1 ? t("regYourWeek") : t("regYourChoice", { x: regLabel(o) })) : t("regOption", { n: i + 1 });
}

function regPicked(list) {
  /* The week picked in Schedule: the one you tapped while it is still offered, else the one you are building, else the
     first that changes something. */
  const fresh = list.filter(([o]) => regIsNew(o));
  return fresh.find(([o, i]) => regKey(o, i) === reg.pick) || fresh.find(([o]) => o.custom) || fresh.find(([o]) => !o.same && !o.gone)
    || fresh.find(([o]) => !o.gone) || null;                 // dropping a course for good is never picked for you
}

function regPick(key) {
  /* Open one week (the one open before folds): it pours in where it is, and comes into view when it is out of it. */
  const before = document.querySelector(".reg-pick.on");
  const was = before ? { key: before.dataset.key, height: before.offsetHeight } : null;
  reg.pick = key;
  render();
  whenDrawn(() => {
    const el = [...document.querySelectorAll(".reg-pick")].find((x) => x.dataset.key === key);
    if (!el) return;
    const head0 = el.querySelector(".reg-pick-head");
    if (head0) head0.focus({ preventScroll: true });          // the list was drawn again: the keyboard stays on the week
    const top = el.getBoundingClientRect().top;
    if (top < 90 || top > innerHeight * 0.55) el.scrollIntoView({ block: "start", behavior: lessMotion() ? "auto" : "smooth" });
    if (lessMotion()) return;
    const head = el.querySelector(".reg-pick-head"), body = el.querySelector(".reg-pick-body");
    if (head && body) {
      el.style.overflow = "hidden";
      const grow = el.animate([{ height: head.offsetHeight + "px" }, { height: el.offsetHeight + "px" }], { duration: 460, easing: "cubic-bezier(.16, 1, .3, 1)" });
      grow.onfinish = grow.oncancel = () => { el.style.overflow = ""; };
      [...body.children].forEach((part, n) => part.animate([{ opacity: 0, transform: "translateY(-10px)" }, { opacity: 1, transform: "none" }],
        { duration: 400, delay: 40 + Math.min(n * 45, 270), easing: "cubic-bezier(.16, 1, .3, 1)", fill: "backwards" }));
    }
    const old = was && was.key !== key ? [...document.querySelectorAll(".reg-pick")].find((x) => x.dataset.key === was.key) : null;
    if (old && old.offsetHeight < was.height) {
      old.style.overflow = "hidden";
      const fold = old.animate([{ height: was.height + "px" }, { height: old.offsetHeight + "px" }], { duration: 320, easing: "cubic-bezier(.4, 0, .2, 1)" });
      fold.onfinish = fold.oncancel = () => { old.style.overflow = ""; };
    }
  });
}

function regOptionCard(o, i, on) {
  /* One week in the list: its name, how many changes, the new week in a line, and what to know before picking it
     (it waits for a seat, it breaks a rule). Picked, it opens: what it does to your totals, the week (now / new /
     changes), each change in words and the rules it keeps or breaks. Its button is the one at the foot of the list. */
  if (!regIsNew(o)) return regOptionCardOld(o, i);
  const key = regKey(o, i), n = o.changes.length;
  const view = o.same ? "new" : (reg.view[key] || "diff");
  const tags = [o.gone ? h("span", { class: "reg-seat shut", text: t("regGoneTag") }) : null,
    o.waits ? h("span", { class: "reg-seat full", text: t("regWaitsTag") }) : null,
    o.gives_up.length ? h("span", { class: "reg-seat shut", text: t("regBreaksTag") }) : null,
    o.short ? h("span", { class: "reg-seat shut", text: t("regAddFirst") }) : null].filter(Boolean);
  return card({ class: "card reg-option reg-pick" + (on ? " on" : "") + (o.custom ? " custom" : ""), "data-key": key },
    // a disclosure: the head says whether the week is open, and opening one closes the one open before
    h("button", { type: "button", class: "reg-pick-head", "aria-expanded": String(!!on), onClick: () => { if (!on) regPick(key); } },
      h("span", { class: "reg-radio", "aria-hidden": "true" }),
      h("span", { class: "reg-pick-text" },
        h("span", { class: "reg-pick-name" }, h("strong", { dir: "auto", text: regTitle(o, i) }),
          h("span", { class: "reg-seat" + (o.same ? "" : " open"), text: o.same ? t("regSame") : n === 1 ? t("regOneChange") : t("regNChanges", { n }) })),
        h("span", { class: "muted small", dir: "auto", text: regWeekLine(o) }),
        tags.length ? h("span", { class: "reg-pick-tags" }, tags) : null)),
    on ? h("div", { class: "reg-pick-body" },
      regGoneNote(o),
      o.waits ? h("p", { class: "reg-waits", text: t(regPartNow(o) ? "regWaitsPart" : Array.isArray(o.at_once) ? "regWaitsNote" : "regWaitsMaybe") }) : null,
      o.asked ? h("p", { class: "reg-waits", dir: "auto", text: t("regFewer", { n: hours(o.hours), m: hours(o.asked) }) }) : null,
      o.same ? null : regDeltas(o),
      o.same ? null : segmented(t("regWhichWeek"), [["now", t("regViewNow")], ["new", t("regViewNew")], ["diff", t("regViewDiff")]], view,
        (v) => { reg.view[key] = v; render(); }),
      regCompareGrid(o, view),
      o.same ? null : regLegend(),
      o.same ? h("p", { class: "muted small", text: t("regNoChange") }) : regChangeList(o),
      o.gives_up.length ? h("ul", { class: "reg-rules broken" }, o.gives_up.map((x) => h("li", { dir: "auto", text: t("regBreaks", { x: regRuleWords(x) }) })))
        : h("p", { class: "reg-ok small" }, icon("check", 14), t("regRulesHold")),
      o.short ? h("p", { class: "reg-waits", text: t("regShort", { n: o.short }) }) : null) : null);
}

function regGoneNote(o) {
  /* A week that drops a course the portal's list does not show: said before anything else, it cannot be put back. */
  const names = o.gone && o.changes.filter((c) => c.kind === "drop" && (o.release || []).includes(c.code)).map((c) => regName(c.code, c.name));
  return names ? h("p", { class: "reg-waits", dir: "auto", text: t("regGoneWarn", { x: names.join(", ") }) }) : null;
}

function regActionBar(picked) {
  /* The one button of Schedule, kept in reach at the foot of the screen: the week picked, what it changes, and
     Register this one (Watch and swap when it waits for a seat). It only opens the sheet that asks once more. A week
     that changes nothing, or is short of hours, has nothing to press: no bar. */
  if (!picked) return null;
  const [o, i] = picked, n = o.changes.length;
  if (o.same || o.short) return null;
  const show = () => {
    const el = [...document.querySelectorAll(".reg-pick")].find((x) => x.dataset.key === regKey(o, i));
    if (el) el.scrollIntoView({ block: "start", behavior: lessMotion() ? "auto" : "smooth" });
  };
  return h("div", { class: "reg-save reg-go" },
    h("button", { type: "button", class: "reg-go-what", onClick: show },
      h("strong", { dir: "auto", text: regTitle(o, i) }),
      h("span", { class: "muted small", text: n === 1 ? t("regOneChange") : t("regNChanges", { n }) })),
    h("button", { type: "button", class: "btn primary", disabled: regBusy() || null,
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

function regScheduleTab(d) {
  const g = regDraft(d), look = d.look, kids = [];
  if (regReady(d)) {
    kids.push(regWeekEditor(d), regLookNotes(look));         // short of your hours, more than you chose, what to let go of
    // one list to pick from: the first weeks, then every other week that fits behind one button (each keeps its
    // number); the week picked opens, and the one button at the foot of the screen registers it
    const all = (look.options || []).map((o, i) => [o, i]), more = all.filter(([o]) => o.more && !o.custom);
    // folding the other weeks away keeps the one you picked among them, so the bar never swaps to a week you did not pick
    const shown = [...all.filter(([o]) => !o.more || o.custom), ...(reg.more ? more : more.filter(([o, i]) => regKey(o, i) === reg.pick))];
    const picked = regPicked(shown);
    if (shown.length) {
      kids.push(h("section", { class: "reg-list-group reg-picks" },
        h("div", { class: "reg-head" }, h("h2", { class: "reg-title", text: t("regPickTitle") }), infoButton("regChanges")),
        h("div", { class: "reg-pick-list" },
          shown.map(([o, i]) => regOptionCard(o, i, !!picked && picked[1] === i))),
        more.length ? h("button", { type: "button", class: "text-btn reg-more", "aria-expanded": String(!!reg.more),
          onClick: () => { reg.more = !reg.more; render(); }, text: reg.more ? t("regLessWeeks")
            : more.length === 1 ? t("regMoreOne") : t("regMoreWeeks", { n: more.length, x: countOf(more.length, "week") }) }, icon("down", 16)) : null),
      regActionBar(picked));
    }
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
  if (!look) kids.push(emptyCard(t(d.armed ? "regOnNoLook" : "regNoLookYet")));
  kids.push(regHistoryCard(d.history));
  return h("div", { class: "reg-body" }, kids);
}
