import { expect, test } from 'vitest'
import type { Task } from './api.ts'
import { describeReminder, formatLength, endOf, fromDraft, toDraft, withEnd, withTime } from './editing.ts'

const lab: Task = {
  id: '1',
  title: 'dbms lab',
  due_at: '2026-01-08T10:30:12Z',
  has_time: true,
  duration_min: null,
  repeat_days: [],
  priority: 'high',
  done_at: null,
  reminders: [{ offset_min: 30 }],
}

test('fills the form with Indian time', () => {
  expect(toDraft(lab)).toEqual({
    title: 'dbms lab',
    date: '2026-01-08',
    time: '16:00',
    length: null,
    reminders: [30],
    repeat: [],
    priority: 'high',
  })
})

test('a new title leaves the exact time alone', () => {
  const edited = fromDraft({ ...toDraft(lab), title: 'os lab' }, lab)

  expect(edited).toMatchObject({ title: 'os lab', due_at: lab.due_at, reminder_offsets_min: [30] })
})

test('a new time is sent as Indian time', () => {
  const edited = fromDraft({ ...toDraft(lab), time: '17:15' }, lab)

  expect(edited.due_at).toBe('2026-01-08T17:15:00+05:30')
})

test('without a time there is nothing to remind about', () => {
  const edited = fromDraft({ ...toDraft(lab), time: '' }, lab)

  expect(edited).toMatchObject({ has_time: false, reminder_offsets_min: [] })
})

test('repeating days are sent, but not without a date', () => {
  const gym = { ...toDraft(lab), repeat: [0, 3] }

  expect(fromDraft(gym, lab).repeat_days).toEqual([0, 3])
  expect(fromDraft({ ...gym, date: '' }, lab).repeat_days).toEqual([])
})

test('the priority is kept until it is changed', () => {
  expect(fromDraft(toDraft(lab), lab).priority).toBe('high')
  expect(fromDraft({ ...toDraft(lab), priority: null }, lab).priority).toBe(null)
})

test('describes reminders', () => {
  expect([0, 30, 60, 90, 2880].map(describeReminder)).toEqual([
    'When due', '30 min before', '1 hour before', '90 min before', '2 days before',
  ])
})

test('describes lengths', () => {
  expect([25, 60, 90, 120].map(formatLength)).toEqual(['25 min', '1 hour', '90 min', '2 hours'])
})

test('a first time brings the usual reminder', () => {
  const empty = { ...toDraft(lab), time: '', reminders: [] }

  expect(withTime(empty, '16:00', 15).reminders).toEqual([15])
  expect(withTime(empty, '16:00', null).reminders).toEqual([])
})

test('another time leaves the reminders alone', () => {
  expect(withTime(toDraft(lab), '17:00', 15).reminders).toEqual([30])
  expect(withTime({ ...toDraft(lab), reminders: [] }, '17:00', 15).reminders).toEqual([])
})

test('the end time is the start and the length', () => {
  const draft = toDraft({ ...lab, duration_min: 120 })

  expect(endOf(draft)).toBe('18:00')
  expect(endOf(withTime(draft, '17:15', null))).toBe('19:15') // moving it keeps its length
  expect(endOf(toDraft(lab))).toBe('')
})

test('the end time can be changed or removed', () => {
  const draft = toDraft(lab)

  expect(fromDraft(withEnd(draft, '17:30'), lab).duration_min).toBe(90)
  expect(withEnd(draft, '01:00').length).toBe(540) // after midnight
  expect(withEnd(withEnd(draft, '17:30'), '').length).toBe(null)
})
