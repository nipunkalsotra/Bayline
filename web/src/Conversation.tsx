import { useEffect, useRef, type RefObject } from 'react'
import { ArrowLeft, Bookmark, CalendarCheck, MessageCircle, MessagesSquare, PanelRight } from 'lucide-react'
import { caseName, formatSlot, formatTime, type CaseDetail, type Evidence } from './workspace'
import styles from './Cockpit.module.css'

export const evidenceLabels: Record<Evidence['field'], string> = {
  requested_slot: 'Slot evidence', escalation: 'Escalation evidence', sales_lead: 'Lead evidence',
}

export function Conversation({ detail, loading, error, retry, highlight, back, details, detailsButton, importThread }: {
  detail: CaseDetail | undefined
  loading: boolean
  error: string | undefined
  retry: () => void
  highlight: { evidence: Evidence } | null
  back: () => void
  details: () => void
  detailsButton: RefObject<HTMLButtonElement | null>
  importThread?: () => void
}) {
  const marked = useRef<HTMLElement>(null)
  useEffect(() => {
    const quote = marked.current
    if (!highlight || !quote) return
    quote.closest<HTMLElement>('article')?.focus({ preventScroll: true })
    quote.scrollIntoView({ block: 'center', behavior: 'instant' })
  }, [highlight])

  if (!detail) return <section className={styles.conversation} aria-label="Conversation">
    <div className={styles.placeholder}>
      <span className={styles.placeholderIcon}><MessagesSquare size={27} strokeWidth={1.6} /></span>
      {loading ? <h2>Loading conversation…</h2> : error ? <>
        <h2>Conversation unavailable</h2><p>{error}</p>
        <button className={styles.outlineButton} onClick={retry}>Retry conversation</button>
      </> : <>
        <h2>No thread selected</h2>
        <p>Import a thread JSON file to see the original conversation alongside the service ticket.</p>
        {importThread && <button className={styles.outlineButton} onClick={importThread}>Import thread</button>}
      </>}
      <button type="button" onClick={back} className={`${styles.iconButton} ${styles.backButton}`}>
        <ArrowLeft size={17} /> Queue
      </button>
    </div>
  </section>

  const messages = detail.source.messages.map((message, position) => ({ message, position }))
    .sort((a, b) => Date.parse(a.message.ts) - Date.parse(b.message.ts))
  return <section className={styles.conversation} aria-labelledby="conversation-heading">
    <header className={styles.conversationHeader}>
      <button type="button" onClick={back} className={`${styles.iconButton} ${styles.backButton}`} aria-label="Back to queue">
        <ArrowLeft size={19} />
      </button>
      <div className={styles.conversationTitle}>
        <h2 id="conversation-heading" tabIndex={-1}>{caseName(detail)}</h2>
        <p>{[detail.vehicle.model, detail.vehicle.reg_number].filter(Boolean).join(' · ') || 'Vehicle unverified'}</p>
      </div>
      <button type="button" ref={detailsButton} className={`${styles.outlineButton} ${styles.detailsButton}`} onClick={details}>
        <PanelRight size={17} /> Details
      </button>
    </header>
    <div className={styles.conversationBody}>
      <ol className={styles.messages} aria-label="Conversation messages">
        {messages.map(({ message, position }) => {
          const source = highlight?.evidence
          const index = source?.message_id === message.id && source.quote ? message.text.indexOf(source.quote) : -1
          const quote = index >= 0 ? source?.quote : undefined
          const fromCustomer = message.sender === 'customer'
          return <li key={position}><article tabIndex={-1} className={`${styles.message} ${fromCustomer ? styles.customer : styles.dealer}`}>
            <div className={styles.messageMeta}>
              <span><MessageCircle size={16} className={message.channel === 'whatsapp' ? styles.whatsapp : ''} aria-hidden="true" />
                <strong>{message.channel === 'whatsapp' ? 'WhatsApp' : 'SMS'}</strong>
                <span>· {fromCustomer ? 'Customer' : 'Advisor'}</span>
              </span>
              <time dateTime={message.ts}>{formatTime(message.ts)}</time>
            </div>
            <div className={styles.messageContent}>
              {message.type !== 'text' && <small>{message.type === 'forwarded' ? 'Forwarded' : 'Voice transcript'}</small>}
              <p>{quote ? <>{message.text.slice(0, index)}<mark ref={marked}>{quote}</mark>
                {message.text.slice(index + quote.length)}</> : message.text}</p>
              {quote && source && <span className={styles.sourceTag}><Bookmark size={13} /> {evidenceLabels[source.field]}</span>}
            </div>
          </article></li>
        })}
      </ol>
      {detail.booking_status === 'booked' && <div className={styles.timelineBooking}>
        <span className={styles.miniIcon}><CalendarCheck size={16} /></span>
        <div><strong>Booking confirmed</strong>
          {detail.confirmed_slot && <p>{formatSlot(detail.confirmed_slot)}</p>}</div>
        <time dateTime={detail.created_at}>{formatTime(detail.created_at)}</time>
      </div>}
    </div>
  </section>
}
