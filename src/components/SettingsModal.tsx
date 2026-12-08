import { useEffect, useId, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { ApiError } from '../lib/api'
import { initialsOf } from '../lib/avatar'
import { useAuth } from '../state/authContext'
import { Button } from './ui/Button'
import styles from './SettingsModal.module.css'
import { PasswordChangeForm } from './PasswordChangeForm'

type Tab = 'account' | 'password'

const TABS: { id: Tab; label: string }[] = [
  { id: 'account', label: 'Account' },
  { id: 'password', label: 'Password' },
]

export function SettingsModal({ onClose }: { onClose: () => void }) {
  const { user, updateProfile } = useAuth()
  const titleId = useId()
  const dialogRef = useRef<HTMLDivElement>(null)
  const [tab, setTab] = useState<Tab>('account')

  const [username, setUsername] = useState(user?.username ?? '')
  const [usernameError, setUsernameError] = useState<string | null>(null)
  const [email, setEmail] = useState(user?.email ?? '')
  // Field errors sit under the field that caused them; `formError` covers
  // everything else (network, server), which no single field can own.
  const [emailError, setEmailError] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const [saved, setSaved] = useState<'plain' | 'email' | null>(null)
  const [busy, setBusy] = useState(false)

  // No dependency on `onClose`: it changes every render, and re-running this
  // would pull the caret out of the field being typed in.
  useEffect(() => {
    dialogRef.current?.focus()
  }, [])

  if (!user) return null

  const emailChanged = email.trim() !== user.email
  const usernameChanged = username.trim() !== user.username
  const dirty = emailChanged || usernameChanged

  /** On the dialog, not on document, so Escape cannot also reach another modal. */
  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === 'Escape') onClose()
  }

  /** Arrow keys move between tabs, as the ARIA tabs pattern requires. */
  function handleTabKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
    if (step === 0) return
    event.preventDefault()
    const index = TABS.findIndex((item) => item.id === tab)
    const next = TABS[(index + step + TABS.length) % TABS.length]!
    setTab(next.id)
    document.getElementById(`${titleId}-tab-${next.id}`)?.focus()
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!dirty || busy) return

    setEmailError(null)
    setUsernameError(null)
    setFormError(null)
    setSaved(null)

    const cleanUsername = username.trim()

    if (cleanUsername.length < 3 || cleanUsername.length > 50) {
      setUsernameError('Username must contain 3–50 characters.')
      return
    }

    setBusy(true)

    try {
      await updateProfile({
        ...(emailChanged ? { email: email.trim() } : {}),
        ...(usernameChanged ? { username: cleanUsername } : {}),
      })

      setUsername(cleanUsername)
      setSaved(emailChanged ? 'email' : 'plain')
    } catch (cause) {
      const message =
        cause instanceof Error ? cause.message : 'Could not save changes'

      if (
        cause instanceof ApiError &&
        cause.status === 409 &&
        message === 'Username is already in use'
      ) {
        setUsernameError(message)
      } else if (
        cause instanceof ApiError &&
        cause.status === 409 &&
        message === 'Email is already in use'
      ) {
        setEmailError(message)
      } else {
        setFormError(message)
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={styles.overlay} onMouseDown={onClose}>
      <div
        className={styles.dialog}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        ref={dialogRef}
        tabIndex={-1}
        onKeyDown={handleKeyDown}
        onMouseDown={(event) => event.stopPropagation()}
      >
        <header className={styles.header}>
          <div className={styles.identity}>
            <span className={styles.avatar} aria-hidden="true">
              {initialsOf(user.username)}
            </span>
            <div>
              <h2 className={styles.title} id={titleId}>
                Settings
              </h2>
              <p className={styles.subtitle}>
                {user.username} · joined {new Date(user.created_at).getFullYear()}
              </p>
            </div>
          </div>
          <button
            type="button"
            className={styles.close}
            onClick={onClose}
            aria-label="Close settings"
          >
            ×
          </button>
        </header>

        <div className={styles.tabs} role="tablist" aria-label="Settings sections">
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              id={`${titleId}-tab-${item.id}`}
              aria-selected={tab === item.id}
              aria-controls={`${titleId}-panel-${item.id}`}
              tabIndex={tab === item.id ? 0 : -1}
              className={`${styles.tab} ${tab === item.id ? styles.tabActive : ''}`}
              onClick={() => setTab(item.id)}
              onKeyDown={handleTabKeyDown}
            >
              {item.label}
            </button>
          ))}
        </div>

        {tab === 'account' ? (
          <form
            className={styles.form}
            onSubmit={handleSubmit}
            role="tabpanel"
            id={`${titleId}-panel-account`}
            aria-labelledby={`${titleId}-tab-account`}
          >
            <section className={styles.section}>
              <label className={styles.field}>
                <span className={styles.label}>Email</span>
                <input
                  className={`${styles.input} ${emailError ? styles.inputInvalid : ''}`}
                  type="email"
                  name="email"
                  value={email}
                  onChange={(event) => {
                    setEmail(event.target.value)
                    setEmailError(null)
                    setFormError(null)
                    setSaved(null)
                  }}
                  autoComplete="email"
                  required
                  maxLength={254}
                  aria-invalid={emailError ? true : undefined}
                  aria-describedby={emailError ? `${titleId}-email-error` : undefined}
                />
                {emailError && (
                  <span
                    className={styles.fieldError}
                    id={`${titleId}-email-error`}
                    role="alert"
                  >
                    {emailError}
                  </span>
                )}
                {saved === 'email' && (
                  <span className={styles.savedNote}>
                    Sign in with your new email next time.
                  </span>
                )}
              </label>

              <div className={styles.field}>
                <label className={styles.label} htmlFor={`${titleId}-username`}>
                  Username
                </label>
                <input
                  id={`${titleId}-username`}
                  className={`${styles.input} ${usernameError ? styles.inputInvalid : ''}`}
                  type="text"
                  name="username"
                  value={username}
                  onChange={(event) => {
                    setUsername(event.target.value)
                    setUsernameError(null)
                    setFormError(null)
                    setSaved(null)
                  }}
                  autoComplete="username"
                  required
                  minLength={3}
                  maxLength={50}
                  disabled={busy}
                  aria-invalid={usernameError ? true : undefined}
                  aria-describedby={
                    usernameError ? `${titleId}-username-error` : undefined
                  }
                />
                {usernameError && (
                  <span
                    className={styles.fieldError}
                    id={`${titleId}-username-error`}
                    role="alert"
                  >
                    {usernameError}
                  </span>
                )}
              </div>

              <p className={styles.hint}>
                We email you when you join a game, and when a game you joined is
                cancelled or its time or location changes. These emails are
                always sent.
              </p>
            </section>

            {formError && (
              <p className={styles.error} role="alert">
                {formError}
              </p>
            )}

            <footer className={styles.footer}>
              {/* Visually the button shows "Saved"; this announces the same thing
                  to screen readers, which miss a label swap on a passed button. */}
              <span className="visually-hidden" role="status">
                {saved === 'email'
                  ? 'Saved. Sign in with your new email next time.'
                  : saved
                    ? 'Saved.'
                    : ''}
              </span>
              <Button
                type="submit"
                className={`${styles.saveButton} ${saved ? styles.savedButton : ''}`}
                disabled={busy || !dirty}
              >
                {busy ? 'Saving…' : saved ? '✓ Saved' : 'Save changes'}
              </Button>
            </footer>
          </form>
        ) : (
          <div
            role="tabpanel"
            id={`${titleId}-panel-password`}
            aria-labelledby={`${titleId}-tab-password`}
          >
            <PasswordChangeForm />
          </div>
        )}
      </div>
    </div>
  )
}
