# The SIS side (reference)

Marsad never reads the SIS's database; it calls the SIS's HTTP API
(the SIS calls are drawn in [act-sis-sync.svg](../../behavior/activity/act-sis-sync.svg)) and keeps its own mirror. This page
shows the mock SIS's schema, for reference, and how each part maps onto Marsad's tables. The mock
SIS lives in `SIS/` and is deliberately left as it is; its schema is
`SIS/backend_sis/src/prisma/schema.prisma`.

## The mock SIS's schema

```mermaid
%%{init: {'theme':'base','themeVariables':{'fontFamily':'Segoe UI, Helvetica, Arial, sans-serif','fontSize':'13px','primaryColor':'#e5e7eb','primaryBorderColor':'#4b5563','primaryTextColor':'#111827','lineColor':'#8b949e','textColor':'#0f172a','edgeLabelBackground':'#f8fafc','attributeBackgroundColorOdd':'#ffffff','attributeBackgroundColorEven':'#f3f4f6','tertiaryColor':'#f8fafc'}}}%%
erDiagram
    universities {
        uuid id PK
        string name
        string logo_url "nullable"
        timestamptz created_at
    }
    semesters {
        uuid id PK
        uuid university_id FK
        string name
        date start_date
        date end_date
    }
    users {
        uuid id PK
        uuid university_id FK
        string email UK
        string password_hash
        enum role "director, instructor, student"
        string phone "nullable"
        timestamptz created_at
    }
    students {
        uuid id PK
        uuid user_id FK,UK
        string name
        string student_number
        enum status "active, inactive"
    }
    instructors {
        uuid id PK
        uuid user_id FK,UK
        string name
    }
    directors {
        uuid id PK
        uuid user_id FK,UK
        string name
        string department "nullable"
    }
    courses {
        uuid id PK
        uuid university_id FK
        string course_code
        string course_name
    }
    course_sections {
        uuid id PK
        uuid course_id FK
        uuid semester_id FK
        string section_name
        uuid instructor_id FK "nullable"
        string room "nullable"
    }
    section_schedule {
        uuid id PK
        uuid section_id FK
        enum day_of_week
        time start_time
        time end_time
    }
    section_enrollments {
        uuid id PK
        uuid student_id FK
        uuid section_id FK
        timestamptz enrolled_at
        enum status "enrolled, dropped"
        timestamptz dropped_at "nullable"
    }
    universities ||--o{ semesters : "university_id"
    universities ||--o{ users : "university_id"
    universities ||--o{ courses : "university_id"
    users ||--o| students : "user_id"
    users ||--o| instructors : "user_id"
    users ||--o| directors : "user_id"
    courses ||--o{ course_sections : "course_id"
    semesters ||--o{ course_sections : "semester_id"
    instructors |o--o{ course_sections : "instructor_id"
    course_sections ||--o{ section_schedule : "section_id"
    course_sections ||--o{ section_enrollments : "section_id"
    students ||--o{ section_enrollments : "student_id"
```

*The mock SIS's ERD (grey: an external system). Each user is at most one student, instructor or
director; passwords live only here.*

## What Marsad mirrors

| SIS | Marsad table | Notes |
|---|---|---|
| `universities` | `universities` | Marsad's row is created at onboarding (`sis_university_id`, timezone, active flag); the name comes from the SIS. The logo is fetched live and never stored. |
| `semesters` | `semesters` | `sis_semester_id` |
| `users` + `students` | `students` | `sis_student_id`, `sis_user_id`, name, number, email, phone, status |
| `users` + `instructors` | `instructors` | `sis_instructor_id`, `sis_user_id`, name, email, phone |
| `users` + `directors` | — | not mirrored: a director is known only from the verified token |
| `courses` | `courses` | `sis_course_id` |
| `course_sections` | `course_sections` | `sis_section_id`; `instructor_id` mapped to Marsad's instructor |
| `section_schedule` | `section_schedule` | `sis_schedule_id`; local times in the university's timezone |
| `section_enrollments` | `section_enrollments` | the roster; Marsad sets `dropped` only after a successful SIS drop |
| assigned sections | `instructor_assignments` | from `GET /instructors/:id/assigned-sections` |
| `users.password_hash` | — | **never** leaves the SIS |

The sync is drawn in [act-sis-sync.svg](../../behavior/activity/act-sis-sync.svg).
