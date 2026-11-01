"""Seat zones and the proctoring rules. Pure logic, frozen clock, no model and no database.

These tests are the statement of when Mrsad is willing to put something in front of an
instructor — and, just as importantly, when it stays quiet.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from mrsad_ml import (
    FACE_NOT_VISIBLE,
    MULTIPLE_PERSONS,
    PHONE_DETECTED,
    Durations,
    Observation,
    PersonTracker,
    ProctoringWatcher,
    SeatMap,
    containment,
    iou,
    observations_for_seat,
)

SARA = uuid.uuid4()
OMAR = uuid.uuid4()
LEILA = uuid.uuid4()
START = datetime(2026, 9, 21, 9, 0, tzinfo=UTC)

# A seat in the middle of a 1280x720 frame, and a person sitting in it.
SEAT = (400.0, 200.0, 560.0, 560.0)
SITTING = (405.0, 205.0, 555.0, 555.0)


def at(seconds: float) -> datetime:
    return START + timedelta(seconds=seconds)


# -- geometry ---------------------------------------------------------------------------------


def test_containment_measures_the_smaller_box_not_the_overlap_ratio() -> None:
    """A face inside a person is fully contained even though IoU would call it a poor match."""
    face = (450.0, 220.0, 510.0, 300.0)
    assert containment(face, SITTING) == pytest.approx(1.0)
    assert iou(face, SITTING) < 0.2


def test_a_box_outside_the_seat_is_not_contained() -> None:
    assert containment((900.0, 200.0, 1000.0, 560.0), SEAT) == 0.0


# -- seat zones -------------------------------------------------------------------------------


def test_recognising_a_student_anchors_their_seat() -> None:
    seats = SeatMap(camera_id="front")
    zone = seats.anchor(SARA, SITTING, now=START)
    assert zone.student_id == SARA
    assert zone.confirmations == 1
    assert seats.zone_for(SITTING) is zone


def test_a_later_sighting_nudges_the_seat_rather_than_teleporting_it() -> None:
    """Students shift in a chair; the zone should follow gently, not jump."""
    seats = SeatMap(camera_id="front")
    seats.anchor(SARA, SITTING, now=START)
    moved = (415.0, 205.0, 565.0, 555.0)
    zone = seats.anchor(SARA, moved, now=at(5))
    assert SITTING[0] < zone.box[0] < moved[0]
    assert zone.confirmations == 2


def test_a_student_who_changes_seat_is_followed_not_averaged() -> None:
    """Averaging two distant seats would put the zone in the aisle between them."""
    seats = SeatMap(camera_id="front")
    seats.anchor(SARA, SITTING, now=START)
    far = (900.0, 200.0, 1060.0, 560.0)
    zone = seats.anchor(SARA, far, now=at(30))
    assert zone.box == far


def test_a_box_belongs_to_the_seat_it_overlaps_most() -> None:
    seats = SeatMap(camera_id="front")
    seats.anchor(SARA, SITTING, now=START)
    seats.anchor(OMAR, (600.0, 200.0, 760.0, 560.0), now=START)
    assert seats.zone_for((610.0, 210.0, 750.0, 550.0)).student_id == OMAR


def test_a_box_overlapping_nothing_belongs_to_nobody() -> None:
    """The detection is still real — it is stored with no student, for a human to interpret."""
    seats = SeatMap(camera_id="front")
    seats.anchor(SARA, SITTING, now=START)
    assert seats.zone_for((50.0, 50.0, 120.0, 200.0)) is None


def test_a_phone_between_two_seats_touches_both() -> None:
    seats = SeatMap(camera_id="front")
    seats.anchor(SARA, SITTING, now=START)
    seats.anchor(OMAR, (540.0, 200.0, 700.0, 560.0), now=START)
    # A third student across the room, who has nothing to do with this phone. Without them the
    # test would pass just as well if `zones_touching` returned every seat it knows about.
    seats.anchor(LEILA, (1000.0, 200.0, 1160.0, 560.0), now=START)
    phone = (545.0, 300.0, 558.0, 330.0)
    assert {zone.student_id for zone in seats.zones_touching(phone)} == {SARA, OMAR}


def test_a_phone_on_an_empty_desk_belongs_to_nobody() -> None:
    """Spec §4.5 ties an event to a seat. A phone nowhere near one implicates no student."""
    seats = SeatMap(camera_id="front")
    seats.anchor(SARA, SITTING, now=START)
    seats.anchor(OMAR, (540.0, 200.0, 700.0, 560.0), now=START)
    assert seats.zones_touching((60.0, 640.0, 74.0, 670.0)) == []


def test_only_the_people_actually_in_a_seat_count_as_being_in_it() -> None:
    """Decision D1: the checks are per seat zone, so `multiple_persons` has to mean *this* seat.

    Counting everyone in the room would flag every student the moment an invigilator walked in.
    """
    seats = SeatMap(camera_id="front")
    zone = seats.anchor(SARA, SITTING, now=START)
    in_seat = (410.0, 210.0, 550.0, 550.0)
    leaning_in = (500.0, 220.0, 620.0, 540.0)  # overlaps Sara's seat
    across_the_room = (1000.0, 200.0, 1160.0, 560.0)

    found = seats.people_in(zone, [in_seat, leaning_in, across_the_room])
    assert in_seat in found
    assert across_the_room not in found, "somebody on the far side of the hall is not in this seat"


def test_an_empty_seat_has_nobody_in_it() -> None:
    seats = SeatMap(camera_id="front")
    zone = seats.anchor(SARA, SITTING, now=START)
    assert seats.people_in(zone, [(1000.0, 200.0, 1160.0, 560.0)]) == []


def test_zones_are_per_camera() -> None:
    """Two cameras see the same student in two different places, and both are correct."""
    front = SeatMap(camera_id="front")
    back = SeatMap(camera_id="back")
    front.anchor(SARA, SITTING, now=START)
    back.anchor(SARA, (100.0, 400.0, 260.0, 700.0), now=START)
    assert front.zones[SARA].box != back.zones[SARA].box


# -- person tracking --------------------------------------------------------------------------


def test_the_same_person_across_frames_keeps_one_track() -> None:
    tracker = PersonTracker()
    first = tracker.update([SITTING], now=START)
    second = tracker.update([(408.0, 207.0, 558.0, 557.0)], now=at(0.3))
    assert first[0].track_id == second[0].track_id
    assert len(tracker.tracks) == 1


def test_two_people_get_two_tracks() -> None:
    tracker = PersonTracker()
    seen = tracker.update([SITTING, (700.0, 200.0, 860.0, 560.0)], now=START)
    assert len({track.track_id for track in seen}) == 2


def test_a_person_who_leaves_is_forgotten_after_a_few_misses() -> None:
    tracker = PersonTracker(max_misses=2)
    tracker.update([SITTING], now=START)
    for n in range(4):
        tracker.update([], now=at(n + 1))
    assert tracker.tracks == []


# -- the three checks -------------------------------------------------------------------------


def test_an_empty_seat_raises_nothing() -> None:
    """A student who has left the frame is not hiding their face; there is nobody to hide."""
    assert (
        observations_for_seat(
            student_id=SARA,
            people_in_seat=0,
            face_visible=False,
            phone_confidence=0.9,
            person_confidence=0.9,
        )
        == []
    )


def test_a_person_with_no_face_visible_raises_that_check() -> None:
    out = observations_for_seat(
        student_id=SARA,
        people_in_seat=1,
        face_visible=False,
        phone_confidence=None,
        person_confidence=0.8,
    )
    assert [o.event_type for o in out] == [FACE_NOT_VISIBLE]


def test_two_people_in_one_seat_raise_that_check() -> None:
    out = observations_for_seat(
        student_id=SARA,
        people_in_seat=2,
        face_visible=True,
        phone_confidence=None,
        person_confidence=0.8,
    )
    assert [o.event_type for o in out] == [MULTIPLE_PERSONS]


def test_conditions_are_independent() -> None:
    out = observations_for_seat(
        student_id=SARA,
        people_in_seat=2,
        face_visible=False,
        phone_confidence=0.7,
        person_confidence=0.8,
    )
    assert {o.event_type for o in out} == {FACE_NOT_VISIBLE, MULTIPLE_PERSONS, PHONE_DETECTED}


# -- persistence ------------------------------------------------------------------------------


def watcher(**kwargs: float) -> ProctoringWatcher:
    return ProctoringWatcher(Durations(**kwargs))  # type: ignore[arg-type]


def phone(student: uuid.UUID = SARA, confidence: float = 0.8) -> list[Observation]:
    return [Observation(student, PHONE_DETECTED, confidence)]


def test_a_single_frame_never_raises_an_event() -> None:
    """The spec's words: a single bad frame never triggers anything."""
    watch = watcher(phone_detected=3.0)
    outcome = watch.observe(phone(), now=START)
    assert outcome.opened == []
    assert outcome.pending == 1


