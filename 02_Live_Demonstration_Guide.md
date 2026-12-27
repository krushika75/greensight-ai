# Checklist #2 — Complete Working Project & Live Demonstration Guide

**Project:** GreenSight AI — Smart Green City and Pollution Management Platform  
**Live Production URL:** https://greensight-ai-one.vercel.app  
**Team Members:**
1. J Krushika (`99240040792`)
2. Balaka Vinay Kumar Reddy (`99240041045`)
3. Malaka Keerthi Reddy (`99240040798`)
4. M Kumar (`99240040823`)

---

## Pre-Demo Readiness Checklist (2 Minutes Before Viva)

- [ ] Open **https://greensight-ai-one.vercel.app** in Chrome/Edge on laptop (and optionally install it on an Android phone via *Install App*).
- [ ] Confirm top-right status pill displays **All-India Live** and navigation shows all 7 tabs (`Home`, `Dashboard`, `Air Map`, `Forecast`, `Green City`, `Insights`, `App`).
- [ ] Optional: keep a local PowerShell terminal ready with `backend` + `frontend` running if evaluators want to see `data/raw/archive (1).zip` historical ingestion live.
- [ ] Keep `https://greensight-ai-one.vercel.app/api/health` open in a background tab to demonstrate the live FastAPI backend.

## Recommended 5–7 Minute Live Demonstration Script

| Step | Time | Route / Action | What to Point Out to Evaluators |
| --- | --- | --- | --- |
| 1 | 0:45 | **Home (`/`)** | Brand identity (deep forest green, fresh lime, navy), dual-path overview, honest dataset banner (never fabricates missing archive rows). |
| 2 | 1:00 | **Dashboard (`/dashboard`)** | All-India 40-anchor KPIs (mean vs. median, hotspot vs. cleanest), severity donut, switch to **Archive** tab to show honest missing-dataset handling and CSV export support. |
| 3 | 1:15 | **Air Map (`/map`)** | OpenStreetMap basemap (zero API key!), color-coded pollution halos & value pills across all 36 States/UTs, filter by **High** / **Elevated**, switch pollutant (`PM2.5` → `NO₂` → `O₃`), click a marker popup showing mask advice & non-AQI note. |
| 4 | 1:30 | **Forecast (`/forecast`)** | First show **Delhi** (curated metro), then type **Ooty** or **Tawang** in live search to prove **any Indian town/village** works via bounds-checked Open-Meteo Geocoding; highlight separate preceding-24h vs. forecast lines, multi-pollutant cards (`CO` in mg/m³, `CO₂` excluded), and tailored precautions. |
| 5 | 1:00 | **Green City (`/green-city`)** | Top-8 polluted priority board, move the interactive pollutant slider (clearly labelled *reference scenario*), check 2 items in the **Daily Green City Checklist** (saved privately in `localStorage`), review the 6 Smart Green City municipal pillars. |
| 6 | 0:45 | **Insights (`/insights`)** | 6-region averages (East/North vs. South), right-skewed mean vs. median, spread ratio, plain-English takeaways. |
| 7 | 0:45 | **App (`/download`) + API** | Click **Install GreenSight AI App** (real W3C PWA install prompt on Android/Desktop), point out honest *"Direct APK will be available soon"* status until `VITE_APK_DOWNLOAD_URL` is configured, and show live JSON at `/api/health`. |

## Viva Questions — Quick Prepared Answers

- **Why is CO separate from CO₂?** CO (carbon monoxide, mg/m³) is a toxic combustion gas; CO₂ (carbon dioxide, ppm) is a greenhouse gas. Our regex guard (`dataset_loader.py`) matches `co2` strictly before `co` so they are never mixed.
- **Why not calculate AQI on Open-Meteo hourly snapshots?** Official CPCB NAQI requires 24-hour (PM/NO₂/SO₂/NH₃) or 8-hour (CO/O₃) rolling averages plus at least three pollutants. Calculating it from incomplete hourly snapshots would misrepresent compliance, so we display physical concentration bands explicitly marked *Not AQI*.
- **How do you prevent ML data leakage?** Strict chronological 80/20 split (never random shuffle), past-only forward-fill (never `bfill`), scaler fitted on training rows only, and automatic comparison against Naive and Seasonal-Naive baselines using MAE and RMSE.
- **How does small-town search work?** Curated 161-city match first, then live Open-Meteo Geocoding filtered to `countryCode=IN` and validated inside India's bounding box (`6.0°–37.5°N`, `68.0°–97.5°E`).
