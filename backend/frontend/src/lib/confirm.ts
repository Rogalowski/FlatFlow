/** `useConfirm().require({ message, accept })`: ask before a deletion or another lasting change. */
import { useOverlayStore, type Question } from '@/stores/overlays'

export function useConfirm() {
  const overlays = useOverlayStore()
  return {
    require(question: Question): void {
      overlays.ask(question)
    },
  }
}
