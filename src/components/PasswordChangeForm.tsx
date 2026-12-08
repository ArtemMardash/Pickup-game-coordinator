import { useId, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../lib/api'
import { authHeader, endpoints } from '../lib/endpoints'
import { useAuth } from '../state/authContext'
import { Button } from './ui/Button'
import styles from './SettingsModal.module.css'

const EMPTY_PASSWORDS = {
  current: '',
  next: '',
  confirm: '',
}

export function PasswordChangeForm() {
  const { token } = useAuth()
  const id = useId()
  const [passwords, setPasswords] = useState(EMPTY_PASSWORDS)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !token) return

    setError(null)
    setSaved(false)

    if (passwords.next !== passwords.confirm) {
      setError('New passwords do not match.')
      return
    }

    if (
      passwords.next.length < 8 ||
      new TextEncoder().encode(passwords.next).length > 72
    ) {
      setError('New password must be at least 8 characters and at most 72 UTF-8 bytes.')
      return
    }

    setBusy(true)

    try {
      await api<void>(endpoints.users.changePassword, {
        method: 'POST',
        headers: {
          ...authHeader(token),
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          current_password: passwords.current,
          new_password: passwords.next,
        }),
      })

      setPasswords(EMPTY_PASSWORDS)
      setSaved(true)
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : 'Could not change password',
      )
    } finally {
      setBusy(false)
    }
  }

  const fields = [
    {
      key: 'current',
      label: 'Current password',
      autoComplete: 'current-password',
      minLength: 1,
    },
    {
      key: 'next',
      label: 'New password',
      autoComplete: 'new-password',
      minLength: 8,
    },
    {
      key: 'confirm',
      label: 'Confirm new password',
      autoComplete: 'new-password',
      minLength: 8,
    },
  ] as const

  return (
    <form
      className={styles.form}
      onSubmit={handleSubmit}
      aria-labelledby={`${id}-title`}
    >
      <section className={styles.section}>
        <h3 className={styles.sectionTitle} id={`${id}-title`}>
          Change password
        </h3>

        {fields.map((field) => (
          <div className={styles.field} key={field.key}>
            <label
              className={styles.label}
              htmlFor={`${id}-${field.key}`}
            >
              {field.label}
            </label>
            <input
              id={`${id}-${field.key}`}
              className={styles.input}
              type="password"
              name={field.key}
              value={passwords[field.key]}
              onChange={(event) => {
                const value = event.target.value
                setPasswords((current) => ({
                  ...current,
                  [field.key]: value,
                }))
                setError(null)
                setSaved(false)
              }}
              autoComplete={field.autoComplete}
              minLength={field.minLength}
              maxLength={72}
              required
              disabled={busy}
            />
          </div>
        ))}

        <p className={styles.hint}>
          Use at least 8 characters. Your current password is required.
        </p>
      </section>

      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}

      {saved && (
        <p className={styles.savedNote} role="status">
          Password changed. Use your new password next time you sign in.
        </p>
      )}

      <footer className={styles.footer}>
        <Button
          type="submit"
          className={styles.saveButton}
          disabled={busy || !token}
        >
          {busy ? 'Changing…' : 'Change password'}
        </Button>
      </footer>
    </form>
  )
}