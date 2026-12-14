import { QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';

import { createQueryClient } from './queryClient';

// One cache for the whole app, created once when the module loads, as TanStack Query's
// quick start does. Inside a component it would be lost on every re-render.
const queryClient = createQueryClient();

interface AppProvidersProps {
  children: ReactNode;
}

/** App-wide context: the TanStack Query cache for server data. */
export function AppProviders({ children }: AppProvidersProps) {
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}
