# hoops

A single-file basketball shooting log. No build step, no dependencies, no
backend. Open the HTML file and it runs.

## Files

| File | Purpose |
|---|---|
| `index.html` | The app. This is the only file that ships. |
| `hoops-demo.html` | Identical, plus a seed script that preloads sample sessions. **For review only.** |
| `tests/test_backup_restore.py` | Headless-Chromium checks (see Testing). |

The demo's seed block sits immediately after the app's opening `<script>` and
writes sample data into `localStorage` before the app boots. When applying a
change, **apply it to both files** — they are kept identical apart from that
20-line block. The reliable way to do that is to edit `index.html`, then rebuild
the demo by re-inserting the seed block, so the invariant holds by construction
rather than by hand.

Roughly 2,980 lines: ~465 CSS, ~2,290 JS, the rest markup.

## Deployment

The user runs this from GitHub Pages at `mastodonranger.github.io/hoops/`, where
the file is committed as `index.html`.

This matters: **iOS will not reliably run a local `.html` file.** Safari refuses
to open `file://` HTML, and the Files app preview blocks JavaScript and storage.
Opening from Files produces a frozen page. A real `https://` URL is the only
approach that works. Don't suggest saving to Files as a fix.

## Data model

Four independent trackers, one per shot type, each with its own storage key:

| Type | Key | Suffix | Zones |
|---|---|---|---|
| Foul | `ft_tracker_sessions_v1` | `''` | none |
| 3-pt | `tp_tracker_sessions_v1` | `'3'` | L, C, R |
| Layup | `lay_tracker_sessions_v1` | `'L'` | L, R (no centre) |
| Mid | `mid_tracker_sessions_v1` | `'M'` | L, C, R |

A session:

```js
{
  id: 1786886886681,              // ms timestamp; also encodes creation order
  date: "2026-08-16",             // YYYY-MM-DD, the practice date
  rounds: [4, 6, 5, 3, 5],        // makes per round, always out of 10
  zones:  ["L","C","R"],          // optional, same length as rounds
  loggedAt: "2026-08-16T13:28Z",  // when it was saved
  notes: "Sore tendon left leg"   // optional
}
```

Every round is **always 10 shots** (`SHOTS_PER_ROUND`). Totals are derived, never stored.

Other keys:

- `hoops_goal_<suffix>` — target accuracy per shot type (`hoops_goal_foul`, `hoops_goal_3`, …)
- `hoops_theme_mode` — `light` | `dark`
- `hoops_theme_reset_v2` — one-time flag that clears a stale dark preference
- `hoops_sessions_since_backup` — drives the backup reminder banner

**Anything user-visible that gets persisted must be added to
`buildBackupPayload()` and the restore handler**, or it won't survive a move to a
new URL. Restore must stay tolerant of older payloads that lack newer fields.

## Architecture

Everything lives in one IIFE. Key pieces:

**`createTracker(cfg)`** — a factory producing one shot-type page. Called four
times. Each instance owns its own sessions array, DOM lookups (`$('id')` appends
the suffix), rendering, and chart drawing. `cfg` takes `suffix`, `storageKey`,
`colorVar`, and optional `zones`.

**Page templates** — `trackerTemplate(sfx)` returns the markup for a shot page;
it's injected into `#pageFoul`, `#pageThree`, `#pageLayup`, `#pageMid`. **All
element IDs are suffixed**, so `chart` / `chart3` / `chartL` / `chartM` are four
different canvases. Forgetting the suffix is the most common way to break a page.

**Home ("All") page** — separate code, not a tracker instance. It reads all four
trackers via `getSessions()` and renders combined stats, the multi-series chart,
performance notes, and a combined history.

**Trophies page** — toggled by the header trophy button, not a nav tab. Shows
all-time records, milestones, and per-type bests.

### The suffix trap, concretely

Inside `createTracker`, every per-tracker binding must be *declared* from the
suffix — `const GOAL_KEY = 'hoops_goal_' + (sfx || 'foul')`, `const goalInput =
$('goalInput')`. Two of these declarations were once lost, and the failure was
almost invisible: bare `goalInput` silently resolved to `window.goalInput` (the
legacy named-element global for the *foul* input, since its unsuffixed id is
literally `goalInput`), so all four trackers aliased one box, while bare
`GOAL_KEY` threw a `ReferenceError` that `getGoal`/`setGoal`'s own `try/catch`
swallowed. The console stayed clean and goals silently never saved.

The lesson generalises: **`try/catch` around `localStorage` also hides
programming errors, not just storage failures.** When something persisted stops
working with no console output, suspect an undeclared identifier inside one of
those blocks.

## Concepts that are easy to get wrong

### Day consolidation

Multiple entries of the same shot type on one date are **one practice day**.
`dayGroups()` merges them: rounds concatenate chronologically, totals combine,
and the day gets one history row and one chart point.

