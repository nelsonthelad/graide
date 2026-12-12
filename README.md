<!-- readme-gen:start:hero -->
<div align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&amp;color=0:102720,62:a00b25,100:c8102e&amp;height=92&amp;section=header" alt="" width="100%">
  <h1><img src="src/graide/app/static/graide-logo.png" alt="GrAIde" width="260"></h1>
  <p><strong>Estimate a Pokémon card's PSA grade from two photos.</strong></p>
</div>
<!-- readme-gen:end:hero -->

<!-- readme-gen:start:badges -->
<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-102720?style=flat-square&amp;logo=python&amp;logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/Grading-runs%20on%20CPU-c8102e?style=flat-square" alt="Grading runs on CPU">
</p>
<!-- readme-gen:end:badges -->

<p align="center">
  <a href="#install-and-run">Install and run</a> ·
  <a href="#scan-from-a-phone">Scan from a phone</a> ·
  <a href="#look-up-market-prices">Market prices</a> ·
  <a href="#troubleshooting">Troubleshooting</a>
</p>

GrAIde is a local, Pokédex-inspired scanner for Pokémon card collectors.
Use it to inspect a card's condition before deciding whether to submit it
for grading. Treat its estimate as a rough guide.
[See the bundled model's evaluation and limitations.](models/trained/README.md#grade-v3-results)

<!-- readme-gen:start:highlights -->
<table>
  <tr>
    <td width="50%" valign="top"><strong>Scan from your phone or computer</strong><br>Pair your phone with a QR code or upload both photos directly in your browser.</td>
    <td width="50%" valign="top"><strong>Inspect the grading evidence</strong><br>See how the model scored each grade and review available measurements and overlays.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><strong>Check market prices</strong><br>Use the suggested card name and collector number to look up raw and graded prices.</td>
    <td width="50%" valign="top"><strong>Keep a copy of the result</strong><br>Download a PDF with the estimate, grade probabilities, and available evidence.</td>
  </tr>
</table>
<!-- readme-gen:end:highlights -->

## Install and run

Use **macOS on Apple Silicon**, **Linux on x86-64**, or **Windows on x86-64
through WSL 2**. The app runs on your computer and opens in a browser. The
default model is bundled and runs on the CPU. You'll need internet access to
install the app and let the model download its feature-extraction weights on
first use.

<details>
<summary>Windows setup</summary>

Install Ubuntu under WSL 2 if you don't already have it. In an administrator
PowerShell window, run:

```powershell
wsl --install -d Ubuntu
```

Restart Windows if prompted, then open **Ubuntu** from the Start menu. Run the
remaining terminal commands inside Ubuntu. Keep your checkout in your Ubuntu
home directory and open the app in your usual Windows browser.
[Microsoft's WSL setup guide](https://learn.microsoft.com/windows/wsl/install)

</details>

1. Install **uv 0.10.12** if you don't already have it. Reopen your terminal
   if the installer asks you to.

   ```sh
   curl -LsSf https://astral.sh/uv/0.10.12/install.sh | sh
   uv --version
   ```

2. Get GrAIde and start it. If you already have a checkout, open a terminal
   there and start at `./graide build`.

   ```sh
   git clone https://github.com/nelsonthelad/graide.git
   cd graide
   ./graide build
   ./graide run
   ```

   The build installs Python 3.12 and the app's locked dependencies as needed.
   For later sessions, run `./graide run` from the same folder. Press
   **Ctrl+C** in the terminal to stop it.

3. Open [http://localhost:8000](http://localhost:8000) and select
   **Start a scan**.

## Grade a card

1. Choose **Raw** or **PSA slab**.
2. Add a distinct **Front** and **Back** photo of the same card. Use clear,
   upright photos with all four corners visible, even lighting, and a
   plain contrasting background. For slabs, include the whole holder.
   For the GrAIde tray, include the full light ring and both finger cutouts.
3. Select **Grade card**. If the app asks for a retake, replace the marked side.
4. Read the predicted grade, grade probabilities, and evidence. Select
   **Download results (PDF)** to keep a copy.

Use **JPEG or PNG**, up to **12 MiB and 25 megapixels per side**. If your phone
saves HEIC and the browser can't open it, export the photo as JPEG. You can use
the [optional camera holder](hardware/camera_holder/README.md) for repeatable
lighting and alignment.

To try a scan with the demo photos, download the [front](demo-photos/front.jpg)
and [back](demo-photos/back.jpg) and upload them together.

<!-- readme-gen:start:example -->
<details>
<summary>Try the bundled Riolu example</summary>

| Front | Back |
| :---: | :---: |
| <img src="src/graide/app/static/examples/riolu-front.jpg" alt="Front of a Riolu card in the GrAIde tray" width="220"> | <img src="src/graide/app/static/examples/riolu-back.jpg" alt="Back of the same card in the GrAIde tray" width="220"> |

To try this pair in the browser, download both photos, start a scan and
upload them as a **Raw** card. The example produces an estimated PSA 7
with the bundled checkpoint. [View screenshots of the scan, grading
evidence and PDF.](docs/demo/README.md)

</details>
<!-- readme-gen:end:example -->

## Scan from a phone

1. Connect the computer and phone to the same trusted Wi-Fi.
2. Select **Start a scan** in the computer's browser. Scan the QR code with
   the phone camera to open that scan.
3. Take or select both photos and tap **Upload both photos**. The result
   appears on the computer when grading finishes. Start a new scan and use
   its QR code for your next card.

The launcher normally detects the LAN address on macOS and native Linux.
If the QR code points to the wrong address, restart using the computer's
Wi-Fi IPv4 address in place of `192.168.1.25`:

```sh
./graide run --host 0.0.0.0 --port 8000 --lan-url http://192.168.1.25:8000
```

Try opening that address directly on the phone. If it fails, check the
computer's firewall and try a network that allows devices to reach one
another. On Windows with WSL, use the **Windows** Wi-Fi address and follow
the [WSL phone access steps](docs/design/demo.md#access-the-demo-from-a-phone-when-the-server-runs-in-wsl).

## Look up market prices

After grading, GrAIde tries to read the card's name and collector number.
Check the card and set that the lookup returns. If the match is wrong, edit
**Card name and number** and select **Look up prices** again.

Grading works without a pricing key. For live price lookups, get a
[PokeInvest API key](https://www.pokeinvest.io/data-api/free) and add this line
to a file named `.env` in the GrAIde folder. Restart the app after adding it.

```dotenv
POKEINVEST_API_KEY=your_key_here
```

GrAIde shows available prices in **USD** and can use
[saved or cached prices](data/prices/README.md) when available.

## Troubleshooting

| Problem | What to try |
|---|---|
| `uv` is missing or the wrong version | Install uv 0.10.12, reopen the terminal, and check `uv --version`. |
| The launcher says to build first | Run `./graide build` from the checkout. On Windows, use Ubuntu under WSL. |
| The first scan is stuck loading the model | Keep internet access available for the first weight download. If initialization fails, check your Torch cache permissions and use **Retry grading**. |
| Port 8000 is in use | Run `./graide run --port 8001` and open [http://localhost:8001](http://localhost:8001). |
| One side needs a retake | Keep the card flat and in focus. Leave space around the corners and move the light if glare hides an edge. |
| You only need desktop uploads | Use `./graide run --host 127.0.0.1` to listen on this computer only. |

Uploads and grading evidence stay on the computer running GrAIde, under
`data/raw/phone_photos/` and `data/interim/demo/`. Scan links and the results
page expire when the server stops, so download the PDF before quitting if
you want to keep the result.

### Grade from a terminal

After building, you can also grade a local photo pair without opening the browser:

```sh
./graide grade \
  --front src/graide/app/static/examples/riolu-front.jpg \
  --back src/graide/app/static/examples/riolu-back.jpg
```

Replace the two paths with your own images to grade another card. Use
`--source phone_slab` for a slab. The command prints the grade estimate
and saves grading artifacts under `results/predictions/cli/`.

## Technical documentation

- [System architecture and machine learning methods](docs/architecture.md)
- [Dataset and training reproduction](docs/reproduction.md)
- [Evaluation results and limitations](docs/results/README.md)

<!-- readme-gen:start:footer -->
<div align="center">
  <p>COMP3106A · Fall 2026 · Eric Heynings, Nelson Daniels, and Zach Duaibes</p>
  <img src="https://capsule-render.vercel.app/api?type=waving&amp;color=0:102720,62:a00b25,100:c8102e&amp;height=76&amp;section=footer" alt="" width="100%">
</div>
<!-- readme-gen:end:footer -->
