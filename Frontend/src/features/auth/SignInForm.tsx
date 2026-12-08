import { zodResolver } from '@hookform/resolvers/zod'
import { Visibility, VisibilityOff } from '@mui/icons-material'
import { Alert, Box, Button, IconButton, InputAdornment, TextField } from '@mui/material'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { signInSchema, type SignInValues } from './authSchemas'

interface SignInFormProps {
  onSubmit: (values: SignInValues) => Promise<void>
  error: string | null
  isSubmitting: boolean
}

export function SignInForm({ onSubmit, error, isSubmitting }: SignInFormProps) {
  const [showPassword, setShowPassword] = useState(false)
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<SignInValues>({
    resolver: zodResolver(signInSchema),
    defaultValues: { email: '', password: '' },
  })

  return (
    <Box component="form" className="auth-form" noValidate onSubmit={handleSubmit(onSubmit)}>
      {error && <Alert severity="error" role="alert">{error}</Alert>}
      <TextField
        {...register('email')}
        autoComplete="email"
        autoFocus
        fullWidth
        label="Email address"
        type="email"
        error={Boolean(errors.email)}
        helperText={errors.email?.message}
      />
      <TextField
        {...register('password')}
        autoComplete="current-password"
        fullWidth
        label="Password"
        type={showPassword ? 'text' : 'password'}
        error={Boolean(errors.password)}
        helperText={errors.password?.message}
        slotProps={{
          input: {
            endAdornment: (
              <InputAdornment position="end">
                <IconButton
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  edge="end"
                  onClick={() => setShowPassword((visible) => !visible)}
                  onMouseDown={(event) => event.preventDefault()}
                >
                  {showPassword ? <VisibilityOff /> : <Visibility />}
                </IconButton>
              </InputAdornment>
            ),
          },
        }}
      />
      <Button
        className="auth-submit"
        disabled={isSubmitting}
        fullWidth
        type="submit"
        variant="contained"
      >
        {isSubmitting ? 'Signing in...' : 'Sign in'}
      </Button>
    </Box>
  )
}
