import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import type { Source } from '../../types/source'
import { wikidataProfile } from '../../test/profileFixture'
import { ProfileView } from './ProfileView'

const regest: Source = {
  identifier: '[RI XIII] H. 4 n. 41', cited: true,
  url: 'https://www.regesta-imperii.de/id/1442-08-14_1_0_13_4_0_9611_41',
  exchange_identifier: null, urn: null, date: '1442 August 14',
  start_date: null, end_date: null, date_uncertain: false,
  place: 'Frankfurt am Main', place_original: null, place_inferred: false,
  summary: null, summary_truncated: null, text: null, text_truncated: null,
  original_date: null, archival_history: null, verso_note: null, footnotes: null,
  entities: [{ uuid: 'p1', label: 'Kaspar Schlick', type: 'Person', role: 'Kanzler', source: 'register' }],
  roles: [], duplicates: [],
}

afterEach(cleanup)

describe('Steckbrief source separation', () => {
  it('shows only RI Graph facts for graph-only data', () => {
    render(<ProfileView sources={[regest]} externalProfiles={[]} />)
    const graph = within(screen.getByRole('region', { name: 'Daten aus dem RI-Graphen' }))
    expect(graph.getByText(regest.identifier)).toBeTruthy()
    expect(graph.getByText('Datum: 1442 August 14')).toBeTruthy()
    expect(graph.getByText('Ausstellungsort: Frankfurt am Main')).toBeTruthy()
    expect(graph.getByRole('link', { name: 'Regest bei Regesta Imperii öffnen' }).getAttribute('href')).toBe(regest.url)
    expect(within(screen.getByRole('region', { name: 'Externe Quelle: Wikidata/Wikipedia' }))
      .getByText('Keine externen Steckbriefdaten verfügbar.')).toBeTruthy()
  })

  it('shows external-only data with attribution and external links', () => {
    render(<ProfileView sources={[]} externalProfiles={[wikidataProfile]} />)
    const graph = within(screen.getByRole('region', { name: 'Daten aus dem RI-Graphen' }))
    const external = within(screen.getByRole('region', { name: 'Externe Quelle: Wikidata/Wikipedia' }))
    expect(graph.getByText('Keine RI-Graph-Daten für diese Antwort verfügbar.')).toBeTruthy()
    expect(graph.queryByText('Kaspar Schlick')).toBeNull()
    expect(external.getByRole('heading', { name: 'Kaspar Schlick' })).toBeTruthy()
    expect(external.getByText('Kanzler')).toBeTruthy()
    expect(external.getByRole('link', { name: 'Wikidata-Eintrag' }).getAttribute('href')).toBe(wikidataProfile.profile.url)
    expect(external.getByRole('link', { name: 'Wikipedia-Artikel' }).getAttribute('href')).toBe(wikidataProfile.profile.wikipedia)
    expect(external.getByRole('link', { name: 'Bild bei Wikimedia Commons' }).getAttribute('href')).toBe(wikidataProfile.profile.image)
    expect(external.getByRole('link', { name: 'Wikidata' }).getAttribute('href')).toBe(wikidataProfile.source.url)
    expect(external.getByText(/CC0 1.0 · Externe Quelle/)).toBeTruthy()
  })

  it('keeps graph and external facts in separate sections when both exist', () => {
    render(<ProfileView sources={[regest]} externalProfiles={[wikidataProfile]} />)
    const graph = within(screen.getByRole('region', { name: 'Daten aus dem RI-Graphen' }))
    const external = within(screen.getByRole('region', { name: 'Externe Quelle: Wikidata/Wikipedia' }))
    expect(graph.getByText(regest.identifier)).toBeTruthy()
    expect(graph.queryByText('CC0 1.0')).toBeNull()
    expect(external.getByRole('heading', { name: 'Kaspar Schlick' })).toBeTruthy()
    expect(external.queryByText(regest.identifier)).toBeNull()
    expect(external.queryByRole('link', { name: 'Regest bei Regesta Imperii öffnen' })).toBeNull()
  })

  it('shows distinct empty states when both are missing', () => {
    render(<ProfileView sources={[]} externalProfiles={[]} />)
    expect(screen.getByText('Keine RI-Graph-Daten für diese Antwort verfügbar.')).toBeTruthy()
    expect(screen.getByText('Keine externen Steckbriefdaten verfügbar.')).toBeTruthy()
  })

  it('does not present an entry without external provenance as Wikidata', () => {
    render(<ProfileView sources={[]} externalProfiles={[{
      ...wikidataProfile, source: { ...wikidataProfile.source, external: false },
    } as unknown as typeof wikidataProfile]} />)
    expect(screen.queryByRole('heading', { name: 'Kaspar Schlick' })).toBeNull()
    expect(screen.getByText('Keine externen Steckbriefdaten verfügbar.')).toBeTruthy()
  })
})
