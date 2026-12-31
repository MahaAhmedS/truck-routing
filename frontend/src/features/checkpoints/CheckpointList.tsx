import Box from '@mui/material/Box';
import ButtonBase from '@mui/material/ButtonBase';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import { memo } from 'react';
import type { Route } from '../../api/types';
import { formatTime } from '../../lib/format';
import { RiskChip } from '../routes/RiskChip';
import { describeWeather } from './describe';

interface CheckpointListProps {
  route: Route;
  onSelect: (index: number) => void;
}

export const CheckpointList = memo(function CheckpointList({
  route,
  onSelect,
}: CheckpointListProps) {
  return (
    <Box component="section" aria-labelledby="checkpoints-title">
      <Typography
        id="checkpoints-title"
        component="h2"
        variant="subtitle1"
        sx={{ fontWeight: 650, mb: 0.5 }}
      >
        Checkpoints on {route.name}
      </Typography>
      <Box component="ol" sx={{ listStyle: 'none', m: 0, p: 0 }}>
        {route.checkpoints.map((checkpoint, index) => (
          <Box
            component="li"
            key={checkpoint.mile}
            sx={{
              borderTop: 1,
              borderColor: 'divider',
              // Long trips have hundreds of rows, so only lay out the visible ones.
              contentVisibility: 'auto',
              containIntrinsicSize: 'auto 68px',
            }}
          >
            <ButtonBase
              onClick={() => onSelect(index)}
              sx={{
                display: 'block',
                width: 1,
                textAlign: 'left',
                py: 1.25,
                px: 0.5,
                '&:hover, &.Mui-focusVisible': { bgcolor: 'action.hover' },
              }}
            >
              <Stack direction="row" sx={{ alignItems: 'center', gap: 1 }}>
                <Typography variant="body2" sx={{ fontWeight: 650, minWidth: 68 }}>
                  Mile {Math.round(checkpoint.mile)}
                </Typography>
                <Typography variant="body2" sx={{ flex: 1 }}>
                  {formatTime(checkpoint.eta, checkpoint.timezone)}
                </Typography>
                <RiskChip level={checkpoint.level} />
              </Stack>
              <Typography variant="body2" color="text.secondary">
                {describeWeather(checkpoint)}
              </Typography>
            </ButtonBase>
          </Box>
        ))}
      </Box>
    </Box>
  );
});
