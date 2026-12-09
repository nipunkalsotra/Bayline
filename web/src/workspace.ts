export type Session = { token: string; expires_at: string }
export type Stage = 'queued' | 'extraction' | 'model' | 'customer_lookup' | 'slot_availability' | 'create_ticket'
  | 'finalizing' | 'completed'
export type Evidence = {
  field: 'requested_slot' | 'escalation' | 'sales_lead'
  message_id: string
  quote: string
  rationale: string
}
export type Turn = {
  id: string
  channel: 'whatsapp' | 'sms'
  sender: 'customer' | 'dealer'
  phone: string
  ts: string
  type: 'text' | 'voice_note_transcript' | 'forwarded'
  text: string
}
type Vehicle = { model: string | null; reg_number: string | null }
type BookingStatus = 'booked' | 'awaiting_customer' | 'not_needed'
export type Destination = 'manager' | 'sales'
export type CaseSummary = {
  id: string
  created_at: string
  thread_id: string
  customer_name: string | null
  contact: string | null
  vehicle: Vehicle
  intent: string
  urgency: 'high' | 'medium' | 'low'
  escalated: boolean
  verified_lead: boolean
  needs_review: boolean
  booking_status: BookingStatus
  receipt_state: 'confirmed' | 'unconfirmed'
  receipt_id: string | null
  manager_handoff: boolean
  sales_handoff: boolean
}
export type Slot = { date: string; window: string }
export type CaseDetail = CaseSummary & {
  source: { dealership: string; thread_id: string; now: string; messages: Turn[] }
  confirmed_slot: Slot | null
  ticket: {
    thread_id: string
    customer_id: string | null
    vehicle: Vehicle
    intent: string
    issue_category: string
    urgency: string
    mood: string
    requested_slot: Slot | null
    booking: { status: BookingStatus; slot_id: string | null; ticket_id: string | null }
    escalation: { escalate: boolean; reason: string }
    sales_lead: { is_lead: boolean; interest: string; evidence: string[] }
    needs_human: boolean
    injection_detected: boolean
    usage: { llm_calls: number; prompt_tokens: number; completion_tokens: number }
  }
  evidence: Evidence[]
  timings: {
    total_ms: number
    queue_ms: number | null
    stages_ms: Partial<Record<Stage, number>>
    model_usage_available: boolean
    tool_attempts: { name: string; attempt: number; outcome: string; replay: boolean; duration_ms: number }[]
  }
  handoffs: { id: string; destination: Destination; created_at: string }[]
}
export type Run = {
  id: string
  state: 'queued' | 'processing' | 'completed' | 'failed'
  stage: Stage
  elapsed_ms: number
  queue_ms: number | null
  ticket_id: string | null
  error: string | null
  result?: CaseDetail
}

export class ApiError extends Error {
  constructor(public status: number, detail: string, public retryAfter: number | null = null) {
    super(detail)
  }
}

export async function api<T>(path: string, token?: string | null, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  let response: Response
  try {
    response = await fetch(path, { ...options, headers, cache: 'no-store' })
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new ApiError(0, 'Connection interrupted. Retry when the service is available.')
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = typeof body?.detail === 'string' ? body.detail : 'The service is unavailable. Try again shortly.'
    const retryAfter = Number(response.headers.get('Retry-After')) || null
    throw new ApiError(response.status, detail, retryAfter)
  }
  try {
    return await response.json() as T
  } catch {
    throw new ApiError(0, 'The server response was interrupted. Retry the request.')
  }
}

export const stages: Record<Stage, string> = {
  queued: 'Waiting to start',
  extraction: 'Reading the conversation',
  model: 'Resolving an unclear request',
  customer_lookup: 'Looking up the customer',
  slot_availability: 'Checking slot availability',
  create_ticket: 'Saving the service ticket',
  finalizing: 'Saving evidence and timing',
  completed: 'Complete',
}

export const destinationLabels: Record<Destination, string> = {
  manager: 'Manager handoff recorded',
  sales: 'Sales handoff recorded',
}

export function humanize(value: string) {
  if (value === 'ac') return 'AC'
  return value.charAt(0).toUpperCase() + value.slice(1).replaceAll('_', ' ')
}

export function caseName(item: CaseSummary) {
  return item.customer_name || item.contact || 'Unknown customer'
}

export function caseStatus(item: CaseSummary): [string, 'red' | 'mint' | 'amber' | 'neutral'] {
  if (item.manager_handoff) return ['Manager review', 'red']
  if (item.escalated) return ['Escalated', 'red']
  if (item.receipt_state === 'unconfirmed') return ['Unconfirmed', 'amber']
  if (item.booking_status === 'awaiting_customer') return ['Awaiting customer', 'amber']
  if (item.needs_review) return ['Needs review', 'amber']
  if (item.booking_status === 'booked') return ['Booked', 'mint']
  return ['Open', 'neutral']
}

const timeFormatter = new Intl.DateTimeFormat('en-IN', {
  month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata',
})
const dateFormatter = new Intl.DateTimeFormat('en-IN', {
  weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC',
})

export function formatTime(value: string) {
  return timeFormatter.format(new Date(value))
}

export function formatSlot(slot: Slot) {
  return `${dateFormatter.format(new Date(`${slot.date}T00:00:00Z`))} · ${humanize(slot.window)}`
}

export function formatDuration(ms: number) {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(2)} s`
}
