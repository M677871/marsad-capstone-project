-- Read-only diagnostic for one attendance session's AI marks (2026-11-05, false accepts;
-- docs/ML_PIPELINE.md Part 3). The same facts as scripts/diagnose_false_accept.py, as plain
-- SELECTs for psql or pgAdmin. Run it against a copy of the data where you can:
--
--   psql "<your DATABASE_URL in libpq form>" -v session_id=<attendance session uuid> \
--        -f scripts/diagnose_false_accept.sql
--
-- It runs in one READ ONLY transaction and rolls it back: it cannot change a row. The output names
-- students; it is for the data's owner. Similarities are cosine (0-1); 1 - (a <=> b) is pgvector's
-- cosine similarity. The platform's thresholds are MATCH_REVIEW 0.39 and MATCH_ACCEPT 0.47.

BEGIN TRANSACTION READ ONLY;

-- 0. Sessions with AI marks, newest first (to find the session id).
SELECT s.id AS session_id, s.session_date, c.course_code, s.status,
       count(*) AS ai_marks, round(min(a.confidence)::numeric, 3) AS lowest,
       round(max(a.confidence)::numeric, 3) AS highest
FROM attendance a
JOIN attendance_sessions s ON s.id = a.session_id
JOIN courses c ON c.id = s.course_id
WHERE a.marked_by = 'ai'
GROUP BY s.id, s.session_date, c.course_code, s.status, s.start_time
ORDER BY s.start_time DESC
LIMIT 20;

-- 1. The session.
SELECT s.id, c.course_code, c.course_name, s.session_date, s.status, s.start_time, s.end_time,
       cardinality(s.section_ids) AS sections
FROM attendance_sessions s JOIN courses c ON c.id = s.course_id
WHERE s.id = :'session_id';

-- 2. Every record of the session; AI marks carry the confidence (the best similarity among the
--    frames that confirmed the mark).
SELECT st.student_number, st.name, a.status, round(a.confidence::numeric, 3) AS confidence,
       a.review_status, CASE WHEN a.marked_by = 'ai' THEN 'ai' ELSE 'instructor' END AS marked_by,
       a."timestamp", a.updated_at
FROM attendance a JOIN students st ON st.id = a.student_id
WHERE a.session_id = :'session_id'
ORDER BY a."timestamp";

-- 3. The roster (enrolled now, plus anyone with a record) and their stored faces per model
--    version. Faces of different versions are never compared.
WITH session AS (SELECT * FROM attendance_sessions WHERE id = :'session_id'),
roster AS (
    SELECT se.student_id FROM section_enrollments se, session s
    WHERE se.section_id = ANY (s.section_ids) AND se.status = 'enrolled'
    UNION
    SELECT a.student_id FROM attendance a WHERE a.session_id = :'session_id'
)
SELECT st.student_number, st.name, fe.model_version, count(fe.id) AS photos
FROM roster r JOIN students st ON st.id = r.student_id
LEFT JOIN face_embeddings fe ON fe.student_id = r.student_id
GROUP BY st.student_number, st.name, fe.model_version
ORDER BY st.name;

-- 4. Hubness inside the roster: the mean similarity of each student's photos to every OTHER
--    roster student's photos, the closest other photo, and own agreement (the lowest similarity
--    between two of the student's own photos). A student far above the rest resembles many people.
WITH session AS (SELECT * FROM attendance_sessions WHERE id = :'session_id'),
roster AS (
    SELECT se.student_id FROM section_enrollments se, session s
    WHERE se.section_id = ANY (s.section_ids) AND se.status = 'enrolled'
    UNION
    SELECT a.student_id FROM attendance a WHERE a.session_id = :'session_id'
),
version AS (
    SELECT fe.model_version FROM face_embeddings fe JOIN roster r ON r.student_id = fe.student_id
    GROUP BY fe.model_version ORDER BY count(*) DESC LIMIT 1
),
emb AS (
    SELECT fe.id, fe.student_id, fe.embedding FROM face_embeddings fe
    JOIN roster r ON r.student_id = fe.student_id
    WHERE fe.model_version = (SELECT model_version FROM version)
),
hub AS (
    SELECT a.student_id, avg(1 - (a.embedding <=> b.embedding)) AS roster_hubness,
           max(1 - (a.embedding <=> b.embedding)) AS closest_other_photo
    FROM emb a JOIN emb b ON a.student_id <> b.student_id
    GROUP BY a.student_id
),
own AS (
    SELECT a.student_id, min(1 - (a.embedding <=> b.embedding)) AS own_agreement
    FROM emb a JOIN emb b ON a.student_id = b.student_id AND a.id < b.id
    GROUP BY a.student_id
),
marks AS (
    SELECT student_id, confidence, review_status FROM attendance
    WHERE session_id = :'session_id' AND marked_by = 'ai'
)
SELECT st.student_number, st.name,
       round(m.confidence::numeric, 3) AS ai_mark_confidence, m.review_status,
       round(h.roster_hubness::numeric, 4) AS roster_hubness,
       round(((h.roster_hubness - avg(h.roster_hubness) OVER ())
              / nullif(stddev_pop(h.roster_hubness) OVER (), 0))::numeric, 2) AS z,
       round(h.closest_other_photo::numeric, 4) AS closest_other_photo,
       round(o.own_agreement::numeric, 4) AS own_agreement
