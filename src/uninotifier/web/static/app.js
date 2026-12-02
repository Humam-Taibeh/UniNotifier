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
    all: "All", messages: "Messages", moodle: "Moodle", notifications: "Notifications", open: "Open",
    inboxEmpty: "Nothing here yet. New files, posts and doctors' messages appear here as they arrive.",
    hoursLeftAfter: "hours left after this term", hoursLeft: "hours left",
    passed: "passed", thisTermShort: "this term", leftShort: "left",
    stillToTake: "Still to take", thisTermTitle: "This term", completes: "Done once this term is passed",
    retake: "Retake", failedBefore: "failed before", pickN: "pick {n} courses from", pickOne: "pick 1 course from",
    pickH: "pick {h} hrs from", hrs: "{h} hrs", hr: "1 hr", placementTitle: "Placement exams", placementDone: "all done",
    exempt: "exempt (passed the exam)", tookPassed: "took the course and passed it",
    takingNow: "taking the course this term", mustRetake: "failed the course: must retake",
    toTake: "the course is still to take",
    degreeMissing: "Open 📜 Transcript once in Slack, then your plan shows here.", readOn: "From the transcript read {x}",
    checkNow: "Check now", checking: "Checking now…", allRunning: "Everything is running",
    checkSub: "Looks at Moodle and the portal now, like /check. The result arrives in your chat.",
    checkStarted: "Checking now — the result arrives in your chat.", checkBusy: "A check is already running.",
    actionFailed: "That did not work. Try again, or use Slack.", saved: "Saved.",
    doesForYou: "Does it for you", devices: "Signed-in devices", seen: "Last seen {x}",
    autoCheckIn: "Auto check-in",
    autoCheckInSub: "Checks you in to your online lectures. It marks you Present whether or not you attend — turn it off for a lecture you will miss.",
    autoMarkDone: "Auto Mark as done", autoMarkDoneSub: "Ticks saved lecture files as done. Your instructor sees it.",
    midtermWatch: "Midterm Watch", midtermSub: "Looks at the exams site every 2 minutes for new marks.",
    tasks: "Tasks", tasksTitle: "Tasks & reminders", newReminder: "New reminder",
    reminderPlaceholder: "What should I remind you of?", campusDay: "Next campus day · {x}",
    beforeLecture: "Before the next lecture · {x}", pickTime: "Pick a time", add: "Set reminder",
    remindersTitle: "Your reminders", noReminders: "No reminders yet.", allTasksTitle: "All open tasks",
    snooze: "Remind me in an hour", delete: "Delete", deleteConfirm: "Delete this reminder?",
    reminderSet: "Reminder set for {x}.", deleted: "Deleted.", snoozed: "Moved one hour later.",
    writeFirst: "Write the reminder first.", pickFirst: "Pick when first.",
    week: "Week", weekTitle: "Week & absences", activity: "Activity", section: "Section {s}",
    noTimetable: "No timetable yet. With the portal login set, it is read by itself.",
    absencesTitle: "Absences", noAbsences: "No counted courses yet.", absOf: "{n} of {m}",
    abs_ok: "{n} left", abs_last: "one left", abs_limit: "none left: the next one deprives", abs_deprived: "over the limit",
    absMore: "One absence more", absLess: "One absence fewer", quickWeek: "Week & absences",
    finalsWatch: "Finals Watch", finalsSub: "Tells you the moment each final grade is published.",
    finalsTitle: "Finals Watch", finalsOn: "On · checks every {n} min", finalsOff: "Off · switch on in finals season",
    finalsWindow: "Switches on by itself {a} – {b}", finalsComplete: "Every grade of the term is out — paused by itself.",
    termGrades: "This term's grades", notPublished: "Not published yet", passedMark: "Passed",
    belowPass: "Below the {p} pass mark", gradesNotRead: "Not read yet — check your grades now.",
    checkGrades: "Check my grades now", checkGradesStarted: "Reading your grades — the result arrives in your chat (if the portal asks for a code, answer there).",
    planTitle: "Plan next term · {term}", planLeft: "{h} hrs left · {o} open now", planShort: "Only {h} hrs could be filled with open courses.",
    notYet: "Not yet ({n})", planNote: "Advice only — you register on the portal yourself.", planDone: "Nothing left to register — congratulations!",
    reason_prereq: "after {x}", reason_senior: "after 90 hrs passed, with the department head's approval",
    reason_military: "graduation term only", reason_status: "check its status on the portal",
    reason_if: "if you pass {x} this term", unknownPrereq: "a prerequisite is not on your plan — check it",
    kind_retake: "retake", kind_remedial: "remedial", kind_elective: "elective", approval: "needs approval",
    pushTitle: "Notifications", pushThisDevice: "Notifications on this device",
    pushOnSub: "On — everything the chat gets, even with the app closed.", pushOffSub: "Off on this device.",
    pushUnsupported: "This browser cannot get notifications.",
    pushHomeScreen: "On iPhone, notifications work in the app on your Home Screen: Share → Add to Home Screen, then open it from there.",
    pushBlocked: "Notifications are blocked for this app. Allow them in the phone's Settings → Notifications.",
    pushDenied: "Notifications were not allowed.", pushOnNow: "Notifications are on for this device.",
    pushOffNow: "Notifications are off for this device.", pushTest: "Send a test notification",
    pushTestSent: "Sent — it should arrive in a few seconds.", pushTestNone: "No device took it. Switch notifications on first.",
    pushKeyBroken: "Notifications cannot start: this PC's push key file cannot be read (data/web_push_key.pem).",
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
    all: "الكل", messages: "الرسائل", moodle: "Moodle", notifications: "الإشعارات", open: "افتح",
    inboxEmpty: "لسا ما في إشي. الملفات والمنشورات ورسائل الدكاترة بتطلع هون أول ما توصل.",
    hoursLeftAfter: "ساعة ضايلة بعد هالفصل", hoursLeft: "ساعة ضايلة",
    passed: "ناجح", thisTermShort: "هالفصل", leftShort: "ضايل",
    stillToTake: "ضايل تاخذ", thisTermTitle: "هالفصل", completes: "بيخلصوا لما تنجح هالفصل",
    retake: "إعادة", failedBefore: "راسب قبل", pickN: "اختار {n} مواد من", pickOne: "اختار مادة وحدة من",
    pickH: "اختار {h} ساعات من", hrs: "{h} ساعات", hr: "ساعة", placementTitle: "امتحانات المستوى", placementDone: "كلهم خالصين",
    exempt: "معفى (نجح بالامتحان)", tookPassed: "أخذ المادة ونجح فيها",
    takingNow: "بياخذ المادة هالفصل", mustRetake: "رسب بالمادة: لازم يعيدها",
    toTake: "المادة لسا ضايلة",
    degreeMissing: "افتح 📜 Transcript مرة وحدة بـ Slack، وبعدها خطتك بتطلع هون.", readOn: "من كشف العلامات يلي انقرأ {x}",
    checkNow: "افحص هسا", checking: "عم يفحص هسا…", allRunning: "كل إشي شغّال",
    checkSub: "بيفحص Moodle والبوابة هسا، زي /check. النتيجة بتوصلك عالشات.",
    checkStarted: "بلّش الفحص، والنتيجة بتوصلك عالشات.", checkBusy: "في فحص شغّال أصلاً.",
    actionFailed: "ما زبطت. جرّب كمان مرة، أو استخدم Slack.", saved: "انحفظ.",
    doesForYou: "بيعملها عنك", devices: "الأجهزة المربوطة", seen: "آخر مرة {x}",
    autoCheckIn: "تسجيل الحضور تلقائياً",
    autoCheckInSub: "بيسجّل حضورك بمحاضرات الأونلاين. بيحطك حاضر سواء حضرت أو لأ، فطفّيه لما تغيب عن محاضرة.",
    autoMarkDone: "Mark as done تلقائياً", autoMarkDoneSub: "بيعلّم ملفات المحاضرات المحفوظة إنها خالصة. الدكتور بيشوفها.",
    midtermWatch: "مراقبة علامات الميد", midtermSub: "بيطّلع على موقع الامتحانات كل دقيقتين عشان العلامات الجديدة.",
    tasks: "المهام", tasksTitle: "المهام والتذكيرات", newReminder: "تذكير جديد",
    reminderPlaceholder: "بشو بدك أذكّرك؟", campusDay: "يوم الدوام الجاي · {x}",
    beforeLecture: "قبل المحاضرة الجاية · {x}", pickTime: "اختار وقت", add: "حط التذكير",
    remindersTitle: "تذكيراتك", noReminders: "ما في تذكيرات لسا.", allTasksTitle: "كل المهام المفتوحة",
    snooze: "ذكّرني بعد ساعة", delete: "احذف", deleteConfirm: "أحذف هالتذكير؟",
    reminderSet: "انحط التذكير على {x}.", deleted: "انحذف.", snoozed: "تأجّل ساعة.",
    writeFirst: "اكتب التذكير أول.", pickFirst: "اختار الوقت أول.",
    week: "الأسبوع", weekTitle: "الأسبوع والغياب", activity: "نشاط", section: "شعبة {s}",
    noTimetable: "لسا ما في جدول. لما يكون باسورد البوابة محطوط، البوت بيقرأه لحاله.",
    absencesTitle: "الغياب", noAbsences: "لسا ما في مواد بينحسبلها غياب.", absOf: "{n} من {m}",
    abs_ok: "باقي {n}", abs_last: "باقي وحدة", abs_limit: "ما في ولا وحدة: الجاي بيحرمك", abs_deprived: "فوق الحد",
    absMore: "غياب زيادة", absLess: "غياب أقل", quickWeek: "الأسبوع والغياب",
    finalsWatch: "مراقبة علامات الفاينل", finalsSub: "بيحكيلك أول ما تنزل علامة أي فاينل.",
    finalsTitle: "مراقبة علامات الفاينل", finalsOn: "شغّالة · بتفحص كل {n} دقيقة", finalsOff: "مطفية · شغّلها بوقت الفاينلز",
    finalsWindow: "بتشتغل لحالها من {a} لـ {b}", finalsComplete: "نزلت كل علامات الفصل، فوقفت لحالها.",
    termGrades: "علامات هالفصل", notPublished: "لسا ما نزلت", passedMark: "ناجح",
    belowPass: "أقل من علامة النجاح {p}", gradesNotRead: "لسا ما انقرأت. افحص علاماتك هسا.",
    checkGrades: "افحص علاماتي هسا", checkGradesStarted: "عم بقرأ علاماتك، والنتيجة بتوصلك عالشات (وإذا البوابة طلبت كود، جاوب هناك).",
    planTitle: "خطة الفصل الجاي · {term}", planLeft: "باقي {h} ساعة · {o} مفتوحة هسا", planShort: "قدرت أعبّي {h} ساعة بس من المواد المفتوحة.",
    notYet: "لسا مش هلأ ({n})", planNote: "نصيحة بس، والتسجيل إنت بتعمله على البوابة.", planDone: "ما ضايلك إشي تسجّله، مبروك!",
    reason_prereq: "بعد {x}", reason_senior: "بعد ما تنجح 90 ساعة، وبموافقة رئيس القسم",
    reason_military: "بالفصل الأخير بس", reason_status: "شوف حالتها على البوابة",
    reason_if: "إذا نجحت بـ {x} هالفصل", unknownPrereq: "في متطلب سابق مش بخطتك، تأكد منه",
    kind_retake: "إعادة", kind_remedial: "استدراكي", kind_elective: "اختياري", approval: "بدها موافقة",
    pushTitle: "الإشعارات", pushThisDevice: "الإشعارات على هالجهاز",
    pushOnSub: "شغّالة: كل إشي بيوصل عالشات، حتى لو التطبيق مسكّر.", pushOffSub: "مطفية على هالجهاز.",
    pushUnsupported: "هالمتصفح ما بيقدر يستقبل إشعارات.",
    pushHomeScreen: "على الآيفون، الإشعارات بتشتغل بس بالتطبيق يلي على الشاشة الرئيسية: مشاركة ← إضافة للشاشة الرئيسية، وافتحه من هناك.",
    pushBlocked: "الإشعارات مسكّرة لهالتطبيق. افتحها من إعدادات التلفون ← الإشعارات.",
    pushDenied: "ما سمحت بالإشعارات.", pushOnNow: "الإشعارات صارت شغّالة على هالجهاز.",
    pushOffNow: "الإشعارات انطفت على هالجهاز.", pushTest: "ابعت إشعار تجريبي",
    pushTestSent: "انبعت، لازم يوصل خلال ثواني.", pushTestNone: "ما في جهاز استقبله. شغّل الإشعارات أول.",
    pushKeyBroken: "الإشعارات ما بتقدر تشتغل: ملف مفتاح الإشعارات على الكمبيوتر خربان (data/web_push_key.pem).",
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
  chat: ["M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"],
  check: ["M20 6L9 17l-5-5"],
  cross: ["M18 6L6 18", "M6 6l12 12"],
  out: ["M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6", "M15 3h6v6", "M10 14L21 3"],
  refresh: ["M21 12a9 9 0 1 1-3-6.7L21 8", "M21 3v5h-5"],
  tasks: ["M9 11l3 3L22 4", "M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"],
  trash: ["M3 6h18", "M8 6V4h8v2", "M19 6l-1 14H6L5 6"],
  week: ["M3 4h18v18H3z", "M16 2v4", "M8 2v4", "M3 10h18"],
  snooze: ["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M12 7v5l3 2", "M16 3h5v5"],
};

