import { describe, expect, it, vi } from 'vitest'
import { api, parseSse, testModel } from './api'

function streamOf(...chunks: string[]) {
  const encoder = new TextEncoder()
  return new Response(
    new ReadableStream({
      start(controller) {
        chunks.forEach((c) => controller.enqueue(encoder.encode(c)))
        controller.close()
      },
    }),
  )
}

describe('parseSse', () => {
  it('keeps an unfinished event for the next chunk', () => {
    const { messages, rest } = parseSse('event: token\ndata: {"text":"a"}\n\nevent: do')
    expect(messages).toEqual([{ event: 'token', data: '{"text":"a"}' }])
    expect(rest).toBe('event: do')
  })
})

describe('testModel', () => {
  it('delivers tokens as they arrive, even when split across chunks', async () => {
    vi.stubGlobal('fetch', async () =>
      streamOf(
        'event: token\ndata: {"text":"Hel',
        'lo"}\n\nevent: token\ndata: {"text":" there"}\n\n',
        'event: done\ndata: {"model":"m","total_ms":5}\n\n',
      ),
    )
    let reply = ''
    const result = await testModel((text) => (reply += text))
    expect(reply).toBe('Hello there')
    expect(result.total_ms).toBe(5)
  })

  it('turns an error event into an exception', async () => {
    vi.stubGlobal('fetch', async () =>
      streamOf('event: error\ndata: {"message":"out of memory"}\n\n'),
    )
    await expect(testModel(() => {})).rejects.toThrow('out of memory')
  })
})

describe('errors', () => {
  it('passes the server message and issues through', async () => {
    const issues = [{ row: 0, field: 'name', severity: 'error', message: 'Name is required.' }]
    vi.stubGlobal(
      'fetch',
      async () =>
        new Response(JSON.stringify({ detail: { message: 'Fix it.', issues } }), { status: 422 }),
    )
    await expect(api.saveSchedule('x', [])).rejects.toMatchObject({ message: 'Fix it.', issues })
  })

  it('explains when the server is down', async () => {
    vi.stubGlobal('fetch', async () => {
      throw new TypeError('Failed to fetch')
    })
    await expect(api.dashboard()).rejects.toThrow('Cannot reach the DayFlow server')
  })
})
