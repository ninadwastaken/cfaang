import { ReactNode, useEffect, useSyncExternalStore } from 'react';
import { clearSession, getSession, subscribeSession } from '../../api';
import { clearMeetingCache } from '../utils/meetingCache';
import Login from '../components/Login';

export default function AuthProvider({ children }: { children: ReactNode }) {
  const session = useSyncExternalStore(subscribeSession, getSession, () => null);
  useEffect(() => {
    if (!session) { clearMeetingCache(); return; }
    const timer = setTimeout(clearSession, Math.max(0, session.expiresAt - Date.now()));
    return () => clearTimeout(timer);
  }, [session]);
  // Unmount all search screens at sign-out so no prior session's results remain visible.
  return session ? <>{children}</> : <Login />;
}
