const scanPage = document.querySelector("#scan");
const isPhone = scanPage.dataset.phone === "true";
const banner = document.querySelector("#scan-status");
const scanAnimation = document.querySelector("#scan-animation");
const gradingProgress = document.querySelector("#grading-progress");
const gradingStages = new Map([
  ["saving", "Saving photos"],
  ["queued", "Waiting to grade"],
  ["preprocessing", "Preparing both sides"],
  ["checkpoint", "Loading the model"],
  ["grading", "Evaluating the card"],
  ["complete", "Grading complete"],
]);
const stageOrder = Array.from(gradingStages.keys());
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const statusTitle = document.querySelector("#status-title");
const statusLine = document.querySelector("#status");
const captureId = document.querySelector("#capture-id");
const scanErrors = document.querySelector("#scan-errors");
const connection = document.querySelector("#connection");
const connectionLabel = document.querySelector("#connection-label");
const waitingTools = document.querySelector("#waiting-tools");
const phoneUrl = document.querySelector("#phone-url");
const copyPhoneUrl = document.querySelector("#copy-phone-url");
const copyPhoneMessage = document.querySelector("#copy-phone-message");
const phoneLive = document.querySelector("#phone-live");
const phoneLiveLabel = document.querySelector("#phone-live-label");
const photoSourceNote = document.querySelector("#photo-source-note");
const choosePair = document.querySelector("#choose-pair");
const chooseError = document.querySelector("#choose-error");
const dropPhotos = document.querySelector("#drop-photos");
const footer = document.querySelector("#scan-footer");
const desktopGrade = document.querySelector("#desktop-grade");
const gradeMessage = document.querySelector("#grade-message");
const form = document.querySelector("#photos");
const sourceSegments = form.querySelectorAll("[data-source]");
const submit = document.querySelector("#submit-photos");
const uploadMessage = document.querySelector("#upload-message");
const results = document.querySelector("#results");
const debugPanel = document.querySelector("#debug-panel");
const debugIssue = document.querySelector("#debug-issue");
const debugPreset = document.querySelector("#debug-preset");
const maxBytes = Number(scanPage.dataset.maxBytes);

const sideControls = new Map(
  Array.from(form.querySelectorAll("[data-side]"), (field) => [
    field.dataset.side,
    {
      file: null,
      url: null,
      phoneUrl: null,
      removedUrl: null,
      image: field.querySelector("img"),
      placeholder: field.querySelector(".placeholder"),
      placeholderLabel: field.querySelector(".placeholder-label"),
      label: field.querySelector(".selection"),
      error: field.querySelector(".side-error"),
      inputs: field.querySelectorAll("input"),
      picker: field.querySelector("[data-pick]"),
      actions: field.querySelector(".slot-actions"),
      shareUrl: field.dataset.sharePreview,
      sharing: Promise.resolve(),
    },
  ]),
);

let currentScan;
let uploading = false;
let desktopSourceSelected = false;
let requestedGrade;
let sendingGrade = false;
let requestingPreset = false;

function showText(element, message) {
  if (element.textContent !== message) element.textContent = message;
  element.hidden = !message;
}

function updateSelection(control, file) {
  if (control.url) URL.revokeObjectURL(control.url);
  control.file = file;
  control.url = file ? URL.createObjectURL(file) : null;
  if (isPhone) {
    renderPhoto(control, control.url);
    showText(control.label, file?.name ?? "");
  }
  showText(control.error, "");
}

function renderPhoto(control, url) {
  if (control.image.getAttribute("src") === url) return;
  if (url) control.image.src = url;
  else control.image.removeAttribute("src");
  control.image.hidden = !url;
  control.placeholder.hidden = Boolean(url);
  control.placeholderLabel.textContent = "No photo selected";
}

function availablePhonePhoto(scan, side, control) {
  const url = scan?.photos[side];
  if (!url || url === control.removedUrl) return null;
  const rejectedCapture = scan.side_errors[side] && scan.capture_id && url.endsWith(`/${scan.capture_id}`);
  return rejectedCapture ? null : url;
}

function usesPhoneOriginals(scan, count) {
  return count === sideControls.size && scan.phone_grade_ready && !desktopSourceSelected;
}

