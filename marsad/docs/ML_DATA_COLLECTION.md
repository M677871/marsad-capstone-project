# Collecting labelled proctoring footage (and classroom recognition video)

*Written 2026-11-02. There is **no labelled proctoring footage** anywhere in the project, so there
is no proctoring precision, recall or false-alerts-per-hour number yet. The harness that produces
them is ready (`ML/evaluation/proctoring_eval.py`). This page says how to record and label the
clips it needs. Results go in [ML_PIPELINE.md](ML_PIPELINE.md).*

---

## 1. Consent and privacy come first

- **Only consenting adults.** Each person signs a short consent form before recording. The form
  says what the clips are for, who sees them, how long they are kept, and how to withdraw.
- **Never a real exam,** and nobody in frame who has not consented. Record in a closed room.
- **Faces are biometric data.** Keep the clips **outside the repository**, for example
  `D:\mrsad_data\proctoring\`. Never commit them, and never copy them anywhere else.
- **No names in file names.** Use participant codes (`P01`, `P02`, ...). One team member keeps
  the code list, separately from the clips.
- **Delete or archive** the clips when the consent form says so.
- **Nothing is trained on these clips on this machine** (CLAUDE.md, the GPU rule).

## 2. Setup

| | |
|---|---|
| Camera | A webcam at **1280×720**: the size the room-camera page asks for. Place it at the front of the room, above head height, facing the seats. |
| Recording | MP4 (H.264) at 15–30 fps from the camera app or OBS. The harness samples frames at the platform's rate from the video's own timestamps. |
| Seats | 1–4 participants per clip, each at their own desk. |
| First 10 s | Everyone sits normally, facing forward. The harness uses these seconds to place the seats (`anchor_seconds`), as pre-attendance does in an exam. |
| Light | Normal room light for most clips; one set with the lights dimmed (`low_light`). |
| Notes | Per clip: camera model, resolution, light, distance to the camera, and who wears glasses, sunglasses, a hood or a mask. |

## 3. The script

One session per participant, about 40 minutes. Each behaviour is repeated, and the order is
mixed so that clips do not all look alike.

| Behaviour | What the participant does | Each time | Repeats | Label |
|---|---|---|---|---|
| Normal | writes on paper, looks down at the desk, glances around, stretches, drinks | — | 15 min in total | none: any event raised here is a **false alert** |
| Head down | writes with the head down | 30–60 s | 3 | activity `head_down` (no event expected) |
| Phone | takes out a phone: at the desk, in the lap, at the ear | 5–20 s | 6 | event `phone_detected` |
| Second person | another participant leans into the seat, stands behind, passes a paper | 8–20 s | 6 | event `multiple_persons` |
| Face hidden | hides the face with a hand or a hood, or turns fully round | 30–40 s | 4 | event `face_not_visible` |
| Face hidden, short | the same, briefly | 5–15 s | 4 | activity `face_hidden_short` (no event expected) |
| Leaves the seat | stands up, walks out of frame, returns | 20–60 s | 2 | activity `left_seat` (no event type exists for it) |
| Low light | normal, phone and second person again, lights dimmed | as above | 1 set | clip tag `low_light` |

The platform has exactly three event types: `phone_detected`, `multiple_persons` and
`face_not_visible`. Everything else is an **activity**. Activities are kept for analysis but are
not scored as events, so an alert during one counts as a false alert.

## 4. Labelling

1. Two people label every clip **independently**. Use a player that shows seconds (VLC shows
   them in its status bar).
2. Mark the **behaviour**, never what the system did:
   - **start** is the first frame where the behaviour is visible;
   - **end** is the last frame where it is visible;
   - both are rounded to 0.5 s.
3. Compare the two labellings. Settle any boundary that differs by more than 1 s together, and
   record how often the two agreed.
4. Write the manifest.

**The manifest** is one JSON file beside the clips. Paths are relative to the file.

```json
{
  "clips": [
    {
      "video": "P03_session1_part2.mp4",
      "split": "dev",
      "participant": "P03",
      "anchor_seconds": 10,
      "camera": "front of the room, 1280x720, 2.1 m from the first desk",
      "tags": ["normal_light", "glasses"],
      "events": [
        {"type": "phone_detected", "start": 41.0, "end": 55.5},
        {"type": "multiple_persons", "start": 120.0, "end": 133.0},
        {"type": "face_not_visible", "start": 200.5, "end": 236.0}
      ],
      "activities": [
        {"kind": "head_down", "start": 60.0, "end": 104.0},
        {"kind": "left_seat", "start": 300.0, "end": 342.5}
      ]
    }
  ]
}
```

A folder of numbered JPEG or PNG frames also works in place of `video`: write
`"frames": "<folder>"` and `"frame_rate": <fps>`. The reader is `ML/evaluation/harness/proctoring.py`;
it ignores fields it does not use (`camera`, `tags`, `activities`).

**`split` goes by participant.** All of a person's clips are on one side, either `dev` (for
tuning) or `test` (for the final number). Never put one person on both sides. If a clip has no
`split`, the script counts it as `test`.

## 5. How much

The unit that is independent is the **participant**, not the clip. The intervals the script
reports resample whole participants.

| | Minimum | Recommended |
|---|---|---|
| Participants | 10 (5 DEV, 5 TEST) | 12 or more |
| Labelled events of each type, per split | 30: a recall near 0.9 is then known to about ±0.11 | 60: about ±0.08 |
| Normal behaviour, per split | 2 h: enough to show a setting that raises many false alerts | 5 h: a rate of 1 per hour is then known to about ±0.9 per hour (±0.5 needs about 15 h) |
| Low-light clips | 1 set from each of 4 participants | every participant |

Comparing two settings needs less, because both run on the same clips and the script reports the
paired difference.

## 6. Running the evaluation

```
cd marsad/ML
python evaluation/proctoring_eval.py --manifest D:\mrsad_data\proctoring\manifest.json --out proctoring.json
python evaluation/proctoring_eval.py --manifest ... --clear-after 2 --out option.json
```

The first command gives precision, recall, false alerts per hour and the time from the labelled
start to the alert, per split and event type, with 95% intervals. The second turns on one option
(listed in the script's `--help`).

**Tune on DEV only.** Then run TEST **once** for the number that is reported.

`--scenarios <fixture frames dir>` is something else: scripted checks built from the golden
fixture stills. They test how the timing rules respond. They are **not** an accuracy number.

## 7. Recognition video (optional, same sessions)

The recognition numbers come from LFW press photographs. These questions need classroom video:

- how many frames K-of-T really needs;
- whether averaging a face over frames helps;
- low light;
- the live quality gate's limits.

To collect it, each participant does three things:

1. **Enrolls** through Mrsad's own enrollment page, with 3–5 photos. Do this on a **throwaway
   stack**, never the dev database.
2. **Sits in front of the attendance camera** for 1–2 minutes in each of these conditions:
   - normal;
   - dimmed light;
   - with glasses;
   - head turned.
3. **Gets one label per clip:** their participant code, since one face is in frame.

The same consent, storage and naming rules apply.

## 8. Negative tests for recognition: nobody who is absent may be marked (added 2026-11-05)

*Why:* on 2026-11-05 a live session's camera, pointed at a wall with a painting, marked a student
present who was not in the room. Every false-accept number in
[ML_PIPELINE.md](ML_PIPELINE.md) Part 3 comes from LFW photographs and composed scenes. None comes
from this university's camera, rooms or students. These recordings give the real numbers. Above
all they show **how high an impostor scores through your own webcam**, which decides the
auto-mark level.

**Same rules as above:** consenting adults only, a throwaway stack (never the dev database), clips
kept outside the repository and named by code, never a real class.

**What to record** (1280×720 webcam at the attendance page's position, 2 minutes each, through a
separate recording tool: Mrsad itself never stores frames):

| Code | Scene | Who is enrolled on the test roster | What must happen |
|---|---|---|---|
| N1 | Empty room, lights on, then dimmed | the usual roster | nobody marked, nothing suggested |
| N2 | Bare wall, then a wall with a framed portrait or painting | the usual roster | nobody marked |
| N3 | A poster or printed photo of a person, at 1 m and at 3 m | the usual roster | nobody marked |
| N4 | A phone or monitor showing a face (a video, then a still) | the usual roster | nobody marked |
| N5 | Enrolled participants who are **not** on this roster sit in view | a roster without them | nobody marked |
| N6 | Two consenting participants who look alike (siblings if possible) | only one of them | the other is never marked |
| N7 | The instructor walking and standing in front of the camera for the whole 2 minutes | a roster without them | nobody marked |
| P1 | Enrolled, rostered participants sitting normally (the positive control) | them | each marked once, within a minute |
| P2 | The same participants sitting very still (reading) | them | each marked, or suggested; record which |

**Labels:** per clip, the code above, the participant codes in view, and for N3/N4 the distance and
angle.

**Running it:** play each clip through `ML/evaluation/false_accept_eval.py`'s scene path, or on a
throwaway stack through the attendance page with Chromium's fake camera (the same way
`frontend/e2e/make_y4m.py` drives the end-to-end test). Note per clip: who was marked, who was
suggested, and the score. `backend/scripts/diagnose_false_accept.py --session <id>` lists every
AI mark of the throwaway session.

**How much:**
- at least 10 negative clips of each N type, across two rooms;
- at least 20 participants for P1/P2.

That gives the per-session false-mark rate with an interval (for example 0 in 70 sessions means at
most 4.3% at 95%: Clopper-Pearson), and the genuine-score distribution of your own camera. Set
`MATCH_AUTO_MARK_LEVEL` from those two together: high enough that no negative scene's best score
reaches it, low enough that P1 students are still marked.
