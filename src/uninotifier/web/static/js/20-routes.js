// Icons, addresses and which tab each belongs to.
"use strict";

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
  undo: ["M9 14L4 9l5-5", "M4 9h10.5a5.5 5.5 0 0 1 0 11H11"],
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
  link: ["M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7", "M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"],
  quiz: ["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3", "M12 17h.01"],
  folder: ["M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"],
  video: ["M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z", "M10 9l5 3-5 3z"],
  wallet: ["M19 7V5a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H5a2 2 0 0 1-2-2V6", "M17 14h.01"],
  warning: ["M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z", "M12 9v4", "M12 17h.01"],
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
const DESK_GROUPS = [["navStudy", ["today", "week", "courses", "updates"]], ["meAcademic", ["grades", "attendance", "plan", "record"]],
                     ["meTools", ["reminders", "register", "guest"]]];          // a computer's sidebar
const DESK = DESK_GROUPS.flatMap(([, names]) => names);
const EXTRA = { inbox: "/api/inbox", degree: "/api/degree", settings: "/api/settings", tasks: "/api/tasks", week: "/api/week",
                courses: "/api/courses", grades: "/api/grades", plan: "/api/plan", record: "/api/record", guest: "/api/guest", register: "/api/register" };
const REFRESH_MS = 60 * 1000;