function renderDesktopSlots(scan = currentScan) {
  const busy = uploading || sendingGrade || requestingPreset;
  let ready = Boolean(scan);
  let remoteCount = 0;
  const received = [];
  for (const [side, control] of sideControls) {
    control.phoneUrl = scan?.photos[side] ?? control.phoneUrl;
    const phonePhoto = availablePhonePhoto(scan, side, control);
    if (phonePhoto && scan.phone_connected) received.push(sideName(side));
    if (!control.file && phonePhoto) remoteCount += 1;
    const photo = control.url || phonePhoto;
    renderPhoto(control, photo);
    control.picker.hidden = Boolean(photo);
    control.actions.hidden = !photo;
    for (const button of [control.picker, ...control.actions.querySelectorAll("button")]) {
      button.disabled = busy;
    }
    ready = ready && Boolean(photo);
  }
  submit.disabled = !ready || busy;
  choosePair.disabled = busy;
  for (const segment of sourceSegments) segment.disabled = busy;
  showText(photoSourceNote, ready && remoteCount
    ? (usesPhoneOriginals(scan, remoteCount)
        ? "Uses your phone’s card type."
        : "Uses phone previews.")
    : "");
  if (phoneLive.dataset.state !== "reconnecting") {
    phoneLive.dataset.state = scan?.phone_connected ? "connected" : "waiting";
    showText(phoneLiveLabel, received.length === 2 ? "Front & back received" : received.length
      ? `${received[0]} received`
      : scan?.phone_connected ? "Phone connected" : "Waiting for phone…");
  }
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
        if (!isPhone) {
          const wasChoosing = document.activeElement === control.picker;
          renderDesktopSlots();
          if (wasChoosing) control.actions.querySelector("[data-replace]").focus();
        }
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
    control.placeholderLabel.textContent = "Preview unavailable";
    control.placeholder.hidden = false;
  });
  if (control.picker) {
    const replace = control.actions.querySelector("[data-replace]");
    for (const button of [control.picker, replace]) {
      button.addEventListener("click", () => control.inputs[0].click());
    }
    control.actions.querySelector("[data-remove]").addEventListener("click", () => {
      control.removedUrl = control.phoneUrl;
      for (const input of control.inputs) input.value = "";
      updateSelection(control, null);
      showText(uploadMessage, "");
      showText(gradeMessage, "");
      renderDesktopSlots();
      control.picker.focus();
    });
  }
}

for (const segment of sourceSegments) {
  segment.addEventListener("click", () => {
    desktopSourceSelected = true;
    form.elements.source.value = segment.dataset.source;
    for (const option of sourceSegments) option.setAttribute("aria-pressed", String(option === segment));
    renderDesktopSlots();
  });
}

phoneUrl?.addEventListener("focus", () => phoneUrl.select());

copyPhoneUrl?.addEventListener("click", async () => {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(phoneUrl.value);
      copyPhoneUrl.textContent = "Copied";
      showText(copyPhoneMessage, "Phone link copied.");
      return;
    } catch {
      // Fall back to selecting the link on LAN browsers.
    }
  }
  phoneUrl.select();
  const copied = document.execCommand("copy");
  copyPhoneUrl.textContent = copied ? "Copied" : "Copy failed";
  showText(copyPhoneMessage, copied ? "Phone link copied." : "Could not copy the phone link. Scan the QR code instead.");
  copyPhoneUrl.focus();
});

