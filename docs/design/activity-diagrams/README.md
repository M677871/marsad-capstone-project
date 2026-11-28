# Marsad activity diagrams

[Back to system design and workflow index](../README.md)

## Federated authentication

The Marsad API uses a single sign-in from its home page. A recognized local platform account takes the bcrypt and HS256 path. For university users, Marsad forwards the submitted credentials to the SIS and uses the SIS public key and expected claims to verify the RS256 token. The browser keeps the appropriate bearer in session storage. Protected requests enforce the token type and current permissions. If a student or instructor is missing from the local mirror, Marsad may attempt a throttled sync before denying access. [Mermaid source](federated-authentication.mmd) · [Login service](../../../marsad/backend/app/features/identity/services/login_service.py) · [Principal resolution](../../../marsad/backend/app/core/identity/services/principal.py) · [Login tests](../../../marsad/backend/tests/test_login.py)

<!-- diagram: activity-diagrams/federated-authentication.mmd -->

```mermaid
flowchart TB
    accTitle: Federated authentication and local platform sign-in
    start([Open Marsad sign-in])
    submit["Enter credentials in Marsad<br/>POST /api/auth/login"]
    validate{"Valid input and within limits?"}
    local{"Local platform account?"}
    bcrypt{"Password matches?"}
    adminToken["Issue Marsad HS256 Platform Admin bearer<br/>Store it in browser sessionStorage"]
    sisAuth["Forward credentials server to server<br/>SIS POST /auth/login checks credentials and active student status"]
    sisResult{"SIS issued token?"}
    verify{"SIS key verifies RS256 and claims?"}
    universityToken["Return SIS bearer unchanged<br/>Store it in browser sessionStorage"]
    profile["Resolve active onboarded tenant and eligible SIS profile<br/>Attempt lazy sync for a missing student or instructor"]
    adminGuard{"Local bearer and account valid?"}
    universityGuard{"University access allowed?"}
    platform([Open Platform Admin console])
    university([Open university dashboard with SIS role and scope])
    refusal([Show sign-in or access error])

    start --> submit --> validate
    validate -->|Yes| local
    validate -->|No| refusal
    local -->|Yes| bcrypt
    local -->|No| sisAuth --> sisResult
    bcrypt -->|Yes| adminToken -->|Protected admin request| adminGuard
    bcrypt -->|No| refusal
    sisResult -->|Token issued| verify
    sisResult -->|Refused or unavailable| refusal
    verify -->|Yes| universityToken -->|Protected university request| profile --> universityGuard
    verify -->|No| refusal
    adminGuard -->|Yes| platform
    adminGuard -->|No| refusal
    universityGuard -->|Yes| university
    universityGuard -->|No| refusal

    classDef terminal fill:#d8e8ff,stroke:#245399,color:#102443
    classDef decision fill:#fff1cf,stroke:#90631b,color:#412b0c
    classDef failure fill:#fbe5e6,stroke:#904652,color:#481b24
    class start,platform,university terminal
    class validate,local,bcrypt,sisResult,verify,adminGuard,universityGuard decision
    class refusal failure
```

## Attendance session

The Attendance screen selects the current timetable match in the university's time zone, including eligible extra sessions and combined sections. Live recognition is restricted to enrolled students in that session and compatible embeddings. Match thresholds, time-based confirmation, and ambiguity rules decide whether to add a mark, suggest a match, or ignore the sighting. Staff can review active or ended sessions before finalization. A manually entered absence is included once the lecture is finalized. Only the explicit finalize operation settles the lecture and runs absence automation. [Mermaid source](attendance-session.mmd) · [Attendance screen](../../../marsad/frontend/src/features/attendance/pages/AttendancePage.jsx) · [Session controller](../../../marsad/backend/app/features/attendance/controllers/session_controller.py) · [Live recognition](../../../marsad/backend/app/features/attendance/services/live_attendance_service.py) · [Attendance API tests](../../../marsad/backend/tests/test_api_attendance.py)

