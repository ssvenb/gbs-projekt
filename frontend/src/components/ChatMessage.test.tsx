import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Source } from '../types/source'
import { ChatMessage } from './ChatMessage'

const first = '[RI XIII] H. 4 n. 41'
const second = 'Chmel n. 558'
const missing = '[RI XIII] H. 4 n. 42'

function source(identifier: string, cited = true): Source {
  return {
    identifier, cited, url: null, exchange_identifier: null, urn: null, date: null,
    start_date: null, end_date: null, date_uncertain: null, place: null,
    place_original: null, place_inferred: null, summary: null, summary_truncated: null,
    text: null, text_truncated: null, original_date: null, archival_history: null,
    verso_note: null, footnotes: null, entities: [], roles: [], duplicates: [],
  }
}

function show(content: string, sources = [source(first), source(second)]) {
  const onSelectSource = vi.fn()
  render(<ChatMessage
    message={{ id: 'answer', role: 'assistant', content, sources }}
    showTokenUsage={false} showAgentActivity={false}
    onSelectSource={onSelectSource} onSelectMap={vi.fn()} onSelectTimeline={vi.fn()}
  />)
  return onSelectSource
}

afterEach(() => { cleanup(); vi.restoreAllMocks() })

describe('inline citations', () => {
  it('selects every matched occurrence and keeps unmatched signatures as text', () => {
    const select = show(`${first} und ${second}; erneut ${first}. ${missing}`)
    const answer = document.querySelector('.message-answer')!
    const buttons = within(answer as HTMLElement).getAllByRole('button')
    expect(buttons.map((button) => button.textContent)).toEqual([first, second, first])
    fireEvent.click(buttons[1])
    expect(select).toHaveBeenCalledWith(second)
    expect(answer.textContent).toContain(missing)
    expect(within(answer as HTMLElement).queryByRole('button', { name: `${missing} in Quellenansicht anzeigen` })).toBeNull()
    expect(within(screen.getByRole('group', { name: 'Quellen' })).getAllByRole('button').map((button) => button.textContent)).toEqual([first, second])
  })

  it('preserves Markdown, code, ordinary links, and the source list', () => {
    show(`**Beleg** ${first}\n\n[Quelle](https://example.test) und \`${first}\`\n\n\`\`\`\n${first}\n\`\`\``, [source(first, false)])
    const answer = document.querySelector('.message-answer') as HTMLElement
    expect(within(answer).getByText('Beleg').tagName).toBe('STRONG')
    expect(within(answer).getAllByRole('button')).toHaveLength(1)
    expect(answer.textContent).toContain('Quelle')
    expect(answer.querySelectorAll('code')).toHaveLength(2)
    expect(within(screen.getByRole('group', { name: 'Quellen' })).getByRole('button', { name: first })).toBeTruthy()
  })

  it('keeps copying the answer and cited source appendix', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText } })
    show(`Beleg ${first}`)
    fireEvent.click(screen.getByRole('button', { name: 'Antwort kopieren' }))
    await vi.waitFor(() => expect(writeText).toHaveBeenCalled())
    expect(writeText.mock.calls[0][0]).toContain(`Beleg ${first}\n\n${first}`)
    vi.unstubAllGlobals()
  })

  it('does not turn a non-signature source label into an inline citation', () => {
    show('Berlin wird erwähnt.', [source('Berlin')])
    expect(within(document.querySelector('.message-answer') as HTMLElement).queryByRole('button')).toBeNull()
  })
})