function chooseDesktopPhotos(files) {
  if (!files.length || uploading || sendingGrade || requestingPreset) return;
  if (files.length > sideControls.size) {
    showText(chooseError, "Choose up to two photos.");
    return;
  }
  showText(chooseError, "");
  const controls = [...sideControls.values()];
  const frontReady = controls[0].file || availablePhonePhoto(currentScan, "front", controls[0]);
  const backReady = controls[1].file || availablePhonePhoto(currentScan, "back", controls[1]);
  const first = files.length === 1 && frontReady && !backReady ? 1 : 0;
  [...files].forEach((file, index) => updateSelection(controls[first + index], file));
  renderDesktopSlots();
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

async function requestDesktopGrade(message) {
  sendingGrade = true;
  desktopGrade.disabled = true;
  renderDesktopSlots();
  showText(message, "");
  try {
    const response = await fetch(scanPage.dataset.grade, { method: "POST" });
    if (!response.ok) {
      showText(message, "Check that both photos are ready and try again.");
    } else if (currentScan.stage === "waiting" || Object.keys(currentScan.side_errors).length) {
      showText(message, "Requested both original photos from the phone.");
    }
  } catch {
    showText(message, "Could not reach the laptop. Try again.");
  } finally {
    sendingGrade = false;
    renderDesktopSlots();
  }
}
desktopGrade?.addEventListener("click", () => requestDesktopGrade(gradeMessage));

debugPreset?.addEventListener("click", async () => {
  if (!currentScan || uploading || requestingPreset) return;
  requestingPreset = true;
  debugPreset.disabled = true;
  showText(debugIssue, "");
  let accepted = false;
  try {
    const body = new FormData();
    body.set("attempt", currentScan.attempt);
    const response = await fetch(debugPreset.dataset.url, { method: "POST", body });
    accepted = response.ok;
    if (!accepted) {
      const message = response.status === 404
        ? "This scan has expired. Start a new scan to try the preset."
        : (await response.json()).message;
      showText(debugIssue, message);
    }
  } catch {
    showText(debugIssue, "Could not start the preset scan. Check the connection and retry.");
  } finally {
    requestingPreset = false;
    if (!accepted) renderScan(currentScan);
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

function startDiagnostics(panel) {
  const connectionNotice = panel.querySelector("#debug-connection");
  const timeline = panel.querySelector("#debug-events");
  const gallery = panel.querySelector("#debug-images");
  let previousEvents;
  let previousImages;

  async function refresh() {
    try {
      const response = await fetch(panel.dataset.url);
      if (response.status === 404) {
        showText(connectionNotice, "This scan has expired. The last diagnostics are shown below.");
        return;
      }
      if (!response.ok) throw new Error("Diagnostics unavailable");
      const { events, images, complete } = await response.json();
      showText(connectionNotice, "");

      const eventSnapshot = JSON.stringify(events);
      if (eventSnapshot !== previousEvents) {
        timeline.replaceChildren(...events.slice().reverse().map((event) => {
          const row = document.createElement("li");
          row.dataset.error = event.error;
          const side = event.side ? ` · ${sideName(event.side)}` : "";
          const label = `Attempt ${event.attempt} · ${event.step}${side}`;
          row.append(textElement("strong", label), textElement("span", event.message));
          return row;
        }));
        previousEvents = eventSnapshot;
      }

      const imageSnapshot = JSON.stringify(images);
      if (imageSnapshot !== previousImages) {
        gallery.replaceChildren(...["front", "back"].filter((side) => images[side]?.length).map((side) => {
          const group = document.createElement("section");
          const figures = document.createElement("div");
          figures.className = "debug-figures";
          for (const { label, url } of images[side]) {
            const image = document.createElement("img");
            image.src = url;
            image.alt = `${sideName(side)} · ${label}`;
            const figure = document.createElement("figure");
            const caption = textElement("figcaption", label);
            image.addEventListener("error", () => {
              image.hidden = true;
              caption.textContent = `${label} unavailable`;
            });
            figure.append(image, caption);
            figures.append(figure);
          }
          group.append(textElement("h3", sideName(side)), figures);
          return group;
        }));
        gallery.hidden = !gallery.children.length;
        previousImages = imageSnapshot;
      }
      if (complete) return;
    } catch {
      showText(connectionNotice, "Connection interrupted. The last diagnostics are shown below.");
    }
    window.setTimeout(refresh, 900);
  }

  refresh();
}

function probabilityReadout(value, delay = 0, meter = null) {
  const percent = (fraction) => (fraction * 100).toFixed(1) + "%";
  const readout = document.createElement("span");
  const finalText = textElement("span", percent(value));
  finalText.className = "sr-only";
  const digits = document.createElement("span");
  digits.setAttribute("aria-hidden", "true");
  readout.append(finalText, digits);

  function display(fraction) {
    digits.textContent = percent(fraction);
    if (meter) meter.value = fraction;
  }
  if (reducedMotion.matches || document.hidden) {
    display(value);
  } else {
    display(0);
    const start = performance.now() + delay;
    function tick(now) {
      const elapsed = Math.max(0, now - start);
      const progress = reducedMotion.matches ? 1 : Math.min(1, elapsed / 650);
      display(value * (1 - (1 - progress) ** 3));
      if (progress < 1) requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  }
  return readout;
}

function appendFinding(section, finding) {
  const paragraph = document.createElement("p");
  const parts = finding.split(/(\b\d+\/\d+\b|\b\d+(?:\.\d+)?%|\bPSA \d+(?:\.\d+)?\b)/g);
  for (const [index, part] of parts.entries()) {
    // Keep measurements alongside their original interpretation and caveats.
    paragraph.append(index % 2 === 1 ? textElement("strong", part) : part);
  }
  section.append(paragraph);
}

function renderCriteria(criteria, explanations) {
  const notes = document.querySelector("#evidence-notes");
  const sections = new Map();
  for (const line of explanations) {
    const match = /^(Centering|Corners|Edges|Surface)(?:, (front|back))?:\s*(.+)$/i.exec(line);
    const methodPrefix = "How the grade was estimated:";
    const method = line.startsWith(methodPrefix);
    const container = match ? criteria : notes;
    let heading = method ? methodPrefix.slice(0, -1) : "Other observations";
    let finding = method ? line.slice(methodPrefix.length).trim() : line;
    if (match) {
      const [, criterion, side, description] = match;
      heading = side ? sideName(side.toLowerCase()) + " " + criterion.toLowerCase()
        : criterion.charAt(0).toUpperCase() + criterion.slice(1).toLowerCase();
      finding = description;
    }

    if (!sections.has(heading)) {
      const section = document.createElement("section");
      section.append(textElement("h4", heading));
      sections.set(heading, section);
      container.append(section);
      container.hidden = false;
    }
    const section = sections.get(heading);
    const borders = match?.[1].toLowerCase() === "centering" &&
      /^(\d+\/\d+) left-right and (\d+\/\d+) top-bottom, (.+)$/.exec(finding);
    if (borders) {
      const ratios = document.createElement("dl");
      ratios.className = "border-ratios";
      for (const [axis, value] of [["Left–right", borders[1]], ["Top–bottom", borders[2]]]) {
        const group = document.createElement("div");
        group.append(textElement("dt", axis), textElement("dd", value));
        ratios.append(group);
      }
      section.append(ratios);
      finding = borders[3];
    }
    appendFinding(section, finding.charAt(0).toUpperCase() + finding.slice(1));
  }
}

function renderCardStats(stats) {
  function setStat(name, fraction, description) {
    const row = document.querySelector(`[data-card-stat="${name}"]`);
    row.querySelector(".stat-reading").textContent = description;
    row.querySelectorAll(".dex-blocks i").forEach((segment, index) => {
      const fill = Math.max(0, Math.min(1, fraction * 10 - index));
      segment.style.setProperty("--segment-fill", `${fill * 100}%`);
    });
  }

  function showWhitening(name, whitening) {
    const clear = 1 - whitening;
    setStat(name, clear, `${(clear * 100).toFixed(1)}% without pale spots in checked areas`);
  }

  if (Number.isFinite(stats.centering_cap)) {
    const grade = stats.centering_cap === 6 ? "6 or below" : stats.centering_cap;
    setStat("centering", stats.centering_cap / 10, `Centering limit · PSA ${grade}`);
  }
  if (Number.isFinite(stats.weakest_corner)) {
    setStat("corners", stats.weakest_corner / 10, `Weakest corner estimate · PSA ${stats.weakest_corner.toFixed(1)}`);
  } else if (Number.isFinite(stats.corner_whitening)) {
    showWhitening("corners", stats.corner_whitening);
  }
  if (Number.isFinite(stats.edge_whitening)) showWhitening("edges", stats.edge_whitening);
}

function renderResult(result) {
  const probabilities = document.querySelector("#probabilities");
  const criteria = document.querySelector("#criteria");
  const annotations = document.querySelector("#annotations");
  const ranked = [...result.probabilities].sort((a, b) => b.value - a.value);
  const predicted = ranked.find((item) => item.label === result.grade);
  const runnerUp = ranked.find((item) => item.label !== result.grade);
  const grade = document.querySelector("#grade");
  grade.textContent = `PSA ${result.grade}`;
  if (result.grade === "9") grade.append(" ", textElement("small", "Mint"));
  document.querySelector("#grade-probability").append(probabilityReadout(predicted.value));
  document.querySelector("#next-grade").append(`PSA ${runnerUp.label} · `, probabilityReadout(runnerUp.value));

  for (const [index, { label, value }] of result.probabilities.entries()) {
    const row = document.createElement("li");
    row.classList.toggle("predicted", label === result.grade);
    const meter = document.createElement("meter");
    meter.max = 1;
    meter.setAttribute("aria-hidden", "true");
    row.append(textElement("span", label), meter, probabilityReadout(value, index * 80, meter));
    probabilities.append(row);
  }
  renderCardStats(result.card_stats ?? {});
  renderCriteria(criteria, result.criteria);
  annotations.hidden = !result.annotations.length;
  for (const { caption, url } of result.annotations) {
    const figure = document.createElement("figure");
    const image = document.createElement("img");
    image.alt = caption;
    image.src = url;
    const fullSize = textElement("a", "View full-size evidence");
    fullSize.className = "evidence-link";
    fullSize.href = url;
    fullSize.target = "_blank";
    fullSize.rel = "noopener";
    fullSize.setAttribute("aria-label", `View full-size evidence: ${caption} (opens in a new tab)`);
    figure.append(image, textElement("figcaption", caption), fullSize);
    annotations.append(figure);
  }
  document.querySelector("#evidence").hidden = !result.criteria.length && !annotations.children.length;
  results.hidden = false;
  if (scanPage.dataset.identify) identifyCard();
}

function renderScan(scan) {
  const stage = gradingStages.get(scan.stage);
  const complete = scan.stage === "complete";
  scanAnimation.hidden = !stage || complete;
  gradingProgress.hidden = !stage;
  if (stage) {
    gradingProgress.value = stageOrder.indexOf(scan.stage) + 1;
    gradingProgress.setAttribute("aria-valuetext", stage);
  }
  document.querySelector("#scan-heading").textContent = complete ? "Grade report" : "Scan your card";
  banner.hidden = scan.stage === "waiting";
  const retake = scan.stage === "failed" && Object.keys(scan.side_errors).length > 0;
  const acceptingPhotos = scan.stage === "waiting" || retake;
  if (debugPreset) debugPreset.disabled = !acceptingPhotos || uploading || requestingPreset;
  const phonePaired = scan.phone_connected;
  const saved = scan.capture_id;
  const showRetry = scan.stage === "failed" && saved && !retake;
  banner.dataset.tone = scan.stage === "failed" ? "warning"
    : scan.stage === "complete" ? "connected"
    : scan.stage === "waiting" ? "waiting" : "working";
  showText(statusTitle, scan.error_title || (showRetry ? "Grading unavailable" : (stage && !complete ? stage : "")));
  showText(statusLine, scan.message);
  showText(captureId, saved ? `Capture ${saved.slice(0, 8)}…${saved.slice(-5)} saved` : "");
  captureId.title = saved || "";
  footer.hidden = !saved;
  footer.classList.toggle("centered", !saved);
  form.hidden = !acceptingPhotos;
  if (connection) {
    connection.classList.toggle("connected", phonePaired);
    showText(connectionLabel, phonePaired ? "Phone: on" : "Phone: off");
  }
  if (!isPhone) {
    waitingTools.hidden = !acceptingPhotos;
    phoneLive.hidden = !acceptingPhotos;
    desktopGrade.hidden = !showRetry;
    desktopGrade.disabled = sendingGrade;
    if (showRetry) desktopGrade.textContent = "Retry grading";
    if (!acceptingPhotos || (currentScan?.phone_connected && !phonePaired)) {
      showText(gradeMessage, "");
    }
  }
  if (retake && scan.attempt !== currentScan?.attempt) {
    showText(uploadMessage, "");
    for (const side of Object.keys(scan.side_errors)) {
      const control = sideControls.get(side);
      if (control) updateSelection(control, null);
    }
  }
  if (!isPhone && acceptingPhotos) renderDesktopSlots(scan);
  scanErrors.replaceChildren(
    ...Object.entries(scan.side_errors).map(([side, message]) =>
      textElement("li", sideName(side) + " · " + message),
    ),
  );
  scanErrors.hidden = !scanErrors.children.length;
  if (scan.result && results.hidden) renderResult(scan.result);
  if (!isPhone && !acceptingPhotos && scan.stage !== currentScan?.stage
      && (scan.stage === "complete" || scan.stage === "failed")) {
    window.scrollTo(0, 0);
  }
  currentScan = scan;
  if (isPhone && acceptingPhotos && scan.grade_request && scan.grade_request !== requestedGrade) {
    requestedGrade = scan.grade_request;
    form.requestSubmit();
  }
}

async function poll() {
  try {
    const response = await fetch(scanPage.dataset.status);
    if (response.status === 404) {
      scanAnimation.hidden = true;
      gradingProgress.hidden = true;
      banner.hidden = false;
      form.hidden = true;
      if (debugPreset) debugPreset.disabled = true;
      if (waitingTools) waitingTools.hidden = true;
      if (phoneLive) phoneLive.hidden = true;
      footer.hidden = true;
      showText(statusTitle, "");
      banner.dataset.tone = "warning";
      showText(statusLine, "This scan has expired. Start a new scan on the laptop.");
      return;
    }
    if (!response.ok) throw new Error("Status unavailable");
    const scan = await response.json();
    if (phoneLive?.dataset.state === "reconnecting") phoneLive.dataset.state = "waiting";
    renderScan(scan);
  } catch {
    scanAnimation.hidden = true;
    gradingProgress.hidden = true;
    showText(statusTitle, "");
    banner.hidden = !isPhone;
    if (isPhone) {
      showText(statusLine, "Reconnecting…");
    } else {
      phoneLive.dataset.state = "reconnecting";
      phoneLive.hidden = false;
      showText(phoneLiveLabel, "Reconnecting to GrAIde");
    }
  }
  if (currentScan?.stage !== "complete") window.setTimeout(poll, 900);
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (uploading || sendingGrade || requestingPreset || !currentScan) return;
  if (!isPhone && submit.disabled) return;
  const phonePhotos = new Map();
  if (!isPhone) {
    for (const [side, control] of sideControls) {
      const url = availablePhonePhoto(currentScan, side, control);
      if (!control.file && url) phonePhotos.set(side, url);
    }
    if (usesPhoneOriginals(currentScan, phonePhotos.size)) {
      await requestDesktopGrade(uploadMessage);
      return;
    }
  }
  const body = new FormData();
  body.set("attempt", currentScan.attempt);
  body.set("source", form.elements.source.value);
  let valid = true;
  const validationIssues = [];
  for (const [side, control] of sideControls) {
    const { file } = control;
    let error = "";
    if (!file && !phonePhotos.has(side)) error = "Take or choose a photo.";
    else if (file?.size > maxBytes) error = "Choose a photo that is 12 MiB or smaller.";
    showText(control.error, error);
    if (error) {
      valid = false;
      if (debugIssue) validationIssues.push(`${sideName(side)} · ${error}`);
    }
    else if (file) body.set(side, file);
  }
  if (debugIssue) showText(debugIssue, validationIssues.join(" "));
  if (!valid) return;

  uploading = true;
  if (debugPreset) debugPreset.disabled = true;
  submit.disabled = true;
  if (!isPhone) renderDesktopSlots();
  for (const control of sideControls.values()) {
    for (const input of control.inputs) input.disabled = true;
  }
  showText(uploadMessage, "Uploading both photos…");
  try {
    // The existing phone request submits its own pair. Mixed pairs use the available phone preview.
    for (const [side, url] of phonePhotos) {
      const response = await fetch(url);
      if (!response.ok) {
        showText(sideControls.get(side).error, "This phone photo is no longer available. Retake it or choose a file.");
        showText(uploadMessage, "");
        return;
      }
      const photo = await response.blob();
      body.set(side, photo, `${side}.${photo.type === "image/png" ? "png" : "jpg"}`);
    }
    const response = await fetch(scanPage.dataset.upload, { method: "POST", body });
    const data = await response.json();
    for (const [side, message] of Object.entries(data.side_errors ?? {})) {
      showText(sideControls.get(side).error, message);
    }
    showText(uploadMessage, response.ok ? "Photos saved on the laptop." : data.message ?? "");
  } catch {
    showText(uploadMessage, "The upload was interrupted. Check Wi-Fi and try again.");
    if (debugIssue) showText(debugIssue, "Photo upload interrupted. Check Wi-Fi and try again.");
  } finally {
    uploading = false;
    submit.disabled = false;
    for (const control of sideControls.values()) {
      for (const input of control.inputs) input.disabled = false;
    }
    if (!isPhone) renderDesktopSlots();
  }
});


const priceForm = document.querySelector("#price-form");
const priceMessage = document.querySelector("#price-message");
const priceInput = document.querySelector("#price-card");
const priceResult = document.querySelector("#price-result");
let priceRequest = 0;

function money(value) {
  return value == null ? "No recent sales" : "$" + value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function priceRow(label, entry, highlight) {
  const row = document.createElement("tr");
  if (highlight) row.className = "predicted";
  const sales = entry && entry.sales ? `${entry.sales}${entry.window_days ? ` in ${entry.window_days} days` : ""}` : "";
  row.append(textElement("th", label), textElement("td", money(entry ? entry.median_usd : null)), textElement("td", sales));
  row.firstChild.scope = "row";
  return row;
}

function renderPrices(summary) {
  const rows = document.querySelector("#price-rows");
  rows.replaceChildren(priceRow("Raw (ungraded)", summary.raw, false));
  for (const entry of summary.grades) {
    rows.append(priceRow(`PSA ${entry.grade}${entry.predicted ? " (predicted)" : ""}`, entry, entry.predicted));
  }
  const card = summary.card;
  showText(document.querySelector("#price-card-name"), card.name ? `${card.name}${card.set_name ? " · " + card.set_name : ""}` : "");
  showText(
    document.querySelector("#price-expected"),
    summary.expected_graded_value == null
      ? ""
      : `Expected value if graded, weighting each grade by its probability: ${money(summary.expected_graded_value)}`,
  );
  const others = summary.other_matches.map((m) => `${m.name}${m.set_name ? " (" + m.set_name + ")" : ""}`);
  showText(document.querySelector("#price-others"), others.length ? "Not this card? Other matches: " + others.join("; ") : "");
  const credit = document.querySelector("#price-credit");
  credit.replaceChildren();
  if (summary.attribution) {
    const link = document.createElement("a");
    link.href = summary.attribution.url;
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = summary.attribution.text;
    credit.append(link, document.createTextNode(" · medians of recent completed sales"));
  } else {
    credit.textContent = `Prices ${summary.source}`;
  }
  priceResult.hidden = false;
}

async function lookUpPrices() {
  const request = ++priceRequest;
  const button = priceForm.querySelector("button");
  priceResult.hidden = true;
  button.disabled = true;
  showText(priceMessage, "Looking up prices...");
  try {
    const response = await fetch(scanPage.dataset.prices, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ card: priceInput.value }),
    });
    const body = await response.json();
    if (request !== priceRequest) return;
    if (!response.ok) {
      showText(priceMessage, body.message || "Prices could not be loaded.");
      return;
    }
    showText(priceMessage, "");
    renderPrices(body);
  } catch {
    if (request === priceRequest) {
      showText(priceMessage, "Prices could not be loaded. Check the connection.");
    }
  } finally {
    if (request === priceRequest) button.disabled = false;
  }
}

let identifyStarted = false;

// After grading, read the card's name and number, fill the box and look up prices.
async function identifyCard() {
  if (!priceForm || identifyStarted || priceInput.value.trim()) return;
  const request = priceRequest;
  identifyStarted = true;
  showText(priceMessage, "Reading the card's name and number...");
  try {
    const response = await fetch(scanPage.dataset.identify);
    const body = await response.json();
    if (request !== priceRequest || priceInput.value.trim()) return;
    const query = body.card?.query?.trim() || body.card?.name?.trim();
    if (!response.ok || !query) {
      showText(priceMessage, "Couldn't read the card. Type its name and number.");
      return;
    }
    priceInput.value = query;
    await lookUpPrices();
  } catch {
    if (request === priceRequest) {
      showText(priceMessage, "Couldn't read the card. Type its name and number.");
    }
  }
}

if (priceForm) {
  priceInput.addEventListener("input", () => {
    ++priceRequest;
    priceResult.hidden = true;
    priceForm.querySelector("button").disabled = false;
    showText(priceMessage, "");
  });
  priceForm.addEventListener("submit", (event) => {
    event.preventDefault();
    lookUpPrices();
  });
}

poll();
if (debugPanel) startDiagnostics(debugPanel);
