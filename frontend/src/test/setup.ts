import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

export const mockAuthenticatedUser = {
  id: '00000000-0000-0000-0000-000000000001',
  email: 'jamie@supportflow.local',
  app_metadata: { role: 'customer' },
  user_metadata: { full_name: 'Jamie Rivera' },
  aud: 'authenticated',
  created_at: '2026-01-01T00:00:00.000Z',
};

export const mockSession = {
  access_token: 'mock-jwt-access-token',
  refresh_token: 'mock-refresh-token',
  expires_in: 3600,
  token_type: 'bearer',
  user: mockAuthenticatedUser,
};

vi.mock('../hooks/useAuthSession', () => ({
  useAuthSession: vi.fn(() => ({
    session: mockSession,
    user: mockAuthenticatedUser,
    isLoading: false,
  })),
}));

vi.mock('../lib/supabase', () => ({
  supabase: {
    auth: {
      getSession: vi.fn().mockResolvedValue({ data: { session: mockSession }, error: null }),
      onAuthStateChange: vi.fn(() => ({
        data: { subscription: { unsubscribe: vi.fn() } },
      })),
      signInWithPassword: vi.fn().mockResolvedValue({ data: { session: mockSession }, error: null }),
      signUp: vi.fn().mockResolvedValue({ data: { session: mockSession }, error: null }),
      signOut: vi.fn().mockResolvedValue({ error: null }),
    },
  },
  signInWithEmail: vi.fn().mockResolvedValue({ session: mockSession }),
  signUpWithEmail: vi.fn().mockResolvedValue({ session: mockSession }),
  signInWithOAuth: vi.fn().mockResolvedValue({}),
}));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// Polyfill matchMedia for Sonner toast viewport listeners in jsdom
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: vi.fn().mockImplementation((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })),
});