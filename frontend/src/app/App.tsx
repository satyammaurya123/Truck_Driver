import { AppProviders } from './providers/AppProviders';
import { TripPlannerScreen } from './TripPlannerScreen';

/** The root component: app-wide providers around the one screen. */
export function App() {
  return (
    <AppProviders>
      <TripPlannerScreen />
    </AppProviders>
  );
}