FROM hub h JOIN students st ON st.id = h.student_id
LEFT JOIN own o ON o.student_id = h.student_id
LEFT JOIN marks m ON m.student_id = h.student_id
ORDER BY (m.student_id IS NULL), h.roster_hubness DESC;

-- 5. The five closest other roster students of every roster student (best photo pair).
WITH session AS (SELECT * FROM attendance_sessions WHERE id = :'session_id'),
roster AS (
    SELECT se.student_id FROM section_enrollments se, session s
    WHERE se.section_id = ANY (s.section_ids) AND se.status = 'enrolled'
    UNION
    SELECT a.student_id FROM attendance a WHERE a.session_id = :'session_id'
),
version AS (
    SELECT fe.model_version FROM face_embeddings fe JOIN roster r ON r.student_id = fe.student_id
    GROUP BY fe.model_version ORDER BY count(*) DESC LIMIT 1
),
emb AS (
    SELECT fe.student_id, fe.embedding FROM face_embeddings fe
    JOIN roster r ON r.student_id = fe.student_id
    WHERE fe.model_version = (SELECT model_version FROM version)
),
pair AS (
    SELECT a.student_id AS student, b.student_id AS other,
           max(1 - (a.embedding <=> b.embedding)) AS similarity
    FROM emb a JOIN emb b ON a.student_id <> b.student_id
    GROUP BY a.student_id, b.student_id
),
ranked AS (
    SELECT student, other, similarity,
           row_number() OVER (PARTITION BY student ORDER BY similarity DESC) AS rank
    FROM pair
)
SELECT s1.student_number, s1.name, ranked.rank, s2.student_number AS other_number,
       s2.name AS other_name, round(ranked.similarity::numeric, 4) AS similarity
FROM ranked JOIN students s1 ON s1.id = ranked.student JOIN students s2 ON s2.id = ranked.other
WHERE ranked.rank <= 5
ORDER BY s1.name, ranked.rank;

-- 6. University-wide: how many other students of the university have a photo within
--    MATCH_REVIEW (0.39) / MATCH_ACCEPT (0.47) of one of each roster student's photos, and the
--    mean similarity to all of them (university hubness).
WITH session AS (SELECT * FROM attendance_sessions WHERE id = :'session_id'),
roster AS (
    SELECT se.student_id FROM section_enrollments se, session s
    WHERE se.section_id = ANY (s.section_ids) AND se.status = 'enrolled'
    UNION
    SELECT a.student_id FROM attendance a WHERE a.session_id = :'session_id'
),
version AS (
    SELECT fe.model_version FROM face_embeddings fe JOIN roster r ON r.student_id = fe.student_id
    GROUP BY fe.model_version ORDER BY count(*) DESC LIMIT 1
),
mine AS (
    SELECT fe.student_id, fe.embedding FROM face_embeddings fe
    JOIN roster r ON r.student_id = fe.student_id
    WHERE fe.model_version = (SELECT model_version FROM version)
),
everyone AS (
    SELECT fe.student_id, fe.embedding FROM face_embeddings fe
    JOIN students st ON st.id = fe.student_id
    WHERE st.university_id = (SELECT university_id FROM session)
      AND fe.model_version = (SELECT model_version FROM version)
),
best AS (
    SELECT m.student_id, e.student_id AS other, max(1 - (m.embedding <=> e.embedding)) AS similarity
    FROM mine m JOIN everyone e ON e.student_id <> m.student_id
    GROUP BY m.student_id, e.student_id
),
everything AS (
    SELECT m.student_id, avg(1 - (m.embedding <=> e.embedding)) AS university_hubness
    FROM mine m JOIN everyone e ON e.student_id <> m.student_id
    GROUP BY m.student_id
)
SELECT st.student_number, st.name,
       count(*) FILTER (WHERE best.similarity >= 0.39) AS near_review,
       count(*) FILTER (WHERE best.similarity >= 0.47) AS near_accept,
       round(everything.university_hubness::numeric, 4) AS university_hubness
FROM best JOIN students st ON st.id = best.student_id
JOIN everything ON everything.student_id = best.student_id
GROUP BY st.student_number, st.name, everything.university_hubness
ORDER BY near_accept DESC, university_hubness DESC;

ROLLBACK;
