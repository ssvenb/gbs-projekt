import type { PersonNetworkResult } from '../types/visualization'

export const personNetwork: PersonNetworkResult = {
  query: { heft: '4', date_from: null, date_to: null, entity_uuid: null,
    include_subentries: true, roles: null, min_weight: 1, limit: 30 },
  nodes: [
    { uuid: 'person-a', label: 'Gleicher Name', pagerank: 0.8, degree: 4, community: 2 },
    { uuid: 'person-b', label: 'Gleicher Name', pagerank: 0.2, degree: 9, community: 7 },
  ],
  edges: [{ source: 'person-a', target: 'person-b', weight: 3, regesta: [], roles: [] }],
  communities: [{ id: 2, size: 1, top_members: ['Gleicher Name'] },
    { id: 7, size: 1, top_members: ['Gleicher Name'] }],
  stats: { persons: 2, pairs: 1, communities: 2 },
}
