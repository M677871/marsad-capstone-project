import { useEffect, useMemo, useRef } from 'react';
import { useLocation } from 'react-router';

import { useAuth } from '../../../shared/auth/context.js';
import { buildIndex, resolveView } from '../utils/content.js';
import { FaqView } from './FaqView.jsx';
import { HelpHome } from './HelpHome.jsx';
import { HelpSearch } from './HelpSearch.jsx';
import { PracticeView } from './PracticeView.jsx';
import { TopicView } from './TopicView.jsx';
import { GuideView, TroubleshootingList } from './TroubleshootingView.jsx';
import '../styles/help.css';

// The Help Center. Which page of it shows comes from the URL's hash (#take-attendance, #faq,
// #trouble-camera, #practice-flag…), so every one can be shared and bookmarked and the browser's
// Back button works. "/" or Ctrl+K focuses the search from anywhere on it.
export default function HelpCenter() {
  const { me } = useAuth();
  const role = me?.role;
  const location = useLocation();
  const view = useMemo(() => resolveView(location.hash, role), [location.hash, role]);
  const index = useMemo(() => buildIndex(role), [role]);
  const searchInput = useRef(null);
  const heading = useRef(null);
  const root = useRef(null);
  const firstView = useRef(true);

  useEffect(() => {
    const onKeyDown = (event) => {
      const typing = event.target.closest?.('input, textarea, select, [contenteditable="true"]');
      const shortcut =
        ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === 'k') ||
        (event.key === '/' && !typing && !event.ctrlKey && !event.metaKey && !event.altKey);
      if (!shortcut) return;
      event.preventDefault();
      searchInput.current?.focus();
      searchInput.current?.select();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, []);

  // A new page of Help starts at its top, with focus on its heading (or on the question a FAQ
  // link opened); the very first visit to plain /help leaves focus where the app put it.
  useEffect(() => {
    if (firstView.current) {
      firstView.current = false;
      if (!location.hash) return;
    }
    const target = view.kind === 'faq' && view.item ? document.getElementById(view.item) : null;
    if (target) {
      target.scrollIntoView?.({ block: 'start' });
      target.querySelector('button')?.focus({ preventScroll: true });
      return;
    }
    root.current?.scrollIntoView?.({ block: 'start' });
    heading.current?.focus({ preventScroll: true });
  }, [location.key, location.hash, view.kind, view.item]);

  const search = <HelpSearch index={index} inputRef={searchInput} large={view.kind === 'home'} />;

  return (
    <div className="hc" ref={root}>
      {view.kind === 'home' ? (
        <HelpHome role={role} search={search} headingRef={heading} />
      ) : (
        <>
          <div className="hc-toolbar">{search}</div>
          {view.kind === 'topic' && <TopicView key={view.id} id={view.id} role={role} headingRef={heading} />}
          {view.kind === 'faq' && <FaqView role={role} item={view.item} headingRef={heading} />}
          {view.kind === 'troubleshooting' && <TroubleshootingList role={role} headingRef={heading} />}
          {view.kind === 'guide' && <GuideView key={view.id} id={view.id} role={role} headingRef={heading} />}
          {view.kind === 'practice' && <PracticeView key={view.id} id={view.id} headingRef={heading} />}
        </>
      )}
    </div>
  );
}
