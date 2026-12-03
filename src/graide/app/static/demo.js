const scanPage = document.querySelector("#scan");
const isPhone = scanPage.dataset.phone === "true";
const banner = document.querySelector("#scan-status");
const statusTitle = document.querySelector("#status-title");
const statusLine = document.querySelector("#status");
const captureId = document.querySelector("#capture-id");
const scanErrors = document.querySelector("#scan-errors");
const connection = document.querySelector("#connection");
const connectionLabel = document.querySelector("#connection-label");
const waitingTools = document.querySelector("#waiting-tools");
const phoneUrl = document.querySelector("#phone-url");
const copyPhoneUrl = document.querySelector("#copy-phone-url");
const choosePair = document.querySelector("#choose-pair");
const chooseError = document.querySelector("#choose-error");
const dropPhotos = document.querySelector("#drop-photos");
const footer = document.querySelector("#scan-footer");
const desktopGrade = document.querySelector("#desktop-grade");
const gradeMessage = document.querySelector("#grade-message");
const cardNameField = document.querySelector("#card-name-field");
const cardName = document.querySelector("#card-name");
const cardNameError = document.querySelector("#card-name-error");
const nextCard = document.querySelector("#next-card");
const nextCardError = document.querySelector("#next-card-error");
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
let choosingOnDesktop = false;
let requestedGrade;
let sendingGrade = false;

function showText(element, message) {
  if (element.textContent !== message) element.textContent = message;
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

copyPhoneUrl?.addEventListener("click", async () => {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(phoneUrl.value);
      copyPhoneUrl.textContent = "Copied";
      return;
    } catch {
      // Fall back to selecting the link on LAN browsers.
    }
  }
  phoneUrl.select();
  copyPhoneUrl.textContent = document.execCommand("copy") ? "Copied" : "Copy";
});

function chooseDesktopPhotos(files) {
  if (!files.length || uploading) return;
  if (files.length > sideControls.size) {
    showText(chooseError, "Choose up to two photos.");
    return;
  }
  showText(chooseError, "");
  const controls = [...sideControls.values()];
  const first = files.length === 1 && controls[0].file && !controls[1].file ? 1 : 0;
  [...files].forEach((file, index) => updateSelection(controls[first + index], file));
  choosingOnDesktop = true;
  if (currentScan) renderScan(currentScan);
}

choosePair?.addEventListener("change", () => {
  chooseDesktopPhotos(choosePair.files);
  choosePair.value = "";
});
dropPhotos?.addEventListener("dragover", (event) => {
  event.preventDefault();
  dropPhotos.classList.add("dragging");
});
dropPhotos?.addEventListener("dragleave", () => dropPhotos.classList.remove("dragging"));
dropPhotos?.addEventListener("drop", (event) => {
  event.preventDefault();
  dropPhotos.classList.remove("dragging");
  chooseDesktopPhotos(event.dataTransfer.files);
});

desktopGrade?.addEventListener("click", async () => {
  sendingGrade = true;
  desktopGrade.disabled = true;
  showText(gradeMessage, "");
  try {
    const body = new FormData();
    body.set("attempt", currentScan.attempt);
    if (cardName) {
      body.set("card_name", cardName.value.trim());
      showText(cardNameError, "");
    }
    const response = await fetch(scanPage.dataset.grade, { method: "POST", body });
    if (!response.ok) {
      const data = await response.json();
      if (data.name_error && cardNameError) showText(cardNameError, data.name_error);
      else showText(gradeMessage, data.message || "Check that both photos are ready and try again.");
    } else if (currentScan.stage === "waiting" || Object.keys(currentScan.side_errors).length) {
      showText(gradeMessage, "Requested both original photos from the phone.");
    }
  } catch {
    showText(gradeMessage, "Could not reach the laptop. Try again.");
  } finally {
    sendingGrade = false;
  }
});

cardName?.addEventListener("input", () => showText(cardNameError, ""));

