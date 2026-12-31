/** Mirrors the API schema at /api/schema/. */

export type RiskLevel = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel' | 'unknown';
export type Interval = 10 | 25 | 50;
export type HeatmapLayer = 'risk' | 'wind' | 'rain' | 'snow';
/** Longitude, then latitude. */
export type Position = [number, number];

export interface Place {
  label: string;
  latitude: number;
  longitude: number;
  timezone: string;
}

export interface TripInput {
  origin: Omit<Place, 'timezone'>;
  destination: Omit<Place, 'timezone'>;
  departure_local: string;
  load_weight_lb: number;
}

export interface Trip {
  id: string;
  origin: Place;
  destination: Place;
  departure_at: string;
  load_weight_lb: number;
}

export interface Checkpoint {
  mile: number;
  latitude: number;
  longitude: number;
  timezone: string;
  eta: string;
  level: RiskLevel;
  drivers: string[];
  raised_by_load: boolean;
  weather: {
    wind_mph: number;
    gust_mph: number;
    rain_in_per_hour: number;
    snow_in_per_hour: number;
  } | null;
}

export interface Route {
  id: number;
  name: string;
  distance_miles: number;
  duration_seconds: number;
  arrival_at: string;
  average_risk: number;
  miles_by_level: Record<RiskLevel, number>;
  path: Position[];
  path_seconds: number[];
  risk_segments: { level: RiskLevel; coordinates: Position[] }[];
  checkpoints: Checkpoint[];
}

export interface Analysis {
  trip: Trip;
  interval_miles: Interval;
  generated_at: string;
  recommendation: {
    route_id: number | null;
    ranking: number[];
    headline: string;
    reason: string;
  };
  routes: Route[];
}

/** The best route when leaving at one time. */
export interface DepartureOption {
  /** Hours after the planned departure. */
  wait_hours: number;
  departure_at: string;
  arrival_at: string;
  is_safe: boolean;
  route_id: number;
  route_name: string;
  miles_by_level: Record<RiskLevel, number>;
}

export interface DepartureComparison {
  /** 0 means leave at the planned time. */
  best_wait_hours: number;
  reason: string;
  options: DepartureOption[];
}

export interface Heatmap {
  start_at: string;
  hours: number;
  points: Position[];
  /** The widest gap between points away from the road. */
  spacing_miles: number;
  layers: Record<HeatmapLayer, number[]>;
}
