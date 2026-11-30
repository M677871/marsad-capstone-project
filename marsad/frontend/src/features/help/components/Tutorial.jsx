import { useEffect, useId, useRef, useState } from 'react';

import { HelpIcon } from './HelpIcon.jsx';
import { Quiz } from './Quiz.jsx';

// A guided tutorial: one step at a time with Previous and Next, "Step 2 of 5", and an optional
// knowledge check once it is finished.
export function Tutorial({ tutorial }) {
  const [step, setStep] = useState(0);
  const [done, setDone] = useState(false);
  const [checking, setChecking] = useState(false);
  const titleId = useId();
  const stepHeading = useRef(null);
  const moved = useRef(false);
  const total = tutorial.steps.length;
  const current = tutorial.steps[step];

  // After Previous or Next, focus the new step so a screen reader reads it; never on first show.
  useEffect(() => {
    if (moved.current) stepHeading.current?.focus();
  }, [step, done]);

  const goTo = (next) => {
    moved.current = true;
    setStep(next);
  };

  return (
    <section className="hc-card hc-tutorial" aria-labelledby={titleId}>
      <div className="hc-card-head">
        <span className="hc-card-icon">
          <HelpIcon name="steps" />
        </span>
        <h2 id={titleId}>{tutorial.title}</h2>
      </div>
      {!done ? (
        <>
          <div className="hc-progress" aria-hidden="true">
            {tutorial.steps.map((item, index) => (
              <span key={item.title} className={index <= step ? 'on' : ''} />
            ))}
          </div>
          <p className="hc-step-count" aria-live="polite">
            Step {step + 1} of {total}
          </p>
          <h3 className="hc-step-title" ref={stepHeading} tabIndex={-1}>
            {current.title}
          </h3>
          <div className="hc-step-body hc-prose">{current.body}</div>
          <div className="hc-step-nav">
            <button type="button" onClick={() => goTo(step - 1)} disabled={step === 0}>
              <HelpIcon name="back" size={16} />
              Previous
            </button>
            {step < total - 1 ? (
              <button type="button" className="primary" onClick={() => goTo(step + 1)}>
                Next
                <HelpIcon name="arrow" size={16} />
              </button>
            ) : (
              <button
                type="button"
                className="primary"
                onClick={() => {
                  moved.current = true;
                  setDone(true);
                }}
              >
                Finish
                <HelpIcon name="check" size={16} />
              </button>
            )}
          </div>
        </>
      ) : (
        <div className="hc-tutorial-done">
          <h3 className="hc-step-title" ref={stepHeading} tabIndex={-1}>
            <HelpIcon name="check" className="hc-done-icon" />
            You have finished this tutorial
          </h3>
          <div className="hc-row">
            {tutorial.quiz && !checking && (
              <button type="button" className="primary" onClick={() => setChecking(true)}>
                Check what you learned
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                moved.current = true;
                setDone(false);
                setChecking(false);
                setStep(0);
              }}
            >
              Start again
            </button>
          </div>
          {checking && <Quiz questions={tutorial.quiz} />}
        </div>
      )}
    </section>
  );
}
