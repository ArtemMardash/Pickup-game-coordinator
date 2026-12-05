import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react' // MAP FEATURE
import { initialsOf } from '../lib/avatar'
import { useAuth } from '../state/authContext'
import type { Tab } from '../types'
import { Button } from './ui/Button'
import styles from './TopNav.module.css'

interface TopNavProps {
  activeTab: Tab
  onTabChange: (tab: Tab) => void
  onCreatePost: () => void
  onOpenSettings: () => void
  /**
   * MAP FEATURE (F9): a working search bar shown in place of the built-in
   * one below, which only rendered an input and did nothing.
   */
  search?: ReactNode
  /**
   * MAP FEATURE (expanded map): while the map fills the screen the nav turns
   * transparent and hides everything except the search bar.
   */
  mapExpanded?: boolean
}

export function TopNav({
  activeTab,
  onTabChange,
  onCreatePost,
  onOpenSettings,
  search,
  mapExpanded = false, // MAP FEATURE (expanded map)
}: TopNavProps) {
  const { user, logout } = useAuth()
  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)

  // Close the menu on an outside click or Escape
  useEffect(() => {
    if (!menuOpen) return
    const onPointerDown = (event: MouseEvent) => {
      if (!menuRef.current?.contains(event.target as Node)) setMenuOpen(false)
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMenuOpen(false)
    }
    document.addEventListener('mousedown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [menuOpen])

  return (
    // MAP FEATURE (expanded map): navOverMap hides all but the search bar.
    <header className={`${styles.nav} ${mapExpanded ? styles.navOverMap : ''}`}>
      <div className={styles.brand}>
        <span className={styles.logo} aria-hidden="true">
          ⚡
        </span>
        <span className={styles.brandName}>Pickup Game</span>
      </div>

      <nav className={styles.tabs} aria-label="Primary">
        <button
          type="button"
          className={`${styles.tab} ${activeTab === 'explore' ? styles.tabActive : ''}`}
          aria-current={activeTab === 'explore' ? 'page' : undefined}
          onClick={() => onTabChange('explore')}
        >
          Explore
        </button>
        <button
          type="button"
          className={`${styles.tab} ${activeTab === 'my-games' ? styles.tabActive : ''}`}
          aria-current={activeTab === 'my-games' ? 'page' : undefined}
          onClick={() => onTabChange('my-games')}
        >
          My Games
        </button>
      </nav>

      {search}
      {/* MAP FEATURE: the original (inert) search field is hidden when a real
          search bar is passed in. Left in place so this diff stays small. */}
      <div className={styles.search} style={search ? { display: 'none' } : undefined}>
        <div className={styles.searchField}>
          <svg
            className={styles.searchIcon}
            width="16"
            height="16"
            viewBox="0 0 16 16"
            fill="none"
            aria-hidden="true"
          >
            <circle cx="7" cy="7" r="5" stroke="currentColor" strokeWidth="1.6" />
            <path
              d="M10.8 10.8L14 14"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
            />
          </svg>
          <input
            type="search"
            className={styles.searchInput}
            placeholder="Search by city, neighborhood, or address..."
            aria-label="Search games by city, neighborhood, or address"
          />
        </div>
      </div>

      <div className={styles.actions}>
        <Button onClick={onCreatePost}>+ Create Post</Button>
        <div className={styles.account} ref={menuRef}>
          <button
            type="button"
            className={styles.avatarButton}
            onClick={() => setMenuOpen((open) => !open)}
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            aria-label="Account menu"
          >
            <span className={styles.avatar} aria-hidden="true">
              {user ? initialsOf(user.username) : '?'}
            </span>
          </button>

          {menuOpen && (
            <div className={styles.menu} role="menu">
              <div className={styles.menuHeader}>
                <span className={styles.menuName}>{user?.username}</span>
                <span className={styles.menuEmail}>{user?.email}</span>
              </div>
              <button
                type="button"
                className={styles.menuItem}
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false)
                  onOpenSettings()
                }}
              >
                Settings
              </button>
              <button
                type="button"
                className={`${styles.menuItem} ${styles.menuItemDanger}`}
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false)
                  logout()
                }}
              >
                Sign out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}
