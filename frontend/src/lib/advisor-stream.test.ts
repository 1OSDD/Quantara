import { afterEach, describe, expect, it, vi } from 'vitest'
import { setCsrfToken } from './api/client'
import { streamAdvisor, type AdvisorEvent } from './domain'

function sse(chunks: string[]): Response {
  const enc = new TextEncoder()
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      for (const s of chunks) c.enqueue(enc.encode(s))
      c.close()
    },
  })
  return new Response(body, { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
}

afterEach(() => {
  vi.restoreAllMocks()
  setCsrfToken(null)
})

describe('streamAdvisor', () => {
  it('parses events split across chunks and CRLF line endings, and sends the CSRF token', async () => {
    setCsrfToken('tok')
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      sse([
        'event: ack\ndata: {"conversation_id":"c1"}\n\nevent: prog',
        'ress\r\ndata: {"tool":"check_risk","label":"Checking risk rules","state":"start"}\r\n\r\n',
        'event: final\ndata: {"mode":"ai","text":"Done","steps":[],"grounding":null}\n\n',
      ]),
    )
    const seen: AdvisorEvent[] = []
    await streamAdvisor({ messages: [{ role: 'user', content: 'Hi' }] }, (e) => seen.push(e), new AbortController().signal)
    expect(seen.map((e) => e.event)).toEqual(['ack', 'progress', 'final'])
    expect(seen[1]?.data).toMatchObject({ label: 'Checking risk rules', state: 'start' })
    const init = fetchMock.mock.calls[0]?.[1] as RequestInit
    expect((init.headers as Record<string, string>)['X-CSRF-Token']).toBe('tok')
    expect(JSON.parse(init.body as string)).toMatchObject({ portfolio_id: null, messages: [{ role: 'user', content: 'Hi' }] })
  })

  it('rejects when the server refuses the stream', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('no', { status: 403 }))
    await expect(streamAdvisor({ messages: [{ role: 'user', content: 'Hi' }] }, () => undefined, new AbortController().signal)).rejects.toThrow('403')
  })
})
