from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, PageBreak, ListFlowable, ListItem
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER

styles = getSampleStyleSheet()

navy = colors.HexColor("#122447")
accent = colors.HexColor("#2c4a7c")
lightgray = colors.HexColor("#f2f4f8")
midgray = colors.HexColor("#777777")

title_style = ParagraphStyle("TitleCustom", parent=styles["Title"], fontSize=24, leading=28,
                              textColor=navy, spaceAfter=4, alignment=TA_CENTER)
subtitle_style = ParagraphStyle("SubtitleCustom", parent=styles["Normal"], fontSize=13, leading=17,
                                 textColor=colors.HexColor("#444444"), alignment=TA_CENTER, spaceAfter=4)
coursecode_style = ParagraphStyle("CourseCode", parent=styles["Normal"], fontSize=11, leading=14,
                                   textColor=accent, alignment=TA_CENTER, spaceAfter=20)
h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=15, leading=19, textColor=navy,
                     spaceBefore=20, spaceAfter=8)
h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11, leading=15, textColor=accent,
                     spaceBefore=8, spaceAfter=4)
body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=10, leading=15, spaceAfter=8,
                       alignment=TA_LEFT)
bullet_style = ParagraphStyle("Bullet", parent=body, leftIndent=14, spaceAfter=3)
flow_style = ParagraphStyle("Flow", parent=body, fontName="Courier", fontSize=8.3, leading=12,
                             textColor=navy, backColor=lightgray, borderPadding=8, spaceBefore=4,
                             spaceAfter=10)
note_style = ParagraphStyle("Note", parent=body, fontSize=9.3, leading=13, textColor=midgray,
                             backColor=lightgray, borderPadding=8, spaceBefore=4, spaceAfter=10)


def bullets(items):
    return ListFlowable(
        [ListItem(Paragraph(i, bullet_style), bulletColor=accent) for i in items],
        bulletType="bullet", start="•", leftIndent=16, spaceBefore=2, spaceAfter=8
    )


story = []

# ============================================================
# TITLE PAGE
# ============================================================
story.append(Spacer(1, 60))
story.append(Paragraph("Mrsad", title_style))
story.append(Paragraph("AI-Assisted Attendance and Exam Proctoring Platform", subtitle_style))
story.append(Paragraph("CSIS290 — Project Proposal", coursecode_style))
story.append(Spacer(1, 20))
story.append(HRFlowable(width="60%", thickness=1, color=colors.HexColor("#cccccc"), hAlign="CENTER"))
story.append(Spacer(1, 30))

members_table = Table(
    [
        [Paragraph("<b>Name</b>", body), Paragraph("<b>Student ID</b>", body)],
        [Paragraph("Miled Issa", body), Paragraph("A2320202", body)],
        [Paragraph("Abdallah El Mawas", body), Paragraph("A2310375", body)],
        [Paragraph("George Frangieh", body), Paragraph("A2312951", body)],
    ],
    colWidths=[3.2 * inch, 2.2 * inch],
    style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, lightgray]),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ])
)
story.append(members_table)
story.append(PageBreak())

# ============================================================
# 1. PROJECT GROUP MEMBER(S)
# ============================================================
story.append(Paragraph("1. Project Group Member(s)", h1))
story.append(Paragraph("Names &amp; IDs:", h2))
story.append(bullets([
    "Miled Issa — A2320202",
    "Abdallah El Mawas — A2310375",
    "George Frangieh — A2312951",
]))

# ============================================================
# 2. PROJECT ABSTRACT
# ============================================================
story.append(Paragraph("2. Project Abstract", h1))
story.append(Paragraph("Brief Description (≤ 50 words):", h2))
story.append(Paragraph(
    "Mrsad is an AI-assisted platform that automates classroom attendance and assists exam "
    "proctoring using face recognition and computer vision. It integrates with a university's "
    "existing Student Information System to retrieve student, course, and instructor data, "
    "keeping Mrsad focused entirely on attendance, proctoring, and reporting.",
    body
))

