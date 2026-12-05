import { useCallback, useEffect, useMemo, useState } from 'react'
import type { GameSummary } from '../lib/endpoints'
import { mapsConfigured } from '../lib/googleMaps'
import { groupPins } from '../lib/mapGames'
import type { MapRadius } from '../lib/mapGames' // MAP FEATURE (Radius filter)
import type { AreaSearchEvent } from './AreaSearch'
import { GameMap } from './GameMap'
import { MapPanel } from './MapPanel'
import styles from './MapView.module.css'

/**
 * MAP FEATURE (new file). Replaces <MapPanel /> in the split layout.
 *
 * Two layouts, ONE map:
 *   compact  - the panel beside the game list (what MapPanel used to fill)
 *   expanded - MAP FEATURE (full-screen map): the map takes over the WHOLE
 *              screen. Only the search bar (top nav) and the filter bar stay
 *              visible, floating over the map. The game list is hidden. The
 *              search bar and filters drive the same query as in the compact
 *              layout, so the pins always match the list.
 */
interface MapViewProps {
  /** The games shown in the list: filtered and sorted by the server. */
  games: GameSummary[]
  loading: boolean
  area: AreaSearchEvent | null
  /** MAP FEATURE (Radius filter): the circle to draw and zoom to, or null. */
  radius: MapRadius | null
  filtersActive: boolean
  onClearFilters: () => void
  onOpenGame: (gameId: number) => void
  /** MAP FEATURE (full-screen map): owned by App so the nav and filter bar can react. */
  expanded: boolean
  onExpandedChange: (expanded: boolean) => void
  focusTarget?: { gameId: number; seq: number } | null
}

export function MapView({
  games,
  loading,
  area,
  radius,
  filtersActive,
  onClearFilters,
  onOpenGame,
  expanded,
  onExpandedChange,
  focusTarget = null,
}: MapViewProps) {
  const [selectedKey, setSelectedKey] = useState<string | null>(null)
  const [prevFocusSeq, setPrevFocusSeq] = useState(0)

  const groups = useMemo(() => groupPins(games), [games])
  if (focusTarget && focusTarget.seq !== prevFocusSeq) {
    setPrevFocusSeq(focusTarget.seq)
    const group = groups.find((g) => g.games.some((x) => x.game_id === focusTarget.gameId))
    if (group) setSelectedKey(group.key)
  }
  const selected = groups.find((g) => g.key === selectedKey) ?? null

  /** "View full post": leave the expanded view so the post opens beside the list. */
  const openGame = useCallback(
    (gameId: number) => {
      onExpandedChange(false) // MAP FEATURE (full-screen map)
      setSelectedKey(null)
      onOpenGame(gameId)
    },
    [onOpenGame, onExpandedChange],
  )

  // Escape collapses the expanded map. Document-level, because focus is often
  // on <body> after clicking the map. Escape inside a text field or an open
  // menu is left to that control (it closes its own dropdown first).
  useEffect(() => {
    if (!expanded) return
    function onKeyDown(event: globalThis.KeyboardEvent) {
      if (event.key !== 'Escape') return
      const target = event.target as HTMLElement | null
      // (the Collapse button is itself aria-expanded, so exclude it explicitly)
      if (target?.closest('input, textarea, select, [aria-expanded="true"]:not([data-map-toggle])')) return
      onExpandedChange(false)
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [expanded, onExpandedChange])

  // MAP FEATURE (full-screen map): the page behind must not scroll while the
  // map covers it.
  useEffect(() => {
    if (!expanded) return
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = previous
    }
  }, [expanded])

  // Hooks are above; with no API key, show the original placeholder instead.
  if (!mapsConfigured()) {
    return (
      <MapPanel
        title="Map unavailable"
        subtitle="Add VITE_GOOGLE_MAPS_API_KEY to your .env file to turn on the map"
      />
    )
  }

  return (
    // The structure below is identical in both layouts (only the class
    // changes), so React keeps the same <GameMap> mounted when toggling.
    <div
      className={expanded ? styles.overlay : styles.inline}
      role={expanded ? 'region' : undefined}
      aria-label={expanded ? 'Expanded map' : undefined}
    >
      {/* MAP FEATURE (full-screen map): the sidebar game list that used to be
          shown here while expanded has been removed. */}
      <div className={styles.mapSlot}>
        <GameMap
          groups={groups}
          gamesLoading={loading}
          expanded={expanded}
          area={area}
          radius={radius}
          filtersActive={filtersActive}
          onClearFilters={onClearFilters}
          selected={selected}
          onSelectKey={setSelectedKey}
          onOpenGame={openGame}
          focusSeq={focusTarget?.seq ?? 0}
        >
          <button
            type="button"
            className={styles.toggle}
            aria-expanded={expanded}
            data-map-toggle=""
            onClick={() => onExpandedChange(!expanded)} // MAP FEATURE (full-screen map)
          >
            {expanded ? 'Collapse' : 'Expand'}
          </button>
        </GameMap>
      </div>
    </div>
  )
}
