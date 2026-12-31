import Paper from '@mui/material/Paper';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import { Popup } from 'maplibre-gl';
import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import type { Checkpoint } from '../../api/types';
import { formatTime } from '../../lib/format';
import { describeCause, describeWeather } from '../checkpoints/describe';
import { RiskChip } from '../routes/RiskChip';
import type { ReadyMap } from './useMap';

interface CheckpointPopupProps {
  ready: ReadyMap;
  checkpoint: Checkpoint;
  onClose: () => void;
}

export function CheckpointPopup({ ready, checkpoint, onClose }: CheckpointPopupProps) {
  const [container] = useState(() => document.createElement('div'));
  const { longitude, latitude } = checkpoint;

  useEffect(() => {
    const popup = new Popup({ closeButton: false, offset: 12, maxWidth: '280px' })
      .setLngLat([longitude, latitude])
      .setDOMContent(container)
      .addTo(ready.map);
    popup.on('close', onClose);
    return () => {
      popup.off('close', onClose);
      popup.remove();
    };
  }, [ready, container, longitude, latitude, onClose]);

  const cause = describeCause(checkpoint);
  return createPortal(
    <Paper elevation={6} sx={{ p: 1.5 }}>
      <Stack direction="row" sx={{ alignItems: 'center', gap: 1.5, mb: 0.5 }}>
        <Typography component="div" variant="subtitle2" sx={{ flex: 1 }}>
          Mile {Math.round(checkpoint.mile)}
        </Typography>
        <RiskChip level={checkpoint.level} />
      </Stack>
      <Typography variant="body2">
        ETA {formatTime(checkpoint.eta, checkpoint.timezone)}
      </Typography>
      <Typography variant="body2">{describeWeather(checkpoint)}</Typography>
      {cause && (
        <Typography variant="body2" color="text.secondary">
          {cause}
        </Typography>
      )}
    </Paper>,
    container,
  );
}