<!-- diagram: activity-diagrams/attendance-session.mmd -->

```mermaid
flowchart TB
    accTitle: Attendance session lifecycle
    start([Instructor or Director opens Attendance])
    schedule["Resolve university-local timetable or extra session<br/>Combine eligible sections with the same course, instructor and time"]
    eligible{"Eligible current session?"}
    wait([Show no session or start error])
    active["Start or resume the same active session"]
    camera{"Live capture available?"}
    frame["Embed detected faces and match the roster<br/>Use compatible model versions and temporal confirmation"]
    match{"Recognition outcome?"}
    present["Save first AI-present mark with confidence<br/>Publish unreviewed record"]
    suggestion["Show an eligible borderline or twin suggestion"]
    skip["Ignore unmatched, unsettled or already recorded sightings"]
    review["Review records and suggestions<br/>Confirm or override marks; accept or dismiss suggestions"]
    next{"Continue capturing?"}
    ended["End manually or at the scheduled time<br/>Close stream and wait for review"]
    finalize["Finalize once, ending an active session if needed<br/>Write absences for roster students without a record"]
    automation["Evaluate absence automation<br/>Commit official records and publish results"]
    done([Finalized session appears in reports])

    start --> schedule --> eligible
    eligible -->|Yes| active --> camera
    eligible -->|No| wait
    camera -->|Yes| frame --> match
    camera -->|No; show error or use manual entry| review
    match -->|Confirmed match| present --> review
    match -->|Review suggested| suggestion --> review
    match -->|No new mark| skip --> review
    review --> next
    next -->|Another frame| frame
    next -->|End or time reached| ended --> finalize
    next -->|Finalize now| finalize
    finalize --> automation --> done

    classDef terminal fill:#d8e8ff,stroke:#245399,color:#102443
    classDef decision fill:#fff1cf,stroke:#90631b,color:#412b0c
    classDef failure fill:#fbe5e6,stroke:#904652,color:#481b24
    class start,done terminal
    class eligible,camera,match,next decision
    class wait failure
```

## Face enrollment

Directors capture a small photo batch for a student in their university. Marsad validates the payload, the number and quality of faces, agreement across photos and duplicate enrollment rules. Each accepted photo contributes an embedding and hash. Raw photos are temporary processing inputs. Verification uses a fresh capture to check against compatible stored enrollment data. Directors can separately clear an enrollment. [Mermaid source](face-enrollment.mmd) · [Face enrollment controller](../../../marsad/backend/app/features/enrollment/controllers/face_enrollment_controller.py) · [Enrollment service](../../../marsad/backend/app/features/enrollment/services/enrollment_service.py) · [Duplicate rules](../../../marsad/backend/app/features/enrollment/services/duplicate_service.py) · [Enrollment tests](../../../marsad/backend/tests/test_api_enrollment.py)

<!-- diagram: activity-diagrams/face-enrollment.mmd -->

```mermaid
flowchart TB
    accTitle: Face enrollment and biometric storage
    start([Director opens Face enrollment])
    select["Find a student in the university<br/>Capture a batch with the browser camera"]
    upload["Submit photos for enrollment or replacement"]
    intake{"Scope and uploads valid?"}
    embed["Detect, align and embed each face in memory"]
    quality{"Usable, consistent batch?"}
    compare["Compare photo hashes and embeddings<br/>against other enrollments in the university"]
    collision{"Duplicate rule outcome?"}
    review["Director reviews eligible match or distinct-person choice<br/>Provide reason when required and resubmit"]
    persist["Replace previous enrollment in one transaction<br/>Store 512-value embeddings, model version and photo hashes<br/>Record approved pair and audit data when applicable"]
    dispose["Release temporary photo data"]
    success([Show enrollment result])
    rejected([Show refusal or conflict; retain prior enrollment])

    start --> select --> upload --> intake
    intake -->|Yes; Director and same university| embed --> quality
    intake -->|No| rejected
    quality -->|One valid face per photo and consistency passes| compare --> collision
    quality -->|Model unavailable or batch refused| rejected
    collision -->|Clear or valid confirmation| persist --> dispose --> success
    collision -->|Eligible for Director review| review --> upload
    collision -->|Blocked, same photo or concurrent conflict| rejected

    classDef terminal fill:#d8e8ff,stroke:#245399,color:#102443
    classDef decision fill:#fff1cf,stroke:#90631b,color:#412b0c
    classDef failure fill:#fbe5e6,stroke:#904652,color:#481b24
    class start,success terminal
    class intake,quality,collision decision
    class rejected failure
```

