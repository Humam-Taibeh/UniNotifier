"""
The registration helper's browser driver against a made-up copy of the portal's registration page, in a real browser:
a plain course, a course with a lecture and a lab (the lab and the lecture each open from a button inside the course's
row), a lecture whose sections the portal fails to show (its spinner stays on for good), and a course with a lecture
only. It reads their sections, stages sections (the made-up page stages them in its schedule table, nothing else), drops a
course, confirms the schedule with a made-up password and throws staged changes away, and fails on anything that does
not come out as the portal's own page would give it.

The offline test suite cannot start a browser (its guard forbids it), so run this before committing a change to
`regdriver.py`:

    .venv\\Scripts\\python -m uninotifier.tools.driver_smoke

Nothing of yours is read and no portal is contacted: the page is built in the browser from the text below, which copies
the shape of the real page (read from the live one: the toggler, the small table under the row, the spinner).
"""

import sys
import time

PAGE = """<!DOCTYPE html><html><body>
<div id="spinner" class="ui-dialog" style="display:none"><i class="fa fa-spin ajax-loader">...</i></div>
<table id="contents:toRegCourses"><tbody id="contents:toRegCourses_data"></tbody></table>
<table id="contents:coursesTable"><tbody id="contents:coursesTable_data"></tbody></table>
<div class="ui-datatable-header"><label id="head"></label><label id="title"></label></div>
<table id="contents:sectionsTable"><tbody id="contents:sectionsTable_data"></tbody></table>
<button id="choose" type="button">__CHOOSE__</button>
<button id="confirm" type="button">__CONFIRM__</button>
<div class="ui-growl"><div class="ui-growl-message" id="said" style="display:none"></div></div>
<div id="sure" class="ui-dialog" style="display:none"><span>هل انت متأكد من انك تريد ازالتها</span>
  <button type="button">لا</button><button type="button" id="drop-yes">نعم</button></div>
<div id="password" class="ui-dialog" style="display:none"><input type="password" id="secret">
  <button type="button" id="confirm-yes">نعم</button></div>
<script>(function () {
const COURSES = [
  {code: "0130110", name: "Plain", hours: 3, plain: true,
   sections: [["1", "[ 09:30_11:00 ] ح (و) ث (و)", "9101", "T", "نظري", "مفتوحة", "5"]]},
  {code: "0135444", name: "Models", hours: 3, multi: true, main: "Models", sub: "Models-lab",
   mainSections: [["1", "[ 15:30_17:00 ] ح (و) ث (و)", "9104", "T", "نظري", "100091 : يجب تسجيل احدى شعب الانشطة الفرعية التالية عملي - Section : 1", "8"],
                  ["2", "[ 08:00_09:30 ] ن (و) ر (و)", "9136", "T", "نظري", "100091 : يجب تسجيل احدى شعب الانشطة الفرعية التالية عملي - Section : 2", "12"]],
   subSections: [["1", "[ 20:00_22:00 ] خ (و)", "60", "T", "عملي", "مفتوحة", "8"],
                 ["2", "[ 20:00_22:00 ] خ (و)", "60", "T", "عملي", "مفتوحة", "12"]]},
  {code: "0135445", name: "Held", hours: 3, multi: true, main: "Held", sub: "Held-lab", stuck: "Held",
   mainSections: [["1", "[ 09:30_11:00 ] ح (و) ث (و)", "9136", "T", "نظري", "مفتوحة", "0"]],
   subSections: [["1", "[ 21:00_23:00 ] ن (و)", "60", "T", "عملي", "مفتوحة", "1"]]},
  {code: "0135448", name: "LabStuck", hours: 3, multi: true, main: "LabStuck", sub: "LabStuck-lab", stuckSub: true,
   mainSections: [["1", "[ 14:00_15:30 ] ح (و) ث (و)", "9105", "T", "نظري", "مفتوحة", "4"]],
   subSections: [["1", "[ 20:00_22:00 ] خ (و)", "60", "T", "عملي", "مفتوحة", "4"]]},
  {code: "0135447", name: "Quiet", hours: 3, multi: true, main: "Quiet", sub: null, quiet: true,
   mainSections: [["1", "[ 12:30_14:00 ] ح (و) ث (و)", "9103", "T", "نظري", "مفتوحة", "4"]], subSections: []},
  {code: "0135446", name: "Only", hours: 3, multi: true, main: "Only", sub: null,
   mainSections: [["1", "[ 11:00_12:30 ] ح (و) ث (و)", "9102", "T", "نظري", "مفتوحة", "4"]], subSections: []},
];
const cells = (list) => list.map(c => "<td>" + c + "</td>").join("");
// the schedule table as the portal holds it: one confirmed course; a reload shows it again, nothing staged kept
function scheduled(values) {
  const row = document.createElement("tr");
  row.innerHTML = cells(values.concat('<button type="button">حذف</button>'));
  row.lastElementChild.firstElementChild.onclick = () => {
    window.dropping = row;
    document.getElementById("sure").style.display = "block";
  };
  document.getElementById("contents:toRegCourses_data").appendChild(row);
}
document.getElementById("drop-yes").onclick = () => {
  window.dropping.remove();
  document.getElementById("sure").style.display = "none";
};
document.getElementById("confirm").onclick = () => { document.getElementById("password").style.display = "block"; };
document.getElementById("confirm-yes").onclick = () => {
  const said = document.getElementById("said");
  const right = document.getElementById("secret").value === "__PASSWORD__";
  setTimeout(() => {
    said.textContent = right ? "__SUCCESS__" : "كلمة المرور غير صحيحة";
    said.style.display = "block";
    document.getElementById("password").style.display = "none";
    if (right) for (const tr of document.querySelectorAll('[id="contents:toRegCourses_data"] tr'))
      tr.children[8].textContent = "مثبتة";
  }, 900);
};
function sectionsOf(rows, name) {
  document.getElementById("head").textContent = "__TITLE__ - ";
  document.getElementById("title").textContent = name;
  document.getElementById("contents:sectionsTable_data").innerHTML = rows.map(r =>
    "<tr>" + cells(['<input type="radio" name="s">'].concat(r)) + "</tr>").join("");
  for (const tr of document.querySelectorAll('[id="contents:sectionsTable_data"] tr'))
    tr.firstElementChild.onclick = () => { tr.querySelector("input").checked = true; window.picked = tr; };
}
function ajax(done, name, stuck) {
  const spin = document.getElementById("spinner");
  if (name === "quiet") return;                         // the portal answers nothing and shows no spinner
  spin.style.display = "block";
  if (stuck) return;                                    // the portal failed: the spinner never goes
  setTimeout(() => { done(); spin.style.display = "none"; }, 900);
}
function build() {
  const body = document.getElementById("contents:coursesTable_data");
  body.innerHTML = "";
  COURSES.forEach((c, i) => {
    const tr = document.createElement("tr");
    tr.setAttribute("data-ri", i);
    const head = [c.code, c.name, c.hours, "College", "---", "Group", "---"];
    if (c.plain) {
      tr.innerHTML = cells(head) + '<td><button type="button">عرض الشعب</button></td>';
      tr.lastElementChild.firstElementChild.onclick = () => ajax(() => sectionsOf(c.sections, c.name), c.name, false);
    } else {
      tr.innerHTML = cells(head.slice(0, 6)) + '<td><div class="ui-row-toggler ui-icon" role="button" aria-expanded="false" tabindex="0" style="display:inline-block;width:16px;height:16px"></div></td><td>هذا المقرر يحتوي على اكثر من نشاط</td>';
      const t = tr.querySelector(".ui-row-toggler");
      t.onclick = () => {
        const open = t.getAttribute("aria-expanded") === "true";
        t.setAttribute("aria-expanded", open ? "false" : "true");
        if (open) { tr.nextElementSibling.remove(); return; }
        const inner = document.createElement("tr");
        inner.className = "ui-expanded-row-content";
        const part = (name, kind, rows, stuck) => '<tr>' + cells([name, kind === "main" ? 3 : 0, "College", kind === "main" ? "نشاط رئيسي" : "نشاط فرعي"]) +
          '<td><button type="button" data-kind="' + kind + '">عرض الشعب</button></td></tr>';
        inner.innerHTML = '<td colspan="8"><table><tbody><tr><td>ملاحطة : يجب عليك تسجيل كافة انشطة المقرر</td></tr></tbody></table>' +
          '<div><table><tbody id="contents:coursesTable:' + i + ':crsActivitiesTable_data">' +
          (c.sub ? part(c.sub, "sub") : "") + part(c.main, "main") + '</tbody></table></div></td>';
        tr.after(inner);
        inner.querySelectorAll("button").forEach(b => b.onclick = () => {
          const main = b.getAttribute("data-kind") === "main";
          ajax(() => sectionsOf(main ? c.mainSections : c.subSections, main ? c.main : c.sub), c.quiet ? "quiet" : "", main ? c.stuck : c.stuckSub);
        });
      };
    }
    body.appendChild(tr);
  });
}
document.getElementById("choose").onclick = () => {
  if (!window.picked) return;
  const cells0 = [...window.picked.querySelectorAll("td")].map(td => td.innerText);
  const title = document.getElementById("title").textContent;
  const c = COURSES.find(c => title === c.name || title === c.sub);
  const sub = c.sub && title === c.sub;
  scheduled([c.code, sub ? c.sub : c.name, sub ? 0 : c.hours, cells0[1], cells0[2], cells0[3], cells0[5], "College", "غير مثبتة"]);
};
build();
scheduled(["0130999", "Before", 3, "1", "[ 08:00_09:30 ] ح (و)", "9100", "نظري", "College", "مثبتة"]);
})();
</script></body></html>"""


