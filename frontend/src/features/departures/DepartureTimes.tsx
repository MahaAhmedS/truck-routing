import ScheduleOutlined from '@mui/icons-material/ScheduleOutlined';
import StarRounded from '@mui/icons-material/StarRounded';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import ButtonBase from '@mui/material/ButtonBase';
import Skeleton from '@mui/material/Skeleton';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import type { UseQueryResult } from '@tanstack/react-query';
import { useState } from 'react';
import { usePlanTrip } from '../../api/queries';
import type { DepartureComparison, DepartureOption, Trip } from '../../api/types';
import { clockParts, formatTime, toLocalInput } from '../../lib/format';
import { LEVELS, RISK } from '../../lib/risk';
import { RiskBar } from '../routes/RiskBar';
import { describeOption, headline, waitText } from './describe';

const BAR_HEIGHT = 44;
/** Worst at the top of each bar, where it is easiest to spot. */
const TOP_DOWN = ['unknown', ...LEVELS.toReversed()] as const;

interface DepartureTimesProps {
  trip: Trip;
  departures: UseQueryResult<DepartureComparison>;
  onPlanned: (tripId: string, planned: Trip) => void;
}

/** Shows whether leaving later would be safer, and plans the trip for the chosen time. */
export function DepartureTimes({ trip, departures, onPlanned }: DepartureTimesProps) {
  return (
    <Box
      component="section"
      aria-labelledby="departures-title"
      sx={{ border: 1, borderColor: 'divider', borderRadius: 1, p: 1.75 }}
    >
      <Stack direction="row" sx={{ alignItems: 'center', gap: 0.75, mb: 0.5 }}>
        <ScheduleOutlined color="primary" sx={{ fontSize: 20 }} />
        <Typography
          id="departures-title"
          component="h2"
          variant="subtitle2"
          color="text.secondary"
        >
          Best time to leave
        </Typography>
      </Stack>
      {departures.isSuccess ? (
        <Comparison
          key={trip.id}
          trip={trip}
          comparison={departures.data}
          onPlanned={onPlanned}
        />
      ) : departures.isError ? (
        <Alert
          severity="warning"
          action={
            <Button
              color="inherit"
              size="small"
              loading={departures.isFetching}
              onClick={() => void departures.refetch()}
            >
              Try again
            </Button>
          }
        >
          Later departures couldn’t be checked.
        </Alert>
      ) : (
        <Box role="status" aria-label="Checking later departures">
          <Skeleton width="70%" />
          <Skeleton variant="rounded" height={BAR_HEIGHT + 40} sx={{ mt: 1 }} />
        </Box>
      )}
    </Box>
  );
}

interface ComparisonProps {
  trip: Trip;
  comparison: DepartureComparison;
  onPlanned: DepartureTimesProps['onPlanned'];
}