## Exam proctoring

Each chosen section must be in scope, and a student must map to a single exam section. During grace, a confirmed recognition records the first arrival and anchors a seat when possible. After grace, the system monitors for sustained face-not-visible, multiple-person, and phone conditions. The frame stream reports camera or inference failures independently of the exam lifecycle. A teaching user can also flag a streamed incident manually during a running exam. When evidence is enabled, the runtime buffers recent frames in memory and can encode a short incident window. Only generated evidence and its metadata are retained. [Mermaid source](exam-proctoring.mmd) · [Exam lifecycle](../../../marsad/backend/app/features/proctoring/services/exam_lifecycle_service.py) · [Frame processing](../../../marsad/backend/app/features/proctoring/services/live_proctoring_service.py) · [Manual incident service](../../../marsad/backend/app/features/proctoring/clips/services/flag_service.py) · [Clip hooks](../../../marsad/backend/app/features/proctoring/clips/services/clip_hooks.py) · [Exam tests](../../../marsad/backend/tests/test_api_exams.py)

The normal grace timer, Close Grace action and early manual End use the exam-absence workflow. If scheduled end precedes the grace deadline, the automatic end job settles the register directly. Its side effects are limited to the exam lifecycle and state update. [Manual end and close grace](../../../marsad/backend/app/features/proctoring/controllers/exam_controller.py) · [Exam timer jobs](../../../marsad/backend/app/features/proctoring/jobs/exam_jobs.py)

<!-- diagram: activity-diagrams/exam-proctoring.mmd -->

```mermaid
flowchart TB
    accTitle: Exam proctoring lifecycle
    start([Instructor or Director opens Proctoring])
    setup["Choose sections, duration and grace window<br/>Read the recording notice"]
    roster{"Valid sections and roster?"}
    rejected([Show exam setup error])
    pending["Create exam and pending register<br/>Connect local or paired cameras"]
    arrivals["Match eligible faces to roster and anchor seats<br/>Record the first confirmed arrival once"]
    grace{"Grace window outcome?"}
    settle["Set recognized students present and others absent<br/>Queue exam-absence notices and evaluate thresholds"]
    timed["Settle register in the automatic end path<br/>if scheduled end precedes grace"]
    phase{"Exam still running?"}
    watch["Process live frames and track people and seats<br/>Watch for missing face, multiple people or phone"]
    detection{"New sustained AI condition?"}
    flag["Persist an unreviewed event; attribution can be unknown<br/>Publish scoped in-app update"]
    clip["If available, use the frame buffer to make optional evidence<br/>Encode the incident window to H.264 and update clip status"]
    finish["End manually or when due; close camera streams<br/>Leave remaining flags available for review"]
    done([Exam available in reports])

    start --> setup --> roster
    roster -->|Yes| pending --> arrivals --> grace
    roster -->|No| rejected
    grace -->|Still open| arrivals
    grace -->|Grace timer, Close grace or manual End| settle --> phase
    grace -->|Scheduled end before grace| timed --> finish
    phase -->|Yes| watch --> detection
    phase -->|No| finish --> done
    detection -->|Yes| flag -->|Continue monitoring| phase
    detection -->|No| phase
    flag -.->|Evidence when enabled| clip

    classDef terminal fill:#d8e8ff,stroke:#245399,color:#102443
    classDef decision fill:#fff1cf,stroke:#90631b,color:#412b0c
    classDef failure fill:#fbe5e6,stroke:#904652,color:#481b24
    class start,done terminal
    class roster,grace,phase,detection decision
    class rejected failure
```

