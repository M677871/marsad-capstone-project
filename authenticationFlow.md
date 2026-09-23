# Assignment 2 — Federated Login, Explained Simply

This document answers three things, in plain English:

1. **What happens, step by step, when someone clicks "Login with SIS"?** (a new diagram)
2. **Why does every table in the three ERDs from Assignment 1 actually need to exist?**
3. **The confusing part — do we need a new key every time we add a university?** (short answer: no, and this document explains exactly why, with its own diagram)

Everything below describes the **real, already-built** system — every diagram is drawn from the
actual code in `marsad/backend/app/core/auth.py`, `sis_client.py`, `SIS/backend_sis/src/`, and
`marsad/frontend/src/auth/`, not a textbook example.

---

## Part A — What does "federated" even mean?

**Federated** just means: *"one system trusts another system's ID card, instead of making its own."*

Think of a hotel that accepts your national ID card instead of making you get a special
"hotel ID" first. The hotel didn't issue that ID card, doesn't know your password, and can't
change your ID card — it only knows how to **check that the card is real** by looking at a
government stamp on it.

- The **Mock SIS** is the government office. It knows everyone's password, and it is the only
  place a password ever gets typed. It stamps ID cards (tokens).
- **Mrsad** is the hotel. It never sees a password. It only ever looks at the stamp on the card
  someone hands it, decides "yes, this is real" or "no, this is fake," and lets them in (or not)
  based on what the card says about them (their role, their university).

That is federated authentication in one sentence: **one login, trusted everywhere, because the
trust is a mathematical stamp, not a shared password.**

---

## Part B — The full login story, step by step

```mermaid
sequenceDiagram
    autonumber
    actor You as You (browser)
    participant MF as Mrsad Frontend<br/>(React, :5174)
    participant SF as SIS Frontend<br/>(React, :5173)
    participant SB as SIS Backend<br/>(Express, :4000)
    participant MB as Mrsad Backend<br/>(FastAPI, :8000)

    rect rgb(235, 245, 255)
    note over You,MF: Step 1 — Mrsad sends you to the SIS. It never sees your password.
    You->>MF: Click "Login with SIS"
    MF->>MF: Make a random one-time code (state)<br/>Save it in this browser's sessionStorage
    MF->>You: Full-page redirect to<br/>SIS/login?redirect_uri=mrsad/auth/callback&state=xyz
    end

    rect rgb(255, 245, 230)
    note over You,SB: Step 2 — You sign in on the SIS's own page.
    You->>SF: Browser lands on SIS's /login
    SF->>You: Show the SIS's own email/password form
    You->>SF: Type email + password, submit
    SF->>SB: POST /auth/login<br/>{email, password, redirect_uri}
    SB->>SB: Check redirect_uri is on the allow-list<br/>(BEFORE even looking at the password)
    SB->>SB: Look up the user, check the password
    SB->>SB: Sign a token with the SIS's PRIVATE key<br/>(claims: user_id, role, university_id, expiry)
    SB-->>SF: 200 OK {token}
    end

    rect rgb(235, 255, 240)
    note over SF,MF: Step 3 — The SIS hands the token back, hidden in the URL.
    SF->>You: Full-page redirect to<br/>mrsad/auth/callback, with token=xyz&state=xyz<br/>tucked after a hash mark
    note right of You: Everything after the hash mark is a URL FRAGMENT.<br/>Browsers never send it to any server —<br/>it only ever travels browser-to-browser.
    You->>MF: Browser lands on /auth/callback
    MF->>MF: Compare the "state" in the fragment<br/>to the one saved in step 1
    alt state matches
        MF->>MF: Erase the token from the visible URL<br/>Store the token, go to /dashboard
    else state missing or does not match
        MF->>You: Refuse the login: "did not start in this tab"
    end
    end

    rect rgb(250, 235, 245)
    note over MF,MB: Step 4 — From now on, every request proves who you are.
    MF->>MB: Any request, e.g. GET /api/dashboard/today<br/>Authorization: Bearer <token>
    MB->>MB: Verify the token (see the next diagram)
    MB-->>MF: 200 OK, your data
    end
```

### The same thing, in words

**Step 1 — Mrsad hands you off.** You click one button, "Login with SIS." Mrsad's frontend
invents a random one-time code — think of it as a raffle ticket stub it keeps for itself — and
sends your browser to the SIS's own login page, carrying that ticket number along in the web
address. Mrsad has not asked you for anything yet, and never will.

