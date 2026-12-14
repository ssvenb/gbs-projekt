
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
    include_subentries: boolean;
  };
  total_regesta: number;
  items: TimelineBucket[];
}

export interface EntityProfileData {
  id: string;
  name: string;
  description?: string;
  properties: Record<string, string>;
  sourceUrl?: string;
}

export interface NetworkNode {
  id: string;
  label: string;
}

export interface NetworkEdge {
  source: string;
  target: string;
  label?: string;
}

export interface Visualization {
  map: ItineraryResult[];
  timeline: TimelineResult[];
}
