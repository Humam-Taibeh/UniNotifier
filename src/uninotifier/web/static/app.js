// UniNotifier web app. No framework, no build step: every element is made with createElement and every text goes
// in with textContent, so nothing read from Moodle can ever run as code (the server's CSP forbids inline script too).
//
// Four places on the phone — Today, Courses, Updates, Me — and a sidebar on a wide screen. Everything about one
// course is on its own page; grades, the degree plan, reminders, attendance and settings are reached from Me.
"use strict";

const BOOT = performance.now();       // when this script began to run (ms since the device began to open the app)

const STRINGS = {
  en: {
    today: "Today", week: "Week", courses: "Courses", updates: "Updates", me: "Me", grades: "Grades",
    need: "What do I need?", plan: "Degree plan", reminders: "Reminders", attendance: "Attendance",
    record: "Transcript & balance", settings: "Settings", back: "Back",
    checking: "Checking now…", allRunning: "Everything is running",
    statusSub: "Looking at Moodle and the portal every minute.",
    
    
    close: "Close",
    offline: "Can't reach your PC right now. Showing nothing rather than old data.", retry: "Try again",
    staleBar: "Can't reach your PC. Showing the last data and trying again…",
    actionFailed: "That did not work. Try again, or use Slack.", saved: "Saved.",
    leftToday: "{n} things left today", oneLeftToday: "1 thing left today", nothingLeftToday: "Nothing left today",
    newUpdates: "New: {n} updates", newUpdate: "New: 1 update", now: "Now", liveNow: "On now",
    inMin: "In {n} min", inHours: "In {h} h {m} min", online: "online", onCampus: "on campus", activity: "activity",
    nextClass: "Next class", join: "Join", due: "{x} is due", reminderAt: "Reminder", noLectures: "No more lectures this week.",
    attendQ: "Did you attend today?", attendQOn: "Did you attend on {d}?", attendAll: "All", attendSome: "Missed some",
    attendNone: "None", attendPick: "Tap the ones you missed", attendSave: "Save", attendSaved: "Attendance saved.",
    comingUp: "Coming up", allTasks: "All tasks", noTasks: "Nothing due. Enjoy it.",
    left: "{x} left", overdue: "Overdue, still accepted", opens: "Opens {x}",
    yourWeek: "Your week", termLine: "{n} courses", noTimetable: "No timetable yet. With the portal login set, it is read by itself.",
    noClassesDay: "No lectures this day.", section: "Section {s}",
    yourCourses: "Your courses",
    noCourses: "No courses yet. They appear once the timetable is read.",
    nextOn: "Next: {x}", todayAt: "Today {x}", nothingDue: "Nothing due", soFar: "so far", midterm: "midterm",
    finalMark: "final mark", yourMark: "your mark", noMarks: "no marks yet",
    absences: "Absences", absOf: "{n} of {m} absences", abs_ok: "{n} more allowed.", abs_last: "One more is allowed.",
    abs_limit: "None left: the next one fails the course.", abs_deprived: "Over the limit.",
    absMore: "One absence more", absLess: "One absence fewer", notCounted: "Absences are not counted for this course.",
    marksSoFar: "Marks so far", midtermRow: "Midterm", courseworkRow: "Before the final", officialRow: "Final mark",
    bestReach: "Best you can still reach", changeMarks: "Change marks", toDo: "To do", latest: "Latest on Moodle",
    openFile: "Open file", openingFile: "Opening the file…", fileGone: "This file is no longer on the PC.", fileTooBig: "This file is too big for the app. Open it on Moodle.", onMoodle: "Moodle", markDone: "Mark as done", doneMark: "Done", markingDone: "Telling Moodle…",
    markedDone: "Marked as done on Moodle.", markedNotDone: "Marked as not done on Moodle.",
    versionTitle: "New version", versionRow: "UniNotifier", versionLook: "Check",
    versionSub: "Looks for a new version on GitHub. The bot also looks once a day and tells you in the chat.",
    versionLooking: "Looking for a new version…", versionCurrent: "You are on the newest version.",
    versionOffline: "GitHub cannot be reached right now. Try again later.",
    versionZip: "This copy was downloaded as a ZIP, so it cannot update itself. See Updating in the README.",
    versionReady: "A new version is ready ({n} changes).", versionMore: "…and {n} more in NEWS.md.",
    versionNote: "Installs it and restarts the bot, about a minute. Your settings and data stay as they are.",
    versionInstall: "Update now", versionInstalling: "Updating… the app reloads by itself when the bot is back.",
    versionLate: "The bot has not come back yet. The chat says what happened.",
    versionFailed: "Not updated. The chat says why.",
    chatPause: "Pause Slack notifications", chatPauseSub: "Alerts come to this app only. The bot still answers you in Slack.",
    chatPausedSub: "On: alerts come here only. Error alerts still reach Slack.",
    chatPausedNow: "Slack notifications paused. Everything comes here.", chatBackNow: "Slack gets its notifications again.",
    yourReminders: "Your reminders", remindMe: "Remind me", clearMarks: "Clear mine", open: "Open", courseMissing: "That course is not in this term's list.",
    nOfTotal: "{n} new since you last looked", allCaught: "All caught up", markAllRead: "Mark all read", readMore: "Read more", showLess: "Show less",
    all: "All", messages: "Messages", moodle: "Moodle", marksFilter: "Marks", other: "Other",
    groupNew: "New", groupToday: "Today", groupEarlier: "Earlier",
    inboxEmpty: "Nothing here yet. New files, posts and doctors' messages appear here as they arrive.",
   
    meSub: "Your degree, tools and settings", marksTab: "Marks", meAcademic: "Academic", meTools: "Tools", gpaNow: "GPA", hoursDone: "hours done · {n} left",
    gradesSub: "Midterms, finals, GPA", needSub: "Plan a mark or a GPA", planSub: "{n} hours left · next term",
    remindersSub: "{n} coming up", attendanceSub: "Every course at once", recordSub: "Every term, fees and payments",
    settingsSub: "Notifications, automatic help, look",
    gpaWith: "With this term so far: {x}", termAverage: "This term so far", outOf100: "of 100",
    termMarks: "This term's marks", addMark: "Add or change a mark yourself", notYet: "Not known yet",
    finalsTitle: "Finals Watch", finalsOn: "On · checks every {n} min", finalsOff: "Off · switch on in finals season",
    finalsWindow: "Switches on by itself {a} – {b}", finalsComplete: "Every grade of the term is out — paused by itself.",
    finalsWatch: "Final marks", finalsSub: "Tells you the moment each final mark is published.",
    notPublished: "Not published yet", passedMark: "Passed", belowPass: "Below the {p} pass mark",
    gradesNotRead: "Not read yet — check your grades now.", checkGrades: "Check my grades now",
    checkGradesStarted: "Reading your grades — the result arrives in your chat (if the portal asks for a code, answer there).",
    inOneCourse: "In one course", forGpa: "For a GPA", course: "Course", beforeFinal: "Your marks before the final",
    outOf: "out of", wantMark: "Mark you want", needInFinal: "For {t} you need", ofFinal: "of {w} in the final",
    needPct: "That is {p}% of the final.", secured: "Already secured, whatever the final.",
    outOfReach: "Out of reach: the final is only {w}.", typeMarks: "Type your marks before the final to see it.",
    atGlance: "Every mark at a glance", needs: "needs {x}", hard: "hard", stretch: "stretch", reachable: "reachable", safe: "safe",
   
    thisTermScope: "This term", cumulativeScope: "Cumulative", targetGpa: "Target", calculate: "Calculate",
    st_secured: "Already secured.", st_reachable: "Reachable.", st_out_of_reach: "Out of reach this term.",
    st_done: "Every course has its mark already.", st_no_base: "Needs your cumulative GPA: open Transcript once in Slack.",
    eachNeeds: "Each course without a mark needs about {x}.", anything: "anything", maxIs: "at most {x} possible",
    endsAt: "Ends at {s} this term, {c} cumulative.",
    yourDegree: "Your degree", hoursLeft: "{n} hours left", hoursLeftAfter: "{n} hours left after this term",
    ofDegree: "{a} of {b}", passed: "passed", thisTermShort: "this term", leftShort: "left",
    nextTerm: "Next term", suggest: "Suggested for {h} hours", hours: "Hours", notYetWhy: "Not yet, and why",
    register: "Register for me", registerSub: "I register your courses for you, even while you sleep",
    tabRegister: "Registration", gRegNone: "I could not read their registration page.", gRegClosed: "Registration is not open yet.",
    gRegHeld: "Registered now", gRegEmpty: "They have not registered any course yet.", gRegUnconfirmed: "not confirmed",
    gRegCould: "What they could register", gRegNoOptions: "Nothing fits their open courses right now.",
    gRegNote: "Read only. I never register or change anything for a friend.",
    regInfo: "How this works",
   
    regIntroInfo: "You answer a few short questions: which courses, which days, what time of day. Then I read the portal and show you the schedules I could make. Nothing changes on the portal until you press a button and confirm.",
    reg1TitleInfo: "Only courses your study plan lets you take now are shown. Choose them yourself, or let me choose the ones that fit your answers best.",
    reg2TitleInfo: "Days you like are a wish, not a rule. I use them to pick between schedules that are otherwise equal. Skip this if you do not mind.",
    reg3TitleInfo: "I keep you off these days when I can. If a course only runs on one of them, I tell you before I add it.",
    reg4TitleInfo: "I keep your lectures between these times when I can. A lecture slightly outside them is shown to you, never taken quietly.",
    reg5TitleInfo: "Sometimes your choices cannot all be met at once. Here you decide what I do then.",
    reg6TitleInfo: "Check only reads the portal and changes nothing. Start watching keeps looking until registration opens, then acts on your choices.",
    regAutoInfo: "I look at every course you may take and pick the ones that fit your days and times best, up to the hours you set.",
    regMineInfo: "You tick the courses you want. A star means this course must be in your schedule; I give up other wishes before I give up a starred course.",
    regHoursTitleInfo: "The number of credit hours you want to hold in total after registering.",
    regMaxDaysInfo: "The most days you are happy to come to campus in a week. Online sections do not count as a day on campus.",
    regFirstInfo: "I try not to put a lecture before this time.",
    regLastInfo: "I try to end your day by this time.",
    regAskInfo: "When no schedule fits exactly, I show you the closest one and what it gives up. I register nothing until you say yes. If you do not answer, I do nothing.",
    regGoInfo: "When no schedule fits exactly, I take the closest one and tell you what I changed. Use this if you will be asleep when registration opens.",
    regChangesInfo: "Drop means a course you hold now that leaves your schedule. Add means a course that joins it. You see this before anything happens.",
    regWatchInfo: "From now until the end of this time I look at the portal every 30 seconds while registration is closed, and start the moment it opens. After that time it stops by itself. You can turn it off at any time.",
   
    regLetApp: "Let the app choose", regTagRules: "Rules: I always follow these", regTagWishes: "Wishes: I try, and may bend them",
    regNoWishes: "None. The app chooses.",
    regWishesInfo: "Rules are what I always keep: the courses, the hours, and asking you first. Wishes are days and times you prefer. I try to meet them, but if they cannot all be met I take the closest schedule and tell you what I gave up. Leave a wish empty and the app chooses the best for you.",
    regSt_waiting: "Registration is not open yet. I look at the portal every 30 seconds and start the moment it opens. You can turn me off at any time.",
    regSt_working: "Registration is open. I am looking at the courses and sections now and I will message you when I am done.",
    regSt_asks: "Nothing fits all your choices. Below is the closest schedule and what it gives up. I register nothing until you say yes.",
    regSt_done: "I finished. Your schedule is the closest one I could make to your choices. Change your choices to look again.",
    regSt_off: "Nothing is running. I do nothing until you press Check and start.",
    onlineTag: "online",
    regStyle: "How to arrange my week", regStyleFew: "Fewest days", regStyleLight: "Lighter days",
    regRuleFew: "Fewest days on campus, even if the days are long.", regRuleLight: "Lighter days, even if there are more of them.",
    regStyleInfo: "Let the app choose: I pick what suits your other answers, usually the fewest days. Fewest days: all your lectures on as few days as possible. Lighter days: lectures spread over more days, so no day is a long one. This is a wish, not a rule: your courses and the times you set come first.",
    gFees: "Fees", gFeesDue: "{n} JD due", gFeesCredit: "{n} JD in credit", gFeesClear: "Nothing due",
    barred: "Barred", tapToOpen: "Tap to open", typedMark: "typed by you", reminderWord: "Reminder",
    regBrowse: "Courses on the portal", regBrowseInfo: "Every course the portal lists for you, with its sections: who teaches it, when it meets, the room and the seats left. Choose a section to see it as an option above. A full or closed section can be watched: if a seat opens, the app swaps to it. Nothing changes on the portal until you register an option.",
    regYours: "You have it", regChoose: "Choose", regWatchIt: "Watch", regSeats: "{n} seats", regOpenWord: "Open", regFull: "Full", regClosedSec: "Closed",
    regNoSections: "No sections yet", regNoTimetable: "No sections are listed for it, so there is nothing to register.", regOpenCount: "{n} open", regCantTake: "Can't take ({n})", regSection: "Section {s}", regYourChoice: "Your choice: {x}",
    regWaitsNote: "It is full now. The app watches it and swaps when a seat opens.", regWatchSwap: "Watch and swap",
    save: "Save",
    removeTyped: "Remove",
    changeLimit: "Change allowed absences", limitAbout: "How many absences this course allows. The usual number is {n}; change it if your instructor says otherwise.", limitRule: "Use the usual number ({n})",
    regTabCourses: "Courses", regTabSchedule: "Schedule", regTabChoices: "Choices", regLocked: "It is on, so your choices are locked. Turn it off to change them.",
    regCheckedAt: "Checked {x}", regYouMayTake: "You may take", regNoLookYet: "Check the portal to see the schedules I can make.",
   
    reg1Title: "Which courses?",
    reg2Title: "Which days do you like to come?",
    reg3Title: "Which days would you rather skip?",
    reg4Title: "What time of day?",
    reg5Title: "If nothing fits exactly",
    reg6Title: "Check and start",
    regAuto: "Let the app choose",
    regMine: "I will choose",
    regMust: "must have", regHoursTitle: "How many hours?", regHoursUnit: "{n} hours",
    regNoCourses: "I cannot see which courses you may take yet. Open Degree plan first.",
    regMaxDays: "Days on campus",
    regFirst: "First lecture not before", regLast: "I want to leave by",
    regAsk: "Ask me first",
    regGo: "Go ahead",
    regCheck: "Check the portal now", regChecking: "Looking at the portal…",
    regClosed: "Registration is not open yet.", regNoAnswer: "The portal did not answer.",
    regOption: "Option {n}", regChanges: "What changes", regAdd: "Add: {x}", regDrop: "Drop: {x}", regGives: "Gives up: {x}",
    regNoChange: "Nothing changes: this is already your schedule.", regUse: "Register this one", regSure: "Yes, change my schedule now",
    regNothing: "Nothing fits right now.", regTry: "Things you could change:",
    regWatch: "Keep watching for", regH8: "8 hours", regD1: "1 day", regD3: "3 days", regD7: "1 week",
    regStart: "Start watching", regOn: "It is on",
    regWaiting: "Waiting for registration to open",
    regWorking: "Working on your schedule",
    regAsks: "I need your yes",
    regYes: "Yes, register it", regNo: "No, stop", regDone: "Done",
    termDoneTitle: "The term is finished", termDoneSub: "All {n} final marks are in. The next term shows here once the portal has it.", regBannerTitle: "Registration is open", regBannerSub: "See what you can add",
    regOff: "Switched off", regTurnOff: "Turn off",
    regRuleAuto: "I choose your courses, up to {n} hours.", regRuleMine: "Up to {n} hours from: {x}.", regRulePrefer: "You like to come on {x}.",
    regRuleAvoid: "You would rather skip {x}.", regRuleMax: "At most {n} days on campus.", regRuleFirst: "No lecture before {x}.",
    regRuleLast: "Leave by {x}.", regRuleAsk: "If nothing fits exactly, I ask you first.", regRuleGo: "If nothing fits exactly, I take the closest.", regIntro: "Answer a few questions. I show you what I would do before I do anything.",
    regBegin: "Begin", regLogin: "The portal user name and password are not set up.",
    planNote: "Here the app only plans. To have it register for you, use Register for me; or register on the portal yourself.",
    openPortal: "Open the registration portal", planDone: "Nothing left to register — congratulations!",
    planShort: "Only {h} hrs could be filled with open courses.", stillToTake: "Everything still to take",
    thisTermTitle: "This term", completes: "Done once this term is passed", placementTitle: "Placement exams",
    placementDone: "all done", degreeMissing: "Open 📜 Transcript once in Slack, then your plan shows here.",
    readOn: "From the transcript read {x}", retake: "Retake", failedBefore: "failed before",
    pickN: "pick {n} courses", pickOne: "pick 1 course", pickH: "pick {h} hrs", hrs: "{h} hrs", hr: "1 hr",
    exempt: "exempt (passed the exam)", tookPassed: "took the course and passed it", takingNow: "taking the course this term",
    mustRetake: "failed the course: must retake", toTake: "the course is still to take",
    reason_prereq: "after {x}", reason_senior: "after 90 hrs passed, with the department head's approval",
    reason_military: "graduation term only", reason_status: "check its status on the portal",
    reason_if: "if you pass {x} this term", unknownPrereq: "a prerequisite is not on your plan — check it",
    kind_retake: "retake", kind_remedial: "remedial", kind_elective: "elective", approval: "needs approval",
    planNote_f: "Here the app only plans. To have it register for you, use Register for me; or register on the portal yourself.",
    planDone_f: "Nothing left for them to register.", stillToTake_f: "Everything they still have to take",
    completes_f: "Done once they pass this term", reason_senior_f: "after they pass 90 hrs, with the department head's approval",
    reason_if_f: "if they pass {x} this term", unknownPrereq_f: "a prerequisite is not on their plan",
    comingUpN: "{n} coming up", noReminders: "No reminders yet. Tap + to add one.", later: "Later",
    snooze: "Later by 1 h", delete: "Delete", deleteConfirm: "Delete this reminder?", deleted: "Deleted.",
    snoozed: "Moved one hour later.", openTasks: "Open tasks",
    newReminder: "New reminder", reminderPlaceholder: "What should I remind you of?", when: "When",
    in1h: "In 1 hour", tonight: "Tonight", tomorrow: "Tomorrow", beforeDue: "Before it's due",
    campusDay: "Next campus day", beforeLecture: "Before the next lecture", pickTime: "Pick a day and time",
    setFor: "Remind me {x}", setReminder: "Set reminder", reminderSet: "Reminder set for {x}.",
    editReminder: "Change reminder", reminderChanged: "Reminder changed: {x}.",
    quietHours: "Quiet hours", quietOffSub: "Off: notifications come at any hour.",
    quietOnSub: "{a} – {b}: only your reminders come; the rest waits and comes as one notification.",
    quietFrom: "From", quietTo: "Until",
    codeTitle: "Portal verification code", codeLead: "The registration portal sent you a code by text message or e-mail. Type it here to finish signing in.",
    codeRejected: "The portal did not accept that code. Type the new one it sent.", codeField: "Code",
    codeSend: "Send code", codeSent: "Code sent. Signing in…", codeMinutes: "Waits about {n} more minutes.",
    signinTitle: "Microsoft sign-in", signinNumberLead: "Your portal session expired. Open Microsoft Authenticator and type the number from the notification.",
    signinApproveLead: "Your portal session expired. Open Microsoft Authenticator and tap Approve.",
    signinSms: "Text me a code instead", signinSmsSent: "A code is on its way by text message.",
    signinCodeLead: "Microsoft sent you a verification code by text message. Type it here.",
    signinRejected: "Microsoft did not accept that code. Type the newest one.",
    timetablePicture: "Timetable picture", holdToSave: "On a phone, press and hold the picture to save it.",
    savePdf: "Save as PDF", noTimetablePicture: "There is no timetable to draw yet.",
    writeFirst: "Write the reminder first.", pickFirst: "Pick when first.",
    attendanceSum: "{n} absences this term", attendanceSum1: "1 absence this term", attendanceClose: "{n} absences this term · a course is close",
    recordDay: "Record a whole day", recordDayHint: "Tap a lecture you missed. One save for the whole day.",
    saveAbsences: "Save {n} absences", saveAbsence: "Save 1 absence", attendedAll: "I attended them all",
    everyCourse: "Every course", noAbsences: "No counted courses yet.",
    answered_all: "attended all", answered_some: "missed some", answered_none: "missed all",
    balance: "Balance", balanceUpdated: "updated {x}", nothingDue: "Nothing due.", amountDue: "{x} JD due",
    credit: "{x} JD in credit", everyTerm: "Every term", termGpa: "term · total", failedNote: "Failed and not retaken yet: {x}.",
    recordMissing: "Open 📜 Transcript and 💰 Balance once in Slack, then they show here.",
    guest: "Look up a friend", guestSub: "Another student's record, once",
    guestLead: "Their transcript, GPA and the average they need, read once from the registration portal. Nothing of yours changes.",
    guestId: "Their student ID", guestPassword: "Their portal password", guestStart: "Sign in as them",
    guestPrivacy: "Their password is used for this sign-in only: never saved, logged or shown. Their record is forgotten {n} minutes after it is read, or when you sign out.",
    guestSigning: "Signing in as {u}…", guestSigningSub: "Reading the registration portal. This takes up to a minute.",
    guestCodeTitle: "Verification code", guestCodeSub: "The portal sent {u} a code by text message or e-mail. Ask them for it.",
    guestCodeRejected: "The portal did not accept that code. Ask them for the new one.", guestCode: "Code",
    guestSendCode: "Send code", guestCancel: "Cancel", guestTryAgain: "Try again",
    guestErr_refused: "The portal did not let them in.", guestErr_down: "The portal is down or under maintenance. Try again later.",
    guestErr_unreadable: "Signed in, but their transcript could not be read.", guestErr_crashed: "The look-up failed. /guest on Slack still works.",
    guestOf: "Guest {u}", guestSignOut: "Sign out of their account", guestSignedOut: "Signed out. Nothing of theirs is kept.",
    guestForgets: "Forgotten by itself at {x}.", guestNeedId: "Type their student ID and password first.",
    cgpaNow: "Cumulative GPA", portalShows: "The portal shows {x}", passedHours: "Passed hours", statusLabel: "Status", major: "Major",
    targetTitle: "Target GPA", targetLead: "The average they need to reach a cumulative GPA of {x}:", otherTarget: "Other",
    thisTermN: "This term", nextTermN: "Next term", plusOne: "{x} + the next one", plusTwo: "{x} + the next two",
    v_secured: "Already secured", v_pass: "Passing every course is enough", v_out: "Out of reach ({x})",
    guestRule: "The university's rules: a mark under 35 counts as 35, and a retake replaces the old attempt.",
    owedTitle: "Failed and not passed yet", retakingNow: "being retaken this term", inProgress: "in progress",
    together: "Free together", bestTime: "Best time to meet", bestCampus: "You are both on campus, between lectures.",
    bestEdge: "One of you finishes and the other starts soon after: one waits a little, the other comes a little early.",
    bothDays: "You are both on campus on {d}.", noBothDays: "You are never on campus on the same day.",
    noTogether: "No time when you are both on campus and free.", you: "You", them: "Them",
    freeKey: "Free together", campusKey: "on campus", sharedTitle: "Courses you both take", sameSection: "same section",
    otherSection: "another section", noTheirTimetable: "Their timetable could not be read, so Free together is not shown.",
    meetNote: "Meet your friend", durationHM: "{h} h {m} min", durationH: "{h} h", durationM: "{m} min",
    gradTitle: "Expected to graduate", gradComplete: "Every course of the plan is passed.",
    gradThisTerm: "This term is the last one, passing everything.",
    gradLeft: "{n} hours left after this term, without summer terms.", gradFast: "With summer terms: {x}",
    notWithin: "Not within the next terms: add hours.", plannerTitle: "Plan your terms",
    plannerTitle_f: "Plan their terms", termsUsed: "{n} terms", termsUsed1: "1 term",
    plannerHint: "This term's courses count as passed. A regular term takes 12–18 hours, the graduation term up to 21; a summer 6 or 9, and 12 only when it is the last.",
    presetNoSummer: "No summer", presetFast: "Fastest", skipTerm: "skip", skippedTerm: "not this term",
    leftAfter: "{n} hours left after it", gradHere: "Graduation 🎓",
    tabOverview: "Overview", tabDegree: "Degree", tabTerms: "Transcript", tabTogether: "Meet",
    termMarksTitle: "This term's marks", publishedOf: "{a} of {b} published", avgSoFar: "average so far {x}",
    notOut: "not out yet", noPlan: "Their study plan could not be read from the portal.",
    pushTitle: "Notifications", pushThisDevice: "Phone notifications",
    pushOnSub: "Everything the chat gets, even with the app closed.", pushOffSub: "Off on this device.",
    pushUnsupported: "This browser cannot get notifications.",
    pushHomeScreen: "On iPhone, notifications work in the app on your Home Screen: Share → Add to Home Screen, then open it from there.",
    pushBlocked: "Notifications are blocked for this app. Allow them in the phone's Settings → Notifications.",
    pushDenied: "Notifications were not allowed.", pushOnNow: "Notifications are on for this device.",
    pushOffNow: "Notifications are off for this device.", pushTest: "Send a test notification",
    pushTestSent: "Sent — it should arrive in a few seconds.", pushTestNone: "No device took it. Switch notifications on first.",
    pushKeyBroken: "Notifications cannot start: this PC's push key file cannot be read (data/web_push_key.pem).",
    helpTitle: "Automatic help", watchesTitle: "Watches",
    autoCheckIn: "Check in to attendance for me",
    autoCheckInSub: "Marks you Present in online lectures, even ones you miss. Turn it off before you skip one.",
    autoRegister: "Register for me", autoRegisterSub: "Lets the app watch the portal and register your courses when you start it. Off: nothing runs and anything running stops.",
    autoMarkDone: "Mark files as done", autoMarkDoneSub: "Ticks saved lecture files on Moodle. Your instructor sees it; quizzes and assignments are never touched.",
    midtermWatch: "Midterm marks", midtermSub: "Tells you the moment a midterm mark appears.",
    look: "Look", language: "Language", theme: "Theme", auto: "Auto", light: "Light", dark: "Dark",
    motion: "Reduce motion", motionSub: "Fewer animations", devices: "Devices", seen: "Last used {x}",
    thisDevice: "This device", signOut: "Sign out of this device",
    signOutSub: "Tap a device to name it or sign it out. A device signed out needs a new pairing link from your PC to come back.",
    homeScreenApp: "Home Screen app", getsNotifications: "Gets notifications", anotherDevice: "Another device",
    deviceGone: "That device is not signed in any more.", deviceNameField: "Your name for it", saveName: "Save name",
    deviceBrowser: "Device", devicePaired: "Paired", deviceUsed: "Last used", on: "On", off: "Off",
    forgetDevice: "Sign this device out", forgetSure: "Tap again to sign it out for good",
    forgetSub: "It stops opening the app and gets no more notifications. Only a new pairing link from your PC lets it back.",
    deviceSignedOut: "Signed out. That device cannot open the app any more.",
    footNote: "Your passwords stay on your PC and are never shown here.",
    pairTitle: "Pair this device", pairLead: "UniNotifier only opens on devices you paired yourself.",
    pairStep1: "In Slack, send: app — or on your PC run: .venv\\Scripts\\python -m uninotifier.web pair",
    pairStep2: "Open the link on this device within 10 minutes, then press Pair.",
    pairStep3: "That's it — add the app to your Home Screen for notifications.",
  },
  ar: {
    today: "اليوم", week: "الأسبوع", courses: "المواد", updates: "التحديثات", me: "أنا", grades: "العلامات",
    need: "شو بدي أجيب؟", plan: "خطة التخرج", reminders: "التذكيرات", attendance: "الحضور",
    record: "الكشف والرصيد", settings: "الإعدادات", back: "رجوع",
    checking: "عم يفحص هسا…", allRunning: "كل إشي شغّال",
    statusSub: "بشوف Moodle والبوابة كل دقيقة.",
    
    
    close: "سكّر",
    offline: "مش قادر أوصل لكمبيوترك هسا. ما رح أعرض بيانات قديمة.", retry: "جرّب كمان مرة",
    staleBar: "مش قادر أوصل لكمبيوترك. بعرض آخر بيانات وبحاول من جديد…",
    actionFailed: "ما زبطت. جرّب كمان مرة، أو استخدم Slack.", saved: "انحفظ.",
    leftToday: "ضايلك {n} أشياء اليوم", oneLeftToday: "ضايلك إشي واحد اليوم", nothingLeftToday: "ما ضايلك إشي اليوم",
    newUpdates: "جديد: {n} تحديثات", newUpdate: "جديد: تحديث واحد", now: "هسا", liveNow: "شغّالة هسا",
    inMin: "بعد {n} دقيقة", inHours: "بعد {h} س و{m} د", online: "أونلاين", onCampus: "بالجامعة", activity: "نشاط",
    nextClass: "المحاضرة الجاية", join: "ادخل", due: "تسليم {x}", reminderAt: "تذكير", noLectures: "ما في محاضرات زيادة هالأسبوع.",
    attendQ: "حضرت محاضرات اليوم؟", attendQOn: "حضرت محاضرات {d}؟", attendAll: "كلهم", attendSome: "غبت عن بعضهم",
    attendNone: "ولا وحدة", attendPick: "اكبس عالمحاضرات يلي غبت عنها", attendSave: "احفظ", attendSaved: "انحفظ الحضور.",
    comingUp: "الجاي", allTasks: "كل المهام", noTasks: "ما في إشي مطلوب. استمتع.",
    left: "باقي {x}", overdue: "متأخر، بس لسا بينقبل", opens: "بيفتح {x}",
    yourWeek: "أسبوعك", termLine: "{n} مواد", noTimetable: "لسا ما في جدول. لما يكون باسورد البوابة محطوط، البوت بيقرأه لحاله.",
    noClassesDay: "ما في محاضرات هاليوم.", section: "شعبة {s}",
    yourCourses: "موادك",
    noCourses: "لسا ما في مواد. بتطلع لما ينقرأ الجدول.",
    nextOn: "الجاية: {x}", todayAt: "اليوم {x}", nothingDue: "ما في إشي مطلوب", soFar: "لحد هسا", midterm: "ميد",
    finalMark: "العلامة النهائية", yourMark: "علامتك", noMarks: "لسا ما في علامات",
    absences: "الغياب", absOf: "{n} من {m} غيابات", abs_ok: "مسموحلك {n} كمان.", abs_last: "مسموحلك وحدة كمان بس.",
    abs_limit: "خلصوا: الغياب الجاي بيحرمك من المادة.", abs_deprived: "فوق الحد.",
    absMore: "غياب زيادة", absLess: "غياب أقل", notCounted: "هالمادة ما بينحسبلها غياب.",
    marksSoFar: "علاماتك لحد هسا", midtermRow: "الميد", courseworkRow: "قبل الفاينل", officialRow: "العلامة النهائية",
    bestReach: "أعلى علامة لسا بتقدر توصلها", changeMarks: "عدّل العلامات", toDo: "المطلوب", latest: "آخر إشي على Moodle",
    openFile: "افتح الملف", openingFile: "عم بفتح الملف…", fileGone: "هالملف مش موجود على الكمبيوتر هلأ.", fileTooBig: "هالملف كبير على التطبيق. افتحه من Moodle.", onMoodle: "Moodle", markDone: "علّمه إنه خلص", doneMark: "خلص", markingDone: "عم بحكي لـ Moodle…",
    markedDone: "تعلّم إنه خلص على Moodle.", markedNotDone: "انشال علامة إنه خلص على Moodle.",
    versionTitle: "نسخة جديدة", versionRow: "UniNotifier", versionLook: "افحص",
    versionSub: "بيدوّر على نسخة جديدة على GitHub. البوت كمان بيدوّر مرة باليوم وبيحكيلك بالشات.",
    versionLooking: "عم يدوّر على نسخة جديدة…", versionCurrent: "معك آخر نسخة.",
    versionOffline: "GitHub مش متاح هسا. جرّب بعدين.",
    versionZip: "هالنسخة منزّلة كملف ZIP، فما بتقدر تحدّث حالها. شوف Updating بالـ README.",
    versionReady: "في نسخة جديدة جاهزة ({n} تغييرات).", versionMore: "…و{n} كمان بـ NEWS.md.",
    versionNote: "بتنزّلها وبتعيد تشغيل البوت، تقريباً دقيقة. إعداداتك وبياناتك بتضل زي ما هي.",
    versionInstall: "حدّث هسا", versionInstalling: "عم يحدّث… التطبيق بيرجع يفتح لحاله لما يرجع البوت.",
    versionLate: "البوت لسا ما رجع. الشات بيحكي شو صار.",
    versionFailed: "ما تحدّث. الشات بيحكي ليش.",
    chatPause: "وقّف إشعارات Slack", chatPauseSub: "التنبيهات بتوصل على هالتطبيق بس. البوت بضل يرد عليك بـ Slack.",
    chatPausedSub: "شغّال: التنبيهات بتوصل هون بس. تنبيهات الأعطال بتضل توصل Slack.",
    chatPausedNow: "وقّفت إشعارات Slack. كل إشي بيوصل هون.", chatBackNow: "رجعت إشعارات Slack.",
    yourReminders: "تذكيراتك", remindMe: "ذكّرني", clearMarks: "امسح يلي كتبته", open: "افتح", courseMissing: "هالمادة مش من مواد هالفصل.",
    nOfTotal: "{n} جديد من آخر مرة فتحت", allCaught: "ما في إشي جديد", markAllRead: "علّم الكل مقروء", readMore: "اقرأ المزيد", showLess: "اعرض أقل",
    all: "الكل", messages: "الرسائل", moodle: "Moodle", marksFilter: "العلامات", other: "غيره",
    groupNew: "جديد", groupToday: "اليوم", groupEarlier: "قبل",
    inboxEmpty: "لسا ما في إشي. الملفات والمنشورات ورسائل الدكاترة بتطلع هون أول ما توصل.",
   
    meSub: "خطتك وأدواتك وإعداداتك", marksTab: "العلامات", meAcademic: "الأكاديمي", meTools: "أدوات", gpaNow: "المعدل", hoursDone: "ساعة خلصت · باقي {n}",
    gradesSub: "الميد والفاينل والمعدل", needSub: "خطط لعلامة أو معدل", planSub: "باقي {n} ساعة · الفصل الجاي",
    remindersSub: "{n} جايين", attendanceSub: "كل المواد مع بعض", recordSub: "كل فصل، والرسوم والدفعات",
    settingsSub: "الإشعارات، المساعدة التلقائية، الشكل",
    gpaWith: "مع هالفصل لحد هسا: {x}", termAverage: "هالفصل لحد هسا", outOf100: "من 100",
    termMarks: "علامات هالفصل", addMark: "ضيف أو عدّل علامة بنفسك", notYet: "لسا مش معروف",
    finalsTitle: "مراقبة الفاينل", finalsOn: "شغّالة · بتفحص كل {n} دقيقة", finalsOff: "مطفية · شغّلها بوقت الفاينلز",
    finalsWindow: "بتشتغل لحالها من {a} لـ {b}", finalsComplete: "نزلت كل علامات الفصل، فوقفت لحالها.",
    finalsWatch: "علامات الفاينل", finalsSub: "بتحكيلك أول ما تنزل علامة أي فاينل.",
    notPublished: "لسا ما نزلت", passedMark: "ناجح", belowPass: "أقل من علامة النجاح {p}",
    gradesNotRead: "لسا ما انقرأت. افحص علاماتك هسا.", checkGrades: "افحص علاماتي هسا",
    checkGradesStarted: "عم بقرأ علاماتك، والنتيجة بتوصلك عالشات (وإذا البوابة طلبت كود، جاوب هناك).",
    inOneCourse: "بمادة وحدة", forGpa: "لمعدل", course: "المادة", beforeFinal: "علاماتك قبل الفاينل",
    outOf: "من", wantMark: "العلامة يلي بدك ياها", needInFinal: "عشان {t} بدك", ofFinal: "من {w} بالفاينل",
    needPct: "يعني {p}% من الفاينل.", secured: "مضمونة، مهما جبت بالفاينل.",
    outOfReach: "مش ممكنة: الفاينل كله {w} بس.", typeMarks: "اكتب علاماتك قبل الفاينل عشان تشوف.",
    atGlance: "كل العلامات بنظرة", needs: "بدها {x}", hard: "صعبة", stretch: "بدها جهد", reachable: "ممكنة", safe: "مضمونة تقريباً",
   
    thisTermScope: "هالفصل", cumulativeScope: "التراكمي", targetGpa: "الهدف", calculate: "احسب",
    st_secured: "مضمون.", st_reachable: "ممكن.", st_out_of_reach: "مش ممكن هالفصل.",
    st_done: "كل المواد إلها علامة أصلاً.", st_no_base: "بدها معدلك التراكمي: افتح Transcript مرة بـ Slack.",
    eachNeeds: "كل مادة لسا ما إلها علامة بدها تقريباً {x}.", anything: "أي علامة", maxIs: "أعلى إشي ممكن {x}",
    endsAt: "بتخلص على {s} بهالفصل، و{c} تراكمي.",
    yourDegree: "تخرّجك", hoursLeft: "باقي {n} ساعة", hoursLeftAfter: "باقي {n} ساعة بعد هالفصل",
    ofDegree: "{a} من {b}", passed: "ناجح", thisTermShort: "هالفصل", leftShort: "ضايل",
    nextTerm: "الفصل الجاي", suggest: "اقتراح لـ {h} ساعة", hours: "الساعات", notYetWhy: "لسا مش هلأ، وليش",
    register: "سجّل عني", registerSub: "بسجّل موادك عنك، حتى وانت نايم",
    tabRegister: "التسجيل", gRegNone: "ما قدرت أقرأ صفحة التسجيل تبعتهم.", gRegClosed: "التسجيل لسا مش مفتوح.",
    gRegHeld: "مسجّل هلأ", gRegEmpty: "لسا ما سجّل ولا مادة.", gRegUnconfirmed: "مش مثبّت",
    gRegCould: "شو ممكن يسجّل", gRegNoOptions: "ما في اشي مناسب من موادهم المفتوحة هلأ.",
    gRegNote: "قراءة بس. ما بسجّل ولا بغيّر اشي لأي صديق.",
    regInfo: "كيف بيشتغل",
   
    regIntroInfo: "بتجاوب كم سؤال قصير: أي مواد، أي أيام، أي وقت. بعدين بقرأ البوابة وبرجيك الجداول يلي ممكن أعملها. ما بتغيّر اشي على البوابة لحد ما تكبس زر وتأكّد.",
    reg1TitleInfo: "بتظهر بس المواد يلي خطتك الدراسية بتسمحلك تاخدها هسا. اختارها بنفسك، أو خلّيني أختار يلي بتناسب أجوبتك أكثر.",
    reg2TitleInfo: "الأيام يلي بتحبها رغبة مش شرط. بستخدمها لأختار بين جداول متساوية. اتركها فاضية إذا ما فرقت معك.",
    reg3TitleInfo: "بحاول أبعدك عن هالأيام. إذا مادة بتنعطى بس بواحد منها، بقلك قبل ما أضيفها.",
    reg4TitleInfo: "بحاول أخلي محاضراتك بين هالأوقات. محاضرة برا الوقت شوي بتنعرض عليك، ما بتنأخذ بالسكوت.",
    reg5TitleInfo: "أحياناً ما بتتحقق كل اختياراتك مع بعض. هون بتقرر شو أعمل وقتها.",
    reg6TitleInfo: "الفحص بيقرأ البوابة بس وما بيغيّر اشي. ابدأ المراقبة بتضل تشوف لحد ما يفتح التسجيل، وبعدين بتشتغل على اختياراتك.",
    regAutoInfo: "بشوف كل المواد يلي بتقدر تاخدها وبختار يلي بتناسب أيامك وأوقاتك أكثر، لحد عدد الساعات يلي حطيته.",
    regMineInfo: "بتعلّم المواد يلي بدك ياها. النجمة يعني هاي المادة لازم تكون بجدولك، وبتنازل عن رغبات ثانية قبل ما أتنازل عنها.",
    regHoursTitleInfo: "عدد الساعات المعتمدة يلي بدك تكون مسجّلها بالمجموع بعد التسجيل.",
    regMaxDaysInfo: "أكثر عدد أيام بتقبل تداوم فيها بالأسبوع. الشعب أونلاين ما بتنحسب يوم دوام.",
    regFirstInfo: "بحاول ما أحط محاضرة قبل هالوقت.",
    regLastInfo: "بحاول أنهي يومك قبل هالوقت.",
    regAskInfo: "إذا ما في جدول مناسب بالضبط، برجيك أقرب واحد وشو بيتنازل عنه. ما بسجّل اشي لحد ما تقول أيوا. إذا ما رديت ما بعمل اشي.",
    regGoInfo: "إذا ما في جدول مناسب بالضبط، بآخذ الأقرب وبقلك شو غيّرت. استخدمها إذا رح تكون نايم وقت ما يفتح التسجيل.",
    regChangesInfo: "حذف يعني مادة مسجّلها هسا رح تطلع من جدولك. إضافة يعني مادة رح تنضاف. بتشوف هاد قبل ما يصير أي اشي.",
    regWatchInfo: "من هسا لحد نهاية هالمدة بشيك البوابة كل 30 ثانية وهي مسكّرة، وببلش أول ما تفتح. بعدها بيوقف لحاله. بتقدر تطفيه بأي وقت.",
   
    regLetApp: "خلي التطبيق يختار", regTagRules: "قواعد: بلتزم فيها دايماً", regTagWishes: "رغبات: بحاول، وممكن أتنازل عنها",
    regNoWishes: "ولا وحدة. التطبيق بيختار.",
    regWishesInfo: "القواعد هي يلي بلتزم فيها دايماً: المواد والساعات وإني أسألك أول. الرغبات هي أيام وأوقات بتفضلها. بحاول أحققها، وإذا ما ضبطت كلها بآخذ أقرب جدول وبقلك شو تنازلت عنه. اترك أي رغبة فاضية وبيختار التطبيق الأنسب إلك.",
    regSt_waiting: "التسجيل لسا ما فتح. بشيك البوابة كل 30 ثانية وببلش أول ما يفتح. بتقدر تطفيني بأي وقت.",
    regSt_working: "التسجيل مفتوح. عم أشوف المواد والشعب هسا وببعتلك رسالة لما أخلص.",
    regSt_asks: "ما في جدول بناسب كل اختياراتك. تحت أقرب جدول وشو بيتنازل عنه. ما بسجّل اشي لحد ما تقول أيوا.",
    regSt_done: "خلصت. جدولك هو أقرب واحد قدرت أعمله لاختياراتك. غيّر اختياراتك إذا بدك أشوف من جديد.",
    regSt_off: "ما في اشي شغّال. ما بعمل اشي لحد ما تكبس افحص وابدأ.",
    onlineTag: "أونلاين",
    regStyle: "كيف أرتب أسبوعي", regStyleFew: "أقل أيام", regStyleLight: "أيام أخف",
    regRuleFew: "أقل أيام دوام، حتى لو كانت الأيام طويلة.", regRuleLight: "أيام أخف، حتى لو صارت أكثر.",
    regStyleInfo: "خلي التطبيق يختار: بختار يلي بناسب باقي أجوبتك، وغالباً أقل أيام. أقل أيام: كل محاضراتك بأقل عدد أيام ممكن. أيام أخف: المحاضرات موزعة على أيام أكثر فما يكون في يوم طويل. هاي رغبة مش شرط: موادك والأوقات يلي حددتها بتيجي أول.",
    gFees: "الرسوم", gFeesDue: "عليه {n} دينار", gFeesCredit: "له {n} دينار", gFeesClear: "ما عليه اشي",
    barred: "محروم", tapToOpen: "اكبس لتفتح", typedMark: "كتبتها انت", reminderWord: "تذكير",
    regBrowse: "مواد البوابة", regBrowseInfo: "كل مادة بتعرضها البوابة إلك مع شعبها: مين بيدرّسها ومتى وين وكم مقعد ضايل. اختار شعبة وبتظهرلك كخيار فوق. الشعبة الممتلئة أو المسكّرة بتقدر تراقبها: لو انفتح مقعد التطبيق بيبدّل لإلها. ما بيتغيّر شي على البوابة إلا لما تسجّل خيار.",
    regYours: "عندك إياها", regChoose: "اختار", regWatchIt: "راقب", regSeats: "{n} مقعد", regOpenWord: "مفتوحة", regFull: "ممتلئة", regClosedSec: "مسكّرة",
    regNoSections: "ما في شعب لسا", regNoTimetable: "ما في شعب إلها، فما في إشي تسجّله.", regOpenCount: "{n} مفتوحة", regCantTake: "ما بتقدر تسجّلها ({n})", regSection: "شعبة {s}", regYourChoice: "اختيارك: {x}",
    regWaitsNote: "هي ممتلئة هلأ. التطبيق بيراقبها وبيبدّل لما ينفتح مقعد.", regWatchSwap: "راقب وبدّل",
    save: "احفظ",
    removeTyped: "شيله",
    changeLimit: "غيّر الغيابات المسموحة", limitAbout: "كم غياب بتسمح هالمادة. العادي {n}؛ غيّره إذا الدكتور حكى غير هيك.", limitRule: "ارجع للعادي ({n})",
    regTabCourses: "المواد", regTabSchedule: "الجدول", regTabChoices: "اختياراتي", regLocked: "التسجيل شغّال، فاختياراتك مقفلة. سكّره عشان تعدّل.",
    regCheckedAt: "انفحص {x}", regYouMayTake: "بتقدر تاخد", regNoLookYet: "افحص البوابة عشان أطلعلك الجداول الممكنة.",
   
    reg1Title: "أي مواد؟",
    reg2Title: "أي أيام بتحب تداوم؟",
    reg3Title: "أي أيام بتفضل ما تداوم؟",
    reg4Title: "أي وقت بالنهار؟",
    reg5Title: "إذا ما في اشي مناسب بالضبط",
    reg6Title: "شوف وابدأ",
    regAuto: "خلي التطبيق يختار",
    regMine: "أنا بختار",
    regMust: "لازم", regHoursTitle: "كم ساعة؟", regHoursUnit: "{n} ساعات",
    regNoCourses: "لسا ما بشوف المواد يلي بتسمحلك. افتح الخطة الدراسية أول.",
    regMaxDays: "أيام الدوام",
    regFirst: "أول محاضرة مش قبل", regLast: "بدي أروح قبل",
    regAsk: "اسألني أول",
    regGo: "كمّل",
    regCheck: "شوف البوابة هلأ", regChecking: "عم بشوف البوابة…",
    regClosed: "التسجيل لسا مش مفتوح.", regNoAnswer: "البوابة ما ردت.",
    regOption: "خيار {n}", regChanges: "شو بيتغير", regAdd: "إضافة: {x}", regDrop: "حذف: {x}", regGives: "بيتنازل عن: {x}",
    regNoChange: "ما في تغيير: هاد جدولك هلأ.", regUse: "سجّل هاد", regSure: "أيوا، غيّر جدولي هلأ",
    regNothing: "ما في اشي مناسب هلأ.", regTry: "اشيا ممكن تغيّرها:",
    regWatch: "ظل يراقب لمدة", regH8: "8 ساعات", regD1: "يوم", regD3: "3 أيام", regD7: "أسبوع",
    regStart: "ابدأ المراقبة", regOn: "اشتغل",
    regWaiting: "بستنى التسجيل يفتح",
    regWorking: "عم بشتغل على جدولك",
    regAsks: "بدي موافقتك",
    regYes: "أيوا، سجّله", regNo: "لا، وقّف", regDone: "خلص",
    termDoneTitle: "خلص الفصل", termDoneSub: "نزلت كل علامات النهائي ({n}). الفصل الجاي بيظهر هون أول ما تحطه البوابة.", regBannerTitle: "التسجيل مفتوح", regBannerSub: "شوف شو بتقدر تضيف",
    regOff: "مطفي", regTurnOff: "طفّيه",
    regRuleAuto: "أنا بختار موادك، لحد {n} ساعات.", regRuleMine: "لحد {n} ساعات من: {x}.", regRulePrefer: "بتحب تداوم {x}.",
    regRuleAvoid: "بتفضل ما تداوم {x}.", regRuleMax: "على الأكثر {n} أيام دوام.", regRuleFirst: "ولا محاضرة قبل {x}.",
    regRuleLast: "بتروح قبل {x}.", regRuleAsk: "إذا ما في اشي مناسب بالضبط، بسألك أول.", regRuleGo: "إذا ما في اشي مناسب بالضبط، بآخذ الأقرب.", regIntro: "جاوب كم سؤال. برجيك شو رح أعمل قبل ما أعمل أي اشي.",
    regBegin: "ابدأ", regLogin: "اسم المستخدم وكلمة سر البوابة مش مضبوطين.",
    planNote: "هون التطبيق بيخطط بس. عشان يسجّل عنك استخدم \"سجّل عني\"، أو سجّل على البوابة بإيدك.",
    openPortal: "افتح بوابة التسجيل", planDone: "ما ضايلك إشي تسجّله، مبروك!",
    planShort: "قدرت أعبّي {h} ساعة بس من المواد المفتوحة.", stillToTake: "كل إشي ضايلك تاخذه",
    thisTermTitle: "هالفصل", completes: "بيخلصوا لما تنجح هالفصل", placementTitle: "امتحانات المستوى",
    placementDone: "كلهم خالصين", degreeMissing: "افتح 📜 Transcript مرة وحدة بـ Slack، وبعدها خطتك بتطلع هون.",
    readOn: "من كشف العلامات يلي انقرأ {x}", retake: "إعادة", failedBefore: "راسب قبل",
    pickN: "اختار {n} مواد", pickOne: "اختار مادة وحدة", pickH: "اختار {h} ساعات", hrs: "{h} ساعات", hr: "ساعة",
    exempt: "معفى (نجح بالامتحان)", tookPassed: "أخذ المادة ونجح فيها", takingNow: "بياخذ المادة هالفصل",
    mustRetake: "رسب بالمادة: لازم يعيدها", toTake: "المادة لسا ضايلة",
    reason_prereq: "بعد {x}", reason_senior: "بعد ما تنجح 90 ساعة، وبموافقة رئيس القسم",
    reason_military: "بالفصل الأخير بس", reason_status: "شوف حالتها على البوابة",
    reason_if: "إذا نجحت بـ {x} هالفصل", unknownPrereq: "في متطلب سابق مش بخطتك، تأكد منه",
    kind_retake: "إعادة", kind_remedial: "استدراكي", kind_elective: "اختياري", approval: "بدها موافقة",
    planNote_f: "هون التطبيق بيخطط بس. عشان يسجّل عنك استخدمي \"سجّل عني\"، أو سجّلي على البوابة بإيدك.",
    planDone_f: "ما ضايله إشي يسجّله.", stillToTake_f: "كل إشي ضايله ياخذه",
    completes_f: "بيخلصوا لما ينجح هالفصل", reason_senior_f: "بعد ما ينجح 90 ساعة، وبموافقة رئيس القسم",
    reason_if_f: "إذا نجح بـ {x} هالفصل", unknownPrereq_f: "في متطلب سابق مش بخطته",
    comingUpN: "{n} جايين", noReminders: "ما في تذكيرات لسا. اكبس + عشان تضيف.", later: "بعدين",
    snooze: "أجّل ساعة", delete: "احذف", deleteConfirm: "أحذف هالتذكير؟", deleted: "انحذف.",
    snoozed: "تأجّل ساعة.", openTasks: "المهام المفتوحة",
    newReminder: "تذكير جديد", reminderPlaceholder: "بشو بدك أذكّرك؟", when: "إمتى",
    in1h: "بعد ساعة", tonight: "الليلة", tomorrow: "بكرا", beforeDue: "قبل التسليم",
    campusDay: "يوم الدوام الجاي", beforeLecture: "قبل المحاضرة الجاية", pickTime: "اختار يوم ووقت",
    setFor: "ذكّرني {x}", setReminder: "حط التذكير", reminderSet: "انحط التذكير على {x}.",
    editReminder: "عدّل التذكير", reminderChanged: "تعدّل التذكير: {x}.",
    quietHours: "ساعات الهدوء", quietOffSub: "مطفية: الإشعارات بتوصل بأي ساعة.",
    quietOnSub: "{a} – {b}: بس تذكيراتك بتوصل، والباقي بيستنى وبيوصل بإشعار واحد.",
    quietFrom: "من", quietTo: "لـ",
    codeTitle: "كود التحقق للبوابة", codeLead: "بوابة التسجيل بعتتلك كود برسالة أو إيميل. اكتبه هون عشان يكمّل الدخول.",
    codeRejected: "البوابة ما قبلت هالكود. اكتب الكود الجديد يلي بعتته.", codeField: "الكود",
    codeSend: "ابعت الكود", codeSent: "انبعت الكود. عم بدخل…", codeMinutes: "بيستنى تقريباً {n} دقايق كمان.",
    signinTitle: "تسجيل دخول Microsoft", signinNumberLead: "انتهت جلسة البوابة. افتح Microsoft Authenticator واكتب الرقم اللي بالإشعار.",
    signinApproveLead: "انتهت جلسة البوابة. افتح Microsoft Authenticator واكبس Approve.",
    signinSms: "ابعتلي كود برسالة بدالها", signinSmsSent: "الكود جاي برسالة نصية.",
    signinCodeLead: "Microsoft بعتتلك كود تحقق برسالة نصية. اكتبه هون.",
    signinRejected: "Microsoft ما قبلت هالكود. اكتب آخر كود وصلك.",
    timetablePicture: "صورة الجدول", holdToSave: "على التلفون، اكبس على الصورة وطوّل عشان تحفظها.",
    savePdf: "احفظ PDF", noTimetablePicture: "لسا ما في جدول نرسمه.",
    writeFirst: "اكتب التذكير أول.", pickFirst: "اختار الوقت أول.",
    attendanceSum: "{n} غيابات هالفصل", attendanceSum1: "غياب واحد هالفصل", attendanceClose: "{n} غيابات هالفصل · في مادة قربت",
    recordDay: "سجّل يوم كامل", recordDayHint: "اكبس عالمحاضرة يلي غبت عنها. حفظة وحدة لليوم كله.",
    saveAbsences: "احفظ {n} غيابات", saveAbsence: "احفظ غياب واحد", attendedAll: "حضرتهم كلهم",
    everyCourse: "كل المواد", noAbsences: "لسا ما في مواد بينحسبلها غياب.",
    answered_all: "حضرت الكل", answered_some: "غبت عن بعضها", answered_none: "غبت عن الكل",
    balance: "الرصيد", balanceUpdated: "تحدّث {x}", nothingDue: "ما عليك إشي.", amountDue: "عليك {x} دينار",
    credit: "إلك {x} دينار", everyTerm: "كل الفصول", termGpa: "الفصل · التراكمي", failedNote: "راسب ولسا ما أعدتها: {x}.",
    recordMissing: "افتح 📜 Transcript و💰 Balance مرة بـ Slack، وبعدها بيطلعوا هون.",
    guest: "شوف كشف صاحبك", guestSub: "كشف طالب ثاني، مرة وحدة",
    guestLead: "كشفه ومعدله والمعدل يلي بيلزمه، بنقرأهم مرة وحدة من بوابة التسجيل. ولا إشي من حسابك بيتغيّر.",
    guestId: "الرقم الجامعي تبعه", guestPassword: "باسورد البوابة تبعه", guestStart: "ادخل بحسابه",
    guestPrivacy: "الباسورد بينستخدم لهالدخول بس: ما بينحفظ، ما بينكتب بالسجل، وما بيطلع. وكشفه بينمسح بعد {n} دقيقة من قراءته، أو لما تطلع من حسابه.",
    guestSigning: "عم بدخل بحساب {u}…", guestSigningSub: "عم بقرأ بوابة التسجيل. بياخد لحد دقيقة.",
    guestCodeTitle: "كود التحقق", guestCodeSub: "البوابة بعتت لـ {u} كود برسالة أو إيميل. اطلبه منه.",
    guestCodeRejected: "البوابة ما قبلت هالكود. اطلب منه الكود الجديد.", guestCode: "الكود",
    guestSendCode: "ابعت الكود", guestCancel: "إلغاء", guestTryAgain: "جرّب كمان مرة",
    guestErr_refused: "البوابة ما خلّته يدخل.", guestErr_down: "البوابة واقفة أو عليها صيانة. جرّب بعدين.",
    guestErr_unreadable: "دخلنا، بس ما قدرنا نقرأ كشفه.", guestErr_crashed: "ما زبط البحث. الأمر /guest على Slack لسا شغّال.",
    guestOf: "الضيف {u}", guestSignOut: "اطلع من حسابه", guestSignedOut: "طلعت من حسابه. ولا إشي إله ضل محفوظ.",
    guestForgets: "بينمسح لحاله الساعة {x}.", guestNeedId: "اكتب رقمه الجامعي والباسورد أول.",
    cgpaNow: "المعدل التراكمي", portalShows: "البوابة بتعرض {x}", passedHours: "الساعات الناجحة", statusLabel: "الحالة", major: "التخصص",
    targetTitle: "المعدل المطلوب", targetLead: "المعدل يلي بيلزمه عشان يوصل تراكمي {x}:", otherTarget: "غير",
    thisTermN: "هالفصل", nextTermN: "الفصل الجاي", plusOne: "{x} + يلي بعده", plusTwo: "{x} + الفصلين يلي بعده",
    v_secured: "مضمون", v_pass: "بيكفي ينجح بكل المواد", v_out: "مستحيل ({x})",
    guestRule: "قوانين الجامعة: العلامة تحت 35 بتنحسب 35، والمادة المعادة بتشيل المحاولة القديمة.",
    owedTitle: "راسب ولسا ما نجح فيها", retakingNow: "عم يعيدها هالفصل", inProgress: "هالفصل",
    together: "فاضيين مع بعض", bestTime: "أحسن وقت تلتقوا فيه", bestCampus: "إنتو الثنين بالجامعة، بين المحاضرات.",
    bestEdge: "واحد فيكم بيخلص والثاني بيبلش بعده بشوي: واحد بيستنى شوي والثاني بيجي بكير شوي.",
    bothDays: "إنتو الثنين بالجامعة يوم {d}.", noBothDays: "ولا مرة بتكونوا بالجامعة بنفس اليوم.",
    noTogether: "ما في وقت بتكونوا فيه بالجامعة وفاضيين مع بعض.", you: "إنت", them: "هو",
    freeKey: "فاضيين مع بعض", campusKey: "بالجامعة", sharedTitle: "مواد بتاخدوها إنتو الثنين", sameSection: "نفس الشعبة",
    otherSection: "شعبة ثانية", noTheirTimetable: "ما قدرنا نقرأ جدوله، فما رح يطلع وقت الفراغ المشترك.",
    meetNote: "التقي بصاحبك", durationHM: "{h} س {m} د", durationH: "{h} س", durationM: "{m} د",
    gradTitle: "متوقع يتخرج", gradComplete: "كل مواد الخطة ناجح فيها.",
    gradThisTerm: "هالفصل آخر فصل، إذا نجح بكل إشي.",
    gradLeft: "باقي {n} ساعة بعد هالفصل، بدون صيفي.", gradFast: "مع الصيفي: {x}",
    notWithin: "مش خلال الفصول الجاية: زيد ساعات.", plannerTitle: "قسّم فصولك",
    plannerTitle_f: "قسّم فصوله", termsUsed: "{n} فصول", termsUsed1: "فصل واحد",
    plannerHint: "مواد هالفصل محسوبة ناجحة. الفصل العادي من 12 لـ 18 ساعة، وفصل التخرج لحد 21؛ الصيفي 6 أو 9، و12 بس إذا كان الأخير.",
    presetNoSummer: "بدون صيفي", presetFast: "الأسرع", skipTerm: "ولا إشي", skippedTerm: "مش هالفصل",
    leftAfter: "بيضل {n} ساعة بعده", gradHere: "التخرج 🎓",
    tabOverview: "ملخص", tabDegree: "الخطة", tabTerms: "الكشف", tabTogether: "الفراغ",
    termMarksTitle: "علامات هالفصل", publishedOf: "نزل {a} من {b}", avgSoFar: "المعدل لهلأ {x}",
    notOut: "لسا ما نزلت", noPlan: "ما قدرنا نقرأ خطته الدراسية من البوابة.",
    pushTitle: "الإشعارات", pushThisDevice: "إشعارات التلفون",
    pushOnSub: "شغّالة: كل إشي بيوصل عالشات، حتى لو التطبيق مسكّر.", pushOffSub: "مطفية على هالجهاز.",
    pushUnsupported: "هالمتصفح ما بيقدر يستقبل إشعارات.",
    pushHomeScreen: "على الآيفون، الإشعارات بتشتغل بس بالتطبيق يلي على الشاشة الرئيسية: مشاركة ← إضافة للشاشة الرئيسية، وافتحه من هناك.",
    pushBlocked: "الإشعارات مسكّرة لهالتطبيق. افتحها من إعدادات التلفون ← الإشعارات.",
    pushDenied: "ما سمحت بالإشعارات.", pushOnNow: "الإشعارات صارت شغّالة على هالجهاز.",
    pushOffNow: "الإشعارات انطفت على هالجهاز.", pushTest: "ابعت إشعار تجريبي",
    pushTestSent: "انبعت، لازم يوصل خلال ثواني.", pushTestNone: "ما في جهاز استقبله. شغّل الإشعارات أول.",
    pushKeyBroken: "الإشعارات ما بتقدر تشتغل: ملف مفتاح الإشعارات على الكمبيوتر خربان (data/web_push_key.pem).",
    helpTitle: "مساعدة تلقائية", watchesTitle: "المراقبة",
    autoCheckIn: "سجّل حضوري عني",
    autoCheckInSub: "بيحطك حاضر بمحاضرات الأونلاين حتى لو غبت، فطفّيه قبل ما تغيب.",
    autoRegister: "سجّل عني", autoRegisterSub: "بيخلي التطبيق يراقب البوابة وبسجّل موادك لما تبدأه. إذا طفّيته ما بيشتغل اشي وأي اشي شغال بيوقف.",
    autoMarkDone: "علّم الملفات إنها خالصة", autoMarkDoneSub: "بيعلّم ملفات المحاضرات المحفوظة عالموودل. الدكتور بيشوفها، وما بيقرب عالكويزات والواجبات.",
    midtermWatch: "علامات الميد", midtermSub: "بيحكيلك أول ما تنزل علامة ميد.",
    look: "الشكل", language: "اللغة", theme: "الألوان", auto: "تلقائي", light: "فاتح", dark: "غامق",
    motion: "تقليل الحركة", motionSub: "أنيميشن أقل", devices: "الأجهزة", seen: "آخر استخدام {x}",
    thisDevice: "هالجهاز", signOut: "سجّل خروج من هالجهاز",
    signOutSub: "اكبس على أي جهاز عشان تسمّيه أو تطلّعه. الجهاز اللي بتطلّعه بده رابط ربط جديد من كمبيوترك عشان يرجع.",
    homeScreenApp: "تطبيق الشاشة الرئيسية", getsNotifications: "بتوصله إشعارات", anotherDevice: "جهاز ثاني",
    deviceGone: "هالجهاز مش مسجّل دخول هسا.", deviceNameField: "الاسم اللي بدك إياه", saveName: "احفظ الاسم",
    deviceBrowser: "الجهاز", devicePaired: "انربط", deviceUsed: "آخر استخدام", on: "شغّال", off: "طافي",
    forgetDevice: "طلّع هالجهاز", forgetSure: "اكبس كمان مرة عشان تطلّعه للأبد",
    forgetSub: "ما رح يفتح التطبيق بعدها وما رح توصله إشعارات. بس رابط ربط جديد من كمبيوترك برجّعه.",
    deviceSignedOut: "طلع. هالجهاز ما بقدر يفتح التطبيق بعد هيك.",
    footNote: "باسورداتك بتضل على كمبيوترك وما بتطلع هون أبداً.",
    pairTitle: "اربط هالجهاز", pairLead: "UniNotifier بيفتح بس على الأجهزة يلي إنت ربطتها بنفسك.",
    pairStep1: "ابعت app بـ Slack، أو على كمبيوترك شغّل: .venv\\Scripts\\python -m uninotifier.web pair",
    pairStep2: "افتح الرابط على هالجهاز خلال 10 دقايق، واكبس اربط.",
    pairStep3: "خلص! ضيف التطبيق للشاشة الرئيسية عشان الإشعارات.",
  },
};

