import { useEffect, useId, useRef, type KeyboardEvent, type ReactNode, type RefObject } from 'react'
import {
  ArrowUpRight, CalendarDays, CarFront, ChevronDown, ClipboardList, Clock3, History,
  ListChecks, Quote, ShieldAlert, Tag, UserRound, type LucideIcon,
} from 'lucide-react'
import {
  caseName, destinationLabels, formatDuration, formatSlot, formatTime, stages, friendlyError,
  type CaseDetail, type Destination, type Stage,
} from './workspace'
import { type ResolvedEvidence } from './cockpit/evidence'
import { bookingOutcome, confirmedBooking, escalationCopy, label, needsAttention, nextActions } from './cockpit/presentation'
import styles from './Cockpit.module.css'

export type DetailTab = 'Details' | 'Activity'
const tabs: DetailTab[] = ['Details', 'Activity']
export type CaseEvidence = {
  requested_slot: ResolvedEvidence[]
  escalation: ResolvedEvidence[]
  sales_lead: ResolvedEvidence[]
  missing: Set<ResolvedEvidence['field']>
}

export function TicketDetails({ detail, evidence, jump, handoff, pending, error, tab, setTab, tabButton }: {
  detail: CaseDetail | undefined
  evidence: CaseEvidence
  jump: (item: ResolvedEvidence) => void
  handoff: (destination: Destination) => void
  pending: Destination | undefined
  error: Error | null
  tab: DetailTab
  setTab: (tab: DetailTab) => void
  tabButton?: RefObject<HTMLButtonElement | null>
}) {
  const id = useId()

  function navigate(event: KeyboardEvent<HTMLButtonElement>) {
    const target = event.key === 'Home' ? 'Details' : event.key === 'End' ? 'Activity' :
      ['ArrowLeft', 'ArrowRight'].includes(event.key) ? (tab === 'Details' ? 'Activity' : 'Details') : null
    if (!target) return
    event.preventDefault()
    setTab(target)
    document.getElementById(`${id}-${target}`)?.focus()
  }

  const review = detail && needsAttention(detail)
  return <div className={styles.detailsPanel}>
    <div className={styles.detailTabs} role="tablist" aria-label="Case information">
      {tabs.map(name => <button type="button" role="tab" key={name} id={`${id}-${name}`}
        aria-selected={tab === name} aria-controls={`${id}-panel-${name}`} tabIndex={tab === name ? 0 : -1}
        ref={name === 'Details' ? tabButton : undefined}
        onClick={() => setTab(name)} onKeyDown={navigate}>{name}</button>)}
    </div>
    <div className={styles.detailBody} key={detail?.id ?? 'empty'}>
      <div id={`${id}-panel-Details`} role="tabpanel" aria-labelledby={`${id}-Details`} hidden={tab !== 'Details'} tabIndex={0}>
        {detail ? <>
          {error && <p className={styles.actionError} role="alert">
            {friendlyError(error, 'The handoff could not be recorded. Check the case and try again.')}
          </p>}
          {review && <Review detail={detail} evidence={evidence} jump={jump} handoff={handoff} pending={pending} />}
          <Section title="Customer" icon={UserRound} expanded>
            <dl className={styles.facts}>
              <Fact name="Name">{caseName(detail)}</Fact>
              {detail.contact && <Fact name="Contact">{detail.contact}</Fact>}
              {detail.ticket.customer_id && <Fact name="Customer ID">{detail.ticket.customer_id}</Fact>}
              <Fact name="Identity">{detail.ticket.customer_id ? 'Matched to dealership records' : 'Customer unverified'}</Fact>
            </dl>
          </Section>
          <Section title="Vehicle" icon={CarFront} expanded>
            <dl className={styles.facts}>
              <Fact name="Model">{detail.vehicle.model || 'Vehicle unverified'}</Fact>
              {detail.vehicle.reg_number && <Fact name="Registration">{detail.vehicle.reg_number}</Fact>}
            </dl>
          </Section>
          <Section title="Service request" icon={ClipboardList} expanded>
            <dl className={styles.facts}>
              <Fact name="Request">{label(detail.ticket.intent)}</Fact>
              {detail.ticket.issue_category !== 'none' && <Fact name="Category">{label(detail.ticket.issue_category)}</Fact>}
              <Fact name="Urgency">{label(detail.ticket.urgency)}</Fact>
              <Fact name="Tone (estimated)">{label(detail.ticket.mood)}</Fact>
              {detail.ticket.needs_human && <Fact name="Review">Advisor review needed</Fact>}
            </dl>
          </Section>
          <Booking detail={detail} />
          <Section title="Supporting evidence" icon={Quote} expanded>
            <EvidenceQuotes items={evidence.requested_slot} jump={jump}
              unavailable={evidence.missing.has('requested_slot') || (!evidence.requested_slot.length && !!detail.ticket.requested_slot)} />
          </Section>
          {!review && <Review detail={detail} evidence={evidence} jump={jump} handoff={handoff} pending={pending} />}
          {!!evidence.sales_lead.length && <Section title="Sales opportunity" icon={Tag} expanded tone="gold">
            <p className={styles.emphasis}>{label(detail.ticket.sales_lead.interest)}</p>
            <EvidenceQuotes items={evidence.sales_lead} jump={jump} unavailable={evidence.missing.has('sales_lead')} />
            <Handoff destination="sales" recorded={detail.sales_handoff} handoff={handoff} pending={pending} />
          </Section>}
          {!evidence.sales_lead.length && (detail.ticket.sales_lead.is_lead || detail.verified_lead) &&
            <Section title="Sales evidence" icon={Quote}><p>Exact source quotation unavailable.</p></Section>}
          <Section title="Next actions" icon={ListChecks} expanded>
            <ul className={styles.steps}>{nextActions(detail, !!evidence.sales_lead.length)
              .map(step => <li key={step}>{step}</li>)}</ul>
          </Section>
          <ProcessingDetails detail={detail} />
        </> : <div className={styles.detailEmpty}>
          <ClipboardList size={24} strokeWidth={1.6} aria-hidden="true" />
          <p>Ticket details and next actions will appear after a conversation is processed.</p>
        </div>}
      </div>
      <div id={`${id}-panel-Activity`} role="tabpanel" aria-labelledby={`${id}-Activity`} hidden={tab !== 'Activity'} tabIndex={0}>
        <Activity detail={detail} />
      </div>
    </div>
  </div>
}