**Step 2 — You log in somewhere else entirely.** You are now on the SIS's website (a different
app, a different server, a different port — 5173 instead of 5174). You type your email and
password *there*. The SIS checks it against its own database. If it's right, the SIS writes you
a **token** — a small block of text, cryptographically signed with a private key that only the
SIS holds. Nobody, not even Mrsad, can forge this signature without that private key. The token
says who you are (your role, your university) and when it expires.

**Step 3 — The SIS sends you back, ticket and token in hand.** The SIS redirects your browser
back to Mrsad, and tacks the token onto the end of the web address, after a `#` symbol. That `#`
matters a lot: **anything after a `#` in a URL is called a "fragment," and browsers never, ever
send it to a server.** It's a piece of information that only ever moves from one page in your
browser to the next page in your browser — it can't leak into a server's log file by accident.
Mrsad's frontend reads the fragment, checks that the raffle ticket number it gets back matches
the one it kept in Step 1 (this stops someone from tricking you into using a login link they
prepared), and then immediately scrubs the token out of the visible address bar.

**Step 4 — The token is now your ID card everywhere.** Every single thing you do afterwards —
open the dashboard, take attendance, start an exam — your browser attaches that same token to
the request (`Authorization: Bearer <token>`). Mrsad's backend checks the token is genuine on
**every single request**, explained next.

---

## Part C — How Mrsad checks a token is real ("validation")

Think of a bouncer checking IDs at a door. The bouncer doesn't know every person in the city —
but they know what a *real* ID card from the city hall looks like, because the city hall gave
them a laminated poster showing exactly what the official watermark looks like. Any card that
doesn't match that watermark gets refused, no matter how convincing it looks otherwise.

```mermaid
flowchart TD
    Start(["A request arrives at Mrsad's backend<br/>with Authorization: Bearer &lt;token&gt;"]) --> AlgCheck{"Does the token say<br/>'I am signed with RS256'?"}
    AlgCheck -- "no" --> Reject401["Refuse: 401 invalid_token<br/>(stops a forged 'trust me, no signature' token)"]
    AlgCheck -- "yes" --> HaveKey{"Do we already have the SIS's<br/>public key, fetched less<br/>than 1 hour ago?"}

    HaveKey -- "no" --> Fetch["Ask the SIS:<br/>GET /auth/public-key<br/>(this is a public key — no secret needed to ask for it)"]
    Fetch --> Cache["Remember it, and the time we asked"]
    Cache --> Verify

    HaveKey -- "yes" --> Verify{"Check the token's signature,<br/>issuer, audience, and expiry<br/>against that public key"}

    Verify -- "signature does not match" --> Recent{"Did we already<br/>re-fetch the key<br/>in the last 30 seconds?"}
    Recent -- "yes, too soon" --> Reject401b["Refuse: 401 invalid_token<br/>(never hammer the SIS on every bad request)"]
    Recent -- "no" --> Refetch["Fetch the public key again —<br/>the SIS may have rotated its keypair"]
    Refetch --> Retry{"Check the signature<br/>again, with the fresh key"}
    Retry -- "still does not match" --> Reject401c["Refuse: 401 invalid_token"]
    Retry -- "matches now" --> ShapeCheck

    Verify -- "expiry has passed" --> Reject401d["Refuse: 401 token_expired<br/>(a clearer message than a generic failure)"]
    Verify -- "signature, issuer, audience all correct" --> ShapeCheck{"Do the claims make sense?<br/>sub equals user_id?<br/>role is director/instructor/student?<br/>university_id present?"}

    ShapeCheck -- "no" --> Reject401e["Refuse: 401 invalid_token"]
    ShapeCheck -- "yes" --> Lookup["Look up (or lazily sync) this person<br/>inside MRSAD's OWN database,<br/>using university_id + user_id from the token"]
    Lookup --> Serve(["Handle the request as that person"])
```

### The same thing, in words

Two keys exist for one signature: a **private key** (only the SIS has it, used to *write* the
signature — like a wax seal only the king owns) and a **public key** (anyone can have a copy,
used only to *check* a signature — like everyone in the kingdom knowing what the king's seal
looks like, without being able to forge it themselves). Mrsad only ever holds the public one.

1. Mrsad first makes sure the token even claims to use the right kind of signature (**RS256**).
   This stops a cheap trick where someone hands over a token that says "trust me, I have no
   signature at all" — a surprisingly real attack against sloppy JWT checkers.
2. Mrsad needs the SIS's public key to check the signature. It doesn't ask the SIS every single
   time — that would be slow and needlessly chatty — it **remembers the key for up to an hour.**
