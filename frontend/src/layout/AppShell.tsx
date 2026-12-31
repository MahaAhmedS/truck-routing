import KeyboardArrowDown from '@mui/icons-material/KeyboardArrowDown';
import KeyboardArrowUp from '@mui/icons-material/KeyboardArrowUp';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Paper from '@mui/material/Paper';
import { useState, type ReactNode } from 'react';

/** Phones held sideways are too short to share, so there the page scrolls instead. */
const SHORT_SCREEN = '@media (max-width: 899.95px) and (max-height: 500px)';

interface AppShellProps {
  panel: ReactNode;
  map: ReactNode;
  /** Floats over the map on desktop and sits between map and panel on phones. */
  mapControls?: ReactNode;
  /** Give the map more room on phones. Set as soon as a trip is opened, so nothing jumps later. */
  mapFirst: boolean;
}

export function AppShell({ panel, map, mapControls, mapFirst }: AppShellProps) {
  const [mapFocused, setMapFocused] = useState(false);
  return (
    <Box
      sx={{
        height: '100dvh',
        display: 'flex',
        flexDirection: { xs: 'column', md: 'row-reverse' },
        [SHORT_SCREEN]: { height: 'auto' },
      }}
    >
      <Box
        sx={{
          flex: 1,
          minWidth: 0,
          minHeight: 0,
          position: 'relative',
          display: 'flex',
          flexDirection: 'column',
        }}
      >
        {/* Isolated, so labels on the map can never cover the controls. */}
        <Box
          sx={{
            position: 'relative',
            flex: 1,
            minHeight: 0,
            isolation: 'isolate',
            [SHORT_SCREEN]: { flex: 'none', height: '80dvh' },
          }}
        >
          {map}
        </Box>
        {mapControls && (
          <Box
            sx={{
              position: { md: 'absolute' },
              left: { md: 16 },
              right: { md: 16 },
              bottom: { md: 32 },
              maxWidth: { md: 720 },
              mx: { md: 'auto' },
            }}
          >
            {mapControls}
          </Box>
        )}
      </Box>
      <Paper
        component="main"
        square
        elevation={0}
        sx={{
          width: { md: 400 },
          flexShrink: 0,
          height: { xs: mapFocused ? 44 : mapFirst ? '42dvh' : '68dvh', md: 'auto' },
          overflowY: { xs: mapFocused ? 'hidden' : 'auto', md: 'auto' },
          borderColor: 'divider',
          borderStyle: 'solid',
          borderWidth: { xs: '1px 0 0', md: '0 1px 0 0' },
          [SHORT_SCREEN]: { height: 'auto', overflowY: 'visible' },
        }}
      >
        <Button
          fullWidth
          color="inherit"
          aria-expanded={!mapFocused}
          onClick={() => setMapFocused(!mapFocused)}
          startIcon={mapFocused ? <KeyboardArrowUp /> : <KeyboardArrowDown />}
          sx={{
            display: { md: 'none' },
            height: 44,
            borderRadius: 0,
            position: 'sticky',
            top: 0,
            zIndex: 2,
            bgcolor: 'background.paper',
            [SHORT_SCREEN]: { display: 'none' },
          }}
        >
          {mapFocused ? 'Show details' : 'Show more map'}
        </Button>
        <Box
          sx={{
            visibility: { xs: mapFocused ? 'hidden' : 'visible', md: 'visible' },
            [SHORT_SCREEN]: { visibility: 'visible' },
          }}
        >
          {panel}
        </Box>
      </Paper>
    </Box>
  );
}
