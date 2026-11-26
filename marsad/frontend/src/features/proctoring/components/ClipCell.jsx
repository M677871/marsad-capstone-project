import { clipView, secondsLabel } from '../../../shared/utils/clip-state.js';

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
