"""
The app's answers in Arabic. The server writes why something was not done in English; the app says which language
it is showing (the X-Language header), and an Arabic one gets the same answer here. A message with no entry is
sent as it is. `{}` stands for what changes (a number, a course, a reason): it goes to its place, in Arabic when
it has an entry of its own. A test keeps every message the app can be answered with listed.
"""

import re

MESSAGES = {
    # the server
    "unavailable": "الخدمة مش متاحة هلأ. جرب مرة تانية.",
    "too large": "الطلب أكبر من اللازم.",
    "Unknown action.": "هاد الإجراء مش معروف.",
    "The absences themselves were saved.": "الغيابات نفسها انحفظت.",
    "The mark itself was saved.": "العلامة نفسها انحفظت.",
    "The choice itself was saved.": "اختيارك نفسه انحفظ.",
    "This file is no longer on the PC.": "هاد الملف ما عاد موجود على الكمبيوتر.",
    "This pairing link is not valid any more. Make a new one on your PC.": "رابط الربط هاد ما عاد شغال. اعمل واحد جديد من الكمبيوتر.",
    "The portal is not waiting for a code now.": "البوابة مش مستنية رمز هلأ.",
    "Type the code the portal sent you.": "اكتب الرمز اللي بعتتلك إياه البوابة.",
    "No Microsoft sign-in is waiting now.": "ما في تسجيل دخول مايكروسوفت مستني هلأ.",
    "This sign-in is not waiting for a code.": "تسجيل الدخول هاد مش مستني رمز.",
    "Type the code Microsoft sent you.": "اكتب الرمز اللي بعتتلك إياه مايكروسوفت.",
    "This file is too big for the app. Open it on Moodle.": "الملف كبير كتير على التطبيق. افتحه من المودل.",
    "Not saved.": "ما انحفظ.",
    "This sign-in no longer takes a text message.": "تسجيل الدخول هاد ما عاد يقبل رسالة نصية.",
    # settings, reminders, absences, marks
    "That setting is not known.": "هاد الإعداد مش معروف.",
    "The settings file could not be saved — nothing was changed.": "ما انحفظ ملف الإعدادات، وما تغير إشي.",
    "Auto Check-In needs the portal login (PORTAL_USERNAME, PORTAL_PASSWORD) to know your online days.":
        "تسجيل الحضور التلقائي بده دخول البوابة (PORTAL_USERNAME و PORTAL_PASSWORD) عشان يعرف أيامك الأونلاين.",
    # transcript and balance
    "Reading your record needs the portal login (PORTAL_USERNAME, PORTAL_PASSWORD in .env).":
        "قراءة سجلك بدها دخول البوابة (PORTAL_USERNAME و PORTAL_PASSWORD بملف .env).",
    "the portal's pages were not found": "ما لقينا صفحات البوابة",
    "the portal could not be read": "ما قدرنا نقرأ البوابة",
    "Type the midterm mark and what it is out of.": "اكتب علامة الميد ومن كم هي.",
    "A midterm is out of 1 to 100, e.g. 24 out of 30.": "الميد بيكون من 1 لـ 100، مثلاً 24 من 30.",
    "Your midterm mark cannot be more than what it is out of.": "علامة الميد ما بتصير أكبر من اللي هي منه.",
    "Finals Watch needs the portal login (PORTAL_USERNAME, PORTAL_PASSWORD in .env) to read your grades.":
        "مراقبة الفاينل بدها دخول البوابة (PORTAL_USERNAME و PORTAL_PASSWORD بملف .env) عشان تقرأ علاماتك.",
    "Finals Watch needs the portal login (PORTAL_USERNAME, PORTAL_PASSWORD in .env).":
        "مراقبة الفاينل بدها دخول البوابة (PORTAL_USERNAME و PORTAL_PASSWORD بملف .env).",
    "That reminder is not known.": "هاد التذكير مش معروف.",
    "That reminder is not there any more.": "هاد التذكير ما عاد موجود.",
    "Write what to remind you of.": "اكتب بشو أذكرك.",
    "Keep it under {} characters.": "خليه أقل من {} حرف.",
    "Pick a time in the future.": "اختار وقت لقدام.",
    "Pick a time within the next {} days.": "اختار وقت خلال {} يوم الجايين.",
    "That course is not one whose absences are counted.": "هاي المادة ما بنعد غياباتها.",
    "Choose between 1 and 12 absences.": "اختار من 1 لـ 12 غياب.",
    "Add or remove one absence at a time.": "زيد أو شيل غياب واحد بالمرة.",
    "Pick a day of the last two weeks.": "اختار يوم من آخر أسبوعين.",
    "That day had no lectures that count.": "هاد اليوم ما كان فيه محاضرات بتنحسب.",
    "That day's lectures have not started yet.": "محاضرات هاد اليوم لسا ما بلشت.",
    "Pick the lectures of that day you missed.": "اختار محاضرات هاد اليوم اللي غبت عنها.",
    "That course is not one of this term's.": "هاي المادة مش من مواد هاد الفصل.",
    "That quiz is not waiting for an answer.": "هاد الكويز مش مستني جواب.",
    "Type your marks and what they are out of.": "اكتب علاماتك ومن كم هي.",
    "The marks before the final are out of less than 100 (the final is the rest).":
        "العلامات قبل الفاينل بتكون من أقل من 100 (الباقي للفاينل).",
    "Your marks cannot be more than what they are out of.": "علاماتك ما بتصير أكبر من اللي هي منه.",
    "Those marks are not known.": "هاي العلامات مش معروفة.",
    "Up to {} quizzes.": "لحد {} كويزات.",
    "Answer same or separate.": "جاوب: نفس الشي أو منفصلين.",
    "Quiz {}: type its mark and what it is out of.": "كويز {}: اكتب علامته ومن كم هي.",
    "Quiz {}: the mark cannot be more than what it is out of.": "كويز {}: العلامة ما بتصير أكبر من اللي هي منه.",
    "Pick a target between 1 and 100.": "اختار هدف من 1 لـ 100.",
    "Pick this term or the cumulative GPA.": "اختار معدل الفصل أو التراكمي.",
    "A portal request is already running — try again in a minute.": "في طلب من البوابة شغال هلأ. جرب كمان دقيقة.",
    "This item has no Mark as done.": "هاد العنصر ما إله زر «تم».",
    "Moodle did not accept the change. Try again later.": "المودل ما قبل التغيير. جرب بعدين.",
    "Moodle's session has expired. It renews on the next check; try again after it.":
        "جلسة المودل خلصت. بتتجدد مع الفحص الجاي، جرب بعده.",
    "Moodle cannot be reached right now. Try again later.": "المودل مش واصل هلأ. جرب بعدين.",
    "Unknown update action.": "إجراء تحديث مش معروف.",
    "Look for the new version again first.": "دور على النسخة الجديدة مرة تانية بالأول.",
    "An update is already running.": "في تحديث شغال هلأ.",
    # this device and notifications
    "Type a name for the device.": "اكتب اسم للجهاز.",
    "The list of devices could not be read — nothing was changed.": "ما قدرنا نقرأ قائمة الأجهزة، وما تغير إشي.",
    "That device is not signed in any more.": "هاد الجهاز ما عاد مسجل دخول.",
    "This is the device you are using: sign out of it below.": "هاد الجهاز اللي بإيدك: سجل خروجه من تحت.",
    "That push address is not one of the known push services.": "عنوان الإشعارات هاد مش من خدمات الإشعارات المعروفة.",
    "The push keys are not valid.": "مفاتيح الإشعارات مش صحيحة.",
    "The list of phones could not be read — nothing was changed.": "ما قدرنا نقرأ قائمة التلفونات، وما تغير إشي.",
    "Phone notifications reach your phone again.": "الإشعارات رجعت توصل على تلفونك.",
    "Notifications are on for this device.": "الإشعارات شغالة على هاد الجهاز.",
    # a friend's look-up
    "That is not a step of the guest look-up.": "هاي مش خطوة من خطوات فحص الضيف.",
    "Type their student ID (the portal username).": "اكتب رقمه الجامعي (اسم المستخدم للبوابة).",
    "Type their portal password.": "اكتب كلمة سر البوابة تبعته.",
    "A guest look-up is already running.": "في فحص ضيف شغال هلأ.",
    "Type the code the portal sent them.": "اكتب الرمز اللي بعتته البوابة إله.",
    "The sign-in is not waiting for a code.": "تسجيل الدخول مش مستني رمز.",
    "Pick a target between {} and {}.": "اختار هدف من {} لـ {}.",
    "This guest session has ended.": "جلسة الضيف خلصت.",
    # register for me
    "A term takes up to {} hours.": "الفصل بياخد لحد {} ساعة.",
    "The portal allows you up to {} hours this term.": "البوابة بتسمحلك لحد {} ساعة هاد الفصل.",
    "Choose your courses first.": "اختار موادك بالأول.",
    "Choose your courses first ({}).": "اختار موادك بالأول ({}).",
    "I cannot see which courses you may take. Open the Degree plan page first.":
        "مش شايف شو المواد المسموحة إلك. افتح صفحة الخطة بالأول.",
    "Choose at least one course.": "اختار مادة وحدة على الأقل.",
    "Choose at most {} courses.": "اختار {} مواد بالكتير.",
    "A course is missing its name.": "في مادة ناقصها الاسم.",
    "{} is not a course you can take now.": "{} مش مادة بتقدر تاخدها هلأ.",
    "That does not work: a list was expected.": "هيك ما بزبط: المطلوب قائمة.",
    "Keep at most {} free times and {} teachers.": "خلي {} أوقات فراغ و{} دكاترة بالكتير.",
    "The end time is not a date and time.": "وقت النهاية مش تاريخ ووقت.",
    "Write times like 9:30.": "اكتب الأوقات هيك: 9:30.",
    "Pick a first start earlier than the last end.": "اختار أول بداية قبل آخر نهاية.",
    "Pick a first lab start earlier than the last lab end.": "اختار أول بداية للمختبر قبل آخر نهاية إله.",
    "It is on now. Turn it off first, then change your choices.": "هو شغال هلأ. طفيه بالأول وبعدين غير اختياراتك.",
    "It is on: it looks at the portal by itself.": "هو شغال: بشوف البوابة لحاله.",
    "The portal user name and password are not set up.": "اسم مستخدم البوابة وكلمة السر مش مضبوطين.",
    "The portal is busy with something else. Try again in a minute.": "البوابة مشغولة بإشي تاني. جرب كمان دقيقة.",
    "The settings file could not be saved: nothing was changed.": "ما انحفظ ملف الإعدادات، وما تغير إشي.",
    "The last run is still stopping. Try again in half a minute.": "المرة الماضية لسا بتوقف. جرب كمان نص دقيقة.",
    "It is on already.": "هو شغال من قبل.",
    "I am reading the portal again: try in a moment.": "عم بقرأ البوابة مرة تانية: جرب كمان شوي.",
    "That is from an old read of the portal: open Register again and it is read anew.":
        "هاد من قراءة قديمة للبوابة: افتح «سجّل عني» مرة تانية وبتنقرأ من جديد.",
    "Your schedule changed since this was read: open Register again and it is read anew.":
        "جدولك تغير من وقت ما انقرأ: افتح «سجّل عني» مرة تانية وبينقرأ من جديد.",
    "That option is not known.": "هاد الخيار مش معروف.",
    "The options changed with a new look at the portal: check the one you want and say yes again.":
        "الخيارات تغيرت بعد ما انقرأت البوابة من جديد: شوف اللي بدك إياه ووافق مرة تانية.",
    "The portal asks for at least {} hours: add a course first.": "البوابة بدها على الأقل {} ساعة: ضيف مادة بالأول.",
    "That drops {} for good: say yes to that first.": "هيك بتنحذف {} نهائياً: وافق على هاد بالأول.",
    "That length of time is not known.": "هاي المدة مش معروفة.",
    "It is on: stop it first to change your choice.": "هو شغال: وقفه بالأول عشان تغير اختيارك.",
    "That would be {} hours; the portal allows up to {}.": "هيك بصيروا {} ساعة، والبوابة بتسمح لحد {}.",
    "That week breaks a rule you made a must ({}). Change it in My choices first.":
        "هاد الأسبوع بخالف شرط خليته إجباري ({}). غيره من «اختياراتي» بالأول.",
    "That section is not known.": "هاي الشعبة مش معروفة.",
    "You hold {}, but the app could not read all of it: change it on the portal.":
        "إنت مسجل {}، بس التطبيق ما قدر يقرأها كلها: غيرها من البوابة.",
    "You already have this section.": "هاي الشعبة معك من قبل.",
    "{} waits for your graduation term.": "{} بتستنى فصل تخرجك.",
    "{} waits until you have passed 90 hours, with the department head's approval.":
        "{} بتستنى لتقطع 90 ساعة، وبموافقة رئيس القسم.",
    "Section {} breaks a rule you made a must ({}). Change it in My choices first.":
        "شعبة {} بتخالف شرط خليته إجباري ({}). غيره من «اختياراتي» بالأول.",
    "It clashes with {}, which cannot be changed from here.": "بتتعارض مع {}، وهاي ما بتتغير من هون.",
    "That course is not known.": "هاي المادة مش معروفة.",
    "The app could not read all of that course: drop it on the portal.": "التطبيق ما قدر يقرأ هاي المادة كلها: احذفها من البوابة.",
    "That course is not in your week.": "هاي المادة مش بأسبوعك.",
    "No {} section of {} fits with section {} and the courses you hold.":
        "ما في شعبة {} لمادة {} بتزبط مع شعبة {} والمواد اللي معك.",
    "Every {} section of {} that fits breaks a rule you made a must ({}).":
        "كل شعب {} لمادة {} اللي بتزبط بتخالف شرط خليته إجباري ({}).",
    "That answer is not known.": "هاد الجواب مش معروف.",
    "That course does not clash with your choice.": "هاي المادة ما بتتعارض مع اختيارك.",
    "That section of {} cannot be taken now.": "هاي الشعبة من {} ما بتتاخد هلأ.",
    "There is nothing waiting for your yes.": "ما في إشي مستني موافقتك.",
    "The plan changed since you saw it: look at it again and say yes.": "الخطة تغيرت من وقت ما شفتها: شوفها مرة تانية ووافق.",
    "Not while it is on or the portal is being read. Try again in a minute.":
        "ما بصير وهو شغال أو البوابة عم تنقرأ. جرب كمان دقيقة.",
    "Open Register while registration is open first: then I can practise on what the portal showed.":
        "افتح «سجّل عني» والتسجيل مفتوح بالأول: بعدها بقدر أتدرب على اللي عرضته البوابة.",
    "That is not a course you hold.": "هاي مش مادة مسجلها.",
    "That is not a course of your plan still to take.": "هاي مش مادة من خطتك لسا ما أخدتها.",
    "That course has other hours: it cannot be the same course.": "ساعات هاي المادة غير: مستحيل تكون نفس المادة.",
    "That course of your plan is already tied to another course you hold.": "هاي المادة من خطتك مربوطة أصلاً بمادة تانية معك.",
    "The app already knows which course that is.": "التطبيق أصلاً بعرف أي مادة هاي.",
    "You hold that course already.": "هاي المادة معك من قبل.",
    "The portal did not answer ({}). Try again in a minute.": "البوابة ما ردت ({}). جرب كمان دقيقة.",
    "The portal does not let you take {}: {}": "البوابة ما بتسمحلك تاخد {}: {}",
    "it is not open to you.": "مش مفتوحة إلك.",
    "That does not work: {}": "هيك ما بزبط: {}",
    # what a message gives as its reason: a rule of yours, or what is wrong with the choices
    "lab": "مختبر",
    "lecture": "محاضرة",
    "Sun": "الأحد",
    "Mon": "الاثنين",
    "Tue": "الثلاثاء",
    "Wed": "الأربعاء",
    "Thu": "الخميس",
    "Sat": "السبت",
    "it is on {}, a day you never come": "بتيجي يوم {}، وهاد يوم ما بتيجي فيه أبداً",
    "it is on {}, a day you made a must to skip": "بتيجي يوم {}، وهاد يوم خليت تركه إجباري",
    "it starts {}, before {}, a must of yours": "بتبدأ {}، قبل {}، وهاد شرط إجباري عندك",
    "it ends {}, after {}, a must of yours": "بتخلص {}، بعد {}، وهاد شرط إجباري عندك",
    "its lab starts {}, before {}, the earliest you want a lab": "مختبرها بيبدأ {}، قبل {}، وهو أبكر وقت بدك فيه مختبر",
    "its lab ends {}, after {}, the latest you want a lab": "مختبرها بيخلص {}، بعد {}، وهو آخر وقت بدك فيه مختبر",
    "it takes {} {}-{}, a time you keep free": "بتاخد يوم {} من {} لـ {}، وهاد وقت مخليه فاضي",
    "it is taught by {}, a teacher you made a must to avoid": "بدرّسها {}، ودكتور خليت تجنبه إجباري",
    "you would come {} days, more than {}": "رح تيجي {} أيام، أكتر من {}",
    "{} has a {} wait, more than {}": "يوم {} فيه انتظار {}، أكتر من {}",
    "{} has a {} break, and you asked for no breaks": "يوم {} فيه استراحة {}، وإنت طالب بلا استراحات",
    "the longest wait": "أطول انتظار",
    "no goal: write {} in the data folder": "ما في اختيارات محفوظة: اكتب {} بمجلد data",
    "the goal cannot be used: {}": "الاختيارات المحفوظة ما بتنفع: {}",
    "the goal lists no courses": "الاختيارات ما فيها ولا مادة",
    "the portal user name and password are not set in .env": "اسم مستخدم البوابة وكلمة السر مش مضبوطين بملف .env",
    "the goal must be an object": "شكل الاختيارات غلط",
    "every wanted course needs a code or a name": "كل مادة لازم إلها رمز أو اسم",
    "hours must be [least, most] with 0 < least <= most <= 24": "الساعات لازم تكون أقل حد وأكتر حد، من 1 لـ 24",
    "prefs must be an object": "شكل التفضيلات غلط",
    "a free time needs a day, a start and an end": "وقت الفراغ بده يوم وبداية ونهاية",
    "a free time must end after it starts": "وقت الفراغ لازم يخلص بعد ما يبدأ",
    "the latest lab time must be after midnight": "آخر وقت للمختبر لازم يكون بعد نص الليل",
    "labs must end after they start: the earliest lab time must be before the latest":
        "أبكر وقت للمختبر لازم يكون قبل آخر وقت",
    "the longest wait must be a number of minutes": "أطول انتظار لازم يكون عدد دقايق",
    "the longest wait must be between 0 (no breaks) and 600 minutes": "أطول انتظار لازم يكون من 0 (بلا استراحات) لـ 600 دقيقة",
}

_PATTERNS = [(re.compile("(.+?)".join(map(re.escape, english.split("{}"))), re.S), arabic)
             for english, arabic in MESSAGES.items() if "{}" in english]


def arabic(message: str) -> str:
    """`message` in Arabic, or as it is when there is no entry for it."""
    if message in MESSAGES:
        return MESSAGES[message]
    for pattern, translated in _PATTERNS:
        found = pattern.fullmatch(message)
        if found:
            parts = translated.split("{}")
            return "".join(part + value for part, value in zip(parts, (*map(arabic, found.groups()), "")))
    return message


def answer(payload: dict) -> dict:
    """An answer to the app, what it says in Arabic: why something was not done (`error`), a `note`, and why the
    record could not be read."""
    out = {key: arabic(value) if key in ("error", "note") and isinstance(value, str) else value
           for key, value in payload.items()}
    if isinstance(out.get("reading"), dict):
        out["reading"] = answer(out["reading"])
    return out
