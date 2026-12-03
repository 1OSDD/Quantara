/* Quantara service worker.
 *
 * Privacy and accuracy rules (docs/DEPLOYMENT.md §PWA):
 * - Only public, static files are cached: the hashed build assets, fonts, artwork, logos, icons
 *   and the offline page. Nothing personal is cached.
 * - API responses, prices, portfolios, advisor conversations and the HTML app shell are never
 *   cached; they always come from the network (the server also sends Cache-Control: no-store).
 * - When the network is down, a navigation shows the offline page. Quantara never pretends
 *   that analysis, prices or the Advisor work offline.
 * - A new version waits until the user accepts it (message "SKIP_WAITING").
 */
const VERSION = 'v1'
const STATIC = `quantara-static-${VERSION}`
const PUBLIC = `quantara-public-${VERSION}`
const OFFLINE = '/offline.html'
const PRECACHE = [OFFLINE, '/favicon.svg', '/icons/icon-192.png', '/theme-init.js']

/** Which cache, if any, may hold this same-origin GET request. Pure, so it can be tested. */
function cachePolicy(pathname) {
  if (pathname.startsWith('/api/') || pathname === '/api' || pathname.startsWith('/healthz') || pathname.startsWith('/readyz') || pathname.startsWith('/docs'))
    return 'never'
  if (pathname === '/sw.js' || pathname === '/manifest.webmanifest' || pathname === '/' || pathname.endsWith('.html')) return 'never'
  if (pathname.startsWith('/assets/')) return 'static' // content-hashed file names: immutable
  if (/^\/(fonts|art|logos|icons)\//.test(pathname) || pathname === '/favicon.svg' || pathname === '/theme-init.js') return 'public'
  return 'never'
}
self.quantaraCachePolicy = cachePolicy

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(STATIC).then((c) => c.addAll(PRECACHE)))
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith('quantara-') && k !== STATIC && k !== PUBLIC).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('message', (event) => {
  if (event.data === 'SKIP_WAITING') self.skipWaiting()
})

self.addEventListener('fetch', (event) => {
  const req = event.request
  if (req.method !== 'GET') return
  const url = new URL(req.url)
  if (url.origin !== self.location.origin) return

  if (req.mode === 'navigate') {
    // Always the network; the offline page only when there is no connection at all.
    event.respondWith(fetch(req).catch(() => caches.match(OFFLINE)))
    return
  }

  const policy = cachePolicy(url.pathname)
  if (policy === 'never') return // the browser handles it normally, nothing is stored here

  if (policy === 'static') {
    event.respondWith(
      caches.open(STATIC).then(async (cache) => {
        const hit = await cache.match(req)
        if (hit) return hit
        const res = await fetch(req)
        if (res.ok && res.type === 'basic') cache.put(req, res.clone())
        return res
      }),
    )
    return
  }

  // Public files: serve what we have, refresh in the background.
  event.respondWith(
    caches.open(PUBLIC).then(async (cache) => {
      const hit = await cache.match(req)
      const refresh = fetch(req)
        .then((res) => {
          if (res.ok && res.type === 'basic') cache.put(req, res.clone())
          return res
        })
        .catch(() => hit)
      return hit || refresh
    }),
  )
})
