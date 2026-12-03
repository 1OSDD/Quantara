// Resolve the stored theme preference ("light" | "dark" | "system") before React mounts.
;(function () {
  var pref = 'system'
  try {
    pref = localStorage.getItem('quantara.theme') || 'system'
  } catch (e) {
    /* storage unavailable: fall back to the system preference */
  }
  var dark = pref === 'dark' || (pref === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches)
  document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light')
})()