# ============================================================
# 3. INTRODUCTION
# ============================================================
story.append(Paragraph("3. Introduction", h1))
story.append(Paragraph("Project Overview:", h2))
story.append(Paragraph(
    "Universities rely heavily on manual processes for two recurring, time-consuming tasks: "
    "recording classroom attendance and monitoring examinations. Manual roll calls consume "
    "class time and are prone to error or proxy attendance, while a single instructor "
    "proctoring an exam cannot simultaneously observe every student throughout a session, "
    "particularly in larger classes.",
    body
))
story.append(Paragraph(
    "Mrsad addresses both problems through a single platform built around passive, camera-based "
    "AI. For attendance, a classroom webcam continuously observes the room; when an enrolled "
    "student is recognized, they are automatically marked present for the active session — no "
    "action is required from the student. For examinations, the same underlying camera "
    "infrastructure performs an automatic pre-attendance check at the start of the exam "
    "(identifying who is present versus absent) and then continuously monitors the session "
    "for a small set of well-defined, potentially suspicious behaviors (a second person entering "
    "frame, a phone becoming visible, or a student's face disappearing for an extended period). "
    "Every AI-generated proctoring event is treated as a flag for the instructor to review — the "
    "system never independently determines that a student has cheated; that judgment always "
    "remains with the instructor.",
    body
))
story.append(Paragraph(
    "A key architectural decision distinguishes Mrsad from a typical student-project attendance "
    "system: Mrsad does <b>not</b> implement its own student/course/instructor administration "
    "from scratch. In any real university, this data already exists in a Student Information "
    "System (SIS). To reflect this honestly and to keep the project properly scoped, Mrsad "
    "integrates with a university's SIS through an API rather than duplicating that "
    "administrative functionality. For this project, a lightweight dummy SIS website simulates "
    "that real-world system — administrators enter universities, students, courses, sections, "
    "and instructors there, and Mrsad consumes that data through an API, exactly as it would "
    "consume a real university's SIS in production. This separation of concerns allows the "
    "project's engineering effort to concentrate entirely on Mrsad's actual value: attendance "
    "automation, AI-assisted proctoring, and reporting.",
    body
))

# ============================================================
# 4. MOTIVATION AND SCOPE
# ============================================================
story.append(Paragraph("4. Motivation and Scope", h1))
story.append(Paragraph("Motivation:", h2))
story.append(Paragraph(
    "The motivation behind Mrsad is both practical and technical. Practically, attendance "
    "tracking and exam monitoring are real, recurring burdens for instructors — time spent on "
    "roll calls is time not spent teaching, and a single proctor genuinely cannot watch every "
    "student at once during an exam. Technically, the project offers the opportunity to apply "
    "deep learning (specifically, metric/embedding-based face recognition and object detection) "
    "to a concrete, verifiable problem, with a clear evaluation methodology (verification "
    "accuracy, false accept/reject rates) rather than a purely subjective outcome.",
    body
))
story.append(Paragraph("Scope:", h2))
story.append(Paragraph("In scope for this project:", body))
story.append(bullets([
    "Passive, camera-based classroom attendance using a fine-tuned face-recognition model",
    "AI-assisted exam proctoring: automatic pre-attendance check, followed by continuous "
    "monitoring for three defined event types (face not visible, multiple people, phone detected)",
    "Configurable, per-course absence automation (warning letters and a drop-decision workflow, "
    "delivered via email and WhatsApp)",
    "In-platform reporting: post-exam reports, daily absence digests, and end-of-semester "
    "absence summaries, filterable by semester and course",
    "Role-Based Access Control across four roles: Platform Admin, University Admin/Director, "
    "Instructor, and Student",
    "Integration with a dummy SIS (built for this project) via API, simulating how Mrsad would "
    "connect to a real university's existing SIS in production",
]))
story.append(Paragraph("Assumptions:", body))
story.append(bullets([
    "Reasonable camera placement and classroom lighting are available for testing and "
    "demonstration",
    "The MVP is demonstrated with a single classroom camera; the architecture supports "
    "additional cameras, but multi-camera identity fusion is not a core deliverable",
    "Student, course, and instructor master data originates from the dummy SIS rather than "
    "being manually entered into Mrsad directly",
]))
story.append(Paragraph("Out of scope:", body))
story.append(bullets([
    "General university administration (course catalog design, grading, scheduling, "
    "financial records) — this remains the responsibility of the (simulated) SIS, not Mrsad",
    "Advanced proctoring behaviors beyond the three defined event types (e.g., gaze/head-pose "
    "analysis) — noted as future work",
    "Production-scale deployment across many universities — the platform is architected to "
    "support multi-tenancy, but is demonstrated at single-university, single/few-classroom scale",
]))

