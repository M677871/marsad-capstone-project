from __future__ import annotations

TOO_SMALL = "too_small"
TOO_BLURRY = "too_blurry"
TOO_DARK = "too_dark"
TOO_BRIGHT = "too_bright"
LOW_CONTRAST = "low_contrast"
TURNED_AWAY = "turned_away"
TILTED = "tilted"
UNSURE_FACE = "unsure_face"


ADVICE = {
    TOO_SMALL: "The face is too small in this photo; take it closer.",
    TOO_BLURRY: "This photo is blurred; hold the camera still and retake it.",
    TOO_DARK: "This photo is too dark; retake it in better light.",
    TOO_BRIGHT: "This photo is overexposed; retake it away from direct light.",
    LOW_CONTRAST: "This photo is washed out; retake it in even light.",
    TURNED_AWAY: "The face is turned away; ask the student to face the camera.",
    TILTED: "The head is tilted; ask the student to hold it upright.",
    UNSURE_FACE: "The detector is not sure this is a clear face; retake it.",
}
