import Pause from '@mui/icons-material/Pause';
import PlayArrow from '@mui/icons-material/PlayArrow';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import IconButton from '@mui/material/IconButton';
import LinearProgress from '@mui/material/LinearProgress';
import Paper from '@mui/material/Paper';
import Slider from '@mui/material/Slider';
import Stack from '@mui/material/Stack';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import Typography from '@mui/material/Typography';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useEffect, useState } from 'react';
import type { HeatmapLayer } from '../../api/types';
import { formatDateTime } from '../../lib/format';
import { LAYER_UNITS, LEVELS, RISK, THRESHOLDS } from '../../lib/risk';
import { useTimelineHour, type Timeline } from './timeline';

const HOUR_MS = 60 * 60 * 1000;
const LAST_HOUR = 48;
const PLAY_HOURS_PER_SECOND = 3;
const LAYERS: { value: HeatmapLayer; label: string }[] = [
  { value: 'risk', label: 'Risk' },
  { value: 'wind', label: 'Wind' },
  { value: 'rain', label: 'Rain' },
  { value: 'snow', label: 'Snow' },
];
const MARKS = [0, 12, 24, 36, 48].map((value) => ({
  value,
  label: value === 0 ? '0 h' : `+${value} h`,
}));

interface ForecastPanelProps {
  timeline: Timeline;
  startAt: string;
  timeZone: string;
  layer: HeatmapLayer;
  onLayerChange: (layer: HeatmapLayer) => void;
  isLoading: boolean;
  /** The weather service is busy and the request will be repeated. */
  isWaiting: boolean;
  error: Error | null;
  onRetry: () => void;
}

export function ForecastPanel(props: ForecastPanelProps) {
  const { layer, onLayerChange, isLoading, error, onRetry } = props;
  return (
    <Paper
      component="section"
      aria-label="Weather forecast"
      elevation={3}
      sx={{ p: { xs: 1.25, md: 1.75 }, borderRadius: { xs: 0, md: 1.5 } }}
    >
      <Stack direction="row" sx={{ gap: 1, alignItems: 'center', mb: 0.5 }}>
        <Typography
          component="h2"
          variant="subtitle2"
          sx={{ flex: 1, display: { xs: 'none', sm: 'block' } }}
        >
          {props.isWaiting
            ? 'Waiting for the weather service…'
            : 'Weather along the trip'}
        </Typography>
        <ToggleButtonGroup
          exclusive
          color="primary"
          size="small"
          value={layer}
          onChange={(_, next: HeatmapLayer | null) => next && onLayerChange(next)}
          aria-label="Weather layer"
          sx={{ flex: { xs: 1, sm: 'none' } }}
        >
          {LAYERS.map(({ value, label }) => (
            <ToggleButton
              key={value}
              value={value}
              sx={{ px: 1.5, py: 0.4, flex: { xs: 1, sm: 'none' } }}
            >
              {label}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
      </Stack>
      {error ? (
        <Alert
          severity="warning"
          action={
            <Button color="inherit" size="small" onClick={onRetry} loading={isLoading}>
              Retry
            </Button>
          }
        >
          The heatmap couldn’t load. {error.message}
        </Alert>
      ) : (
        <>
          <Box sx={{ height: 4 }}>
            {isLoading && <LinearProgress aria-label="Loading the heatmap" />}
          </Box>
          <TimeSlider {...props} />
          <Legend layer={layer} />
        </>
      )}
    </Paper>
  );
}

function TimeSlider({ timeline, startAt, timeZone, isLoading }: ForecastPanelProps) {
  const hour = useTimelineHour(timeline);
  const [playing, setPlaying] = useState(false);
  const reducedMotion = useMediaQuery('(prefers-reduced-motion: reduce)');

  useEffect(() => {
    if (!playing) return;
    if (reducedMotion) {
      const timer = setInterval(() => {
        const next = Math.floor(timeline.get()) + 1;
        timeline.set(Math.min(next, LAST_HOUR));
        if (next >= LAST_HOUR) setPlaying(false);
      }, 800);
      return () => clearInterval(timer);
    }
    let previous = performance.now();
    let frame = requestAnimationFrame(function advance(now) {
      const next = timeline.get() + ((now - previous) / 1000) * PLAY_HOURS_PER_SECOND;
      previous = now;
      timeline.set(Math.min(next, LAST_HOUR));
      if (next >= LAST_HOUR) setPlaying(false);
      else frame = requestAnimationFrame(advance);
    });
    return () => cancelAnimationFrame(frame);
  }, [playing, reducedMotion, timeline]);

  const togglePlay = () => {
    if (!playing && timeline.get() >= LAST_HOUR) timeline.set(0);
    setPlaying(!playing);
  };
  const shownHour = Math.floor(hour);
  const time = formatDateTime(
    new Date(startAt).getTime() + shownHour * HOUR_MS,
    timeZone,
  );

  return (
    <Stack direction="row" sx={{ gap: 1.5, alignItems: 'flex-start' }}>
      <IconButton
        onClick={togglePlay}
        disabled={isLoading}
        color="primary"
        aria-label={playing ? 'Pause' : 'Play the forecast'}
        sx={{ border: 1, borderColor: 'divider', mt: 0.5 }}
      >
        {playing ? <Pause /> : <PlayArrow />}
      </IconButton>
      <Box sx={{ flex: 1, minWidth: 0, pr: 2.5 }}>
        <Typography variant="body2" sx={{ fontVariantNumeric: 'tabular-nums' }}>
          <strong>{time}</strong>
          {shownHour > 0 && ` · +${shownHour} h`}
        </Typography>
        <Slider
          value={hour}
          min={0}
          max={LAST_HOUR}
          step={1}
          marks={MARKS}
          size="small"
          aria-label="Hours after departure"
          getAriaValueText={(value) => `${Math.floor(value)} hours after departure`}
          onChange={(_, value) => {
            setPlaying(false);
            timeline.set(value as number);
          }}
          sx={{
            // While playing, the thumb must not lag behind the map.
            '& .MuiSlider-thumb, & .MuiSlider-track': { transition: 'none' },
            '& .MuiSlider-markLabel': { fontSize: '0.75rem' },
          }}
        />
      </Box>
    </Stack>
  );
}

function Legend({ layer }: { layer: HeatmapLayer }) {
  return (
    <Box>
      <Stack
        component="ul"
        direction="row"
        sx={{ listStyle: 'none', p: 0, m: 0, gap: '2px' }}
      >
        {LEVELS.map((level, index) => (
          <Box
            component="li"
            key={level}
            sx={{
              flex: 1,
              textAlign: 'center',
              bgcolor: RISK[level].color,
              color: RISK[level].text,
              py: 0.4,
              fontSize: '0.6875rem',
              lineHeight: 1.3,
              '&:first-of-type': { borderRadius: '4px 0 0 4px' },
              '&:last-of-type': { borderRadius: '0 4px 4px 0' },
            }}
          >
            <strong>{RISK[level].label}</strong>
            {layer !== 'risk' && <div>{THRESHOLDS[layer][index]}</div>}
          </Box>
        ))}
      </Stack>
      <Typography
        variant="caption"
        color="text.secondary"
        sx={{ display: { xs: 'none', md: 'block' }, mt: 0.5 }}
      >
        {layer === 'risk'
          ? 'Worst of wind, rain and snow, adjusted for your load. The truck shows where you would be.'
          : `Thresholds in ${LAYER_UNITS[layer]}. The truck shows where you would be.`}
      </Typography>
    </Box>
  );
}
