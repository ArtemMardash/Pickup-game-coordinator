import { useEffect, useId, useRef, useState } from 'react'
import { DEFAULT_RADIUS_MILES, MAX_RADIUS_MILES, MIN_RADIUS_MILES } from '../lib/filters'
import { mapsConfigured } from '../lib/googleMaps'
import styles from './RadiusFilter.module.css'

/**
 * MAP FEATURE (new file). "Radius" filter. It replaces the old Location
 * filter: there is no area box here any more. The radius is drawn around the
 * LAST AREA SEARCHED in the search bar, and the map zooms to fit it.
 *
 * A slider picks whole miles from 1 to 25. Apply draws the circle and zooms;
 * games outside the circle are NOT hidden (they stay on the map and in the
 * list), so this only changes the view.
 *
 * Looks and behaves like the other FilterMenu buttons in the filter bar.
 */
interface RadiusFilterProps {
  /** Whole miles, or null when off. */
  value: number | null
  onChange: (next: number | null) => void
  /** Label of the last searched area, or null if nothing was searched yet. */
  centerLabel: string | null
}

export function RadiusFilter({ value, onChange, centerLabel }: RadiusFilterProps) {
  const panelId = useId()
  const sliderId = useId()
  const wrapperRef = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const [miles, setMiles] = useState(value ?? DEFAULT_RADIUS_MILES)
  const enabled = mapsConfigured()
  const hasCenter = centerLabel !== null

  useEffect(() => {
    if (!open) return
    function onPointerDown(event: MouseEvent) {
      if (!wrapperRef.current?.contains(event.target as Node)) setOpen(false)
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open])

  // "Clear all" in the filter bar changes `value` from outside; mirror that.
  useEffect(() => {
    setMiles(value ?? DEFAULT_RADIUS_MILES)
  }, [value])

  function apply() {
    onChange(miles)
    setOpen(false)
  }

  const unit = (n: number) => (n === 1 ? 'mile' : 'miles')
  const shortCenter = centerLabel ? centerLabel.split(',')[0] : ''

  return (
    <div className={styles.wrapper} ref={wrapperRef}>
      <button
        type="button"
        className={`${styles.trigger} ${value !== null ? styles.triggerActive : ''}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        disabled={!enabled}
        title={enabled ? undefined : 'Set VITE_GOOGLE_MAPS_API_KEY to enable the radius filter'}
        onClick={() => setOpen((current) => !current)}
      >
        <span>{value !== null ? `Radius · ${value} mi` : 'Radius'}</span>
        <svg
          className={`${styles.chevron} ${open ? styles.chevronOpen : ''}`}
          width="12"
          height="12"
          viewBox="0 0 12 12"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M2.5 4.5L6 8L9.5 4.5"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </button>

      {open && (
        <div className={styles.panel} id={panelId} role="dialog" aria-label="Radius around searched area">
          <p className={styles.center}>
            {hasCenter ? (
              <>
                Around <strong>{shortCenter}</strong>, the last area you searched.
              </>
            ) : (
              'Search for an area in the search bar first. The radius is drawn around the last place you searched.'
            )}
          </p>

          <div className={styles.sliderBlock}>
            <div className={styles.sliderHeader}>
              <label className={styles.label} htmlFor={sliderId}>
                Radius
              </label>
              <output className={styles.value} htmlFor={sliderId}>
                {miles} {unit(miles)}
              </output>
            </div>
            <input
              id={sliderId}
              type="range"
              className={styles.slider}
              min={MIN_RADIUS_MILES}
              max={MAX_RADIUS_MILES}
              step={1}
              value={miles}
              disabled={!hasCenter}
              aria-valuetext={`${miles} ${unit(miles)}`}
              onChange={(event) => setMiles(Number(event.target.value))}
            />
            <div className={styles.ticks} aria-hidden="true">
              <span>{MIN_RADIUS_MILES} mi</span>
              <span>{MAX_RADIUS_MILES} mi</span>
            </div>
          </div>

          <p className={styles.note}>Games outside the radius stay on the map and in the list.</p>

          <div className={styles.actions}>
            {value !== null && (
              <button
                type="button"
                className={styles.clear}
                onClick={() => {
                  onChange(null)
                  setOpen(false)
                }}
              >
                Clear radius
              </button>
            )}
            <button type="button" className={styles.apply} onClick={apply} disabled={!hasCenter}>
              Apply
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