The underlying sessions are **never merged in storage** — each keeps its own
Edit button ("Edit · entry 1", "Edit · entry 2").

### Chronological order

Entries saved together in one multi-type session share an identical `loggedAt`.
Sorting by time alone gives arbitrary order. Sort by **`loggedAt` then `id`** —
ids increment as each block is created, recovering the true sequence.

This matters: a Foul set at the start of a session and another at the end must
stay apart on the chart, or the fatigue signal is destroyed.

### The home session chart shows every round

Do **not** average by round index. An earlier version did, which collapsed a
23-round day into 11 points and silently dropped 120 shots. Every round is
plotted in the order it was shot.

## Canvas rules

All charts are hand-drawn on `<canvas>`. Three rules, each learned from a bug:

**1. Never set chart height in CSS.** The drawing code writes `canvas.style.height`
inline, and inline styles beat CSS class rules. A CSS height either loses (no
effect) or wins via `!important` and mismatches the backing store, squashing the
drawing. Height is computed in JS only.

**2. Hidden pages measure zero.** A canvas inside `display:none` reports width 0
and draws nothing. Charts must be redrawn when a page becomes visible — that's
what `tracker.redraw()` and the `requestAnimationFrame` on tab switch are for.

**3. Canvas can't read CSS variables.** Use `cssVar('--accent-green')` at draw
time. This also means theme changes require a redraw.

### Chart sizing

- Main progress charts: **square** plot area — height derived from width
- Session mini charts: 38px collapsed, **4:2** (2:1) expanded
- Expansion is animated frame-by-frame via `animateChart()`, redrawing at each
  interpolated height, because canvas can't be CSS-transitioned

## Theming

Light is the default. `:root` holds light values; `html.dark` overrides.

Three things are required for the background to actually paint, all learned the
hard way when the app rendered black despite correct light CSS:

1. `color-scheme: light` declared — without it a host rendering in dark
   appearance gives the document a dark canvas
2. A `.page-bg` fixed layer with a **literal** colour, not a variable
3. Literal `background` on `html` as well

`.page-glow` is an ambient bloom rising from the bottom-left, retinted per page
via `setGlow(pageKey)` writing `--accent-glow`. The header and nav sit above it,
so they must stay translucent or they erase it.

### Colour rules

- Each shot type owns an accent: green, blue, pink, amber
- Zone lines are **tints of the page colour** (Left lightened, Centre near base,
  Right deepened) — never fixed hues, so they can't clash
- Below 50% is red (`--low`); above is the page colour
- Home page stat values stay neutral; orange is reserved for the primary action
- Every colour pair has been contrast-checked to ≥4.5:1 in both themes. If you
  change one, re-check it.

### Overlapping lines

When a series traces the combo line exactly (common — a Foul-only day means
combo *is* Foul), it gets nudged a few pixels and the combo line goes dashed so
the line beneath shows through. See `overlapFraction()`.

## Testing

`tests/test_backup_restore.py` drives the real page in headless Chromium and
covers per-tracker goal keys, the backup round-trip, restore of older payloads
and of Notes backups wrapped in prose, rejection of junk input, and that the
demo build still boots. Exit code is non-zero on failure, and any console or
page error fails the run.

```
pip install playwright        # browsers are preinstalled under /opt/pw-browsers
python3 tests/test_backup_restore.py
```

The pinned Playwright package may expect a newer browser build than the one
present; the test locates the installed Chromium itself, or honors `HOOPS_CHROME`.

Techniques worth reaching for when adding coverage:

- **Count drawn points** by wrapping `ctx.arc` — this is how missing data gets
  caught. Compare against rounds in storage.
- **Sample stroke colours** by wrapping `ctx.stroke`, not `setLineDash` — read
  the colour at stroke time or you'll capture a stale value.
- **Watch for double renders.** Instrumenting caught the home page rendering
  twice per tab switch.
- Deferred work (`requestAnimationFrame`, animations) needs a wait before
  asserting. A "failure" is often the test reading too early.

If you use jsdom instead, note it has no layout engine — stub `clientWidth` or
every chart measures 0 — and it can't compute `calc()`, so read the CSS source
rather than `getComputedStyle`.

## Known limitation

Data lives in `localStorage`, scoped to the exact URL. It does not sync across
devices and is lost if site data is cleared. The Backup & Restore feature in
Settings is the mitigation — "Save Backup to Notes" opens the iOS share sheet
with a dated text blob. Restore tolerates the surrounding explanatory text, so a
Notes backup pastes back in directly.

## Outstanding

Round chips in the expanded session view were mid-change. Intended behaviour:
**border** in the shot type or zone colour, **label text** in the theme's text
colour, and the **value** in red when the round is under 5/10. Currently the
whole chip is coloured by result.
