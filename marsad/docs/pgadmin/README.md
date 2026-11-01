# Mrsad ERD in pgAdmin

The finished diagram, with every column's exact PostgreSQL type, is in
[mrsad_erd.md](mrsad_erd.md) ([SVG](mrsad_erd.svg), [PNG](mrsad_erd.png)). This page explains how
to open the same schema in pgAdmin's own ERD tool.

[`mrsad_schema.sql`](mrsad_schema.sql) recreates the **Mrsad** database schema (not the Mock SIS)
so that pgAdmin can draw its ERD. It contains:
- 23 tables, 43 foreign keys and 20 indexes;
- no data.

It was generated from the Alembic migrations, not written by hand. It was then checked by running
it on an empty database and dumping that database again: the result matched the migrated schema,
apart from how PostgreSQL prints the `CHECK (… IN …)` value lists. The allowed values themselves
are identical.

## Quickest: use the dev database you already have
If the `mrsad-db` container is running (`marsad/docker-compose.yml`), no script is needed:
1. In pgAdmin, register a server with these settings:
   - host `localhost`, port `5434`;
   - user and password from `marsad/.env` (`MRSAD_DB_USER` / `MRSAD_DB_PASSWORD`).
2. Right-click the database `mrsad`, then choose **ERD For Database**.

The diagram also shows `alembic_version`, the migrations' bookkeeping table. It is not part of
the data model, so you can delete it from the diagram.

## With the script
1. **Pick a server that has pgvector.** The `embedding` column uses the `vector` type.
   - The dev `mrsad-db` container works.
   - So does any `pgvector/pgvector:pg17` container.
   - A plain PostgreSQL install fails on `CREATE EXTENSION vector`.
2. **Create an empty database:** right-click **Databases**, then **Create → Database…**, and name it
   `mrsad_erd`.
3. **Run the script:**
   - select `mrsad_erd`, then **Tools → Query Tool**;
   - open `mrsad_schema.sql` (the folder icon);
   - click **Execute** (F5).

   It runs as one transaction. If anything fails, nothing is created.
4. **Draw the ERD:** refresh `mrsad_erd`, right-click it, and choose **ERD For Database**. This
   needs pgAdmin 4 v6 or newer.
5. **Tidy and keep it:**
   - use **Auto align** to lay the tables out;
   - **Save** keeps the layout as a `.pgerd` file;
   - the image button exports a PNG.
6. **Clean up:** drop `mrsad_erd` when you are done. Nothing else uses it.

pgAdmin's ERD shows tables, columns, keys and relationships. It does not draw `CHECK`
constraints, which is where the allowed status values live. To see those, open a table's
**Properties → Constraints**.

## Reading the diagram
| Area | Tables |
|---|---|
| Tenancy and the local admin account | `universities`, `platform_admins` |
| SIS reference data (Mrsad's synced copy, not the SIS database) | `students`, `instructors`, `semesters`, `courses`, `course_sections`, `section_schedule`, `instructor_assignments`, `section_enrollments` |
| Face enrollment | `face_embeddings` |
| Attendance | `attendance_sessions`, `adhoc_attendance_sessions`, `attendance` |
| Exams and proctoring | `exam_sessions`, `exam_pre_attendance`, `proctoring_events`, `camera_tokens` |
| Absence automation | `absence_automation_config`, `absence_automation_state`, `drop_decision_prompts` |
| Audit logs | `notifications_log`, `manual_override_log` |

The reference tables are included because almost every foreign key in Mrsad points at them. The
sync writes them from the SIS API; Mrsad never shares a database with the SIS.

## Regenerating after a schema change
The migrations in `marsad/backend/alembic/` are the source of truth. This file is a snapshot, so
regenerate it whenever a migration changes the schema:
1. Start a throwaway `pgvector/pgvector:pg17` container.
2. Run `alembic upgrade head` against it, with `DATABASE_URL` pointing at it.
3. Dump the schema:
   ```
   pg_dump --schema-only --no-owner --no-privileges --exclude-table=alembic_version
   ```
4. Clean the dump so the Query Tool can run it:
   - delete the `\restrict` / `\unrestrict` lines (psql-only commands);
   - delete the `SET …;` lines and the `set_config('search_path', …)` line;
   - wrap the rest in `BEGIN;` … `COMMIT;`.
5. Remove the container.
