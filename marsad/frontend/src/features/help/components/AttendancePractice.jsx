import { useState } from 'react';

import { Card, EmptyState, ScrollRegion, SectionLabel, StatusPill } from '../../../shared/ui/Pieces.jsx';
import { PRACTICE_COURSE, PRACTICE_ROSTER } from '../data/practice.js';

// Taking attendance with a pretend class, using the live page's labels and order. Everything is
// in this component's state: nothing is requested or saved.
export function AttendancePractice() {
  const [phase, setPhase] = useState('ready');
  const [camera, setCamera] = useState(false);
  const [scanned, setScanned] = useState(false);
  const [records, setRecords] = useState({});
  const [suggestions, setSuggestions] = useState([]);
  const [said, setSaid] = useState('');

  const reset = () => {
    setPhase('ready');
    setCamera(false);
    setScanned(false);
    setRecords({});
    setSuggestions([]);
    setSaid('');
  };

  const startCamera = () => {
    setCamera(true);
    if (scanned) return;
    setScanned(true);
    const marked = PRACTICE_ROSTER.filter((student) => student.seen === 'marked');
    setRecords((current) => ({
      ...Object.fromEntries(
        marked.map((student) => [
          student.id,
          { status: 'present', by: 'ai', review: 'unreviewed', confidence: student.confidence },
        ]),
      ),
      ...current,
    }));
    setSuggestions(PRACTICE_ROSTER.filter((student) => student.seen === 'suggested').map((student) => student.id));
    setSaid(`The pretend camera recognised ${marked.length} students and found 1 close call.`);
  };

  const record = (id, status) => {
    setRecords((current) => ({ ...current, [id]: { status, by: 'you' } }));
    setSuggestions((current) => current.filter((other) => other !== id));
    const name = PRACTICE_ROSTER.find((student) => student.id === id).name;
    setSaid(status === 'present' ? `${name} is marked present.` : `${name} is recorded as not present.`);
  };

  const present = PRACTICE_ROSTER.filter((student) => records[student.id]?.status === 'present');
  const notSeen = PRACTICE_ROSTER.filter((student) => !records[student.id]);
  const markedAbsent = PRACTICE_ROSTER.filter((student) => records[student.id]?.status === 'absent');

  if (phase === 'ready') {
    return (
      <div className="hc-practice-stage">
        <SectionLabel>Right now</SectionLabel>
        <Card className="hc-practice-card">
          <h3>
            {PRACTICE_COURSE.code} — {PRACTICE_COURSE.name}
          </h3>
          <p className="meta">
            {PRACTICE_COURSE.room} · {PRACTICE_ROSTER.length} students on the roster
          </p>
          <button type="button" className="primary" onClick={() => setPhase('live')}>
            Take attendance
          </button>
        </Card>
      </div>
    );
  }

  if (phase === 'finalized') {
    const absent = notSeen.length + markedAbsent.length;
    return (
      <div className="hc-practice-stage">
        <div className="hc-solution" role="status">
          <p className="hc-solution-title">Attendance finalized</p>
          <p>
            {present.length} present and {absent} absent. In the real app, these absences would now
            count towards warning letters and drop decisions, and the register would be in Reports.
            This was practice, so nothing was saved.
          </p>
          <button type="button" onClick={reset}>
            Practice again
          </button>
        </div>
      </div>
    );
  }

  const active = phase === 'live';
  return (
    <div className="hc-practice-stage">
      <Card>
        <StatusPill tone={active ? 'success' : 'neutral'}>
          {active ? 'Taking attendance' : 'Ended — not finalized'}
        </StatusPill>
        <h3>
          {PRACTICE_COURSE.code} — {PRACTICE_COURSE.name}
        </h3>
        <p className="meta">
          {present.length} of {PRACTICE_ROSTER.length} seen so far
        </p>
      </Card>

      {active && (
        <div className="hc-fake-camera">
          <div className="hc-fake-picture" role="img" aria-label="Pretend camera picture">
            {camera ? 'Pretend camera: a classroom would show here' : 'Camera off'}
          </div>
          <div className="hc-row">
            {camera ? (
              <button type="button" onClick={() => setCamera(false)}>
                Pause camera
              </button>
            ) : (
              <button type="button" className="primary" onClick={startCamera}>
                Start camera
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setCamera(false);
                setPhase('ended');
                setSaid('The session has ended. It now waits under Waiting to be finalized.');
              }}
            >
              End session
            </button>
          </div>
        </div>
      )}

      <p className="hc-practice-said" role="status">
        {said}
      </p>

      {suggestions.length > 0 && (
        <>
          <SectionLabel>Needs your decision</SectionLabel>
          <ScrollRegion label="Practice suggestions">
            <table className="data" aria-label="Practice suggestions">
              <tbody>
                {suggestions.map((id) => {
                  const student = PRACTICE_ROSTER.find((item) => item.id === id);
                  return (
                    <tr key={id}>
                      <td>{student.name}</td>
                      <td>{student.confidence.toFixed(2)}</td>
                      <td className="meta">seen 2 times</td>
                      <td>
                        <button type="button" onClick={() => record(id, 'present')}>
                          Mark present
                        </button>{' '}
                        <button
                          type="button"
                          onClick={() => {
                            setSuggestions((current) => current.filter((other) => other !== id));
                            setSaid(`Dismissed. ${student.name} stays under Not seen yet.`);
                          }}
                        >
                          Dismiss
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </ScrollRegion>
        </>
      )}

      <SectionLabel>Present ({present.length})</SectionLabel>
      {present.length === 0 ? (
        <EmptyState compact icon="camera" title="Nobody has been recognised yet." />
      ) : (
        <ScrollRegion label="Practice present">
          <table className="data" aria-label="Practice present">
            <thead>
              <tr>
                <th>Student</th>
                <th>Marked by</th>
                <th>Confidence</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {present.map((student) => {
                const mark = records[student.id];
                return (
                  <tr key={student.id}>
                    <td>{student.name}</td>
                    <td>
                      {mark.by === 'ai' ? (
                        <StatusPill tone={mark.review === 'confirmed' ? 'success' : 'warning'}>
                          {mark.review === 'confirmed' ? 'AI · confirmed' : 'AI · unreviewed'}
                        </StatusPill>
                      ) : (
                        <StatusPill tone="neutral">you</StatusPill>
                      )}
                    </td>
                    <td>{mark.confidence != null ? mark.confidence.toFixed(2) : '—'}</td>
                    <td>
                      {mark.by === 'ai' && mark.review !== 'confirmed' && (
                        <>
                          <button
                            type="button"
                            onClick={() => {
                              setRecords((current) => ({
                                ...current,
                                [student.id]: { ...mark, review: 'confirmed' },
                              }));
                              setSaid(`${student.name}'s mark is confirmed.`);
                            }}
                          >
                            Confirm
                          </button>{' '}
                        </>
                      )}
                      <button type="button" onClick={() => record(student.id, 'absent')}>
                        Not present
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollRegion>
      )}

      <SectionLabel>Not seen yet ({notSeen.length})</SectionLabel>
      <p className="meta">Not absent — not yet. These become absences only when you finalize the session.</p>
      {notSeen.length > 0 && (
        <ScrollRegion label="Practice not seen yet">
          <table className="data" aria-label="Practice not seen yet">
            <tbody>
              {notSeen.map((student) => (
                <tr key={student.id}>
                  <td>{student.name}</td>
                  <td>
                    <button type="button" onClick={() => record(student.id, 'present')}>
                      Mark present
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      )}

      <SectionLabel>Finish</SectionLabel>
      <p className="meta">
        Finalizing records {notSeen.length} absence{notSeen.length === 1 ? '' : 's'} and closes the
        session. This is the point at which absences start to count.
      </p>
      <button type="button" className="primary" onClick={() => setPhase('finalized')}>
        Finalize attendance
      </button>
    </div>
  );
}
