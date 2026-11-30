# ID-Walk Crawl Fix — canonical-redirect immunity + gap tolerance (PCM-EXT-11)

## 1. Problem (two observed failures)

The crawler walks numbered pages with the `path-number` method
(`https://<host>/questions/<N>/<slug>` → `<N+1>`). On the Stack Exchange family
two real failures were observed:

### 1.1 Cross-site canonical relocation
Stack Exchange "relocates" questions between sibling sites. Visiting
`philosophy.stackexchange.com/questions/9471` serves the page but with a
`<link rel="canonical" href="https://psychology.stackexchange.com/questions/9471/...">`
(the question was migrated to psychology). The browser lands on (or the page
identifies as) the *other* host.

The current crawl loop derives the next URL from `target` — the URL it
*navigated to* — via `advanceUrl(target, project)`. Once the browser has
followed the relocation, `location.href` (and therefore the next URL we build)
is on the **psychology** host. The walk "jumps" to the other site and, finding
no matching numeric path there, stops.

**Root cause:** the walk has no notion of "I committed to walking host H and
numeric segment S; stay on that." The next URL is built from wherever the
browser last landed, not from a locked anchor.

### 1.2 Dedup loop / no progress past a gap
`/questions/5385/can-creativity-be-taught#9471` — the path number is `5385`;
the `#9471` is an *answer anchor*, not a question id. Two compounding issues:

- **The hash fragment survives navigation.** `advanceUrl` keeps the fragment
  (`#9471`) on the next URL. The browser lands on question `5386` *with the
  stale `#9471` anchor*. For non-hash methods the content script strips the
  `#` before POSTing, so the *stored* URL is clean — but the **content hash**
  (the dedup key) is computed from the extracted values. If `5386` is an empty
  gap, or is itself canonically relocated to a page already seen, the content
  hash collides → `skipped` → and because the next URL is again built from the
  relocated/empty target, the crawler **loops without progress**.
- **The stop rules are tuned for *content* sites, not for *ID walks*.** The
  current loop stops after **2 consecutive empty pages** (`emptyStreak >= 2`)
  or **10 identical-content pages** (`sameStreak >= 10`). For a numeric ID
  walk, *empty IDs are expected* — question IDs are not dense (deleted
  questions, migrations, and ID-space gaps are normal). Stopping at 2 empties
  means the crawler halts at the first real gap instead of jumping past it.

**Root cause:** the loop cannot distinguish "this ID is a gap, keep walking"
from "the site is broken, stop." And it cannot distinguish "the page relocated
to another host, re-derive from my anchor" from "we're at the end."

## 2. Solution — a deterministic ID-walker

Make the numeric walk (primarily `path-number`; the same logic applies to
`url-number` and `regex`) a **deterministic ID-walker** with three properties:

1. **Lock the walk to a *walk anchor* (host + numeric segment + path shape).**
   At start/resume, derive a *walk anchor* from the current cursor: the host,
   the path *prefix* up to and including the numeric segment, and the numeric
   segment's position. Every subsequent next URL is built from **the anchor +
   the next number**, never from `location.href`. A canonical relocation to
   another host is therefore ignored: we re-derive `anchor/<N+1>/` on the
   *original* host.

2. **Detect "we left the walk" and re-derive, don't stop.** After each
   navigation, compare the actual location against the expected walk shape
   (same host, same prefix, numeric segment = the number we asked for). If the
   host changed (relocation) or the path no longer matches `prefix/<N>/<anything>`
   (404 / different template), treat it as a **gap** — skip it and keep
   advancing the ID.

3. **Tolerate a bounded run of gaps, then a much larger "we're at the end"
   threshold.** Empty/missing/relocated IDs are counted in a `gapStreak`.
   - `gapStreak <= GAP_TOLERANCE` (default **15**) → keep walking (gap, skip).
   - `gapStreak > END_THRESHOLD` (default **100**) → stop: we've walked a
     hundred consecutive missing IDs, which means the ID sequence is genuinely
     over (end of the site).

   A *successful* page (saved or skipped-dedup on real content) resets
   `gapStreak` to 0.

### 2.1 Why the hash fragment must be dropped on non-hash walks

