import type { ReactNode } from 'react';

import styles from './AppLayout.module.css';

interface AppLayoutProps {
  /** The side panel: the trip form and, later, the route summaries. */
  sidebar: ReactNode;
  /** The main area: the map. */
  children: ReactNode;
}

/** The page frame: a header, a side panel and the main area. */
export function AppLayout({ sidebar, children }: AppLayoutProps) {
  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <h1 className={styles.title}>Truck Weather Router</h1>
      </header>
      <div className={styles.body}>
        <aside className={styles.sidebar} aria-label="Trip">
          {sidebar}
        </aside>
        <main className={styles.main}>{children}</main>
      </div>
    </div>
  );
}
