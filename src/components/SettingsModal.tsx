import { useEffect, useId, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { ApiError } from '../lib/api'
import { initialsOf } from '../lib/avatar'
import { useAuth } from '../state/authContext'
import { Button } from './ui/Button'
import styles from './SettingsModal.module.css'

/**
 * Username and password are rendered read-only rather than as forms that would
 * fail on submit: `UserUpdate` forbids extra fields and there is no password
 * endpoint yet.
 */
export function SettingsModal({ onClose }: { onClose: () => void }) {
  const { user, updateProfile } = useAuth()
  const titleId = useId()
  const dialogRef = useRef<HTMLDivElement>(null)

  const [email, setEmail] = useState(user?.email ?? '')
  const [notifyNonCritical, setNotifyNonCritical] = useState(
    user?.notify_non_critical ?? true,
  )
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
  const notifyChanged = notifyNonCritical !== user.notify_non_critical
  const dirty = emailChanged || notifyChanged

  /** On the dialog, not on document, so Escape cannot also reach another modal. */
  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === 'Escape') onClose()
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!dirty) return
    setEmailError(null)
    setFormError(null)
    setSaved(null)
    setBusy(true)
    try {
      // Only changed fields: the server rejects a body with no fields, and an
      // unchanged email would still be re-checked for uniqueness.
      await updateProfile({
        ...(emailChanged ? { email: email.trim() } : {}),
        ...(notifyChanged ? { notify_non_critical: notifyNonCritical } : {}),
      })
      setSaved(emailChanged ? 'email' : 'plain')
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'Could not save changes'
      // 409 (taken) and 422 (malformed) are about the address itself, so the
      // message belongs next to it. Anything else is not the field's fault.
      const isEmailProblem =
        cause instanceof ApiError && (cause.status === 409 || cause.status === 422)
      if (isEmailProblem && emailChanged) setEmailError(message)
      else setFormError(message)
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

        <form className={styles.form} onSubmit={handleSubmit}>
          <section className={styles.section} aria-labelledby={`${titleId}-account`}>
            <h3 className={styles.sectionTitle} id={`${titleId}-account`}>
              Account
            </h3>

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
                <span className={styles.fieldError} id={`${titleId}-email-error`} role="alert">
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
              <span className={styles.label}>Username</span>
              <input
                className={`${styles.input} ${styles.readOnly}`}
                type="text"
                value={user.username}
                readOnly
                aria-describedby={`${titleId}-username-note`}
              />
              <span className={styles.hint} id={`${titleId}-username-note`}>
                Read-only for now — the API does not accept username changes yet.
              </span>
            </div>

            <div className={styles.field}>
              <span className={styles.label}>Password</span>
              <input
                className={`${styles.input} ${styles.readOnly}`}
                type="password"
                value="••••••••"
                readOnly
                aria-describedby={`${titleId}-password-note`}
              />
              <span className={styles.hint} id={`${titleId}-password-note`}>
                Changing your password is not available yet.
              </span>
            </div>
          </section>

          <section className={styles.section} aria-labelledby={`${titleId}-notify`}>
            <h3 className={styles.sectionTitle} id={`${titleId}-notify`}>
              Notifications
            </h3>

            <label className={styles.toggle}>
              <input
                className={styles.checkbox}
                type="checkbox"
                checked={notifyNonCritical}
                onChange={(event) => {
                  setNotifyNonCritical(event.target.checked)
                  setFormError(null)
                  setSaved(null)
                }}
              />
              <span className={styles.toggleBody}>
                <span className={styles.toggleLabel}>
                  Email me when someone joins or leaves my games
                </span>
                <span className={styles.hint}>
                  Only these low-priority updates can be turned off. Time, location
                  and cancellation notices are always sent while you are on a
                  roster.
                </span>
              </span>
            </label>

            <p className={styles.notice}>
              Email delivery is not switched on yet, so nothing is sent either way.
              Your choice is saved and will apply once it is.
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
            <Button type="button" variant="secondary" onClick={onClose}>
              Close
            </Button>
            <Button
              type="submit"
              className={`${styles.saveButton} ${saved ? styles.savedButton : ''}`}
              disabled={busy || !dirty}
            >
              {busy ? 'Saving…' : saved ? '✓ Saved' : 'Save changes'}
            </Button>
          </footer>
        </form>
      </div>
    </div>
  )
}