# ============================================================
# 5. RELATED WORK
# ============================================================
story.append(Paragraph("5. Related Work", h1))
story.append(Paragraph("Similar Systems:", h2))
story.append(Paragraph(
    "Face-recognition-based attendance has been an active area of academic research for over a "
    "decade, with published systems ranging from classical approaches (Haar-cascade or LBPH-based "
    "face detection) to modern deep-learning pipelines built on convolutional neural networks. "
    "Recurring themes in this literature include robustness to lighting and occlusion, "
    "duplicate-detection handling when multiple cameras are used, and integration with "
    "notification mechanisms such as SMS or email once attendance is recorded. Mrsad follows "
    "this same general approach — passive, webcam-based recognition rather than an active "
    "check-in step — but distinguishes itself by using a modern angular-margin loss "
    "(ArcFace-style) for the recognition model rather than older classical techniques, and by "
    "combining attendance with a genuinely integrated proctoring and reporting workflow rather "
    "than treating attendance as a standalone feature.",
    body
))
story.append(Paragraph(
    "On the proctoring side, commercial remote-exam-monitoring products such as Proctorio are "
    "widely deployed at universities. These systems typically verify a test-taker's identity at "
    "the start of an exam, then monitor the session for irregularities — such as leaving the "
    "camera frame, a second person appearing, or unusual browser activity — flagging incidents "
    "for later instructor review rather than making an automatic determination of cheating. "
    "Mrsad adopts the same human-in-the-loop philosophy, but differs in deployment context: "
    "commercial proctoring tools are generally designed for remote, individually-taken online "
    "exams monitored through a personal webcam and browser lockdown, whereas Mrsad is designed "
    "for in-person, in-classroom exams monitored through classroom-installed cameras, and is "
    "tightly integrated with the same underlying attendance/recognition infrastructure rather "
    "than operating as a separate, exam-only tool.",
    body
))

# ============================================================
# 6. SYSTEM ARCHITECTURE
# ============================================================
story.append(Paragraph("6. System Architecture", h1))
story.append(Paragraph("Basic Architecture:", h2))
story.append(Paragraph(
    "The architecture is deliberately split into two independent systems, connected only "
    "through a defined API — this is the separation of concerns described in Section 3.",
    body
))
story.append(Paragraph(
    "Dummy SIS Website  (Student, 1994; simulates the university's real SIS)<br/>"
    "  - Admin enters: universities, students, courses, sections,<br/>"
    "    instructors, and section enrollments<br/>"
    "        │<br/>"
    "        ▼   REST API  (/sis/students, /sis/courses, /sis/sections, ...)<br/>"
    "MRSAD BACKEND  (FastAPI)<br/>"
    "        │<br/>"
    "        ├──▶ Syncs SIS data into Mrsad's own database<br/>"
    "        │     (students, courses, sections, instructors)<br/>"
    "        │<br/>"
    "        ├──▶ AI Worker<br/>"
    "        │       ├── Recognition Pipeline (face detect → fine-tuned<br/>"
    "        │       │   embedder → cosine match) — ATTENDANCE<br/>"
    "        │       └── Proctoring Pipeline (YOLO person/phone detect<br/>"
    "        │           + face-presence check) — EXAM PROCTORING<br/>"
    "        │<br/>"
    "        ├──▶ Absence Automation + Notification Service<br/>"
    "        │       (Email + WhatsApp)<br/>"
    "        │<br/>"
    "        └──▶ Reporting Engine (post-exam / daily / semester)<br/>"
    "        │<br/>"
    "        ▼<br/>"
    "PostgreSQL + pgvector<br/>"
    "  (Mrsad-owned data: face embeddings, attendance records,<br/>"
    "   proctoring events, notifications log, reports)<br/>"
    "        │<br/>"
    "        ▼<br/>"
    "React Dashboard  (Admin / Director / Instructor / Student)",
    flow_style
))
story.append(Paragraph(
    "This split means the dummy SIS is the single source of truth for <i>who</i> exists "
    "(universities, people, courses, rosters), while Mrsad is the single source of truth for "
    "<i>what happened</i> (attendance, proctoring events, notifications, and reports derived "
    "from them). Replacing the dummy SIS with a real university's SIS in the future would "
    "require no changes to Mrsad's core logic — only a new integration adapter against that "
    "SIS's actual API.",
    body
))

