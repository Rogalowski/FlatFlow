/** The light or dark theme of this device, one for the app and the public pages. No Vue in here: the
 *  public pages load little more than this. */
const STORAGE_KEY = 'mieszkownik.theme' // also read by backend/config/templates/theme.html

/** The page starts with the kept theme: `theme.html` sets the attribute before the first paint. */
export function pageIsDark(): boolean {
  return document.documentElement.dataset.theme === 'dark'
}

export function keepTheme(dark: boolean): void {
  if (dark) document.documentElement.dataset.theme = 'dark'
  else delete document.documentElement.dataset.theme
  try {
    localStorage.setItem(STORAGE_KEY, dark ? 'dark' : 'light')
  } catch {
    // Storage blocked by the browser: the choice lasts until the page is closed
  }
}
