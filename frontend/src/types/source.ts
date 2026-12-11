export type SourceText = {
  text: string
  truncated: boolean
}

export type SourceRole = {
  uuid: string | null
  label: string | null
  type: string | null
  role: string | null
  source: string
}

export type Source = {
  identifier: string
  url: string | null
  exchange_identifier: string | null
  urn: string | null
  date: string | null
  start_date: string | null
  end_date: string | null
  date_uncertain: boolean | null
  place: string | null
  place_original: string | null
  place_inferred: boolean | null
  summary: string | null
  summary_truncated: boolean | null
  text: string | null
  text_truncated: boolean | null
  original_date: SourceText | null
  archival_history: SourceText | null
  verso_note: SourceText | null
  footnotes: SourceText | null
  entities: SourceRole[]
  roles: SourceRole[]
  duplicates: string[]
  cited: boolean
}

export type SourceSelection = { messageId: string; identifier: string }
