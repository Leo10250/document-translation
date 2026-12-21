# Capture a paged reader

Use this stage when the requested source has a gap and a visible reader or a saved capture can supply it. Check text selection or a supported export first. Reuse indexed screenshots before opening the reader. Capture only the requested document in the selected window.

Use `capture_pages.py preflight INDEX` to inspect the outside edges of the original frames. Live capture and OCR also warn about sustained lateral edge contact. Open the original and check for missing text or artwork. Full-bleed art can trigger a warning. For confirmed clipping, record `capture_review` on each affected index page with `status: clipped`, the original `image_sha256` and a `reason`. The OCR runner leaves those pages unresolved. Recapture in a verified wider reader region, save a new index with reviewed crop coordinates, and rerun the affected pages. Recheck any decisions tied to the old image.

## Capture a whole ebook in Brave

On Windows, use `counter` when the reader exposes one standalone `current/total` text element in its accessibility tree. The script reads it directly through Windows UI Automation. It handles the cover, single pages, illustrations, spreads and unnumbered end matter in one pass. Install the dependencies once in the Python environment used for capture.

```powershell
python -m pip install Pillow comtypes
```

Open the book at position 1. Use the installed skill directory for the capture command. Switch to the intended Brave tab during the countdown, park the pointer in the far outer margin and leave the reader in the foreground.

```powershell
python -B "<skill-dir>/scripts/capture_pages.py" counter --arm-seconds 8
```

The default [Brave layout](brave-reader.json) expects a maximized window with the bookmarks bar visible and Left advancing. The script checks the physical window dimensions, including borders, against `window_size` in the profile. Confirm zoom, toolbar layout and the forward key when changing displays or reader settings.

The script verifies the foreground process is Brave, locks onto the exact window title, and prints the selected book folder. Look under `~/Documents/BookCaptures/<title> - <fingerprint>/` for `index.json` and `screenshots/`. Use `--output-root "D:\Books"` to change the parent folder. Keep the same root to resume. A completed book is verified without recapturing it.

The folder name preserves Japanese text and replaces Windows filename characters. Its short suffix uses the full title and a fingerprint of BookWalker's content ID. Other readers use the document address excluding its fragment. A changed title or a changing address on those readers may produce a new folder. For an unstable title or address, use the explicit index form below. The index stores the title and a digest of the document identity.

For a different layout, copy the JSON below and adjust the region, page slots and key once. Each slot needs only a `crop` for pointer clearance, stability and independent loading checks. The entire saved frame is retained. Add `window_size` as a pair of physical pixel dimensions to require a matching window.

```json
{
  "layout": "brave-reader",
  "advance_key": "left",
  "region": [0.10357, 0.10944, 0.89643, 0.99356],
  "pages": [
    {"crop": [0.5, 0, 1, 1]},
    {"crop": [0, 0, 0.5, 1]}
  ],
  "loading_gray": [150, 170],
  "pointer_guard": true
}
```

Pass just the profile for automatic book detection. This form ignores any saved `window_title` when selecting a book.

```powershell
python -B "<skill-dir>/scripts/capture_pages.py" counter .\profile.json --arm-seconds 8
```

To choose a specific index yourself, add `window_title` with a narrow title fragment to your profile and pass both paths. Use this form for older manually named indexes.

```powershell
python -B "<skill-dir>/scripts/capture_pages.py" counter .\profile.json "$HOME\Documents\BookCaptures\BookOne\index.json" --arm-seconds 8
```

The command detects the total automatically. Optionally use `--total 100` to check a known total, `--setup-evidence cover.png` to match a reviewed starting view, and `--timeout 45` to allow slower loads. The default wait is 30 seconds per view. Run from a desktop session that can read the browser accessibility tree and send page-turn keys. In a restricted agent sandbox, either operation can fail even when screenshots work.

The script waits for a counter change of one or two positions and for stable, changed source pixels. It checks the position again before accepting the view, verifies the PNG, commits the index and rechecks the counter before turning. It stops on conflicting counters, unexpected jumps, changed totals or a stalled view. If interrupted, rerun the same command with the same profile and index on the last saved view or the following view. Match any setup evidence to the current screen. Resume verifies stored hashes and geometry. A completed index is checked and returned without turning.

Find the full-resolution PNGs in `screenshots/` beside the index. Each `rows` entry records the previous and current reader positions, relative filename, PNG hash and protected source hash. For example, `reader-007.png` may contain positions 6 and 7. Check `complete`, the final `reader_position` against `reader_total`, and inspect the opening and closing views. Keep this screenshot log for resume. Before document OCR, make a separate version 1 `pages` index using the reviewed logical IDs, crops, kinds and reading order described in [ingest-and-ocr.md](ingest-and-ocr.md). Copy each verified row’s `image_sha256` into every derived page record. Verify it against the original PNG before deriving crops. A reader position alone cannot establish a printed number or whether artwork spans both slots.

