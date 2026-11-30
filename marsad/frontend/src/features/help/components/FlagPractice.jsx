import { useRef, useState } from 'react';

import {
  AlertCard,
  Card,
  ScrollRegion,
  SectionLabel,
  StatusBadge,
  StatusPill,
} from '../../../shared/ui/Pieces.jsx';
import { PRACTICE_COURSE, PRACTICE_FLAG } from '../data/practice.js';

// Reviewing a pretend flag, with the live exam page's labels. Nothing is requested or saved;
// the "clip" is a drawing standing in for the recorded seconds.
export function FlagPractice() {
  const [acknowledged, setAcknowledged] = useState(false);
  const [review, setReview] = useState(null);
  const [clip, setClip] = useState(false);
  const row = useRef(null);
  const flag = PRACTICE_FLAG;
  const unreviewed = review === null;

  const reset = () => {
    setAcknowledged(false);
    setReview(null);
    setClip(false);
  };

  return (
    <div className="hc-practice-stage">
      <Card>
        <StatusPill tone="success">Monitoring</StatusPill>
        <h3>
          {PRACTICE_COURSE.code} — Practice exam
        </h3>
        <p className="meta">6 present · 0 absent · 6 on the roster</p>
      </Card>

      {unreviewed && !acknowledged && (
        <AlertCard
          severity="critical"
          title={
            <>
              <strong>{flag.student}</strong> — Phone detected
            </>
          }
          actions={
            <>
              <button
                type="button"
                onClick={() => {
                  row.current?.scrollIntoView?.({ block: 'center' });
                  row.current?.querySelector('button')?.focus();
                }}
              >
                Review
              </button>
              <button type="button" onClick={() => setAcknowledged(true)}>
                Acknowledge
              </button>
            </>
          }
        >
          <span>{flag.time}</span> <span>confidence {flag.confidence.toFixed(2)}</span>
        </AlertCard>
      )}
      {acknowledged && unreviewed && (
        <p className="hc-practice-said" role="status">
          The card is hidden in this tab. The flag itself is still unreviewed, below.
        </p>
      )}

      <div className="hc-row">
        <SectionLabel>Flagged for review ({unreviewed ? 1 : 0})</SectionLabel>
        {!unreviewed && (
          <StatusBadge severity="success" icon="success">
            All reviewed
          </StatusBadge>
        )}
      </div>
      <ScrollRegion label="Practice flags">
        <table className="data" aria-label="Practice flags">
          <thead>
            <tr>
              <th>Time</th>
              <th>Student</th>
              <th>What was seen</th>
              <th>Confidence</th>
              <th>Clip</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr ref={row} className={unreviewed ? 'hc-flagged-row' : ''}>
              <td>{flag.time}</td>
              <td>{flag.student}</td>
              <td>{flag.what}</td>
              <td>{flag.confidence.toFixed(2)}</td>
              <td>
                <button type="button" onClick={() => setClip((open) => !open)} aria-expanded={clip}>
                  {clip ? 'Hide clip' : 'Watch clip (8 s)'}
                </button>
              </td>
              <td>
                {unreviewed ? (
                  <>
                    <button type="button" onClick={() => setReview('confirmed')}>
                      Confirm
                    </button>{' '}
                    <button type="button" onClick={() => setReview('dismissed')}>
                      Dismiss
                    </button>
                  </>
                ) : (
                  <StatusPill tone={review === 'confirmed' ? 'warning' : 'neutral'}>{review}</StatusPill>
                )}
              </td>
            </tr>
          </tbody>
        </table>
      </ScrollRegion>

      {clip && (
        <figure className="hc-fake-clip">
          <svg viewBox="0 0 320 120" role="img" aria-label="Drawing of a seat with a phone on the desk">
            <rect x="1" y="1" width="318" height="118" rx="10" className="hc-clip-frame" />
            <rect x="100" y="70" width="120" height="10" rx="3" className="hc-clip-desk" />
            <circle cx="160" cy="38" r="14" className="hc-clip-person" />
            <path d="M136 70c4-14 14-20 24-20s20 6 24 20" className="hc-clip-person" />
            <rect x="190" y="58" width="10" height="16" rx="2" className="hc-clip-phone" />
            <line x1="20" y1="104" x2="300" y2="104" className="hc-clip-track" />
            <line x1="150" y1="98" x2="150" y2="110" className="hc-clip-moment" />
          </svg>
          <figcaption className="meta">
            Practice clip: a drawing stands in for the recorded seconds. In the real app, the clip
            runs from a few seconds before the moment to a few seconds after, with the moment marked,
            and Confirm and Dismiss sit beside it.
          </figcaption>
        </figure>
      )}

      {!unreviewed && (
        <div className="hc-solution" role="status">
          <p className="hc-solution-title">Flag {review}</p>
          <p>
            In the real app your decision is recorded with your name.{' '}
            {review === 'dismissed'
              ? 'A dismissed flag’s clip is deleted sooner than a confirmed one’s.'
              : 'A confirmed flag’s clip is kept longer than a dismissed one’s.'}{' '}
            This was practice, so nothing was saved.
          </p>
          <button type="button" onClick={reset}>
            Practice again
          </button>
        </div>
      )}
    </div>
  );
}
