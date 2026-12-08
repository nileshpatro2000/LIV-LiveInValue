import { z } from 'zod'

export const signInSchema = z.object({
  email: z.email('Enter a valid email address.'),
  password: z.string().min(1, 'Enter your password.'),
})

export const signUpSchema = z.object({
  full_name: z.string().trim().min(1, 'Enter your full name.').max(120, 'Name must be 120 characters or fewer.'),
  email: z.email('Enter a valid email address.'),
  phone: z.string().max(20, 'Phone number must be 20 characters or fewer.'),
  password: z.string().min(8, 'Use at least 8 characters.'),
  requested_role: z.enum(['TENANT', 'OWNER']),
})

export type SignInValues = z.infer<typeof signInSchema>
export type SignUpValues = z.infer<typeof signUpSchema>
