# HOOPS

A personal basketball shooting-practice log. Single-page, no build step, no
dependencies, no server — `index.html` is the whole application. It's used as an
iOS home-screen web app, so it's mobile-first and works offline.

## Layout of `index.html`

Roughly 2,100 lines in three parts: a `<style>` block, static HTML for the shell
and the All page, and one IIFE holding all the JavaScript.

**Tracker factory.** Four shot types are all built from one `createTracker(cfg)`
call, distinguished by a `suffix`:

| Tracker | suffix | sessions key |
|---|---|---|
| Foul shots | `''` | `ft_tracker_sessions_v1` |
| 3-pointers | `'3'` | `tp_tracker_sessions_v1` |
| Layups | `'L'` | `lay_tracker_sessions_v1` |
| Mid-range | `'M'` | `mid_tracker_sessions_v1` |

Per-tracker markup comes from `trackerTemplate()`, and every element id inside it
ends in the suffix. Inside the factory, `$('goalInput')` resolves to
`goalInput` / `goalInput3` / `goalInputL` / `goalInputM`. **When adding a
tracker-scoped element, always go through `$()` and the template** — never
hardcode a single id, or the change silently applies to foul shots only.

The **All** page (`renderComboPage()`) aggregates across all four trackers, and
can log a multi-shot-type session that shares one date.

## Persistence

Everything is `localStorage`; there is no backend.

- `ft|tp|lay|mid_tracker_sessions_v1` — session arrays
- `hoops_goal_foul` / `hoops_goal_3` / `hoops_goal_L` / `hoops_goal_M` — goal %
- `hoops_theme_mode` — `light` or `dark`
- `hoops_sessions_since_backup` — counter driving the "back up your sessions" banner

**`localStorage` is per-origin.** Opening the app from a different URL shows an
empty app — the data has not been lost, it just belongs to the old origin.
Settings → Backup & Restore is the migration path: *Copy Backup Text* on the old
URL, *Restore From Text* on the new one.

Anything user-visible that gets persisted must be added to `buildBackupPayload()`
**and** the restore handler, or it will not survive that move. Restore must stay
tolerant of older payloads that lack newer fields.

## Testing

`tests/test_backup_restore.py` drives the real page in headless Chromium and
covers the backup round-trip, restore of older payloads, and rejection of junk
input. Exit code is non-zero on failure, and any console or page error fails the
run.

```
pip install playwright        # browsers are preinstalled under /opt/pw-browsers
python3 tests/test_backup_restore.py
```

The pinned Playwright package may expect a newer browser build than the one
present; the test locates the installed Chromium itself, or honors `HOOPS_CHROME`.

## Conventions

- No frameworks, no bundler, no package.json. Keep it one self-contained file.
- Colors come from CSS custom properties on `:root`; light mode overrides them
  under `html.light`, and accent themes under `.theme-*`. Don't hardcode hex
  values in new UI — chart canvases read these tokens, so a hardcoded color
  breaks one of the two modes.
- All `localStorage` access is wrapped in `try/catch`: iOS private browsing
  throws, and the app degrades to a toast rather than dying.
- Comments explain *why*, and are used sparingly.
