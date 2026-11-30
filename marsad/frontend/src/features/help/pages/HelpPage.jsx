import { lazy, Suspense } from 'react';

import { Loading } from '../../../shared/ui/Pieces.jsx';

// The Help Center is loaded only when someone opens Help, so it adds nothing to the rest of the
// app's first load. The route (/help) and the navigation are unchanged.
const HelpCenter = lazy(() => import('../components/HelpCenter.jsx'));

export default function HelpPage() {
  return (
    <Suspense fallback={<Loading shape="cards" rows={2}>Loading Help…</Loading>}>
      <HelpCenter />
    </Suspense>
  );
}
