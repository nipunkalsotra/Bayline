import { ArrowUpRight, CalendarDays, Quote, Tag, TriangleAlert } from 'lucide-react'
import {
  caseStatus, destinationLabels, formatDuration, formatSlot, formatTime, humanize, stages,
  type CaseDetail, type Destination, type Evidence, type Stage,
} from './workspace'
import styles from './Cockpit.module.css'

function evidenceFor(detail: CaseDetail, field: Evidence['field']) {
  return detail.evidence.filter(item => item.field === field && item.quote && detail.source.messages
    .filter(message => message.id === item.message_id).length === 1 && detail.source.messages
    .some(message => message.id === item.message_id && message.text.includes(item.quote)))
}

export function TicketDetails({ detail, jump, handoff, pending, error }: {
  detail: CaseDetail | undefined
  jump: (item: Evidence) => void
  handoff: (destination: Destination) => void
  pending: boolean
  error: string | undefined
}) {
  if (!detail) return <div className={styles.detailEmpty}>
    <h2>Ticket details</h2>
    <p>Booking, evidence and next actions appear here when a case is ready.</p>
  </div>
  const { ticket, timings } = detail
  const [status, tone] = caseStatus(detail)
  const slot = evidenceFor(detail, 'requested_slot')
  const escalation = evidenceFor(detail, 'escalation')
  const lead = evidenceFor(detail, 'sales_lead')
  return <>
    <header className={styles.detailHeader}>
      <h2>Ticket details</h2>
      <span className={`${styles.pill} ${styles[tone]}`}>{status}</span>
      {detail.receipt_id && <span className={styles.receiptId}>{detail.receipt_id}</span>}
    </header>
    <div className={styles.detailBody}>
      <section className={styles.card}>
        <div className={styles.cardHeading}><span className={styles.miniIcon}><CalendarDays size={17} /></span>
          <h3>{humanize(ticket.intent)}</h3></div>
        <dl className={styles.facts}>
          <div><dt>Requested</dt><dd>{ticket.requested_slot ? formatSlot(ticket.requested_slot)
            : ticket.booking.status === 'awaiting_customer' ? 'Exact slot needed' : 'No slot requested'}</dd></div>
          <div><dt>Confirmed</dt><dd>{detail.confirmed_slot ? formatSlot(detail.confirmed_slot)
            : ticket.booking.slot_id ?? (ticket.booking.status === 'not_needed' ? 'No booking needed' : 'No booking confirmed')}</dd></div>
          <div><dt>Receipt</dt><dd>{detail.receipt_id ? `Confirmed · ${detail.receipt_id}` : 'Unconfirmed · needs review'}</dd></div>
        </dl>
        {ticket.booking.status === 'awaiting_customer' && <p className={styles.cardNote}>Awaiting customer. A slot needs confirmation.</p>}
      </section>
      {slot.length > 0 && <EvidenceCard title="Why this slot?" icon={Quote} items={slot} jump={jump} />}
      {ticket.escalation.escalate && <EvidenceCard title="Escalation" icon={TriangleAlert}
        subtitle={humanize(ticket.escalation.reason)} items={escalation} jump={jump} />}
      {lead.length > 0 && <EvidenceCard title="Sales lead" icon={Tag} subtitle={humanize(ticket.sales_lead.interest)}
        items={lead} jump={jump} />}
      <div className={styles.actions}>
        <button type="button" className={styles.primaryButton}
          disabled={pending || lead.length === 0 || detail.sales_handoff} onClick={() => handoff('sales')}>
          {detail.sales_handoff ? 'Sales recorded' : 'Send to sales'}
        </button>
        <button type="button" className={styles.outlineButton}
          disabled={pending || detail.manager_handoff} onClick={() => handoff('manager')}>
          {detail.manager_handoff ? 'Manager review recorded' : 'Hand over'}
        </button>
      </div>
      {pending && <p className={styles.cardNote} role="status">Recording handoff…</p>}
      {error && <p className={styles.actionError} role="alert">{error}</p>}
      <section className={styles.metadata} aria-label="Processing telemetry">
        <div className={styles.meter}>
          <span>Processing <strong data-testid="processing-time">{formatDuration(timings.total_ms)}</strong></span>
          <span><strong>{ticket.usage.llm_calls}</strong> model {ticket.usage.llm_calls === 1 ? 'call' : 'calls'}</span>
        </div>
        {(timings.model_usage_available || ticket.usage.prompt_tokens + ticket.usage.completion_tokens > 0) &&
          <p>{!timings.model_usage_available && 'Reported · '}Prompt {ticket.usage.prompt_tokens} ·
            Completion {ticket.usage.completion_tokens} tokens</p>}
        {!timings.model_usage_available && <p>Provider token usage unavailable for one or more attempts.</p>}
        <details>
          <summary>Tool timings</summary>
          <dl className={styles.facts}>
            {timings.queue_ms !== null && <div><dt>Queue wait</dt><dd>{formatDuration(timings.queue_ms)}</dd></div>}
            {Object.entries(timings.stages_ms).map(([stage, ms]) =>
              <div key={stage}><dt>{stages[stage as Stage]}</dt><dd>{formatDuration(ms)}</dd></div>)}
          </dl>
          <ul>{timings.tool_attempts.map((call, index) => <li key={index}>
            {humanize(call.name.replace(/^\//, ''))} · attempt {call.attempt} · {call.outcome}
            {call.replay && ' · receipt replayed'} · {formatDuration(call.duration_ms)}
          </li>)}</ul>
        </details>
      </section>
      <section className={styles.card}>
        <h3>Customer &amp; vehicle</h3>
        <dl className={styles.facts}>
          <div><dt>Customer</dt><dd>{detail.customer_name || 'Unverified'}</dd></div>
          {detail.contact && <div><dt>Contact</dt><dd>{detail.contact}</dd></div>}
          {ticket.customer_id && <div><dt>Customer ID</dt><dd>{ticket.customer_id}</dd></div>}
          <div><dt>Vehicle</dt><dd>{ticket.vehicle.model || 'Unverified'}</dd></div>
          {ticket.vehicle.reg_number && <div><dt>Registration</dt><dd>{ticket.vehicle.reg_number}</dd></div>}
          <div><dt>Intent</dt><dd>{humanize(ticket.intent)}</dd></div>
          <div><dt>Issue</dt><dd>{humanize(ticket.issue_category)}</dd></div>
          <div><dt>Urgency</dt><dd>{humanize(ticket.urgency)}</dd></div>
          <div><dt>Mood</dt><dd>{humanize(ticket.mood)}</dd></div>
        </dl>
      </section>
      <section className={styles.card}>
        <h3>Activity</h3>
        <ul className={styles.history} aria-label="Action history">
          <li>{detail.receipt_id ? 'Service ticket saved' : 'Case saved for review'}
            <time dateTime={detail.created_at}>{formatTime(detail.created_at)}</time></li>
          {detail.handoffs.map(event => <li key={event.id}>{destinationLabels[event.destination]}
            <time dateTime={event.created_at}>{formatTime(event.created_at)}</time></li>)}
        </ul>
      </section>
    </div>
  </>
}

function EvidenceCard({ title, icon: Icon, subtitle, items, jump }: {
  title: string
  icon: typeof Quote
  subtitle?: string
  items: Evidence[]
  jump: (item: Evidence) => void
}) {
  return <section className={styles.card}>
    <div className={styles.cardHeading}><span className={styles.miniIcon}><Icon size={17} /></span><h3>{title}</h3></div>
    {subtitle && <p className={styles.evidenceSubtitle}>{subtitle}</p>}
    {items.map((item, index) => <button type="button" key={index} className={styles.evidenceButton}
      onClick={() => jump(item)}>
      <span><span className="sr-only">{title} </span>“{item.quote}”</span>
      <ArrowUpRight size={16} aria-hidden="true" />
      <small>{item.rationale}</small>
    </button>)}
    {items.length === 0 && <p className={styles.cardNote}>No exact source quote was verified.</p>}
  </section>
}
