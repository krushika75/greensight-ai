# greensight-ai
csp project
# GreenSight AI

**Smart Green City and Pollution Management Platform**

Live Production App (installable PWA on Android, iPhone, Windows & Mac):  
**https://greensight-ai-one.vercel.app**

---

## Key Features

- **Dual-Path Air Quality Intelligence**
  - **Local Historical Archive Mode:** Upload/place `data/raw/archive (1).zip` (wide or long CPCB/Kaggle CSV schemas, nested folders, station lookup tables). Normalized and cached locally as Apache Parquet using SHA-256 fingerprinting.
  - **All-India Live Model Mode:** Instant access to **161 curated cities across all 28 States and 8 Union Territories**, plus **live Open-Meteo Geocoding** for any Indian town or village (strictly bounds-checked to India) with **Open-Meteo CAMS** hourly atmospheric model forecasts.
- **Pollution-Coded Interactive Air Quality Map:** Leaflet + OpenStreetMap/CARTO Light basemap with dynamic pollution halos, pill value markers, marker clustering, tier filters, XSS-sanitized popups, mask advice, and an unverified-locations list.
- **Forecast & Precautions Page:** Separate historical vs. forecast lines, uncertainty intervals (for archive ML), baseline benchmarking (Ridge Lag Regression vs. Naive & Seasonal-Naive with MAE/RMSE), multi-pollutant snapshot cards, and tailored health precautions.
- **Smart Green City Hub:** Top-8 polluted priority board, interactive reference-scenario pollutant slider, six municipal blueprint pillars, and a private browser-persisted Daily Green City Checklist (8 habits, zero login required).
- **Executive Dashboard & National Insights:** KPI cards, trend and comparison charts, 6-region averages, mean/median/spread-ratio analytics, data-completeness bars, paginated table, and filtered CSV export.
- **Installable Mobile & Desktop App (PWA + Capacitor Ready):** W3C `manifest.webmanifest`, brand icons, safe app-shell Service Worker (`sw.js`, live `/api/*` bypassed), and optional GitHub Release Android APK button via `VITE_APK_DOWNLOAD_URL`.

## Scientific & Data Integrity Rules

- **No invented readings:** Missing pollutants appear explicitly as *"Not available in this dataset."*
- **Historical vs. model clearly labelled:** Archives are never labelled "live data"; CAMS forecasts are explicitly attributed as external atmospheric model estimates (not ground CPCB sensors).
- **Strict chemical separation:** **CO** (carbon monoxide, mg/m³) is kept strictly separate from **CO₂** (carbon dioxide, ppm). **Benzene, Toluene, and Xylene** are labelled as *VOC-related compounds*, never as Total VOC.
- **Honest AQI handling:** Recorded AQI is shown only when present in the dataset. Otherwise, concentration bands with actual physical units are shown and explicitly labelled **not AQI**.
- **Verified coordinates only:** Exact station coordinates when provided; otherwise verified local city coordinates clearly labelled as city-level fallback. Foreign coordinates outside India are rejected in All-India mode.
- **Leak-free forecasting:** Strict chronological 80/20 train/validation split (no random shuffle, no backward-fill leakage), quality gates for short/sparse/flat series, and honest baseline comparison.

## Project Structure

```text
project csp/
├── backend/
│   ├── requirements.txt
│   └── app/
│       ├── main.py                      # FastAPI app & all 20 REST endpoints
│       ├── config.py                    # Pollutant registry, units, scale stops
│       ├── data/
│       │   └── indian_cities_coords.json  # 161 curated cities across 36 States/UTs
│       └── services/
│           ├── dataset_loader.py        # ZIP inspection, normalization, Parquet cache
│           ├── analytics.py             # Filters, KPIs, map, insights, CSV export
│           ├── forecasting.py           # Chronological ML vs. baselines
│           ├── all_india_forecast.py    # 161 cities, live geocoding, 40-city map & insights
│           └── precautions.py           # 6 health tiers, 13 pollutants, 6 pillars, checklist
├── frontend/
│   ├── package.json
│   ├── vite.config.ts                   # Vendor chunk splitting (zero >500 kB warnings)
│   ├── capacitor.config.ts              # Ready for future Android APK packaging
│   ├── .env.example
│   ├── public/
│   │   ├── manifest.webmanifest         # W3C PWA manifest & shortcuts
│   │   ├── sw.js                        # Safe app-shell service worker
│   │   └── icons/                       # icon-192.png, icon-512.png, icon.svg
│   └── src/
│       ├── api.ts
│       ├── types.ts
│       ├── components/                  # AppShell, DatasetStatusBanner, ApkDownloadCard, PrecautionsPanel
│       └── pages/                       # Landing, Dashboard, Air Map, Forecast, Green City, Insights, Download
├── data/
│   ├── raw/                             # Optional `archive (1).zip` (kept unchanged)
│   └── cache/                           # Auto-generated Parquet cache & metadata.json
├── submission_evidence/                 # Verification tests, API evidence, demo & deployment docs
├── vercel.json                          # Atomic Vite + FastAPI Vercel Services deployment
├── .env.example
├── .gitignore
└── .vercelignore
```