3. It checks the signature, who issued it, who it's meant for, and whether it's expired.
4. **The interesting case: what if the signature doesn't match?** That could mean the token is
   fake — or it could mean the SIS **rotated its keys** (a normal security practice, like
   changing a lock) since Mrsad last asked. So Mrsad asks the SIS for the key *again, once*, and
   tries the check a second time with the fresh key. If it still fails, the token really is
   invalid. It only allows this "ask again" once every 30 seconds, so a flood of bad tokens can't
   be used to spam the SIS with key requests.
5. Finally, Mrsad double-checks the token's *contents* make sense (the subject matches the user
   id, the role is one of the three allowed roles). Only then does it look up who this actually
   is inside its own database, and finally does the work that was asked for.

---

## Part D — "Do we need a new key for every new university?" (the confusing part)

**Short answer: no.** This is the part worth slowing down for.

```mermaid
sequenceDiagram
    autonumber
    actor Eng as Engineer<br/>(sets Mrsad up)
    actor Admin as Platform Admin<br/>(uses Mrsad day to day)
    participant Env as Mrsad's own<br/>settings (.env)
    participant MB as Mrsad Backend
    participant SB as the ONE Mock SIS

    rect rgb(255, 240, 240)
    note over Eng,SB: DONE ONCE — when Mrsad is installed, before any university exists in it
    Eng->>Env: SIS_BASE_URL = http://sis-server:4000
    Eng->>Env: SIS_SERVICE_KEY = a shared secret<br/>(agreed with whoever runs the SIS)
    note right of Env: Notice: NO JWT key is typed in here.<br/>Nobody copy-pastes a public key.<br/>It gets fetched automatically, next section.
    end

    rect rgb(235, 250, 240)
    note over Admin,SB: EVERY TIME a university is onboarded — as many times as needed
    Admin->>MB: POST /admin/universities<br/>{ sis_university_id, timezone }
    note right of Admin: That is genuinely the WHOLE form.<br/>Two fields. No key field exists on this screen.
    MB->>SB: GET /universities/{sis_university_id}<br/>using the SAME SIS_SERVICE_KEY from step 2
    SB-->>MB: { name, ... }
    MB->>MB: Save a new University row<br/>(its own id, that sis_university_id, the name, the timezone)
    MB->>SB: Sync: fetch its students, instructors,<br/>courses, sections — same SIS_SERVICE_KEY again
    SB-->>MB: roster data
    note over MB,SB: The RS256 public key used to check LOGIN tokens<br/>is the SAME ONE for this university as for every<br/>other university, because they all live in this<br/>ONE Mock SIS, which has only ONE keypair.
    end
```

### Why the confusion happens (and the fix for it)

It is natural to assume "one university = one SIS = one key," the way you might assume every
hotel chain has its own separate front door. But that is **not** the shape of this system, and
seeing the shape clearly is the whole fix:

> **There is only ever ONE Mock SIS running.** It is one piece of software, on one server, with
> one database — but that *one* database can hold **many universities** inside it, the same way
> one spreadsheet can have many rows. "University of Balamand" and "Demo University" are just
> two different `id`s in the SIS's own `universities` table, both served by the exact same
> Express app, on the exact same port, using the exact same keypair.

Picture a single apartment building with one front door. The building has one lock, and the
front-desk doorman has one master key that opens that one lock. Every tenant — apartment 1,
apartment 2, apartment 47 — walks through that *same* front door and gets checked against that
*same* lock. **Adding a new tenant does not mean installing a new front door.** It means writing
a new name on the tenant list. That's it.

That is exactly what "onboarding a university" is in this project:

