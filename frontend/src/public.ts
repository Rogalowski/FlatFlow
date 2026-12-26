/** The only script of the public pages rendered by Django: the theme switch in their top bar, and the
 *  visit when Umami is on. */
import { keepTheme, pageIsDark } from '@/lib/stored-theme'
import { countVisit } from '@/lib/visits'

const themeSwitch = document.querySelector('#theme-switch')
const showTheme = () => themeSwitch?.setAttribute('aria-pressed', String(pageIsDark()))
themeSwitch?.addEventListener('click', () => {
  keepTheme(!pageIsDark())
  showTheme()
})
showTheme()

countVisit(window.location.pathname)