## Proctoring event review

AI detections and manual incidents start as unreviewed. A director in the exam's university or an instructor with an assigned section in the exam can review its flags. An attributed clip is viewable by the student's section instructor and the university's directors. For an unattributed clip, an instructor with a section in the exam can watch. An authorized reviewer may confirm or dismiss a flag even if video is processing, failed, unavailable, or expired. Playback is audited and the decision affects the evidence's retention. [Mermaid source](proctoring-event-review.mmd) · [Review controller](../../../marsad/backend/app/features/proctoring/controllers/event_controller.py) · [Clip access and expiry](../../../marsad/backend/app/features/proctoring/clips/services/clip_service.py) · [Evidence tests](../../../marsad/backend/tests/test_api_clips.py)

<!-- diagram: activity-diagrams/proctoring-event-review.mmd -->

```mermaid
flowchart TB
    accTitle: Proctoring event and evidence review
    start([AI flag or manual incident is recorded as unreviewed])
    open["Open the exam's flags during or after the exam"]
    scope{"Exam review allowed?"}
    denied([Reject or hide exam or event])
    evidence{"Clip exists and access allowed?"}
    ready{"Clip ready and retained?"}
    playback["Stream in Marsad and log access"]
    unavailable["Show clip state or withhold playback<br/>Review available event metadata"]
    decision{"Reviewer decision?"}
    confirmed["Save confirmed, reviewer and time"]
    dismissed["Save dismissed, reviewer and time"]
    update["Recalculate clip expiry when a clip exists<br/>Refresh review counts and report views"]
    done([Review recorded])
    pending([Event stays unreviewed])

    start --> open --> scope
    scope -->|Yes| evidence
    scope -->|No| denied
    evidence -->|Yes| ready
    evidence -->|No| unavailable
    ready -->|Yes| playback --> decision
    ready -->|Processing, failed or expired| unavailable --> decision
    decision -->|Confirm| confirmed --> update --> done
    decision -->|Dismiss| dismissed --> update
    decision -->|Defer| pending

    classDef terminal fill:#d8e8ff,stroke:#245399,color:#102443
    classDef decision fill:#fff1cf,stroke:#90631b,color:#412b0c
    classDef failure fill:#fbe5e6,stroke:#904652,color:#481b24
    class start,done,pending terminal
    class scope,evidence,ready,decision decision
    class denied failure
```

## Absence management

Marsad derives the count from finalized lecture absences and settled exam absences for the same student, course and semester. The state keeps warning, last-No and drop information. The warning fires once when the count reaches or exceeds the threshold. The first drop prompt uses the drop threshold. After No, the comparison is the current count minus the count carried by the declined prompt against the re-ask interval. An existing pending or SIS-failed prompt prevents a duplicate. [Mermaid source](absence-management.mmd) · [State machine](../../../marsad/backend/app/features/absence_automation/services/state_machine.py) · [Absence automation tests](../../../marsad/backend/tests/test_absence_automation.py)

<!-- diagram: activity-diagrams/absence-management.mmd -->

