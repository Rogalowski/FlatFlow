/** The only script of the public pages rendered by Django, and only when Umami is on. */
import { countVisit } from '@/lib/visits'

countVisit(window.location.pathname)
