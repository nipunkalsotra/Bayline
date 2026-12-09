import type { Evidence, Turn } from '../workspace'

export type ResolvedEvidence = {
  field: Evidence['field']
  position: number
  start: number
  end: number
  quote: string
}

export const evidenceLabels: Record<Evidence['field'], string> = {
  requested_slot: 'Appointment request', escalation: 'Manager review evidence', sales_lead: 'Sales evidence',
}

export function resolveEvidence(item: Evidence, messages: readonly Turn[]): ResolvedEvidence | null {
  const position = messages.findIndex(message => message.id === item.message_id)
  if (position < 0 || messages.findIndex((message, index) => index > position && message.id === item.message_id) >= 0 ||
    typeof item.quote !== 'string' || !item.quote.trim()) return null

  const { text } = messages[position]
  const { quote, field } = item
  let { start, end } = item
  if (!Object.hasOwn(item, 'start') && !Object.hasOwn(item, 'end')) {
    // Older records can be safely resolved only when the span appears once.
    start = text.indexOf(quote)
    if (start < 0 || text.indexOf(quote, start + 1) >= 0) return null
    end = start + quote.length
  }
  if (typeof start !== 'number' || typeof end !== 'number' || !Number.isInteger(start) || !Number.isInteger(end) ||
    start < 0 || start >= end || end > text.length || text.slice(start, end) !== quote) return null

  return { field, position, start, end, quote }
}