Use `sample PROFILE OUTPUT --auto-book` to check a saved frame with the titleless Brave profile. Use `counter-pages PROFILE LOG DECISIONS OUTPUT` to create a hash-bound logical index from reviewed views. The decision file has a `views` array. Each entry supplies its `reader_position` and one or two nonoverlapping `pages`, with a logical `id`, `kind`, and normalized `crop` for each page. Keep every crop within the protected source regions. Use one crop across both slots for a single composition. Include a `spread_review` note when a two-position advance has an unchanged nonblank slot. The command checks existing frames and retains their hashes, including for older logs. Establish terminal scope separately when using a subset of views.

## Choose an adapter and pilot

The Windows adapter uses a visible foreground window, a normal page key and Pillow. Use `counter` for a reader with a reliable public position or `run` with Tesseract for printed labels. Confirm that the process can capture the chosen desktop. Use manual captures or the host's browser controls when the adapter cannot access the window or verify navigation.

Choose one stable layout. Check the page-turn key with an adjacent turn and return, the order of a spread, and a sample with a loading panel or single page when possible. A foreground browser can still direct keys to its address bar or tabs; verify that the source actually turns. Use supported focus navigation (such as F6 in a verified browser) if necessary. Accessibility focus metadata and a toolbar remaining in the tree do not prove keyboard content focus or a visible button. Set a narrow title fragment specific to the intended reader.

Default to a supported keyboard shortcut after verifying its actual effect. Browser fullscreen and reader fullscreen can produce different geometry; F11 is not a universal reader shortcut. Record the successful gesture and resulting viewport, wait for fullscreen notices/toolbars to disappear, and recalibrate before capture. If a reader requires its fading button, reveal it, obtain fresh state, and promptly activate that current control. Retry only after reobserving its actual outcome.

Park the whole pointer/automation halo outside every source and label region through a supported host operation. Allow clearance: a pointer just outside the source can still cast an overlay onto it, and the top screen edge can summon a fullscreen exit control. Have the user park it only when the host has no supported operation. Inspect the actual saved pilot pixels; both host screenshots and Pillow captures can contain automation overlays. Do not hide the global OS cursor or crop source margins to conceal it.

When calibrating a new layout, save and view a clean PNG of the current source using `sample`. Pass it as `--setup-evidence` for numbered capture or to check the starting view in counter mode. The startup comparison waits for the exact reviewed source and label pixels. A geometry change stops the run. A fixed delay cannot establish that a fullscreen notice has disappeared. Inspect the sample and check for new overlays if the display changes.

Use a short capture/OCR pilot to discover layout or recognition problems, then bulk capture with structural checks. Targeted inspection during acquisition is justified by an identified exception, loading ambiguity, or a failed pilot. It is not a requirement to OCR and visually reread every page before the next capture. Resume capture after the affected configuration is verified.

## Verify printed page numbers with the Windows adapter

Save a project-local JSON profile. These coordinates illustrate the format. Calibrate on a sample from the actual reader.

```json
{
  "layout": "reader-layout-a",
  "window_title": "Example Reader",
  "advance_key": "left",
  "region": [0.05, 0.04, 0.95, 0.97],
  "pages": [
    {"crop": [0.5, 0, 1, 1], "label": [0.88, 0.01, 0.97, 0.07]},
    {"crop": [0, 0, 0.5, 1], "label": [0.03, 0.01, 0.12, 0.07]}
  ],
  "loading_gray": [150, 170],
  "pointer_guard": true,
  "pointer_padding": 96,
  "single_pages": {"25": 0}
}
```

- `region` is relative to the window. Page `crop` and `label` are both relative to the **saved frame**, using normalized `[left, top, right, bottom]` coordinates. Configure one slot for single pages and two for spreads, in reading order. Include the entire page in the crop. Leave unrelated toolbars and changing outer margins outside the page and label boxes.
- Fit each `label` around the full range of printed numbers with a small clear border. Check single-, double- and triple-digit positions when available. A running title can move closer to a short number and look like an extra digit. Exclude as much of it as possible without clipping the number.
- Use `left`, `right`, `pageup`, or `pagedown`. Use `--observe` when the user turns pages. If a numbered spread has only one printed page and a white opposite side, map its starting printed number to its zero-based slot in `single_pages`.
- Set `loading_gray` to the measured neutral-gray loading range where useful. Leave it out for other readers. Review important artwork at full spread size.
- `pointer_guard` defaults to enabled for the Windows adapter. It checks physical window-relative pointer coordinates before and after each grab against all source/label regions expanded by `pointer_padding` (default 96 physical pixels). Calibrate clearance for the observed halo/display. It does not detect arbitrary overlays, pointer motion that occurs entirely between samples, or a stale halo elsewhere. Other adapters must expose equivalent coordinates to enable this check; explicitly enabling it without that capability fails. A profile change requires a new index.

```text
python -B <skill-dir>/scripts/capture_pages.py sample <profile.json> <calibration.png>
python -B <skill-dir>/scripts/capture_pages.py run <profile.json> <capture-index.json> --first 12 --last 17 --setup-evidence <calibration.png>
```