# ============================================================
# 7. GOALS AND OBJECTIVES
# ============================================================
story.append(Paragraph("7. Goals and Objectives", h1))
story.append(Paragraph("Final Outcome:", h2))
story.append(Paragraph("By the end of the project, Mrsad is expected to provide:", body))
story.append(bullets([
    "A fine-tuned face-recognition model (based on a pretrained backbone, adapted with an "
    "ArcFace-style angular margin loss), evaluated on the LFW benchmark with reported "
    "verification accuracy, false accept rate, and false reject rate",
    "Passive, single-camera live attendance with duplicate-detection handling, supporting "
    "single-section and combined-section sessions",
    "Exam proctoring sessions with automatic pre-attendance and continuous monitoring for three "
    "defined event types, each event routed to the instructor as a flag for review, never an "
    "automatic accusation",
    "Configurable, per-course absence automation with warning letters and a drop-decision "
    "workflow, delivered via email and WhatsApp",
    "An in-platform reporting section (post-exam, daily, end-of-semester), filterable by "
    "semester and course",
    "Enforced RBAC across four roles, including department-wide access for University "
    "Admins/Directors and course-scoped access for Instructors",
    "A working dummy SIS website and API that supplies Mrsad with realistic student, course, "
    "and instructor data, demonstrating the intended separation of concerns",
]))

# ============================================================
# 8. INDIVIDUAL TASKS
# ============================================================
story.append(Paragraph("8. Individual Tasks (for Group Projects)", h1))
story.append(Paragraph("Task Assignment:", h2))
story.append(Paragraph(
    "Work is divided along the system's natural architectural boundaries (Section 6), so each "
    "member owns a coherent vertical slice rather than fragments of unrelated features. This "
    "division is proposed based on the project's structure and can be adjusted by the team "
    "according to individual strengths and interests.",
    note_style
))

task_table = Table(
    [
        [Paragraph("<b>Member</b>", body), Paragraph("<b>Role</b>", body), Paragraph("<b>Responsibilities</b>", body)],
        [
            Paragraph("Miled Issa", body),
            Paragraph("AI / Computer Vision Engineer", body),
            Paragraph(
                "Face-recognition dataset preparation, fine-tuning the recognition model "
                "(ArcFace-style loss), LFW evaluation, integration of pretrained proctoring "
                "detectors (YOLO, face-presence check), attendance/proctoring decision logic "
                "(dedup, cooldown, event thresholds).", body)
        ],
        [
            Paragraph("Abdallah El Mawas", body),
            Paragraph("Backend & Integration Engineer", body),
            Paragraph(
                "FastAPI backend, database schema, authentication and RBAC enforcement, the "
                "dummy SIS website and its API, Mrsad's SIS-sync integration layer, absence "
                "automation logic, and the email/WhatsApp notification services.", body)
        ],
        [
            Paragraph("George Frangieh", body),
            Paragraph("Frontend & Reporting Engineer", body),
            Paragraph(
                "React dashboard for all four roles, live camera/attendance views, real-time "
                "WebSocket alerts for proctoring events, and the in-platform reporting section "
                "(post-exam, daily, and end-of-semester views).", body)
        ],
    ],
    colWidths=[1.3 * inch, 1.7 * inch, 3.1 * inch],
    style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, lightgray]),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ])
)
story.append(task_table)
story.append(Spacer(1, 6))
story.append(Paragraph(
    "All three members jointly own integration testing, the system architecture, and final "
    "documentation, since these require a shared understanding of the whole system rather than "
    "a single owner.",
    body
))

story.append(PageBreak())

# ============================================================
# 9. GANTT CHART
# ============================================================
story.append(Paragraph("9. Gantt Chart", h1))
story.append(Paragraph("Project Timeline:", h2))
story.append(Paragraph(
    "The timeline below assumes a 14-week semester beginning Monday, September 14, 2026 — "
    "adjust all dates to the actual academic calendar once confirmed. Tasks shown in the same "
    "week range run in parallel across members; tasks that only begin once an earlier task "
    "completes are noted as dependent below the chart.",
    note_style
))

