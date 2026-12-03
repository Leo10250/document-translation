# Capture a paged reader

Use this stage when the requested source has a gap and a visible reader or a saved capture can supply it. Check text selection or a supported export first. Reuse indexed screenshots before opening the reader. Capture only the requested document in the selected window.

## Choose an adapter and pilot

Use the host's browser controls if they can identify the reader and return a complete page. The optional Windows adapter uses a visible foreground window, a normal page key, Pillow, and Tesseract for digit labels. It works independently of the browser brand. Confirm that the process can capture the chosen desktop. Use manual captures or the host's own browser controls if the window is inaccessible, the OS differs, or labels are unreliable.

Choose one stable layout. Check the page-turn key on adjacent pages, the order of a spread, and a sample with a loading panel or single page when possible. Set a narrow title fragment specific to the intended reader. Keep the pointer and any changing reader overlays outside the saved region.

Prefer a supported keyboard shortcut to a fading fullscreen button after verifying its actual effect. Browser fullscreen and reader fullscreen can produce different geometry; F11 is not a universal reader shortcut. Record the successful gesture and resulting viewport, wait for fullscreen notices/toolbars to disappear, and recalibrate before capture. Reobserve a transient control before using it instead of repeatedly clicking its old position.

Park the pointer outside saved content through a host-supported move operation, or have the user position it when no such operation exists. Check a saved pilot image for the real pointer and any automation overlay. Identical frames can still contain a static cursor; frame stability cannot detect this defect. Do not hide the global OS cursor or crop source margins to conceal it.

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
  "single_pages": {"25": 0}
}
```

- `region` is relative to the window. Page `crop` and `label` are both relative to the **saved frame**, using normalized `[left, top, right, bottom]` coordinates. Configure one slot for single pages and two for spreads, in reading order. Include the entire page in the crop. Keep the label crop tight.
- Use `left`, `right`, `pageup`, or `pagedown`. Use `--observe` when the user turns pages. If a numbered spread has only one printed page and a white opposite side, map its starting printed number to its zero-based slot in `single_pages`.
- Set `loading_gray` to the measured neutral-gray loading range where useful. Leave it out for other readers. Handle unnumbered covers, foldouts, or ambiguous illustration spreads as separate manual captures and index their actual locations. Review important artwork at full spread size.

For an unnumbered capture, keep its logical ID separate from a printed label. Record the visible reader position if available, the observed art/text anchor, geometry, and verified neighboring anchors in project notes. A missing label neither classifies the page nor proves identity. Do not repeatedly retry numeric OCR for a known unnumbered page or disable identity/loading checks for the numbered loop. Two identical blank pages remain ambiguous until verified by navigation evidence. A general pending-frame automation path is not yet validated.

```text
python -B <skill-dir>/scripts/capture_pages.py sample <profile.json> <calibration.png>
python -B <skill-dir>/scripts/capture_pages.py run <profile.json> <capture-index.json> --first 12 --last 17
```

Focus the reader during the countdown. Open the first requested page for the pilot. The loop verifies stable content and each expected printed label, rechecks the window, saves and decodes the image, and commits its index before sending the next key. Both pages are saved when the final page falls inside a spread. Extend the same run with a larger `--last` after checking its pilot images.

## Resume a capture

Reopen at the first unindexed page and keep the initial `--first` and profile. If the reader is on the last accepted spread, use `--advance-from-last` to verify it and turn once. With `--observe`, watch for the saved-page confirmation before each manual turn.

If the profile changes, timeouts recur, focus changes, or a page label stays ambiguous, stop and inspect the display and saved files. Reuse accepted captures. Start a new index after a layout change and verify exact text or art anchors around the join. Use the capture index as the handoff to OCR. Keep it and its referenced images until export checks pass.
