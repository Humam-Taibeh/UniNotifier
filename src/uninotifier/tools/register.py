"""
The registration helper from the command line.

  python -m uninotifier.tools.register example   print a goal file to start from (data/register_goal.json)
  python -m uninotifier.tools.register plan      look at the registration page (changes NOTHING) and show the best
                                                 schedules for your goal, what is missing and why
  python -m uninotifier.tools.register arm       let the bot register the goal when registration opens
                                                 (also needs AUTO_REGISTER=true in .env)
  python -m uninotifier.tools.register disarm    switch it off again
  python -m uninotifier.tools.register stop      end a run that is going on (the bot disarms it)

Nothing here ever confirms a schedule: only the bot, armed, does that (bot/autoregister_flow.py).
"""

import json
import sys

from uninotifier import autoregister, fileio
from uninotifier import regplanner as rp

EXAMPLE = {
    "armed": False,
    "until": "2027-02-01T12:00:00",
    "mode": "fill",
    "hours": [15, 18],
    "wants": [{"code": "0112212", "name": "Data Structures", "must": True},
              {"code": "0142210", "name": "Computing Systems"},
              {"code": "0112313", "name": "Algorithms"}],
    "exclude": [],
    "prefs": {"earliest": "09:30", "latest": "15:30", "max_days": 4, "avoid_days": ["Sat"], "prefer_days": ["Mon", "Wed"],
              "compact": True},
    "substitutes": True,
}


def _show(snapshot) -> None:
    plan = snapshot.plan
    if not plan.schedules:
        print("No schedule is possible from what is open right now.")
    for number, schedule in enumerate(plan.schedules, 1):
        print(f"\nOption {number}: {rp.describe(schedule)}")
        print("\n".join(rp.grid(schedule)))
    if plan.ideal is not None and plan.best is not None and plan.ideal.signature() != plan.best.signature():
        print(f"\nIf every section were open the best would be: {rp.describe(plan.ideal)}")
        print("\n".join(rp.grid(plan.ideal)))
    for missing in plan.missing:
        print(f"- {missing.want}: {missing.reason}")
    for note in snapshot.notes:
        print(note)


def main(argv: list) -> int:
    command = argv[0] if argv else ""
    if command == "example":
        print(json.dumps(EXAMPLE, ensure_ascii=False, indent=2))
        return 0
    if command in ("arm", "disarm"):
        try:
            goal, raw = autoregister.load_goal()
        except autoregister.GoalError as e:
            print(e)
            return 1
        raw["armed"] = command == "arm"
        raw.pop("release", None)            # a yes to drop a course for good is that run's alone
        fileio.write_json_atomic(autoregister.GOAL_FILE, raw)
        print(("Armed." + ("" if autoregister.enabled() else " AUTO_REGISTER=true is not in .env yet, so nothing will happen."))
              if command == "arm" else "Disarmed.")
        return 0
    if command == "stop":
        autoregister.STOP_FILE.write_text("stop", encoding="utf-8")
        print("Stop asked: the run ends within a minute; delete data/register_stop before the next one.")
        return 0
    if command == "plan":
        from uninotifier import regdriver
        try:
            goal, raw = autoregister.load_goal()
        except autoregister.GoalError as e:
            print(e)
            return 1
        with regdriver.Session(armed=False) as driver:
            outcome = autoregister.cycle(driver, goal, None)
        if outcome.snapshot is None:
            print(f"Registration page: {outcome.text}")
            return 0
        _show(outcome.snapshot)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
