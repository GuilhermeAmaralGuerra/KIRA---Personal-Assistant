import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react';

type Tone = 'info' | 'error';
interface Notice {
  id: number;
  message: string;
  tone: Tone;
}

interface NotifyApi {
  info: (message: string) => void;
  error: (message: string) => void;
}

const NotifyContext = createContext<NotifyApi | null>(null);

export function NotifyProvider({ children }: { children: ReactNode }) {
  const [notices, setNotices] = useState<Notice[]>([]);
  const nextId = useRef(0);

  const show = useCallback((message: string, tone: Tone) => {
    const id = nextId.current++;
    setNotices((current) => [...current.slice(-2), { id, message, tone }]);
    window.setTimeout(() => setNotices((current) => current.filter((n) => n.id !== id)), 3200);
  }, []);

  const api = useMemo<NotifyApi>(
    () => ({ info: (m) => show(m, 'info'), error: (m) => show(m, 'error') }),
    [show],
  );

  return (
    <NotifyContext.Provider value={api}>
      {children}
      <div className="notices" aria-live="polite">
        {notices.map((notice) => (
          <div key={notice.id} role={notice.tone === 'error' ? 'alert' : 'status'} className={`notice notice--${notice.tone}`}>
            {notice.message}
          </div>
        ))}
      </div>
    </NotifyContext.Provider>
  );
}

export function useNotify(): NotifyApi {
  const context = useContext(NotifyContext);
  if (!context) throw new Error('useNotify precisa de <NotifyProvider>.');
  return context;
}
