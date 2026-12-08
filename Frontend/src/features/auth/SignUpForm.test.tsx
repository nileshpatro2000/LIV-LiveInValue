import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { SignUpForm } from './SignUpForm'

describe('SignUpForm', () => {
  it('requires valid details and submits the selected allowed role', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn().mockResolvedValue(undefined)
    render(<SignUpForm error={null} isSubmitting={false} onSubmit={onSubmit} />)

    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('Enter your full name.')).toBeInTheDocument()
    expect(onSubmit).not.toHaveBeenCalled()

    await user.type(screen.getByLabelText('Full name'), 'Alex Tenant')
    await user.type(screen.getByLabelText('Email address'), 'alex@example.com')
    await user.type(screen.getByLabelText('Create a password'), 'valid-password')
    await user.click(screen.getByRole('button', { name: 'Listing a place' }))
    await user.click(screen.getByRole('button', { name: 'Create account' }))

    await waitFor(() => expect(onSubmit).toHaveBeenCalled())
    expect(onSubmit.mock.calls[0][0]).toEqual({
      full_name: 'Alex Tenant',
      email: 'alex@example.com',
      phone: '',
      password: 'valid-password',
      requested_role: 'OWNER',
    })
  })
})
