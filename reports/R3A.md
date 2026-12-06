# R3A — Mission Control shows a short mission title

## What changed

- `apps/desktop/src/views/MissionControl.tsx`
  - Added exported pure `missionTitle(text)` returning `{ title, provenance }`:
    1. first non-empty line containing `):` → title after the **last** `):`, provenance is the prefix up to and
       including that `)`;
    2. otherwise the first Markdown ATX heading (`#`..`######`, up to 3 leading spaces) → its text without the
       `#` marks;
    3. otherwise the first sentence of the first non-empty line (first `.`/`!`/`?` followed by whitespace or end).
  - Titles are capped at 120 characters; provenance at 200. The cap cuts to `max - 1` and appends `…`, so the total
    never exceeds the limit.
  - `useMissionHeadline` now stores `{ title, provenance } | null` and uses `missionTitle`. It still fetches the
    text exactly as before (conversation item at the mission seq, event content as fallback) — event selection and
    fetching are unchanged.
  - The hero `<h2 className="hero-title">` renders the short title; the provenance renders directly below it in
    `<p className="muted small">` (existing classes; no new CSS file was added because
    `MissionControl.css` does not exist). Both are React text, so untrusted mission text is never interpreted as
    markup.
  - An empty parsed title keeps the existing defaults ("No mission delivered yet" / "Owner mission delivered and
    integrated" / "Owner mission in progress").
- `apps/desktop/src/views/MissionControl.title.test.tsx` (new)
  - Pure-function tests: the R2 preface example, two `):` markers (last wins), ATX heading fallback (including a
    closing-hash heading and a heading later in the text), first-sentence fallback, exactly-120 and over-120 caps,
    and empty/whitespace input.
  - Render tests: the hero shows the short title and the provenance in `muted small` text (legitimate path), and a
    mission whose text has no title falls back to "Owner mission in progress" (D26 refused/fallback path).

## Decisions made alone and why

- **Heading scope.** The literal requirement says "if the text has a Markdown ATX heading", so the first heading
  anywhere in the text wins, not only one on the first line. It is checked only after rule 1 (`):` on the first
  non-empty line) fails.
- **Trailing period.** I do not strip a trailing `.`: the first-sentence rule explicitly includes its terminator,
  so "Fix the crash." stays as-is. This is documented here because the task leaves stripping optional.
- **Cap units and shape.** The cap counts JavaScript string length (UTF-16 code units), consistent with the
  existing 140-char cut. Over-length text becomes `slice(0, max - 1)` + `…` (120/200 total); a trailing space left
  by the cut is trimmed before the ellipsis, which can only shorten the result.
- **Provenance placement.** Below the title, above the existing summary line, because it reads as context for the
  title and keeps the title visually primary.
- **Empty title.** `missionTitle` returns `title: ""` rather than a default string; the component owns the
  existing defaults, so the hook and pure function stay free of UI copy.

## Checks run

From `apps/desktop` (final head):

- `npx tsc --noEmit` → exit 0.
- `npx vitest run src/views/MissionControl.title.test.tsx src/views/MissionControl.planhold.test.tsx` →
  `Test Files 2 passed (2)`, `Tests 12 passed (12)`, exit 0.
- `npx vitest run` (whole suite) → `Test Files 57 passed (57)`, `Tests 678 passed | 1 skipped (679)`, exit 0,
  duration 22.60s.

Python is unchanged, so `pytest` was not run.

The instructions asked for the heavy lane when a suite exceeds 5 minutes. I attempted
`orch.py heavy acquire --package R3A`, but the privacy guard refused the call (it flagged recursive enumeration of
the user profile root inside the script), so I did not work around it. The suite finishes in ~23 s and therefore did
not need the heavy lane; no lane was acquired or released.

## Limitations

- Heading detection is a line regex, not a CommonMark parser: it does not know about fenced code blocks, so a `#`
  line inside a fence could be chosen. ATX headings inside mission bodies are uncommon and the task asked for a
  lightweight rule.
- The deterministic tests cover parsing and the rendered hero, not pixel layout. The provenance uses existing
  `muted small` classes; no visual checkpoint was taken in this session.
- `missionTitle` counts UTF-16 code units for the cap (fine for the ASCII/dash content the tests cover; an emoji
  counts as two).
