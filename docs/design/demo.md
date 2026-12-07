# GrAIde course demo

## Laptop setup

The laptop runs the server and CPU inference. Use Python 3.12 on Apple Silicon
macOS or Linux x86-64 with the repository's locked CPU setup. Put the phone and
laptop on the same trusted Wi-Fi and run the server from the repository root.

```sh
export UV_PROJECT_ENVIRONMENT=venv
uv sync --locked --extra cpu
uv run --no-sync python -m graide.app --host 0.0.0.0 --port 8000
```

For grading, append `--checkpoint models/trained/<paired-model-file>` to the
launch command with your actual local checkpoint. The upload flow runs without
weights and confirms the saved capture ID before reporting that weights are
unavailable. Scan links and live status expire when the server stops. The
photos already saved remain on disk.

Find the laptop's Wi-Fi IPv4 address in macOS Wi-Fi settings under **Details**
and **TCP/IP**, or with `ip -4 address` on Linux. Open
`http://<laptop-LAN-IP>:8000/` in both browsers. If the phone cannot load the
home page, confirm the address and port, allow incoming connections to port
8000 on the laptop, and check whether the network isolates devices on guest
Wi-Fi. A phone hotspot or another shared network can serve as a fallback.
If presenting from `localhost` on the laptop, pass
`--lan-url http://<laptop-LAN-IP>:8000` so the generated QR code uses the Wi-Fi
address.

### Access the demo from a phone when the server runs in WSL

Start the server with `--host 0.0.0.0` and
`--lan-url http://<Windows-Wi-Fi-IP>:8000`. Find the Windows Wi-Fi address
with `ipconfig` in PowerShell. `localhost` in a QR link points to the
device opening the link, so the phone needs the Windows Wi-Fi address.

If WSL uses NAT, first test the Windows Wi-Fi URL in the phone browser.
For NAT without an existing LAN forward, run these commands in an
administrator PowerShell on the laptop. Substitute the Windows Wi-Fi address
and the current WSL IPv4 address from `wsl -d Ubuntu hostname -I`.

```powershell
netsh interface portproxy add v4tov4 listenaddress=WINDOWS_WIFI_IP listenport=8000 connectaddress=WSL_IPV4 connectport=8000
New-NetFirewallRule -DisplayName "GrAIde demo 8000" -Direction Inbound -Action Allow -Protocol TCP -LocalAddress WINDOWS_WIFI_IP -LocalPort 8000 -RemoteAddress LocalSubnet
```

The NAT address may change when WSL restarts. Mirrored networking on
supported Windows 11 systems can also expose the server to the LAN. See
[Microsoft's WSL networking guide](https://learn.microsoft.com/windows/wsl/networking).

## Rehearsal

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
ID, receipt time, provenance, card type, and each side's path relative to the
photo root and SHA-256 digest. Use the [manifest schema](card-data-schema.md)
for dataset exports. Imported captures may have unknown physical and printed
card identity and no known PSA grade.

The [grading adapter](../../src/graide/app/grading.py) expects these shared entry
points. Adapt the calls in that module when the upstream interfaces land.

- `graide.preprocessing.preprocess_capture` receives the capture ID, output
  directory, a path for each side, and the selected raw-card or slab source.
  It returns `rectified_paths` keyed by side or `side_errors` with retake
  guidance. The app preprocesses before checking for model weights, so a
  checkpoint is only needed after both sides pass. See the
  [preprocessing runbook](card-preprocessing.md) for outputs and limitations.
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