const ICONS = {
  today: ["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M12 7v5l3 2"],
  week: ["M3 5h18v16H3z", "M16 3v4", "M8 3v4", "M3 10h18"],
  courses: ["M4 19.5A2.5 2.5 0 0 1 6.5 17H20", "M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"],
  updates: ["M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9", "M13.7 21a2 2 0 0 1-3.4 0"],
  me: ["M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8z", "M4 21c0-4 4-6 8-6s8 2 8 6"],
  grades: ["M12 3l2.6 5.6 6 .7-4.5 4.1 1.2 6L12 16.5 6.7 19.4l1.2-6L3.4 9.3l6-.7z"],
  need: ["M4 20h16", "M7 16v-6", "M12 16V5", "M17 16v-4"],
  plan: ["M3 7l9-4 9 4-9 4z", "M7 9v5c0 1.7 2.2 3 5 3s5-1.3 5-3V9"],
  reminders: ["M12 8v4l2 2", "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M4 4l3-1", "M20 4l-3-1"],
  attendance: ["M9 11l3 3 8-8", "M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9"],
  record: ["M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z", "M14 3v5h5", "M9 13h6", "M9 17h6"],
  settings: ["M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z", "M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"],
  file: ["M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z", "M14 3v5h5"],
  task: ["M9 11l3 3 8-8", "M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9"],
  chat: ["M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"],
  bell: ["M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"],
  clock: ["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M12 7v5l3 2"],
  check: ["M5 12l5 5 9-10"],
  cross: ["M18 6L6 18", "M6 6l12 12"],
  plus: ["M12 5v14", "M5 12h14"],
  minus: ["M5 12h14"],
  out: ["M14 4h6v6", "M20 4l-9 9", "M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"],
  refresh: ["M21 12a9 9 0 1 1-3-6.7L21 8", "M21 3v5h-5"],
  trash: ["M3 6h18", "M8 6V4h8v2", "M19 6l-1 14H6L5 6"],
  snooze: ["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M12 7v5l3 2", "M16 3h5v5"],
  edit: ["M12 20h9", "M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"],
  image: ["M4 4h16v16H4z", "M8.5 10a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3z", "M20 15l-5-5L5 20"],
  chevron: ["M9 6l6 6-6 6"],
  backArrow: ["M15 18l-6-6 6-6"],
  signout: ["M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4", "M16 17l5-5-5-5", "M21 12H9"],
  register: ["M9 4h6v3H9z", "M7 5H6a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1h-1", "M9 14l2 2 4-4"],
  guest: ["M9 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8z", "M1 21c0-4 3.6-6 8-6s8 2 8 6", "M16 4.2a4 4 0 0 1 0 7.6", "M19 15.3c2.4.8 4 2.6 4 5.7"],
  down: ["M6 9l6 6 6-6"],
  lock: ["M6 11h12a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-8a1 1 0 0 1 1-1z", "M8 11V7a4 4 0 0 1 8 0v4"],
  phone: ["M7 2h10a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2z", "M11 18h2"],
  tablet: ["M5 2h14a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2z", "M11 18h2"],
  computer: ["M4 4h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z", "M2 20h20"],
};

