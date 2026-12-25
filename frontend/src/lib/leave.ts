/** Leave the app for another page. A module of its own: a test cannot replace `location`. */
export function goTo(url: string): void {
  window.location.assign(url)
}
