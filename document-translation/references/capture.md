# Capture a paged reader

Use this stage when the requested source has a gap and a visible reader or a saved capture can supply it. Check text selection or a supported export first. Reuse indexed screenshots before opening the reader. Capture only the requested document in the selected window.

## Choose an adapter and pilot

Use the host's browser controls if they can identify the reader and return a complete page. The optional Windows adapter uses a visible foreground window, a normal page key, Pillow, and Tesseract for digit labels. It works independently of the browser brand. Confirm that the process can capture the chosen desktop. Use manual captures or the host's own browser controls if the window is inaccessible, the OS differs, or labels are unreliable.

Choose one stable layout. Check the page-turn key with an adjacent turn and return, the order of a spread, and a sample with a loading panel or single page when possible. A foreground browser can still direct keys to its address bar or tabs; verify that the source actually turns. Use supported focus navigation (such as F6 in a verified browser) if necessary. Accessibility focus metadata and a toolbar remaining in the tree do not prove keyboard content focus or a visible button. Set a narrow title fragment specific to the intended reader.

Default to a supported keyboard shortcut after verifying its actual effect. Browser fullscreen and reader fullscreen can produce different geometry; F11 is not a universal reader shortcut. Record the successful gesture and resulting viewport, wait for fullscreen notices/toolbars to disappear, and recalibrate before capture. If a reader requires its fading button, reveal it, obtain fresh state, and promptly activate that current control. Retry only after reobserving its actual outcome.

Park the whole pointer/automation halo outside every source and label region through a supported host operation. Allow clearance: a pointer just outside the source can still cast an overlay onto it, and the top screen edge can summon a fullscreen exit control. Have the user park it only when the host has no supported operation. Inspect the actual saved pilot pixels; both host screenshots and Pillow captures can contain automation overlays. Do not hide the global OS cursor or crop source margins to conceal it.

After setup or resumption, save and actually view a clean calibration PNG of the current source. Pass it as `--setup-evidence` below. The startup comparison requires matching geometry and exact source/label pixels before saving or advancing, while ignoring unused outer margins. Stable frames alone can contain a static fullscreen toast; a fixed delay is not evidence that it disappeared. This check verifies the reviewed setup, not every later page's freedom from overlays.

Use a short capture/OCR pilot to discover layout or recognition problems, then bulk capture with structural checks. Targeted inspection during acquisition is justified by an identified exception, loading ambiguity, or a failed pilot. It is not a requirement to OCR and visually reread every page before the next capture. Resume capture after the affected configuration is verified.

## Configure the Windows adapter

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

- `region` is relative to the window. Page `crop` and `label` are both relative to the **saved frame**, using normalized `[left, top, right, bottom]` coordinates. Configure one slot for single pages and two for spreads, in reading order. Include the entire page in the crop. Keep the label crop tight.
- Use `left`, `right`, `pageup`, or `pagedown`. Use `--observe` when the user turns pages. If a numbered spread has only one printed page and a white opposite side, map its starting printed number to its zero-based slot in `single_pages`.
- Set `loading_gray` to the measured neutral-gray loading range where useful. Leave it out for other readers. Review important artwork at full spread size.
- `pointer_guard` defaults to enabled for the Windows adapter. It checks physical window-relative pointer coordinates before and after each grab against all source/label regions expanded by `pointer_padding` (default 96 physical pixels). Calibrate clearance for the observed halo/display. It does not detect arbitrary overlays, pointer motion that occurs entirely between samples, or a stale halo elsewhere. Other adapters must expose equivalent coordinates to enable this check; explicitly enabling it without that capability fails. A profile change requires a new index.

```text
python -B <skill-dir>/scripts/capture_pages.py sample <profile.json> <calibration.png>
python -B <skill-dir>/scripts/capture_pages.py run <profile.json> <capture-index.json> --first 12 --last 17 --setup-evidence <calibration.png>
```

Focus the reader during the countdown. Open the first requested page for the pilot. The loop verifies stable content and each expected printed label, rechecks the window, saves and decodes the image, and commits its index before sending the next key. Both pages are saved when the final page falls inside a spread. Extend the same run with a larger `--last` after checking its pilot images.

## Unnumbered or uncertain identity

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

## Resume a capture

Reopen at the first unindexed page and keep the initial `--first` and profile. View a new clean setup sample for that position. If the reader is on the last accepted spread, use `--advance-from-last` with a sample of that predecessor to verify it and turn once. With `--observe`, watch for the saved-page confirmation before each manual turn.

Resume validates every saved numbered frame before grabbing or navigating. New rows bind full PNG SHA-256 hashes. Older generated rows without those hashes are checked against their existing filename's 12-hex pixel fingerprint and geometry, without rewriting their rows; this legacy check is narrower than full byte integrity. Changed or unverifiable old captures require explicit source re-verification, not a silently refreshed hash.

If the profile changes, timeouts recur, focus changes, or a page label stays ambiguous, stop and inspect the display and saved files. Reuse accepted captures. Start a new index after a layout change and verify exact text or art anchors around the join. Use the capture index as the handoff to OCR. Keep it and its referenced images until export checks pass.