function Comparison({ trip, comparison, onPlanned }: ComparisonProps) {
  const { best_wait_hours, options, reason } = comparison;
  const [selectedWait, setSelectedWait] = useState(best_wait_hours);
  const planTrip = usePlanTrip();
  const timeZone = trip.origin.timezone;
  // A refreshed forecast can drop a time that has passed since.
  const selected =
    options.find((option) => option.wait_hours === selectedWait) ?? options[0];

  const planFor = (option: DepartureOption) => {
    planTrip.mutate(
      {
        origin: trip.origin,
        destination: trip.destination,
        departure_local: toLocalInput(new Date(option.departure_at), timeZone),
        load_weight_lb: trip.load_weight_lb,
      },
      {
        onSuccess: ({ id }) =>
          onPlanned(id, { ...trip, id, departure_at: option.departure_at }),
      },
    );
  };

  return (
    <>
      <Typography sx={{ fontWeight: 650 }}>{headline(comparison, timeZone)}</Typography>
      <Typography variant="body2" color="text.secondary">
        {reason}
      </Typography>
      {options.length > 1 && (
        <Stack
          direction="row"
          role="group"
          aria-label="Departure times"
          sx={{ gap: 0.5, mt: 1.25 }}
        >
          {options.map((option) => (
            <TimeButton
              key={option.wait_hours}
              option={option}
              timeZone={timeZone}
              best={option.wait_hours === best_wait_hours && option.is_safe}
              selected={option === selected}
              disabled={planTrip.isPending}
              onSelect={() => setSelectedWait(option.wait_hours)}
            />
          ))}
        </Stack>
      )}
      {selected && options.length > 1 && (
        <Box sx={{ mt: 1.5 }}>
          <Typography variant="body2" sx={{ fontWeight: 650 }}>
            {formatTime(selected.departure_at, timeZone)}
            <Typography
              component="span"
              variant="body2"
              color="text.secondary"
              sx={{ fontWeight: 400 }}
            >
              {' '}
              · {waitText(selected)} ·{' '}
              {selected.is_safe ? selected.route_name : 'No safe route'}
            </Typography>
          </Typography>
          <Box sx={{ mt: 0.75 }}>
            <RiskBar milesByLevel={selected.miles_by_level} />
          </Box>
          {planTrip.isError && (
            <Alert severity="error" sx={{ mt: 1 }}>
              {planTrip.error.message}
            </Alert>
          )}
          {selected.wait_hours > 0 && (
            <>
              <Button
                fullWidth
                variant="outlined"
                sx={{ mt: 1.25 }}
                loading={planTrip.isPending}
                loadingPosition="start"
                onClick={() => planFor(selected)}
              >
                {planTrip.isPending ? 'Finding truck routes…' : 'Plan for this time'}
              </Button>
              <Typography
                variant="caption"
                component="p"
                color="text.secondary"
                sx={{ mt: 0.75 }}
              >
                An estimate from your planned drive times. Planning it checks the traffic.
              </Typography>
            </>
          )}
        </Box>
      )}
    </>
  );
}

interface TimeButtonProps {
  option: DepartureOption;
  timeZone: string;
  best: boolean;
  selected: boolean;
  disabled: boolean;
  onSelect: () => void;
}

/** One departure as a bar of its best route's risk. */
function TimeButton({
  option,
  timeZone,
  best,
  selected,
  disabled,
  onSelect,
}: TimeButtonProps) {
  const [time, period] = clockParts(option.departure_at, timeZone);
  return (
    <ButtonBase
      onClick={onSelect}
      disabled={disabled}
      aria-pressed={selected}
      aria-label={describeOption(option, timeZone, best)}
      sx={{
        flex: 1,
        minWidth: 0,
        flexDirection: 'column',
        justifyContent: 'flex-end',
        p: 0.5,
        borderRadius: 0.8,
        bgcolor: selected ? 'action.selected' : 'transparent',
        boxShadow: (theme) =>
          selected ? `inset 0 0 0 1.5px ${theme.vars?.palette.primary.main}` : 'none',
        '&:hover': { bgcolor: 'action.hover' },
        '&.Mui-focusVisible': { outline: '3px solid', outlineColor: 'primary.main' },
      }}
    >
      <Box sx={{ height: 16 }}>
        {best && <StarRounded color="primary" sx={{ fontSize: 16, display: 'block' }} />}
      </Box>
      <Stack
        sx={{
          width: 1,
          height: BAR_HEIGHT,
          borderRadius: 0.5,
          overflow: 'hidden',
          gap: '1px',
        }}
      >
        {TOP_DOWN.filter((level) => option.miles_by_level[level] > 0).map((level) => (
          <Box
            key={level}
            sx={{
              flexGrow: option.miles_by_level[level],
              minHeight: 4,
              bgcolor: RISK[level].color,
            }}
          />
        ))}
      </Stack>
      <Typography
        component="span"
        sx={{ fontSize: 12, lineHeight: 1.25, mt: 0.5, fontWeight: selected ? 700 : 500 }}
      >
        {time} <br />
        {period}
      </Typography>
    </ButtonBase>
  );
}
