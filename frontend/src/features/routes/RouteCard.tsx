import CheckCircle from '@mui/icons-material/CheckCircle';
import ButtonBase from '@mui/material/ButtonBase';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import type { Route } from '../../api/types';
import { formatDuration, formatMiles, formatTime } from '../../lib/format';
import { RiskBar } from './RiskBar';

interface RouteCardProps {
  route: Route;
  arrivalTimeZone: string;
  recommended: boolean;
  selected: boolean;
  onSelect: () => void;
}

export function RouteCard({
  route,
  arrivalTimeZone,
  recommended,
  selected,
  onSelect,
}: RouteCardProps) {
  return (
    <ButtonBase
      onClick={onSelect}
      aria-pressed={selected}
      sx={{
        display: 'block',
        width: 1,
        textAlign: 'left',
        p: 1.75,
        borderRadius: 1,
        border: 1,
        borderColor: selected ? 'primary.main' : 'divider',
        boxShadow: (theme) =>
          selected ? `inset 0 0 0 1px ${theme.vars?.palette.primary.main}` : 'none',
        transition: 'border-color 120ms',
        '&:hover': { borderColor: 'primary.main' },
        '&.Mui-focusVisible': {
          outline: '3px solid',
          outlineColor: 'primary.main',
          outlineOffset: 2,
        },
      }}
    >
      <Stack direction="row" sx={{ alignItems: 'baseline', columnGap: 1 }}>
        <Typography component="h3" variant="subtitle1" sx={{ fontWeight: 650 }}>
          {route.name}
        </Typography>
        {recommended && (
          <Stack
            component="span"
            direction="row"
            sx={{ alignItems: 'center', gap: 0.4, color: 'primary.main' }}
          >
            <CheckCircle sx={{ fontSize: 16, alignSelf: 'center' }} />
            <Typography variant="caption" component="span" sx={{ fontWeight: 650 }}>
              Recommended
            </Typography>
          </Stack>
        )}
        <Typography
          variant="subtitle1"
          component="span"
          sx={{ ml: 'auto', fontWeight: 650 }}
        >
          {formatDuration(route.duration_seconds)}
        </Typography>
      </Stack>
      <Stack direction="row" sx={{ justifyContent: 'space-between', mb: 1.25 }}>
        <Typography variant="body2" color="text.secondary">
          Arrives {formatTime(route.arrival_at, arrivalTimeZone)}
        </Typography>
        <Typography variant="body2" color="text.secondary">
          {formatMiles(route.distance_miles)}
        </Typography>
      </Stack>
      <RiskBar milesByLevel={route.miles_by_level} />
    </ButtonBase>
  );
}
