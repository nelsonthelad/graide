const scanPage = document.querySelector("#scan");
const statusLine = document.querySelector("#status");
const captureId = document.querySelector("#capture-id");
const scanErrors = document.querySelector("#scan-errors");
const pairing = document.querySelector("#pairing");
const phoneUrl = document.querySelector("#phone-url");
const localUpload = document.querySelector("#local-upload");
const form = document.querySelector("#photos");
const submit = document.querySelector("#submit-photos");
const uploadMessage = document.querySelector("#upload-message");
const results = document.querySelector("#results");
const scanPhotos = document.querySelector("#scan-photos");
const maxBytes = Number(scanPage.dataset.maxBytes);

const sideControls = new Map(
  Array.from(form.querySelectorAll("[data-side]"), (field) => [
    field.dataset.side,
    {
      file: null,
      url: null,
      image: field.querySelector("img"),
      placeholder: field.querySelector(".placeholder"),
      label: field.querySelector(".selection"),
      error: field.querySelector(".side-error"),
      inputs: field.querySelectorAll("input"),
      shareUrl: field.dataset.sharePreview,
      sharing: Promise.resolve(),
    },
  ]),
);

let currentScan;
let uploading = false;

function showText(element, message) {
  element.textContent = message;
  element.hidden = !message;
}

function updateSelection(control, file) {
  if (control.url) URL.revokeObjectURL(control.url);
  control.file = file;
  control.url = file ? URL.createObjectURL(file) : null;
  control.image.hidden = !file;
  if (file) {
    control.image.src = control.url;
    showText(control.label, file.name);
  } else {
    control.image.removeAttribute("src");
    showText(control.label, "");
  }
  showText(control.placeholder, file ? "" : "No photo selected");
  showText(control.error, "");
}

async function sharePreview(control, selection, attempt) {
  if (control.url !== selection) return;
  try {
    await control.image.decode();
  } catch {
    return;
  }
  if (control.url !== selection) return;

  const scale = Math.min(1, 1024 / Math.max(control.image.naturalWidth, control.image.naturalHeight));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(control.image.naturalWidth * scale));
  canvas.height = Math.max(1, Math.round(control.image.naturalHeight * scale));
  const context = canvas.getContext("2d", { alpha: false });
  if (!context) return;
  context.fillStyle = "white";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(control.image, 0, 0, canvas.width, canvas.height);
  const preview = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.8));
  if (!preview || control.url !== selection) return;

  const body = new FormData();
  body.set("attempt", attempt);
  body.set("preview", preview, "preview.jpg");
  const response = await fetch(control.shareUrl, { method: "POST", body });
  if (!response.ok && response.status !== 409) throw new Error("Preview unavailable");
}

for (const control of sideControls.values()) {
  for (const input of control.inputs) {
    input.addEventListener("change", () => {
      if (input.files.length) {
        updateSelection(control, input.files[0]);
        if (control.shareUrl && currentScan && control.file.size <= maxBytes) {
          const selection = control.url;
          const attempt = currentScan.attempt;
          control.sharing = control.sharing
            .then(() => sharePreview(control, selection, attempt))
            .catch(() => {
              if (control.url === selection && !uploading) {
                showText(control.error, "The laptop will show this photo after you upload both sides.");
              }
            });
        }
      }
      input.value = "";
    });
  }
  control.image.addEventListener("error", () => {
    control.image.hidden = true;
    showText(control.placeholder, "Preview unavailable");
  });
}

phoneUrl?.addEventListener("focus", () => phoneUrl.select());

