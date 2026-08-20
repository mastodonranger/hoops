from playwright.sync_api import sync_playwright
import json

import os, pathlib
URL = (pathlib.Path(__file__).resolve().parent.parent / "index.html").as_uri()
CHROME = os.environ.get("HOOPS_CHROME") or next(
    (str(x) for x in sorted(pathlib.Path("/opt/pw-browsers").glob("chromium-*/chrome-linux/chrome"))), None)
fails, errs = [], []

def sessions(n, base):
    return [{"date": f"2026-0{(i%9)+1}-1{i%9}", "rounds":[base+(i%3), base+1, base],
             "notes":"", "loggedAt": f"2026-0{(i%9)+1}-1{i%9}T10:00:00Z"} for i in range(n)]

SEED = {
  "ft_tracker_sessions_v1": sessions(4, 7),
  "tp_tracker_sessions_v1": sessions(3, 4),
  "lay_tracker_sessions_v1": sessions(2, 9),
  "mid_tracker_sessions_v1": sessions(2, 6),
}
GOALS = {"hoops_goal_foul":"85","hoops_goal_3":"40","hoops_goal_L":"95","hoops_goal_M":"60"}

def check(name, cond):
    print(("  PASS  " if cond else "  FAIL  ") + name)
    if not cond: fails.append(name)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
    pg = b.new_page(viewport={"width":420,"height":900})
    pg.on("pageerror", lambda e: errs.append(f"PAGEERROR: {e}"))
    pg.on("console", lambda m: errs.append(f"CONSOLE: {m.text}") if m.type=="error" else None)
    pg.on("dialog", lambda d: d.accept())
    pg.goto(URL)

    # seed sessions + goals + a non-default theme
    for k,v in SEED.items():
        pg.evaluate("([k,v]) => localStorage.setItem(k, JSON.stringify(v))", [k,v])
    for k,v in GOALS.items():
        pg.evaluate("([k,v]) => localStorage.setItem(k,v)", [k,v])
    pg.evaluate("() => localStorage.setItem('hoops_theme_mode','light')")
    pg.reload(); pg.wait_for_timeout(400)

    print("\n[1] backup payload contents")
    pg.click("#settingsBtn"); pg.wait_for_timeout(200)
    pg.click("#copyBackupBtn"); pg.wait_for_timeout(300)
    raw = pg.input_value("#backupText")
    payload = json.loads(raw)
    check("payload has all 4 session arrays", all(k in payload for k in ["foul","three","layup","mid"]))
    check("payload carries goals", payload.get("goals") == {"foul":"85","three":"40","layup":"95","mid":"60"})
    check("payload carries theme", payload.get("theme") == "light")

    print("\n[2] wipe everything, then restore from that text")
    pg.evaluate("() => localStorage.clear()")
    pg.reload(); pg.wait_for_timeout(400)
    check("theme really was wiped", pg.evaluate("() => localStorage.getItem('hoops_theme_mode')") is None)
    pg.click("#settingsBtn"); pg.wait_for_timeout(200)
    pg.fill("#backupText", raw)
    pg.click("#restoreBackupBtn"); pg.wait_for_timeout(500)

    check("sessions restored", pg.evaluate("() => JSON.parse(localStorage.getItem('ft_tracker_sessions_v1')||'[]').length") == 4)
    check("goals restored", pg.evaluate("() => [localStorage.getItem('hoops_goal_foul'),localStorage.getItem('hoops_goal_3'),localStorage.getItem('hoops_goal_L'),localStorage.getItem('hoops_goal_M')]") == ["85","40","95","60"])
    check("theme restored in storage", pg.evaluate("() => localStorage.getItem('hoops_theme_mode')") == "light")
    check("theme applied live (no reload)", pg.evaluate("() => document.documentElement.classList.contains('light')"))
    check("goal input refreshed live", pg.input_value("#goalInput") == "85")

    print("\n[3] backward compatibility: an OLD backup with no goals/theme")
    old_backup = json.dumps({k: payload[k] for k in ["foul","three","layup","mid"]})
    pg.evaluate("() => localStorage.clear()")
    pg.reload(); pg.wait_for_timeout(400)
    pg.click("#settingsBtn"); pg.wait_for_timeout(200)
    pg.fill("#backupText", old_backup)
    pg.click("#restoreBackupBtn"); pg.wait_for_timeout(500)
    check("old backup still restores sessions", pg.evaluate("() => JSON.parse(localStorage.getItem('ft_tracker_sessions_v1')||'[]').length") == 4)
    check("old backup leaves goals unset (no crash)", pg.evaluate("() => localStorage.getItem('hoops_goal_foul')") is None)

    print("\n[4] junk input is still rejected")
    pg.fill("#backupText", '{"nonsense":1}')
    pg.click("#restoreBackupBtn"); pg.wait_for_timeout(300)
    check("junk rejected, sessions untouched", pg.evaluate("() => JSON.parse(localStorage.getItem('ft_tracker_sessions_v1')||'[]').length") == 4)

    pg.screenshot(path="/tmp/hoops-after.png")
    b.close()

print("\nconsole/page errors:", errs if errs else "none")
print("RESULT:", "ALL PASS" if not fails and not errs else f"FAILURES: {fails} {errs}")

import sys
sys.exit(1 if (fails or errs) else 0)