function Section({ title, icon: Icon, expanded, tone, children }: {
  title: string
  icon: LucideIcon
  expanded?: boolean
  tone?: 'red' | 'gold'
  children: ReactNode
}) {
  return <details className={styles.section} open={expanded ? true : undefined} data-tone={tone}>
    <summary><Icon size={17} aria-hidden="true" /><span>{title}</span><ChevronDown size={15} aria-hidden="true" /></summary>
    <div className={styles.sectionContent}>{children}</div>
  </details>
}

function Fact({ name, children }: { name: string; children: ReactNode }) {
  return <div><dt>{name}</dt><dd>{children}</dd></div>
}

function Booking({ detail }: { detail: CaseDetail }) {
  const slot = confirmedBooking(detail)
  const [outcome, tone] = !slot && detail.booking_status === 'booked'
    ? ['Outcome unconfirmed — review required', 'amber'] : bookingOutcome(detail)
  return <Section title="Booking status" icon={CalendarDays} expanded>
    <p><span className={styles.pill} data-tone={tone}>{outcome}</span></p>
    <dl className={styles.facts}>
      {slot && <Fact name="Confirmed">{formatSlot(slot)}</Fact>}
      {detail.ticket.requested_slot && <Fact name="Requested">{formatSlot(detail.ticket.requested_slot)}</Fact>}
      {slot && <Fact name="Slot reference">{detail.ticket.booking.slot_id}</Fact>}
      <Fact name="Service ticket">{detail.receipt_state === 'confirmed' && detail.receipt_id ?
        `Saved · ${detail.receipt_id}` : 'Receipt unavailable'}</Fact>
    </dl>
    {detail.booking_status === 'awaiting_customer' && <p>A suitable time or customer confirmation is still needed.</p>}
    {(detail.intent === 'reschedule' || detail.intent === 'cancel') && <p>Check the original appointment in your dealership system before following up on this request.</p>}
  </Section>
}

function Review({ detail, evidence, jump, handoff, pending }: {
  detail: CaseDetail
  evidence: CaseEvidence
  jump: (span: ResolvedEvidence) => void
  handoff: (destination: Destination) => void
  pending?: Destination
}) {
  return <Section title="Attention and review" icon={ShieldAlert} expanded={needsAttention(detail)}
    tone={detail.escalated ? 'red' : undefined}>
    {detail.escalated && <>
      <p className={styles.emphasis}>{escalationCopy[detail.ticket.escalation.reason] || 'Review the customer’s concern.'}</p>
      <EvidenceQuotes items={evidence.escalation} jump={jump}
        unavailable={evidence.missing.has('escalation') || !evidence.escalation.length} />
    </>}
    {detail.ticket.needs_human && !detail.escalated && <p>Review the conversation and confirm unclear details before following up.</p>}
    {detail.receipt_state === 'unconfirmed' && <p>Check the service ticket outcome before taking further action.</p>}
    <Handoff destination="manager" recorded={detail.manager_handoff} handoff={handoff} pending={pending} />
  </Section>
}