PASSWORD = "made-up"
HELD = ("0130999", "1", "نظري", True)                # the course the made-up student holds already


def _page() -> str:
    from uninotifier import regdriver
    return (PAGE.replace("__CHOOSE__", regdriver.CHOOSE).replace("__TITLE__", regdriver.SECTIONS_TITLE)
            .replace("__CONFIRM__", regdriver.CONFIRM).replace("__SUCCESS__", regdriver.SUCCESS).replace("__PASSWORD__", PASSWORD))


def _changes(driver, page, plain, problems: list) -> None:
    """Drop, confirm and discard: the three that decide what the student is registered in."""
    from uninotifier import regdriver

    def held() -> list:
        return [(r.code, r.confirmed) for r in driver.schedule()]

    def fresh_page() -> None:
        page.set_content(_page())

    fresh_page()
    for name, call in (("drop", lambda d: d.remove("0130999")), ("confirm", lambda d: d.confirm(PASSWORD))):
        try:
            call(regdriver.Driver(page, None, armed=False))
            problems.append(f"an unarmed driver could {name}")
        except regdriver.NotArmed:
            pass
    _expect(problems, "the schedule before", held(), [("0130999", True)])

    driver.add("0130110", plain[0])
    driver.remove("0130999")
    _expect(problems, "a held course dropped, the staged one kept", held(), [("0130110", False)])
    try:
        driver.remove("0130999")
        problems.append("dropping a course that is not in the schedule did not say so")
    except regdriver.RegistrationRefused:
        pass

    said = driver.confirm("not the password")
    _expect(problems, "a refused password is told", regdriver.SUCCESS in said, False)
    _expect(problems, "nothing is confirmed by it", held(), [("0130110", False)])
    said = driver.confirm(PASSWORD)
    _expect(problems, "the confirmation is told", regdriver.SUCCESS in said, True)
    _expect(problems, "the schedule is confirmed", held(), [("0130110", True)])

    fresh_page()
    driver.add("0130110", plain[0])
    driver.remove("0130999")
    driver.discard()                                              # leaves the page and comes back: a reload
    _expect(problems, "everything staged is thrown away", held(), [("0130999", True)])