// Each address: the place of the bar it belongs to, the data it needs (and may show without), where Back goes.
const ROUTES = {
  today: { place: "today", needs: [] },
  week: { place: "today", needs: ["week"] },
  courses: { place: "courses", needs: ["courses"], optional: ["grades", "week"] },
  course: { place: "courses", needs: ["courses"], back: "courses" },
  updates: { place: "updates", needs: ["inbox"] },
  me: { place: "me", needs: [], optional: ["degree"] },
  grades: { place: "courses", needs: ["grades"] },
  need: { place: "courses", needs: ["grades"], back: "grades" },
  plan: { place: "me", needs: ["degree"], optional: ["plan"], back: "me" },
  reminders: { place: "today", needs: ["tasks"], back: "today" },
  attendance: { place: "courses", needs: ["week"] },
  record: { place: "me", needs: ["record"], back: "me" },
  guest: { place: "me", needs: ["guest"], back: "me" },
  settings: { place: "me", needs: ["settings"], back: "me" },
  register: { place: "me", needs: ["register"], back: "me" },
};
const ALIASES = { inbox: "updates", tasks: "reminders", degree: "plan", finals: "grades", code: "today", signin: "today" };   // old addresses; #code, #signin: sign-in notifications
const PLACES = ["today", "courses", "updates", "me"];
const DESK = ["today", "week", "courses", "updates", null, "grades", "attendance", "plan", "register", "reminders", "record", "guest"];
const EXTRA = { inbox: "/api/inbox", degree: "/api/degree", settings: "/api/settings", tasks: "/api/tasks", week: "/api/week",
                courses: "/api/courses", grades: "/api/grades", plan: "/api/plan", record: "/api/record", guest: "/api/guest", register: "/api/register" };
const REFRESH_MS = 60 * 1000;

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

let skipStagger = false;                           // a screen change animates as a whole: its cards do not also rise one by one
let animating = false;                              // only a screen's first showing animates in

