import type { HeatmapLayer, RiskLevel } from '../api/types';

interface RiskStyle {
  label: string;
  color: string;
  /** Readable text on top of `color`. */
  text: string;
}

export const RISK: Record<RiskLevel, RiskStyle> = {
  low: { label: 'Low', color: '#2f9e77', text: '#04130d' },
  moderate: { label: 'Moderate', color: '#f0c93a', text: '#1f1800' },
  high: { label: 'High', color: '#f08228', text: '#1f0d00' },
  severe: { label: 'Severe', color: '#cc2b2b', text: '#ffffff' },
  no_travel: { label: 'No Travel', color: '#5d2079', text: '#ffffff' },
  unknown: { label: 'No forecast', color: '#6b7785', text: '#ffffff' },
};

/** Mildest first. */
export const LEVELS = ['low', 'moderate', 'high', 'severe', 'no_travel'] as const;

export const THRESHOLDS: Record<Exclude<HeatmapLayer, 'risk'>, string[]> = {
  wind: ['<25', '25–34', '35–44', '45–54', '≥55'],
  rain: ['<0.10', '0.10–0.25', '0.25–0.50', '0.50–1.00', '>1.00'],
  snow: ['<0.5', '0.5–1', '1–2', '2–3', '>3'],
};

export const LAYER_UNITS: Record<Exclude<HeatmapLayer, 'risk'>, string> = {
  wind: 'mph',
  rain: 'in/hr',
  snow: 'in/hr',
};