function EvidenceQuotes({ items, jump, unavailable }: {
  items: ResolvedEvidence[]
  jump: (span: ResolvedEvidence) => void
  unavailable: boolean
}) {
  return <>
    {items.map(span => <div key={`${span.field}-${span.position}-${span.start}-${span.end}`} className={styles.evidenceQuote}>
      <blockquote dir="auto">“{span.quote}”</blockquote>
      <button type="button" className={styles.evidenceButton} onClick={() => jump(span)}
        aria-label={`Show original message: ${span.quote}`}>
        Show original message <ArrowUpRight size={15} aria-hidden="true" />
      </button>
    </div>)}
    {(!items.length || unavailable) && <p className={styles.cardNote}>
      {unavailable ? 'Exact source quotation unavailable.' : 'No appointment quotation was recorded.'}
    </p>}
  </>
}

function Handoff({ destination, recorded, handoff, pending }: {
  destination: Destination
  recorded: boolean
  pending?: Destination
  handoff: (destination: Destination) => void
}) {
  const manager = destination === 'manager'
  const confirmation = useRef<HTMLParagraphElement>(null)
  const actionInvoked = useRef(false)
  useEffect(() => {
    if (recorded && actionInvoked.current) confirmation.current?.focus({ preventScroll: true })
  }, [recorded])
  if (recorded) return <p className={styles.recorded} ref={confirmation} tabIndex={-1}><History size={16} aria-hidden="true" />
    {manager ? 'Manager review recorded' : destinationLabels.sales}
  </p>
  return <div className={styles.handoff}>
    <p>This records the case for {manager ? 'manager' : 'sales'} follow-up.</p>
    <button type="button" className={styles.importButton} disabled={!!pending} onClick={() => {
      actionInvoked.current = true
      handoff(destination)
    }}>
      {pending === destination ? 'Recording handoff…' : `Record ${destination} handoff`}
    </button>
  </div>
}

function Activity({ detail }: { detail: CaseDetail | undefined }) {
  if (!detail) return <div className={styles.detailEmpty}><History size={24} aria-hidden="true" />
    <p>Recorded case activity will appear here.</p></div>
  const slot = confirmedBooking(detail)
  return <ol className={styles.history} aria-label="Recorded case activity">
    <li>
      <strong>Conversation processed</strong>
      <time dateTime={detail.created_at}>{formatTime(detail.created_at)} IST</time>
      <p>{detail.receipt_state === 'confirmed' && detail.receipt_id ?
        `Service ticket saved · ${detail.receipt_id}` : 'Case saved for review'}</p>
      {slot && <p>Appointment confirmed · {formatSlot(slot)}</p>}
    </li>
    {detail.handoffs.map(event => <li key={event.id}>
      <strong>{destinationLabels[event.destination]}</strong>
      <time dateTime={event.created_at}>{formatTime(event.created_at)} IST</time>
    </li>)}
  </ol>
}

const toolLabels: Record<string, string> = {
  customer_lookup: 'Check customer details', slot_availability: 'Check appointments', create_ticket: 'Create ticket',
}

function ProcessingDetails({ detail }: { detail: CaseDetail }) {
  const { timings, ticket: { usage } } = detail
  const calls = usage.llm_calls
  const total = usage.prompt_tokens + usage.completion_tokens
  return <Section title="Processing details" icon={Clock3}>
    <dl className={styles.facts}>
      <div><dt>Processing time</dt><dd data-testid="processing-time">{formatDuration(timings.total_ms)}</dd></div>
      {timings.queue_ms != null && <Fact name="Queue wait">{formatDuration(timings.queue_ms)}</Fact>}
      <Fact name="Model usage">{calls} model {calls === 1 ? 'call' : 'calls'}</Fact>
    </dl>
    {calls === 0 && <p>This case was processed without a model call.</p>}
    {(timings.model_usage_available || total > 0) &&
      <p>Prompt {usage.prompt_tokens} · Completion {usage.completion_tokens} · Total {total} tokens</p>}
    {!timings.model_usage_available && <p>Usage unavailable for one or more model attempts.</p>}
    <details className={styles.toolTimings}>
      <summary>Stage and tool timings</summary>
      <dl className={styles.facts}>
        {Object.entries(timings.stages_ms).map(([stage, ms]) =>
          <Fact key={stage} name={stages[stage as Stage] ?? label(stage)}>{formatDuration(ms)}</Fact>)}
      </dl>
      <ul className={styles.steps}>{timings.tool_attempts.map((call, index) => {
        const name = call.name.replace(/^\//, '')
        return <li key={index}>
          {toolLabels[name] ?? label(name)} · attempt {call.attempt} · {call.outcome}
          {call.replay && ' · receipt replayed'} · {formatDuration(call.duration_ms)}
        </li>
      })}</ul>
    </details>
  </Section>
}