function enter(el, index) {
  if (!animating) return el;
  el.classList.add("enter");
  el.style.setProperty("--i", String(Math.min(index, 6)));
  return el;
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

function fmtSpan(seconds) {
  const rtf = new Intl.RelativeTimeFormat(prefs.lang, { numeric: "auto" });
  const abs = Math.abs(seconds);
  if (abs < 3600) return rtf.format(Math.round(seconds / 60), "minute");
  if (abs < 48 * 3600) return rtf.format(Math.round(seconds / 3600), "hour");
  return rtf.format(Math.round(seconds / 86400), "day");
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

function courseName(item) {
  return inLang(item.course, item.course_ar);
}

function hours(n) {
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
  return h("small", { class: "four num", text: "≈ " + (Number(value) / 25).toFixed(2) + " / 4" });
}

function num(value) {
  if (value === null || value === undefined) return "—";
  const n = Number(value);
  return Number.isInteger(n) ? String(n) : n.toFixed(1).replace(/\.0$/, "");
}

function modeText(mode, place) {
  if (/online/i.test(mode || "")) return t("online");
  if (/activity/i.test(mode || "")) return t("activity");
  return place || t("onCampus");
}

function modeClass(mode) {
  return /online/i.test(mode || "") ? "online" : /activity/i.test(mode || "") ? "activity" : "campus";
}

function joinNames(list) {
  return list.join(prefs.lang === "ar" ? "، " : ", ");
}

// ------------------------------------------------------------------ data

const app = { tab: "today", arg: "", data: null, failed: {}, filter: "all", paired: null, error: false, loadedAt: 0,
              notice: "", busy: {}, changedAt: {}, seen: {}, prefetched: false, inbox: null, degree: null, settings: null,
              tasks: null, week: null, courses: null, grades: null, plan: null, record: null, planHours: null,
              weekDay: null, attendPick: null, recordPick: null, sheet: null, need: null, updatesSince: 0, guest: null,
              guestTarget: null, guestTimer: null, guestTab: "overview", guestPlanHours: null,
              seenAt: 0, seenMarked: false };          // seenAt: read at the start (boot)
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
      headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(payload || {}) });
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
    const response = await fetch(path, Object.assign({ credentials: "same-origin", headers: { Accept: "application/json" },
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
    app[tab] = extra;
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
  post("/api/timing", { page: Math.round(nav.responseEnd || 0), script: ended("/app.js"), css: ended("/app.css"),
    font: ended("/fonts/ReadexPro.ttf"), ready: Math.round(nav.domInteractive || 0), boot: Math.round(BOOT),
    origin: Math.round(performance.timeOrigin || 0),
    stored: Math.round(opening.stored), screen: Math.round(opening.screen), fresh: fresh < 0 ? -1 : Math.round(fresh),
    worker: Boolean(navigator.serviceWorker && navigator.serviceWorker.controller),
    fetched: (nav.transferSize || 0) > 0 }).catch(() => null);
}

function prefetchTabs() {
  /* The main screens' data is fetched once, soon after the first, so moving between them is at once and smooth. */
  if (app.prefetched || !app.paired) return;
  app.prefetched = true;
  setTimeout(() => ["week", "courses", "inbox", "tasks"].forEach((key) => { if (!app[key]) loadTab(key); }), 1200);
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
    if (data) { app.data = data; app.error = false; clearTimeout(retryTimer); retryTimer = null; app.loadedAt = Date.now(); prefetchTabs(); offerCode(data.code, app.wantCode); offerSignin(data.signin, app.wantSignin); app.wantCode = app.wantSignin = false; }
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
  document.querySelectorAll(".toast").forEach((old) => old.remove());
  if (app.notice) document.body.append(h("div", { class: "toast", role: "status", "aria-live": "polite", text: app.notice }));
}

function unreadCount() {
  const items = (app.inbox && app.inbox.items) || [];
  return items.filter((e) => e.at > app.seenAt).length;
}

function markRead() {
  const items = (app.inbox && app.inbox.items) || [];
  const newest = items.reduce((top, e) => Math.max(top, e.at || 0), 0);
  app.seenAt = Math.max(app.seenAt, newest, Date.now() / 1000);
  app.seenMarked = true;
  store.set("seenUpdates", app.seenAt);
}

// ------------------------------------------------------------------ actions

async function flip(name, on) {
  if (app.busy[name]) return;                            // one change at a time per switch
  app.busy[name] = true;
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
      app.recordPick = null;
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

async function checkGrades() {
  try {
    const answer = await post("/api/finals-check");
    if (answer.status !== 401) notify(answer.ok ? t("checkGradesStarted") : answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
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

// ------------------------------------------------------------------ sheets (a reminder, a check, a mark)

function openSheet(sheet) {
  app.sheet = sheet;
  renderSheet();
  const first = document.querySelector("#sheet button");            // never a field: that would open the phone's keyboard
  if (first) first.focus({ preventScroll: true });
}

function closeSheet() {
  app.sheet = null;
  renderSheet();
  if (app.stale) { app.stale = false; render(); }
}

function renderSheet() {
  const holder = document.getElementById("sheet");
  document.body.classList.toggle("sheet-open", !!app.sheet);
  if (!app.sheet) { holder.replaceChildren(); return; }
  const s = app.sheet;
  const body = s.kind === "marks" ? sheetMarks(s) : s.kind === "picture" ? sheetPicture(s)
    : s.kind === "code" ? sheetCode(s) : s.kind === "signin" ? sheetSignin(s) : s.kind === "device" ? sheetDevice(s) : s.kind === "info" ? sheetInfo(s) : s.kind === "limit" ? sheetLimit(s) : sheetReminder(s);
  holder.replaceChildren(
    h("div", { class: "scrim", onClick: closeSheet }),
    h("section", { class: "sheet", role: "dialog", "aria-modal": "true", "aria-label": body.label },
      h("span", { class: "grabber", "aria-hidden": "true" }), body.el));
}

function quickTimes(s) {
  const now = Date.now() / 1000;
  const at = (days, hour) => { const d = new Date(); d.setDate(d.getDate() + days); d.setHours(hour, 0, 0, 0); return d.getTime() / 1000; };
  const times = [["in1h", Math.ceil((now + 3600) / 300) * 300]];
  if (at(0, 21) > now + 1800) times.push(["tonight", at(0, 21)]);
  times.push(["tomorrow", at(1, 8)]);
  if (s.dueAt && s.dueAt - 3 * 3600 > now + 600) times.push(["beforeDue", s.dueAt - 3 * 3600]);
  const c = (app.tasks && app.tasks.choices) || {};
  if (c.campus && c.campus > now) times.push(["campusDay", c.campus]);
  if (c.lecture && c.lecture.at > now) times.push(["beforeLecture", c.lecture.at]);
  return times.slice(0, 6);
}

function sheetReminder(s) {
  const note = h("textarea", { class: "field", rows: 2, maxlength: (app.tasks && app.tasks.note_limit) || 500, dir: "auto",
    placeholder: t("reminderPlaceholder"), "aria-label": t("newReminder") });
  note.value = s.note || "";
  note.addEventListener("input", () => { s.note = note.value; });
  const picker = h("input", { type: "datetime-local", class: "field", "aria-label": t("pickTime") });
  if (s.pick && s.due) picker.value = localInput(s.due);
  picker.addEventListener("change", () => {
    const [day, time] = picker.value.split("T");          // read as local time, in every browser
    const [y, mo, d] = (day || "").split("-").map(Number), [hh, mm] = (time || "").split(":").map(Number);
    const at = new Date(y, mo - 1, d, hh, mm).getTime() / 1000;
    s.due = Number.isFinite(at) ? at : null;
    submit.textContent = s.due ? t("setFor", { x: fmtWhen(s.due) }) : t("setReminder");
  });
  const chips = timeChips(s);
  const submit = h("button", { type: "button", class: "btn primary", disabled: app.busy.reminder || null,
    text: s.due ? t("setFor", { x: fmtWhen(s.due) }) : t("setReminder"),
    onClick: async () => {
      if (!(s.note || "").trim()) { notify(t("writeFirst")); return; }
      if (!s.due) { notify(t("pickFirst")); return; }
      app.busy.reminder = true;
      const done = s.id
        ? await reminderAction({ action: "edit", id: s.id, note: s.note, due: s.due }, t("reminderChanged", { x: fmtWhen(s.due) }))
        : await reminderAction({ action: "add", note: s.note, due: s.due }, t("reminderSet", { x: fmtWhen(s.due) }));
      app.busy.reminder = false;
      if (done) closeSheet(); else renderSheet();
    } });
  const title = s.id ? t("editReminder") : t("newReminder");
  return { label: title, el: h("div", { class: "sheet-body" },
    h("h2", { text: title }), note,
    h("span", { class: "label", text: t("when") }),
    h("div", { class: "time-grid" }, chips),
    h("button", { type: "button", class: "text-btn" + (s.pick ? " on" : ""), onClick: () => { s.pick = true; s.due = null; renderSheet(); } }, t("pickTime")),
    s.pick ? picker : null, submit) };
}

function timeChips(s) {
  return quickTimes(s).map(([key, due]) => {
    const chosen = !s.pick && s.due === due;
    return h("button", { type: "button", class: "time-chip" + (chosen ? " on" : ""), "aria-pressed": String(chosen),
      onClick: () => { s.due = due; s.pick = false; renderSheet(); } },
      h("b", { text: t(key) }), h("span", { text: fmtWhen(due) }));
  });
}

function localInput(ts) {
  const d = new Date(ts * 1000), pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function offerCode(waiting, force) {
  /* Your sign-in waits for its verification code: the sheet opens by itself, once per wait (a refused code is a new
     wait); the notification's link (#code) opens it again. Closed, the code can still go to the chat's question. */
  if (!waiting || !waiting.since || (app.sheet && app.sheet.kind !== "code")) return;
  if (app.codeSeen === waiting.since && !force) return;
  app.codeSeen = waiting.since;
  if (app.sheet && app.sheet.kind === "code") { app.sheet.waiting = waiting; renderSheet(); return; }
  openSheet({ kind: "code", waiting, value: "" });
}

function watchCode(times) {
  /* After a code went: look a while longer — a refused one is asked again at once, and the sheet comes back. */
  if (times <= 0) return;
  setTimeout(async () => {
    try {
      const now = await api("/api/portal-code");
      if (now && now.waiting) { offerCode(now.waiting); return; }
    } catch (e) { /* offline a moment */ }
    watchCode(times - 1);
  }, 3000);
}

function sheetCode(s) {
  clearTimeout(app.codeTimer);
  app.codeTimer = setTimeout(async () => {               // answered in Slack, or the wait ran out: the sheet goes
    if (app.sheet !== s) return;
    try {
      const now = await api("/api/portal-code");
      if (app.sheet !== s) return;
      if (now && !now.waiting) { closeSheet(); return; }
      if (now && now.waiting && now.waiting.since !== s.waiting.since) { s.waiting = now.waiting; app.codeSeen = now.waiting.since; renderSheet(); return; }
      const left = document.querySelector("#sheet .code-minutes");
      if (left) left.textContent = t("codeMinutes", { n: Math.max(0, Math.ceil((s.waiting.until - Date.now() / 1000) / 60)) });
    } catch (e) { /* offline a moment: the next look */ }
    sheetCode(s);
  }, 3000);
  const field = h("input", { type: "text", class: "field code-field", inputmode: "numeric", autocomplete: "one-time-code",
    maxlength: 14, "aria-label": t("codeField"), placeholder: "••••••" });
  field.value = s.value;
  field.addEventListener("input", () => { s.value = field.value; });
  const send = async () => {
    const code = s.value.trim();
    if (!code || s.busy) return;
    s.busy = true;
    try {
      const answer = await post("/api/portal-code", { code });
      if (answer.ok) { s.value = ""; notify(t("codeSent")); closeSheet(); watchCode(14); return; }
      if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
      if (answer.status === 409) closeSheet();
    } catch (e) {
      notify(t("offline"));
    } finally {
      s.busy = false;
    }
  };
  field.addEventListener("keydown", (e) => { if (e.key === "Enter") send(); });
  const minutes = Math.max(0, Math.ceil((s.waiting.until - Date.now() / 1000) / 60));
  return { label: t("codeTitle"), el: h("div", { class: "sheet-body" },
    h("h2", { text: t("codeTitle") }),
    h("p", { class: "muted", text: t("codeLead") }),
    s.waiting.rejected ? h("div", { class: "note amber", text: t("codeRejected") }) : null,
    field,
    h("span", { class: "muted small code-minutes", text: t("codeMinutes", { n: minutes }) }),
    h("div", { class: "btn-row" },
      h("button", { type: "button", class: "btn primary", onClick: send, text: t("codeSend") }),
      h("button", { type: "button", class: "btn", onClick: closeSheet, text: t("close") }))) };
}

function signinKey(w) { return w ? [w.since, w.step, w.expects].join(":") : ""; }     // step: each new question

function offerSignin(waiting, force) {
  /* A Microsoft sign-in waits for you: its sheet opens by itself, once per step (approve, then a code, then a refused
     code); the notification's link (#signin) opens it again. The chat still takes the same answers. */
  if (!waiting || !waiting.since || (app.sheet && app.sheet.kind !== "signin")) return;
  if (app.signinSeen === signinKey(waiting) && !force) return;
  app.signinSeen = signinKey(waiting);
  if (app.sheet && app.sheet.kind === "signin") { app.sheet.waiting = waiting; renderSheet(); return; }
  openSheet({ kind: "signin", waiting, value: "" });
}

function watchSignin(times) {
  /* After an answer went: look a while longer — Microsoft may ask for a code next, or refuse one. */
  if (times <= 0) return;
  setTimeout(async () => {
    try {
      const now = await api("/api/signin");
      if (now && now.waiting && signinKey(now.waiting) !== app.signinSeen) { offerSignin(now.waiting); return; }
    } catch (e) { /* offline a moment */ }
    watchSignin(times - 1);
  }, 3000);
}

function sheetSignin(s) {
  clearTimeout(app.signinTimer);
  app.signinTimer = setTimeout(async () => {             // answered in the chat, done, or the wait ran out: the sheet goes
    if (app.sheet !== s) return;
    try {
      const now = await api("/api/signin");
      if (app.sheet !== s) return;
      if (now && !now.waiting) { closeSheet(); return; }
      if (now && signinKey(now.waiting) !== signinKey(s.waiting)) { s.waiting = now.waiting; app.signinSeen = signinKey(now.waiting); renderSheet(); return; }
      const left = document.querySelector("#sheet .code-minutes");
      if (left) left.textContent = t("codeMinutes", { n: Math.max(0, Math.ceil((s.waiting.until - Date.now() / 1000) / 60)) });
    } catch (e) { /* offline a moment: the next look */ }
    sheetSignin(s);
  }, 3000);
  const answer = async (body, done) => {
    if (s.busy) return;
    s.busy = true;
    try {
      const reply = await post("/api/signin", body);
      if (reply.ok) { s.value = ""; notify(done); closeSheet(); watchSignin(40); return; }
      if (reply.status !== 401) notify(reply.body.error || t("actionFailed"));
      if (reply.status === 409) closeSheet();
    } catch (e) {
      notify(t("offline"));
    } finally {
      s.busy = false;
    }
  };
  const minutes = Math.max(0, Math.ceil((s.waiting.until - Date.now() / 1000) / 60));
  const left = h("span", { class: "muted small code-minutes", text: t("codeMinutes", { n: minutes }) });
  if (s.waiting.expects === "code") {
    const field = h("input", { type: "text", class: "field code-field", inputmode: "numeric", autocomplete: "one-time-code",
      maxlength: 12, "aria-label": t("codeField"), placeholder: "••••••" });
    field.value = s.value;
    field.addEventListener("input", () => { s.value = field.value; });
    const send = () => { if (s.value.trim()) answer({ code: s.value.trim() }, t("codeSent")); };
    field.addEventListener("keydown", (e) => { if (e.key === "Enter") send(); });
    return { label: t("signinTitle"), el: h("div", { class: "sheet-body" },
      h("h2", { text: t("signinTitle") }),
      h("p", { class: "muted", text: t("signinCodeLead") }),
      s.waiting.rejected ? h("div", { class: "note amber", text: t("signinRejected") }) : null,
      field, left,
      h("div", { class: "btn-row" },
        h("button", { type: "button", class: "btn primary", onClick: send, text: t("codeSend") }),
        h("button", { type: "button", class: "btn", onClick: closeSheet, text: t("close") }))) };
  }
  return { label: t("signinTitle"), el: h("div", { class: "sheet-body" },
    h("h2", { text: t("signinTitle") }),
    h("p", { class: "muted", text: s.waiting.number ? t("signinNumberLead") : t("signinApproveLead") }),
    left,
    h("div", { class: "btn-row" },
      h("button", { type: "button", class: "btn", onClick: () => answer({ choice: "sms" }, t("signinSmsSent")), text: t("signinSms") }),
      h("button", { type: "button", class: "btn primary", onClick: closeSheet, text: t("close") }))) };
}

async function fileAsDataUrl(path) {
  /* A file of the app as a data: URL (the page's rules allow those for pictures; a blob: URL is not allowed). */
  const response = await fetch(path, { credentials: "same-origin" });
  if (response.status === 401) { app.paired = false; render(); return null; }
  if (!response.ok) throw new Error("HTTP " + response.status);
  const blob = await response.blob();
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

function sheetPicture(s) {
  /* The weekly timetable as a picture (press and hold to save it on a phone), and its PDF. */
  if (!s.started) {
    s.started = true;
    fileAsDataUrl("/api/timetable.png").then((url) => { s.url = url; s.failed = !url; })
      .catch(() => { s.failed = true; }).finally(() => { if (app.sheet === s) renderSheet(); });
  }
  const savePdf = async () => {
    if (s.pdfBusy) return;
    s.pdfBusy = true;
    try {
      const url = await fileAsDataUrl("/api/timetable.pdf");
      if (url) h("a", { href: url, download: "Weekly Timetable.pdf" }).click();
    } catch (e) {
      notify(t("actionFailed"));
    } finally {
      s.pdfBusy = false;
    }
  };
  return { label: t("timetablePicture"), el: h("div", { class: "sheet-body" },
    h("h2", { text: t("timetablePicture") }),
    s.url ? h("img", { class: "timetable-img", src: s.url, alt: t("timetablePicture") })
      : s.failed ? h("p", { class: "muted", text: t("noTimetablePicture") }) : h("div", { class: "loading" }, h("span", { class: "spinner" })),
    s.url ? h("p", { class: "muted small", text: t("holdToSave") }) : null,
    h("div", { class: "btn-row" },
      s.url ? h("button", { type: "button", class: "btn primary", onClick: savePdf }, icon("file", 18), t("savePdf")) : null,
      h("button", { type: "button", class: "btn", onClick: closeSheet, text: t("close") }))) };
}

function sheetLimit(s) {
  /* How many absences a course allows: the rule's number, unless your instructor says otherwise. */
  const save = async (limit) => {
    if (app.busy.limit) return;
    app.busy.limit = true;
    try {
      const answer = await post("/api/absences", { course: s.course, limit });
      if (answer.ok) { app.changedAt.week = Date.now(); if (answer.body.days) app.week = answer.body; await loadTab("courses"); notify(t("saved")); closeSheet(); render(); }
      else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
    } catch (e) { notify(t("offline")); } finally { app.busy.limit = false; }
  };
  const bump = (n) => { s.allowed = Math.min(12, Math.max(1, s.allowed + n)); renderSheet(); };
  return { label: t("changeLimit"), el: h("div", { class: "sheet-body" }, h("h2", { dir: "auto", text: s.label }),
    h("p", { class: "info-text", text: t("limitAbout", { n: s.rule }) }),
    h("div", { class: "limit-pick" },
      h("button", { type: "button", class: "mini-btn", "aria-label": t("absLess"), disabled: s.allowed <= 1 || null, onClick: () => bump(-1) }, icon("minus", 18)),
      h("strong", { class: "num", text: String(s.allowed) }),
      h("button", { type: "button", class: "mini-btn", "aria-label": t("absMore"), disabled: s.allowed >= 12 || null, onClick: () => bump(1) }, icon("plus", 18))),
    h("button", { type: "button", class: "btn primary", onClick: () => save(s.allowed), text: t("save") }),
    h("button", { type: "button", class: "btn", onClick: () => save(null), text: t("limitRule", { n: s.rule }) })) };
}

function sheetMarks(s) {
  const grades = app.grades && app.grades.courses || [];
  const select = h("select", { class: "field", "aria-label": t("course") },
    grades.map((c) => h("option", { value: c.name, text: inLang(c.name, c.name_ar), selected: c.name === s.course || null })));
  select.addEventListener("change", () => {
    s.course = select.value;
    const c = grades.find((x) => x.name === s.course);
    const base = c && (c.coursework || c.midterm);
    s.got = base ? base.got : ""; s.out_of = base ? base.out_of : "";
    renderSheet();
  });
  const got = h("input", { type: "number", inputmode: "decimal", class: "field", min: 0, max: 99, step: "0.5", "aria-label": t("beforeFinal") });
  const outOf = h("input", { type: "number", inputmode: "decimal", class: "field", min: 1, max: 99, step: "1", "aria-label": t("outOf") });
  got.value = s.got === undefined || s.got === null ? "" : s.got;
  outOf.value = s.out_of === undefined || s.out_of === null ? "" : s.out_of;
  got.addEventListener("input", () => { s.got = got.value; });
  outOf.addEventListener("input", () => { s.out_of = outOf.value; });
  const save = async (clear) => {
    if (app.busy.marks) return;
    const payload = clear ? { course: s.course, clear: true } : { course: s.course, got: Number(s.got), out_of: Number(s.out_of) };
    if (!clear && (s.got === "" || s.out_of === "")) { notify(t("typeMarks")); return; }
    app.busy.marks = true;
    try {
      const answer = await post("/api/marks", payload);
      if (answer.ok) {
        app.changedAt.grades = Date.now();
        if (answer.body.courses) app.grades = answer.body;
        await loadTab("courses");
        notify(t("saved"));
        closeSheet();
        render();
      } else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
    } catch (e) {
      notify(t("offline"));
    } finally {
      app.busy.marks = false;
    }
  };
  return { label: t("changeMarks"), el: h("div", { class: "sheet-body" },
    h("h2", { text: t("changeMarks") }),
    h("label", { class: "label" }, t("course"), select),
    h("span", { class: "label", text: t("beforeFinal") }),
    h("div", { class: "pair-fields" }, got, h("span", { class: "muted", text: t("outOf") }), outOf),
    h("p", { class: "muted", text: t("needNote") }),
    h("div", { class: "btn-row" },
      h("button", { type: "button", class: "btn primary", onClick: () => save(false), text: t("attendSave") }),
      h("button", { type: "button", class: "btn", onClick: () => save(true), text: t("clearMarks") }))) };
}

function remindSheet(note, dueAt) {
  if (!app.tasks) {
    loadTab("tasks").then(() => {             // only the quick times change: the note being typed keeps its keyboard
      const grid = document.querySelector("#sheet .time-grid");
      if (grid && app.sheet && app.sheet.kind === "reminder") grid.replaceChildren(...timeChips(app.sheet));
    });
  }
  openSheet({ kind: "reminder", note: note || "", due: null, pick: false, dueAt: dueAt || null });
}

// ------------------------------------------------------------------ the parts screens share

function pageHead(title, sub, actions) {
  const r = ROUTES[app.tab] || {};
  const back = r.back ? h("a", { href: "#" + r.back, class: "back" }, icon("backArrow", 18), t(r.back)) : null;
  return enter(h("header", { class: "page-head" }, back,
    h("div", { class: "head-line" },
      h("div", { class: "head-text" }, sub && !r.back ? h("div", { class: "over", text: sub }) : null,
        h("h1", { text: title }), sub && r.back ? h("div", { class: "under", text: sub }) : null),
      actions ? h("div", { class: "head-actions" }, actions) : null)), 0);
}

function iconButton(name, label, onClick, cls) {
  return h("button", { type: "button", class: "icon-btn" + (cls ? " " + cls : ""), "aria-label": label, title: label, onClick }, icon(name, 20));
}

function plusButton() {
  return iconButton("plus", t("newReminder"), () => remindSheet(""), "ink");
}

function taskRow(task, now) {
  const seconds = task.due ? task.due - now : null;
  const urgent = task.late || (seconds !== null && seconds < 24 * 3600);
  const end = task.late ? t("overdue") : seconds !== null ? fmtLeft(seconds) : task.opens ? t("opens", { x: fmtSpan(task.opens - now) }) : "";
  return row({ href: safeUrl(task.url) },
    h("span", { class: "tile" + (urgent ? " amber" : "") }, icon(task.kind === "quiz" ? "clock" : "task", 18)),
    rowText(task.name, inLang(task.course, task.course_ar)),
    h("span", { class: "end" + (urgent ? " amber" : ""), text: end }));
}

function joinButton(url, cls) {
  /* The online lecture's meeting link, as the bot saved it from Moodle; nothing when there is none yet. */
  const href = safeUrl(url);
  return href ? h("a", { class: cls || "btn primary join", href, target: "_blank", rel: "noopener noreferrer" }, icon("out", 16), t("join")) : null;
}

function remindButton(note, dueAt) {
  return h("button", { type: "button", class: "mini-btn", onClick: (e) => { e.preventDefault(); remindSheet(note, dueAt); } }, t("remindMe"));
}

function absenceCells(a) {
  return h("span", { class: "cells state-" + a.state, role: "img", "aria-label": t("absOf", { n: a.count, m: a.allowed }) },
    Array.from({ length: Math.max(a.allowed, a.count) }, (_, n) => h("i", { class: n < a.count ? (n < a.allowed ? "used" : "over") : "" })));
}

function absenceText(a) {
  return t("abs_" + a.state, { n: a.left });
}

function stepper(course, a) {
  const busy = !!app.busy["abs:" + course];
  return h("div", { class: "stepper" },
    h("button", { type: "button", "aria-label": t("absLess"), title: t("absLess"), disabled: busy || a.count === 0 || null,
      onClick: () => changeAbsence(course, -1) }, icon("minus", 18)),
    h("button", { type: "button", "aria-label": t("absMore"), title: t("absMore"), disabled: busy || null,
      onClick: () => changeAbsence(course, 1) }, icon("plus", 18)));
}

function marksSummary(m) {
  if (!m) return ["—", t("noMarks")];
  if (m.grade !== null && m.grade !== undefined && !m.typed) return [num(m.grade), m.official ? t("finalMark") : t("yourMark")];
  if (m.coursework) return [`${num(m.coursework.got)}/${num(m.coursework.out_of)}`, t("soFar")];
  if (m.midterm) return [`${num(m.midterm.got)}/${num(m.midterm.out_of)}`, t("midterm")];
  if (m.grade !== null && m.grade !== undefined) return [num(m.grade), t("typedMark")];
  return ["—", t("noMarks")];
}

function nextText(lec, now) {
  if (!lec) return "";
  const where = modeText(lec.mode, lec.place);
  const sameDay = new Date(lec.starts * 1000).toDateString() === new Date(now * 1000).toDateString();
  const when = sameDay ? t("todayAt", { x: fmtTime(lec.starts) }) : `${fmtWeekday(lec.starts)} ${fmtTime(lec.starts)}`;
  return sameDay ? `${when} · ${where}` : t("nextOn", { x: `${when} · ${where}` });
}

// ------------------------------------------------------------------ Today

function attendCard(q, now) {
  if (!q || !q.courses.length) return null;
  const isToday = new Date(isoDay(q.day) * 1000).toDateString() === new Date(now * 1000).toDateString();
  const picking = app.attendPick && app.attendPick.day === q.day;
  const busy = !!app.busy.attend;
  const names = q.courses.map((c) => courseName(c));
  const parts = [h("h2", { text: isToday ? t("attendQ") : t("attendQOn", { d: fmtWeekday(isoDay(q.day)) }) }),
    h("p", { class: "muted", dir: "auto", text: picking ? t("attendPick") : joinNames(names) })];
  if (picking) {
    parts.push(h("div", { class: "chips" }, q.courses.map((c) => {
      const on = app.attendPick.absent.includes(c.course);
      return h("button", { type: "button", class: "chip" + (on ? " missed" : ""), "aria-pressed": String(on), onClick: () => {
        const list = app.attendPick.absent;
        app.attendPick.absent = on ? list.filter((x) => x !== c.course) : list.concat(c.course);
        render();
      } }, on ? icon("cross", 14) : null, courseName(c));
    })));
    parts.push(h("button", { type: "button", class: "btn primary", disabled: busy || null,
      onClick: () => recordDay(q.day, app.attendPick.absent), text: t("attendSave") }));
  } else {
    parts.push(h("div", { class: "btn-row three" },
      h("button", { type: "button", class: "btn soft", disabled: busy || null, onClick: () => recordDay(q.day, []), text: t("attendAll") }),
      h("button", { type: "button", class: "btn", disabled: busy || null, onClick: () => { app.attendPick = { day: q.day, absent: [] }; render(); }, text: t("attendSome") }),
      h("button", { type: "button", class: "btn", disabled: busy || null, onClick: () => recordDay(q.day, q.courses.map((c) => c.course)), text: t("attendNone") })));
  }
  return card({ class: "card attend", "aria-label": t("attendance") }, parts);
}

function dayRail(d) {
  const now = d.now;
  const endOfDay = new Date(now * 1000); endOfDay.setHours(24, 0, 0, 0);
  const events = [];
  for (const lec of d.today || []) events.push({ at: lec.starts, end: lec.ends, kind: "lecture", lec });
  for (const task of d.tasks || []) {
    if (task.due && task.due < endOfDay.getTime() / 1000 && task.due > now - 3600) events.push({ at: task.due, kind: "task", task });
  }
  for (const r of d.reminders_today || []) events.push({ at: r.due, kind: "reminder", r });
  events.sort((a, b) => a.at - b.at);
  const upcoming = events.find((e) => e.kind === "lecture" && e.end > now);
  const items = [];
  let nowShown = false;
  const nowMark = () => h("li", { class: "rail-item now-mark" }, h("span", { class: "rail-time", text: fmtTime(now) }),
    h("span", { class: "rail-dot", "aria-hidden": "true" }), h("span", { class: "now-label", text: t("now") }));
  for (const e of events) {
    const past = (e.end || e.at) <= now;
    if (!nowShown && !past && e.at > now) { items.push(nowMark()); nowShown = true; }
    if (e === upcoming) {
      const live = e.at <= now;
      const mins = Math.round((e.at - now) / 60);
      const when = live ? t("liveNow") : mins < 60 ? t("inMin", { n: mins }) : t("inHours", { h: Math.floor(mins / 60), m: mins % 60 });
      if (live && !nowShown) nowShown = true;
      items.push(h("li", { class: "rail-item next" + (live ? " live" : "") },
        h("span", { class: "rail-time", text: fmtTime(e.at) }), h("span", { class: "rail-dot", "aria-hidden": "true" }),
        h("div", { class: "next-card" },
          h("span", { class: "next-when", text: `${when} · ${modeText(e.lec.mode, e.lec.place)}` }),
          h("strong", { dir: "auto", text: courseName(e.lec) }),
          h("span", { class: "muted", text: [`${fmtTime(e.lec.starts)} – ${fmtTime(e.lec.ends)}`, e.lec.section ? t("section", { s: e.lec.section }) : ""].filter(Boolean).join(" · ") }),
          joinButton(e.lec.join))));
      continue;
    }
    const kindClass = e.kind === "task" ? " task" : e.kind === "reminder" ? " reminder" : "";
    let title, sub;
    if (e.kind === "lecture") { title = courseName(e.lec); sub = modeText(e.lec.mode, e.lec.place); }
    else if (e.kind === "task") { title = t("due", { x: e.task.name }); sub = inLang(e.task.course, e.task.course_ar); }
    else { title = e.r.note.split("\n")[0]; sub = t("reminderAt"); }
    items.push(h("li", { class: "rail-item" + kindClass + (past ? " past" : "") },
      h("span", { class: "rail-time", text: fmtTime(e.at) }), h("span", { class: "rail-dot", "aria-hidden": "true" }),
      h("div", { class: "rail-text" }, h("span", { class: "title", dir: "auto", text: title }), h("span", { class: "sub", dir: "auto", text: sub }))));
  }
  if (!events.length || !events.some((e) => (e.end || e.at) > now)) {
    if (events.length) items.push(nowMark());          // the day's lectures stay, faded; then the next one to come
    const next = d.next;
    if (next) {
      items.push(h("li", { class: "rail-item next" },
        h("span", { class: "rail-time", text: dayShort(new Date(next.starts * 1000).getDay()) }), h("span", { class: "rail-dot", "aria-hidden": "true" }),
        h("div", { class: "next-card" },
          h("span", { class: "next-when", text: `${t("nextClass")} · ${modeText(next.mode, next.place)}` }),
          h("strong", { dir: "auto", text: courseName(next) }),
          h("span", { class: "muted", text: `${fmtDay(next.starts)} · ${fmtTime(next.starts)}` }))));
    } else {
      items.push(h("li", { class: "rail-item" }, h("span", { class: "rail-time" }), h("span", { class: "rail-dot", "aria-hidden": "true" }),
        h("div", { class: "rail-text" }, h("span", { class: "sub", text: t("noLectures") }))));
    }
  } else if (!nowShown) items.push(nowMark());
  return h("ol", { class: "rail", "aria-label": t("today") }, items);
}

function leftToday(d) {
  const endOfDay = new Date(d.now * 1000); endOfDay.setHours(24, 0, 0, 0);
  const end = endOfDay.getTime() / 1000;
  const n = (d.today || []).filter((l) => l.ends > d.now).length
    + (d.tasks || []).filter((task) => task.due && task.due > d.now && task.due < end).length
    + (d.reminders_today || []).filter((r) => r.due > d.now).length;
  return n === 0 ? t("nothingLeftToday") : n === 1 ? t("oneLeftToday") : t("leftToday", { n });
}

function todayWeekSwitch() {
  return h("div", { class: "seg small", role: "tablist", "aria-label": t("week") },
    h("a", { href: "#today", role: "tab", "aria-selected": String(app.tab === "today"), text: t("today") }),
    h("a", { href: "#week", role: "tab", "aria-selected": String(app.tab === "week"), text: t("week") }));
}

function topActions() {
  return [plusButton()];
}

function reminderLine(r) {
  const [title, ...rest] = String(r.note || "").split("\n");
  return row({ href: "#reminders" }, h("span", { class: "tile" }, icon("clock", 18)),
    rowText(title, [r.due ? `${fmtWeekday(r.due)} ${fmtTime(r.due)}` : "", rest.join(" ") || t("reminderWord")].filter(Boolean).join(" · ")),
    h("span", { class: "end" + (r.due && r.due - Date.now() / 1000 < 24 * 3600 ? " amber" : ""), text: r.due ? remaining(r.due - Date.now() / 1000) : "" }));
}

function viewToday(d) {
  let i = 0;
  const unread = unreadCount();
  const head = enter(h("header", { class: "page-head" },
    h("div", { class: "head-line" }, todayWeekSwitch(), h("div", { class: "head-actions" },
      d.next || (d.today || []).length ? iconButton("image", t("timetablePicture"), () => openSheet({ kind: "picture" })) : null, topActions())),
    h("div", { class: "head-text" }, h("div", { class: "over", text: fmtDay(d.now) }), h("h1", { text: leftToday(d) }))), i++);
  const later = (d.tasks || []).filter((task) => {
    const endOfDay = new Date(d.now * 1000); endOfDay.setHours(24, 0, 0, 0);
    return !task.due || task.due >= endOfDay.getTime() / 1000 || task.late;
  });
  const coming = [...later.map((task) => ({ at: task.due || Infinity, task })), ...(d.reminders_later || []).map((r) => ({ at: r.due || Infinity, r }))]
    .sort((x, y) => x.at - y.at).slice(0, 8);
  const main = h("div", { class: "col" },
    d.registration_open ? enter(h("a", { href: "#register", class: "banner reg-banner" },
      h("span", { class: "grow" }, h("strong", { text: t("regBannerTitle") }), h("span", { class: "muted small", text: t("regBannerSub") })),
      icon("chevron", 16)), i++) : null,
    d.term_done ? enter(h("a", { href: "#grades", class: "banner term-done" },
      h("span", { class: "grow" }, h("strong", { text: t("termDoneTitle") }), h("span", { class: "muted small", text: t("termDoneSub", { n: d.term_done.total }) })),
      icon("chevron", 16)), i++) : null,
    unread ? enter(h("a", { href: "#updates", class: "banner" }, h("span", { class: "dot", "aria-hidden": "true" }),
      h("span", { class: "grow", text: unread === 1 ? t("newUpdate") : t("newUpdates", { n: unread }) }), icon("chevron", 16)), i++) : null,
    enter(dayRail(d), i++));
  const side = h("div", { class: "col" },
    enter(attendCard(d.attend, d.now), i++),
    enter(h("section", { class: "stack" }, sectionTitle(t("comingUp"), link("#reminders", t("allTasks"))),
      card({ class: "card list" }, coming.length ? coming.map((x) => x.task ? taskRow(x.task, d.now) : reminderLine(x.r)) : h("p", { class: "empty", text: t("noTasks") }))), i++));
  return h("div", { class: "page" }, head, h("div", { class: "cols" }, main, side));
}

// ------------------------------------------------------------------ Week (the timetable)

function viewWeek(w) {
  const days = w.days;
  const todayIndex = days.findIndex((day) => day.today);
  const shownDays = days.map((day, n) => ({ day, n })).filter(({ day }) => day.lectures.length || day.today);
  if (app.weekDay === null || !days[app.weekDay]) app.weekDay = todayIndex >= 0 ? todayIndex : (shownDays[0] || { n: 0 }).n;
  const chosen = days[app.weekDay];
  const courseCount = new Set(days.flatMap((day) => day.lectures.map((l) => l.course))).size;
  const head = enter(h("header", { class: "page-head" },
    h("div", { class: "head-line" }, todayWeekSwitch(), h("div", { class: "head-actions" },
      days.some((day) => day.lectures.length) ? iconButton("image", t("timetablePicture"), () => openSheet({ kind: "picture" })) : null,
      topActions())),
    h("div", { class: "head-text" }, h("div", { class: "over", text: t("termLine", { n: courseCount }) }), h("h1", { text: t("yourWeek") }))), 0);
  if (!days.some((day) => day.lectures.length)) return h("div", { class: "page" }, head, enter(emptyCard(t("noTimetable")), 1));
  const picker = enter(h("div", { class: "day-picker", role: "tablist", "aria-label": t("week") },
    shownDays.map(({ day, n }) => h("button", { type: "button", role: "tab", "aria-selected": String(n === app.weekDay),
      class: day.today ? "is-today" : null, onClick: () => { app.weekDay = n; render(); } },
      h("span", { class: "dn", text: dayShort(n) }), h("span", { class: "dc", text: String(day.lectures.length) })))), 1);
  const lectures = chosen.lectures.map((lec, n) => enter(h("div", { class: "slot" },
    h("span", { class: "slot-time" }, h("b", { text: clock(lec.start) }), h("span", { text: clock(lec.end) })),
    h("div", { class: "slot-card mode-" + modeClass(lec.mode) },
      h("strong", { dir: "auto", text: courseName(lec) }),
      h("span", { class: "muted", text: [modeText(lec.mode, lec.place), lec.section ? t("section", { s: lec.section }) : ""].filter(Boolean).join(" · ") }))), n + 2));
  return h("div", { class: "page" }, head, picker,
    h("h2", { class: "day-title", text: dayName(app.weekDay) }),
    lectures.length ? h("div", { class: "slots" }, lectures) : emptyCard(t("noClassesDay")));
}

// ------------------------------------------------------------------ Courses and one course

function courseTone(c, now) {
  const a = c.absences;
  if (a && a.state === "deprived") return "danger";
  if (a && a.state !== "ok") return "amber";
  if ((c.tasks || []).some((task) => task.late || (task.due && task.due - now < 24 * 3600))) return "amber";
  return "olive";
}

function courseNote(c, now) {
  const a = c.absences;
  if (a && a.state !== "ok") return [`${t("absOf", { n: a.count, m: a.allowed })}: ${absenceText(a)}`, a.state === "deprived" ? "danger" : "amber"];
  const task = (c.tasks || [])[0];
  if (task) {
    const seconds = task.due ? task.due - now : null;
    const end = task.late ? t("overdue") : seconds !== null ? fmtLeft(seconds) : task.opens ? t("opens", { x: fmtSpan(task.opens - now) }) : "";
    return [[task.name, end].filter(Boolean).join(" · "), seconds !== null && seconds < 24 * 3600 ? "amber" : ""];
  }
  return [t("nothingDue"), ""];
}

function courseHref(name) {
  return "#course/" + encodeURIComponent(name);
}

function coursesSwitch() {
  /* Courses, their marks and their absences are one place with three views. */
  const here = app.tab === "grades" ? "grades" : app.tab === "attendance" ? "attendance" : "courses";
  return enter(h("div", { class: "seg wide", role: "tablist", "aria-label": t("courses") },
    [["courses", t("courses")], ["grades", t("marksTab")], ["attendance", t("absences")]].map(([name, label]) =>
      h("a", { href: "#" + name, role: "tab", "aria-selected": String(here === name), text: label }))), 1);
}

function viewCourses(cs) {
  const now = cs.now;
  const head = pageHead(t("yourCourses"), t("termLine", { n: cs.courses.length }));
  if (!cs.courses.length) return h("div", { class: "page" }, head, coursesSwitch(), enter(emptyCard(t("noCourses")), 2));
  const rows = cs.courses.map((c) => {
    const [note, noteTone] = courseNote(c, now);
    const [mark, markLabel] = marksSummary(c.marks);
    return h("a", { href: courseHref(c.name), class: "course-row tone-" + courseTone(c, now) },
      h("span", { class: "tone-bar", "aria-hidden": "true" }),
      h("span", { class: "body" },
        h("span", { class: "title", dir: "auto" }, inLang(c.name, c.name_ar),
          c.absences && c.absences.state === "deprived" ? h("span", { class: "barred", text: t("barred") }) : null),
        c.next ? h("span", { class: "sub", text: nextText(c.next, now) }) : null,
        h("span", { class: "cnote " + noteTone, dir: "auto", text: note })),
      h("span", { class: "mark" }, h("b", { text: mark }), h("span", { text: markLabel })));
  });
  return h("div", { class: "page" }, head, coursesSwitch(), enter(card({ class: "card list courses-list" }, rows), 2));
}

function viewCourse(cs, name) {
  const c = cs.courses.find((x) => x.name === name);
  if (!c) return h("div", { class: "page" }, pageHead(t("courses")), emptyCard(t("courseMissing")));
  const now = cs.now;
  const slots = c.slots || [];
  const section = (slots.find((s) => s.section) || {}).section;
  const sub = [(c.teachers || []).join(" / "), Array.from(new Set(slots.map((s) => dayShort(["sun", "mon", "tue", "wed", "thu", "fri", "sat"].indexOf(s.day))))).join(prefs.lang === "ar" ? "، " : ", "),
    section ? t("section", { s: section }) : "", c.marks && c.marks.hours ? hours(c.marks.hours) : ""].filter(Boolean).join(" · ");
  let i = 1;
  const parts = [pageHead(inLang(c.name, c.name_ar), sub)];
  if (c.next) {
    parts.push(enter(card({ class: "card next-class", "aria-label": t("nextClass") },
      h("div", { class: "grow" }, h("span", { class: "label", text: t("nextClass") }),
        h("strong", { text: `${fmtWeekday(c.next.starts)} ${fmtTime(c.next.starts)} – ${fmtTime(c.next.ends)}` }),
        h("span", { class: "muted", text: modeText(c.next.mode, c.next.place) })),
      h("div", { class: "row-actions" }, joinButton(c.next.join, "mini-btn strong"), h("a", { href: "#week", class: "mini-btn", text: t("week") }))), i++));
  }
  const a = c.absences;
  if (a) {
    parts.push(enter(card({ class: "card absence-card state-" + a.state, "aria-label": t("absences") },
      h("div", { class: "line" },
        h("div", { class: "grow" }, h("strong", { text: t("absOf", { n: a.count, m: a.allowed }) }), h("span", { text: absenceText(a) })),
        stepper(c.name, a)),
      absenceCells(a),
      h("button", { type: "button", class: "text-btn limit-btn", onClick: () => openSheet({ kind: "limit", course: c.name, allowed: a.allowed, rule: a.rule, label: inLang(c.name, c.name_ar) }),
        text: t("changeLimit") })), i++));
  }
  const m = c.marks;
  if (m) {
    const lines = [];
    if (m.midterm) lines.push([t("midtermRow"), `${num(m.midterm.got)} / ${num(m.midterm.out_of)}`]);
    if (m.coursework) lines.push([t("courseworkRow"), `${num(m.coursework.got)} / ${num(m.coursework.out_of)}`]);
    if (m.grade !== null && m.grade !== undefined) lines.push([m.official ? t("officialRow") : m.typed ? t("typedMark") : t("yourMark"), `${num(m.grade)} / 100`]);
    parts.push(enter(card({ class: "card marks-card", "aria-label": t("marksSoFar") },
      h("div", { class: "line head" }, h("strong", { text: t("marksSoFar") }),
        h("button", { type: "button", class: "text-btn", onClick: () => openMarks(m.key), text: t("changeMarks") })),
      lines.length ? lines.map(([k, v], n) => h("div", { class: "line kv" }, h("span", { text: k }), h("span", { class: "num", text: v }),
        m.typed && n === lines.length - 1 ? h("button", { type: "button", class: "text-btn", onClick: () => removeTyped(m.key), text: t("removeTyped") }) : null))
        : h("p", { class: "muted", text: t("noMarks") }),
      h("div", { class: "line foot-line" }, h("span", {}, `${t("bestReach")}: `, h("b", { text: num(m.ceiling) })),
        link("#need/" + encodeURIComponent(m.key), t("need")))), i++));
  }
  parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("toDo")),
    card({ class: "card list" }, c.tasks.length ? c.tasks.map((task) => h("div", { class: "row-wrap" }, taskRow(task, now),
      h("div", { class: "row-actions" }, remindButton(`${task.name} · ${inLang(c.name, c.name_ar)}`, task.due))))
      : h("p", { class: "empty", text: t("nothingDue") }))), i++));
  if (c.updates.length) {
    parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("latest")),
      card({ class: "card list" }, c.updates.map((e) => row({ href: safeUrl(e.url) },
        h("span", { class: "tile " + (FEED_TONE[e.kind] || "") }, icon(FEED_ICON[e.kind] || "bell", 18)),
        rowText(feedTitle(e), fmtSpan(e.at - Date.now() / 1000)))))), i++));
  }
  return h("div", { class: "page narrow" }, parts);
}

