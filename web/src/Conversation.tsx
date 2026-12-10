import { useEffect, useMemo, useRef, type ReactNode, type RefObject } from 'react'
import { ArrowLeft, ArrowRight, CarFront, MessagesSquare, PanelRight, Store, Upload, UserRound, X } from 'lucide-react'
import { caseName, formatSlot, formatTime, type CaseDetail } from './workspace'
import { caseStatus, confirmedBooking, escalationCopy, initials, label, nextActions } from './cockpit/presentation'
import { evidenceLabels, type ResolvedEvidence } from './cockpit/evidence'
import styles from './Cockpit.module.css'

export function Conversation({ detail, loading, error, retry, highlight, clearHighlight, back, details,
  detailsButton, importChat, filtered, opening, hasSalesEvidence, notices }: {
  detail: CaseDetail | undefined
  loading: boolean
  error: string | undefined
  retry: () => void
  highlight: ResolvedEvidence | null
  clearHighlight: () => void
  back: () => void
  details: () => void
  detailsButton: RefObject<HTMLButtonElement | null>
  importChat?: () => void
  filtered: boolean
  opening: boolean
  hasSalesEvidence: boolean
  notices: ReactNode
}) {
  const marked = useRef<HTMLElement>(null)
  const body = useRef<HTMLDivElement>(null)
  const messages = useMemo(() => detail?.source.messages.map((message, position) => ({
    message, position, day: formatTime(message.ts, 'day'),
  })).sort((a, b) => Date.parse(a.message.ts) - Date.parse(b.message.ts)) ?? [], [detail?.source.messages])

  useEffect(() => {
    if (body.current) body.current.scrollTop = 0
  }, [detail?.id])

  useEffect(() => {
    const quote = marked.current
    if (!highlight || !quote) return
    quote.closest<HTMLElement>('article')?.focus({ preventScroll: true })
    quote.scrollIntoView({ block: 'center', behavior: 'instant' })
  }, [highlight])

  if (!detail) return <main className={styles.conversation} aria-label="Conversation">
    {notices}
    <div className={styles.placeholder}>
      <button type="button" onClick={back} className={`${styles.iconButton} ${styles.backButton}`}>
        <ArrowLeft size={18} aria-hidden="true" /> Back to inbox
      </button>
      <span className={styles.placeholderIcon}><MessagesSquare size={29} strokeWidth={1.5} aria-hidden="true" /></span>
      {loading ? <h2 role="status">Loading conversation…</h2> : error ? <>
        <h2>Conversation unavailable</h2><p role="alert">{error}</p>
        <button className={styles.outlineButton} type="button" onClick={retry}>Retry conversation</button>
      </> : opening ? <>
        <h2>Opening the advisor workspace</h2><p>Connection status and retry options are in the inbox.</p>
      </> : filtered ? <>
        <h2>No conversation selected</h2><p>Choose a conversation or clear your inbox filters.</p>
      </> : <>
        <h2>Import your first customer conversation.</h2>
        <p>Bayline will understand the request, check available dealership information and prepare the service ticket.</p>
        {importChat && <button className={styles.primaryButton} type="button" onClick={importChat}>
          <Upload size={17} aria-hidden="true" /> Import your first chat
        </button>}
      </>}
    </div>
  </main>

  const [status, tone] = detail.booking_status === 'booked' && !confirmedBooking(detail) &&
    !detail.escalated ? ['Outcome unconfirmed', 'amber'] : caseStatus(detail)
  const slot = confirmedBooking(detail)
  const actions = nextActions(detail, hasSalesEvidence)
  return <main className={styles.conversation} aria-labelledby="conversation-heading">
    <header className={styles.conversationHeader}>
      <div className={styles.conversationIdentity}>
        <button type="button" onClick={back} className={`${styles.iconButton} ${styles.backButton}`} aria-label="Back to inbox">
          <ArrowLeft size={20} aria-hidden="true" />
        </button>
        <span className={`${styles.avatar} ${styles.customerAvatar}`} aria-hidden="true">
          {initials(detail.customer_name) || <UserRound size={19} />}
        </span>
        <div className={styles.conversationTitle}>
          <h2 id="conversation-heading" tabIndex={-1}>{caseName(detail)}</h2>
          <p><CarFront size={15} aria-hidden="true" /> {[
            detail.vehicle.model || 'Vehicle unverified', detail.vehicle.reg_number,
          ].filter(Boolean).join(' · ')}</p>
        </div>
        <button type="button" ref={detailsButton} className={styles.outlineButton} onClick={details}>
          <PanelRight size={16} aria-hidden="true" /> <span>Case details</span>
        </button>
      </div>
      <div className={styles.caseMeta}>
        <span>{label(detail.intent)}</span><span className={styles.pill} data-tone={tone}>{status}</span>
        {hasSalesEvidence && <span className={styles.pill} data-tone="gold">Sales opportunity</span>}
      </div>
    </header>
    {notices}
    {highlight && <div className={styles.highlightBar}>
      <span>{evidenceLabels[highlight.field]}</span>
      <button type="button" className={styles.textButton} onClick={() => {
        marked.current?.closest<HTMLElement>('article')?.focus({ preventScroll: true })
        clearHighlight()
      }}><X size={15} aria-hidden="true" /> Clear highlight</button>
    </div>}
    <div className={styles.conversationBody} ref={body} role="region" aria-label="Original conversation" tabIndex={0}>
      <ol className={styles.messages} aria-label="Conversation messages">
        {messages.map(({ message, position, day }, index) => {
          const span = highlight?.position === position ? highlight : undefined
          const fromCustomer = message.sender === 'customer'
          const sender = fromCustomer ? 'Customer' : 'Dealer'
          const channel = message.channel === 'whatsapp' ? 'WhatsApp' : 'SMS'
          return <li key={position}>
            {(index === 0 || messages[index - 1].day !== day) && <div className={styles.dateDivider}><span>{day}</span></div>}
            <div className={styles.messageRow} data-sender={message.sender}>
              <span className={`${styles.avatar} ${fromCustomer ? styles.customerAvatar : styles.dealerAvatar}`} aria-hidden="true">
                {fromCustomer ? initials(detail.customer_name) || <UserRound size={17} /> : <Store size={17} />}
              </span>
              <article tabIndex={-1} aria-label={`${sender} message via ${channel}, ${formatTime(message.ts)}`}
                className={`${styles.message} ${fromCustomer ? styles.customer : styles.dealer}`}>
                <div className={styles.messageMeta}>
                  <span><strong>{sender}</strong><span> · {channel}</span></span>
                  <time dateTime={message.ts} title={formatTime(message.ts)}>{formatTime(message.ts, 'clock')}</time>
                </div>
                {message.type !== 'text' && <small className={styles.messageType}>
                  {message.type === 'forwarded' ? 'Forwarded message' : 'Voice transcript'}
                </small>}
                <p className={styles.messageText} dir="auto" lang={scriptLanguage(message.text)}>{span ? <>{message.text.slice(0, span.start)}
                  <mark ref={marked}>{message.text.slice(span.start, span.end)}</mark>
                  {message.text.slice(span.end)}</> : message.text}</p>
              </article>
            </div>
          </li>
        })}
      </ol>
    </div>
    <footer className={styles.caseSummary} aria-label="Case summary">
      <div>
        <h3>{detail.escalated ? escalationCopy[detail.ticket.escalation.reason] || 'Manager attention needed' :
          slot ? formatSlot(slot) : 'Next action'}</h3>
        <p>{actions[0]}</p>
        {detail.sales_handoff && <p className={styles.summaryRecorded}>Sales handoff recorded</p>}
      </div>
      <button type="button" className={styles.summaryButton} onClick={details}>Review details <ArrowRight size={15} aria-hidden="true" /></button>
    </footer>
  </main>
}

// Language metadata only where the script identifies it reliably: mostly Devanagari letters is
// Hindi. Latin-script text may be English or Hinglish, so it keeps the page language.
function scriptLanguage(text: string) {
  const devanagari = text.match(/\p{Script=Devanagari}/gu)?.length ?? 0
  const latin = text.match(/\p{Script=Latin}/gu)?.length ?? 0
  return devanagari > latin ? 'hi' : undefined
}