function textElement(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

function sideName(side) {
  return side === "front" ? "Front" : "Back";
}

function renderResult(result) {
  const probabilities = document.querySelector("#probabilities");
  const criteria = document.querySelector("#criteria");
  const annotations = document.querySelector("#annotations");
  document.querySelector("#grade").textContent = result.grade;

  for (const { label, value } of result.probabilities) {
    const row = document.createElement("li");
    const meter = document.createElement("meter");
    meter.max = 1;
    meter.value = value;
    meter.setAttribute("aria-hidden", "true");
    row.append(textElement("span", label), meter, textElement("span", (value * 100).toFixed(1) + "%"));
    probabilities.append(row);
  }
  for (const explanation of result.criteria) {
    criteria.append(textElement("li", explanation));
  }
  criteria.hidden = result.criteria.length === 0;
  for (const { caption, url } of result.annotations) {
    const figure = document.createElement("figure");
    const image = document.createElement("img");
    image.alt = caption;
    image.src = url;
    figure.append(image, textElement("figcaption", caption));
    annotations.append(figure);
  }
  document.querySelector("#evidence").hidden = !criteria.children.length && !annotations.children.length;
  results.hidden = false;
}

function renderScan(scan) {
  const retake = scan.stage === "failed" && Object.keys(scan.side_errors).length > 0;
  const acceptingPhotos = scan.stage === "waiting" || retake;
  showText(statusLine, scan.message);
  showText(captureId, scan.capture_id ? "Saved capture " + scan.capture_id : "");
  form.hidden = !acceptingPhotos;
  if (pairing) pairing.hidden = !acceptingPhotos;
  if (localUpload) localUpload.hidden = !acceptingPhotos;
  if (scanPhotos) {
    scanPhotos.hidden = !Object.keys(scan.photos).length;
    for (const figure of scanPhotos.querySelectorAll("[data-photo-side]")) {
      const url = scan.photos[figure.dataset.photoSide];
      const image = figure.querySelector("img");
      if (url && image.getAttribute("src") !== url) image.src = url;
      image.hidden = !url;
      figure.querySelector(".placeholder").hidden = Boolean(url);
    }
  }

  if (retake && scan.attempt !== currentScan?.attempt) {
    const hasLocalPhotos = [...sideControls.values()].some((control) => control.file);
    if (localUpload && hasLocalPhotos) localUpload.open = true;
    showText(uploadMessage, "");
    for (const side of Object.keys(scan.side_errors)) {
      const control = sideControls.get(side);
      if (control) updateSelection(control, null);
    }
  }
  scanErrors.replaceChildren(
    ...Object.entries(scan.side_errors).map(([side, message]) =>
      textElement("li", sideName(side) + " · " + message),
    ),
  );
  scanErrors.hidden = !scanErrors.children.length;
  if (scan.result && results.hidden) renderResult(scan.result);
  currentScan = scan;
}

async function poll() {
  try {
    const response = await fetch(scanPage.dataset.status);
    if (response.status === 404) {
      form.hidden = true;
      if (localUpload) localUpload.hidden = true;
      if (pairing) pairing.hidden = true;
      showText(statusLine, "This scan has expired. Start a new scan on the laptop.");
      return;
    }
    if (!response.ok) throw new Error("Status unavailable");
    renderScan(await response.json());
  } catch {
    showText(statusLine, "Connection interrupted. Keep this page open while GrAIde reconnects.");
  }
  if (currentScan?.stage !== "complete") window.setTimeout(poll, 900);
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (uploading || !currentScan) return;
  const body = new FormData();
  body.set("attempt", currentScan.attempt);
  let valid = true;
  for (const [side, control] of sideControls) {
    const { file } = control;
    let error = "";
    if (!file) error = "Take or choose a photo.";
    else if (file.size > maxBytes) error = "Choose a photo that is 12 MiB or smaller.";
    showText(control.error, error);
    if (error) valid = false;
    else body.set(side, file);
  }
  if (!valid) return;

  uploading = true;
  submit.disabled = true;
  for (const control of sideControls.values()) {
    for (const input of control.inputs) input.disabled = true;
  }
  showText(uploadMessage, "Uploading both photos…");
  try {
    const response = await fetch(scanPage.dataset.upload, { method: "POST", body });
    const data = await response.json();
    for (const [side, message] of Object.entries(data.side_errors ?? {})) {
      showText(sideControls.get(side).error, message);
    }
    showText(uploadMessage, response.ok ? "Photos saved on the laptop." : data.message ?? "");
  } catch {
    showText(uploadMessage, "The upload was interrupted. Check Wi-Fi and try again.");
  } finally {
    uploading = false;
    submit.disabled = false;
    for (const control of sideControls.values()) {
      for (const input of control.inputs) input.disabled = false;
    }
  }
});

poll();