const TABS = ["today", "inbox", "tasks", "week", "grades", "degree", "settings"];
const PHONE_HIDDEN = ["tasks", "week"];                  // on the phone: reached from Today (its bar holds five)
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

let animating = false;                              // only a screen's first showing animates in

function enter(el, index) {
  if (!animating) return el;
  el.classList.add("enter");
  el.style.setProperty("--i", String(Math.min(index, 6)));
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

// A name in the language of the app: English on the English app, Arabic on the Arabic one. Only when the other is
// all there is (a course Moodle has never shown, with no English name yet) does it stand in.
function inLang(en, ar) {
  return prefs.lang === "ar" ? (ar || en || "") : (en || ar || "");
}

function courseName(item) {
  return inLang(item.course, item.course_ar);
}

function hours(n) {
  return Number(n) === 1 ? t("hr") : t("hrs", { h: n });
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

const app = { tab: "today", data: null, inbox: null, degree: null, settings: null, failed: {}, filter: "all", paired: null,
              error: false, loadedAt: 0, notice: "", busy: {}, changedAt: {}, seen: {}, prefetched: false, tasks: null, week: null, grades: null, plan: null, planHours: null,
              draft: { note: "", due: null, pick: false } };

function deviceName(agent) {
  const ua = String(agent || "");
  const system = /iPhone/.test(ua) ? "iPhone" : /iPad/.test(ua) ? "iPad" : /Android/.test(ua) ? "Android"
    : /Windows/.test(ua) ? "Windows" : /Mac OS X/.test(ua) ? "Mac" : "";
  const browser = /Edg\//.test(ua) ? "Edge" : /CriOS|Chrome\//.test(ua) ? "Chrome" : /Firefox|FxiOS/.test(ua) ? "Firefox"
    : /Safari\//.test(ua) ? "Safari" : "";
  return [system, browser].filter(Boolean).join(" · ") || ua.slice(0, 40) || "?";
}
const EXTRA = { inbox: "/api/inbox", degree: "/api/degree", settings: "/api/settings", tasks: "/api/tasks", week: "/api/week",
                grades: "/api/finals" };                          // a tab's own data, read when it is open
const MORE = { degree: [["plan", "/api/plan"]] };               // and what else that tab shows (optional: never blocks it)

async function post(path, payload) {
  const response = await fetch(path, { method: "POST", credentials: "same-origin",
    headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(payload || {}) });
  if (response.status === 401) { app.paired = false; render(); return { ok: false, status: 401, body: {} }; }
  let body = {};
  try { body = await response.json(); } catch (e) { body = {}; }
  return { ok: response.ok, status: response.status, body };
}

let noticeTimer = null;
function notify(text) {
  app.notice = text;
  showToast();                                      // only the toast: a full render would close the phone's keyboard
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { app.notice = ""; showToast(); }, 5000);
}

function showToast() {
  const main = document.getElementById("main");
  main.querySelectorAll(".toast").forEach((old) => old.remove());
  if (app.notice) main.append(h("div", { class: "toast", role: "status", "aria-live": "polite", text: app.notice }));
}

async function checkNow() {
  try {
    const answer = await post("/api/check");
    notify(answer.ok ? t("checkStarted") : answer.status === 409 ? t("checkBusy") : t("actionFailed"));
    if (answer.ok || answer.status === 409) refresh();          // the status pill says "Checking now…"
  } catch (e) {
    notify(t("offline"));
  }
}

async function flip(name, on) {
  if (app.busy[name]) return;                            // one change at a time per switch
  app.busy[name] = true;
  render();
  try {
    const answer = await post("/api/settings", { name, on });
    if (answer.ok) { app.settings = answer.body; notify(answer.body.note || t("saved")); }
    else notify(answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  } finally {
    app.busy[name] = false;
    render();
  }
}

async function api(path, options) {
  const response = await fetch(path, Object.assign({ credentials: "same-origin", headers: { Accept: "application/json" } }, options || {}));
  if (response.status === 401) { app.paired = false; return null; }
  if (!response.ok) throw new Error("HTTP " + response.status);
  app.paired = true;
  return response.json();
}

async function loadTab(tab) {
  /* One tab's own data (and what else it shows), all at once. Never throws. */
  const asked = Date.now();
  const jobs = [];
  if (EXTRA[tab]) {
    jobs.push(api(EXTRA[tab]).then((extra) => {
      if (!extra || (app.changedAt[tab] || 0) > asked) return;     // a change landed meanwhile: this answer is older
      app[tab] = extra;
      app.failed[tab] = false;
      if (tab === "tasks") forgetStaleChoice(extra);
    }).catch(() => { app.failed[tab] = true; }));
  }
  for (const [key, path] of MORE[tab] || []) {
    jobs.push(api(path).then((more) => { if (more) app[key] = more; }).catch(() => {}));
  }
  await Promise.all(jobs);
}

async function refresh() {
  const tab = app.tab;                                // the tab asked for, even if another is open when it answers
  try {
    const [data] = await Promise.all([api("/api/today"), loadTab(tab)]);
    if (data) { app.data = data; app.error = false; app.loadedAt = Date.now(); }
  } catch (e) {
    app.error = true;
  }
  if (typing()) app.stale = true;                   // never under someone's fingers: shown when they leave the field
  else render();
  if (!app.prefetched && app.paired) prefetch();
}

async function prefetch() {
  /* Every other screen, quietly, once: moving between screens then shows them at once. */
  app.prefetched = true;
  await Promise.all(Object.keys(EXTRA).filter((tab) => tab !== app.tab).map(loadTab));
}

function forgetStaleChoice(d) {
  const c = d.choices || {};
  const offered = [c.campus, c.lecture && c.lecture.at].filter(Boolean);
  if (!app.draft.pick && app.draft.due && !offered.includes(app.draft.due)) app.draft.due = null;    // that time has moved on
}

function typing() {
  const el = document.activeElement;
  return !!el && /^(INPUT|TEXTAREA)$/.test(el.tagName) && document.getElementById("main").contains(el);
}

// ------------------------------------------------------------------ views

function viewToday(d) {
  let i = 0;
  const parts = [];
  parts.push(enter(h("header", { class: "header" },
    h("div", {}, h("div", { class: "over", text: fmtDay(d.now) }), h("h1", { class: "display", text: greeting(d.now) })),
    h("div", { class: "actions-row" },
      h("button", { type: "button", class: "icon-btn", "aria-label": t("checkNow"), title: t("checkNow"), onClick: checkNow }, icon("refresh", 20)),
      h("a", { class: "icon-btn", href: "#settings", "aria-label": t("settings") }, icon("settings", 20)))), i++));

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
  parts.push(enter(h("a", { href: "#week", class: "quick-link" }, icon("week", 18), t("quickWeek")), i++));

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
        h("span", { class: "sub", dir: "auto", text: inLang(task.course, task.course_ar) })),
      h("span", { class: "end" + (urgent ? " urgent" : ""), text: end }));
  });
  parts.push(enter(h("section", { class: "section" },
    h("div", { class: "section-head" }, h("h3", { text: t("dueSoon") }),
      h("a", { href: "#tasks", class: "small-link", text: d.task_count > d.tasks.length ? `${t("allTasks")} (+${d.task_count - d.tasks.length})` : t("allTasks") })),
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

function fmtWhen(ts) {
  return new Intl.DateTimeFormat(prefs.lang === "ar" ? "ar-JO" : "en-GB",
    { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true }).format(new Date(ts * 1000));
}

function localInput(ts) {
  const d = new Date(ts * 1000), pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

async function reminderAction(payload, done) {
  try {
    const answer = await post("/api/reminders", payload);
    if (answer.ok) {
      if (answer.body.tasks) app.tasks = answer.body; else refresh();     // saved; the list follows
      notify(done);
      return true;
    }
    notify(answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  }
  return false;
}

async function addReminder() {
  const draft = app.draft;
  if (!draft.note.trim()) { notify(t("writeFirst")); return; }
  if (!draft.due) { notify(t("pickFirst")); return; }
  if (await reminderAction({ action: "add", note: draft.note, due: draft.due }, t("reminderSet", { x: fmtWhen(draft.due) }))) {
    app.draft = { note: "", due: null, pick: false };
    render();
  }
}

function choiceChip(label, due) {
  const chosen = app.draft.due === due && !app.draft.pick;
  return h("button", { type: "button", class: "chip-btn" + (chosen ? " on" : ""), "aria-pressed": String(chosen),
    onClick: () => { app.draft.due = due; app.draft.pick = false; render(); } }, label);
}

function viewTasks(d) {
  if (!d) return h("div", { class: "loading", "aria-live": "polite" }, h("span", { class: "spinner" }));
  const c = d.choices || {};
  const note = h("textarea", { class: "note-input", rows: 3, maxlength: d.note_limit, dir: "auto",
    placeholder: t("reminderPlaceholder"), "aria-label": t("newReminder") });
  note.value = app.draft.note;
  note.addEventListener("input", () => { app.draft.note = note.value; });
  const picker = h("input", { type: "datetime-local", class: "time-input", "aria-label": t("pickTime"), min: localInput(d.now + 60) });
  if (app.draft.pick && app.draft.due) picker.value = localInput(app.draft.due);
  picker.addEventListener("change", () => {
    const [day, time] = picker.value.split("T");          // read as local time, in every browser
    const [y, mo, d] = (day || "").split("-").map(Number), [hh, mm] = (time || "").split(":").map(Number);
    const at = new Date(y, mo - 1, d, hh, mm).getTime() / 1000;
    app.draft.due = Number.isFinite(at) ? at : null;
  });
  const chips = [c.campus ? choiceChip(t("campusDay", { x: fmtWhen(c.campus) }), c.campus) : null,
    c.lecture ? choiceChip(t("beforeLecture", { x: fmtWhen(c.lecture.at) }), c.lecture.at) : null,
    h("button", { type: "button", class: "chip-btn" + (app.draft.pick ? " on" : ""), "aria-pressed": String(app.draft.pick),
      onClick: () => { app.draft.pick = true; app.draft.due = null; render(); } }, t("pickTime"))];

  const reminderRows = d.reminders.map((r) => h("div", { class: "row" },
    h("div", { class: "row-tile" }, icon("bell", 18)),
    h("div", { class: "body" }, h("span", { class: "title", dir: "auto", text: r.note.split("\n")[0] }),
      h("span", { class: "sub", text: fmtWhen(r.due) })),
    h("div", { class: "actions-row" },
      h("button", { type: "button", class: "icon-btn small", "aria-label": t("snooze"), title: t("snooze"),
        onClick: () => reminderAction({ action: "snooze", id: r.id }, t("snoozed")) }, icon("snooze", 18)),
      h("button", { type: "button", class: "icon-btn small danger", "aria-label": t("delete"), title: t("delete"),
        onClick: () => { if (confirm(t("deleteConfirm"))) reminderAction({ action: "delete", id: r.id }, t("deleted")); } },
        icon("trash", 18)))));

  const taskRows = d.tasks.map((task) => {
    const seconds = task.due ? task.due - d.now : null;
    const urgent = task.late || (seconds !== null && seconds < 24 * 3600);
    const link = safeUrl(task.url);
    return h(link ? "a" : "div", { class: "row", href: link, target: link ? "_blank" : null, rel: link ? "noopener noreferrer" : null },
      h("div", { class: "row-tile" + (urgent ? " urgent" : " calm") }, icon(task.kind === "quiz" ? "clock" : "file", 20)),
      h("div", { class: "body" }, h("span", { class: "title", dir: "auto", text: task.name }),
        h("span", { class: "sub", dir: "auto", text: inLang(task.course, task.course_ar) })),
      h("span", { class: "end" + (urgent ? " urgent" : ""), text: task.late ? t("overdue") : seconds !== null ? fmtLeft(seconds)
        : task.opens ? t("opens", { x: fmtSpan(task.opens - d.now) }) : "" }));
  });

  return h("div", { class: "grid" },
    enter(h("header", { class: "header wide" }, h("h1", { class: "display", text: t("tasksTitle") })), 0),
    enter(h("section", { class: "card new-reminder" },
      h("h2", { class: "group-title", text: t("newReminder") }), note,
      h("div", { class: "chips" }, chips), app.draft.pick ? picker : null,
      h("button", { type: "button", class: "btn primary", onClick: addReminder }, icon("bell", 18), t("add"))), 1),
    enter(h("section", { class: "section" }, h("h2", { class: "group-title", text: t("remindersTitle") }),
      h("div", { class: "card list" }, reminderRows.length ? reminderRows : h("div", { class: "empty", text: t("noReminders") }))), 2),
    enter(h("section", { class: "section wide" }, h("h2", { class: "group-title", text: t("allTasksTitle") }),
      h("div", { class: "card list" }, taskRows.length ? taskRows : h("div", { class: "empty", text: t("noTasks") }))), 3));
}

function dayName(index) {
  return new Intl.DateTimeFormat(prefs.lang === "ar" ? "ar-JO" : "en-GB", { weekday: "long" })
    .format(new Date(2026, 10, 29 + index));                     // 29 Nov 2026 is a Sunday: the week starts there
}

function clock(hhmm) {
  const [hh, mm] = String(hhmm).split(":").map(Number);
  return fmtTime(new Date(2026, 0, 1, hh, mm).getTime() / 1000);
}

async function changeAbsence(course, delta) {
  if (app.busy["abs:" + course]) return;
  app.busy["abs:" + course] = true;
  render();
  try {
    const answer = await post("/api/absences", { course, delta });
    if (answer.ok) {
      app.changedAt.week = Date.now();
      if (answer.body.days) app.week = answer.body; else refresh();
      notify(t("saved"));
    } else notify(answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
    refresh();                                      // it may have been saved: show what the PC has, never guess
  } finally {
    app.busy["abs:" + course] = false;
    render();
  }
}

function absenceRow(a) {
  const dots = [];
  for (let n = 0; n < Math.max(a.allowed, a.count); n++) {
    dots.push(h("span", { class: "abs-dot" + (n < a.count ? (n < a.allowed ? " used" : " over") : "") }));
  }
  const busy = !!app.busy["abs:" + a.course];
  return h("div", { class: "row abs-row state-" + a.state },
    h("div", { class: "body" },
      h("span", { class: "title", dir: "auto", text: inLang(a.course, a.course_ar) }),
      h("div", { class: "abs-dots", role: "img", "aria-label": t("absOf", { n: a.count, m: a.allowed }) }, dots),
      h("span", { class: "sub abs-state", text: `${t("absOf", { n: a.count, m: a.allowed })} · ${t("abs_" + a.state, { n: a.left })}` })),
    h("div", { class: "actions-row" },
      h("button", { type: "button", class: "icon-btn small", "aria-label": t("absLess"), title: t("absLess"),
        disabled: busy || a.count === 0 || null, onClick: () => changeAbsence(a.course, -1) }, "−"),
      h("button", { type: "button", class: "icon-btn small", "aria-label": t("absMore"), title: t("absMore"),
        disabled: busy || null, onClick: () => changeAbsence(a.course, 1) }, "+")));
}

function viewWeek(d) {
  if (!d) return h("div", { class: "loading", "aria-live": "polite" }, h("span", { class: "spinner" }));
  const days = d.days.filter((day) => day.lectures.length);
  const dayCards = days.map((day, n) => enter(h("section", { class: "card day" + (day.today ? " today" : "") },
    h("div", { class: "day-head" }, h("span", { class: "day-name", text: dayName(d.days.indexOf(day)) }),
      day.today ? h("span", { class: "pill", text: t("today") }) : null),
    day.lectures.map((lec) => h("div", { class: "lecture mode-" + (/online/i.test(lec.mode) ? "online" : /activity/i.test(lec.mode) ? "activity" : "campus") },
      h("span", { class: "lec-time num", text: `${clock(lec.start)} – ${clock(lec.end)}` }),
      h("span", { class: "title", dir: "auto", text: inLang(lec.course, lec.course_ar) }),
      h("span", { class: "sub", text: [/online/i.test(lec.mode) ? t("online") : /activity/i.test(lec.mode) ? t("activity") : (lec.place || t("inPerson")),
        lec.section ? t("section", { s: lec.section }) : ""].filter(Boolean).join(" · ") })))), n + 1));
  return h("div", { class: "grid" },
    enter(h("header", { class: "header wide" }, h("h1", { class: "display", text: t("weekTitle") })), 0),
    days.length ? dayCards : enter(h("section", { class: "card empty wide", text: t("noTimetable") }), 1),
    enter(h("section", { class: "section wide" }, h("h2", { class: "group-title", text: t("absencesTitle") }),
      h("div", { class: "card list" }, d.attendance.length ? d.attendance.map(absenceRow)
        : h("div", { class: "empty", text: t("noAbsences") }))), days.length + 1));
}

async function checkGrades() {
  try {
    const answer = await post("/api/finals-check");
    notify(answer.ok ? t("checkGradesStarted") : answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  }
}

async function flipFinals(on) {
  await flip("FINALS_WATCH", on);
  refresh();                                            // the Grades screen shows the new state
}

function viewGrades(d, f) {
  const parts = [enter(h("header", { class: "header wide" }, h("h1", { class: "display", text: t("grades") })), 0),
    enter(gpaCard(d.gpa), 1)];
  if (f) {
    const busy = !!app.busy.FINALS_WATCH;
    const status = f.on ? t("finalsOn", { n: f.interval_minutes }) : t("finalsOff");
    const rows = (f.courses || []).map((c) => {
      const mark = c.mark === null || c.mark === undefined ? null : Number(c.mark);
      const passed = mark !== null && mark >= f.pass_mark;
      return h("div", { class: "row slim" },
        h("div", { class: "row-tile" + (mark === null ? " calm" : passed ? "" : " urgent") }, icon(mark === null ? "clock" : passed ? "check" : "cross", 18)),
        h("div", { class: "body" }, h("span", { class: "title", dir: "auto", text: inLang(c.name_en, c.name_ar) }),
          h("span", { class: "sub", text: mark === null ? t("notPublished") : passed ? t("passedMark") : t("belowPass", { p: f.pass_mark }) })),
        mark === null ? null : h("span", { class: "end num" + (passed ? "" : " urgent"), text: `${fmtNumber(mark, 0)} / 100` }));
    });
    parts.push(enter(h("section", { class: "card finals wide" },
      h("div", { class: "setting-line" },
        h("div", { class: "stat" }, h("span", { class: "name", text: t("finalsTitle") }), h("span", { class: "small", text: status })),
        h("button", { type: "button", class: "switch", role: "switch", "aria-checked": String(!!f.on), "aria-label": t("finalsWatch"),
          "aria-busy": busy ? "true" : null, disabled: busy || null, onClick: () => flipFinals(!f.on) }, h("span", {}))),
      f.window && f.window.from ? h("span", { class: "small", text: t("finalsWindow", { a: f.window.from, b: f.window.to }) }) : null,
      f.complete ? h("span", { class: "small", text: t("finalsComplete") }) : null,
      rows.length ? h("div", { class: "card list inner" },
        h("div", { class: "group-head" }, h("span", { class: "group-name", text: t("termGrades") }),
          h("span", { class: "small num", text: `${f.published} / ${f.total}` })), rows)
        : h("span", { class: "small", text: t("gradesNotRead") }),
      h("button", { type: "button", class: "btn", onClick: checkGrades }, icon("refresh", 18), t("checkGrades"))), 2));
  }
  return h("div", { class: "grid" }, parts);
}

function reasonText(e) {
  if (e.reason === "senior") return t("reason_senior");
  if (e.reason === "military") return t("reason_military");
  if (e.reason === "status") return t("reason_status");
  const waits = (e.waits || []).map((w) => inLang(w.name_en, w.name_ar)).filter(Boolean);
  const joined = waits.join(prefs.lang === "ar" ? " و" : " and ");
  if (e.state === "if") return waits.length ? t("reason_if", { x: joined }) : "";
  return waits.length ? t("reason_prereq", { x: joined }) : "";
}

function planEntryRow(e, open) {
  const notes = [hours(e.hours), e.kind !== "compulsory" && e.kind !== "retake" ? t("kind_" + e.kind) : "",
    e.approval ? t("approval") : "", e.state === "if" ? reasonText(e) : "",
    (e.unknown || []).length ? t("unknownPrereq") : ""].filter(Boolean);
  return h("div", { class: "row slim" },
    e.kind === "retake" ? h("span", { class: "tag", text: t("retake") }) : h("span", { class: "bullet" + (open ? " now" : ""), "aria-hidden": "true" }),
    h("div", { class: "body" }, h("span", { class: "title", dir: "auto", text: inLang(e.name_en, e.name_ar) }),
      h("span", { class: "sub", text: open ? notes.join(" · ") : reasonText(e) })));
}

function planSection(p) {
  if (!p || !p.available) return null;
  if (!p.left) return enter(h("section", { class: "card empty wide", text: t("planDone") }), 20);
  const offers = p.proposals || [];
  const chosen = offers.find((o) => o.hours === app.planHours) || offers[0];
  const byCode = Object.fromEntries(p.entries.map((e) => [e.code, e]));
  const held = p.entries.filter((e) => e.state === "blocked");
  return enter(h("section", { class: "card plan wide" },
    h("div", { class: "group-head" }, h("span", { class: "group-name", text: t("planTitle", { term: p.term }) }),
      h("span", { class: "small", text: t("planLeft", { h: p.left, o: p.open_hours }) })),
    offers.length ? h("div", { class: "chips" }, offers.map((o) => h("button", { type: "button", class: "chip-btn" + (o === chosen ? " on" : ""),
      "aria-pressed": String(o === chosen), onClick: () => { app.planHours = o.hours; render(); } }, hours(o.hours)))) : null,
    chosen ? h("div", {}, chosen.codes.map((code) => byCode[code] ? planEntryRow(byCode[code], true) : null),
      chosen.short ? h("span", { class: "small", text: t("planShort", { h: chosen.total }) }) : null) : null,
    held.length ? h("details", { class: "held" }, h("summary", { text: t("notYet", { n: held.length }) }),
      held.map((e) => planEntryRow(e, false))) : null,
    h("span", { class: "small", text: t("planNote") })), 20);
}

const FEED_ICON = { message: "chat", notification: "bell", moodle: "file", grade: "grades", reminder: "clock", other: "bell" };
const FEED_TILE = { message: "", notification: " urgent", moodle: " calm", grade: " urgent", reminder: "", other: " calm" };
const FILTERS = [["all", (e) => true], ["messages", (e) => e.kind === "message"],
                 ["moodle", (e) => e.kind === "moodle"], ["notifications", (e) => e.kind !== "message" && e.kind !== "moodle"]];

function viewInbox(d, now) {
  const pass = (FILTERS.find(([name]) => name === app.filter) || FILTERS[0])[1];
  const items = (d && Array.isArray(d.items) ? d.items : []).filter(pass);
  const cards = items.map((e, n) => {
    const link = safeUrl(e.url);
    return enter(h("article", { class: "card feed" },
      h("div", { class: "feed-head" },
        h("div", { class: "row-tile" + (FEED_TILE[e.kind] || "") }, icon(FEED_ICON[e.kind] || "bell", 20)),
        h("div", { class: "body" }, h("span", { class: "title", dir: "auto", text: e.title }),
          h("span", { class: "sub", text: fmtSpan(e.at - now) }))),
      e.text ? h("p", { class: "feed-text", dir: "auto", text: e.text }) : null,
      link ? h("a", { class: "chip", href: link, target: "_blank", rel: "noopener noreferrer" }, icon("out", 16), t("open")) : null),
      Math.min(n + 2, 10));
  });
  return h("div", { class: "grid" },
    enter(h("header", { class: "header wide" }, h("h1", { class: "display", text: t("inbox") })), 0),
    enter(h("div", { class: "wide" }, segmented(t("inbox"), FILTERS.map(([name]) => [name, t(name)]), app.filter,
      (v) => { app.filter = v; render(); })), 1),
    cards.length ? h("div", { class: "feed-list wide" }, cards)
      : enter(h("section", { class: "card empty wide", text: t("inboxEmpty") }), 2));
}

function examLine(exam) {
  const words = { exempt: t("exempt"), passed: t("tookPassed"), in_progress: t("takingNow"), failed: t("mustRetake") }[exam.status] || t("toTake");
  const done = exam.status === "exempt" || exam.status === "passed";
  return h("div", { class: "row" },
    h("div", { class: "row-tile" + (done ? "" : " urgent") }, icon(done ? "check" : "clock", 18)),
    h("div", { class: "body" }, h("span", { class: "title", text: inLang(exam.subject, exam.subject_ar) }), h("span", { class: "sub", text: words })),
    exam.status === "exempt" ? null : h("span", { class: "end num", text: hours(exam.hours) }));
}

function courseRow(c, choice) {
  const failed = c.status === "failed";
  return h("div", { class: "row slim" },
    failed ? h("span", { class: "tag", text: choice ? t("failedBefore") : t("retake") }) : h("span", { class: "bullet", "aria-hidden": "true" }),
    h("span", { class: "title grow", dir: "auto", text: inLang(c.name_en, c.name_ar || c.name) }),
    h("span", { class: "end num", text: hours(c.hours) }));
}

function viewDegree(d, plan) {
  let i = 0;
  const head = enter(h("header", { class: "header wide" }, h("h1", { class: "display", text: t("degree") })), i++);
  if (!d || !d.available) {
    return h("div", { class: "grid" }, head, enter(h("section", { class: "card empty wide", text: t("degreeMissing") }), i++));
  }
  const p = d.progress;
  const term = p.term > 0;
  const counted = Number(p.term_counted ?? p.term) || 0;      // this term's hours that count towards the degree
  const left = Math.max(term ? p.after : p.remaining, 0);
  const bar = h("div", { class: "stack", role: "img",
    "aria-label": `${p.passed} ${t("passed")}, ${counted} ${t("thisTermShort")}, ${left} ${t("leftShort")}` },
    h("span", { class: "s-pass", style: `flex:${Number(p.passed) || 0}` }), term ? h("span", { class: "s-term", style: `flex:${counted}` }) : null,
    h("span", { class: "s-left", style: `flex:${left || 0.001}` }));
  const parts = [head,
    enter(h("section", { class: "hero wide" },
      h("div", { class: "big" }, h("b", { class: "num display", text: String(left) }),
        h("span", { class: "muted", text: term ? t("hoursLeftAfter") : t("hoursLeft") })),
      bar,
      h("div", { class: "legend" },
        h("span", {}, h("i", { class: "s-pass" }), `${p.passed} ${t("passed")}`),
        term ? h("span", {}, h("i", { class: "s-term" }), `${counted} ${t("thisTermShort")}`) : null,
        h("span", {}, h("i", { class: "s-left" }), `${left} ${t("leftShort")}`)),
      d.read_at ? h("span", { class: "small", text: t("readOn", { x: fmtSpan(d.read_at - Date.now() / 1000) }) }) : null), i++)];

  if (d.groups.length) {
    parts.push(enter(h("h2", { class: "group-title wide", text: t("stillToTake") }), i++));
    for (const g of d.groups) {
      const label = g.choice ? (g.pick === 1 ? t("pickOne") : g.pick ? t("pickN", { n: g.pick }) : t("pickH", { h: g.left }))
        : hours(g.left);
      parts.push(enter(h("section", { class: "card group" },
        h("div", { class: "group-head" }, h("span", { class: "group-name", dir: "auto", text: prefs.lang === "ar" ? g.title_ar : g.title }),
          h("span", { class: "small", text: label })),
        h("div", {}, g.courses.map((c) => courseRow(c, g.choice)))), i++));
    }
  }
  if (d.this_term.length) {
    parts.push(enter(h("section", { class: "section" }, h("h2", { class: "group-title", text: t("thisTermTitle") }),
      h("div", { class: "card" }, d.this_term.map((c) => h("div", { class: "row slim" },
        h("span", { class: "bullet now", "aria-hidden": "true" }),
        h("div", { class: "body" }, h("span", { class: "title", dir: "auto", text: inLang(c.name_en, c.name_ar || c.name) }),
          h("span", { class: "sub", dir: "auto", text: prefs.lang === "ar" ? c.group_ar : c.group })),
        h("span", { class: "end num", text: hours(c.hours) }))))), i++));
  }
  if (d.completes.length) {
    parts.push(enter(h("div", { class: "note wide" }, icon("check", 18),
      `${t("completes")}: ${d.completes.map((c) => (prefs.lang === "ar" ? c.title_ar : c.title)).join(" · ")}`), i++));
  }
  if (d.placement) {
    parts.push(enter(h("section", { class: "section" },
      h("h2", { class: "group-title", text: `${t("placementTitle")} · +${d.placement.extra}${d.placement.left ? "" : " · " + t("placementDone")}` }),
      h("div", { class: "card" }, d.placement.exams.map(examLine))), i++));
  }
  parts.push(planSection(plan));
  return h("div", { class: "grid" }, parts);
}

function segmented(label, options, current, pick) {
  return h("div", { class: "seg", role: "radiogroup", "aria-label": label },
    options.map(([value, text]) => h("button", { type: "button", role: "radio", "aria-checked": String(value === current),
      onClick: () => pick(value) }, text)));
}

const SWITCH_TEXT = { AUTO_CHECK_IN: ["autoCheckIn", "autoCheckInSub", true], AUTO_MARK_DONE: ["autoMarkDone", "autoMarkDoneSub", false],
                      MIDTERM_WATCH: ["midtermWatch", "midtermSub", false], FINALS_WATCH: ["finalsWatch", "finalsSub", false] };

function switchRow(s) {
  const [name, sub, warn] = SWITCH_TEXT[s.name] || [s.name, "", false];
  return h("div", { class: "setting" },
    h("div", { class: "setting-line" },
      h("div", { class: "stat" }, h("span", { class: "name", text: t(name) }), warn ? null : h("span", { class: "small", text: t(sub) })),
      h("button", { type: "button", class: "switch", role: "switch", "aria-checked": String(s.on), "aria-label": t(name),
        "aria-busy": app.busy[s.name] ? "true" : null, disabled: app.busy[s.name] || null,
        onClick: () => flip(s.name, !s.on) }, h("span", {}))),
    warn ? h("div", { class: "warn" }, t(sub)) : null);
}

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
    if (!answer.ok) { await sub.unsubscribe(); app.push = { state: "off" }; return; }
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

function pushSection(s) {
  const p = app.push || { state: "loading" };
  const busy = !!app.busy.push;
  let body;
  if (p.state === "unsupported") body = h("span", { class: "small", text: t("pushUnsupported") });
  else if (p.state === "homescreen") body = h("div", { class: "warn", text: t("pushHomeScreen") });
  else if (p.state === "denied") body = h("div", { class: "warn", text: t("pushBlocked") });
  else if (p.state === "loading" || !s) body = h("span", { class: "small", text: "…" });
  else if (!s.push) body = h("div", { class: "warn", text: t("pushKeyBroken") });
  else {
    body = h("div", { class: "setting-line" },
      h("div", { class: "stat" }, h("span", { class: "name", text: t("pushThisDevice") }),
        h("span", { class: "small", text: p.state === "on" ? t("pushOnSub") : t("pushOffSub") })),
      h("button", { type: "button", class: "switch", role: "switch", "aria-checked": String(p.state === "on"),
        "aria-label": t("pushThisDevice"), "aria-busy": busy ? "true" : null, disabled: busy || null,
        onClick: () => (p.state === "on" ? disablePush() : enablePush()) }, h("span", {})));
  }
  return h("section", { class: "section" }, h("h2", { class: "group-title", text: t("pushTitle") }),
    h("div", { class: "card" }, h("div", { class: "setting" }, body,
      p.state === "on" ? h("button", { type: "button", class: "btn", onClick: testPush }, icon("bell", 18), t("pushTest")) : null)));
}

function viewSettings(s) {
  if (!app.push) readPush().then(render).catch(() => { app.push = { state: "unsupported" }; render(); });
  const devices = (s && s.devices) || [];
  return h("div", { class: "grid" },
    enter(h("header", { class: "header wide" }, h("h1", { class: "display", text: t("settings") })), 0),
    enter(h("section", { class: "hero wide" },
      h("div", { class: "setting-line" },
        h("span", { class: "pill" + (s && s.checking ? " pulse" : "") }, h("span", { class: "dot" }), s && s.checking ? t("checking") : t("allRunning")),
        h("button", { type: "button", class: "btn primary", style: "flex:0 0 auto", onClick: checkNow }, icon("refresh", 18), t("checkNow"))),
      h("span", { class: "small", text: t("checkSub") })), 0),
    enter(pushSection(s), 1),
    enter(h("section", { class: "section" }, h("h2", { class: "group-title", text: t("doesForYou") }),
      h("div", { class: "card" }, s ? s.switches.map(switchRow) : app.failed.settings
        ? h("div", { class: "empty", text: t("offline") }) : h("div", { class: "loading small-loading" }, h("span", { class: "spinner" })))), 1),
    enter(h("section", { class: "section" }, h("h2", { class: "group-title", text: t("devices") }),
      h("div", { class: "card" }, devices.map((d) => h("div", { class: "row slim" },
        h("span", { class: "bullet now", "aria-hidden": "true" }),
        h("div", { class: "body" }, h("span", { class: "title", text: deviceName(d.device) }),
          h("span", { class: "sub", text: t("seen", { x: fmtSpan(d.seen - Date.now() / 1000) }) })))))), 2),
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
    ...TABS.filter((tab) => tab !== "settings").map((tab) => h("a", { href: "#" + tab, "aria-current": tab === app.tab ? "page" : null,
      class: PHONE_HIDDEN.includes(tab) ? "desk-only" : null },
      icon(tab), h("span", { text: t(tab) }))),
    h("div", { class: "grow" }),
    h("a", { href: "#settings", "aria-current": app.tab === "settings" ? "page" : null }, icon("settings"), h("span", { text: t("settings") })));
}

function render() {
  const main = document.getElementById("main");
  const shown = !!(app.data && (!EXTRA[app.tab] || app[app.tab] || app.tab === "settings"));
  animating = shown && !app.seen[app.tab] && prefs.motion !== "reduce";
  if (shown) app.seen[app.tab] = true;
  renderNav();
  let view;
  if (app.paired === false) view = viewPair();
  else if (app.error && !app.data) view = viewError();
  else if (!app.data) return;
  else if (app.tab !== "settings" && EXTRA[app.tab] && app.failed[app.tab] && !app[app.tab]) view = viewError();
  else if (app.tab !== "settings" && EXTRA[app.tab] && !app[app.tab]) view = h("div", { class: "loading", "aria-live": "polite" }, h("span", { class: "spinner" }));
  else if (app.tab === "settings") view = viewSettings(app.settings);
  else if (app.tab === "grades") view = viewGrades(app.data, app.grades);
  else if (app.tab === "tasks") view = viewTasks(app.tasks);
  else if (app.tab === "week") view = viewWeek(app.week);
  else if (app.tab === "inbox") view = viewInbox(app.inbox, app.data.now);
  else if (app.tab === "degree") view = viewDegree(app.degree, app.plan);
  else view = viewToday(app.data);
  main.replaceChildren(view);
  showToast();
}

function route() {
  const tab = location.hash.replace("#", "");
  app.tab = TABS.includes(tab) ? tab : "today";
  render();                                           // what it has, at once; then fresh data behind it
  if (EXTRA[app.tab]) loadTab(app.tab).then(() => { if (typing()) app.stale = true; else render(); });
  document.getElementById("main").focus({ preventScroll: true });
  window.scrollTo(0, 0);
}

applyPrefs();
window.addEventListener("hashchange", route);
document.getElementById("main").addEventListener("focusout", () => setTimeout(() => {
  if (app.stale && !typing()) { app.stale = false; render(); }
}, 0));
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (prefs.theme === "auto") applyPrefs(); });
document.addEventListener("visibilitychange", () => { if (!document.hidden && Date.now() - app.loadedAt > REFRESH_MS / 2) refresh(); });
setInterval(() => { if (!document.hidden) refresh(); }, REFRESH_MS);
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
app.tab = TABS.includes(location.hash.replace("#", "")) ? location.hash.replace("#", "") : "today";
refresh();
