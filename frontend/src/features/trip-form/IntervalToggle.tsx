import Box from '@mui/material/Box';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import Typography from '@mui/material/Typography';
import type { Interval } from '../../api/types';
import { INTERVALS } from '../../lib/interval';

interface IntervalToggleProps {
  value: Interval;
  onChange: (interval: Interval) => void;
}

export function IntervalToggle({ value, onChange }: IntervalToggleProps) {
  return (
    <Box>
      <Typography
        id="interval-label"
        component="div"
        variant="subtitle2"
        sx={{ mb: 0.75 }}
      >
        Check the weather every
      </Typography>
      <ToggleButtonGroup
        exclusive
        color="primary"
        fullWidth
        size="small"
        value={value}
        onChange={(_, next: Interval | null) => next && onChange(next)}
        aria-labelledby="interval-label"
      >
        {INTERVALS.map((interval) => (
          <ToggleButton key={interval} value={interval}>
            {interval} miles
          </ToggleButton>
        ))}
      </ToggleButtonGroup>
    </Box>
  );
}