```mermaid
flowchart TB
    accTitle: Absence counting and policy evaluation
    start([Lecture finalized or exam grace settled])
    rows["For each affected absence, count finalized lecture absences<br/>plus settled exam absences in the same course and semester"]
    positive{"Any counted absences?"}
    state["Look up or create student-course-semester state<br/>Lock the existing row when present"]
    evaluate{"Already dropped?"}
    policy["Read course policy or default to 3 warning, 6 drop, 1 re-ask"]
    warn{"Warning due?"}
    warning["Record warning once and queue notices<br/>for student and assigned instructor when present"]
    prompt{"Prompt still open?"}
    trigger{"Is the next prompt due?"}
    create["Save pending decision at this count<br/>Commit and publish dashboard or live prompt"]
    done([Finish this student's evaluation])

    start --> rows --> positive
    positive -->|Yes| state --> evaluate
    positive -->|No| done
    evaluate -->|No| policy --> warn
    evaluate -->|Yes| done
    warn -->|Count at least threshold and no warning recorded| warning --> prompt
    warn -->|No| prompt
    prompt -->|Yes; retain existing prompt| done
    prompt -->|No| trigger
    trigger -->|First prompt and count at least drop threshold| create --> done
    trigger -->|After No and count minus last No at least re-ask| create
    trigger -->|Neither condition met| done

    classDef terminal fill:#d8e8ff,stroke:#245399,color:#102443
    classDef decision fill:#fff1cf,stroke:#90631b,color:#412b0c
    class start,done terminal
    class positive,evaluate,warn,prompt,trigger decision
```

## Student drop decision

An instructor acts on a prompt in an assigned section. A director acts on prompts in their university. Cancel, Close and Escape dismiss the confirmation with no decision request. The separate **No, keep** action records a decision and queues a reminder. On confirmed Yes, Marsad submits the acting university user's bearer and its service credential to the SIS. A successful SIS response precedes the local mirror update and audit commit. An SIS error leaves enrollment intact locally and records a retryable prompt failure. [Mermaid source](student-drop-decision.mmd) · [Dashboard confirmation](../../../marsad/frontend/src/features/dashboard/components/DropPrompts.jsx) · [Prompt scope](../../../marsad/backend/app/features/absence_automation/repositories/drop_prompt_repository.py) · [Decision service](../../../marsad/backend/app/features/absence_automation/services/drop_decision_service.py) · [SIS drop authorization](../../../SIS/backend_sis/src/routes/enrollments.routes.js) · [Decision tests](../../../marsad/frontend/src/features/automation/pages/Automation.test.jsx)

The SIS director console also has its own confirmed roster drop. That action writes directly to the SIS and future Marsad syncs reconcile the mirrored roster. It is an SIS record-management workflow outside the Marsad prompt. [SIS roster UI](../../../SIS/frontend_sis/src/pages/Sections.jsx) · [Roster sync](../../../marsad/backend/app/core/reference/services/sync.py)

<!-- diagram: activity-diagrams/student-drop-decision.mmd -->

```mermaid
flowchart TB
    accTitle: Marsad student drop decision
    start([Open dashboard drop prompts])
    choose{"Action on the selected student?"}
    confirm{"Confirm Drop Student dialog?"}
    cancelled([Cancel, Close or Escape leaves the prompt open])
    ask["Send one explicit Yes or No decision to Marsad"]
    gate{"Authorized and prompt open?"}
    denied([Reject unauthorized, missing or closed prompt])
    outcome{"Decision submitted?"}
    keep["Save No and the count carried by this prompt<br/>Audit the decision and queue a student reminder"]
    requestDrop["Request SIS roster deletion with service key<br/>and acting user's bearer"]
    sisResult{"SIS accepted the drop?"}
    retry([Record SIS failure and allow retry<br/>Leave local enrollment intact])
    drop["Mark mirrored section enrollment and absence state dropped<br/>Save Yes and audit the operation"]
    refresh["Commit and refresh prompt and notification views"]
    done([Decision recorded])

    start --> choose
    choose -->|Yes, drop| confirm
    choose -->|No, keep| ask
    confirm -->|Yes, Drop Student| ask
    confirm -->|Cancel, Close or Escape| cancelled
    ask --> gate
    gate -->|No| denied
    gate -->|Yes| outcome
    outcome -->|No, keep| keep --> refresh
    outcome -->|Yes, drop| requestDrop --> sisResult
    sisResult -->|Yes| drop --> refresh --> done
    sisResult -->|No or unreachable| retry

    classDef terminal fill:#d8e8ff,stroke:#245399,color:#102443
    classDef decision fill:#fff1cf,stroke:#90631b,color:#412b0c
    classDef failure fill:#fbe5e6,stroke:#904652,color:#481b24
    class start,cancelled,done terminal
    class choose,confirm,gate,outcome,sisResult decision
    class denied,retry failure
```

