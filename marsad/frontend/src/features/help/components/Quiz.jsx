import { useId, useRef, useState } from 'react';

import { HelpIcon } from './HelpIcon.jsx';

// An optional knowledge check with instant feedback. Each answer is a button (arrow keys in a
// radio group would answer as you move); once answered, the feedback says why and takes focus.
export function Quiz({ questions }) {
  const [answers, setAnswers] = useState({});
  const id = useId();
  const feedback = useRef([]);
  const answered = Object.keys(answers).length;
  const right = questions.filter((question, index) => answers[index] === question.answer).length;

  const choose = (index, option) => {
    setAnswers((current) => ({ ...current, [index]: option }));
    setTimeout(() => feedback.current[index]?.focus(), 0);
  };

  return (
    <div className="hc-quiz">
      <h3>
        Check what you learned <span className="meta">optional</span>
      </h3>
      {questions.map((question, index) => {
        const chosen = answers[index];
        const isAnswered = chosen !== undefined;
        const correct = chosen === question.answer;
        return (
          <div key={question.question} className="hc-question" role="group" aria-labelledby={`${id}-${index}`}>
            <p className="hc-question-text" id={`${id}-${index}`}>
              {index + 1}. {question.question}
            </p>
            <div className="hc-options">
              {question.options.map((option, choice) => {
                const state = !isAnswered
                  ? ''
                  : choice === question.answer
                    ? 'right'
                    : choice === chosen
                      ? 'wrong'
                      : 'muted';
                return (
                  <button
                    key={option}
                    type="button"
                    className={`hc-option ${state}`.trim()}
                    aria-pressed={chosen === choice}
                    disabled={isAnswered}
                    onClick={() => choose(index, choice)}
                  >
                    {state === 'right' && <HelpIcon name="check" size={16} />}
                    {state === 'wrong' && <HelpIcon name="cross" size={16} />}
                    <span>{option}</span>
                  </button>
                );
              })}
            </div>
            {isAnswered && (
              <p
                className={`hc-feedback ${correct ? 'right' : 'wrong'}`}
                tabIndex={-1}
                ref={(node) => {
                  feedback.current[index] = node;
                }}
              >
                <strong>{correct ? 'Correct.' : 'Not quite.'}</strong> {question.why}
              </p>
            )}
          </div>
        );
      })}
      {answered === questions.length && (
        <p className="hc-score" role="status">
          You got {right} of {questions.length} right.{' '}
          <button type="button" className="text-button" onClick={() => setAnswers({})}>
            Try again
          </button>
        </p>
      )}
    </div>
  );
}
