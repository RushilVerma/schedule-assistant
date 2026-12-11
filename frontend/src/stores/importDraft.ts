import { create } from 'zustand'
import type { ActivityDraft, ImportPreview, Issue } from '../types/api'

/** An editable activity. `hints` are the parser's notes about this row. */
export interface EditorRow extends ActivityDraft {
  key: string
  hints: Issue[]
}

let nextKey = 0

export function toRow(activity: ActivityDraft, hints: Issue[] = []): EditorRow {
  nextKey += 1
  return { ...activity, key: `row-${nextKey}`, hints }
}

export function blankRow(): EditorRow {
  return toRow({
    name: '',
    category: 'other',
    start_time: '',
    end_time: '',
    priority: 'medium',
    flexibility: 'flexible',
    recurrence: 'daily',
    description: '',
    notes: '',
  })
}

export function toActivity({ key: _key, hints: _hints, ...activity }: EditorRow): ActivityDraft {
  return activity
}

interface ImportDraft {
  documentId: number
  filename: string
  name: string
  rows: EditorRow[]
  fileNotes: string[]
}

interface ImportDraftState {
  draft: ImportDraft | null
  load: (preview: ImportPreview) => void
  update: (changes: Partial<Pick<ImportDraft, 'name' | 'rows'>>) => void
  clear: () => void
}

/** Kept outside the page so switching tabs does not lose an unapproved import. */
export const useImportDraft = create<ImportDraftState>((set) => ({
  draft: null,
  load: (preview) =>
    set({
      draft: {
        documentId: preview.document_id,
        filename: preview.filename,
        name: preview.filename.replace(/\.[^.]+$/, '').slice(0, 120) || 'Imported schedule',
        rows: preview.activities.map((activity, index) =>
          toRow(
            activity,
            preview.parse_notes.filter((note) => note.row === index),
          ),
        ),
        fileNotes: preview.parse_notes.filter((n) => n.row === null).map((n) => n.message),
      },
    }),
  update: (changes) => set((state) => ({ draft: state.draft && { ...state.draft, ...changes } })),
  clear: () => set({ draft: null }),
}))
