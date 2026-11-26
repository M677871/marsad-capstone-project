export function StudentSelect({ rows, selected, pinned, onChoose }) {
  const listed =
    pinned && selected === pinned.student.id && !rows.some((r) => r.student.id === selected)
      ? [...rows, pinned]
      : rows;
  return (
    <select
      aria-label="Student"
      value={selected}
      onChange={(event) => onChoose(listed.find((r) => r.student.id === event.target.value))}
    >
      <option value="">Select a student…</option>
      {listed.map(({ student, photo_count: photos, matches_current_model }) => (
        <option key={student.id} value={student.id}>
          {student.name} — {student.student_number}
          {photos > 0
            ? ` (enrolled: ${photos} photos${matches_current_model ? '' : ', older model'})`
            : ''}
        </option>
      ))}
    </select>
  );
}
