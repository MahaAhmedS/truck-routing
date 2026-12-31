import CssBaseline from '@mui/material/CssBaseline';
import { ThemeProvider } from '@mui/material/styles';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router';
import { ApiError } from './api/client';
import { PlannerPage } from './pages/PlannerPage';
import { theme } from './theme/theme';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      // Only a dropped connection is worth an automatic retry. Others need the user.
      retry: (count, error) =>
        count < 1 && error instanceof ApiError && error.status === 0,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider theme={theme} defaultMode="system">
        <CssBaseline />
        <BrowserRouter>
          <Routes>
            {/* The same element on both, so the map survives moving between them. */}
            <Route path="/" element={<PlannerPage />} />
            <Route path="/trips/:tripId" element={<PlannerPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </ThemeProvider>
    </QueryClientProvider>
  );
}
