// Resolve the stored theme preference ("light" | "dark" | "system") before React mounts.
// Light is the default: the operating system is followed only after someone chooses "System".
;(function () {
  var pref = 'light'
  try {
    pref = localStorage.getItem('quantara.theme') || 'light'
  } catch (e) {
    /* storage unavailable: use the default */
  }
  var dark = pref === 'dark' || (pref === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches)
  document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light')
  var meta = document.querySelector('meta[name="theme-color"]')
  if (meta) meta.setAttribute('content', dark ? '#050917' : '#0F1838')
})()
