import { useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { Inbox, Plus, Search, Tag, UserRound } from 'lucide-react'
import { caseName, formatTime, type CaseSummary } from './workspace'
import { caseStatus, initials, label, matchesView, views, type View } from './cockpit/presentation'
import styles from './Cockpit.module.css'

export function Queue({ tickets, items, selected, select, search, setSearch, view, setView,
  loading, error, retry, canImport, openImport, connection, connectionReady }: {
  tickets: CaseSummary[]
  items: CaseSummary[]
  selected: string | undefined
  select: (id: string) => void
  search: string
  setSearch: (value: string) => void
  view: View
  setView: (view: View) => void
  loading: boolean
  error: string | undefined
  retry: () => void
  canImport: boolean
  openImport: () => void
  connection: ReactNode
  connectionReady: boolean
}) {
  const [focused, setFocused] = useState<string>()
  const buttons = useRef(new Map<string, HTMLButtonElement>())
  const tabbable = items.find(item => item.id === focused)?.id
    ?? items.find(item => item.id === selected)?.id ?? items[0]?.id

  function navigate(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const positions: Record<string, number> = {
      ArrowDown: Math.min(index + 1, items.length - 1), ArrowUp: Math.max(index - 1, 0),
      Home: 0, End: items.length - 1,
    }
    const target = positions[event.key]
    if (target === undefined) return
    event.preventDefault()
    buttons.current.get(items[target].id)?.focus()
  }

  return <section className={styles.queue} aria-labelledby="queue-heading">
    <header className={styles.queueControls}>
      <div className={styles.identity}>
        <strong>Bayline</strong><span>Advisor Cockpit</span>
      </div>
      <div className={styles.queueTitle}>
        <h1 id="queue-heading" tabIndex={-1}>Inbox</h1>
        <button type="button" className={styles.importButton} onClick={openImport} disabled={!canImport}>
          <Plus size={17} aria-hidden="true" /> Import chat
        </button>
      </div>
      <div className={styles.readiness} role="status">
        <span className={connectionReady ? styles.readyDot : styles.waitDot} aria-hidden="true" />{connection}
      </div>
      <label className={styles.search}>
        <Search size={17} aria-hidden="true" />
        <span className="sr-only">Search conversations</span>
        <input type="search" placeholder="Search name, vehicle or request" value={search}
          onChange={event => setSearch(event.target.value)} />
      </label>
      <div className={styles.filters} role="group" aria-label="Inbox filters">
        {views.map(name => <button type="button" key={name} aria-pressed={view === name}
          onClick={() => setView(name)}>
          <span>{name}</span><span className={styles.count}>{tickets.filter(item => matchesView(item, name)).length}</span>
        </button>)}
      </div>
    </header>
    <div className={styles.queueBody}>
      {error && <div className={styles.queueError} role="alert">{error} <button type="button" className={styles.textButton} onClick={retry}>Retry inbox</button></div>}
      {items.length > 0 ? <ul className={styles.queueList} aria-label="Conversations">
        {items.map((item, index) => {
          const [status, tone] = caseStatus(item)
          return <li key={item.id}>
            <button type="button" ref={node => {
              if (node) buttons.current.set(item.id, node)
              else buttons.current.delete(item.id)
            }} tabIndex={item.id === tabbable ? 0 : -1} aria-current={item.id === selected}
            onFocus={() => setFocused(item.id)} onKeyDown={event => navigate(event, index)}
            onClick={() => select(item.id)} className={styles.queueRow} data-ticket={item.id}>
              <span aria-hidden="true" className={styles.avatar}>{initials(item.customer_name) || <UserRound size={17} />}</span>
              <span className={styles.queueRowText}>
                <span className={styles.rowTop}>
                  <strong title={caseName(item)}>{caseName(item)}</strong>
                  <time dateTime={item.created_at}>{formatTime(item.created_at, 'compact')}</time>
                </span>
                <span>{label(item.intent)}</span>
                {item.vehicle.model && <span className={styles.rowVehicle} title={item.vehicle.model}>{item.vehicle.model}</span>}
                <span className={styles.rowStatus}>
                  <span className={styles.pill} data-tone={tone}>{status}</span>
                  {item.verified_lead && <Tag size={14} className={styles.salesIcon} role="img" aria-label="Sales opportunity" />}
                </span>
              </span>
            </button>
          </li>
        })}
      </ul> : !error && <div className={styles.queueEmpty}>
        <Inbox size={24} strokeWidth={1.6} aria-hidden="true" />
        {loading ? <p role="status">Loading the inbox…</p> : tickets.length === 0 && view === views[0] && !search.trim() ? <>
          <strong>No conversations yet</strong>
          <p>Imported chats will appear here.</p>
        </> : <>
          <strong>No matching conversations</strong>
          <button className={styles.textButton} type="button" onClick={() => { setView(views[0]); setSearch('') }}>Clear filters</button>
        </>}
      </div>}
    </div>
  </section>
}
