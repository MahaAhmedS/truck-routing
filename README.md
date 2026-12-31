# Weather-Aware Truck Routing

Helps a truck driver choose the safest of three routes using weather, load weight and travel time.

Enter an origin, destination, departure time and load. The app finds truck routes, checks the forecast at every checkpoint for the time the truck will be there, and recommends a route with the reason. It also says whether leaving later would be safer. A heatmap shows the weather along the trip for the 48 hours after departure.

**Stack:** React, TypeScript, Material UI, MapLibre · Django, Django REST Framework · TomTom (routes and places) · Open-Meteo (weather)

**Live site:** https://truck-routing-production.up.railway.app

## Run it locally

You need Python 3.11+, Node.js 22.12+ and a free [TomTom API key](https://my.tomtom.com/keys).

**Terminal 1: backend**

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
[ -f .env ] || cp .env.example .env    # then add your TOMTOM_API_KEY
python manage.py migrate
python manage.py check_providers       # tests TomTom and Open-Meteo for real
python manage.py runserver
```

**Terminal 2: frontend**

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. API docs are at http://localhost:8000/api/docs/.

**Without a key or internet:** run `python -m tools.stub_providers` in a third terminal, and set `TOMTOM_API_KEY=stub`, `TOMTOM_BASE_URL=http://127.0.0.1:9000` and `OPEN_METEO_BASE_URL=http://127.0.0.1:9000` in `backend/.env`. Routes and the storm are then invented.

## How it decides

Each checkpoint takes the worst of wind, rain and snow, using the brief's thresholds, and then the load rules. Routes are ranked by:

1. No Travel miles (any such route ranks below every route without them)
2. Fewest Severe miles
3. Fewest High miles
4. Lowest average risk
5. Shortest travel time

The last two are balanced: average risks within 0.25 of the lowest (on the 1–5 scale) count as equal, and the fastest of those routes wins. Severe and High miles always come first, however long the safer route takes.

If every route has No Travel conditions, the app says so and recommends none.

### Best time to leave

This goes beyond the brief: a driver also needs to know whether to wait. The app rates every route again for departures every 3 hours, up to 24 hours later, and shows the best route for each.

It starts from the planned time and moves on only when a later departure is **clearly** safer than the best so far:

- a trip with No Travel conditions becomes safe, or
- Severe miles, or Severe and High miles together, fall by at least 10, or
- danger is no worse and average risk falls by more than 0.25.

So it never suggests waiting hours to avoid a mile or two. It uses the forecasts already fetched and the drive times of the planned departure. **Plan for this time** then asks TomTom for routes with that time's traffic.

### Where the brief left room

| Question | Decision |
|---|---|
| A value on a shared boundary, such as 0.25 in/hr | Takes the higher level. Exactly 1.00 rain or 3.0 snow stays Severe, because No Travel is written as "more than". |
| Decimals between bands, such as 34.5 mph | Readings are rounded once to the brief's own precision (whole mph, 0.01 in rain, 0.1 in snow) before rating. 34.5 becomes 35, which is High. The number shown is always the number rated. |
| Sustained wind or gusts | Sustained wind sets the level. Gusts are shown. |
| Miles at a risk level | Each checkpoint covers the road halfway to its neighbours, so miles add up to the route |
| Average risk against travel time | The brief asks for a balance but lists average risk first. Followed to the letter, a live Los Angeles to Las Vegas trip was sent 3 h 48 min further to avoid 25 Moderate miles. A gap of 0.25 means a quarter of the route is one level worse, which is where a detour starts to make sense. |
| Small differences in miles | Severe and High miles are compared whole, so a fraction of a mile can't decide |
| Missing forecast | Shown as "No forecast" and ranked as Severe, never as safe |
| Slider start | Hour 0 is departure |
| Rain | Open-Meteo's `rain` plus `showers`. `rain` alone leaves out thunderstorms. |
| Truck weight | Load plus an assumed 35,000 lb empty truck |
| Truck speed | Capped at 65 mph, because TomTom's own times average close to 70 |
| Which three routes | The fastest three that differ. If TomTom's own choices are much slower than the best, the app also looks either side of the direct line. |
| Pointless detours | Dropped: leaving the fastest route and rejoining it may take at most twice as long as staying on it |

## Structure

```
backend/trips/
  domain/      Risk, checkpoint, ranking, departure and corridor rules. Pure Python, no Django.
  providers/   TomTom and Open-Meteo clients
  services/    Use cases: plan a trip, analyse it, compare departures, build the heatmap
  api/         HTTP layer
frontend/src/
  api/         Server requests and types
  features/    trip-form, routes, departures, checkpoints, heatmap, map
  pages/  layout/  theme/  lib/
```

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/places?q=` | Place suggestions |
| `POST /api/v1/trips` | Find and save routes |
| `GET /api/v1/trips/{id}/analysis?interval=10\|25\|50` | Checkpoints, risk, recommendation |
| `GET /api/v1/trips/{id}/departures?interval=10\|25\|50` | Risk when leaving up to 24 hours later |
| `GET /api/v1/trips/{id}/heatmap` | Corridor weather for hours 0–48 |

### Performance

- All 49 heatmap hours load once. Moving the slider repaints a small canvas on the map: no requests and no page re-render.
- MapLibre's built-in heatmap shows point density, so closely spaced samples would look like worse weather. This one interpolates actual values.
- Open-Meteo allows 600 places a minute. The heatmap reuses the checkpoints' forecasts and adds at most 60 points, so a typical trip needs about 200.
- Forecasts are fetched as whole days on a shared 0.1° grid and cached for 30 minutes. Changing the departure time or load, or comparing later departures, usually needs no new lookups.
- If the limit is still reached, forecasts already received are kept and the page continues by itself.

## Tests

| Where | Command |
|---|---|
| `backend/` | `pytest`, `ruff check .` |
| `frontend/` | `npm test`, `npm run lint` |
| `frontend/` | `npm run test:e2e` (first run `npx playwright install chromium`) |

End-to-end tests run the real app against stub providers. CI runs everything on each pull request and push to `main`.

## Deploy

The `Dockerfile` builds one service: Django serves the API and the built frontend.

**On Railway** (used for the live site; the trial needs no card):

1. Create a project from this repository. Railway finds the `Dockerfile` by itself.
2. Under **Variables**, add `DJANGO_SECRET_KEY`, `TOMTOM_API_KEY` and `DJANGO_ALLOWED_HOSTS=.up.railway.app`, then deploy.
3. Under **Settings > Networking**, generate a domain for port 8080.

**On Render:** choose **New > Blueprint** and pick this repository. `render.yaml` sets everything except your TomTom key. Render asks for a card, even on its free plan.

**On any other Docker host**, set:

| Variable | Value |
|---|---|
| `DJANGO_SECRET_KEY` | A long random string |
| `DJANGO_ALLOWED_HOSTS` | Your domain, such as `myapp.example.com` |
| `TOMTOM_API_KEY` | Your key |
| `DATABASE_URL` | Optional PostgreSQL URL. Without it, trips are kept in a local SQLite file and disappear when the service restarts. |

Trips only last 24 hours, so SQLite is enough for a demo. Use PostgreSQL if shared links must survive restarts.

Health check path: `/api/v1/health`. Keep it to one instance, because the cache and request limits live in memory. Add Redis before scaling out.

## Limits

- Contiguous United States only, with departures up to 10 days ahead.
- Arrival times assume nonstop driving, without the rest breaks drivers must take.
- Weather is read within about 5 miles of each checkpoint, which is close to the forecast models' own detail.
- Ten-mile checks work for trips up to roughly 1,300 miles. Beyond that the app offers 25.
- If TomTom has fewer than three distinct routes even after trying detours, the app shows what exists.
- TomTom's free search allowance is small (2,500 a month when checked in December 2026), so suggestions are delayed while typing and cached for a day.
- Open-Meteo's free plan is for non-commercial use, and shared hosting addresses may be limited sooner.
- Trips expire after 24 hours. There are no accounts: anyone with a trip's link can open it.

## Credits

Weather by [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). Maps by [OpenFreeMap](https://openfreemap.org/), © OpenMapTiles, data from OpenStreetMap. Routes and search by TomTom.
