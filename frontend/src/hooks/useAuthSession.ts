import { useEffect, useState } from 'react';
import type { Session, User } from '@supabase/supabase-js';
import { supabase } from '../lib/supabase';

export type AppRole = 'customer' | 'agent' | 'admin';

export interface AuthSessionState {
  session: Session | null;
  user: User | null;
  role: AppRole;
  isSupportStaff: boolean;
  isLoading: boolean;
  signOut: () => Promise<void>;
}

function extractRole(user: User | null): AppRole {
  const rawRole = user?.app_metadata?.role;
  if (rawRole === 'admin' || rawRole === 'agent') {
    return rawRole;
  }
  return 'customer';
}

export function useAuthSession(): AuthSessionState {
  const [session, setSession] = useState<Session | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let mounted = true;

    supabase.auth
      .getSession()
      .then(({ data }) => {
        if (!mounted) return;
        setSession(data.session ?? null);
        setIsLoading(false);
      })
      .catch(() => {
        if (!mounted) return;
        setSession(null);
        setIsLoading(false);
      });

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      if (!mounted) return;
      setSession(nextSession);
      setIsLoading(false);
    });

    return () => {
      mounted = false;
      subscription.unsubscribe();
    };
  }, []);

  const user = session?.user ?? null;
  const role = extractRole(user);

  const signOut = async () => {
    await supabase.auth.signOut();
    setSession(null);
  };

  return {
    session,
    user,
    role,
    isSupportStaff: role === 'agent' || role === 'admin',
    isLoading,
    signOut,
  };
}