async function removeTyped(key) {
  /* A final mark typed by hand is taken back: only the official one, from the portal, counts as a final mark. */
  try {
    const answer = await post("/api/marks", { course: key, clear_grade: true });
    if (answer.ok) { app.changedAt.grades = Date.now(); await Promise.all([loadTab("courses"), loadTab("grades")]); notify(t("saved")); render(); }
    else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
  } catch (e) { notify(t("offline")); }
}

function openMarks(key) {
  /* The marks sheet for one course of gpa.json (by its key there), or for the first when none is named. */
  if (!app.grades) { loadTab("grades").then(() => { if (app.grades) openMarks(key); }); return; }
  const list = app.grades.courses || [];
  const c = key ? list.find((x) => x.name === key) : list[0];
  if (!c) { notify(t("courseMissing")); return; }             // never a different course than the one tapped
  const base = c.coursework || c.midterm;
  openSheet({ kind: "marks", course: c.name, got: base ? base.got : "", out_of: base ? base.out_of : "" });
}

// ------------------------------------------------------------------ Updates

const FEED_ICON = { message: "chat", notification: "bell", moodle: "file", grade: "grades", reminder: "clock", signin: "lock", other: "bell" };
const FEED_TONE = { message: "info", notification: "amber", moodle: "olive", grade: "amber", reminder: "", signin: "amber", other: "" };
const FILTERS = [["all", () => true], ["messages", (e) => e.kind === "message"], ["moodle", (e) => e.kind === "moodle"],
                 ["marksFilter", (e) => e.kind === "grade"], ["other", (e) => !["message", "moodle", "grade"].includes(e.kind)]];

const feedOpen = new Set();                 // the cards opened with "Read more": kept across redraws, forgotten on reload

function feedText(e) {
  /* The text, at most four lines. When it is longer, "Read more" opens all of it and "Show less" folds it back. The
     button appears only if the text really is cut (measured once the card is on the screen), so a short text never has one. */
  const key = e.at + "|" + feedTitle(e), open = feedOpen.has(key);
  const lines = e.text.split("\n"), table = weekTable(lines);            // a timetable in the text is drawn, not typed
  const words = table ? lines.filter((l) => !l.trim().startsWith("|")).join("\n").trim() : e.text;
  const p = h("p", { class: "feed-text" + (open ? " open" : ""), dir: "auto", text: words, hidden: !words || null });
  const more = h("button", { type: "button", class: "text-btn feed-more", hidden: !open || null, "aria-expanded": String(open),
    text: open ? t("showLess") : t("readMore"),
    onClick: () => { if (feedOpen.has(key)) feedOpen.delete(key); else feedOpen.add(key); render(); } });
  if (!open) requestAnimationFrame(() => { if (p.isConnected && p.scrollHeight > p.clientHeight + 1) more.hidden = false; });
  return [p, more, table];
}

function feedCard(e, now, fresh) {
  const url = safeUrl(e.url);
  return h("article", { class: "card feed" + (fresh ? " fresh" : "") },
    h("span", { class: "tile " + (FEED_TONE[e.kind] || "") }, icon(FEED_ICON[e.kind] || "bell", 18)),
    h("div", { class: "feed-body" },
      h("div", { class: "feed-top" }, h("strong", { dir: "auto", text: feedTitle(e) }), h("span", { class: "time", text: fmtSpan(e.at - now) })),
      e.text ? feedText(e) : null,
      h("div", { class: "feed-actions" },
        e.file_name ? h("button", { type: "button", class: "text-btn feed-file", title: e.file_name,
          "aria-label": t("openFile") + ": " + e.file_name, onClick: (ev) => openSaved(e, ev.currentTarget) }, icon("file", 15), t("openFile")) : null,
        url ? h("a", { class: "text-btn", href: url, target: "_blank", rel: "noopener noreferrer" }, icon("out", 15), t(e.file_name ? "onMoodle" : "open")) : null,
        "done" in e ? doneButton(e) : null,
        h("button", { type: "button", class: "icon-btn small feed-remind", "aria-label": t("remindMe"), title: t("remindMe"),
          onClick: () => remindSheet(feedTitle(e)) }, icon("reminders", 18)))));
}

const savedFiles = new Map();                 // a lecture file already fetched, so the next tap hands it over inside that tap

async function handOver(file) {
  /* The phone's own share sheet (Save to Files, Open in...), else a download. "again": the phone wants a fresh tap. */
  if (navigator.canShare && navigator.canShare({ files: [file] })) {
    try { await navigator.share({ files: [file], title: file.name }); return "ok"; }
    catch (err) {
      if (err && err.name === "AbortError") return "ok";               // closed by the person: nothing wrong
      if (err && err.name === "NotAllowedError") return "again";
    }
  }
  const url = URL.createObjectURL(file);
  const link = h("a", { href: url, download: file.name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  return "ok";
}

async function openSaved(e, button) {
  /* A lecture file the bot saved on the PC: fetched with this device's session and handed to the phone. Only the
     button's own words change meanwhile: the page is not redrawn and never leaves the screen it is on. */
  const say = (text) => { if (button && button.isConnected && button.lastChild) button.lastChild.textContent = text; };
  let file = savedFiles.get(e.id);
  if (!file) {
    if (e.opening) return;
    e.opening = true;
    if (button) button.disabled = true;
    say(t("openingFile"));
    try {
      const response = await fetch("/api/file/" + encodeURIComponent(e.id), { credentials: "same-origin" });
      if (response.status === 401) { app.paired = false; render(); return; }
      if (response.status === 413) { notify(t("fileTooBig")); return; }
      if (!response.ok) { notify(t("fileGone")); return; }
      const blob = await response.blob();
      file = new File([blob], e.file_name || "file", { type: blob.type || "application/octet-stream" });
      savedFiles.set(e.id, file);
    } catch (err) {
      notify(t("fileGone"));
      return;
    } finally {
      e.opening = false;
      if (button) button.disabled = false;
      say(t("openFile"));
    }
  }
  if ((await handOver(file)) === "again") say(t("tapToOpen"));
}

function doneButton(e) {
  /* Mark as done on Moodle, as the chat's button: pressed, it says so while Moodle answers; a refusal is told. */
  const press = async () => {
    if (e.busy) return;
    e.busy = true;
    render();
    try {
      const answer = await post("/api/done", { id: e.id, done: !e.done });
      if (answer.ok) { e.done = answer.body.done; notify(e.done ? t("markedDone") : t("markedNotDone")); }
      else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
    } catch (err) {
      notify(t("offline"));
    } finally {
      e.busy = false;
      render();
    }
  };
  return h("button", { type: "button", class: "text-btn feed-done" + (e.done ? " on" : ""), "aria-pressed": String(!!e.done),
    disabled: e.busy || null, onClick: press }, icon(e.done ? "check" : "task", 15),
    e.busy ? t("markingDone") : e.done ? t("doneMark") : t("markDone"));
}

function viewUpdates(d) {
  const now = Date.now() / 1000;
  const pass = (FILTERS.find(([name]) => name === app.filter) || FILTERS[0])[1];
  const all = (d && Array.isArray(d.items) ? d.items : []);
  const items = all.filter(pass);
  const since = app.updatesSince;
  const fresh = all.filter((e) => e.at > since).length;
  const startOfDay = new Date(); startOfDay.setHours(0, 0, 0, 0);
  const groups = [[t("groupNew"), items.filter((e) => e.at > since)],
    [t("groupToday"), items.filter((e) => e.at <= since && e.at >= startOfDay.getTime() / 1000)],
    [t("groupEarlier"), items.filter((e) => e.at <= since && e.at < startOfDay.getTime() / 1000)]];
  let i = 2;
  const head = pageHead(t("updates"), fresh ? t("nOfTotal", { n: fresh }) : t("allCaught"),
    [h("button", { type: "button", class: "mini-btn", onClick: () => { markRead(); app.updatesSince = app.seenAt; render(); }, text: t("markAllRead") })]);
  const filters = enter(h("div", { class: "chips filters", role: "tablist", "aria-label": t("updates") },
    FILTERS.map(([name]) => h("button", { type: "button", role: "tab", "aria-selected": String(app.filter === name),
      class: "chip" + (app.filter === name ? " on" : ""), onClick: () => { app.filter = name; render(); }, text: t(name) }))), 1);
  const blocks = groups.filter(([, list]) => list.length).map(([title, list]) => enter(h("section", { class: "stack" },
    h("h2", { class: "group-title", text: title }),
    h("div", { class: "feed-list" }, list.map((e) => feedCard(e, now, e.at > since)))), i++));
  return h("div", { class: "page narrow" }, head, filters,
    blocks.length ? blocks : enter(emptyCard(t("inboxEmpty")), i),
    null);
}

// ------------------------------------------------------------------ Me and its places

function viewMe(d) {
  const g = d.gpa || {};
  const deg = app.degree && app.degree.available ? app.degree.progress : null;
  const left = deg ? Math.max(deg.term > 0 ? deg.after : deg.remaining, 0) : null;
  const head = pageHead(t("me"), t("meSub"));
  const stats = enter(card({ class: "card stats" },
    h("div", { class: "stat" }, h("b", { class: "num", text: fmtNumber(g.cumulative, 2) }), ofFour(g.cumulative), h("span", { text: t("gpaNow") })),
    h("div", { class: "stat" }, h("b", { class: "num" }, deg ? String(deg.passed) : "—", deg ? h("small", { text: ` / ${deg.degree}` }) : null),
      h("span", { text: deg ? t("hoursDone", { n: left }) : t("notYet") }))), 1);
  const list = (items) => card({ class: "card list" }, items.map(([name, sub]) =>
    row({ href: "#" + name }, h("span", { class: "tile" }, icon(name, 18)), rowText(t(name), sub), chevron())));
  return h("div", { class: "page narrow" }, head, stats,
    enter(h("section", { class: "stack" }, h("h2", { class: "group-title", text: t("meAcademic") }),
      list([["plan", left !== null ? t("planSub", { n: left }) : t("notYet")], ["record", t("recordSub")]])), 2),
    enter(h("section", { class: "stack" }, h("h2", { class: "group-title", text: t("meTools") }),
      list([["register", t("registerSub")], ["guest", t("guestSub")]])), 3),
    enter(list([["settings", t("settingsSub")]]), 4));
}

function viewGrades(gr) {
  const f = gr.finals;
  const parts = [pageHead(t("grades"), t("gradesSub")), coursesSwitch()];
  parts.push(enter(card({ class: "card summary" },
    h("div", { class: "grow" }, h("span", { class: "label", text: t("gpaNow") }), h("b", { class: "big num", text: fmtNumber(gr.cumulative, 2) }), ofFour(gr.cumulative),
      h("span", { class: "muted", text: t("gpaWith", { x: fmtNumber(gr.projected, 2) + " (≈ " + (Number(gr.projected) / 25).toFixed(2) + " / 4)" }) })),
    h("a", { href: "#need", class: "btn primary inline", text: t("need") })), 1));
  const rows = gr.courses.map((c) => {
    const [mark] = marksSummary(c);
    const base = c.grade !== null && c.grade !== undefined ? c.grade : c.coursework ? c.coursework.got : c.midterm ? c.midterm.got : null;
    const outOf = c.grade !== null && c.grade !== undefined ? 100 : c.coursework ? c.coursework.out_of : c.midterm ? c.midterm.out_of : null;
    const pct = base !== null && outOf ? Math.max(0, Math.min(100, (base / outOf) * 100)) : 0;
    const low = base !== null && outOf && base / outOf < 0.5;
    return h("a", { href: courseHref(c.page || c.name), class: "row bar-row" },
      h("span", { class: "body" }, h("span", { class: "title", dir: "auto", text: inLang(c.name, c.name_ar) }),
        h("span", { class: "bar" + (low ? " amber" : "") }, h("i", { style: `width:${pct.toFixed(0)}%` }))),
      h("span", { class: "end num" + (base === null ? " muted" : low ? " amber" : ""), text: base === null ? t("notYet") : mark }));
  });
  parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("termMarks")),
    card({ class: "card list" }, rows.length ? rows : h("p", { class: "empty", text: t("noMarks") })),
    rows.length ? h("button", { type: "button", class: "btn dashed", onClick: () => openMarks(null), text: "+ " + t("addMark") }) : null), 2));
  if (f) {
    const busy = !!app.busy.FINALS_WATCH;
    const finals = (f.courses || []).map((c) => {
      const mark = c.mark === null || c.mark === undefined ? null : Number(c.mark);
      const passed = mark !== null && mark >= f.pass_mark;
      return h("div", { class: "row" },
        h("span", { class: "tile" + (mark === null ? "" : passed ? " olive" : " amber") }, icon(mark === null ? "clock" : passed ? "check" : "cross", 16)),
        rowText(inLang(c.name_en, c.name_ar), mark === null ? t("notPublished") : passed ? t("passedMark") : t("belowPass", { p: f.pass_mark })),
        mark === null ? null : h("span", { class: "end num" + (passed ? "" : " amber"), text: `${num(mark)} / 100` }));
    });
    parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("finalsTitle")),
      card({ class: "card padded" },
        h("div", { class: "line" }, h("div", { class: "grow" }, h("strong", { text: t("finalsWatch") }),
          h("span", { class: "muted", text: f.on ? t("finalsOn", { n: f.interval_minutes }) : t("finalsOff") })),
          switchButton(f.on, t("finalsWatch"), busy, () => flip("FINALS_WATCH", !f.on))),
        f.window && f.window.from ? h("span", { class: "muted small", text: t("finalsWindow", { a: f.window.from, b: f.window.to }) }) : null,
        f.complete ? h("span", { class: "muted small", text: t("finalsComplete") }) : null),
      finals.length ? card({ class: "card list" }, finals) : emptyCard(t("gradesNotRead")),
      h("button", { type: "button", class: "btn", onClick: checkGrades }, icon("refresh", 18), t("checkGrades"))), 3));
  }
  return h("div", { class: "page narrow" }, parts);
}

function needCalc(n) {
  const got = Number(n.got), outOf = Number(n.out_of);
  if (n.got === "" || n.out_of === "" || !Number.isFinite(got) || !Number.isFinite(outOf) || outOf <= 0 || outOf >= 100 || got > outOf || got < 0) return null;
  const weight = 100 - outOf;
  return (target) => ({ need: target - got, weight });
}

function needResult(n) {
  const calc = needCalc(n);
  if (!calc) return h("div", { class: "result" }, h("p", { class: "muted", text: t("typeMarks") }));
  const r = calc(n.target);
  let line;
  if (r.need <= 0) line = h("p", { text: t("secured") });
  else if (r.need > r.weight) line = h("p", { text: t("outOfReach", { w: num(r.weight) }) });
  else line = h("p", { text: t("needPct", { p: Math.round((r.need / r.weight) * 100) }) });
  const table = [90, 80, 70, 60, 50].map((target) => {
    const x = calc(target);
    const share = x.need / x.weight;
    const word = x.need <= 0 ? t("safe") : share > 1 ? t("outOfReach", { w: num(x.weight) }) : share > 0.85 ? t("hard") : share > 0.7 ? t("stretch") : t("reachable");
    const tone = share > 1 || share > 0.85 ? "danger" : share > 0.7 ? "amber" : "";
    return h("div", { class: "line kv" }, h("b", { text: String(target) }),
      h("span", { class: "grow muted", text: x.need <= 0 ? "—" : t("needs", { x: `${num(Math.max(x.need, 0))} / ${num(x.weight)}` }) }),
      h("span", { class: "small " + tone, text: word }));
  });
  return h("div", { class: "result-wrap" },
    h("div", { class: "result" }, h("span", { class: "label", text: t("needInFinal", { t: num(n.target) }) }),
      h("div", { class: "big-line" }, h("b", { class: "num", text: r.need <= 0 ? "0" : num(r.need) }), h("span", { text: t("ofFinal", { w: num(r.weight) }) })),
      line),
    h("h2", { class: "group-title", text: t("atGlance") }),
    card({ class: "card padded table" }, table));
}