def _expect(problems: list, label: str, got, want) -> None:
    if got != want:
        problems.append(f"{label}: got {got!r}, wanted {want!r}")


def main() -> int:
    from playwright.sync_api import sync_playwright

    from uninotifier import portal, regdriver
    from uninotifier import regsections as rs

    problems: list = []
    kept = (regdriver.ACTION_GAP, regdriver.PART_WAIT, regdriver.time.sleep)
    real_sleep = time.sleep
    regdriver.ACTION_GAP = 0.0
    regdriver.time.sleep = lambda s: real_sleep(min(s, 1.2))        # the page answers in 0.9 s: the waits can be short
    regdriver.PART_WAIT = 4

    class Driver(regdriver.Driver):
        recovered = 0

        def _recover(self) -> None:                                  # the real one opens the portal: here, a fresh page
            Driver.recovered += 1
            self.reset()
            self.page.set_content(_page())

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            # no request leaves this PC: discard() opens the registration page, which is answered with the made-up one
            page.route("**/*", lambda route: route.abort())
            page.route(portal.SITE + regdriver.REGISTRATION_PATH,
                       lambda route: route.fulfill(body=_page(), content_type="text/html; charset=utf-8"))
            page.set_content(_page())
            driver = Driver(page, None, armed=True)
            rows = driver._rows(regdriver.COURSES)
            courses = [rs.parse_course(r["cells"], r["button"]) for r in rows]
            courses = [c for c in courses if c]
            _expect(problems, "the list", [(c.code, c.has_sections, c.multi_activity) for c in courses],
                    [("0130110", True, False), ("0135444", False, True), ("0135445", False, True), ("0135448", False, True),
                     ("0135447", False, True), ("0135446", False, True)])

            plain = driver.sections("0130110")
            _expect(problems, "a plain course", [(s.number, s.activity) for s in plain], [("1", "نظري")])

            both = driver.sections("0135444", multi=True)
            _expect(problems, "a lecture and a lab", sorted((s.activity, s.number, s.is_open) for s in both),
                    [("عملي", "1", True), ("عملي", "2", True), ("نظري", "1", True), ("نظري", "2", True)])
            _expect(problems, "the lecture's labs", {s.number: s.parts for s in both if s.activity == "نظري"},
                    {"1": (("عملي", "1"),), "2": (("عملي", "2"),)})
            _expect(problems, "nothing is incomplete", driver.incomplete, set())
            again = driver.sections("0135444", multi=True)                # the row is open already: not closed by a second press
            _expect(problems, "a second read", len(again), 4)

            only = driver.sections("0135446", multi=True)
            _expect(problems, "a course with a lecture only", [(s.activity, s.number) for s in only], [("نظري", "1")])
            _expect(problems, "still complete", driver.incomplete, set())

            held = driver.sections("0135445", multi=True)                 # the lecture's request fails: a spinner for good
            _expect(problems, "a part the portal does not show", held, [])
            _expect(problems, "the course is incomplete", driver.incomplete, {"0135445"})
            _expect(problems, "the page was opened again", Driver.recovered, 1)
            labless = driver.sections("0135448", multi=True)              # the lecture shows, the lab never does: not 'no lab'
            _expect(problems, "a lab that never shows", labless, [])
            _expect(problems, "the course is incomplete, not lecture-only", "0135448" in driver.incomplete, True)
            _expect(problems, "a second page opening", Driver.recovered, 2)
            driver.sections("0135448", multi=True)
            driver.sections("0135445", multi=True)
            _expect(problems, "a part that failed is not asked again", Driver.recovered, 2)
            quiet = driver.sections("0135447", multi=True)                # no spinner, and the table does not change
            _expect(problems, "a part that never answers", quiet, [])
            _expect(problems, "that course is incomplete", driver.incomplete, {"0135445", "0135447", "0135448"})
            after = driver.sections("0135444", multi=True)
            _expect(problems, "reading goes on after that", len(after), 4)

            # staging: the lecture and its lab, each from its own part of the row
            lecture = next(s for s in both if s.activity == "نظري" and s.number == "1")
            lab = next(s for s in both if s.activity == "عملي" and s.number == "1")
            staged = driver.add("0135444", lecture)
            staged = driver.add("0135444", lab)
            _expect(problems, "the staged rows", [(r.code, r.section, r.activity, r.confirmed) for r in staged],
                    [HELD, ("0135444", "1", "نظري", False), ("0135444", "1", "عملي", False)])
            # a driver that never read the sections finds the part by looking in each
            page.set_content(_page())
            fresh = Driver(page, None, armed=True)
            staged = fresh.add("0135444", next(s for s in both if s.activity == "عملي" and s.number == "2"))
            _expect(problems, "a part found by looking", [(r.section, r.activity) for r in staged if not r.confirmed],
                    [("2", "عملي")])
            try:
                fresh.add("0130110", plain[0])
            except Exception as e:
                problems.append(f"a plain course after a multi one: {type(e).__name__}: {e}")
            try:
                Driver(page, None, armed=False).add("0130110", plain[0])
                problems.append("an unarmed driver staged a section")
            except regdriver.NotArmed:
                pass
            _changes(driver, page, plain, problems)
        finally:
            browser.close()
            regdriver.ACTION_GAP, regdriver.PART_WAIT, regdriver.time.sleep = kept
    for p_ in problems:
        print("PROBLEM:", p_)
    print("driver smoke: " + ("FAILED" if problems else "ok"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