- The **lock and key** (the SIS's RS256 keypair, and the `SIS_SERVICE_KEY` shared secret) are
  set up **once**, when Mrsad itself is first installed — in a settings file (`.env`), by
  whoever deploys the system. This never changes per university, because it isn't *about* a
  university — it's about "which SIS building does this Mrsad talk to at all."
- **Onboarding a university** is just: "hey Mrsad, please also start tracking tenant #12 inside
  that same building." The whole form is **two fields**: the SIS's id for that university, and
  its timezone (needed so Mrsad knows what "9am" means for that campus). Look at the real
  request body in the code — `{ sis_university_id, timezone }` — there is no key field, because
  none is needed.
- The **public key Mrsad uses to check a login token never changes based on which university the
  person belongs to.** A student at university #3 and a director at university #12 both get
  tokens signed by the exact same SIS private key, and Mrsad checks both against the exact same
  cached public key.

**So when would you actually need a new key?** Only if Mrsad had to trust a *second, completely
separate* SIS product — a different building, with its own front door and its own lock, run by
a different team, at a different web address. That is **not what this project does** (there is
only ever the one Mock SIS), but it's worth knowing what that harder case would look like, so
the difference is crystal clear:

| | This project (today) | A truly separate second SIS (hypothetical) |
|---|---|---|
| How many SIS deployments? | One | Two or more, each its own building |
| How many keypairs to trust? | One, shared by every university | One **per SIS**, not per university |
| What onboarding a university needs | `sis_university_id` + `timezone` only | The same, **plus** which SIS building it lives in, **plus** that SIS's own public key (or a URL to fetch it from) |
| Where the key would be stored | Not stored at all — Mrsad has one setting, `SIS_BASE_URL`, fixed at deployment | Per-tenant, e.g. a `sis_base_url` and cached public key stored on each `universities` row |
| How verification picks the right key | There's only one — no picking needed | Look up *which* SIS this token's university belongs to, then use *that* SIS's key |

The right-hand column is a **generalization** this project deliberately does not build, because
there is only one SIS to integrate with. But it's the natural next step if this platform ever
had to onboard a university that runs a completely different, real-world SIS product instead of
this one.

---

## Part E — Why does every table exist?

This walks through **every table in all three ERDs from Assignment 1**, grouped the same way,
answering one question for each: *what would go wrong, or become impossible, if this table did
not exist?*

### E.1 — ERD 1: Our platform (Mrsad)

**Tenancy — who owns what**

- **`University`** — the whole system is built for *many* universities to use Mrsad at once
  (it's a multi-tenant platform). Every single other table eventually traces back to one
  `University`. Without it, there'd be no way to keep "University of Balamand's data" separate
  from "Demo University's data" — a student from one school could accidentally see another
  school's exam schedule.
- **`PlatformAdmin`** — the one local account (Section 4.2 of the spec explains why). Somebody
  has to be able to register the *first* university before any SIS login even makes sense, and
  that somebody can't log in *through* the SIS, because at that point no university is connected
  yet. This table is the tiny, deliberate exception.

**Academic structure — reference data copied in from the SIS**

- **`Semester`, `Course`, `CourseSection`, `Instructor`, `Student`** — Mrsad needs its *own*
  local copy of "who is enrolled in what" so it can run fast queries (which student is in which
  class right now?) without calling the SIS over the network on every single page load. Without
  local copies, taking attendance for a room full of 40 students would mean 40 slow network
  round-trips.
- **`SectionSchedule`** — Mrsad's whole "auto-detect what class is happening right now" feature
  (Section 4.11 of the spec) depends on knowing exactly what time each section meets. Without
  it, an instructor would have to manually pick their class from a list every single day.
- **`InstructorAssignment`** — separate from "who's the section's one official instructor" (a
  single column on `CourseSection`), this table tracks *everyone* allowed to act on a section —
  because more than one person might co-teach it, and role-based permissions ("can this person
  see this section's attendance?") are checked against this table, not the single column.
- **`SectionEnrollment`** — the actual class roster. Without it, there is no list of "who is
  supposed to be in this room," which means there is no way to tell who is *absent* — absence is
  only meaningful compared against a roster.

**Attendance**

- **`AdhocAttendanceSession`** — covers a class that meets *outside* its usual weekly schedule
  (a makeup class, an extra review session). Without it, only regularly scheduled classes could
  ever take attendance.
- **`AttendanceSession`** — one taken register for one class period. This is the "container" —
  it has a status (active, ended, finalized) that drives the whole rule that **an absence is not
  real until an instructor finalizes it** (spec decision D3). Without this table, there'd be
  nowhere to hold that in-progress state.
- **`Attendance`** — one row per student per session: were they there, how confident was the AI,
  did a human confirm it. This is the actual historical record everything else (reports, warning
  letters) is built on top of.

**Biometrics**

- **`FaceEmbedding`** — a face isn't compared directly picture-to-picture; it's converted into a
  list of 512 numbers (a "fingerprint" in number form) that can be compared mathematically. This
  table stores those fingerprints, tagged with which exact AI model produced them, so an old
  fingerprint from a retired model is never wrongly compared against a new one.

**Exams and proctoring**

- **`ExamSession`** — same idea as `AttendanceSession` but for exams, which have their own rules
  (a grace period at the start, a scheduled end, and possibly *several* sections/courses sitting
  in the same hall at once).
- **`ExamPreAttendance`** — tracks whether each student showed up during the grace window,
  *before* the exam formally starts monitoring. This is what an absence notice for an exam is
  actually based on.
- **`ProctoringEvent`** — a flag raised by the camera system (face not visible, two people, a
  phone) for a human to review. Without this table there'd be no record of *why* an instructor
  should look at a particular student — the platform would either accuse automatically (which
  the spec forbids) or notice nothing at all.
- **`CameraToken`** — lets a *second* camera (an extra device at the back of the hall) join an
  exam without that device ever needing a full user login. Without it, only one single camera
  per exam would ever be possible.

**Absence automation (the warning-letter and drop-decision system)**

- **`AbsenceAutomationConfig`** — one row per course, holding *that course's own* thresholds
  ("warn at 3 absences, propose a drop at 6"). Without it, every course would be forced to use
  the same one-size-fits-all rule, which real courses don't work like.
- **`AbsenceAutomationState`** — remembers *has a warning already been sent to this specific
  student, in this specific course, this specific semester* — so the same student never gets the
  same warning letter twice. Without it, a student could be re-warned every single time they
  missed one more class after the threshold.
- **`DropDecisionPrompt`** — the actual Yes/No question shown to an instructor ("this student has
  crossed the drop threshold — drop them?"), and a record of how it was answered. Without it,
  there'd be no way to remember a decision is still waiting, or what was decided and why.

**Notifications and audit**

- **`NotificationLog`** — one row for every single attempt to send an email or WhatsApp message,
  whether it succeeded or failed, and why. This exists specifically so the platform can *prove*
  a letter was sent (or prove it wasn't and say exactly why not) — "nothing is ever silently
  unsent" is a hard rule of this project, and this table is what makes that provable rather than
  just promised.
- **`ManualOverrideLog`** *(mentioned in the Keys & Constraints table, not drawn on the ERD)* —
  a record of every time a human overruled the AI, for accountability.

### E.2 — ERD 2: The Mock SIS

- **`University`** — same idea as Mrsad's copy, except this one is the **original**, the one
  Mrsad's copy is synced *from*. It also holds the one thing Mrsad deliberately never stores
  itself: the **logo**.
- **`User`** — the single login identity for *any* person, of *any* role. Passwords live here,
  and only here, in the entire two-system project. This is what makes "Mrsad never sees a
  password" actually true rather than just a promise — the password-checking code physically
  doesn't exist anywhere in Mrsad.
- **`Student`, `Instructor`, `Director`** — three separate "which kind of person is this"
  profile tables, each pointing back to one `User`. Splitting them out (instead of one giant
  table with a `role` column and a pile of columns that are blank for most rows) means a
  director's profile can have a `department` field that would be meaningless on a student, and
  vice versa.
- **`Semester`, `Course`, `CourseSection`, `SectionSchedule`, `SectionEnrollment`** — this is the
  **source of truth** for the academic world. When a director adds a new course in the SIS admin
  UI, it's written *here* first; Mrsad's copies exist purely to be fast local mirrors of this.
  Without a single source of truth, "which system's roster is correct?" would have no answer.

### E.3 — ERD 3: Everything (why the six dashed lines matter)

Every table in this diagram was already explained above — ERD 3 doesn't add any new tables. What
it adds is the picture of **how the two sides actually touch**: six dashed lines (`University`,
`Student`, `Instructor`, `Course`, `CourseSection`, `Semester`), each one an ordinary text column
on the Mrsad side (like `sis_student_id`) that happens to hold the id of a row that lives in a
*different database entirely*.

Why does this matter enough to be its own diagram? Because it's the answer to a question a
reviewer will absolutely ask: **"is this properly normalized, with real foreign keys everywhere?"**
And the honest answer is: *almost* everywhere — except across that one boundary, where a real
foreign key is **physically impossible**, because Postgres cannot enforce a constraint against a
row sitting in a different server's database. The dashed line is the diagram's way of being
honest about that, instead of hiding it.

### E.4 — The system design diagram (a quick recap)

The fourth diagram from Assignment 1 (the flowchart with boxes for the SIS, Mrsad, the ML pool,
and the notification services) isn't an ERD, so "why does each table exist" doesn't apply to it
— but the same spirit of question does: *why is each box its own separate thing, instead of one
big program?* Briefly: the SIS and Mrsad are separate because they're genuinely different
products with different owners (Section 4.10 keeps them from ever sharing code); the ML pool is
a separate set of processes because face-matching is CPU-heavy and must never block the web
server from answering other requests; and email/WhatsApp are external services because Mrsad
doesn't want to be in the business of running its own mail server. The full step-by-step walk
through what flows between those boxes is already written out at the end of Assignment 1 — this
document's Parts B–D are the zoomed-in version of that flowchart's very first arrow.