async function gpaPlan() {
  const n = app.need;
  if (app.busy.gpaPlan) return;
  app.busy.gpaPlan = true;
  try {
    const answer = await post("/api/gpa-plan", { target: Number(n.gtarget), scope: n.scope });
    if (answer.ok) n.result = answer.body;
    else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  } finally {
    app.busy.gpaPlan = false;
    render();
  }
}

function viewNeed(gr, wanted) {
  const courses = gr.courses;
  if (!app.need || (wanted && app.need.from !== wanted)) {
    const c = courses.find((x) => x.name === wanted) || courses.find((x) => x.grade === null || x.grade === undefined) || courses[0];
    const base = c && (c.coursework || c.midterm);
    app.need = { from: wanted, mode: "course", course: c ? c.name : "", got: base ? base.got : "", out_of: base ? base.out_of : "",
                 target: 70, scope: "cgpa", gtarget: gr.cumulative ? Math.ceil(gr.cumulative) : 75, result: null };
  }
  const n = app.need;
  const parts = [pageHead(t("need"), t("needSub")),
    enter(segmented(t("need"), [["course", t("inOneCourse")], ["gpa", t("forGpa")]], n.mode, (v) => { n.mode = v; render(); }), 1)];
  if (n.mode === "course") {
    if (!courses.length) return h("div", { class: "page narrow single" }, parts, emptyCard(t("noMarks")));
    const select = h("select", { class: "field", "aria-label": t("course") },
      courses.map((c) => h("option", { value: c.name, text: inLang(c.name, c.name_ar), selected: c.name === n.course || null })));
    select.addEventListener("change", () => {
      n.course = select.value;
      const c = courses.find((x) => x.name === n.course);
      const base = c && (c.coursework || c.midterm);
      n.got = base ? base.got : ""; n.out_of = base ? base.out_of : "";
      render();
    });
    const result = h("div", { id: "need-result" }, needResult(n));
    const update = () => result.replaceChildren(needResult(n));
    const got = h("input", { type: "number", inputmode: "decimal", class: "field", min: 0, max: 99, step: "0.5", "aria-label": t("beforeFinal") });
    const outOf = h("input", { type: "number", inputmode: "decimal", class: "field", min: 1, max: 99, step: "1", "aria-label": t("outOf") });
    got.value = n.got; outOf.value = n.out_of;
    got.addEventListener("input", () => { n.got = got.value; update(); });
    outOf.addEventListener("input", () => { n.out_of = outOf.value; update(); });
    const targets = h("div", { class: "chips" }, [50, 60, 70, 80, 90].map((v) => h("button", { type: "button",
      class: "chip" + (n.target === v ? " on" : ""), "aria-pressed": String(n.target === v), onClick: () => { n.target = v; render(); }, text: String(v) })));
    parts.push(enter(card({ class: "card padded form" },
      h("label", { class: "label" }, t("course"), select),
      h("span", { class: "label", text: t("beforeFinal") }),
      h("div", { class: "pair-fields" }, got, h("span", { class: "muted", text: t("outOf") }), outOf),
      h("span", { class: "label", text: t("wantMark") }), targets), 2), enter(result, 3));
  } else {
    const target = h("input", { type: "number", inputmode: "decimal", class: "field", min: 1, max: 100, step: "0.1", "aria-label": t("targetGpa") });
    target.value = n.gtarget;
    target.addEventListener("input", () => { n.gtarget = target.value; });
    parts.push(enter(card({ class: "card padded form" },
      segmented(t("targetGpa"), [["cgpa", t("cumulativeScope")], ["semester", t("thisTermScope")]], n.scope, (v) => { n.scope = v; n.result = null; render(); }),
      h("label", { class: "label" }, t("targetGpa"), target),
      h("button", { type: "button", class: "btn primary", disabled: app.busy.gpaPlan || null, onClick: gpaPlan, text: t("calculate") })), 2));
    const r = n.result;
    if (r) {
      const names = Object.fromEntries(courses.map((c) => [c.name, inLang(c.name, c.name_ar)]));
      const each = Object.entries(r.each || {}).map(([name, mark]) => h("div", { class: "line kv" },
        h("span", { class: "grow", dir: "auto", text: names[name] || name }),
        h("b", { class: "num", text: mark <= 0 ? t("anything") : mark > (r.ceilings || {})[name] ? t("maxIs", { x: num(r.ceilings[name]) }) : num(Math.ceil(mark)) })));
      parts.push(enter(h("div", { class: "result-wrap" },
        h("div", { class: "result" + (r.status === "out_of_reach" ? " bad" : "") },
          h("strong", { text: t("st_" + r.status) }),
          r.needed !== null && r.needed !== undefined && r.status !== "secured" ? h("p", { text: t("eachNeeds", { x: num(Math.ceil(r.needed)) }) }) : null,
          r.semester !== null && r.semester !== undefined ? h("p", { class: "muted", text: t("endsAt", { s: fmtNumber(r.semester, 1) + " (≈ " + (Number(r.semester) / 25).toFixed(2) + " / 4)", c: fmtNumber(r.cgpa, 2) + " (≈ " + (Number(r.cgpa) / 25).toFixed(2) + " / 4)" }) }) : null),
        each.length ? card({ class: "card padded table" }, each) : null), 3));
    }
  }
  return h("div", { class: "page narrow" }, parts);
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
    e.approval ? t("approval") : "", e.state === "if" ? reasonText(e) : "", (e.unknown || []).length ? t("unknownPrereq") : ""].filter(Boolean);
  return h("div", { class: "row" },
    open ? h("span", { class: "tick", "aria-hidden": "true" }, icon("check", 13)) : h("span", { class: "tile small amber", "aria-hidden": "true" }, icon("clock", 14)),
    rowText(inLang(e.name_en, e.name_ar), open ? notes.join(" · ") : reasonText(e), open ? "" : "amber"),
    e.kind === "retake" ? h("span", { class: "tag", text: t("retake") }) : null);
}

function courseRow(c, choice) {
  const failed = c.status === "failed";
  return h("div", { class: "row slim" },
    failed ? h("span", { class: "tag", text: choice ? t("failedBefore") : t("retake") }) : h("span", { class: "bullet", "aria-hidden": "true" }),
    h("span", { class: "title grow", dir: "auto", text: inLang(c.name_en, c.name_ar || c.name) }),
    h("span", { class: "end num", text: hours(c.hours) }));
}

function examLine(exam) {
  const words = { exempt: t("exempt"), passed: t("tookPassed"), in_progress: t("takingNow"), failed: t("mustRetake") }[exam.status] || t("toTake");
  const done = exam.status === "exempt" || exam.status === "passed";
  return h("div", { class: "row slim" },
    h("span", { class: "tile small" + (done ? " olive" : " amber") }, icon(done ? "check" : "clock", 14)),
    rowText(inLang(exam.subject, exam.subject_ar), words),
    exam.status === "exempt" ? null : h("span", { class: "end num", text: hours(exam.hours) }));
}

function viewPlan(d, p) {
  const parts = [pageHead(t("yourDegree"), t("plan"))];
  if (!d || !d.available) return h("div", { class: "page narrow single" }, parts, emptyCard(t("degreeMissing")));
  return h("div", { class: "page narrow" }, parts, planParts(d, p, "planHours"));
}

function graduationCard(gr) {
  /* When the degree may be finished (data.graduation): this term's courses counted as passed, the most each term may
     take — without summer terms, and with them when that is sooner. */
  if (!gr) return null;
  if (!gr.left) {
    return card({ class: "card padded grad" }, h("span", { class: "label", text: t("gradTitle") }),
      h("strong", { class: "grad-term", dir: "auto", text: gr.done ? termName(gr.done) : t("gradComplete") }),
      gr.done ? h("span", { class: "muted small", text: t("gradThisTerm") }) : null);
  }
  const plain = gr.no_summer, fast = gr.fastest;
  return card({ class: "card padded grad" },
    h("span", { class: "label", text: t("gradTitle") }),
    h("strong", { class: "grad-term", dir: "auto", text: plain ? termName(plain.term) : t("notWithin") }),
    h("span", { class: "muted small", text: t("gradLeft", { n: num(gr.left) }) }),
    fast && (!plain || fast.term !== plain.term) ? h("div", { class: "line grad-alt" }, icon("week", 16),
      h("span", { dir: "auto", text: t("gradFast", { x: termName(fast.term) }) })) : null);
}

function termOptions(kind, left, rules) {
  /* The hours a term may take with `left` still to pass (registration.py's rules): 0 (not this term), the usual
     loads, and — only when it can be the last term — all that is left, up to 21 (12 in a summer). */
  const summer = kind === "summer";
  const usual = summer ? rules.summer : rules.regular, top = summer ? rules.summer_top : rules.regular_top;
  const options = new Set([0, ...usual]);
  if (left > 0 && left <= top) options.add(left);
  return [...options].filter((hrs) => hrs <= left).sort((a, b) => a - b);
}

function gradPlanner(gr, key) {
  /* Split the hours left over the terms ahead yourself: each term's choice, the hours left after it, and the term it
     ends in. Starts from the quickest plan without summer terms; nothing is saved. */
  if (!gr || !gr.left || !gr.terms.length) return null;
  app.gradPlans = app.gradPlans || {};
  const preset = (p) => gr.terms.map((_, n) => (p && p.hours[n] !== undefined ? p.hours[n] : gr.terms[n].kind === "summer" ? 0 : 18));
  if (!app.gradPlans[key] || app.gradPlans[key].length !== gr.terms.length) app.gradPlans[key] = preset(gr.no_summer || gr.fastest);
  const plan = app.gradPlans[key];
  const set = (values) => { app.gradPlans[key] = values; render(); };
  let left = gr.left, end = null, used = 0;
  const rows = [];
  for (let n = 0; n < gr.terms.length && left > 0; n++) {
    const term = gr.terms[n], options = termOptions(term.kind, left, gr.rules);
    let take = plan[n] || 0;
    if (!options.includes(take)) take = options.filter((o) => o <= take).pop() || 0;
    plan[n] = take;
    left -= take;
    if (take) used++;
    if (left <= 0) end = term;
    rows.push(h("div", { class: "plan-row" + (left <= 0 ? " last" : "") + (take ? "" : " skipped") },
      h("div", { class: "plan-term" }, h("strong", { dir: "auto", text: termName(term.term) }),
        h("span", { class: "muted small", text: left <= 0 ? t("gradHere") : take ? t("leftAfter", { n: num(left) }) : t("skippedTerm") })),
      h("div", { class: "chips" }, options.map((o) => h("button", { type: "button", class: "chip" + (o === take ? " on" : ""),
        "aria-pressed": String(o === take), onClick: () => { plan[n] = o; set(plan.slice()); }, text: o ? num(o) : t("skipTerm") })))));
  }
  return card({ class: "card padded planner" },
    h("div", { class: "line" }, h("div", { class: "grow" }, h("span", { class: "label", text: t("plannerTitle") }),
      h("strong", { class: "grad-term", dir: "auto", text: end ? termName(end.term) : t("notWithin") }),
      end ? h("span", { class: "muted small", text: used === 1 ? t("termsUsed1") : t("termsUsed", { n: used }) }) : null)),
    h("div", { class: "chips" },
      gr.no_summer ? h("button", { type: "button", class: "chip", onClick: () => set(preset(gr.no_summer)), text: t("presetNoSummer") }) : null,
      gr.fastest ? h("button", { type: "button", class: "chip", onClick: () => set(preset(gr.fastest)), text: t("presetFast") }) : null),
    h("div", { class: "plan-rows" }, rows),
    h("p", { class: "muted small", text: t("plannerHint") }));
}

/* The bot's own fixed headings, as an entry in Updates is titled on the Arabic app. The bot writes them in English
   (they go to the chat too); what follows a colon (a course, a mark) is kept as it is. A heading not listed here
   shows as the bot wrote it. */
const TITLES_AR = {
  "New Assignment": "واجب جديد", "New File": "ملف جديد", "New Quiz / Exam": "اختبار جديد",
  "New Announcement": "إعلان جديد", "New Page": "صفحة جديدة", "New Course Info": "معلومة جديدة عن المادة",
  "New Section Description": "وصف قسم جديد", "New Online Lecture": "محاضرة أونلاين جديدة",
  "Attendance Check-in": "تسجيل الحضور", "New Content": "محتوى جديد", "Content Updated": "تعدّل المحتوى",
  "Grade Posted": "نزلت علامة", "Marks Detected": "نزلت علامات", "New Forum Reply": "رد جديد بالمنتدى",
  "New Forum Topic": "موضوع جديد بالمنتدى", "New Moodle Message": "رسالة جديدة على Moodle",
  "New Moodle Notification": "إشعار جديد على Moodle", "Reminder": "تذكير", "Reminder — 1 hour to go": "تذكير — باقي ساعة",
  "Checked In — Attendance Recorded": "انسجل حضورك", "Class Ended — Cambridge One": "خلصت الحصة — Cambridge One",
  "Overdue — still accepted": "متأخر — لسا بيقبل", "Midterm Watch": "مراقبة الميد", "Registration": "التسجيل",
  "Microsoft Sign-in Approval": "موافقة دخول Microsoft", "Portal Verification": "كود تحقق البوابة",
  "Finals Watch needs a verification code": "مراقبة الفاينل بدها كود تحقق", "The bot is back": "البوت رجع",
  "The bot isn't responding": "البوت مش عم يرد", "Back to normal": "رجع كل اشي طبيعي",
  "Courses Taken": "المواد اللي أخذتها", "Updates": "تحديثات",
};

function feedTitle(e) {
  /* An entry's title in the app's language: the bot's fixed heading in Arabic, what follows its colon as it is. */
  const title = String((e && e.title) || "");
  if (prefs.lang !== "ar") return title;
  if (TITLES_AR[title]) return TITLES_AR[title];
  const cut = title.indexOf(":");
  const head = cut > 0 ? title.slice(0, cut).trim() : "";
  return head && TITLES_AR[head] ? `${TITLES_AR[head]}: ${title.slice(cut + 1).trim()}` : title;
}

function termName(term) {
  /* "Second semester 2027/2028" in the app's language. */
  if (prefs.lang !== "ar") return term;
  const year = (String(term).match(/\d{4}\/\d{4}/) || [""])[0];
  const kind = /summer/i.test(term) ? "الفصل الصيفي" : /second/i.test(term) ? "الفصل الثاني" : /first/i.test(term) ? "الفصل الأول" : null;
  return kind ? `${kind} ${year}`.trim() : term;
}

function planParts(d, p, hoursKey) {
  /* The Degree plan's content, for yours and a friend's: progress, when they may graduate, next term's plan, what is
     still to take, this term's courses, placement exams. hoursKey: where the chosen number of hours is kept. */
  const parts = [];
  let i = 1;
  const g = d.progress;
  const term = g.term > 0;
  const counted = Number(g.term_counted ?? g.term) || 0;
  const left = Math.max(term ? g.after : g.remaining, 0);
  parts.push(enter(card({ class: "card padded progress" },
    h("div", { class: "line" }, h("b", { class: "big", text: term ? t("hoursLeftAfter", { n: left }) : t("hoursLeft", { n: left }) }),
      h("span", { class: "muted", text: t("ofDegree", { a: g.passed, b: g.degree }) })),
    h("div", { class: "stackbar", role: "img", "aria-label": `${g.passed} ${t("passed")}, ${counted} ${t("thisTermShort")}, ${left} ${t("leftShort")}` },
      h("span", { class: "s-pass", style: `flex:${Number(g.passed) || 0}` }), term ? h("span", { class: "s-term", style: `flex:${counted}` }) : null,
      h("span", { class: "s-left", style: `flex:${left || 0.001}` })),
    h("div", { class: "legend" },
      h("span", {}, h("i", { class: "s-pass" }), `${t("passed")} ${g.passed}`),
      term ? h("span", {}, h("i", { class: "s-term" }), `${t("thisTermShort")} ${counted}`) : null,
      h("span", {}, h("i", { class: "s-left" }), `${t("leftShort")} ${left}`)),
    d.read_at ? h("span", { class: "muted small", text: t("readOn", { x: fmtSpan(d.read_at - Date.now() / 1000) }) }) : null), i++));
  if (d.graduation) parts.push(enter(gradPlanner(d.graduation, hoursKey) || graduationCard(d.graduation), i++));

  if (p && p.available) {
    if (!p.left) parts.push(enter(emptyCard(t("planDone")), i++));
    else {
      const offers = p.proposals || [];
      const chosen = offers.find((o) => o.hours === app[hoursKey]) || offers[0];
      const byCode = Object.fromEntries(p.entries.map((e) => [e.code, e]));
      const held = p.entries.filter((e) => e.state === "blocked");
      parts.push(enter(h("section", { class: "stack" },
        sectionTitle(t("nextTerm"), h("span", { class: "muted small", dir: "auto", text: termName(p.term) })),
        offers.length ? h("div", { class: "chips" }, h("span", { class: "muted small", text: t("hours") }),
          offers.map((o) => h("button", { type: "button", class: "chip" + (o === chosen ? " on" : ""), "aria-pressed": String(o === chosen),
            onClick: () => { app[hoursKey] = o.hours; render(); }, text: String(o.hours) }))) : null,
        chosen ? card({ class: "card list" }, chosen.codes.map((code) => byCode[code] ? planEntryRow(byCode[code], true) : null)) : null,
        chosen && chosen.short ? h("span", { class: "muted small", text: t("planShort", { h: chosen.total }) }) : null), i++));
      if (held.length) {
        parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("notYetWhy")),
          card({ class: "card list" }, held.map((e) => planEntryRow(e, false)))), i++));
      }
    }
  }
  if (d.portal_url && safeUrl(d.portal_url)) {
    parts.push(enter(h("a", { class: "btn primary", href: d.portal_url, target: "_blank", rel: "noopener noreferrer" }, t("openPortal"), icon("out", 16)), i++));
  }
  parts.push(h("p", { class: "foot", text: t("planNote") }));
  if (d.groups.length) {
    parts.push(h("details", { class: "more" }, h("summary", {}, t("stillToTake"), icon("down", 16)),
      d.groups.map((grp) => {
        const label = grp.choice ? (grp.pick === 1 ? t("pickOne") : grp.pick ? t("pickN", { n: grp.pick }) : t("pickH", { h: grp.left })) : hours(grp.left);
        return card({ class: "card list group" },
          h("div", { class: "group-head" }, h("strong", { dir: "auto", text: prefs.lang === "ar" ? grp.title_ar : grp.title }), h("span", { class: "muted small", text: label })),
          grp.courses.map((c) => courseRow(c, grp.choice)));
      })));
  }
  if (d.this_term.length) {
    parts.push(h("details", { class: "more" }, h("summary", {}, t("thisTermTitle"), icon("down", 16)),
      card({ class: "card list" }, d.this_term.map((c) => h("div", { class: "row slim" }, h("span", { class: "bullet now", "aria-hidden": "true" }),
        rowText(inLang(c.name_en, c.name_ar || c.name), prefs.lang === "ar" ? c.group_ar : c.group), h("span", { class: "end num", text: hours(c.hours) })))),
      d.completes.length ? h("p", { class: "foot", text: `${t("completes")}: ${d.completes.map((c) => (prefs.lang === "ar" ? c.title_ar : c.title)).join(" · ")}` }) : null));
  }
  if (d.placement) {
    parts.push(h("details", { class: "more" }, h("summary", {}, `${t("placementTitle")} · +${d.placement.extra}${d.placement.left ? "" : " · " + t("placementDone")}`, icon("down", 16)),
      card({ class: "card list" }, d.placement.exams.map(examLine))));
  }
  return parts;
}

function viewReminders(d) {
  const now = d.now;
  const endOfDay = new Date(now * 1000); endOfDay.setHours(24, 0, 0, 0);
  const soon = d.reminders.filter((r) => r.due < endOfDay.getTime() / 1000);
  const later = d.reminders.filter((r) => r.due >= endOfDay.getTime() / 1000);
  const reminderRow = (r) => h("div", { class: "row reminder-row" },
    h("span", { class: "when" }, h("b", { text: fmtTime(r.due) }), h("span", { text: fmtWeekday(r.due) })),
    rowText(r.note.split("\n")[0], [fmtLeft(r.due - now), r.course ? r.course : r.note.split("\n").slice(1).join(" ")].filter(Boolean).join(" · ")),
    h("div", { class: "row-actions" },
      iconButton("edit", t("editReminder"), () => openSheet({ kind: "reminder", id: r.id, note: r.note, due: r.due, pick: true, dueAt: null }), "small"),
      iconButton("snooze", t("snooze"), () => reminderAction({ action: "snooze", id: r.id }, t("snoozed")), "small"),
      iconButton("trash", t("delete"), () => { if (confirm(t("deleteConfirm"))) reminderAction({ action: "delete", id: r.id }, t("deleted")); }, "small danger")));
  let i = 1;
  const parts = [pageHead(t("reminders"), t("comingUpN", { n: d.reminders.length }), [plusButton()])];
  if (!d.reminders.length) {                          // titled like Open tasks beside it, so the two stand level
    parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("yourReminders")),
      emptyCard(t("noReminders"))), i++));
  }
  if (soon.length) parts.push(enter(h("section", { class: "stack" }, h("h2", { class: "group-title", text: t("groupToday") }), card({ class: "card list" }, soon.map(reminderRow))), i++));
  if (later.length) parts.push(enter(h("section", { class: "stack" }, h("h2", { class: "group-title", text: t("later") }), card({ class: "card list" }, later.map(reminderRow))), i++));
  parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("openTasks")),
    card({ class: "card list" }, d.tasks.length ? d.tasks.map((task) => h("div", { class: "row-wrap" }, taskRow(task, now),
      h("div", { class: "row-actions" }, remindButton(`${task.name} · ${inLang(task.course, task.course_ar)}`, task.due))))
      : h("p", { class: "empty", text: t("noTasks") }))), i++));
  return h("div", { class: "page narrow" }, parts);
}

function viewAttendance(w) {
  const total = w.attendance.reduce((sum, a) => sum + a.count, 0);
  const close = w.attendance.some((a) => a.state !== "ok");
  const parts = [pageHead(t("attendance"), close ? t("attendanceClose", { n: total }) : total === 1 ? t("attendanceSum1") : t("attendanceSum", { n: total })), coursesSwitch()];
  let i = 1;
  if (w.question) parts.push(enter(attendCard(w.question, w.now), i++));
  const recent = w.recent || [];
  if (recent.length) {
    if (!app.recordPick || !recent.some((day) => day.day === app.recordPick.day)) {
      const first = recent[0];
      app.recordPick = { day: first.day, absent: first.courses.filter((c) => c.absent).map((c) => c.course) };
    }
    const pick = app.recordPick;
    const day = recent.find((x) => x.day === pick.day);
    const busy = !!app.busy.attend;
    parts.push(enter(card({ class: "card padded", "aria-label": t("recordDay") },
      h("div", { class: "line" }, h("strong", { text: t("recordDay") }),
        day.answered ? h("span", { class: "muted small", text: t("answered_" + day.answered) }) : null),
      h("div", { class: "chips scroll" }, recent.map((x) => h("button", { type: "button", class: "chip" + (x.day === pick.day ? " on" : ""),
        "aria-pressed": String(x.day === pick.day), onClick: () => {
          app.recordPick = { day: x.day, absent: x.courses.filter((c) => c.absent).map((c) => c.course) }; render();
        } }, `${dayShort(new Date(isoDay(x.day) * 1000).getDay())} ${new Date(isoDay(x.day) * 1000).getDate()}`))),
      h("p", { class: "muted", text: t("recordDayHint") }),
      h("div", { class: "chips" }, day.courses.map((c) => {
        const on = pick.absent.includes(c.course);
        return h("button", { type: "button", class: "chip" + (on ? " missed" : ""), "aria-pressed": String(on), onClick: () => {
          pick.absent = on ? pick.absent.filter((x) => x !== c.course) : pick.absent.concat(c.course); render();
        } }, on ? icon("cross", 14) : null, courseName(c));
      })),
      h("button", { type: "button", class: "btn primary", disabled: busy || null, onClick: () => recordDay(pick.day, pick.absent),
        text: pick.absent.length === 0 ? t("attendedAll") : pick.absent.length === 1 ? t("saveAbsence") : t("saveAbsences", { n: pick.absent.length }) })), i++));
  }
  parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("everyCourse")),
    card({ class: "card list" }, w.attendance.length ? w.attendance.map((a) => h("div", { class: "row abs-row state-" + a.state },
      h("span", { class: "body" },
        h("span", { class: "line" }, h("span", { class: "title", dir: "auto", text: inLang(a.course, a.course_ar) }),
          h("span", { class: "count", text: `${a.count} / ${a.allowed}` })),
        absenceCells(a), h("span", { class: "sub", text: absenceText(a) })),
      stepper(a.course, a))) : h("p", { class: "empty", text: t("noAbsences") }))), i++));
  return h("div", { class: "page narrow" }, parts);
}

function viewRecord(r) {
  const parts = [pageHead(t("record"), t("recordSub"))];
  if (!r.transcript && !r.balance) return h("div", { class: "page narrow single" }, parts, emptyCard(t("recordMissing")));
  let i = 1;
  if (r.balance) {
    const total = Number(r.balance.total);
    const text = Math.abs(total) < 0.005 ? t("nothingDue") : total > 0 ? t("amountDue", { x: total.toFixed(2) }) : t("credit", { x: Math.abs(total).toFixed(2) });
    parts.push(enter(card({ class: "card padded" + (total > 0.005 ? " amber-card" : "") },
      h("div", { class: "line" }, h("strong", { text: t("balance") }), h("span", { class: "muted small", text: t("balanceUpdated", { x: fmtSpan(r.balance.at - Date.now() / 1000) }) })),
      h("b", { class: "big", text })), i++));
  }
  if (r.transcript) {
    const failed = [];
    for (const term of r.transcript.terms) {
      for (const c of term.courses) if (c.passed === false && !c.repeated) failed.push(inLang(c.name_en, c.name_ar));
    }
    parts.push(enter(termsSection(r.transcript.terms), i++));
    if (failed.length) parts.push(enter(h("div", { class: "note amber", text: t("failedNote", { x: joinNames(Array.from(new Set(failed))) }) }), i++));
  }
  return h("div", { class: "page narrow" }, parts);
}

