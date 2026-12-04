import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import type { EmailOtpType } from '@supabase/supabase-js';
import { Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import { supabase } from '../../lib/supabase';

export function AuthCallbackPage() {
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    const completeAuth = async () => {
      try {
        const searchParams = new URLSearchParams(window.location.search);
        const hashParams = new URLSearchParams(window.location.hash.replace(/^#/, ''));

        const errorDescription =
          searchParams.get('error_description') || hashParams.get('error_description');
        if (errorDescription) {
          throw new Error(errorDescription);
        }

        const code = searchParams.get('code');
        const tokenHash = searchParams.get('token_hash');
        const type = searchParams.get('type') as EmailOtpType | null;

        if (code) {
          const { error: exchangeError } = await supabase.auth.exchangeCodeForSession(code);
          if (exchangeError) throw exchangeError;
        } else if (tokenHash && type) {
          const { error: verifyError } = await supabase.auth.verifyOtp({
            token_hash: tokenHash,
            type,
          });
          if (verifyError) throw verifyError;
        } else {
          // For implicit flow (#access_token=...), allow detectSessionInUrl to hydrate the session
          const { data, error: sessionError } = await supabase.auth.getSession();
          if (sessionError) throw sessionError;
          if (!data.session && !hashParams.get('access_token')) {
            throw new Error('No active session or verification token found in callback URL.');
          }
        }

        if (!active) return;
        toast.success('Signed in successfully');
        navigate('/tickets', { replace: true });
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'Authentication failed.');
      }
    };

    void completeAuth();
    return () => {
      active = false;
    };
  }, [navigate]);

  if (error) {
    return (
      <div className="mx-auto mt-16 max-w-md rounded-2xl border border-rose-200 bg-white p-6 text-center shadow-xs">
        <h1 className="text-lg font-bold text-slate-900">Authentication Failed</h1>
        <p className="mt-2 text-sm text-rose-600">{error}</p>
        <button
          type="button"
          onClick={() => navigate('/', { replace: true })}
          className="mt-5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
        >
          Return to Help Center
        </button>
      </div>
    );
  }

  return (
    <div className="flex min-h-[50vh] flex-col items-center justify-center gap-3 text-slate-600">
      <Loader2 className="h-6 w-6 animate-spin text-indigo-600" />
      <p className="text-sm font-medium">Completing secure sign-in...</p>
    </div>
  );
}