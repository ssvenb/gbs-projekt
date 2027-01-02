import type { ExternalProfile } from '../types/visualization'

export const wikidataProfile: ExternalProfile = {
  source: {
    name: 'Wikidata', external: true, url: 'https://www.wikidata.org/',
    license: 'CC0 1.0', note: 'Externe Quelle',
  },
  profile: {
    qid: 'Q1735093', kind: 'person', label: 'Kaspar Schlick', description: 'Kanzler',
    url: 'https://www.wikidata.org/wiki/Q1735093',
    wikipedia: 'https://de.wikipedia.org/wiki/Kaspar_Schlick',
    image: 'https://commons.wikimedia.org/wiki/File:Kaspar.jpg', gnd: '118795139',
    birth: '1396', death: '1449-07-19', birth_place: [], death_place: [],
    positions: [{ qid: 'Q12', label: 'Reichskanzler', url: 'https://www.wikidata.org/wiki/Q12', start: '1433', end: null }],
    occupations: [], father: [], mother: [], spouses: [], children: [], country: [], located_in: [],
    latitude: null, longitude: null,
  },
}
