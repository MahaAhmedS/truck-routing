import Block from '@mui/icons-material/Block';
import VerifiedUserOutlined from '@mui/icons-material/VerifiedUserOutlined';
import Box from '@mui/material/Box';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import type { Analysis } from '../../api/types';

export function Recommendation({
  recommendation,
}: {
  recommendation: Analysis['recommendation'];
}) {
  const safe = recommendation.route_id !== null;
  return (
    <Stack
      direction="row"
      role="status"
      sx={{
        gap: 1.5,
        p: 2,
        borderRadius: 1,
        bgcolor: safe ? 'primary.main' : 'error.main',
        color: safe ? 'primary.contrastText' : 'error.contrastText',
      }}
    >
      {safe ? <VerifiedUserOutlined /> : <Block />}
      <Box>
        <Typography component="h2" variant="subtitle1" sx={{ fontWeight: 700 }}>
          {recommendation.headline}
        </Typography>
        <Typography variant="body2">{recommendation.reason}</Typography>
      </Box>
    </Stack>
  );
}
