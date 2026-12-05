import type { ApiSkillLevel, GameFilters, GameSort } from './endpoints'

/**
 * MAP FEATURE (Radius filter): limits of the radius slider, in whole miles.
 * (Replaces the old Location filter's fixed 5 / 10 / 25 mile options.)
 */
export const MIN_RADIUS_MILES = 1
export const MAX_RADIUS_MILES = 25
export const DEFAULT_RADIUS_MILES = 10

export interface Filters {
  /** Sport names, matching the API's `game_name`. */
  sports: string[]
  skillLevels: ApiSkillLevel[]
  languages: string[]
  sort: GameSort | null
  /**
   * MAP FEATURE (Radius filter). Null = off. Whole miles, 1 to 25.
   * This is a VIEW control: it draws a circle of this radius around the last
   * searched area and zooms the map to it. It never hides games, so it is not
   * sent to the server (see toQuery) and does not count in activeFilterCount.
   */
  radiusMiles: number | null
}

export const EMPTY_FILTERS: Filters = {
  sports: [],
  skillLevels: [],
  languages: [],
  sort: null,
  radiusMiles: null, // MAP FEATURE
}

/**
 * Number of active FILTERS. MAP FEATURE: sort no longer counts. Sorting only
 * reorders results (S11.1), so it must not show "Clear all" or the "No games
 * match your filters" message on its own. The radius does not count either:
 * it zooms the map but removes no games, so it can never cause an empty list.
 */
export function activeFilterCount(filters: Filters): number {
  return filters.sports.length + filters.skillLevels.length + filters.languages.length
}

/** Map the UI's filter shape onto the API query parameters. */
export function toQuery(filters: Filters): GameFilters {
  return {
    game_name: filters.sports.length > 0 ? filters.sports : undefined,
    skill_level: filters.skillLevels.length > 0 ? filters.skillLevels : undefined,
    language: filters.languages.length > 0 ? filters.languages : undefined,
    sort: filters.sort ?? undefined,
    // MAP FEATURE (Radius filter): lat / lng / radius_km are deliberately NOT
    // sent. Zooming to a radius must not hide games outside it.
    // MAP FEATURE: the API default is 50, which would silently drop pins.
    // 200 is the API maximum; see the notes for what to do beyond that.
    limit: 200,
  }
}