def test_a_condition_that_holds_long_enough_opens_an_event() -> None:
    watch = watcher(phone_detected=3.0)
    for second in (0, 1, 2):
        outcome = watch.observe(phone(), now=at(second))
        assert outcome.opened == []
    outcome = watch.observe(phone(), now=at(3))
    assert len(outcome.opened) == 1
    assert outcome.opened[0].event_type == PHONE_DETECTED
    assert outcome.opened[0].held_seconds == pytest.approx(3.0)


def test_the_threshold_is_time_not_frames() -> None:
    """At 2 fps and at 10 fps the same three seconds must behave identically."""
    slow, fast = watcher(phone_detected=3.0), watcher(phone_detected=3.0)
    for second in (0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0):
        fast_outcome = fast.observe(phone(), now=at(second))
    for second in (0.0, 1.5, 3.0):
        slow_outcome = slow.observe(phone(), now=at(second))
    assert len(fast_outcome.opened) == 1
    assert len(slow_outcome.opened) == 1


def test_an_event_opens_once_not_on_every_later_frame() -> None:
    watch = watcher(phone_detected=2.0)
    opened = 0
    for second in range(10):
        opened += len(watch.observe(phone(), now=at(second)).opened)
    assert opened == 1


def test_a_condition_that_stops_before_the_threshold_raises_nothing() -> None:
    """Someone glancing at a phone for a second is not an event."""
    watch = watcher(phone_detected=10.0)
    watch.observe(phone(), now=START)
    watch.observe(phone(), now=at(1))
    outcome = watch.observe([], now=at(20))
    assert outcome.opened == []
    assert outcome.closed == []