## Notification workflow

Absence warnings and exam-absence messages target the student and the assigned instructor when one exists. A recorded No targets the student. Marsad deduplicates by notice type, recipient, channel and scope, then attempts each channel after commit. Missing configuration, missing or invalid destinations, and provider errors are logged as failed. A sent status records provider acceptance, with no receipt or read confirmation. Drop prompts and proctoring flags use the scoped in-app event stream. [Mermaid source](notification-workflow.mmd) · [Outbox](../../../marsad/backend/app/core/notifications/outbox.py) · [Delivery adapters](../../../marsad/backend/app/core/notifications/channels.py) · [Exam absence recipients](../../../marsad/backend/app/features/proctoring/services/exam_absence_service.py) · [Notification tests](../../../marsad/backend/tests/test_notifications.py)

<!-- diagram: activity-diagrams/notification-workflow.mmd -->

```mermaid
flowchart TB
    accTitle: Notification routing and delivery
    start([Workflow produces a notice or live alert])
    route{"Outcome type?"}
    inApp([Publish drop prompt or proctoring flag inside Marsad])
    warning["Absence warning or exam absence<br/>Student and the assigned instructor when present"]
    reminder["Drop explicitly declined<br/>Student reminder"]
    format["Build template and recipient<br/>Evaluate Email and WhatsApp independently"]
    duplicate{"Identical notice logged?"}
    skip([Skip duplicate attempt])
    pending["Write pending notification log and commit<br/>Then deliver in background task or ticker path"]
    ready{"Channel and address usable?"}
    send["Send via SMTP or Twilio WhatsApp"]
    accept{"Provider accepted the attempt?"}
    sent["Log sent with timestamp"]
    failed["Log failed with reason"]
    done([Scoped Notifications view shows the result])

    start --> route
    route -->|Drop prompt or proctoring flag| inApp
    route -->|Warning or exam absence| warning --> format
    route -->|No, keep student| reminder --> format
    format --> duplicate
    duplicate -->|Yes| skip
    duplicate -->|No| pending --> ready
    ready -->|Yes| send --> accept
    ready -->|No| failed
    accept -->|Yes| sent --> done
    accept -->|No| failed --> done

    classDef terminal fill:#d8e8ff,stroke:#245399,color:#102443
    classDef decision fill:#fff1cf,stroke:#90631b,color:#412b0c
    classDef failure fill:#fbe5e6,stroke:#904652,color:#481b24
    class start,inApp,skip,done terminal
    class route,duplicate,ready,accept decision
    class failed failure
```

## Report generation

Students open their own record. Teaching users select the semester and course and can narrow workspace views by section and date. View-specific filters cover search, standing, enrollment, and exam groups where supported. The date interval limits displayed occasions while official absence standing still uses the semester total. The supported downloads cover the attendance matrix, students, session and exam lists, and session and exam registers. Reports are built from stored data on request. [Mermaid source](report-generation.mmd) · [Reports entry point](../../../marsad/frontend/src/features/reporting/pages/ReportsPage.jsx) · [Report scope](../../../marsad/backend/app/features/reporting/workspace/services/report_filters.py) · [Export routes](../../../marsad/backend/app/features/reporting/workspace/routes/export_routes.py) · [Report workspace tests](../../../marsad/backend/tests/test_reports_workspace.py)

<!-- diagram: activity-diagrams/report-generation.mmd -->