function termsSection(terms) {
  /* Every term of a transcript, newest open: each course with its mark (a fail in red). Yours and a guest's. */
  const rows = terms.map((term, n) => h("details", { class: "term", open: n === 0 || null },
    h("summary", {}, h("span", { class: "grow", dir: "auto", text: termName(term.term) }),
      term.in_progress ? h("span", { class: "muted small", text: t("inProgress") })
        : [h("span", { class: "stack-tight" }, h("b", { class: "num", text: fmtNumber(term.average, 1) }), ofFour(term.average)),
          h("span", { class: "stack-tight" }, h("span", { class: "muted num", text: fmtNumber(term.cumulative, 2) }), ofFour(term.cumulative))],
      icon("down", 14)),
    term.courses.map((c) => h("div", { class: "line kv" }, h("span", { class: "grow", dir: "auto", text: inLang(c.name_en, c.name_ar) }),
      h("b", { class: "num" + (c.passed === false ? " danger" : ""), text: c.mark === null || c.mark === undefined ? "—" : num(c.mark) })))));
  return h("section", { class: "stack" }, sectionTitle(t("everyTerm"), h("span", { class: "muted small", text: t("termGpa") })),
    card({ class: "card list terms" }, rows));
}

// ------------------------------------------------------------------ a friend's record, once (web/guest.py)

const guestForm = { user: "", password: "", code: "", custom: "" };     // this page only: the password never leaves memory

function guestReset() {
  guestForm.password = ""; guestForm.code = ""; guestForm.custom = "";
}

function guestLeave() {
  /* Away from the screen: what was typed and the friend's record leave the page (the server keeps the session). */
  guestReset();
  app.guest = null;
  app.guestTarget = null;
  clearTimeout(app.guestTimer);
}

async function guestAct(payload, after) {
  if (app.busy.guest) return;
  app.busy.guest = true;
  render();
  try {
    const answer = await post("/api/guest", payload);
    if (answer.ok) {
      const before = app.guest && app.guest.state;
      app.guest = answer.body;
      guestStepped(before);
      app.changedAt.guest = Date.now();
      if (after) after();
    } else if (answer.status !== 401) notify(answer.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  } finally {
    app.busy.guest = false;
    render();
  }
}

function guestStart() {
  const user = guestForm.user.trim(), password = guestForm.password;
  if (!user || !password) { notify(t("guestNeedId")); return; }
  guestForm.password = "";                                 // gone from the page the moment it is sent
  app.guestTarget = null; app.guestTab = "overview"; app.guestPlanHours = null;
  guestAct({ action: "start", user, password });
}

function guestEnd(said) {
  guestReset();
  app.guestTarget = null;
  guestAct({ action: "end" }, () => { if (said) notify(t("guestSignedOut")); });
}

async function guestTarget(value) {
  if (app.busy.guestTarget) return;
  app.busy.guestTarget = true;
  app.guestTarget = { value, result: app.guestTarget && app.guestTarget.value === value ? app.guestTarget.result : null };
  render();
  try {
    const answer = await post("/api/guest", { action: "target", target: value });
    if (answer.ok) app.guestTarget = { value, result: answer.body };
    else if (answer.status !== 401) { notify(answer.body.error || t("actionFailed")); if (answer.status === 400) await loadTab("guest"); }
  } catch (e) {
    notify(t("offline"));
  } finally {
    app.busy.guestTarget = false;
    render();
  }
}

function guestWatch() {
  /* While the sign-in runs or waits for its code, look again every 2 s (only on this screen). */
  clearTimeout(app.guestTimer);
  const g = app.guest;
  if (app.tab !== "guest" || !g || (g.state !== "signing" && g.state !== "code")) return;
  app.guestTimer = setTimeout(async () => {
    const before = g.state;
    await loadTab("guest");
    guestStepped(before);
    if (typing()) app.stale = true; else render();
  }, 2000);
}

function guestStepped(before) {
  /* A new step (the code field, the record, a failure) comes in as a screen does the first time. */
  if (app.guest && app.guest.state !== before) app.seen.guest = false;
}

function guestField(props, key) {
  const el = h("input", Object.assign({ class: "field", autocomplete: "off", autocapitalize: "off", spellcheck: "false" }, props));
  el.value = guestForm[key];
  el.addEventListener("input", () => { guestForm[key] = el.value; });
  return el;
}

function targetRows(r) {
  const first = r.in_progress ? t("thisTermN") : t("nextTermN");
  const label = { 1: first, 2: t("plusOne", { x: first }), 3: t("plusTwo", { x: first }) };
  return r.rows.map((x) => {
    const tone = x.verdict === "out" ? " danger" : x.verdict === "secured" || x.verdict === "pass" ? " olive-text" : "";
    const answer = x.verdict === "ok" ? fmtNumber(Math.ceil(x.needed * 10) / 10, 1) : t("v_" + x.verdict, { x: fmtNumber(Math.ceil(x.needed * 10) / 10, 1) });
    return h("div", { class: "line kv" },
      h("span", { class: "grow" }, h("span", { text: label[x.terms] }), h("span", { class: "muted small", text: hours(num(x.hours)) })),
      x.verdict === "ok" ? h("b", { class: "num", text: answer }) : h("span", { class: "small strong-word" + tone, text: answer }));
  });
}

const WEEK_INDEX = { sun: 0, mon: 1, tue: 2, wed: 3, thu: 4 };      // dayName / dayShort count from Sunday
const SPAN_FROM = 8 * 60, SPAN_TO = 20 * 60;                          // freetime.DAY_FROM … DAY_TO

function hm(text) {
  const [a, b] = String(text).split(":").map(Number);
  return a * 60 + b;
}

function duration(minutes) {
  const h_ = Math.floor(minutes / 60), m = minutes % 60;
  return h_ && m ? t("durationHM", { h: h_, m }) : h_ ? t("durationH", { h: h_ }) : t("durationM", { m });
}

function nextAt(day, hhmm) {
  /* The next time this weekday and time comes (this week, or next week when it has passed). */
  const now = new Date(), at = new Date(now);
  const [hh, mm] = String(hhmm).split(":").map(Number);
  at.setHours(hh, mm, 0, 0);
  at.setDate(at.getDate() + ((WEEK_INDEX[day] - now.getDay() + 7) % 7));
  if (at <= now) at.setDate(at.getDate() + 7);
  return at.getTime() / 1000;
}

function spanBar(from, to, cls, label) {
  const start = Math.max(hm(from), SPAN_FROM), end = Math.min(hm(to), SPAN_TO);
  if (end <= start) return null;
  const pos = ((start - SPAN_FROM) / (SPAN_TO - SPAN_FROM)) * 100, width = ((end - start) / (SPAN_TO - SPAN_FROM)) * 100;
  return h("span", { class: "span " + cls, title: label || null, style: `inset-inline-start:${pos.toFixed(2)}%;width:${width.toFixed(2)}%` });
}

function togetherWeek(tg) {
  /* Sunday to Thursday as three lanes over 8 am – 8 pm: you, them, and the time you are both free. */
  const ticks = [8, 12, 16, 20].map((hour) => h("span", { class: "tick-label", style: `inset-inline-start:${(((hour * 60) - SPAN_FROM) / (SPAN_TO - SPAN_FROM) * 100).toFixed(2)}%`,
    text: clock(`${hour}:00`).replace(":00", "") }));
  const best = tg.best;
  const rows = tg.days.filter((d) => d.mine.length || d.theirs.length).map((d) => h("div", { class: "tw-row" + (d.kind === "both" ? " both" : "") },
    h("span", { class: "tw-day", text: dayShort(WEEK_INDEX[d.day]) }),
    h("span", { class: "tw-track" },
      d.free.filter((f) => f.campus).map((f) => spanBar(f.from, f.to, "free campus", `${clock(f.from)} – ${clock(f.to)}`)),
      best && best.why === "edge" && best.day === d.day ? spanBar(best.from, best.to, "free edge", `${clock(best.from)} – ${clock(best.to)}`) : null,
      h("span", { class: "lane mine" }, d.mine.map((x) => spanBar(x.from, x.to, x.campus ? "lec" : "lec online"))),
      h("span", { class: "lane theirs" }, d.theirs.map((x) => spanBar(x.from, x.to, x.campus ? "lec" : "lec online"))))));
  return card({ class: "card padded tw" },
    h("div", { class: "tw-legend" },
      h("span", {}, h("i", { class: "dot mine" }), t("you")), h("span", {}, h("i", { class: "dot theirs" }), t("them")),
      h("span", {}, h("i", { class: "dot free" }), t("freeKey"))),
    rows, h("div", { class: "tw-ticks" }, h("span", { class: "tw-day" }), h("span", { class: "tw-track" }, ticks)));
}

function togetherSection(g) {
  const tg = g.record.together;
  if (!tg || !tg.available) return [sectionTitle(t("together")), h("p", { class: "muted small", text: t("noTheirTimetable") })];
  const days = (list) => joinNames(list.map((d) => dayName(WEEK_INDEX[d])));
  const parts = [sectionTitle(t("together"))];
  const b = tg.best;
  if (b) {
    parts.push(card({ class: "card padded best-card" },
      h("span", { class: "label", text: t("bestTime") }),
      h("div", { class: "line" }, h("strong", { class: "best-when grow", text: `${dayName(WEEK_INDEX[b.day])} · ${clock(b.from)} – ${clock(b.to)}` }),
        h("span", { class: "pill", text: duration(b.minutes) })),
      h("span", { class: "muted small", text: b.why === "campus" ? t("bestCampus") : t("bestEdge") }),
      h("button", { type: "button", class: "btn soft", onClick: () => openSheet({ kind: "reminder", note: t("meetNote"),   // never their ID: a reminder is kept
        due: nextAt(b.day, b.from), pick: true, dueAt: null }) }, icon("reminders", 18), t("remindMe"))));
  } else {
    parts.push(emptyCard(t("noTogether")));
  }
  parts.push(h("p", { class: "muted small together-facts", text: tg.both_days.length ? t("bothDays", { d: days(tg.both_days) }) : t("noBothDays") }),
    togetherWeek(tg));
  if (tg.shared && tg.shared.length) {
    parts.push(sectionTitle(t("sharedTitle")), card({ class: "card list" }, tg.shared.map((c) => h("div", { class: "row" },
      h("span", { class: "tile olive" }, icon("courses", 16)),
      rowText(inLang(c.name_en, c.name_ar) || c.code,
        c.same_section === true ? t("sameSection") : c.same_section === false ? t("otherSection") : null)))));
  }
  return parts;
}

function thisTermCard(r) {
  /* This term's courses with their marks as published (the results page over the transcript), like Grades. */
  const term = r.terms && r.terms[0] && r.terms[0].in_progress ? r.terms[0] : null;
  if (!term) return null;
  const out = term.courses.filter((c) => c.mark !== null && c.mark !== undefined);
  const weight = out.reduce((s, c) => s + (Number(c.hours) || 0), 0);
  const avg = weight ? out.reduce((s, c) => s + Number(c.mark) * (Number(c.hours) || 0), 0) / weight : null;
  return h("section", { class: "stack" },
    sectionTitle(t("termMarksTitle")),
    h("p", { class: "muted small together-facts", text: t("publishedOf", { a: out.length, b: term.courses.length })
      + (avg !== null ? " · " + t("avgSoFar", { x: fmtNumber(avg, 1) + " (≈ " + (avg / 25).toFixed(2) + " / 4)" }) : "") }),
    card({ class: "card list" }, term.courses.map((c) => {
      const has = c.mark !== null && c.mark !== undefined;
      const low = has && Number(c.mark) < (r.pass_mark || 50);
      return h("div", { class: "row bar-row" },
        h("span", { class: "body" }, h("span", { class: "title", dir: "auto", text: inLang(c.name_en, c.name_ar) }),
          h("span", { class: "bar" + (low ? " amber" : "") }, h("i", { style: `width:${has ? Math.max(0, Math.min(100, Number(c.mark))) : 0}%` }))),
        h("span", { class: "end num" + (!has ? " muted" : low ? " danger" : ""), text: has ? num(c.mark) : t("notOut") }));
    })));
}

function guestSummary(g) {
  const r = g.record, deg = r.degree && r.degree.progress;
  const facts = [[t("statusLabel"), inLang(r.status, r.status_ar)], [t("major"), r.major]].filter(([, v]) => v);
  return card({ class: "card padded wide" },
    h("div", { class: "line" }, h("span", { class: "tile olive" }, icon("guest", 18)), h("strong", { class: "grow", dir: "auto", text: t("guestOf", { u: g.user }) })),
    h("div", { class: "stats inline-stats" },
      h("div", { class: "stat" }, h("b", { class: "num", text: fmtNumber(r.cgpa, 2) }), ofFour(r.cgpa), h("span", { text: t("cgpaNow") })),
      h("div", { class: "stat" }, h("b", { class: "num" }, num(deg ? deg.passed : r.passed_hours), deg ? h("small", { text: ` / ${num(deg.degree)}` }) : null),
        h("span", { text: t("passedHours") }))),
    r.portal_cgpa !== null && r.portal_cgpa !== undefined && r.cgpa !== r.portal_cgpa
      ? h("span", { class: "muted small", text: t("portalShows", { x: fmtNumber(r.portal_cgpa, 2) }) }) : null,
    facts.map(([k, v]) => h("div", { class: "line kv" }, h("span", { class: "grow muted", text: k }), h("span", { dir: "auto", text: v }))));
}

function guestRecord(g) {
  /* A friend's page, as yours: a summary, then Overview (this term, graduation, a target), Degree (their plan),
     Transcript (failed courses, every term) and Free time (with you). */
  const r = g.record;
  const tab = ["overview", "degree", "terms", "together", "register"].includes(app.guestTab) ? app.guestTab : "overview";
  const parts = [enter(guestSummary(g), 1),
    enter(segmented(t("guest"), [["overview", t("tabOverview")], ["degree", t("tabDegree")], ["terms", t("tabTerms")], ["together", t("tabTogether")], ["register", t("tabRegister")]],
      tab, (v) => { app.guestTab = v; app.seen.guest = false; moveTo(render); }), 2)];
  let i = 3;
  if (tab === "degree") {
    voice = "_f";
    try {
      parts.push(...(r.degree ? planParts(r.degree, r.registration, "guestPlanHours") : [emptyCard(t("noPlan"))]));
    } finally {
      voice = "";
    }
  } else if (tab === "terms") {
    if (r.owed && r.owed.length) {
      parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("owedTitle")),
        card({ class: "card list" }, r.owed.map((c) => h("div", { class: "row" },
          h("span", { class: "tile amber" }, icon("cross", 16)),
          rowText(inLang(c.name_en, c.name_ar), [termName(c.term || ""), c.retaking ? t("retakingNow") : ""].filter(Boolean).join(" · ")),
          h("span", { class: "end num danger", text: num(c.mark) }))))), i++));
    }
    parts.push(enter(termsSection(r.terms), i++));
  } else if (tab === "together") {
    parts.push(enter(h("section", { class: "stack" }, togetherSection(g)), i++));
  } else if (tab === "register") {
    parts.push(enter(guestRegister(r.register, r.fees), i++));
  } else {
    const term = thisTermCard(r);
    if (term) parts.push(enter(term, i++));
    if (r.degree && r.degree.graduation) parts.push(enter(graduationCard(r.degree.graduation), i++));
    parts.push(...guestTargetParts(i));
  }
  parts.push(h("button", { type: "button", class: "btn danger-btn", disabled: app.busy.guest || null, onClick: () => guestEnd(true) },
    icon("signout", 18), t("guestSignOut")));
  if (g.forget_at) parts.push(h("p", { class: "foot", text: t("guestForgets", { x: fmtTime(g.forget_at) }) }));
  return parts;
}

function guestFees(fees) {
  /* Whether they owe the university anything: a student with fees due can be stopped at registration. */
  if (!fees || typeof fees.due !== "number") return null;
  const due = fees.due, text = due > 0 ? t("gFeesDue", { n: Math.round(due * 100) / 100 }) : due < 0 ? t("gFeesCredit", { n: Math.round(-due * 100) / 100 }) : t("gFeesClear");
  return card({ class: "card padded" }, h("div", { class: "reg-line" }, h("span", { text: t("gFees") }),
    h("strong", { class: due > 0 ? "danger-text" : "", dir: "auto", text })));
}

function guestRegister(x, fees) {
  /* A friend's registration, read only: what they hold now, and what their open courses would allow. */
  const note = h("p", { class: "foot", text: t("gRegNote") });
  const money = guestFees(fees);
  if (!x || x.error || !["closed", "unavailable", "ready"].includes(x.state)) return h("div", { class: "stack" }, money, emptyCard(t("gRegNone")), note);
  if (x.state !== "ready") return h("div", { class: "stack" }, money, emptyCard(x.state === "closed" ? t("gRegClosed") : t("gRegNone")), note);
  const held = (x.held || []).length
    ? card({ class: "card list" }, x.held.map((c) => h("div", { class: "row slim" },
      rowText(c.name, `${t("regHoursUnit", { n: c.hours })} · ${c.confirmed ? "" : t("gRegUnconfirmed")}`.replace(/ · $/, "")))))
    : emptyCard(t("gRegEmpty"));
  const options = (x.options || []).length
    ? (x.options || []).map((o, i) => card({ class: "card padded reg-option" }, h("strong", { text: t("regOption", { n: i + 1 }) }),
      h("span", { class: "muted small", text: o.summary }), regGrid(o.grid),
      o.drops.length || o.adds.length ? h("ul", { class: "reg-rules" }, [...o.adds.map((v) => h("li", { dir: "auto", text: t("regAdd", { x: v }) }))]) : null))
    : [emptyCard(t("gRegNoOptions"))];
  return h("div", { class: "stack" }, money, h("h2", { class: "group-title", text: t("gRegHeld") }), held,
    h("h2", { class: "group-title", text: t("gRegCould") }), options, note);
}

function guestTargetParts(i) {
  const parts = [];
  const chosen = app.guestTarget && app.guestTarget.value;
  const chips = [70, 75, 80, 85, 90].map((v) => h("button", { type: "button", class: "chip" + (chosen === v ? " on" : ""),
    "aria-pressed": String(chosen === v), disabled: app.busy.guestTarget || null, onClick: () => guestTarget(v), text: String(v) }));
  const custom = guestField({ type: "number", inputmode: "decimal", min: 40, max: 100, step: "0.1", placeholder: t("otherTarget"),
    "aria-label": t("otherTarget"), class: "field short" }, "custom");
  const go = h("button", { type: "button", class: "btn inline", disabled: app.busy.guestTarget || null, text: t("calculate"),
    onClick: () => { const v = Number(guestForm.custom); if (guestForm.custom !== "" && Number.isFinite(v)) guestTarget(v); else notify(t("typeMarks")); } });
  const result = app.guestTarget && app.guestTarget.result;
  parts.push(enter(h("section", { class: "stack" }, sectionTitle(t("targetTitle")),
    card({ class: "card padded form" }, h("div", { class: "chips" }, chips), h("div", { class: "pair-fields" }, custom, go)),
    result ? h("div", { class: "result-wrap" }, h("p", { class: "label", text: t("targetLead", { x: num(result.target) }) }),
      card({ class: "card padded table" }, targetRows(result))) : null,
    h("p", { class: "foot", text: t("guestRule") })), i));
  return parts;
}

function viewGuest(g) {
  const parts = [pageHead(t("guest"), t("guestSub"))];
  const busy = !!app.busy.guest;
  if (g.state === "done" && g.record) return h("div", { class: "page narrow" }, parts, guestRecord(g));
  if (g.state === "signing") {
    parts.push(enter(card({ class: "card padded center", "aria-live": "polite" },
      h("span", { class: "spinner" }), h("strong", { dir: "auto", text: t("guestSigning", { u: g.user }) }),
      h("p", { class: "muted", text: t("guestSigningSub") }),
      h("button", { type: "button", class: "btn", disabled: busy || null, onClick: () => guestEnd(false), text: t("guestCancel") })), 1));
  } else if (g.state === "code") {
    const field = guestField({ type: "text", inputmode: "numeric", autocomplete: "one-time-code", maxlength: 14, "aria-label": t("guestCode"),
      placeholder: t("guestCode") }, "code");
    field.addEventListener("keydown", (e) => { if (e.key === "Enter") sendCode(); });
    const sendCode = () => {
      const value = guestForm.code.trim();
      if (!value) return;
      guestForm.code = "";
      guestAct({ action: "code", code: value });
    };
    parts.push(enter(card({ class: "card padded form" },
      h("strong", { text: t("guestCodeTitle") }),
      h("p", { class: "muted", dir: "auto", text: t("guestCodeSub", { u: g.user }) }),
      g.rejected ? h("div", { class: "note amber", text: t("guestCodeRejected") }) : null,
      field,
      h("div", { class: "btn-row" },
        h("button", { type: "button", class: "btn primary", disabled: busy || null, onClick: sendCode, text: t("guestSendCode") }),
        h("button", { type: "button", class: "btn", disabled: busy || null, onClick: () => guestEnd(false), text: t("guestCancel") }))), 1));
  } else if (g.state === "failed") {
    parts.push(enter(card({ class: "card padded amber-card", role: "alert" },
      h("strong", { text: t("guestErr_" + g.error) }),
      g.detail ? h("p", { class: "muted small", dir: "auto", text: g.detail }) : null,
      h("button", { type: "button", class: "btn primary", disabled: busy || null, onClick: () => guestEnd(false), text: t("guestTryAgain") })), 1));
  } else {
    const user = guestField({ type: "text", inputmode: "numeric", name: "guest-id", maxlength: 20, "aria-label": t("guestId") }, "user");
    // A text field drawn as dots where the browser can: a password field would make it offer to save the friend's
    // password in YOUR keychain (it ignores autocomplete=off there). Elsewhere a real password field, never plain text.
    const masked = typeof CSS !== "undefined" && CSS.supports("-webkit-text-security", "disc");
    const password = guestField({ type: masked ? "text" : "password", class: "field" + (masked ? " masked" : ""),
      name: "guest-secret", maxlength: 128, inputmode: "text", "aria-label": t("guestPassword") }, "password");
    password.addEventListener("keydown", (e) => { if (e.key === "Enter") guestStart(); });
    parts.push(enter(card({ class: "card padded form" },
      h("p", { class: "muted", text: t("guestLead") }),
      h("label", { class: "label" }, t("guestId"), user),
      h("label", { class: "label" }, t("guestPassword"), password),
      h("button", { type: "button", class: "btn primary", disabled: busy || null, onClick: guestStart }, icon("guest", 18), t("guestStart"))), 1));
    parts.push(h("p", { class: "foot", text: t("guestPrivacy", { n: g.forget_minutes || 15 }) }));
  }
  return h("div", { class: "page narrow single" }, parts);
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

// ------------------------------------------------------------------ Register for me (the helper: web/register.py)

/* One question at a time. The choices are a draft kept here (a screen redraws itself, so a field's value lives in
   `reg.draft`, not in the page). Nothing reaches the portal from here except "Start watching" and "Register this one",
   each after a clear "what changes"; checking only reads, practice only plays on a made-up portal. Every part that
   needs explaining has an (i): it opens a short note instead of a line of text under it. */
const reg = { tab: "", began: false, draft: null, busy: "", sure: -1, timer: null, watch: 24, openCourse: new Set(), showBlocked: false };
const REG_DAYS = { en: { Sun: "Sun", Mon: "Mon", Tue: "Tue", Wed: "Wed", Thu: "Thu", Sat: "Sat" },
                   ar: { Sun: "الأحد", Mon: "الاثنين", Tue: "الثلاثاء", Wed: "الأربعاء", Thu: "الخميس", Sat: "السبت" } };
const REG_TIMES = (() => { const out = []; for (let m = 7 * 60; m <= 19 * 60; m += 30) out.push(`${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`); return out; })();

function infoButton(key) {
  return h("button", { type: "button", class: "info-btn", "aria-label": t("regInfo"),
    onClick: (e) => { e.stopPropagation(); openSheet({ kind: "info", title: t(key), text: t(key + "Info") }); }, text: "i" });
}

function sheetInfo(s) {
  return { label: s.title, el: h("div", { class: "sheet-body" }, h("h2", { dir: "auto", text: s.title }),
    h("p", { class: "info-text", dir: "auto", text: s.text }), h("button", { type: "button", class: "btn primary", onClick: closeSheet, text: t("close") })) };
}

function regDraft(d) {
  if (!reg.draft) {
    const g = d && d.goal;
    reg.draft = g ? JSON.parse(JSON.stringify(g)) : { pick_for_me: true, ask_first: true, wants: [], hours: [12, 18], mode: "fill", until: "",
      prefs: { earliest: "", latest: "", max_days: null, style: "", avoid_days: [], prefer_days: [] } };
  }
  return reg.draft;
}

async function regAct(payload, busy) {
  if (reg.busy) return null;
  reg.busy = busy; render();
  let answer = null;
  try {
    const res = await post("/api/register", payload);
    if (res.ok) answer = res.body;
    else if (res.status !== 401) notify(res.body.error || t("actionFailed"));
  } catch (e) {
    notify(t("offline"));
  }
  reg.busy = "";
  return answer;
}

function regTake(answer) {
  if (!answer || !answer.status) return;
  app.register = answer;
  app.changedAt.register = Date.now();
}

function regWatch() {
  /* While it checks, waits or works, the screen asks again by itself: the answer appears without a refresh. */
  clearTimeout(reg.timer);
  const d = app.register;
  if (app.tab !== "register" || !d || !(d.looking || d.armed)) return;
  reg.timer = setTimeout(async () => { await loadTab("register"); if (app.tab === "register" && !typing()) render(); }, d.looking ? 3000 : 10000);
}

function weekTable(lines) {
  /* A week written as a text table (| Time | Sun | ... |) drawn as a real table: a row per time, a column per day. */
  const rows = (lines || []).filter((l) => l.trim().startsWith("|")).map((l) => l.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
  const body = rows.filter((r) => !r.every((c) => /^:?-{2,}:?$/.test(c)));
  if (body.length < 2) return null;
  const days = REG_DAYS[prefs.lang] || REG_DAYS.en;
  const cell = (c) => {
    if (c === "X" || c === "") return h("td", { class: "none", text: "·" });
    const online = c.endsWith("(online)");
    return h("td", { dir: "auto" }, online ? c.slice(0, -8).trim() : c, online ? h("span", { class: "wk-online", text: t("onlineTag") }) : null);
  };
  return h("div", { class: "week-wrap" }, h("table", { class: "week-table" },
    h("thead", {}, h("tr", {}, body[0].map((c, i) => h("th", { text: i === 0 ? "" : days[c] || c })))),
    h("tbody", {}, body.slice(1).map((r) => h("tr", {}, r.map((c, i) => i === 0 ? h("th", { class: "time", dir: "ltr", text: c }) : cell(c)))))));
}

function regGrid(lines) {
  return weekTable(lines) || h("p", { class: "muted small", text: (lines || []).join(" ") });
}

function regLine(title, key, end) {
  /* A row of a card: its name, an (i) when it needs explaining, and what you set on the right. */
  return h("div", { class: "reg-line" }, h("span", { class: "reg-name" }, h("span", { dir: "auto", text: title }), key ? infoButton(key) : null), end);
}

function regChoice(title, key, on, pick) {
  const go = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } };
  return h("div", { class: "reg-choice" + (on ? " on" : ""), role: "radio", tabindex: "0", "aria-checked": String(on), onClick: pick, onKeydown: go },
    h("span", { class: "reg-radio", "aria-hidden": "true" }), h("strong", { dir: "auto", text: title }), infoButton(key));
}