For `path-number` / `url-number` / `regex` / `param` methods, the hash fragment
is **not part of page identity** (the content script already strips it before
POSTing). Carrying a stale `#answer` anchor onto the next question is pure
noise that (a) can make the browser jump to an answer on the *wrong* question,
and (b) confuses content-hash dedup. So `advanceUrl` for numeric/param methods
**strips the hash fragment** before building the next URL. The `hash` method
is unaffected (there the fragment *is* the page identity, per PCM-EXT-08).

## 3. Walk anchor

A walk anchor is derived once from the cursor at the top of `runMinute` (and
re-derived on resume). Shape:

```js
// { host, prefix, numIndex, num }  — for path-number:
//   /questions/9471/some-slug   prefix="/questions/" numIndex=1 num=9471
//   /questions/9471            prefix="/questions/" numIndex=1 num=9471
//   host = "psychology.stackexchange.com"
deriveWalkAnchor(url, project) -> anchor | null
```

- `null` if the method is not a numeric walk (`next-link`, `hash`, no numeric
  segment found) — in that case the existing DOM-driven / hash logic is
  unchanged.
- For `path-number`: the first *fully numeric* path segment (same rule as
  today's `advanceUrl`).
- For `url-number` / `regex`: the numeric run/group they target.
- `prefix` = everything up to and including that segment's leading `/`.

The next URL is then:

```js
nextUrlForAnchor(anchor, num) ->
  `${anchor.origin}${anchor.prefix}${num}${anchor.suffix}`
```

where `anchor.suffix` is the remainder of the path *after* the numeric segment
(for `path-number` this is the site-written slug, kept verbatim so we always
hit the same template — though for a pure ID-walk the slug is irrelevant, we
keep it to preserve the exact URL shape the site expects).

> **Note on the slug:** for `path-number` we keep the *original* slug in the
> suffix. This is intentional: it preserves the exact URL the crawler started
> from, and the Stack Exchange template `/questions/<N>/<anything>` resolves
> for any slug. If the site 404s on a given N regardless of slug, that's a gap
> we skip — we do not try to guess the slug for a new N.

## 4. Changes to `background.js` (crawl loop)

All changes are in `extension/background.js`. No backend schema change is
required — the anchor is derived from `cursor_url`/`start_url` each minute, and
`gapStreak` is persisted in `pctRun` alongside the existing `emptyStreak` /
`sameStreak`.

### 4.1 New pure functions (testable without a browser)

- `deriveWalkAnchor(url, project)` → `{ host, origin, prefix, suffix, numIndex, num } | null`
- `nextUrlForAnchor(anchor, num)` → string
- `urlMatchesWalk(actualUrl, anchor, num)` → bool
  - true iff host matches AND path starts with `prefix` AND the segment at
    `numIndex` is exactly `num` (the slug after it may differ).
- Constants: `GAP_TOLERANCE = 15`, `END_THRESHOLD = 100`.

`advanceUrl` for the numeric methods gains **hash stripping** (drop the
fragment before bumping) so the next URL is clean. This is a behavior change
for `path-number`/`url-number`/`regex`/`param` only; `hash` and `next-link`
are untouched.

### 4.2 Loop changes (`runMinute`)

Persist `gapStreak` in `pctRun` (additive field; old runs read as `0`).

At the top of the loop, derive `anchor = deriveWalkAnchor(cursor, project)`.

Replace the current "advance from `target`" with:
- **If `anchor` is non-null (numeric walk):** the *target* for each iteration
  is `nextUrlForAnchor(anchor, anchor.num + i_offset)` — i.e. we walk
  `anchor.num+1, +2, +3, …` regardless of where the browser landed. After
  navigating and extracting, we check `urlMatchesWalk(location, anchor, N)`:
  - match + real content → saved/skipped; `gapStreak = 0`.
  - mismatch (relocated host / different template / 404) or empty content →
    `gapStreak += 1`; **do not stop** unless `gapStreak > END_THRESHOLD`.
  - On gap, the next target is still `anchor.num + (gapStreak + 1)` — we
    advance the ID, we do not re-derive from the landed URL.
- **If `anchor` is null:** the existing next-link / hash / DOM-driven logic is
  unchanged (no behavior change for those methods).

The existing `checkStopUrl` (relative stop rule) still applies — it uses
`pageNumberOf(target, project)`, which for `path-number` reads the numeric
segment. Since we now build targets from the anchor, `pageNumberOf` keeps
working (it reads the same segment). The relative stop baseline
(`stopBaseline`) is re-derived from `anchor.num` at start, consistent with the
existing "N pages from here" semantics.

The existing `sameStreak` (10 identical-content) stop **remains** as a guard
against a genuinely stuck/broken page — but for a numeric walk, an *empty*
page is now classified as a *gap* (counts toward `gapStreak`, not toward
`sameStreak`), because a run of empties is a gap, not a content loop. A run of
*non-empty but identical* pages still stops via `sameStreak`.

### 4.3 Recovery / resume

- On resume, the anchor is re-derived from `cursor_url` (which the loop
  persists each page). `gapStreak` is restored from `pctRun`.
- If the user changes the stop number mid-run, the existing
  `stopBaseline` re-anchor logic (PCM-EXT-10.1) is unchanged.

## 5. What is NOT changed

- `next-link` and `hash` methods — fully unchanged (DOM-driven).
- Backend — no new columns, no new endpoints. The anchor is client-derived.
- The relative stop rule, the content-stop (`sameStreak`), the run lock, the
  heartbeat, the tab lifecycle — all unchanged.
- The `#`-preservation for the `hash` method (PCM-EXT-08) — unchanged.

## 6. Tests (`extension/test_next.js`, node, no browser)

New `WalkAnchorTests` group:

1. `anchor: path-number derives host/prefix/num from cursor`
   — `/questions/9471/some-slug` → `{host:'psychology.stackexchange.com',
   prefix:'/questions/', num:9471}`.
2. `anchor: nextUrlForAnchor builds the next URL on the SAME host`
   — anchor at 9471 → `nextUrlForAnchor(anchor, 9472)` =
   `https://psychology.stackexchange.com/questions/9472/some-slug`.
3. `anchor: nextUrlForAnchor keeps the slug verbatim`.
4. `urlMatchesWalk: true for same host + prefix + num, any slug`.
5. `urlMatchesWalk: false when host differs (canonical relocation)`.
6. `urlMatchesWalk: false when the numeric segment differs (404/template change)`.
7. `advanceUrl: path-number strips the hash fragment on the next URL`.
   — `/questions/5385/slug#9471` → `/questions/5386/slug` (no `#9471`).
8. `advanceUrl: hash method keeps the fragment (no regression)`.
9. `gapStreak: a run of empties below GAP_TOLERANCE keeps walking`
   — simulate 12 gaps → not done, next ID advanced by 12.
10. `gapStreak: a run above END_THRESHOLD stops`
    — simulate 101 gaps → done, with a clear "end of sequence" message.
11. `gapStreak: a successful page resets the streak`.
12. `anchor: url-number and regex also derive an anchor` (parity).
13. `anchor: null for next-link and hash` (those methods unchanged).
14. `anchor: null when no numeric segment exists` → falls back to old behavior.

The existing 84 `test_next.js` tests must stay green (regression).

## 7. Rollout / risk

- **No deploy** — this is an extension-only change (load-unpacked / reload).
- **Backward compatible:** old runs with no `gapStreak` read as `0`; the anchor
  is derived fresh each minute, so an in-progress run picks up the new logic
  on its next minute tick without any data migration.
- **Risk — over-tolerance:** if `END_THRESHOLD` is too high, a genuinely
  finished site makes the crawler idle-walk up to 100 empty IDs before
  stopping. 100 at ~4 pages/min ≈ 25 minutes of idle — acceptable, and the
  user can always hit «توقف». We surface the gap count in the run message so
  the user sees "skipping 23 missing IDs…" rather than a silent hang.
- **Risk — slug kept verbatim:** if the site *requires* a correct slug per ID
  (it does not for Stack Exchange), a verbatim slug could 404. Mitigation: the
  404 is classified as a gap and skipped, so we still make progress. If this
  ever proves a problem for a specific site, a follow-up can add a
  `slug=blank` walk option. Not needed now.