Focus the reader during the countdown. Open the first requested page for the pilot. The loop verifies stable content and each expected printed label, rechecks the window, saves and decodes the image, and commits its index before sending the next key. Both pages are saved when the final page falls inside a spread. Extend the same run with a larger `--last` after checking its pilot images.

## Automatic recovery

Existing profiles use these checks automatically. `--timeout` sets the wait per spread (default 30 seconds). Retries share that time and never send another page-turn key.

- The page crops and label boxes must match exactly on two consecutive grabs and again after verification. Changes outside those boxes are ignored. The PNG and its hash still cover the full final frame. The same stability rule applies to pending captures.
- If the pointer enters a protected area, park it clear of the page and wait. Capture restarts the stability check after it clears. A temporary startup overlay can also clear within the wait. Loss of focus, an unexpected window or geometry change, and save failures still stop capture.
- The first numeric read scales the digits to a consistent height and adds a clear border. A miss triggers up to three other reads of the same label using the full crop, different sizes and Tesseract segmentation modes. If numeric results conflict, two reads must agree on the expected number before another number repeats. Empty reads cast no vote. A Tesseract process timeout gets one retry on freshly checked pixels if time remains.
- A stalled reader remains on the last saved spread. Check keyboard focus and the page-turn key. If OCR fails, the timeout includes the slot, expected page and readings. Inspect that label crop for clipping or nearby title text. Never fill an unreadable slot from the facing number alone.

## Unnumbered or uncertain identity in a numbered run

A missing number neither classifies a page nor proves its identity. For a known unnumbered cover, foldout, mixed page or divider, use the explicit nonadvancing pending path rather than repeated numeric OCR or weakened numbered checks. It retains stable final-frame, independent loading, focus, geometry, pointer and durable-save checks. The public reader counter may change before the source pixels finish loading; verify both.

```text
python -B <skill-dir>/scripts/capture_exceptions.py stage <profile.json> <pending.json> --position 3/200 --setup-evidence <clean-current.png>
python -B <skill-dir>/scripts/capture_exceptions.py accept <pending.json> <exception-index.json> <review.json>
```

`stage` saves the complete PNG and an immutable `identity_pending` record. It never turns, classifies, runs numeric OCR from the CLI, or counts the frame as accepted. If no trustworthy public position is exposed, keep manual evidence/indexing; do not invent a counter. Actually view the full-resolution current image and both neighboring captures before writing a review, for example:

```json
{
  "reader_position": "3/200",
  "reason": "Current composition and both navigation joins visually verified",
  "before": {"image": "before.png", "position": "2/200", "anchor": "Earlier title artwork"},
  "after": {"image": "after.png", "position": "4/200", "anchor": "Following contents heading"},
  "pages": [{"id": "front-composition", "kind": "text", "printed_label": null,
             "crop": [0.1, 0, 0.9, 1], "anchor": "Portrait above contents text"}]
}
```

Use one or two explicit, nonoverlapping logical crops inside the protected profile source regions, in reading order. A complete composition may span both configured slots and remain one logical item. Preserve prose on mixed pages with `kind: text`; artwork still needs its later extraction/review. White space beside a single page does not automatically establish another blank page. Distinguish logical IDs, reader positions and printed folios; a jump in the counter does not establish unseen physical pages. Use a reasoned `scope_start`/`scope_end` only when a neighboring anchor is outside the verified scope. Identical blank frames require independently observed distinct positions plus `identical_frames_reason`.

Acceptance binds the image, profile, geometry and neighbor hashes. Reaccepting the same decision is idempotent; changed decisions/evidence, duplicate IDs, incompatible geometry, overlapping logical pages and contradictory navigation fail. Keep the exception index separate from numbered runs. Appending exceptions requires the previous accepted exception frame as the verified `before` image/position; use a separate index across intervening numbered spans. Compose indexes into the source inventory in verified overall order, retaining every original image and review. Do not claim complete scope from these local joins alone. Return to the first unindexed numbered spread and resume the original numbered index with a newly viewed clean setup sample.

## Resume a numbered capture

Reopen at the first unindexed page and keep the initial `--first` and profile. View a new clean setup sample for that position. If the reader is on the last accepted spread, use `--advance-from-last` with a sample of that predecessor to verify it and turn once. With `--observe`, watch for the saved-page confirmation before each manual turn.

Resume validates every saved numbered frame before grabbing or navigating. New rows bind full PNG SHA-256 hashes. Older generated rows without those hashes are checked against their existing filename's 12-hex pixel fingerprint and geometry, without rewriting their rows; this legacy check is narrower than full byte integrity. Changed or unverifiable old captures require explicit source re-verification, not a silently refreshed hash.

If the profile changes, timeouts recur, focus changes, or a page label stays ambiguous, stop and inspect the display and saved files. Reuse accepted captures. Start a new index after a layout change and verify exact text or art anchors around the join. Use the capture index as the handoff to OCR. Keep it and its referenced images until export checks pass.
