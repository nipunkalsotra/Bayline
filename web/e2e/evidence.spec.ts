import { expect, test } from '@playwright/test'
import { resolveEvidence } from '../src/cockpit/evidence'
import { type Evidence, type Turn } from '../src/workspace'

const quote = 'गुरुवार दोपहर'
const message: Turn = {
  id: 'slot', channel: 'whatsapp', sender: 'customer', phone: '+910000000000',
  ts: '2027-01-19T09:00:00+05:30', type: 'text', text: `${quote} 🚗𐐀 फिर ${quote} ठीक है।`,
}
const start = message.text.lastIndexOf(quote)
const end = start + quote.length
const source: Evidence = { field: 'requested_slot', message_id: 'slot', quote, rationale: 'Requested time' }

test('uses the UTF-16 range for the second Devanagari quotation after supplementary characters', () => {
  expect(start).toBeGreaterThan([...message.text.slice(0, start)].length)
  const resolved = resolveEvidence({ ...source, start, end }, [message])
  expect(resolved).toEqual({ field: 'requested_slot', position: 0, start, end, quote })
  expect(message.text.slice(0, resolved!.start)).toContain(quote)
})

test('rejects ambiguous, stale, missing, partial and invalid evidence offsets', () => {
  for (const item of [
    source, { ...source, start }, { ...source, end }, { ...source, start: -1, end },
    { ...source, start: start + 0.5, end }, { ...source, start: end, end },
    { ...source, start, end: message.text.length + 1 }, { ...source, start: start - 2, end },
    { ...source, start, end, quote: 'stale text' }, { ...source, start, end, message_id: 'missing' },
  ]) expect(resolveEvidence(item, [message])).toBeNull()
  expect(resolveEvidence({ ...source, start, end }, [message, message])).toBeNull()
  const unique = { ...message, text: `😀 ${quote}` }
  expect(resolveEvidence(source, [unique])?.start).toBe(3)
  expect(resolveEvidence({ ...source, quote: 'aba' }, [{ ...message, text: 'ababa' }])).toBeNull()
})