function regStepper(value, min, max, set, label, text) {
  return h("div", { class: "reg-stepper" },
    h("button", { type: "button", class: "mini-btn", "aria-label": "−", disabled: value <= min || null, onClick: () => { set(value - 1); render(); }, text: "−" }),
    h("strong", { class: "num", "aria-label": label, text }),
    h("button", { type: "button", class: "mini-btn", "aria-label": "+", disabled: value >= max || null, onClick: () => { set(value + 1); render(); }, text: "+" }));
}

function regChips(key, p) {
  const days = REG_DAYS[prefs.lang] || REG_DAYS.en;
  const none = !(p[key] || []).length;
  return h("div", { class: "chips reg-days" }, h("button", { type: "button", class: "chip app" + (none ? " on" : ""), "aria-pressed": String(none),
    onClick: () => { p[key] = []; render(); }, text: t("regLetApp") }), (app.register.days || []).map((day) => h("button", { type: "button",
    class: "chip" + ((p[key] || []).includes(day) ? " on" : ""), "aria-pressed": String((p[key] || []).includes(day)),
    onClick: () => { const set = new Set(p[key] || []); set.has(day) ? set.delete(day) : set.add(day); p[key] = [...set]; render(); }, text: days[day] || day })));
}

function regTimeSelect(p, key, label, info) {
  const el = h("select", { class: "field reg-select", "aria-label": label },
    h("option", { value: "", text: t("regLetApp") }), REG_TIMES.map((x) => h("option", { value: x, text: x, selected: p[key] === x || null })));
  el.addEventListener("change", () => { p[key] = el.value; });
  return regLine(label, info, el);
}

function regRules(g, d) {
  /* The choices in plain sentences. */
  const days = REG_DAYS[prefs.lang] || REG_DAYS.en;
  const p = g.prefs, list = (xs) => xs.map((x) => days[x] || x).join(", ");
  const known = new Map(((d && d.courses) || []).map((c) => [c.code, inLang(c.name, c.name_ar || c.name)]));
  const rules = [g.pick_for_me ? t("regRuleAuto", { n: g.hours[1] })
    : t("regRuleMine", { n: g.hours[1], x: g.wants.map((w) => (w.must ? "★ " : "") + (known.get(w.code) || w.name || w.code)).join(", ") }),
    g.ask_first ? t("regRuleAsk") : t("regRuleGo")];
  const wishes = [];
  if (p.prefer_days.length) wishes.push(t("regRulePrefer", { x: list(p.prefer_days) }));
  if (p.avoid_days.length) wishes.push(t("regRuleAvoid", { x: list(p.avoid_days) }));
  if (p.max_days) wishes.push(t("regRuleMax", { n: p.max_days }));
  if (p.style) wishes.push(t(p.style === "few" ? "regRuleFew" : "regRuleLight"));
  if (p.earliest) wishes.push(t("regRuleFirst", { x: p.earliest }));
  if (p.latest) wishes.push(t("regRuleLast", { x: p.latest }));
  const ul = (xs) => h("ul", { class: "reg-rules" }, xs.map((x) => h("li", { dir: "auto", text: x })));
  return h("div", { class: "reg-groups" },
    h("div", { class: "reg-group" }, h("span", { class: "reg-tag firm", text: t("regTagRules") }), ul(rules)),
    h("div", { class: "reg-group" }, h("span", { class: "reg-name" }, h("span", { class: "reg-tag", text: t("regTagWishes") }), infoButton("regWishes")),
      wishes.length ? ul(wishes) : h("p", { class: "muted small", text: t("regNoWishes") })));
}

function regBodies(d, g) {
  const p = g.prefs, hoursNow = g.hours[1];
  return {
    1: () => {
      const list = (d.courses || []).map((c) => {
        const want = g.wants.find((w) => w.code === c.code);
        return h("div", { class: "reg-course" },
          h("button", { type: "button", class: "reg-tick" + (want ? " on" : ""), role: "checkbox", "aria-checked": String(!!want), "aria-label": c.name,
            onClick: () => { if (want) g.wants.splice(g.wants.indexOf(want), 1); else g.wants.push({ code: c.code, name: c.name, must: false }); render(); } },
            want ? icon("check", 16) : null),
          h("span", { class: "reg-name grow" }, h("strong", { dir: "auto", text: inLang(c.name, c.name_ar || c.name) }),
            h("span", { class: "muted small", text: t("regHoursUnit", { n: c.hours }) })),
          want ? h("button", { type: "button", class: "mini-btn" + (want.must ? " strong" : ""), "aria-pressed": String(want.must),
            onClick: () => { want.must = !want.must; render(); }, text: "★ " + t("regMust") }) : null);
      });
      return [h("div", { class: "stack", role: "radiogroup" },
          regChoice(t("regAuto"), "regAuto", g.pick_for_me, () => { g.pick_for_me = true; render(); }),
          regChoice(t("regMine"), "regMine", !g.pick_for_me, () => { g.pick_for_me = false; render(); })),
        !g.pick_for_me ? card({ class: "card padded reg-courses" }, list.length ? list : h("p", { class: "empty", text: t("regNoCourses") })) : null,
        card({ class: "card padded" }, regLine(t("regHoursTitle"), "regHoursTitle",
          regStepper(hoursNow, 3, 21, (v) => { g.hours = [Math.min(12, v), v]; }, t("regHoursTitle"), t("regHoursUnit", { n: hoursNow }))))];
    },
    2: () => [card({ class: "card padded" }, regChips("prefer_days", p))],
    3: () => [card({ class: "card padded" }, regChips("avoid_days", p)),
      card({ class: "card padded reg-lines" },
        regLine(t("regMaxDays"), "regMaxDays",
          regStepper(p.max_days || 6, 1, 6, (v) => { p.max_days = v >= 6 ? null : v; }, t("regMaxDays"), p.max_days ? String(p.max_days) : t("regLetApp"))),
        regLine(t("regStyle"), "regStyle"),
        segmented(t("regStyle"), [["", t("regLetApp")], ["few", t("regStyleFew")], ["light", t("regStyleLight")]], p.style || "", (v) => { p.style = v; render(); }))],
    4: () => [card({ class: "card padded reg-lines" }, regTimeSelect(p, "earliest", t("regFirst"), "regFirst"), regTimeSelect(p, "latest", t("regLast"), "regLast"))],
    5: () => [h("div", { class: "stack", role: "radiogroup" },
      regChoice(t("regAsk"), "regAsk", g.ask_first, () => { g.ask_first = true; render(); }),
      regChoice(t("regGo"), "regGo", !g.ask_first, () => { g.ask_first = false; render(); }))],
  };
}

function regChoicesPage(d) {
  /* Every question on one page, each with its own title: change any of them and save; no steps to walk back through. */
  if (d.armed) return h("div", { class: "reg-body" }, card({ class: "card padded" }, h("p", { text: t("regLocked") }),
    h("button", { type: "button", class: "btn danger-btn", disabled: !!reg.busy || null, text: t("regTurnOff"),
      onClick: async () => { regTake(await regAct({ action: "stop" }, "stop")); render(); } })));
  const g = regDraft(d), bodies = regBodies(d, g);
  const ok = g.pick_for_me || g.wants.length;
  return h("div", { class: "reg-body" },
    [1, 2, 3, 4, 5].map((n) => h("section", { class: "reg-section" },
      h("div", { class: "reg-head" }, h("h2", { class: "reg-title", dir: "auto", text: t("reg" + n + "Title") }), infoButton("reg" + n + "Title")),
      h("div", { class: "reg-body" }, bodies[n]()))),
    h("div", { class: "reg-save" }, h("button", { type: "button", class: "btn primary", disabled: !ok || !!reg.busy || null,
      onClick: async () => {
        const a = await regAct({ action: "save", goal: g }, "save");
        regTake(a);
        if (a) { reg.draft = null; reg.tab = "courses"; notify(t("saved")); }
        render();
      }, text: t("save") })));
}

const SEC_DAY = { "ح": 0, "ن": 1, "ث": 2, "ر": 3, "خ": 4, "س": 6 };                    // the portal's day letters, Sunday = 0

function secTime(text) {
  /* "[ 09:30_11:00 ] ح (و) ث (ن)" -> "Sun, Tue (online) 9:30–11:00": when a section meets, in words. */
  const out = [];
  for (const m of String(text || "").matchAll(/\[\s*(\d{1,2}):(\d{2})\s*_\s*(\d{1,2}):(\d{2})\s*\]([^\[]*)/g)) {
    const days = [...m[5].matchAll(/([سحنثرخ])\s*\(\s*([ونم])\s*\)/g)]
      .map((d) => dayShort(SEC_DAY[d[1]]) + (d[2] === "ن" ? ` (${t("onlineTag")})` : ""));
    out.push(`${days.join(", ")} ${Number(m[1])}:${m[2]}–${Number(m[3])}:${m[4]}`);
  }
  return out.join(" · ");
}

function regSectionRow(c, sec, held) {
  const mine = held.some((x) => x.code === c.code && x.section === sec.number && (!x.activity || x.activity === sec.activity));
  const where = [secTime(sec.time), sec.room].filter(Boolean).join(" · ");
  const tag = mine ? t("regYours") : sec.open ? (sec.seats === null || sec.seats === undefined ? t("regOpenWord") : t("regSeats", { n: sec.seats }))
    : sec.seats === 0 ? t("regFull") : t("regClosedSec");
  const busy = !!reg.busy || reg.looking;
  return h("div", { class: "reg-sec" + (mine ? " mine" : "") },
    h("div", { class: "reg-sec-main" },
      h("strong", { dir: "auto", text: [t("regSection", { s: sec.number }), sec.teacher].filter(Boolean).join(" · ") }),
      h("span", { class: "muted small", dir: "auto", text: where })),
    h("div", { class: "reg-sec-side" },
      h("span", { class: "reg-seat" + (mine ? " yours" : sec.open ? " open" : " shut"), text: tag }),
      mine ? null : h("button", { type: "button", class: "mini-btn", disabled: busy || null,
        onClick: async () => {
          const a = await regAct({ action: "choose", code: c.code, section: sec.number, activity: sec.activity }, "choose");
          regTake(a); reg.sure = -1; render();
          if (a) setTimeout(() => { const el = document.querySelector(".reg-option.custom"); if (el) el.scrollIntoView({ behavior: "smooth", block: "center" }); }, 60);
        }, text: sec.open ? t("regChoose") : t("regWatchIt") })));
}

const NO_TIMETABLE = /مشروع التخرج|تدريب ميداني|منهجية بناء مشروع|العلوم العسكرية|graduation project|field training|military science/i;

function regBrowse(d, look) {
  /* Every course the portal lists and, for those read, each section: who teaches it, when, where and how many seats are
     left. Choosing a section makes it an option above; nothing is changed on the portal until you register it. */
  const catalog = look.catalog || [], held = look.held || [];
  const byCode = new Map(catalog.map((c) => [c.code, c]));
  const listed = (look.courses && look.courses.length) ? look.courses : catalog;
  const rows = listed.filter((c) => !c.done && !c.taken || held.some((x) => x.code === c.code)).map((c) => ({ ...c, ...(byCode.get(c.code) || {}), sections: (byCode.get(c.code) || {}).sections || [] }));
  if (!rows.length) return null;
  const mine = (c) => held.some((x) => x.code === c.code);
  /* Courses the portal allows but that have no sections to choose from (graduation project, field training, project
     method, military science): nothing to register, so they are not offered as available. */
  rows.forEach((c) => { if (look.deep && c.allowed !== false && !mine(c) && !c.sections.length && NO_TIMETABLE.test(c.name || "")) { c.allowed = false; c.reason = t("regNoTimetable"); } });
  const rank = (c) => (mine(c) ? 0 : c.allowed === false ? 3 : c.sections.length ? 1 : 2);
  rows.sort((a, b) => rank(a) - rank(b));
  const allowed = rows.filter((c) => c.allowed !== false || mine(c)), blocked = rows.filter((c) => c.allowed === false && !mine(c));
  const course = (c) => {
    const open = reg.openCourse.has(c.code), count = c.sections.filter((x) => x.open).length;
    const note = mine(c) ? t("regYours") : c.allowed === false ? "" : !c.sections.length ? t("regNoSections") : t("regOpenCount", { n: count });
    return h("div", { class: "rb-course" + (open ? " open" : "") },
      h("button", { type: "button", class: "rb-course-head", "aria-expanded": String(open), disabled: (!c.sections.length && c.allowed !== false) || null,
        onClick: () => { if (open) reg.openCourse.delete(c.code); else reg.openCourse.add(c.code); render(); } },
        h("span", { class: "rb-course-name" }, h("strong", { dir: "auto", text: c.name }), h("span", { class: "muted small", text: hours(c.hours) })),
        h("span", { class: "reg-seat" + (mine(c) ? " yours" : count ? " open" : " shut"), text: note })),
      open ? h("div", { class: "reg-secs" }, c.sections.length ? c.sections.map((x) => regSectionRow(c, x, held))
        : [h("p", { class: "muted small", dir: "auto", text: c.reason || t("regNoSections") })]) : null);
  };
  return h("section", { class: "stack reg-browse" },
    h("div", { class: "reg-head" }, h("h2", { class: "group-title", text: t("regBrowse") }), infoButton("regBrowse")),
    card({ class: "card list" }, allowed.map(course)),
    blocked.length ? h("button", { type: "button", class: "text-btn reg-blocked-toggle", "aria-expanded": String(reg.showBlocked),
      onClick: () => { reg.showBlocked = !reg.showBlocked; render(); }, text: t("regCantTake", { n: blocked.length }) }) : null,
    blocked.length && reg.showBlocked ? card({ class: "card list" }, blocked.map(course)) : null);
}

function regOptionCard(o, i) {
  const sure = reg.sure === i;
  const changes = o.drops.length || o.adds.length;
  return card({ class: "card padded reg-option" + (o.custom ? " custom" : "") },
    h("div", { class: "reg-head" }, h("strong", { dir: "auto", text: o.custom ? t("regYourChoice", { x: o.label }) : t("regOption", { n: i + 1 }) }), infoButton("regChanges")),
    o.waits ? h("p", { class: "reg-waits", text: t("regWaitsNote") }) : null,
    h("span", { class: "muted small", dir: "auto", text: o.summary }), regGrid(o.grid),
    h("ul", { class: "reg-rules" }, changes
      ? [...o.drops.map((x) => h("li", { dir: "auto", text: t("regDrop", { x }) })), ...o.adds.map((x) => h("li", { dir: "auto", text: t("regAdd", { x }) }))]
      : [h("li", { text: t("regNoChange") })]),
    o.gives_up.length ? h("p", { class: "muted small", dir: "auto", text: t("regGives", { x: o.gives_up.join("; ") }) }) : null,
    changes ? h("button", { type: "button", class: "btn danger-btn" + (sure ? " sure" : ""), disabled: !!reg.busy || null,
      onClick: async () => {
        if (!sure) { reg.sure = i; render(); return; }
        reg.sure = -1;
        const a = await regAct({ action: "use", option: i }, "use"); regTake(a); if (a) notify(t("regOn")); render();
      }, text: sure ? t("regSure") : o.waits ? t("regWatchSwap") : t("regUse") }) : null);
}

function regCheckRow(d, g) {
  /* The one place that looks at the portal: reading only, and when it last did. */
  const look = d.look;
  return h("div", { class: "reg-check" },
    h("button", { type: "button", class: "btn " + (look ? "soft" : "primary"), disabled: d.busy || d.looking || !!reg.busy || !d.login || null,
      onClick: async () => { reg.sure = -1; regTake(await regAct({ action: "look", goal: g, deep: true }, "look")); render(); },
      text: d.looking ? t("regChecking") : t("regCheck") }),
    !d.login ? h("p", { class: "foot", text: t("regLogin") })
      : look && look.at && !d.looking ? h("span", { class: "muted small", text: t("regCheckedAt", { x: fmtSpan(look.at - Date.now() / 1000) }) }) : null);
}

function regShut(d) {
  const look = d.look;
  return !!look && !d.looking && (look.state === "closed" || look.state === "unavailable" || look.state === "error");
}

function regCoursesTab(d) {
  const g = regDraft(d), look = d.look, kids = [regCheckRow(d, g)];
  reg.looking = !!d.looking;
  if (look && !d.looking && !regShut(d)) {
    kids.push(regBrowse(d, look));
  } else if (regShut(d)) {
    kids.push(card({ class: "card padded" }, h("strong", { text: look.state === "error" ? t("regNoAnswer") : t("regClosed") }),
      look.state === "error" && look.text ? h("p", { class: "muted", text: look.text }) : null));
  }
  if (!look || regShut(d)) {                              // nothing read yet, or registration is shut: what your study plan lets you take
    kids.push(h("section", { class: "stack" }, h("h2", { class: "group-title", text: t("regYouMayTake") }),
      card({ class: "card list" }, (d.courses || []).length ? d.courses.map((c) => row({}, rowText(inLang(c.name, c.name_ar || c.name), t("regHoursUnit", { n: c.hours }))))
        : h("p", { class: "empty", text: t("regNoCourses") }))));
  }
  return h("div", { class: "reg-body" }, kids);
}

function regScheduleTab(d) {
  const g = regDraft(d), look = d.look, kids = [regCheckRow(d, g)];
  if (look && !d.looking && !regShut(d)) {
    (look.options || []).forEach((o, i) => kids.push(regOptionCard(o, i)));
    if (!(look.options || []).length) kids.push(card({ class: "card padded" }, h("strong", { text: t("regNothing") }),
      (look.help || []).length ? h("p", { class: "muted", text: t("regTry") }) : null,
      (look.help || []).map((x) => h("div", { class: "reg-option" }, h("span", { dir: "auto", text: x.text }), regGrid(x.grid))),
      (look.missing || []).map((m) => h("p", { class: "muted small", dir: "auto", text: `${m.want}: ${m.reason}` }))));
  }
  if (regShut(d)) {
    kids.push(card({ class: "card padded" }, h("strong", { text: look.state === "error" ? t("regNoAnswer") : t("regClosed") }),
        look.state === "error" && look.text ? h("p", { class: "muted", text: look.text }) : null),
      card({ class: "card padded" }, regLine(t("regWatch"), "regWatch"),
        segmented(t("regWatch"), [[8, t("regH8")], [24, t("regD1")], [72, t("regD3")], [168, t("regD7")]], reg.watch, (v) => { reg.watch = v; render(); })),
      h("button", { type: "button", class: "btn primary", disabled: !!reg.busy || !d.login || !(g.pick_for_me || g.wants.length) || null,
        onClick: async () => {
          const end = new Date(Date.now() + reg.watch * 3600 * 1000), pad = (n) => String(n).padStart(2, "0");
          g.until = `${end.getFullYear()}-${pad(end.getMonth() + 1)}-${pad(end.getDate())}T${pad(end.getHours())}:${pad(end.getMinutes())}:00`;
          const a = await regAct({ action: "start", goal: g }, "start"); regTake(a); if (a) { reg.draft = null; notify(t("regOn")); } render();
        }, text: reg.busy === "start" ? "…" : t("regStart") }));
  }
  if (!look) kids.push(emptyCard(t("regNoLookYet")));
  return h("div", { class: "reg-body" }, kids);
}

function regStatusCard(d) {
  const label = { waiting: t("regWaiting"), working: t("regWorking"), asks: t("regAsks"), done: t("regDone"), off: t("regOff") }[d.status];
  return card({ class: "card status-card reg-status" }, h("span", { class: "status-dot" + (d.armed ? " pulse" : ""), "aria-hidden": "true" }),
    h("div", { class: "grow" }, h("strong", { dir: "auto", text: label })),
    h("button", { type: "button", class: "info-btn", "aria-label": t("regInfo"),
      onClick: (e) => { e.stopPropagation(); openSheet({ kind: "info", title: label, text: t("regSt_" + d.status) }); }, text: "i" }));
}

function regAskCard(d) {
  const w = (d.run && d.run.waiting) || null;
  if (d.status !== "asks" || !w) return null;
  return card({ class: "card padded reg-option" }, h("strong", { text: t("regAsks") }),
    h("span", { class: "muted small", dir: "auto", text: w.summary }), regGrid(w.grid),
    h("p", { class: "muted small", dir: "auto", text: t("regGives", { x: w.why }) }),
    h("div", { class: "reg-nav" },
      h("button", { type: "button", class: "btn primary", disabled: !!reg.busy || null, text: t("regYes"),
        onClick: async () => { regTake(await regAct({ action: "approve" }, "approve")); render(); } }),
      h("button", { type: "button", class: "btn", disabled: !!reg.busy || null, text: t("regNo"),
        onClick: async () => { regTake(await regAct({ action: "stop" }, "stop")); render(); } })));
}

function viewRegister(d) {
  regWatch();
  const head = pageHead(t("register"), t("registerSub"));
  if (!d.goal && !reg.began) {
    return h("div", { class: "page narrow" }, head, h("div", { class: "reg-body" },
      card({ class: "card padded" }, h("div", { class: "reg-head" }, h("strong", { text: t("regIntro") }), infoButton("regIntro"))),
      h("button", { type: "button", class: "btn primary reg-begin", text: t("regBegin"), onClick: () => { reg.began = true; reg.tab = "choices"; render(); } })));
  }
  const tab = reg.tab || (d.goal ? "courses" : "choices");
  const content = tab === "choices" ? regChoicesPage(d) : tab === "schedule" ? regScheduleTab(d) : regCoursesTab(d);
  return h("div", { class: "page narrow" }, head, h("div", { class: "reg-body" },
    regStatusCard(d), regAskCard(d),
    h("div", { class: "reg-tabs" }, segmented(t("register"), [["courses", t("regTabCourses")], ["schedule", t("regTabSchedule")], ["choices", t("regTabChoices")]], tab,
      (v) => { reg.tab = v; reg.sure = -1; render(); })),
    content));
}

function viewError() {
  return h("section", { class: "pair" },
    h("h1", { text: "UniNotifier" }),
    h("p", { class: "muted", text: t("offline") }),
    h("button", { type: "button", class: "btn primary", onClick: refresh, text: t("retry") }));
}

function viewLoading() {
  return h("div", { class: "loading", "aria-live": "polite" }, h("span", { class: "spinner" }));
}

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
  for (const kid of [...nav.children]) if (kid !== glass) kid.remove();
  if (!glass.parentNode) nav.prepend(glass);
  requestAnimationFrame(() => placeLens(true));
  nav.append(
    h("div", { class: "brand" }, h("img", { src: "/icon.svg", alt: "", width: 30, height: 30 }), "UniNotifier"),
    ...phone, ...desk,
    h("div", { class: "grow" }),
    h("a", { href: "#settings", class: "desk-only", "aria-current": app.tab === "settings" ? "page" : null }, icon("settings"), h("span", { text: t("settings") })),
    h("div", { class: "desk-only status" }, h("span", { class: "muted small", text: s && s.checking ? t("checking") : t("allRunning") })));
}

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
    if (name && name !== location.hash) location.hash = name;
    else window.scrollTo({ top: 0, behavior: lessMotion() ? "auto" : "smooth" });   // the tab you are on: back to its top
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

function render() {
  if (!booted) return;                               // the start draws once what this device keeps is read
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
  main.replaceChildren(...(app.error && app.data && app.paired !== false ? [h("div", { class: "stale-bar", role: "status" }, h("span", { class: "spinner small" }), t("staleBar"))] : []), view);
  if (shown && !opening.screen) opening.screen = performance.now();     // the first real screen of this opening
  flowColumns();
  showToast();
  guestWatch();
}

function moveTo(show) {
  /* Going to another screen: the old one fades into the new and the bar's pill slides to its place, where the browser
     can (View Transitions); otherwise, and with motion reduced, it simply changes. */
  const reduce = prefs.motion === "reduce" || matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!document.startViewTransition || reduce || document.hidden) { show(); return; }
  try { document.startViewTransition(() => { skipStagger = true; try { show(); } finally { skipStagger = false; } }); } catch (e) { show(); }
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

function route() {
  const { name, arg } = parseHash();
  const before = app.tab;
  app.tab = name;
  app.arg = arg;
  if (name === "updates" && before !== "updates") { app.updatesSince = app.seenAt; markRead(); }
  if (name !== before || arg !== app.lastArg) app.need = null;            // the calculator starts afresh each visit
  if (before === "guest" && name !== "guest") guestLeave();               // a typed password never waits on another screen
  app.lastArg = arg;
  if (app.sheet) closeSheet();
  if (app.wantCode && app.paired) refresh();          // the code notification tapped in an open app: look now
  document.documentElement.style.setProperty("--vt-x", slideFor(before, name) * 28 + "px");
  moveTo(render);                                     // what it has, at once; then fresh data behind it
  Promise.all(needsOf(name).map(loadTab)).then(() => { if (typing()) app.stale = true; else render(); });
  document.getElementById("main").focus({ preventScroll: true });
  window.scrollTo(0, 0);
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
Promise.all([store.get("prefs", STORE_WAIT), store.get("seenUpdates", STORE_WAIT), store.get(SAVED_KEY, STORE_WAIT)])
  .then(([savedPrefs, seen, saved]) => {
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
    if (app.tab === "updates") { app.updatesSince = app.seenAt; markRead(); }
    loadSaved(saved);                                 // the last screens seen: on the screen at once ...
    if (app.data && app.paired) saveScreens();        // fresh data came first: kept now, merged with the rest
    booted = true;
    render();                                         // ... and the fresh data replaces them as it arrives
    if (opening.fresh) reportOpening(opening.fresh);  // the fresh data came first: told now
  });
