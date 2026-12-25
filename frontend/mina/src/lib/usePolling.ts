import { useEffect, useRef } from 'react';

/**
 * Run a task once on mount, and again when the tab becomes visible or focused.
 *
 * There is no timer: the old 15s/20s polling loops kept the server busy for no
 * reason. The panels now load once and refresh when the user comes back.
 */
export function usePolling(task: () => void | Promise<void>, _intervalMs?: number) {
  const latest = useRef(task);
  latest.current = task;

  useEffect(() => {
    void latest.current();

    const onVisible = () => {
      if (!document.hidden) void latest.current();
    };

    document.addEventListener('visibilitychange', onVisible);
    window.addEventListener('focus', onVisible);

    return () => {
      document.removeEventListener('visibilitychange', onVisible);
      window.removeEventListener('focus', onVisible);
    };
  }, []);
}
