# Marsad system design

These diagrams describe the behavior implemented in Marsad and the University SIS bundled with the repository. They cover external design, permissions, and the workflows that cross a system, role, or data boundary. The Mermaid sources are the editable reference for the previews.

## Contents

- [System context](#system-context)
- [Use cases and access](#use-cases-and-access)
- [Activity diagrams](#activity-diagrams)
- [Differences found in older documentation](#differences-found-in-older-documentation)
- [Scope and deployment notes](#scope-and-deployment-notes)
- [Editing and previewing](#editing-and-previewing)

## System context

Marsad federates sign-in with the University SIS and mirrors the reference data used for attendance and exams. The SIS owns university identities, credentials, roles, courses, sections, timetables, and enrollments. Marsad owns its tenant configuration, local platform accounts, face embeddings, attendance records, exam results, flags, clips, absence state, and notification logs. Each application uses its own database. The authorized roster drop is Marsad's write to the SIS. [Marsad SIS client](../../marsad/backend/app/core/sis_client/client.py) · [Marsad SQLAlchemy models](../../marsad/backend/app/models.py) · [SIS Prisma schema](../../SIS/backend_sis/src/prisma/schema.prisma)

Browser cameras provide enrollment photos and live JPEG frames. SMTP and Twilio WhatsApp are configurable outbound channels. Stock model weights can be fetched if needed and inference runs locally. [Camera stream hook](../../marsad/frontend/src/shared/hooks/useCameraStream.js) · [Notification channels](../../marsad/backend/app/core/notifications/channels.py) · [Face model loading](../../marsad/ML/mrsad_ml/recognition/infrastructure/loading/facenet_weights.py) · [YOLO weights](../../marsad/ML/mrsad_ml/proctoring/infrastructure/loading/yolo_weights.py)

[Context diagram source](context-diagram.mmd)

<!-- diagram: context-diagram.mmd -->

```mermaid
flowchart LR
    accTitle: Marsad system context
    student["Student"]
    instructor["Instructor"]
    director["Director"]
    admin["Platform Admin<br/>(administrator or partner)"]
    capture["Camera-equipped browser<br/>(local or paired exam station)"]
    marsad(["Marsad"])
    sis["University SIS<br/>(bundled Mock SIS implementation)"]
    smtp["SMTP email service"]
    twilio["Twilio WhatsApp service"]
    weights["Pretrained model repositories<br/>(when weights must be fetched)"]

    student <-->|Sign-in, dashboard and own records| marsad
    instructor <-->|Sign-in, attendance, exams, decisions and reports| marsad
    director <-->|University operations, policies and reports| marsad
    admin <-->|Local sign-in, tenants, sync and platform accounts| marsad
    capture <-->|Photos, JPEG frames, pairing and stream status| marsad
    marsad <-->|SIS sign-in, signed tokens and public key| sis
    marsad <-->|Academic reference and roster data; authorized drop and result| sis
    marsad -->|Student and instructor notices when configured| smtp
    marsad -->|Student and instructor notices when configured| twilio
    weights -->|Weights cached for local inference| marsad

    classDef system fill:#d8e8ff,stroke:#245399,color:#102443,stroke-width:2px
    classDef external fill:#eef2f7,stroke:#53657a,color:#17263a
    class marsad system
    class student,instructor,director,admin,capture,sis,smtp,twilio,weights external
```

## Use cases and access

The role diagram groups the operations shared by instructors and directors under **In-scope teaching access**. The API checks scope for each resource, so a link to an operation represents permission within its applicable scope. [Marsad routes](../../marsad/frontend/src/App.jsx) · [Authorization guards](../../marsad/backend/app/core/dependencies/guards.py) · [University scope rules](../../marsad/backend/app/core/identity/services/access.py)

| Actor | Implemented scope |
| --- | --- |
| Student | Uses SIS credentials and sees their dashboard and personal attendance and exam history. |
| Instructor | Takes attendance for their own sessions and works with assigned sections. An exam is manageable when it includes one of their assigned sections. Reports and clips have their own narrower scope checks. |
| Director | Works across their university. They also manage face enrollments and course absence thresholds, and can trigger their university's sync via the API. Academic roster and account administration takes place in the SIS console. |
| Platform Admin | A local administrator or partner can onboard, activate, configure and sync tenants, list platform accounts, add partners, and manage their own account. University operations require a university principal. |
| Paired camera station | Uses an exam's temporary code to bind a frame stream to that exam. |

University users can read course thresholds within their own university via the API. The UI exposes their configuration to directors. [Course policy controller](../../marsad/backend/app/features/absence_automation/controllers/absence_automation_controller.py) · [Course policy scope](../../marsad/backend/app/features/absence_automation/services/automation_config_service.py) · [Platform Admin routes](../../marsad/backend/app/features/admin/routes/admin_routes.py) · [SIS console routes](../../SIS/frontend_sis/src/App.jsx)

[Use case diagram source](use-case-diagram.mmd)

<!-- diagram: use-case-diagram.mmd -->

```mermaid
flowchart LR
    accTitle: Marsad use cases by actor
    student["Student"]
    instructor["Instructor"]
    director["Director"]
    admin["Platform Admin<br/>(administrator or partner)"]
    station["Paired camera station"]

    subgraph system["Marsad"]
        direction TB
        shared(["Use SIS sign-in, dashboard and help<br/>Read course thresholds via API"])
        own(["Read own attendance and exam record"])
        teachingScope["In-scope teaching access"]
        attendance(["Take, adjust and finalize attendance<br/>Manage extra sessions"])
        exams(["Start and manage exams<br/>Pair cameras and flag incidents"])
        review(["Confirm or dismiss proctoring events<br/>Play clips within evidence scope"])
        decisions(["Decide open drop prompts<br/>View scoped notification log"])
        reports(["View scoped reports and export CSV or Excel"])
        enrollment(["Enroll, verify or remove face embeddings"])
        policies(["Set course absence thresholds<br/>Request own-university sync via API"])
        platform(["Sign in locally<br/>Onboard, configure and sync tenants"])
        accounts(["List platform accounts and add partners<br/>Manage own profile, email and password"])
        pair(["Redeem exam code and upload live frames"])

        teachingScope --- attendance
        teachingScope --- exams
        teachingScope --- review
        teachingScope --- decisions
        teachingScope --- reports
    end

    student --- shared
    student --- own
    instructor --- shared
    director --- shared
    instructor --- teachingScope
    director --- teachingScope
    director --- enrollment
    director --- policies
    admin --- platform
    admin --- accounts
    station --- pair

    classDef actor fill:#eef2f7,stroke:#53657a,color:#17263a
    classDef common fill:#d8e8ff,stroke:#245399,color:#102443
    classDef scoped fill:#e0f2ed,stroke:#397468,color:#122f2a
    classDef specific fill:#f3e8ff,stroke:#6b4b8c,color:#322145
    class student,instructor,director,admin,station actor
    class shared common
    class teachingScope,attendance,exams,review,decisions,reports scoped
    class own,enrollment,policies,platform,accounts,pair specific
```

## Activity diagrams

The nine core workflows follow the requested system areas. Camera pairing has its own temporary authorization and stream lifecycle. SIS synchronization documents how the academic mirror is built and refreshed. SIS-hosted sign-in is included separately because its redirect flow is implemented independently of Marsad sign-in.

| Workflow | Coverage | Editable source |
| --- | --- | --- |
| [Federated authentication](activity-diagrams/README.md#federated-authentication) | Marsad's server-to-server SIS login and local Platform Admin sign-in. | [Mermaid](activity-diagrams/federated-authentication.mmd) |
| [Attendance session](activity-diagrams/README.md#attendance-session) | Timetable selection, capture, review and finalization. | [Mermaid](activity-diagrams/attendance-session.mmd) |
| [Face enrollment](activity-diagrams/README.md#face-enrollment) | Director capture, validation, duplicate handling and biometric storage. | [Mermaid](activity-diagrams/face-enrollment.mmd) |
| [Exam proctoring](activity-diagrams/README.md#exam-proctoring) | Exam setup, pre-attendance, AI monitoring and evidence capture. | [Mermaid](activity-diagrams/exam-proctoring.mmd) |
| [Proctoring event review](activity-diagrams/README.md#proctoring-event-review) | Review access, playback permission, human decisions and clip retention. | [Mermaid](activity-diagrams/proctoring-event-review.mmd) |
| [Absence management](activity-diagrams/README.md#absence-management) | Official counts, course policy, warnings and repeat drop prompts. | [Mermaid](activity-diagrams/absence-management.mmd) |
| [Student drop decision](activity-diagrams/README.md#student-drop-decision) | Confirmation, explicit refusal and the SIS-first drop transaction boundary. | [Mermaid](activity-diagrams/student-drop-decision.mmd) |
| [Notification workflow](activity-diagrams/README.md#notification-workflow) | In-app alerts and post-commit SMTP or WhatsApp delivery attempts. | [Mermaid](activity-diagrams/notification-workflow.mmd) |
| [Report generation](activity-diagrams/README.md#report-generation) | Personal history, teaching reports, filters and CSV or Excel exports. | [Mermaid](activity-diagrams/report-generation.mmd) |
| [Camera pairing](activity-diagrams/README.md#camera-pairing) | Code issuance, redemption and exam-scoped video ingestion. | [Mermaid](activity-diagrams/camera-pairing.mmd) |
| [SIS synchronization](activity-diagrams/README.md#sis-synchronization) | First sync on onboarding and subsequent authorized, scheduled and lazy refreshes. | [Mermaid](activity-diagrams/sis-synchronization.mmd) |
| [SIS-hosted sign-in](activity-diagrams/README.md#sis-hosted-sign-in) | The SIS director console and separate hosted relying-party sign-in. | [Mermaid](activity-diagrams/sis-hosted-sign-in.mmd) |

## Differences found in older documentation

| Previous description | Verified implementation |
| --- | --- |
| The [historical federation diagram](../../marsad/docs/architecture/Marsad_Federated_Diagram.png) shows an OIDC/PKCE browser redirect and a session cookie. The [SIS login page comment](../../SIS/frontend_sis/src/pages/Login.jsx) still names Marsad as a consumer of hosted sign-in. | Marsad posts to its own login API, forwards university credentials to the SIS API, verifies the returned RS256 bearer and uses browser session storage. The old Marsad callback route leads to sign-in. [Marsad login service](../../marsad/backend/app/features/identity/services/login_service.py) · [Browser routes](../../marsad/frontend/src/App.jsx) · [Session storage](../../marsad/frontend/src/shared/auth/session.js) |
| The [project overview](../../marsad/docs/project-overview.md#34-absence-automation-spec-46) gives instructors and directors threshold editing and lists a manual absent mark as an immediate trigger. | Threshold writes require a director. Manual lecture marks remain draft until finalization. Finalization and exam absence handling invoke the automation. [Policy and prompt controller](../../marsad/backend/app/features/absence_automation/controllers/absence_automation_controller.py) · [Manual record controller](../../marsad/backend/app/features/attendance/controllers/record_controller.py) · [Finalize controller](../../marsad/backend/app/features/attendance/controllers/session_controller.py) |
| The [project overview](../../marsad/docs/project-overview.md#33-exam-proctoring-instructor) describes instructor-only decisions and describes a clip as part of each flag. | Reviews accept any teaching user who can manage the exam, including directors. Evidence has its own permission, availability and retention checks. [Event controller](../../marsad/backend/app/features/proctoring/controllers/event_controller.py) · [Clip service](../../marsad/backend/app/features/proctoring/clips/services/clip_service.py) |
| The [project overview](../../marsad/docs/project-overview.md#34-absence-automation-spec-46) describes Yes as followed by the SIS call and summarizes an SIS failure as leaving everything unchanged locally. | The client first requires confirmation. A refused or unreachable SIS leaves local enrollment intact and persists a retryable prompt failure and its reason. [Dashboard prompt](../../marsad/frontend/src/features/dashboard/components/DropPrompts.jsx) · [Decision service](../../marsad/backend/app/features/absence_automation/services/drop_decision_service.py) |
| The [overview's report section](../../marsad/docs/project-overview.md#36-reports-always-pulled) lists daily and semester summaries, exam reporting and history. | The current teaching workspace adds the Overview, Attendance Matrix, Students, Exams and Sessions views and scoped CSV and Excel exports. Legacy report endpoints remain available. [Report workspace](../../marsad/frontend/src/features/reporting/components/ReportsWorkspace.jsx) · [Export routes](../../marsad/backend/app/features/reporting/workspace/routes/export_routes.py) |

## Scope and deployment notes

| Item outside the workflow set | Implementation boundary |
| --- | --- |
| OAuth/OIDC exchange, a Marsad-hosted sign-up flow, and platform-wide editing of university users | Marsad uses verified SIS tokens and local platform accounts. University user and academic data maintenance belongs to the SIS administration console. Its individual CRUD screens are outside the Marsad activity diagrams. |
| Automatic expulsion, autonomous cheating verdicts, and emailed report or video attachments | A teaching user decides the drop and reviews exam flags. Report downloads and evidence playback are initiated by authorized viewers. |
| Eye-gaze, browser-tab surveillance, or audio monitoring | The AI proctoring rules operate on camera frames and the three implemented visual conditions. [Proctoring event types](../../marsad/ML/mrsad_ml/proctoring/domain/event_types.py) |
| Model training, CI deployment, and individual settings form interactions | The workflow set covers application behavior. Existing [ML notes](../../marsad/docs/ml.md), [deployment documentation](../../marsad/docs/deployment.md), and [numbered design diagrams and ERDs](../../marsad/docs/design/) provide additional context. |

The source establishes the available integrations and checks. A running deployment's configured notification channels, model weights, camera permissions, encoder availability, and clip retention can vary. The diagrams use roles and data types throughout so they can be shared without student data or credentials.

## Editing and previewing

- Edit the linked `.mmd` source. From the repository root, run `node docs/design/sync-previews.mjs` to update the two Markdown pages, then run `node docs/design/sync-previews.mjs --check` to verify that every source has an identical preview. The script uses Node's built-in modules.
- Open this README or the [activity previews](activity-diagrams/README.md) on GitHub. In VS Code with Mermaid Markdown support, open the Markdown preview with **Ctrl+Shift+V** on Windows. [GitHub Mermaid documentation](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/creating-diagrams) · [VS Code Mermaid preview](https://code.visualstudio.com/updates/v1_121/)
- In Draw.io, use **Arrange → Insert → Mermaid**, paste the contents of the source file, and choose **Diagram** for editable Draw.io shapes or **Image** for an SVG with embedded Mermaid. Apply lasting changes to the repository's source. [Draw.io Mermaid import](https://www.drawio.com/docs/manual/insert/insert-mermaid/)

In activity diagrams, rounded endpoints mark starts and outcomes, rectangles show actions, and diamonds show labelled decisions. Red indicates a refusal or failure, blue an endpoint or shared area, and gold a decision. Dashed links show conditional evidence or exception paths. In the structural diagrams, an enclosing box marks a system boundary, stadiums mark use cases, and lines connect actors to permitted operations. Each state is also identified by text.