```mermaid
flowchart TB
    accTitle: Report generation and export
    start([Open Reports])
    role{"Which authorized role?"}
    self["Load the signed-in student's record<br/>Own courses, attendance and exam results"]
    chooser["Select semester and course<br/>Use optional section and local date range"]
    gate{"Scope and filters valid?"}
    data["Query Marsad records and aggregate by view<br/>Apply supported search, status, sort and paging"]
    content["Show overview, attendance matrix, students, exams or sessions<br/>Open authorized detail views when requested"]
    export{"Request an exportable view?"}
    download["Recheck teaching-role scope and filters<br/>Build requested CSV or XLSX from applicable rows and columns"]
    viewDone([Read the report])
    fileDone([Download report attachment])
    deny([Reject unauthorized request or report error])

    start --> role
    role -->|Student| self --> viewDone
    role -->|Instructor or Director| chooser --> gate
    role -->|Other| deny
    gate -->|Yes| data --> content --> export
    gate -->|No| deny
    export -->|No| viewDone
    export -->|Yes| download --> fileDone
    download -.->|Invalid scope or export request| deny

    classDef terminal fill:#d8e8ff,stroke:#245399,color:#102443
    classDef decision fill:#fff1cf,stroke:#90631b,color:#412b0c
    classDef failure fill:#fbe5e6,stroke:#904652,color:#481b24
    class start,viewDone,fileDone terminal
    class role,gate,export decision
    class deny failure
```

## Camera pairing

Teaching users who manage a running exam can issue an expiring code for a labelled camera. A separate browser enters it at the camera station and must pass the pairing endpoint and WebSocket authorization before uploading frames. This grants an exam frame stream. Dashboard, report and clip permissions still require a university user. [Mermaid source](camera-pairing.mmd) · [Camera station page](../../../marsad/frontend/src/features/proctoring/pages/CameraStationPage.jsx) · [Pairing controller](../../../marsad/backend/app/features/proctoring/controllers/camera_code_controller.py) · [Camera socket authorization](../../../marsad/backend/app/features/realtime/controllers/websocket_controller.py) · [Exam tests](../../../marsad/backend/tests/test_api_exams.py)

<!-- diagram: activity-diagrams/camera-pairing.mmd -->

```mermaid
flowchart TB
    accTitle: Pair a room camera to a running exam
    start([Instructor or Director requests an extra exam camera])
    active{"Can manage running exam?"}
    issue["Create a label and expiring pairing code<br/>Store hash and expiry in Marsad"]
    entry["Camera station opens /camera and enters the code"]
    redeem{"Pairing allowed?"}
    camera{"Browser grants camera access?"}
    socket["Open exam camera WebSocket<br/>Authorize the station for this exam with its code"]
    connected{"Stream authorized?"}
    frames["Send JPEG frames and receive acknowledgements"]
    done([Disconnect or stop when the exam ends])
    refused([Show pairing, camera or stream error])

    start --> active
    active -->|Yes| issue --> entry --> redeem
    active -->|No| refused
    redeem -->|Yes| camera
    redeem -->|Rate-limited, bad code or ended exam| refused
    camera -->|Yes| socket --> connected
    camera -->|No| refused
    connected -->|Yes| frames --> done
    connected -->|No| refused

    classDef terminal fill:#d8e8ff,stroke:#245399,color:#102443
    classDef decision fill:#fff1cf,stroke:#90631b,color:#412b0c
    classDef failure fill:#fbe5e6,stroke:#904652,color:#481b24
    class start,done terminal
    class active,redeem,camera,connected decision
    class refused failure
```

## SIS synchronization

Platform Admins register the SIS university ID and timezone and initiate the first sync. The sync service also supports a Platform Admin refresh, a Director request for the director's own university, an enabled periodic job for active tenants, and a throttled refresh for missing profiles. Marsad fetches a snapshot using the SIS service credential and applies it to its tenant-scoped reference tables. Failures are recorded separately from changes to the mirror. [Mermaid source](sis-synchronization.mmd) · [Onboarding service](../../../marsad/backend/app/features/admin/services/onboarding_service.py) · [Director sync route](../../../marsad/backend/app/features/sync/routes/sync_routes.py) · [Sync service](../../../marsad/backend/app/core/reference/services/sync.py) · [Live SIS tests](../../../marsad/backend/tests/live/test_live_sis.py)