tasks = [
    ("Requirements & Architecture", 1, 2, "All"),
    ("Dummy SIS Website + Mock API", 2, 4, "Abdallah"),
    ("DB Schema, Auth & RBAC Core", 3, 6, "Abdallah"),
    ("Face Recognition Dataset Prep & Fine-Tuning", 2, 6, "Miled"),
    ("Model Evaluation (LFW) & Iteration", 6, 8, "Miled"),
    ("Frontend Dashboard Shell & RBAC-Aware UI", 4, 9, "George"),
    ("Attendance Pipeline Integration (1 camera)", 6, 9, "Miled + Abdallah"),
    ("Proctoring Pipeline Integration (YOLO + rules)", 7, 9, "Miled + Abdallah"),
    ("Absence Automation & Notifications", 8, 10, "Abdallah"),
    ("Reporting Module (post-exam/daily/semester)", 9, 11, "George + Abdallah"),
    ("Integration Testing & System Evaluation", 11, 12, "All"),
    ("Documentation & Defense Preparation", 12, 14, "All"),
]

num_weeks = 14
header_row = ["Task"] + [f"W{w}" for w in range(1, num_weeks + 1)]
gantt_data = [header_row]
for name, start, end, owner in tasks:
    row = [Paragraph(name, ParagraphStyle("GanttTask", parent=body, fontSize=7.5, leading=9, spaceAfter=0))]
    for w in range(1, num_weeks + 1):
        row.append("")
    gantt_data.append(row)

col_widths = [1.75 * inch] + [0.295 * inch] * num_weeks
gantt_table = Table(gantt_data, colWidths=col_widths, rowHeights=[16] + [16] * len(tasks))

gantt_style_cmds = [
    ("BACKGROUND", (0, 0), (-1, 0), navy),
    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
    ("FONTSIZE", (0, 0), (-1, 0), 6.5),
    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#dddddd")),
    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ("ALIGN", (1, 0), (-1, -1), "CENTER"),
    ("TOPPADDING", (0, 0), (-1, -1), 2),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ("LEFTPADDING", (0, 0), (-1, -1), 3),
]
for i, (name, start, end, owner) in enumerate(tasks):
    row_idx = i + 1
    for w in range(start, end + 1):
        gantt_style_cmds.append(("BACKGROUND", (w, row_idx), (w, row_idx), accent))
gantt_table.setStyle(TableStyle(gantt_style_cmds))
story.append(gantt_table)
story.append(Spacer(1, 10))

# Task -> date range table
date_rows = [[Paragraph("<b>Task</b>", body), Paragraph("<b>Start</b>", body),
              Paragraph("<b>End</b>", body), Paragraph("<b>Owner(s)</b>", body)]]
import datetime
semester_start = datetime.date(2026, 9, 14)
for name, start, end, owner in tasks:
    start_date = semester_start + datetime.timedelta(weeks=start - 1)
    end_date = semester_start + datetime.timedelta(weeks=end - 1, days=6)
    date_rows.append([
        Paragraph(name, ParagraphStyle("DateTask", parent=body, fontSize=8.3, leading=11, spaceAfter=0)),
        Paragraph(start_date.strftime("%b %d, %Y"), ParagraphStyle("D", parent=body, fontSize=8.3, leading=11, spaceAfter=0)),
        Paragraph(end_date.strftime("%b %d, %Y"), ParagraphStyle("D", parent=body, fontSize=8.3, leading=11, spaceAfter=0)),
        Paragraph(owner, ParagraphStyle("D", parent=body, fontSize=8.3, leading=11, spaceAfter=0)),
    ])

