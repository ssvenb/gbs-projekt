
export interface MapLocation {
  id: string;
  name: string;
  latitude: number;
  longitude: number;
  count?: number;
}

export interface TimelineEvent {
  id: string;
  title: string;
  startDate: string;
  endDate?: string;
  description?: string;
  sourceUrl?: string;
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

export type Visualization =
  | {
      type: 'map';
      data: {
        locations: MapLocation[];
      };
    }
  | {
      type: 'timeline';
      data: {
        events: TimelineEvent[];
      };
    }
  | {
      type: 'profile';
      data: EntityProfileData;
    }
  | {
      type: 'network';
      data: {
        nodes: NetworkNode[];
        edges: NetworkEdge[];
      };
    };
