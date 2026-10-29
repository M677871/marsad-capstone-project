"""Evidence clips: the pure rules, on a frozen clock (no database, no ffmpeg).

Every time below is an explicit instant, so each rule is pinned to the second: where a clip
starts and ends, when overlapping events share one, where the hard cap cuts, which frames a
constant-rate video shows, what a buffer forgets, and when evidence is deleted.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core.enums import ClipScope, ProctoringReviewStatus
from app.features.proctoring.clips.services.clip_recorder import ClipJob, ClipRecorder
from app.features.proctoring.clips.services.clip_window import (
    ClipPolicy,
    Moment,
    Retention,
    buffer_horizon,
    can_join,
    crop_for,
    jpeg_dimensions,
    marker_seconds,
    plan_frames,
    purge_after,
    window_for,
)
from app.features.proctoring.clips.services.frame_buffer import FrameBuffers, RingFrameBuffer
from app.features.proctoring.clips.services.ports import Crop, Frame
from app.features.proctoring.clips.validators.range_header import (
    ByteRange,
    RangeNotSatisfiableError,
    parse_range,
)
from tests.fake_inference import room_jpeg

T0 = datetime(2026, 10, 6, 9, 30, tzinfo=UTC)


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


POLICY = ClipPolicy(
    pre_roll=timedelta(seconds=5),
    post_roll=timedelta(seconds=5),
    max_length=timedelta(seconds=45),
    fps=5,
    scope=ClipScope.ZONE,
    zone_margin=0.5,
)


def moment(began: float, cleared: float | None = None, kind: str = "phone_detected") -> Moment:
    return Moment(
        event_id=uuid.uuid4(),
        event_type=kind,
        began_at=at(began),
        cleared_at=at(cleared) if cleared is not None else None,
    )


# -- the window ------------------------------------------------------------------------------------


def test_a_clip_starts_a_pre_roll_before_the_condition_began_not_when_it_was_confirmed() -> None:
    # The phone appeared at 100 s; the 3 s threshold confirmed it at 103 s. The clip is about
    # what happened from the start, so it begins 5 s before 100 s, not before 103 s.
    window = window_for([moment(100)], POLICY)
    assert window.start == at(95)


def test_a_clip_ends_a_post_roll_after_the_condition_cleared() -> None:
    window = window_for([moment(100, cleared=112)], POLICY)
    assert window.end == at(117)
    assert window.deadline == at(117)
    assert window.is_due(at(117))
    assert not window.is_due(at(116.9))


def test_while_the_condition_lasts_the_clip_has_no_end_only_its_cap() -> None:
    window = window_for([moment(100)], POLICY)
    assert window.end is None
    assert window.cap == at(95 + 45)
    assert window.deadline == window.cap


def test_the_hard_cap_cuts_a_condition_that_goes_on_and_on() -> None:
    # Held for a minute: the clip still stops 45 s after it started.
    window = window_for([moment(100, cleared=160)], POLICY)
    assert window.start == at(95)
    assert window.end == at(140), "start + 45 s, not the clear + 5 s at 165 s"


def test_a_moment_that_clears_at_once_still_gets_its_pre_and_post_roll() -> None:
    window = window_for([moment(100, cleared=100)], POLICY)  # an instructor's flag
    assert (window.start, window.end) == (at(95), at(105))


def test_overlapping_events_of_one_student_share_one_clip() -> None:
    phone = moment(100)
    second_person = moment(104, kind="multiple_persons")
    assert can_join([phone], second_person, POLICY)
    merged = window_for([phone, second_person], POLICY)
    assert merged.start == at(95)


def test_a_later_event_that_no_longer_overlaps_gets_its_own_clip() -> None:
    cleared = moment(100, cleared=104)  # its clip runs to 109 s
    assert not can_join([cleared], moment(115), POLICY), "115 - 5 = 110 s, after 109 s"
    assert can_join([cleared], moment(113), POLICY), "113 - 5 = 108 s, before 109 s"


def test_an_event_that_would_be_cut_off_by_the_cap_gets_its_own_clip() -> None:
    long = moment(100)  # ongoing: this recording is capped at 95 + 45 = 140 s
    assert can_join([long], moment(134), POLICY), "134 + 5 = 139 s still fits under 140 s"
    assert not can_join([long], moment(136), POLICY), "136 + 5 = 141 s would be cut"


def test_a_longer_threshold_that_began_earlier_pulls_the_shared_clip_back() -> None:
    # Face-not-visible needs 25 s, so it is created long after it began — possibly after a phone
    # in the same seat already opened a clip. The shared clip starts at the earlier beginning.
    phone = moment(120)
    face = moment(100, kind="face_not_visible")
    assert can_join([phone], face, POLICY)
    assert window_for([phone, face], POLICY).start == at(95)


def test_the_buffer_reaches_back_far_enough_for_the_longest_threshold() -> None:
    horizon = buffer_horizon(POLICY, longest_persistence=25, margin=3)
    assert horizon == timedelta(seconds=5 + 25 + 3)


# -- a constant frame rate from real timestamps ---------------------------------------------------


def test_frames_arriving_irregularly_are_held_on_a_constant_rate() -> None:
    received = [at(0), at(0.45), at(1.3), at(1.35), at(2.0)]
    plan = plan_frames(received, start=at(0), end=at(2.0), fps=5)
    # Instants 0, .2, .4, .6, .8, 1.0, 1.2, 1.4, 1.6, 1.8: each shows the latest frame received
    # at or before it. 1.35 replaces 1.3 by 1.4; 2.0 has not arrived by 1.8.
    assert plan.indices == (0, 0, 0, 1, 1, 1, 1, 3, 3, 3)
    assert plan.duration_seconds == pytest.approx(2.0)
    assert plan.start == at(0)
    assert plan.end == at(2.0)


def test_a_gap_in_the_feed_is_a_held_picture_not_a_jump_in_time() -> None:
    plan = plan_frames([at(0), at(3)], start=at(0), end=at(4), fps=2)
    assert plan.indices == (0, 0, 0, 0, 0, 0, 1, 1)
    assert plan.duration_seconds == pytest.approx(4.0)


def test_a_camera_that_started_late_cannot_supply_pre_roll_it_never_sent() -> None:
    plan = plan_frames([at(3), at(4)], start=at(0), end=at(5), fps=1)
    assert plan.start == at(3), "the clip starts at the first frame that exists"
    assert plan.duration_seconds == pytest.approx(2.0), "3 s .. 4 s + one frame interval"


def test_frames_out_of_order_are_refused() -> None:
    with pytest.raises(ValueError, match="order"):
        plan_frames([at(1), at(0)], start=at(0), end=at(2), fps=5)


def test_the_marker_sits_at_the_moment_the_condition_began() -> None:
    assert marker_seconds(at(100), at(95), 22.0) == 5.0
    assert marker_seconds(at(100), at(98), 22.0) == 2.0, "a late-starting camera moves it"
    assert marker_seconds(at(90), at(95), 22.0) == 0.0, "never before the first frame"


# -- spatial scope ---------------------------------------------------------------------------------


def test_a_zone_crop_adds_a_generous_margin_in_even_pixels() -> None:
    crop = crop_for((400, 200, 560, 560), frame_width=1280, frame_height=720, margin=0.5)
    # 160 x 360 seat, plus half of each on every side: 320..640 x 20..740 -> clamped to 720.
    assert crop == Crop(x=320, y=20, width=320, height=700)
    assert crop.width % 2 == 0
    assert crop.height % 2 == 0


def test_a_crop_never_leaves_the_frame() -> None:
    crop = crop_for((0.0, 0.0, 101.0, 81.0), frame_width=641, frame_height=361, margin=1.0)
    assert crop is not None
    assert crop.x >= 0
    assert crop.y >= 0
    assert crop.x + crop.width <= 641
    assert crop.y + crop.height <= 361
    assert crop.width % 2 == 0
    assert crop.height % 2 == 0


def test_a_zone_that_is_not_a_rectangle_falls_back_to_the_whole_frame() -> None:
    assert crop_for((10, 10, 10, 40), frame_width=640, frame_height=480, margin=0.5) is None


def test_a_jpeg_says_its_size_without_being_decoded() -> None:
    assert jpeg_dimensions(room_jpeg("alice")) == (960, 640)
    assert jpeg_dimensions(b"room:alice") is None
    assert jpeg_dimensions(b"\xff\xd8\xff") is None


# -- the frame buffer ------------------------------------------------------------------------------


def frame(seconds: float, size: int = 10) -> Frame:
    return Frame(received_at=at(seconds), jpeg=b"x" * size)


def test_the_buffer_forgets_frames_older_than_its_horizon() -> None:
    buffer = RingFrameBuffer(horizon=timedelta(seconds=10), max_bytes=10_000)
    for second in range(0, 30):
        buffer.append(frame(second))
    assert next(f.received_at for f in buffer.covering(at(0))) == at(19)
    assert len(buffer) == 11, "19 s .. 29 s: nothing older than 10 s is kept"


def test_the_buffer_has_a_memory_ceiling_whatever_the_frames_weigh() -> None:
    buffer = RingFrameBuffer(horizon=timedelta(seconds=60), max_bytes=100)
    for second in range(5):
        buffer.append(frame(second, size=40))
    assert buffer.bytes <= 100
    assert len(buffer) == 2
    assert buffer.evicted_for_memory == 3


def test_covering_includes_the_frame_on_screen_at_the_start() -> None:
    buffer = RingFrameBuffer(horizon=timedelta(seconds=60), max_bytes=10_000)
    for second in (0, 2, 4, 6):
        buffer.append(frame(second))
    assert [f.received_at for f in buffer.covering(at(3))] == [at(2), at(4), at(6)]


def test_a_clock_stepped_backwards_never_reorders_the_buffer() -> None:
    buffer = RingFrameBuffer(horizon=timedelta(seconds=60), max_bytes=10_000)
    buffer.append(frame(10))
    buffer.append(frame(9))
    assert [f.received_at for f in buffer.covering(at(0))] == [at(10), at(10)]


def test_buffers_are_per_camera_and_dropped_when_the_camera_leaves() -> None:
    buffers = FrameBuffers(horizon=timedelta(seconds=10), max_bytes=1000)
    exam = uuid.uuid4()
    buffers.for_camera(exam, "front").append(frame(0))
    buffers.for_camera(exam, "back").append(frame(0))
    assert buffers.cameras(exam) == ["back", "front"]
    buffers.drop(exam, "front")
    assert buffers.cameras(exam) == ["back"]


# -- the recorder ----------------------------------------------------------------------------------


class Recorded:
    def __init__(self) -> None:
        self.jobs: list[ClipJob] = []

    def __call__(self, job: ClipJob) -> None:
        self.jobs.append(job)


def recorder(policy: ClipPolicy = POLICY) -> tuple[ClipRecorder, Recorded, uuid.UUID]:
    buffers = FrameBuffers(
        horizon=buffer_horizon(policy, longest_persistence=25, margin=3), max_bytes=10_000_000
    )
    jobs = Recorded()
    return ClipRecorder(buffers, policy, max_bytes=10_000_000, submit=jobs), jobs, uuid.uuid4()


def feed(rec: ClipRecorder, exam: uuid.UUID, start: float, stop: float, step: float = 0.5) -> None:
    second = start
    while second <= stop + 1e-9:
        rec.frame(exam, "front", room_jpeg("alice", shade=int(second * 10)), at(second))
        second = round(second + step, 6)


def test_a_phone_clip_runs_from_pre_roll_to_post_roll() -> None:
    rec, jobs, exam = recorder()
    student = uuid.uuid4()
    feed(rec, exam, 80, 103)  # the camera has been streaming; the phone appears at 100 s
    event_id = uuid.uuid4()
    rec.event_opened(
        exam_id=exam,
        camera_id="front",
        event_id=event_id,
        event_type="phone_detected",
        student_id=student,
        began_at=at(100),
        zone=(400, 200, 560, 560),
    )
    feed(rec, exam, 103.5, 112)
    rec.event_closed(
        exam_id=exam,
        student_id=student,
        event_type="phone_detected",
        cleared_at=at(107),
        now=at(112),
    )
    assert len(jobs.jobs) == 1, "cleared at 107 s and frames have reached 112 s = 107 + 5"
    job = jobs.jobs[0]
    assert job.start == at(95)
    assert job.end == at(112)
    assert job.frames[0].received_at == at(95), "the frame on screen when the clip starts"
    assert job.frames[-1].received_at == at(112)
    assert job.scope is ClipScope.ZONE
    assert job.crop is not None
    assert [m.event_id for m in job.moments] == [event_id]


def test_nothing_is_encoded_from_moments_nobody_flagged() -> None:
    rec, jobs, exam = recorder()
    feed(rec, exam, 0, 120)
    assert jobs.jobs == [], "two minutes of frames and no event: no clip, nothing kept"
    assert rec.open_recordings() == []


def test_a_second_event_in_the_same_seat_joins_the_open_clip() -> None:
    rec, jobs, exam = recorder()
    student = uuid.uuid4()
    feed(rec, exam, 80, 103)
    first = rec.event_opened(
        exam_id=exam, camera_id="front", event_id=uuid.uuid4(), event_type="phone_detected",
        student_id=student, began_at=at(100), zone=(400, 200, 560, 560),
    )  # fmt: skip
    feed(rec, exam, 103.5, 110)
    second = rec.event_opened(
        exam_id=exam, camera_id="front", event_id=uuid.uuid4(), event_type="multiple_persons",
        student_id=student, began_at=at(104), zone=(400, 200, 560, 560),
    )  # fmt: skip
    assert second.id == first.id, "one clip for overlapping events of one student"
    feed(rec, exam, 110.5, 125)
    for kind, cleared in (("phone_detected", 106), ("multiple_persons", 115)):
        rec.event_closed(
            exam_id=exam, student_id=student, event_type=kind, cleared_at=at(cleared), now=at(125)
        )
    assert len(jobs.jobs) == 1
    assert len(jobs.jobs[0].moments) == 2
    assert jobs.jobs[0].end == at(120), "the later clear + 5 s"


def test_another_students_event_never_shares_a_clip() -> None:
    rec, _jobs, exam = recorder()
    feed(rec, exam, 80, 103)
    one = rec.event_opened(
        exam_id=exam, camera_id="front", event_id=uuid.uuid4(), event_type="phone_detected",
        student_id=uuid.uuid4(), began_at=at(100), zone=(400, 200, 560, 560),
    )  # fmt: skip
    other = rec.event_opened(
        exam_id=exam, camera_id="front", event_id=uuid.uuid4(), event_type="phone_detected",
        student_id=uuid.uuid4(), began_at=at(100), zone=(0, 0, 100, 100),
    )  # fmt: skip
    assert one.id != other.id


def test_the_cap_finishes_a_clip_while_the_condition_is_still_going_on() -> None:
    rec, jobs, exam = recorder()
    student = uuid.uuid4()
    feed(rec, exam, 80, 103)
    rec.event_opened(
        exam_id=exam, camera_id="front", event_id=uuid.uuid4(), event_type="face_not_visible",
        student_id=student, began_at=at(100), zone=(400, 200, 560, 560),
    )  # fmt: skip
    feed(rec, exam, 103.5, 139.5)
    assert jobs.jobs == [], "still inside the cap (95 + 45 = 140 s)"
    feed(rec, exam, 140, 141)
    assert len(jobs.jobs) == 1
    assert jobs.jobs[0].end == at(140)
    assert jobs.jobs[0].frames[-1].received_at <= at(140)


def test_an_instructors_flag_takes_the_pre_roll_before_the_press_and_the_post_roll_after() -> None:
    rec, jobs, exam = recorder()
    feed(rec, exam, 0, 30)
    rec.flag(
        exam_id=exam,
        camera_id="front",
        event_id=uuid.uuid4(),
        student_id=None,
        zone=None,
        at=at(30),
    )
    assert jobs.jobs == [], "the post-roll has not happened yet"
    feed(rec, exam, 30.5, 35)
    assert len(jobs.jobs) == 1
    job = jobs.jobs[0]
    assert (job.start, job.end) == (at(25), at(35))
    assert job.scope is ClipScope.FULL, "a camera flag is the whole frame"
    assert job.crop is None


def test_a_camera_that_leaves_finishes_its_clip_with_what_arrived_and_says_so() -> None:
    rec, jobs, exam = recorder()
    feed(rec, exam, 80, 103)
    rec.event_opened(
        exam_id=exam, camera_id="front", event_id=uuid.uuid4(), event_type="phone_detected",
        student_id=uuid.uuid4(), began_at=at(100), zone=(400, 200, 560, 560),
    )  # fmt: skip
    feed(rec, exam, 103.5, 106)
    rec.camera_closed(exam, "front")
    assert len(jobs.jobs) == 1
    assert jobs.jobs[0].frames[-1].received_at == at(106)
    assert jobs.jobs[0].note is not None
    assert "ends early" in jobs.jobs[0].note
    assert rec.buffers.get(exam, "front") is None, "the camera's frames leave memory with it"


def test_the_sweep_finishes_a_clip_whose_camera_went_quiet() -> None:
    rec, jobs, exam = recorder()
    feed(rec, exam, 0, 30)
    rec.flag(
        exam_id=exam,
        camera_id="front",
        event_id=uuid.uuid4(),
        student_id=None,
        zone=None,
        at=at(30),
    )
    rec.sweep(at(36))
    assert jobs.jobs == [], "within the grace after the 35 s deadline"
    rec.sweep(at(37.5))
    assert len(jobs.jobs) == 1
    assert jobs.jobs[0].note is not None


def test_a_full_frame_policy_never_crops() -> None:
    full = ClipPolicy(
        pre_roll=POLICY.pre_roll, post_roll=POLICY.post_roll, max_length=POLICY.max_length,
        fps=POLICY.fps, scope=ClipScope.FULL, zone_margin=0.5,
    )  # fmt: skip
    rec, jobs, exam = recorder(full)
    feed(rec, exam, 80, 103)
    rec.event_opened(
        exam_id=exam, camera_id="front", event_id=uuid.uuid4(), event_type="phone_detected",
        student_id=uuid.uuid4(), began_at=at(100), zone=(400, 200, 560, 560),
    )  # fmt: skip
    rec.camera_closed(exam, "front")
    assert jobs.jobs[0].crop is None
    assert jobs.jobs[0].scope is ClipScope.FULL


# -- retention -------------------------------------------------------------------------------------

RETENTION = Retention(dismissed=timedelta(days=7), kept=timedelta(days=90))


def test_an_unreviewed_flags_clip_is_kept_ninety_days_from_the_event() -> None:
    assert purge_after(
        ProctoringReviewStatus.UNREVIEWED, recorded_at=at(0), reviewed_at=None, retention=RETENTION
    ) == at(0) + timedelta(days=90)


def test_a_dismissed_flags_clip_goes_seven_days_after_the_dismissal() -> None:
    reviewed = at(0) + timedelta(days=2)
    assert purge_after(
        ProctoringReviewStatus.DISMISSED,
        recorded_at=at(0),
        reviewed_at=reviewed,
        retention=RETENTION,
    ) == reviewed + timedelta(days=7)


def test_a_confirmed_flags_clip_is_kept_ninety_days_from_the_confirmation() -> None:
    reviewed = at(0) + timedelta(days=2)
    assert purge_after(
        ProctoringReviewStatus.CONFIRMED,
        recorded_at=at(0),
        reviewed_at=reviewed,
        retention=RETENTION,
    ) == reviewed + timedelta(days=90)


# -- HTTP ranges -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, None),
        ("bytes=0-99", ByteRange(0, 99)),
        ("bytes=100-", ByteRange(100, 999)),
        ("bytes=-200", ByteRange(800, 999)),
        ("bytes=900-5000", ByteRange(900, 999)),
        ("bytes=0-0", ByteRange(0, 0)),
        ("bytes=0-1,5-9", None),  # several ranges: the whole file instead
        ("items=0-9", None),  # another unit: ignored
        ("bytes=50-10", None),  # backwards: ignored
    ],
)
def test_one_range_is_served_and_everything_odd_falls_back_to_the_whole_file(
    header: str | None, expected: ByteRange | None
) -> None:
    assert parse_range(header, 1000) == expected


@pytest.mark.parametrize("header", ["bytes=1000-", "bytes=5000-6000", "bytes=-0"])
def test_a_range_past_the_end_is_not_satisfiable(header: str) -> None:
    with pytest.raises(RangeNotSatisfiableError):
        parse_range(header, 1000)


def test_content_range_names_the_real_size() -> None:
    assert ByteRange(0, 99).content_range(1000) == "bytes 0-99/1000"
    assert ByteRange(0, 99).length == 100