<!-- diagram: activity-diagrams/sis-synchronization.mmd -->

```mermaid
flowchart TB
    accTitle: University onboarding and SIS synchronization
    start([University sync is requested])
    trigger{"Trigger?"}
    check["Platform Admin supplies SIS university ID and timezone<br/>Validate university through SIS"]
    accepted{"Onboarding accepted?"}
    tenant["Commit Marsad tenant record before first sync"]
    existing["Resolve onboarded tenant<br/>Manual scope, active periodic tenant or throttled lazy sync"]
    fetch["Serialize work for this tenant<br/>Read SIS identity and academic reference snapshot"]
    verified{"Snapshot read and validated?"}
    replace["Apply university-scoped updates in a transaction<br/>Reconcile semesters, people, courses, sections, timetables and rosters"]
    applied{"Snapshot committed?"}
    success([Record counts and successful sync])
    failed([Record failed attempt; prior mirror remains])
    denied([Reject onboarding request])

    start --> trigger
    trigger -->|New tenant| check --> accepted
    trigger -->|Manual, periodic or eligible lazy sync| existing --> fetch
    accepted -->|New ID found or SIS unreachable| tenant --> fetch
    accepted -->|Duplicate, missing or rejected ID| denied
    fetch --> verified
    verified -->|Yes| replace --> applied
    verified -->|No| failed
    applied -->|Yes| success
    applied -->|No| failed

    classDef terminal fill:#d8e8ff,stroke:#245399,color:#102443
    classDef decision fill:#fff1cf,stroke:#90631b,color:#412b0c
    classDef failure fill:#fbe5e6,stroke:#904652,color:#481b24
    class start,success terminal
    class trigger,accepted,verified,applied decision
    class denied,failed failure
```

## SIS-hosted sign-in

The bundled SIS supports a director-console sign-in and a hosted form that validates a relying party's return address against its allowlist. In hosted mode the SIS frontend returns the token and the supplied state in the fragment. Its console mode requires the director role. Marsad's current sign-in uses the direct federation path shown in the first activity. [Mermaid source](sis-hosted-sign-in.mmd) · [SIS login screen](../../../SIS/frontend_sis/src/pages/Login.jsx) · [Hosted parameter handling](../../../SIS/frontend_sis/src/auth/hostedLogin.js) · [SIS token issuance](../../../SIS/backend_sis/src/routes/auth.routes.js) · [Hosted sign-in tests](../../../SIS/frontend_sis/e2e/hosted-login.spec.js)

<!-- diagram: activity-diagrams/sis-hosted-sign-in.mmd -->

```mermaid
flowchart TB
    accTitle: Sign-in flows hosted by the University SIS
    start([Open the SIS login page])
    mode{"Which login mode?"}
    form["Collect credentials in the SIS browser form"]
    signed{"SIS credentials valid and user eligible?"}
    destination{"Hosted relying-party mode?"}
    callback([Return RS256 token and state in allowlisted URL fragment])
    director{"SIS role is Director?"}
    console([Open the SIS administration console])
    refusal([Show SIS login or authorization error])

    start --> mode
    mode -->|Console| form
    mode -->|Hosted with valid return URL and state| form
    mode -->|Malformed hosted request| refusal
    form --> signed
    signed -->|Yes; hosted return URL also on allowlist| destination
    signed -->|No; includes refused hosted return URL| refusal
    destination -->|Yes| callback
    destination -->|No| director
    director -->|Yes| console
    director -->|No| refusal

    classDef terminal fill:#d8e8ff,stroke:#245399,color:#102443
    classDef decision fill:#fff1cf,stroke:#90631b,color:#412b0c
    classDef failure fill:#fbe5e6,stroke:#904652,color:#481b24
    class start,callback,console terminal
    class mode,signed,destination,director decision
    class refusal failure
```
