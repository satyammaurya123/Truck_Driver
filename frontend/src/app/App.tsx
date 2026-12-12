import { RouteMap } from '@/features/route-map';

import { AppLayout } from './AppLayout';

/** The root component: the page frame around the map. */
export function App() {
  return (
    <AppLayout>
      <RouteMap />
    </AppLayout>
  );
}
