import Box from '@mui/material/Box';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import type { RiskLevel } from '../../api/types';
import { formatMiles } from '../../lib/format';
import { LEVELS, RISK } from '../../lib/risk';

const ORDER: RiskLevel[] = [...LEVELS, 'unknown'];

/** How a route's miles split across risk levels, as a bar with a written key. */
export function RiskBar({ milesByLevel }: { milesByLevel: Record<RiskLevel, number> }) {
  const parts = ORDER.map((level) => ({
    level,
    miles: milesByLevel[level],
  })).filter((part) => part.miles > 0);

  return (
    <Box>
      <Stack
        direction="row"
        aria-hidden
        sx={{ height: 8, borderRadius: 1, overflow: 'hidden', gap: '2px' }}
      >
        {parts.map(({ level, miles }) => (
          <Box
            key={level}
            sx={{ flexGrow: miles, minWidth: 3, bgcolor: RISK[level].color }}
          />
        ))}
      </Stack>
      <Stack direction="row" sx={{ flexWrap: 'wrap', columnGap: 1.5, mt: 0.75 }}>
        {parts.map(({ level, miles }) => (
          <Stack
            key={level}
            direction="row"
            sx={{ alignItems: 'center', columnGap: 0.6 }}
          >
            <Box
              aria-hidden
              sx={{ width: 8, height: 8, borderRadius: 0.5, bgcolor: RISK[level].color }}
            />
            <Typography variant="caption" component="span">
              {RISK[level].label} {miles < 1 ? '<1 mi' : formatMiles(miles)}
            </Typography>
          </Stack>
        ))}
      </Stack>
    </Box>
  );
}
