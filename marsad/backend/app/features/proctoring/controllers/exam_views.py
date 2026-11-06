"""What the exam routes share: describing an exam, its register, its events, its live view,
and announcing drop prompts an exam absence created."""

from fastapi import Request

from app.core.dependencies import DBSession, get_event_hub
from app.core.dto import SessionCourse, SessionSectionResponse
from app.core.enums import ExamStatus
from app.core.identity.services.principal import Principal
from app.features.absence_automation import drop_decision_service as drop_decisions
from app.features.proctoring.clips.dto import CameraFeedResponse
from app.features.proctoring.clips.services import clip_service
from app.features.proctoring.clips.services import flag_service as clip_flags
from app.features.proctoring.dependencies import get_clip_runtime, get_live_exams
from app.features.proctoring.dto import (
    ExamSessionResponse,
    ExamStudentResponse,
    LiveExamResponse,
    ProctoringEventResponse,
)
from app.features.proctoring.models import ExamSession
from app.features.proctoring.repositories import pre_attendance_repository, reference_repository
from app.features.proctoring.services import exam_absence_service as exam_absences
from app.features.proctoring.services import exam_service


def publish_drop_prompts(
    request: Request, exam: ExamSession, fallout: exam_absences.AbsenceFallout
) -> None:
    """An exam absence can be the one that reaches the drop threshold (§4.6, D-AUTO-2).

    When it is, the instructor hears about it the same way as for a lecture: a live alert plus
    the dashboard item the prompt row already is.
    """
    for outcome in fallout.automation:
        if outcome.prompt_created is not None:
            drop_decisions.publish_prompt(
                get_event_hub(request), outcome.prompt_created, university_id=exam.university_id
            )


async def describe_exam(session: DBSession, exam: ExamSession) -> ExamSessionResponse:
    counts = await exam_service.pre_attendance_counts(session, exam)
    sections = await reference_repository.sections_by_ids(session, exam.course_section_ids)
    courses = await exam_service.courses_in(session, exam)
    return ExamSessionResponse(
        id=exam.id,
        status=exam.status,
        courses=[
            SessionCourse(id=c.id, course_code=c.course_code, course_name=c.course_name)
            for c in courses
        ],
        sections=[SessionSectionResponse.model_validate(s) for s in sections],
        start_time=exam.start_time,
        scheduled_end=exam.scheduled_end,
        grace_minutes=exam.grace_minutes,
        grace_closes_at=exam_service.grace_closes_at(exam),
        pre_attendance_closed_at=exam.pre_attendance_closed_at,
        ended_at=exam.ended_at,
        roster_count=sum(counts.values()),
        present_count=counts["present"],
        absent_count=counts["absent"],
        pending_count=counts["pending"],
        accepting_frames=exam.status is not ExamStatus.ENDED,
    )


async def exam_students(session: DBSession, exam: ExamSession) -> list[ExamStudentResponse]:
    rows = await pre_attendance_repository.with_students(session, exam)
    courses = {c.id: c for c in await exam_service.courses_in(session, exam)}
    out = []
    for row, student in rows:
        course = courses.get(row.course_id)
        out.append(
            ExamStudentResponse(
                student_id=row.student_id,
                name=student.name,
                student_number=student.student_number,
                course=SessionCourse(
                    id=row.course_id,
                    course_code=course.course_code if course else "",
                    course_name=course.course_name if course else "",
                ),
                section_id=row.section_id,
                status=row.status,
                first_detected_at=row.first_detected_at,
                confidence=row.confidence,
                notified_at=row.notified_at,
            )
        )
    return out


async def exam_events(
    session: DBSession,
    exam: ExamSession,
    principal: Principal,
    *,
    unreviewed_only: bool = False,
) -> list[ProctoringEventResponse]:
    """Each event with its evidence clip, as far as this caller may see it."""
    rows = await exam_service.events_for(session, exam, unreviewed_only=unreviewed_only)
    views = await clip_service.views_for(session, principal, exam, [event for event, _ in rows])
    return [
        ProctoringEventResponse.from_event(event, student_name=name, clip=views.get(event.id))
        for event, name in rows
    ]


async def live_exam_response(
    session: DBSession, exam: ExamSession, request: Request, principal: Principal
) -> LiveExamResponse:
    live = get_live_exams(request).get(exam.id)
    clips = get_clip_runtime(request)
    feeds = await clip_flags.camera_feeds(session, exam, clips)
    return LiveExamResponse(
        exam=await describe_exam(session, exam),
        students=await exam_students(session, exam),
        events=await exam_events(session, exam, principal),
        cameras=sorted(live.cameras) if live else [],
        frames_processed=live.frames_processed if live else 0,
        camera_feeds=[CameraFeedResponse(camera_id=f.camera_id, label=f.label) for f in feeds],
        seated_student_ids=clip_flags.seated_students(live, clips),
    )
