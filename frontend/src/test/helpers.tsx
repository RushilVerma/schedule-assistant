import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { vi } from 'vitest'

export function renderPage(element: ReactElement, path = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>{element}</MemoryRouter>
    </QueryClientProvider>,
  )
}

type Handler = (init: RequestInit | undefined) => unknown

/** Replaces fetch with canned JSON, keyed by "METHOD /path". Returns the calls made. */
export function mockApi(routes: Record<string, Handler>) {
  const calls: { route: string; body: unknown }[] = []
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const route = `${init?.method ?? 'GET'} ${url.replace('/api/v1', '')}`
    calls.push({
      route,
      body: typeof init?.body === 'string' ? JSON.parse(init.body) : init?.body,
    })
    const handler = routes[route]
    if (!handler) return new Response(JSON.stringify({ detail: `No mock for ${route}` }), { status: 404 })
    const result = handler(init)
    return result instanceof Response ? result : new Response(JSON.stringify(result), { status: 200 })
  })
  return calls
}
