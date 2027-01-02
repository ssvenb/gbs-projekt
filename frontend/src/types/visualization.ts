
interface Page {
  total: number;
  offset: number;
  limit: number;
  truncated: boolean;
}

interface DateQuery {
  heft: string | null;
  date_from: string | null;
  date_to: string | null;
  limit: number;
  offset: number;
}

export interface ItineraryPlace {
  place: string;
  regesta: number;
  inferred: number;
  first_date: string | null;
  last_date: string | null;
  latitude: number | null;
  longitude: number | null;
}

export interface ItineraryResult extends Page {
  query: DateQuery;
  without_place: number;
  items: ItineraryPlace[];
}

export interface TimelineBucket {
  group: string;
  regesta: number;
  source: string | null;
  start_year: number | null;
  end_year: number | null;
  uncertain: boolean | null;
}

export interface TimelineResult extends Page {
  query: DateQuery & {
    group_by: 'year' | 'decade';
    place: string | null;
    entity_uuid: string | null;
    role?: string | null;
    include_subentries: boolean;
  };
  total_regesta: number;
  items: TimelineBucket[];
}

export interface TimelineLookupBucket extends TimelineBucket {
  source: null;
  start_year: number;
  end_year: number;
  uncertain: boolean;
}

export interface TimelineLookupRequest {
  query: TimelineResult['query'];
  bucket: TimelineLookupBucket;
  offset: number;
  limit: number;
}

export interface TimelineRegest {
  identifier: string;
  exchange_identifier: string | null;
  urn: string | null;
  url: string | null;
  date: string | null;
  start_date: string | null;
  end_date: string | null;
  date_uncertain: boolean;
  place: string | null;
  place_inferred: boolean;
  summary: string | null;
  summary_truncated: boolean;
}

export interface TimelineLookupResponse extends Page {
  query: TimelineLookupRequest['query'];
  bucket: TimelineLookupBucket;
  items: TimelineRegest[];
}

export interface EntityProfileData {
  id: string;
  name: string;
  description?: string;
  properties: Record<string, string>;
  sourceUrl?: string;
}

export interface ProfileLink {
  qid: string;
  label: string | null;
  url: string;
}

export interface ProfilePosition extends ProfileLink {
  start: string | null;
  end: string | null;
}

/** External data from PR #165; never a Regesta citation. */
export interface ExternalProfile {
  source: {
    name: 'Wikidata';
    external: true;
    url: string;
    license: string;
    note: string;
  };
  profile: {
    qid: string;
    kind: 'person' | 'place' | 'other';
    label: string | null;
    description: string | null;
    url: string;
    wikipedia: string | null;
    image: string | null;
    gnd: string | null;
    birth: string | null;
    death: string | null;
    birth_place: ProfileLink[];
    death_place: ProfileLink[];
    positions: ProfilePosition[];
    occupations: ProfileLink[];
    father: ProfileLink[];
    mother: ProfileLink[];
    spouses: ProfileLink[];
    children: ProfileLink[];
    country: ProfileLink[];
    located_in: ProfileLink[];
    latitude: number | null;
    longitude: number | null;
  };
}

export interface NetworkNode {
  uuid: string;
  label: string | null;
  pagerank: number | null;
  degree: number | null;
  community: number | null;
}

export interface NetworkEdge {
  source: string;
  target: string;
  weight: number;
  regesta: { identifier: string; exchangeIdentifier: string | null; urn: string | null; url: string | null }[];
  roles: { source_role: string; source_origin: 'llm' | 'register'; target_role: string;
    target_origin: 'llm' | 'register'; count: number }[];
}

export interface PersonNetworkResult {
  query: {
    heft: string | null;
    date_from: string | null;
    date_to: string | null;
    entity_uuid: string | null;
    include_subentries: boolean;
    roles: string[] | null;
    min_weight: number;
    limit: number;
  };
  nodes: NetworkNode[];
  edges: NetworkEdge[];
  communities: { id: number; size: number; top_members: string[] }[];
  stats: { persons: number; pairs: number; communities: number };
}

export interface Visualization {
  map: ItineraryResult[];
  timeline: TimelineResult[];
  network?: PersonNetworkResult[];
  profile?: ExternalProfile[];
}