## 1. Local Setup (Windows PowerShell)

### Backend (FastAPI on `http://localhost:8000`)

```powershell
# From the project root folder
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt

cd backend
uvicorn app.main:app --reload --port 8000
```

Interactive Swagger docs: `http://localhost:8000/docs`

*(If PowerShell blocks script activation, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`.)*

### Frontend (Vite on `http://localhost:5173`)

Open a **second** PowerShell terminal in the project root:

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

### Optional Historical Dataset Archive

Place your Indian air-pollution archive (unmodified) at:

```text
data\raw\archive (1).zip
```

Then click **Reload** in the top bar (or send `POST /api/dataset/reload`). All-India Live Model mode works immediately even without the local ZIP.

## 2. Production Build & Vercel Deployment

```powershell
# Type-check & build frontend (zero warnings)
cd frontend
npx tsc -b --force
npm run build

# Deploy atomically (Vite frontend + FastAPI backend via vercel.json)
cd ..
npx vercel --prod --yes
```

### Android APK Download Button Configuration

Edit `frontend\.env` to enable a direct GitHub Release APK link:

```env
VITE_API_BASE_URL=http://localhost:8000
VITE_APK_DOWNLOAD_URL=https://github.com/YOUR_ORG/YOUR_REPO/releases/download/v1.0.0/greensight-ai.apk
```

When unset, the interface honestly displays **"Direct APK will be available soon"** while offering instant browser PWA installation on Android, iPhone, Windows, and Mac.

## 3. Complete FastAPI Endpoint Reference (20 Endpoints)

| # | Method | Endpoint | Description |
| --- | --- | --- | --- |
| 1 | `GET` | `/api/health` | API and dataset status |
| 2 | `GET` | `/api/dataset/metadata` | Archive inspection, views, available/missing pollutants |
| 3 | `POST` | `/api/dataset/reload` | Re-scan `data/raw/` and rebuild Parquet cache |
| 4 | `GET` | `/api/filters` | Cascading states, cities, stations, date bounds, pollutants |
| 5 | `GET` | `/api/summary` | Filtered KPIs, pollutant statistics, completeness matrix |
| 6 | `GET` | `/api/timeseries` | Aggregated historical time-series (missing periods omitted) |
| 7 | `GET` | `/api/comparisons` | Ranked city, state, or station comparisons |
| 8 | `GET` | `/api/records` | Paginated filtered records table |
| 9 | `GET` | `/api/map` | Archive map markers (`station_exact` vs `city_fallback`), unmapped list |
| 10 | `GET` | `/api/insights` | Historical extremes, YoY changes, VOC-related compound summary |
| 11 | `GET` | `/api/forecast/options` | Archive locations, pollutants, and interval-matched horizons |
| 12 | `GET` | `/api/forecast` | Chronological ML forecast, baseline comparison, MAE/RMSE, bands |
| 13 | `GET` | `/api/precautions` | Reference-scenario health precautions, sources & city actions |
| 14 | `GET` | `/api/green-city` | 6 Smart Green City pillars, 8 checklist items & pollutant scales |
| 15 | `GET` | `/api/india/locations` | 161 curated cities across 36 States/UTs & model pollutants |
| 16 | `GET` | `/api/india/search` | Merged curated + live Open-Meteo IN geocoding search |
| 17 | `GET` | `/api/india/map` | 40 anchor-city pollution map, tier counts & mask advice |
| 18 | `GET` | `/api/india/insights` | 6-region averages, mean/median, spread ratio & takeaways |
| 19 | `GET` | `/api/india/forecast` | 20-city composite or single-location CAMS forecast + precautions |
| 20 | `GET` | `/api/export/csv` | Streaming CSV export of currently filtered records |

## 4. Future Android Packaging (Capacitor)

```powershell
cd frontend
npm install @capacitor/core @capacitor/cli @capacitor/android
npm run build
npx cap add android
npx cap sync android
npx cap open android
```

Update `VITE_API_BASE_URL` in `frontend\.env` to your deployed FastAPI server URL (`https://greensight-ai-one.vercel.app`) before packaging.
