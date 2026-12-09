import { useRef, useState, type KeyboardEvent } from 'react'
import { Inbox, Search } from 'lucide-react'
import { caseName, caseStatus, humanize, type CaseSummary } from './workspace'
import styles from './Cockpit.module.css'

export const views = ['All', 'Needs review', 'Awaiting customer', 'Booked', 'Sales leads'] as const
export type View = typeof views[number]

function matches(item: CaseSummary, view: View) {
  switch (view) {
    case 'Needs review': return item.needs_review
    case 'Awaiting customer': return item.booking_status === 'awaiting_customer'
    case 'Booked': return item.booking_status === 'booked'
    case 'Sales leads': return item.verified_lead
    case 'All': return true
  }
}

export function Queue({ tickets, selected, select, search, setSearch, view, setView, loading, error, retry }: {
  tickets: CaseSummary[]
  selected: string | undefined
  select: (id: string) => void
  search: string
  setSearch: (value: string) => void
  view: View
  setView: (view: View) => void
  loading: boolean
  error: string | undefined
  retry: () => void
}) {
  const [focused, setFocused] = useState<string>()
  const buttons = useRef(new Map<string, HTMLButtonElement>())
  const needle = search.trim().toLowerCase()
  const items = tickets.filter(item => matches(item, view) && [
    item.customer_name, item.contact, item.vehicle.model, item.vehicle.reg_number,
    item.receipt_id, item.id, item.thread_id,
  ].some(value => value?.toLowerCase().includes(needle)))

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
    <div className={styles.queueControls}>
      <div className={styles.queueTitle}>
        <h2 id="queue-heading">Service queue</h2>
        {tickets.length > 0 && <span className={styles.count}>{tickets.length}</span>}
      </div>
      <label className={styles.search}>
        <Search size={17} aria-hidden="true" />
        <span className="sr-only">Search conversations</span>
        <input type="search" placeholder="Search conversations" value={search}
          onChange={event => setSearch(event.target.value)} />
      </label>
      <div className={styles.filters} role="group" aria-label="Queue views">
        {views.map(name => <button type="button" key={name} aria-pressed={view === name}
          onClick={() => setView(name)}>{name}</button>)}
      </div>
    </div>
    {items.length > 0 ? <ul className={styles.queueList} aria-label="Conversations">
      {items.map((item, index) => {
        const [status, tone] = caseStatus(item)
        const initials = item.customer_name?.trim().split(/\s+/).slice(0, 2).map(word => word[0]).join('')
        return <li key={item.id}>
          <button type="button" ref={node => {
            if (node) buttons.current.set(item.id, node)
            else buttons.current.delete(item.id)
          }} tabIndex={item.id === tabbable ? 0 : -1} aria-current={item.id === selected}
          onFocus={() => setFocused(item.id)} onKeyDown={event => navigate(event, index)}
          onClick={() => select(item.id)} className={styles.queueRow} data-ticket={item.id}>
            <span aria-hidden="true" className={styles.avatar}>{initials || <Inbox size={17} />}</span>
            <span className={styles.queueRowText}>
              <strong>{caseName(item)}</strong>
              <span>{item.vehicle.model || humanize(item.intent)}</span>
              {item.receipt_id && <small>{item.receipt_id}</small>}
            </span>
            <span className={`${styles.pill} ${styles[tone]}`}>{status}</span>
          </button>
        </li>
      })}
    </ul> : <div className={styles.queueEmpty}>
      <Inbox size={24} strokeWidth={1.6} aria-hidden="true" />
      {loading ? <p>Loading the service queue…</p> : error ? <>
        <p>{error}</p><button className={styles.textButton} onClick={retry}>Retry queue</button>
      </> : tickets.length === 0 && view === 'All' && !needle ? <>
        <strong>No conversations yet</strong>
        <p>Import a thread to add a case.</p>
      </> : <>
        <strong>No matching cases</strong>
        <button className={styles.textButton} onClick={() => { setView('All'); setSearch('') }}>Clear filters</button>
      </>}
    </div>}
  </section>
}
