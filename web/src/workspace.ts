export type Session = { token: string; expires_at: string }
export type Stage = 'queued' | 'extraction' | 'model' | 'customer_lookup' | 'slot_availability' | 'create_ticket'
  | 'finalizing' | 'completed'
export type Evidence = {
  field: 'requested_slot' | 'escalation' | 'sales_lead'
  message_id: string
  quote: string
  rationale: string
  start?: number
  end?: number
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
export type BookingReason = 'reserved' | 'open_ticket' | 'write_unconfirmed' | 'slot_unavailable'
  | 'availability_unverified' | 'identity_unverified' | 'time_missing' | 'consent_missing' | 'date_passed'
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
  booking_reason?: BookingReason | null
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
  constructor(public status: number, detail: string, public retryAfter: number | null = null,
    public starting = false) {
    super(detail)
  }
}

export async function api<T>(path: string, token?: string | null, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const timeout = AbortSignal.timeout(20_000)
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout
  let response: Response
  try {
    response = await fetch(path, { ...options, signal, headers, cache: 'no-store' })
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new ApiError(0, 'Connection interrupted. Retry when the service is available.')
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = typeof body?.detail === 'string' ? body.detail : 'The service is unavailable. Try again shortly.'
    const header = response.headers.get('Retry-After')
    const seconds = header && /^\d+$/.test(header) ? Number(header) : (Date.parse(header ?? '') - Date.now()) / 1000
    const retryAfter = Number.isFinite(seconds) ? Math.max(0, seconds) : null
    throw new ApiError(response.status, detail, retryAfter, body?.status === 'starting' && body.workspace === true)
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
  customer_lookup: 'Checking customer details',
  slot_availability: 'Checking appointment availability',
  create_ticket: 'Saving service ticket',
  finalizing: 'Preparing evidence and details',
  completed: 'Processing complete',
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
  return item.customer_name || 'Customer unverified'
}

const timeZone = 'Asia/Kolkata'
const fullTime = new Intl.DateTimeFormat('en-IN', {
  dateStyle: 'medium', timeStyle: 'short', timeZone,
})
const clock = new Intl.DateTimeFormat('en-IN', { hour: 'numeric', minute: '2-digit', timeZone })
const day = new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeZone })
const monthDay = new Intl.DateTimeFormat('en-IN', { month: 'short', day: 'numeric', timeZone })
const dateFormatter = new Intl.DateTimeFormat('en-IN', {
  weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
})

export function formatTime(value: string, variant: 'full' | 'compact' | 'clock' | 'day' = 'full') {
  const date = new Date(value)
  if (!Number.isFinite(date.getTime())) return 'Time unavailable'
  const today = new Date()
  if (variant === 'day') return day.format(date)
  if (variant === 'clock') return clock.format(date)
  if (variant === 'compact') {
    if (day.format(date) === day.format(today)) return clock.format(date)
    if (day.format(date).slice(-4) === day.format(today).slice(-4)) return monthDay.format(date)
    return day.format(date)
  }
  return fullTime.format(date)
}

export function formatSlot(slot: Slot) {
  return `${dateFormatter.format(new Date(`${slot.date}T00:00:00Z`))} · ${humanize(slot.window)}`
}

export function friendlyError(error: unknown, fallback: string) {
  if (!(error instanceof ApiError)) return fallback
  switch (error.status) {
    case 0: return 'Connection interrupted. Try again when the service is available.'
    case 401: return 'Your workspace session expired.'
    case 413: return 'This file is larger than 128 KiB. Choose a smaller JSON file.'
    case 429: return 'The service is busy. Wait a moment and try again.'
    case 503: return 'The service is temporarily unavailable. Try again shortly.'
    default: return fallback
  }
}

export function formatDuration(ms: number) {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(2)} s`
}
