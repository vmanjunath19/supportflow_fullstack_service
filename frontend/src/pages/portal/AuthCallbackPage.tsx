import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import { supabase } from '../../lib/supabase';

export function AuthCallbackPage() {
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const completeOAuthLogin = async () => {
      try {
        const params = new URLSearchParams(window.location.search);
        const code = params.get('code');
        const errorDescription = params.get('error_description');

        if (errorDescription) {
          throw new Error(errorDescription);
        }

        if (code) {
          const { error: exchangeError } = await supabase.auth.exchangeCodeForSession(code);
          if (exchangeError) throw exchangeError;
        }

        toast.success('Signed in successfully');
        navigate('/tickets', { replace: true });
      } catch (err) {
        setError(err instanceof Error ? err.message : 'OAuth sign-in failed.');
      }
    };

    void completeOAuthLogin();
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