import { defineConfig, devices } from '@playwright/test';

const PROVIDERS = 'http://127.0.0.1:9000';
const PYTHON = process.env.PYTHON ?? '.venv/bin/python';

/** Runs the real backend and frontend. Only TomTom, Open-Meteo and the map tiles are faked. */
export default defineConfig({
  testDir: 'e2e',
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  use: {
    baseURL: 'http://127.0.0.1:5174',
    trace: 'retain-on-failure',
    // Not a US time zone, so mistakes with local times show up.
    timezoneId: 'Asia/Karachi',
    launchOptions: {
      executablePath: process.env.CHROMIUM_PATH,
      args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader'],
    },
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] } },
    { name: 'phone', use: { ...devices['Pixel 7'] }, grep: /@phone/ },
  ],
  webServer: [
    {
      command: `${PYTHON} -m tools.stub_providers`,
      cwd: '../backend',
      url: `${PROVIDERS}/search/2/search/omaha.json`,
    },
    {
      command: `${PYTHON} manage.py migrate && ${PYTHON} manage.py runserver 8001 --noreload`,
      cwd: '../backend',
      url: 'http://127.0.0.1:8001/api/v1/health',
      env: {
        DJANGO_DEBUG: 'true',
        DJANGO_ALLOWED_HOSTS: '127.0.0.1',
        DATABASE_URL: 'sqlite:////tmp/truck-routing-e2e.sqlite3',
        TOMTOM_API_KEY: 'stub',
        TOMTOM_BASE_URL: PROVIDERS,
        OPEN_METEO_BASE_URL: PROVIDERS,
      },
    },
    {
      command: 'npm run dev -- --port 5174 --strictPort --host 127.0.0.1',
      url: 'http://127.0.0.1:5174',
      env: { API_PROXY_TARGET: 'http://127.0.0.1:8001' },
    },
  ],
});
