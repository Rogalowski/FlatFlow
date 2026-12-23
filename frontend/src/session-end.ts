/**
 * The end of a session: a full page load of the login page, so no store keeps the previous
 * user's data (notifications, apartment, bank data) in memory.
 */
export type Reason = 'expired' | 'revoked' | 'logout' | 'demo'

export function leaveToLogin(reason: Reason): void {
  window.location.assign(reason === 'logout' ? '/login' : `/login?reason=${reason}`)
}