date_table = Table(date_rows, colWidths=[2.5 * inch, 1.15 * inch, 1.15 * inch, 1.4 * inch])
date_table.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), navy),
    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#dddddd")),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, lightgray]),
    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ("TOPPADDING", (0, 0), (-1, -1), 4),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ("LEFTPADDING", (0, 0), (-1, -1), 5),
]))
story.append(date_table)
story.append(Spacer(1, 8))
story.append(Paragraph("Key dependencies (serial):", h2))
story.append(bullets([
    "Dummy SIS + Mock API must reach a usable state before the SIS-sync layer inside the "
    "Backend can be meaningfully tested end-to-end",
    "Model Evaluation depends on Fine-Tuning being complete (needs a trained checkpoint to "
    "evaluate)",
    "Attendance and Proctoring Pipeline Integration depend on both the AI components "
    "(fine-tuned model, evaluation) and the Backend core (DB schema, auth) being in place",
    "Reporting Module depends on Attendance and Proctoring events actually being recorded, "
    "since reports are queries over that data",
    "Integration Testing depends on all core features being functionally complete",
]))

# ============================================================
# 10. FUTURE WORK
# ============================================================
story.append(Paragraph("10. Future Work", h1))
story.append(Paragraph("Possible Extensions:", h2))
story.append(bullets([
    "Replacing the dummy SIS with a real integration adapter against an actual university SIS",
    "Multi-camera identity fusion for larger classrooms with more complex coverage requirements",
    "Additional proctoring behaviors, such as head-pose/gaze analysis, evaluated carefully for "
    "false-positive risk before inclusion",
    "Analytics dashboards surfacing attendance trends and classroom utilization over time",
    "A mobile companion app for instructors and students",
    "Productizing the platform for multiple universities as a hosted, multi-tenant SaaS offering",
]))

# ============================================================
# 11. TOOLS AND TECHNOLOGIES
# ============================================================
story.append(Paragraph("11. Tools and Technologies", h1))
story.append(Paragraph("Tools/Technologies List:", h2))
story.append(bullets([
    "<b>AI / Computer Vision:</b> Python, PyTorch, OpenCV, a fine-tuned InceptionResnetV1 "
    "backbone with an ArcFace-style loss head, pretrained YOLO for object/person detection",
    "<b>Backend:</b> FastAPI, PostgreSQL with the pgvector extension, WebSockets for real-time "
    "alerts",
    "<b>Frontend:</b> React",
    "<b>Dummy SIS:</b> a lightweight mock web application (FastAPI/Flask backend with a simple "
    "form-based UI) simulating a university's Student Information System",
    "<b>Notifications:</b> SMTP for email, Twilio's WhatsApp API for WhatsApp messages",
    "<b>Model Training:</b> Google Colab Pro (cloud GPU), Kaggle-hosted CASIA-WebFace subset "
    "for fine-tuning, LFW dataset for evaluation",
    "<b>Infrastructure:</b> Docker for containerized deployment, Git/GitHub for version control",
]))

# ============================================================
# 12. RESOURCES
# ============================================================
story.append(Paragraph("12. Resources", h1))
story.append(Paragraph("Critical Resources:", h2))
story.append(bullets([
    "<b>Cloud compute:</b> Google Colab Pro subscription, for fine-tuning and evaluating the "
    "face-recognition model",
    "<b>Datasets:</b> CASIA-WebFace subset (Kaggle) for fine-tuning; LFW pairs benchmark for "
    "evaluation",
    "<b>Hardware:</b> at least one USB webcam for live testing and the classroom demonstration",
    "<b>External services:</b> a Twilio account (WhatsApp API access) and an SMTP-capable email "
    "account for notification testing",
    "<b>Testing environment:</b> access to a classroom or similar space for camera-placement "
    "and lighting testing ahead of the final demonstration",
    "<b>Project Supervisor:</b> [Name / contact — to be confirmed], for guidance and milestone "
    "reviews throughout the semester",
]))

story.append(Spacer(1, 20))
story.append(HRFlowable(width="100%", thickness=0.75, color=colors.HexColor("#cccccc")))
story.append(Spacer(1, 6))
story.append(Paragraph(
    "Mrsad — CSIS290 Project Proposal — Miled Issa, Abdallah El Mawas, George Frangieh",
    ParagraphStyle("Footer", parent=body, fontSize=8.5, textColor=midgray, alignment=TA_CENTER)
))

doc = SimpleDocTemplate(
    "Mrsad_CSIS290_Project_Proposal.pdf",
    pagesize=letter,
    topMargin=0.7 * inch, bottomMargin=0.7 * inch,
    leftMargin=0.75 * inch, rightMargin=0.75 * inch,
    title="Mrsad - CSIS290 Project Proposal"
)
doc.build(story)
print("done")