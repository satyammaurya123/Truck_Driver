import { type ServerState, serverStatusText } from '../lib/serverState';

interface ServerStatusMessageProps {
  state: ServerState;
}

/**
 * One line while the back end starts, or when it cannot be reached; empty otherwise. A
 * live region that is always there, so screen readers announce each change.
 */
export function ServerStatusMessage({ state }: ServerStatusMessageProps) {
  return <p role="status">{serverStatusText(state)}</p>;
}
