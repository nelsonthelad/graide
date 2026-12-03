# GrAIde course demo

## Laptop setup

The laptop runs the server and saves the photos to disk. Use Python 3.12 on Apple Silicon
macOS or Linux x86-64 with the repository's locked CPU setup. Put the phone and
laptop on the same trusted Wi-Fi and run the server from the repository root.

```sh
export UV_PROJECT_ENVIRONMENT=venv
uv sync --locked --extra cpu
uv run --no-sync python -m graide.app --host 0.0.0.0 --port 8000
```

For the grading demo, append `--checkpoint models/trained/<paired-model-file>`
to the launch command with your actual local checkpoint. Scan links and live
status expire when the server stops. Saved photos remain on disk.

Find the laptop's Wi-Fi IPv4 address in macOS Wi-Fi settings under **Details**
and **TCP/IP**, or with `ip -4 address` on Linux. Open
`http://<laptop-LAN-IP>:8000/` in both browsers. If the phone cannot load the
home page, confirm the address and port, allow incoming connections to port
8000 on the laptop, and check whether the network isolates devices on guest
Wi-Fi. A phone hotspot or another shared network can serve as a fallback.
If presenting from `localhost` on the laptop, pass
`--lan-url http://<laptop-LAN-IP>:8000` so the generated QR code uses the Wi-Fi
address.

## Capture-only collection

1. On the laptop, choose **Start collecting** and open the QR code on the phone.
2. Take or choose the front and back photos, enter a name such as
   `Pikachu 025/165`, and choose **Save card**. You can save from either device.
   For desktop-only use, choose the photos directly on the laptop.
3. The laptop saves the pair as `front.jpg` and `back.jpg` (or `.png`, matching
   the originals) and a small `capture.json` in a folder such as
   `data/raw/phone_photos/collection/Pikachu 025-165/`. Reusing a name adds
   a numeric suffix to the folder so each pair stays separate.
4. Choose **Next card** on either device. Both views clear the saved pair and
   stay connected for the next card.

Use `--capture-dir "/path/to/card photos"` to set the parent folder.

## Grading rehearsal

1. Start a scan on the laptop. Verify the phone opens that scan using the QR
   code and that the laptop displays **Waiting for front and back photos**.
2. Use one card. Photograph the front and back on a plain dark background under
   even light, with all corners visible. Keep the camera perpendicular with the
   holder if available. Use JPEG or PNG, up to 12 MiB and 25 megapixels per
   side. For HEIC captures, export JPEG or switch the camera to a JPEG setting.
3. Select only the front and check that it appears on the laptop. Try to
   submit and confirm the back is flagged while the front preview remains.
   Select or retake the back and confirm both photos appear on the laptop.
   Click **Grade card** on the laptop while the phone page is open, or choose
   **Upload both photos** on the phone. Confirm the laptop keeps the pair
   visible and shows the saved capture ID. Check the capture folder for both
   originals and `capture.json`.
4. With the paired checkpoint and preprocessing installed, complete a scan
   and confirm that both devices show the same predicted grade, all five
   probabilities, and any available explanations and overlays. If either side
   fails card isolation, replace the marked side and submit again while the
   laptop stays on the same scan.
5. Keep the first pair that passes grading as the rehearsal pair. Record the
   shared storage location for both JPEGs, the checkpoint location/version, the
   phone and browser tested, and the resulting capture ID here. The repo
   currently has no verified real photo pair or trained checkpoint. The pytest
   fixtures generate synthetic images for upload and handoff checks.

## Shared pipeline handoff

The demo saves the original pair under
`data/raw/phone_photos/<capture_id>/`. Its local sidecar records the capture
ID, receipt time, provenance, and each side's path relative to the photo root
and SHA-256 digest. Use the [manifest schema](https://github.com/nelsonthelad/graide/issues/2)
when it lands. Imported captures may have unknown physical and printed card
identity and no known PSA grade.

The [grading adapter](../../src/graide/app/grading.py) expects these shared entry
points. Adapt the calls in that module when the upstream interfaces land.

- `graide.preprocessing.preprocess_capture(capture_id=..., image_paths=..., output_dir=...)`
  receives a path for each of `front` and `back`. It returns
  `rectified_paths` keyed by side, or `side_errors` keyed by side with retake
  guidance. Put outputs within the supplied directory under `data/interim/demo/`.
- `graide.models.load_paired_model(checkpoint, device="cpu")` returns a callable
  that accepts the rectified front and back paths in that order. It returns
  `probabilities` keyed by `6_or_below`, `7`, `8`, `9`, and `10`.
- Either stage may return a `criteria` list of explanations and an
  `annotations` list of objects with `caption` and `path` for generated
  PNG or JPEG overlays inside the capture output directory.

The extraction and trained weights are tracked in
[preprocessing #4](https://github.com/nelsonthelad/graide/issues/4) and
[paired inference #10](https://github.com/nelsonthelad/graide/issues/10).
Coordinate rehearsal photo setup with
[capture protocol #5](https://github.com/nelsonthelad/graide/issues/5) and
[camera holder #11](https://github.com/nelsonthelad/graide/issues/11).
