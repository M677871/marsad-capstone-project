import { clipView, secondsLabel } from '../../../shared/utils/clip-state.js';

/** The compact state of a flag's clip, for an event row: a button when it can be watched. */
export function ClipCell({ clip, open, onToggle }) {
  const view = clipView(clip);
  if (view.kind !== 'ready') {
    return <span className={`meta clip-state clip-${view.kind}`}>{view.text}</span>;
  }
  return (
    <button type="button" aria-expanded={open} onClick={onToggle}>
      {open ? 'Hide clip' : `Watch clip (${secondsLabel(clip.duration_seconds)})`}
    </button>
  );
}
