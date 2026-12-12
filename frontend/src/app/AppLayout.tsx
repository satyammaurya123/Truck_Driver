import type { ReactNode } from 'react';

import styles from './AppLayout.module.css';

interface AppLayoutProps {
  children: ReactNode;
}

/** The page frame: a header and the main area. */
export function AppLayout({ children }: AppLayoutProps) {
  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <h1 className={styles.title}>Truck Weather Router</h1>
      </header>
      <main className={styles.main}>{children}</main>
    </div>
  );
}
