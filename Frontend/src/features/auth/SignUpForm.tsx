import { zodResolver } from '@hookform/resolvers/zod'
import { Visibility, VisibilityOff } from '@mui/icons-material'
import {
  Alert,
  Box,
  Button,
  IconButton,
  InputAdornment,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
} from '@mui/material'
import { useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { signUpSchema, type SignUpValues } from './authSchemas'

interface SignUpFormProps {
  onSubmit: (values: SignUpValues) => Promise<void>
  error: string | null
  isSubmitting: boolean
}

export function SignUpForm({ onSubmit, error, isSubmitting }: SignUpFormProps) {
  const [showPassword, setShowPassword] = useState(false)
  const {
    register,
    control,
    handleSubmit,
    formState: { errors },
  } = useForm<SignUpValues>({
    resolver: zodResolver(signUpSchema),
    defaultValues: {
      full_name: '',
      email: '',
      phone: '',
      password: '',
      requested_role: 'TENANT',
    },
  })

  return (
    <Box component="form" className="auth-form signup-form" noValidate onSubmit={handleSubmit(onSubmit)}>
      {error && <Alert severity="error" role="alert">{error}</Alert>}
      <TextField
        {...register('full_name')}
        autoComplete="name"
        autoFocus
        fullWidth
        label="Full name"
        error={Boolean(errors.full_name)}
        helperText={errors.full_name?.message}
      />
      <TextField
        {...register('email')}
        autoComplete="email"
        fullWidth
        label="Email address"
        type="email"
        error={Boolean(errors.email)}
        helperText={errors.email?.message}
      />
      <TextField
        {...register('phone')}
        autoComplete="tel"
        fullWidth
        label="Phone number (optional)"
        type="tel"
        error={Boolean(errors.phone)}
        helperText={errors.phone?.message}
      />
      <TextField
        {...register('password')}
        autoComplete="new-password"
        fullWidth
        label="Create a password"
        type={showPassword ? 'text' : 'password'}
        error={Boolean(errors.password)}
        helperText={errors.password?.message ?? 'Use at least 8 characters.'}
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
      <Box className="role-picker">
        <span className="field-label" id="role-label">I am joining as</span>
        <Controller
          control={control}
          name="requested_role"
          render={({ field }) => (
            <ToggleButtonGroup
              aria-labelledby="role-label"
              exclusive
              fullWidth
              onChange={(_, value: 'TENANT' | 'OWNER' | null) => {
                if (value) field.onChange(value)
              }}
              value={field.value}
            >
              <ToggleButton value="TENANT">Looking for a room</ToggleButton>
              <ToggleButton value="OWNER">Listing a place</ToggleButton>
            </ToggleButtonGroup>
          )}
        />
      </Box>
      {errors.requested_role && <Alert severity="error">{errors.requested_role.message}</Alert>}
      <Button
        className="auth-submit"
        disabled={isSubmitting}
        fullWidth
        type="submit"
        variant="contained"
      >
        {isSubmitting ? 'Creating your account...' : 'Create account'}
      </Button>
    </Box>
  )
}
