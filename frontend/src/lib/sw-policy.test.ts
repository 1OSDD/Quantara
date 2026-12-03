import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

/** Loads the real public/sw.js with a stub worker scope and returns its cache policy. */
function loadPolicy(): (path: string) => 'never' | 'static' | 'public' {
  const code = readFileSync(resolve(__dirname, '../../public/sw.js'), 'utf8')
  const scope: Record<string, unknown> = { addEventListener: () => undefined, location: { origin: 'https://q.test' } }
  new Function('self', 'caches', code)(scope, {})
  return scope.quantaraCachePolicy as (path: string) => 'never' | 'static' | 'public'
}

describe('service worker cache policy', () => {
  const policy = loadPolicy()

  it('never caches API responses, health checks, the app shell or the worker itself', () => {
    for (const p of [
      '/api/v1/portfolios',
      '/api/v1/market/quotes',
      '/api/v1/advisor/chat/stream',
      '/api/v1/account/conversations/abc',
      '/api/v1/auth/me',
      '/api',
      '/healthz',
      '/readyz',
      '/',
      '/index.html',
      '/portfolios/123',
      '/sw.js',
      '/manifest.webmanifest',
    ])
      expect(policy(p), p).toBe('never')
  })

  it('caches only public static files', () => {
    expect(policy('/assets/index-BXxnXIJS.js')).toBe('static')
    expect(policy('/fonts/instrument-sans-latin-wght-normal.woff2')).toBe('public')
    expect(policy('/logos/AAPL.png')).toBe('public')
    expect(policy('/art/storm.webp')).toBe('public')
    expect(policy('/icons/icon-192.png')).toBe('public')
  })
})