def test_a_gap_restarts_the_clock_rather_than_accumulating() -> None:
    """Three separate one-second glances are not one three-second event."""
    watch = watcher(phone_detected=3.0)
    for minute in range(4):
        outcome = watch.observe(phone(), now=at(minute * 60))
        assert outcome.opened == []


def test_a_dropped_frame_does_not_break_a_run() -> None:
    """At 2-7 fps an occasional gap is normal; it must not reset a real condition."""
    watch = watcher(phone_detected=4.0)
    watch.observe(phone(), now=at(0))
    watch.observe(phone(), now=at(2))  # a 2s gap, inside the tolerance
    outcome = watch.observe(phone(), now=at(4))
    assert len(outcome.opened) == 1


def test_an_event_closes_when_the_condition_clears() -> None:
    watch = watcher(phone_detected=2.0)
    for second in (0, 1, 2):
        watch.observe(phone(), now=at(second))
    assert watch.is_open(SARA, PHONE_DETECTED)

    outcome = watch.observe([], now=at(20))
    assert len(outcome.closed) == 1
    assert outcome.closed[0].student_id == SARA
    assert outcome.closed[0].ended_at == at(2)
    assert not watch.is_open(SARA, PHONE_DETECTED)


def test_a_cooldown_stops_one_student_producing_a_stream_of_events() -> None:
    watch = watcher(phone_detected=2.0, cooldown=60.0)
    for second in (0, 1, 2):
        watch.observe(phone(), now=at(second))
    watch.observe([], now=at(20))  # closes, and starts the cooldown

    opened = 0
    for second in range(21, 60):
        opened += len(watch.observe(phone(), now=at(second)).opened)
    assert opened == 0, "the cooldown should keep it quiet"

    for second in range(90, 100):
        opened += len(watch.observe(phone(), now=at(second)).opened)
    assert opened == 1, "and then allow a genuinely new occurrence"


def test_the_stored_confidence_is_the_strongest_sighting() -> None:
    watch = watcher(phone_detected=2.0)
    watch.observe(phone(confidence=0.4), now=at(0))
    watch.observe(phone(confidence=0.9), now=at(1))
    outcome = watch.observe(phone(confidence=0.5), now=at(2))
    assert outcome.opened[0].confidence == pytest.approx(0.9)


def test_two_students_are_watched_independently() -> None:
    watch = watcher(phone_detected=2.0)
    for second in (0, 1, 2):
        watch.observe(phone(SARA) + phone(OMAR), now=at(second))
    outcome = watch.observe(phone(SARA), now=at(3))
    assert watch.is_open(SARA, PHONE_DETECTED)
    assert watch.is_open(OMAR, PHONE_DETECTED)
    assert outcome.opened == []


def test_the_types_have_separate_clocks() -> None:
    """A long-running "face not visible" must not drag a phone event open with it."""
    watch = watcher(face_not_visible=20.0, phone_detected=2.0)
    for second in range(5):
        outcome = watch.observe(
            [
                Observation(SARA, FACE_NOT_VISIBLE, 0.8),
                Observation(SARA, PHONE_DETECTED, 0.8),
            ],
            now=at(second),
        )
    assert [event.event_type for event in outcome.opened] == []
    assert watch.is_open(SARA, PHONE_DETECTED)
    assert not watch.is_open(SARA, FACE_NOT_VISIBLE)


def test_face_not_visible_is_lenient_by_default() -> None:
    """Students look down to write. A short threshold would flag the whole room."""
    watch = ProctoringWatcher()
    for second in range(0, 20, 2):
        outcome = watch.observe([Observation(SARA, FACE_NOT_VISIBLE, 0.9)], now=at(second))
        assert outcome.opened == [], f"flagged after only {second}s of looking down"
    assert ProctoringWatcher().durations.face_not_visible >= 20


def test_a_detection_with_no_student_is_still_watched() -> None:
    """Someone in the room who is not on the roster still matters to a proctor."""
    watch = watcher(multiple_persons=2.0)
    for second in (0, 1, 2):
        outcome = watch.observe([Observation(None, MULTIPLE_PERSONS, 0.7)], now=at(second))
    assert len(outcome.opened) == 1
    assert outcome.opened[0].student_id is None


def test_ending_the_exam_closes_whatever_was_open() -> None:
    watch = watcher(phone_detected=2.0)
    for second in (0, 1, 2):
        watch.observe(phone(), now=at(second))
    closed = watch.close_all(now=at(30))
    assert [event.student_id for event in closed] == [SARA]
    assert not watch.is_open(SARA, PHONE_DETECTED)


def test_ending_does_not_invent_events_that_never_opened() -> None:
    watch = watcher(phone_detected=30.0)
    watch.observe(phone(), now=START)
    assert watch.close_all(now=at(5)) == []
