import { humanize, type CaseDetail, type CaseSummary } from '../workspace'

export const views = ['All conversations', 'Needs attention', 'Awaiting customer', 'Booked', 'Sales opportunities'] as const
export type View = typeof views[number]
export type Tone = 'red' | 'green' | 'amber' | 'neutral' | 'gold'

const labels: Record<string, string> = {
  service_booking: 'Service booking', pickup_drop: 'Pickup or drop-off request',
  insurance_renewal: 'Insurance renewal', payment_query: 'Payment enquiry',
  status_query: 'Service status enquiry', periodic_service: 'Routine service',
  noise_vibration: 'Noise or vibration', reschedule: 'Reschedule request',
  cancel: 'Cancellation request', other: 'General enquiry', none: 'None',
  new_car: 'New vehicle enquiry', exchange: 'Vehicle exchange', accessories: 'Accessories',
  extended_warranty: 'Extended warranty', body_paint: 'Body or paint',
}

export const label = (value: string) => labels[value] ?? humanize(value)

export const escalationCopy: Record<string, string> = {
  safety_risk: 'Customer reports a safety concern.',
  legal_threat: 'Customer raised a legal concern.',
  angry: 'Customer raised a complaint requiring manager attention.',
}

export function isBooked(item: CaseSummary) {
  return item.booking_status === 'booked' && item.receipt_state === 'confirmed' && !!item.receipt_id
}

export function confirmedBooking(detail: CaseDetail) {
  const booking = detail.ticket.booking
  return isBooked(detail) && booking.status === 'booked' && booking.ticket_id === detail.receipt_id &&
    !!booking.slot_id ? detail.confirmed_slot : null
}

export function bookingOutcome(item: CaseSummary): [string, Tone] {
  if (item.receipt_state !== 'confirmed' || !item.receipt_id) {
    return ['Outcome unconfirmed — review required', 'amber']
  }
  if (item.booking_status === 'booked') return ['Service booked', 'green']
  if (item.booking_status === 'awaiting_customer') return ['Appointment not confirmed', 'amber']
  return ['No booking needed', 'neutral']
}

export const receiptUnknown = (item: CaseSummary) =>
  item.receipt_state !== 'confirmed' || !item.receipt_id || item.booking_reason === 'write_unconfirmed'

// Why nothing was reserved, as the advisor's one next step. An unknown write outcome comes first:
// the appointment may already exist, so contacting the customer or booking again could duplicate it.
const waitingCopy: Record<string, string> = {
  slot_unavailable: 'The requested time is full or not offered. Nothing was reserved; offer the customer another time.',
  availability_unverified: 'Availability could not be checked, so nothing was reserved. Check the requested time before confirming with the customer.',
  identity_unverified: 'The customer could not be matched to a single record, so nothing was reserved. Confirm who the customer is before booking the requested time.',
  time_missing: 'The customer has not given a complete date and time window yet.',
  consent_missing: 'The customer has not confirmed this time. Ask them to confirm before booking.',
  date_passed: 'The requested date has already passed. Agree a new time with the customer.',
}

export function bookingGuidance(item: CaseSummary): string | null {
  if (receiptUnknown(item)) {
    return 'The ticket may already be saved. Reconcile it in your dealership system before contacting the customer or booking again.'
  }
  if (item.booking_status !== 'awaiting_customer') return null
  return waitingCopy[item.booking_reason ?? ''] ?? 'A suitable time or customer confirmation is still needed.'
}

export function needsAttention(item: CaseSummary) {
  return item.escalated || item.needs_review || item.manager_handoff ||
    item.receipt_state !== 'confirmed' || !item.receipt_id
}

export function caseStatus(item: CaseSummary): [string, Tone] {
  if (item.escalated) return [item.manager_handoff ? 'Manager review recorded' : 'Manager review required', 'red']
  if (item.receipt_state !== 'confirmed' || !item.receipt_id) return ['Outcome unconfirmed', 'amber']
  if (item.manager_handoff) return ['Manager review recorded', 'amber']
  if (item.needs_review) return ['Needs attention', 'amber']
  if (item.booking_status === 'awaiting_customer') return ['Awaiting customer', 'amber']
  return bookingOutcome(item)
}

export function matchesView(item: CaseSummary, view: View) {
  switch (view) {
    case 'Needs attention': return needsAttention(item)
    case 'Awaiting customer': return item.booking_status === 'awaiting_customer'
    case 'Booked': return isBooked(item)
    case 'Sales opportunities': return item.verified_lead
    case 'All conversations': return true
  }
}

const normalize = (value: string) => value.trim().toLowerCase().replace(/\s+/g, ' ')
export function filterCases(tickets: CaseSummary[], view: View, search: string) {
  const terms = normalize(search).split(' ').filter(Boolean)
  return tickets.filter(item => {
    if (!matchesView(item, view)) return false
    const searchable = normalize([
      item.customer_name, item.contact, item.vehicle.model, item.vehicle.reg_number,
      item.receipt_id, item.id, item.thread_id, label(item.intent), item.intent,
    ].filter(Boolean).join(' '))
    return terms.every(term => searchable.includes(term))
  }).sort((a, b) => priority(a) - priority(b) ||
    Date.parse(b.created_at) - Date.parse(a.created_at) || a.id.localeCompare(b.id))
}

function priority(item: CaseSummary) {
  if (item.escalated && !item.manager_handoff) return 0
  if (item.receipt_state !== 'confirmed' || !item.receipt_id) return 1
  if (item.needs_review && !item.manager_handoff) return 2
  if (item.escalated) return 3
  return 4
}

export function initials(name: string | null) {
  return name?.trim().split(/\s+/u).slice(0, 2).map(word => Array.from(word)[0]).join('').toUpperCase()
}

export function nextActions(detail: CaseDetail, hasSalesEvidence: boolean) {
  const steps: string[] = []
  if (detail.escalated) steps.push(detail.manager_handoff
    ? 'Follow up on the recorded manager review.'
    : 'Review the original message and record a manager handoff.')
  if (receiptUnknown(detail) ||
    (detail.booking_status === 'booked' && !confirmedBooking(detail))) {
    steps.push('Check the service ticket outcome before taking further action.')
  }
  if (!detail.escalated && detail.needs_review && !receiptUnknown(detail)) steps.push(detail.manager_handoff
    ? 'Follow up on the recorded manager review.'
    : 'Review unclear details and record a manager handoff if needed.')
  if (detail.booking_status === 'awaiting_customer' && !receiptUnknown(detail)) {
    steps.push(bookingGuidance(detail) ?? 'Confirm a suitable time with the customer through your dealership’s usual channel.')
  }
  if (hasSalesEvidence && !detail.sales_handoff) steps.push('Review the customer’s interest and record a sales handoff.')
  if (confirmedBooking(detail)) steps.push('Review the confirmed appointment and service ticket receipt.')
  if (hasSalesEvidence && detail.sales_handoff) steps.push('Follow up with the sales team using the recorded handoff.')
  if (steps.length === 0) steps.push('Review the request and follow up through your dealership’s usual channel.')
  return steps
}