nextCard?.addEventListener("click", async () => {
  const attempt = currentScan.attempt;
  const body = new FormData();
  body.set("attempt", attempt);
  nextCard.disabled = true;
  showText(nextCardError, "");
  try {
    const response = await fetch(scanPage.dataset.next, { method: "POST", body });
    if (!response.ok && response.status !== 409) throw new Error("Could not advance");
  } catch {
    if (currentScan.attempt === attempt) {
      showText(nextCardError, "Could not start the next card. Try again.");
      nextCard.disabled = false;
    }
  }
});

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
  if (cardName && currentScan && scan.attempt !== currentScan.attempt) {
    choosingOnDesktop = false;
    cardName.value = "";
    for (const control of sideControls.values()) updateSelection(control, null);
    showText(cardNameError, "");
    showText(nextCardError, "");
    showText(uploadMessage, "");
    if (chooseError) showText(chooseError, "");
    if (gradeMessage) showText(gradeMessage, "");
    nextCard.disabled = false;
    window.scrollTo(0, 0);
  }
  const retake = scan.stage === "failed" && Object.keys(scan.side_errors).length > 0;
  const acceptingPhotos = scan.stage === "waiting" || retake;
  const waitingForPhone = !isPhone && scan.stage === "waiting" && !choosingOnDesktop;
  const phonePaired = scan.phone_connected;
  const saved = scan.capture_id;
  const collected = scan.stage === "saved";
  const showRetry = scan.stage === "failed" && saved && !retake;
  const showPhoneGrade = phonePaired && acceptingPhotos && !choosingOnDesktop;
  banner.dataset.tone = scan.stage === "failed" ? "warning"
    : scan.stage === "complete" || collected || (scan.stage === "waiting" && phonePaired) ? "connected"
    : scan.stage === "waiting" ? "waiting" : "working";
  showText(statusTitle, scan.error_title || (showRetry ? "Grading unavailable" : ""));
  showText(statusLine, waitingForPhone
    ? phonePaired ? "Phone connected. Take the front and back photos." : "Waiting for your phone to connect"
    : scan.message);
  const folder = scan.saved_folder;
  showText(captureId, folder ? `Saved in ${folder}/` : saved ? `Capture ${saved.slice(0, 8)}…${saved.slice(-5)} saved` : "");
  captureId.title = folder || saved || "";
  footer.hidden = !(saved || showPhoneGrade);
  footer.classList.toggle("centered", !saved);
  form.hidden = !acceptingPhotos || (!isPhone && !choosingOnDesktop);
  if (cardNameField) {
    cardNameField.hidden = !acceptingPhotos;
    nextCard.hidden = !collected;
  }
  if (connection) {
    connection.classList.toggle("connected", phonePaired);
    showText(connectionLabel, phonePaired ? "Phone connected" : "No phone connected");
    waitingTools.hidden = !acceptingPhotos || (phonePaired && !choosingOnDesktop);
    desktopGrade.hidden = !(showRetry || showPhoneGrade);
    desktopGrade.disabled = sendingGrade || (!showRetry && !scan.phone_grade_ready);
    desktopGrade.textContent = cardName ? "Save card" : showRetry ? "Retry grading" : "Grade card";
    if (!acceptingPhotos) showText(gradeMessage, "");
  }
  if (scanPhotos) {
    scanPhotos.hidden = isPhone ? !collected : !(phonePaired || saved || Object.keys(scan.photos).length);
    for (const figure of scanPhotos.querySelectorAll("[data-photo-side]")) {
      const url = scan.photos[figure.dataset.photoSide];
      const image = figure.querySelector("img");
      if (url && image.getAttribute("src") !== url) image.src = url;
      image.hidden = !url;
      figure.querySelector(".live-placeholder").hidden = Boolean(url);
      figure.querySelector("figcaption").hidden = !url;
      figure.classList.toggle("has-photo", Boolean(url));
    }
  }

  if (retake && scan.attempt !== currentScan?.attempt) {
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
  if (scan.result && results?.hidden) renderResult(scan.result);
  if (scan.stage !== currentScan?.stage
      && (collected || (!isPhone && !acceptingPhotos
          && (scan.stage === "complete" || scan.stage === "failed")))) {
    window.scrollTo(0, 0);
  }
  currentScan = scan;
  if (isPhone && acceptingPhotos && scan.grade_request && scan.grade_request !== requestedGrade) {
    requestedGrade = scan.grade_request;
    if (cardName && scan.requested_card_name) cardName.value = scan.requested_card_name;
    form.requestSubmit();
  }
}

async function poll() {
  try {
    const response = await fetch(scanPage.dataset.status);
    if (response.status === 404) {
      form.hidden = true;
      if (waitingTools) waitingTools.hidden = true;
      if (scanPhotos) scanPhotos.hidden = true;
      if (cardNameField) cardNameField.hidden = true;
      footer.hidden = true;
      showText(statusTitle, "");
      banner.dataset.tone = "warning";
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
  const attempt = currentScan.attempt;
  body.set("attempt", attempt);
  let valid = true;
  if (cardName) {
    const name = cardName.value.trim();
    showText(cardNameError, name ? "" : "Enter a card name.");
    if (!name) valid = false;
    body.set("card_name", name);
  }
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
    if (cardName && currentScan.attempt !== attempt) return;
    if (cardNameError && data.name_error) showText(cardNameError, data.name_error);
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
