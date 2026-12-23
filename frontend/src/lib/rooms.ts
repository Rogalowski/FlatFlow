/** The photo of a room (`frontend/public/rooms`, made by `backend/scripts/room_photos.py`, K2 of
 *  stage 12): every section of the app is a room of the flat. A plain static file under
 *  `/static/`, the same the Django pages use. */
export type Room =
  | 'lamp'
  | 'kitchen'
  | 'bathroom'
  | 'laundry'
  | 'desk'
  | 'hall'
  | 'armchair'
  | 'yard'
  | 'cover-modern'
  | 'cover-green'
  | 'cover-loft'
  | 'welcome'
  | 'empty'

export function room(name: Room): string {
  return `${import.meta.env.BASE_URL}rooms/${name}.webp`
}
