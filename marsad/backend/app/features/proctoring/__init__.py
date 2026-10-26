"""Exam proctoring (spec §4.5, decision D1).

    models.py       ExamSession, ExamPreAttendance, ProctoringEvent, CameraToken
    schemas.py      the request and response models
    service.py      the exam lifecycle, room-camera pairing codes, and event review
    absences.py     exam-absence notices when the grace window closes
    live.py         live proctoring: recognition, seat zones and the three checks
    live_state.py   the in-memory registry of running exams and their cameras
    camera.py       the exam camera's frame loop behind /ws/camera
    jobs.py         the grace window and the scheduled end, run by the ticker
    routes.py       /api/exams
    clips/          evidence clips (see its own docstring)

Moved here in refactor Steps 3h, 4a and 4b (docs/ARCHITECTURE_REFACTOR.md). The socket endpoints
stay in `app/ws.py`, and the ticker's loop in `app/ticker.py`.
"""
