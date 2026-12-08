import axios from 'axios'
import type { ApiErrorEnvelope } from './types'

const knownMessages: Record<string, string> = {
  ACCOUNT_SUSPENDED: 'This account is currently unavailable. Contact support for help.',
  EMAIL_ALREADY_REGISTERED: 'An account already exists for this email. Try signing in instead.',
  EMAIL_NOT_CONFIRMED: 'Please confirm your email before signing in.',
  INVALID_CREDENTIALS: 'That email and password combination was not recognized.',
  RATE_LIMITED: 'Too many attempts. Please wait a moment and try again.',
  ROLE_NOT_ALLOWED: 'Choose Tenant or Owner to create a public account.',
  SUPABASE_UNAVAILABLE: 'Sign-in is temporarily unavailable. Please try again shortly.',
}

export function getApiErrorMessage(error: unknown, fallback: string): string {
  if (!axios.isAxiosError<ApiErrorEnvelope>(error)) {
    return fallback
  }

  if (!error.response) {
    return 'We could not reach LIV. Check your connection and try again.'
  }

  const code = error.response.data?.error?.code
  if (code && knownMessages[code]) {
    return knownMessages[code]
  }

  if (error.response.status >= 500) {
    return 'LIV is having a moment. Please try again shortly.'
  }

  return error.response.data?.error?.message || fallback
}
