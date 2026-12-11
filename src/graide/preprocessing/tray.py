"""Recover a card boundary inside the illuminated capture tray."""

import cv2
import numpy as np

TRAY_WIDTH, TRAY_HEIGHT = 480, 640
RIM_BRIGHTNESS = 205
MIN_EDGE_CONTRAST = 18
MIN_EDGE_SUPPORT = 0.58
MIN_END_SUPPORT = 0.44
# A bent or lifted corner pushes part of an edge outside the fitted line; the crop is
# widened by that much so the whole card stays in. 6 px (tray scale) still rejects
# split votes between the card edge and artwork, but keeps creased cards.
MAX_EDGE_GUARD = 6.0
MIN_CARD_FILL = 0.72
MAX_CARD_FILL = 0.87


def find_tray_card(image, order_quad, *, on_failure=None):
    """Return tray detection and outlines, or report the normalized tray on a failed fit."""
    light = image.min(axis=2)
    rim = (light >= RIM_BRIGHTNESS).astype(np.uint8)
    rim = cv2.morphologyEx(rim, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    contours, _ = cv2.findContours(rim, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return False, None

    hull = cv2.convexHull(max(contours, key=cv2.contourArea))
    # The rig rim surrounds most of the frame, even when a glare patch breaks it.
    if cv2.contourArea(hull) < 0.45 * light.size:
        return False, None
    polygon = cv2.approxPolyDP(hull, 0.025 * cv2.arcLength(hull, True), True)
    if len(polygon) != 4:
        return False, None
    frame = order_quad(polygon.reshape(4, 2))
    h, w = light.shape
    touching = np.r_[frame.min(axis=0) <= 2, frame.max(axis=0) >= (w - 3, h - 3)]
    # Tray-normalized captures can fill the frame. Reject a partially clipped
    # tray and verify the expected rim and cutouts below.
    if touching.any() and (
        not touching.all() or abs(w / h - TRAY_WIDTH / TRAY_HEIGHT) > 0.03
    ):
        return False, None

    target = np.float32([
        [0, 0], [TRAY_WIDTH - 1, 0], [TRAY_WIDTH - 1, TRAY_HEIGHT - 1],
        [0, TRAY_HEIGHT - 1],
    ])
    to_image = cv2.getPerspectiveTransform(target, frame)
    tray = cv2.warpPerspective(
        light, to_image, (TRAY_WIDTH, TRAY_HEIGHT), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
    )
    if not _has_lit_rim(tray):
        return False, None

    outlines = _card_inside_tray(tray)
    if outlines is None:
        if on_failure is not None:
            on_failure(tray)
        return True, None
    measured, protected = cv2.perspectiveTransform(np.stack(outlines), to_image)
    return True, (measured, protected)


def _has_lit_rim(tray):
    # The two long edges are lit continuously. The ends may have finger cutouts.
    middle = tray[TRAY_HEIGHT // 4 : 3 * TRAY_HEIGHT // 4]
    if min(np.median(middle[:, 7:22]), np.median(middle[:, -22:-7])) < 180:
        return False
    for end in (tray, tray[::-1]):
        band = end[19:42]
        cutout = np.median(band[:, 210:270])
        flanks = min(np.median(band[:, 125:170]), np.median(band[:, 310:355]))
        if flanks - cutout < 25:
            return False
    return True


def _edge_line(image, *, has_cutout):
    """Fit a light-to-dark edge while scanning inward from one tray side."""
    length, depth = image.shape
    rows = np.arange(round(0.22 * length), round(0.78 * length), 3)
    if has_cutout:
        rows = rows[(rows < 0.42 * length) | (rows > 0.58 * length)]
    columns = np.arange(round(0.065 * depth), round(0.17 * depth))
    profiles = image[rows]
    contrast = profiles[:, columns - 3] - profiles[:, columns + 3]
    # Scan from the tray inward. Artwork can have a stronger gradient than the card edge.
    thresholds = np.maximum(MIN_EDGE_CONTRAST, 0.35 * contrast.max(axis=1, keepdims=True))
    peaks = (
        (contrast[:, 1:-1] >= thresholds)
        & (contrast[:, 1:-1] >= contrast[:, :-2])
        & (contrast[:, 1:-1] > contrast[:, 2:])
    )
    strong = peaks.any(axis=1)
    if strong.mean() < MIN_EDGE_SUPPORT:
        return None

    index = peaks[strong].argmax(axis=1) + 1
    samples = contrast[strong]
    row_index = np.arange(len(index))
    before = samples[row_index, index - 1]
    peak = samples[row_index, index]
    after = samples[row_index, index + 1]
    # Interpolate the peak between pixels before fitting the straight edge.
    positions = columns[index] + 0.5 * (before - after) / (before - 2 * peak + after)
    edge_rows = rows[strong]

    # Reject bright pockets and artwork by requiring a continuous straight edge.
    points = np.float32(np.column_stack([edge_rows, positions]))
    dx, dy, x, y = cv2.fitLine(points, cv2.DIST_WELSCH, 0, 0.01, 0.01).ravel()
    if abs(dy) > 0.10 * abs(dx):
        return None
    slope = float(dy / dx)
    intercept = float(y - slope * x)
    residual = positions - (edge_rows * slope + intercept)
    inliers = np.abs(residual) <= 3
    inlier_rows = edge_rows[inliers]
    if len(inlier_rows) < MIN_EDGE_SUPPORT * len(rows):
        return None
    for expected, observed in (
        (rows < length / 2, inlier_rows < length / 2),
        (rows >= length / 2, inlier_rows >= length / 2),
    ):
        if np.count_nonzero(observed) < MIN_END_SUPPORT * np.count_nonzero(expected):
            return None

    # Negative residuals place an observed edge outside the fitted line.
    # Reject a split vote instead of letting the crop cut across that edge.
    end_residuals = (residual[edge_rows < length / 2], residual[edge_rows >= length / 2])
    outward = min(np.quantile(residual[inliers], 0.10), *(np.median(end) for end in end_residuals))
    guard = 0.75 + max(0, -outward)
    if guard > MAX_EDGE_GUARD:
        return None
    return slope, intercept, guard


def _card_inside_tray(tray):
    light = cv2.GaussianBlur(tray.astype(np.float32), (5, 5), 0)
    top = _edge_line(light.T, has_cutout=True)
    bottom = _edge_line(light[::-1].T, has_cutout=True)
    left = _edge_line(light, has_cutout=False)
    right = _edge_line(light[:, ::-1], has_cutout=False)
    if any(line is None for line in (top, bottom, left, right)):
        return None

    measured = _intersect_edges(top, bottom, left, right, protect=False)
    span = np.ptp(measured, axis=0) / [TRAY_WIDTH, TRAY_HEIGHT]
    if (span < MIN_CARD_FILL).any() or (span > MAX_CARD_FILL).any():
        return None
    protected = _intersect_edges(top, bottom, left, right, protect=True)
    return measured, protected


def _intersect_edges(top, bottom, left, right, *, protect):
    top_line = np.array([top[0], -1, top[1] - protect * top[2]])
    bottom_line = np.array([-bottom[0], -1, TRAY_HEIGHT - 1 - bottom[1] + protect * bottom[2]])
    left_line = np.array([-1, left[0], left[1] - protect * left[2]])
    right_line = np.array([-1, -right[0], TRAY_WIDTH - 1 - right[1] + protect * right[2]])
    corners = np.array([
        np.cross(top_line, left_line), np.cross(top_line, right_line),
        np.cross(bottom_line, right_line), np.cross(bottom_line, left_line),
    ])
    return (corners[:, :2] / corners[:, 2:]).astype(np.float32)
