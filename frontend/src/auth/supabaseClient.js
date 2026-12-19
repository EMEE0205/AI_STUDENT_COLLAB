// Only loaded when VITE_AUTH_MODE=supabase. Not tested against a real Supabase project:
// check sign-up and sign-in with your own project before relying on it.
import { createClient } from '@supabase/supabase-js'

const url = import.meta.env.VITE_SUPABASE_URL
const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY

if (!url || !anonKey) {
  throw new Error('Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in .env to use Supabase sign-in.')
}

export const supabase = createClient(url, anonKey)
