import Box from '@mui/material/Box';
import type { RiskLevel } from '../../api/types';
import { RISK } from '../../lib/risk';

export function RiskChip({ level }: { level: RiskLevel }) {
  const { label, color, text } = RISK[level];
  return (
    <Box
      component="span"
      sx={{
        display: 'inline-block',
        px: 1,
        py: 0.25,
        borderRadius: 1,
        bgcolor: color,
        color: text,
        fontSize: '0.75rem',
        fontWeight: 650,
        whiteSpace: 'nowrap',
      }}
    >
      {label}
    </Box>
  );
}
