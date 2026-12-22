/** What the stay dialog does: a new stay, its dates and rent, its end, a handover, or removing
 *  the person from the apartment (end + cut-off, H8 of stage 10). */
export type TenancyMode = 'create' | 'edit' | 'archive' | 'replace' | 'remove'
