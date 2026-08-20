"""Drives the real page in headless Chromium.

Covers the goal-per-tracker wiring and the backup/restore round-trip, including
restore of older payloads that predate the goals/theme fields.
Exit code is non-zero on failure; any console or page error also fails the run.
"""
import json, os, pathlib, sys
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = (ROOT / "index.html").as_uri()
DEMO = (ROOT / "hoops-demo.html").as_uri()
CHROME = os.environ.get("HOOPS_CHROME") or next(
    (str(x) for x in sorted(pathlib.Path("/opt/pw-browsers").glob("chromium-*/chrome-linux/chrome"))), None)

fails, errs = [], []

def check(name, cond):
    print(("  PASS  " if cond else "  FAIL  ") + name)
    if not cond:
        fails.append(name)

def sessions(n, base):
    return [{"id": 1786886886000 + i, "date": f"2026-08-{10+i:02d}", "rounds": [base, base + 1, base],
             "loggedAt": f"2026-08-{10+i:02d}T13:28:06.681Z"} for i in range(n)]

SEED = {
    "ft_tracker_sessions_v1": sessions(3, 5),
    "tp_tracker_sessions_v1": sessions(2, 3),
    "lay_tracker_sessions_v1": sessions(2, 8),
    "mid_tracker_sessions_v1": sessions(2, 6),
}
# suffix -> (input id, storage key)
TRACKERS = [("", "goalInput", "hoops_goal_foul"), ("3", "goalInput3", "hoops_goal_3"),
            ("L", "goalInputL", "hoops_goal_L"), ("M", "goalInputM", "hoops_goal_M")]

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
    pg = b.new_page(viewport={"width": 420, "height": 900})
    pg.on("pageerror", lambda e: errs.append(f"PAGEERROR: {e}"))
    pg.on("console", lambda m: errs.append(f"CONSOLE: {m.text}") if m.type == "error" else None)
    pg.on("dialog", lambda d: d.accept())

    pg.goto(APP)
    for k, v in SEED.items():
        pg.evaluate("([k,v]) => localStorage.setItem(k, JSON.stringify(v))", [k, v])
    pg.reload(); pg.wait_for_timeout(700)

    print("\n[1] each tracker owns its own goal key")
    check("GOAL_KEY resolves (was a swallowed ReferenceError)",
          pg.evaluate("() => { try { localStorage.getItem('hoops_goal_foul'); return true; } catch(e){ return false; } }"))
    for sfx, input_id, key in TRACKERS:
        pg.evaluate(f"() => {{ const el = document.getElementById('{input_id}'); el.value = '7{len(sfx)}'; el.dispatchEvent(new Event('change')); }}")
    pg.wait_for_timeout(400)
    stored = pg.evaluate("() => Object.fromEntries(Object.keys(localStorage).filter(k=>k.startsWith('hoops_goal')).map(k=>[k,localStorage.getItem(k)]))")
    check("all four goal keys written (not aliased to foul)", len(stored) == 4)
    check("four distinct storage keys", set(stored.keys()) == {k for _, _, k in TRACKERS})

    print("\n[2] backup payload carries sessions, goals and theme")
    pg.evaluate("() => localStorage.setItem('hoops_theme_mode','dark')")
    pg.reload(); pg.wait_for_timeout(700)
    pg.click("#settingsBtn"); pg.wait_for_timeout(300)
    pg.click("#copyBackupBtn"); pg.wait_for_timeout(400)
    raw = pg.input_value("#backupText")
    payload = json.loads(raw)
    check("payload has all four session arrays", all(k in payload for k in ["foul", "three", "layup", "mid"]))
    check("payload carries goals", isinstance(payload.get("goals"), dict) and len(payload["goals"]) == 4)
    check("payload carries theme", payload.get("theme") == "dark")

    print("\n[3] wipe, then restore from that text")
    pg.evaluate("() => localStorage.clear()")
    pg.reload(); pg.wait_for_timeout(700)
    pg.click("#settingsBtn"); pg.wait_for_timeout(300)
    pg.fill("#backupText", raw)
    pg.click("#restoreBackupBtn"); pg.wait_for_timeout(700)
    check("sessions restored", pg.evaluate("() => JSON.parse(localStorage.getItem('ft_tracker_sessions_v1')||'[]').length") == 3)
    check("goals restored", pg.evaluate("() => Object.keys(localStorage).filter(k=>k.startsWith('hoops_goal')).length") == 4)
    check("theme restored in storage", pg.evaluate("() => localStorage.getItem('hoops_theme_mode')") == "dark")
    check("theme applied live, no reload", pg.evaluate("() => document.documentElement.classList.contains('dark')"))
    check("goal input refreshed live", pg.input_value("#goalInput") == str(payload["goals"]["foul"]))

    print("\n[4] a backup saved before this change still restores")
    old_backup = json.dumps({k: payload[k] for k in ["foul", "three", "layup", "mid"]})
    pg.evaluate("() => localStorage.clear()")
    pg.reload(); pg.wait_for_timeout(700)
    pg.click("#settingsBtn"); pg.wait_for_timeout(300)
    pg.fill("#backupText", old_backup)
    pg.click("#restoreBackupBtn"); pg.wait_for_timeout(700)
    check("old payload restores sessions", pg.evaluate("() => JSON.parse(localStorage.getItem('ft_tracker_sessions_v1')||'[]').length") == 3)
    check("old payload leaves goals unset, no crash", pg.evaluate("() => Object.keys(localStorage).filter(k=>k.startsWith('hoops_goal')).length") == 0)

    print("\n[5] a Notes backup with surrounding prose still restores")
    wrapped = f"HOOPS backup - Aug 20, 2026\n\nPaste this whole block into Restore.\n\n{raw}"
    pg.fill("#backupText", wrapped)
    pg.click("#restoreBackupBtn"); pg.wait_for_timeout(700)
    check("prose-wrapped payload restores", pg.evaluate("() => Object.keys(localStorage).filter(k=>k.startsWith('hoops_goal')).length") == 4)

    print("\n[6] junk is still rejected")
    pg.fill("#backupText", '{"nonsense":1}')
    pg.click("#restoreBackupBtn"); pg.wait_for_timeout(400)
    check("junk rejected, sessions untouched", pg.evaluate("() => JSON.parse(localStorage.getItem('ft_tracker_sessions_v1')||'[]').length") == 3)

    print("\n[7] demo build boots and seeds")
    pg.goto(DEMO); pg.wait_for_timeout(900)
    check("demo seeds foul sessions", pg.evaluate("() => JSON.parse(localStorage.getItem('ft_tracker_sessions_v1')||'[]').length") > 0)
    check("demo draws charts", pg.evaluate("() => document.querySelectorAll('canvas').length") > 0)

    b.close()

print("\nconsole/page errors:", errs if errs else "none")
print("RESULT:", "ALL PASS" if not fails and not errs else f"FAILURES: {fails} {errs}")
sys.exit(1 if (fails or errs) else 0)
