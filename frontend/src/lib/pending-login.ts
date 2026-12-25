/**
 * The mail with a login link and code that this device waits for (stage 15). Kept in the browser: a
 * phone may close the installed app while its owner reads the mail. The code works only together
 * with the `challenge`, so only here.
 */
export interface PendingLogin {
  email: string
  challenge: string
  since: number
}

const STORAGE_KEY = 'mieszkownik.pending-login'
const TTL_MS = 15 * 60_000 // MAGIC_LINK_LOGIN_TTL_MINUTES: as long as the code works

export function rememberLogin(email: string, challenge: string): PendingLogin {
  const pending = { email, challenge, since: Date.now() }
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(pending))
  } catch {
    // Storage blocked by the browser: the page waits until it is closed
  }
  return pending
}

/** The request still waiting; an older one is deleted. */
export function pendingLogin(): PendingLogin | null {
  try {
    const pending = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null') as PendingLogin | null
    if (pending && Date.now() - pending.since < TTL_MS) return pending
    localStorage.removeItem(STORAGE_KEY)
  } catch {
    // Blocked or damaged: as if nothing was sent
  }
  return null
}

export function forgetLogin(): void {
  try {
    localStorage.removeItem(STORAGE_KEY)
  } catch {
    // Nothing was kept
  }
}
