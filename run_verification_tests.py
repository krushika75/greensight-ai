"""Reproducible verification suite for GreenSight AI.

Runs:
  1) 12 unit/service integrity & ML quality-gate tests against backend modules
     (uses temporary ZIP archives in Python's tempdir — never modifies data/raw/).
  2) All 20 FastAPI endpoint checks + 7 SPA route checks + 5 PWA asset checks
     against the live deployed Vercel URL (https://greensight-ai-one.vercel.app).

Saves timestamped JSON results to submission_evidence/test_results.json and
real API sample payloads to submission_evidence/api_samples.json.
"""

from __future__ import annotations

import io
import json
import math
import os
import re
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import requests

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
OUT_DIR = Path(__file__).resolve().parent
LIVE_BASE = "https://greensight-ai-one.vercel.app"

sys.path.insert(0, str(BACKEND_DIR))

from app.services import dataset_loader as dl  # noqa: E402
from app.services.all_india_forecast import is_valid_india_coord  # noqa: E402
from app.services.analytics import get_map_data  # noqa: E402
from app.services.forecasting import generate_forecast  # noqa: E402
from app.services.precautions import get_green_city_hub, get_precautions  # noqa: E402


def _make_synthetic_zip(path: Path) -> None:
    """Create a realistic 120-day multi-city test archive with edge cases."""
    start = datetime(2025, 1, 1)
    rng = np.random.default_rng(42)

    # 1) city_day.csv: Alpha (120d seasonal), ShortCity (10d), FlatCity (constant), UnknownCity
    city_rows = ["City,State,Date,PM2.5,PM10,NO2,CO,Benzene,Toluene,Xylene,AQI"]
    for i in range(120):
        d = (start + timedelta(days=i)).strftime("%Y-%m-%d")
        pm25 = 65.0 + 25.0 * math.sin(2 * math.pi * i / 7.0) + float(rng.normal(0, 6.0))
        pm25 = max(10.0, round(pm25, 2))
        city_rows.append(
            f"Delhi,Delhi,{d},{pm25},{round(pm25*1.45,2)},{round(30+10*math.cos(i/7),2)},"
            f"{round(0.8+0.2*math.sin(i/7),2)},{round(2.1+0.4*math.sin(i/5),2)},"
            f"{round(6.5+1.1*math.cos(i/5),2)},{round(1.9+0.3*math.sin(i/3),2)},{round(pm25*1.9,1)}"
        )
        city_rows.append(
            f"FlatCity,TestState,{d},50.0,80.0,20.0,0.5,1.0,2.0,1.0,90.0"
        )
        if i < 10:
            city_rows.append(
                f"ShortCity,TestState,{d},{round(40+i*2,2)},70.0,18.0,0.4,1.2,2.4,0.9,85.0"
            )
        if i < 5:
            city_rows.append(
                f"UnknownCityNoCoords,Nowhere,{d},42.0,68.0,15.0,0.6,1.1,2.2,0.8,80.0"
            )

    # 2) stations.csv metadata lookup
    station_rows = [
        "StationId,StationName,City,State,Latitude,Longitude",
        "DL001,Test Delhi Station,Delhi,Delhi,28.6139,77.2090",
        "BAD01,Null Island Station,BadCity,TestState,0.0,0.0",
    ]

    # 3) Long-format CPCB CSV with null State/Station values
    long_rows = ["last_update,city,pollutant_id,pollutant_avg"]
    for i in range(40):
        d = (start + timedelta(days=i)).strftime("%Y-%m-%d")
        long_rows.append(f"{d},Chennai,PM2.5,{round(28 + 5*math.sin(i/4), 2)}")

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("nested/city_day.csv", "\n".join(city_rows))
        zf.writestr("nested/stations.csv", "\n".join(station_rows))
        zf.writestr("nested/cpcb_long.csv", "\n".join(long_rows))


def run_unit_tests() -> list[dict]:
    results: list[dict] = []

    def record(tc_id: str, component: str, scenario: str, expected: str, actual: str, passed: bool) -> None:
        results.append({
            "id": tc_id,
            "category": "unit",
            "component": component,
            "scenario": scenario,
            "expected": expected,
            "actual": actual,
            "status": "PASS" if passed else "FAIL",
        })

    # TC-01: Missing archive
    orig_zip = dl.DEFAULT_ZIP_PATH
    orig_raw = dl.RAW_DIR
    orig_cache = dl.CACHE_DIR
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        empty_raw = tmp / "raw"
        empty_raw.mkdir()
        tmp_cache = tmp / "cache"
        tmp_cache.mkdir()
        try:
            dl.DEFAULT_ZIP_PATH = empty_raw / "archive (1).zip"
            dl.RAW_DIR = empty_raw
            dl.CACHE_DIR = tmp_cache
            s = dl.DatasetStore()
            s.ensure_loaded(force_reload=True)
            ok = s.status == "missing_dataset" and s.metadata.get("total_records", 0) == 0
            record("TC-01", "dataset_loader.py", "Empty data/raw/ folder",
                   "status=missing_dataset, 0 records",
                   f"status={s.status}, total_records={s.metadata.get('total_records', 0)}", ok)

            # TC-02: Corrupt archive
            corrupt = empty_raw / "archive (1).zip"
            corrupt.write_text("NOT A VALID ZIP ARCHIVE", encoding="utf-8")
            s2 = dl.DatasetStore()
            s2.ensure_loaded(force_reload=True)
            ok2 = s2.status == "unreadable_dataset"
            record("TC-02", "dataset_loader.py", "Corrupt non-ZIP file renamed .zip",
                   "status=unreadable_dataset, graceful error",
                   f"status={s2.status}", ok2)

            # Build real synthetic ZIP for TC-03..TC-09
            synth = empty_raw / "archive (1).zip"
            _make_synthetic_zip(synth)
            orig_global_store = dl.store
            s3 = dl.DatasetStore()
            s3.ensure_loaded(force_reload=True)

            # TC-03: Long-format pivot keeps null-state/station rows
            long_found = [
                (vid, df) for vid, df in s3.frames.items()
                if "chennai" in " ".join(df["city"].dropna().astype(str).str.lower().unique())
            ]
            chennai_rows = sum(
                int((df["city"].astype(str).str.lower() == "chennai").sum())
                for _, df in long_found
            )
            record("TC-03", "dataset_loader.py", "40 long-format CPCB rows with null state/station",
                   "All 40 valid rows preserved",
                   f"{chennai_rows} rows preserved across {len(long_found)} view(s)", chennai_rows == 40)

            # TC-04: Chemical separation CO != CO2, BTX marked VOC-related
            keys = {p["key"] for p in s3.metadata.get("available_pollutants", [])}
            missing_keys = {p["key"] for p in s3.metadata.get("missing_pollutants", [])}
            btx_notes = [
                p["note"].lower() for p in s3.metadata.get("available_pollutants", [])
                if p["key"] in ("benzene", "toluene", "xylene")
            ]
            ok4 = (
                "co" in keys
                and "co2" in missing_keys
                and all("voc-related" in n or "not total voc" in n for n in btx_notes)
                and dl._match_pollutant_key("CO2 (ppm)") == "co2"
                and dl._match_pollutant_key("CO (mg/m3)") == "co"
            )
            record("TC-04", "dataset_loader.py", "CO vs CO2 guard & BTX VOC-related notes",
                   "CO present, CO2 missing, BTX != Total VOC",
                   f"co={'co' in keys}, co2_missing={'co2' in missing_keys}, btx_notes={len(btx_notes)}", ok4)

            # TC-05: Coordinate bounds & null-island rejection
            st_df = s3._normalize_station_lookup(
                dl.pd.read_csv(io.StringIO("StationId,StationName,City,State,Latitude,Longitude\nDL001,D,Delhi,Delhi,28.61,77.21\nBAD01,B,Bad,Test,0.0,0.0"))
            )
            bad_row = st_df[st_df["station_id"] == "BAD01"]
            bad_lat_null = bad_row["latitude"].isna().all() if not bad_row.empty else True
            # Verify unknown city goes to unmapped_cities
            dl.store = s3
            city_view = next(v["id"] for v in s3.metadata["views"] if "city" in v["id"])
            mres = get_map_data(view_id=city_view, pollutant="pm25")
            unmapped_names = [u["name"] for u in mres.get("unmapped_cities", [])]
            dl.store = orig_global_store
            ok5 = bad_lat_null and any("UnknownCityNoCoords" in x for x in unmapped_names)
            record("TC-05", "dataset_loader.py / analytics.py", "Null-island (0,0) & unknown city guard",
                   "(0,0) rejected; UnknownCityNoCoords unmapped",
                   f"bad_lat_null={bad_lat_null}, unmapped={unmapped_names}", ok5)

            # TC-06: SHA-256 Parquet cache hit
            s3_reload = dl.DatasetStore()
            s3_reload.ensure_loaded(force_reload=False)
            ok6 = s3_reload.status == "ready" and "cache" in s3_reload.message.lower()
            record("TC-06", "dataset_loader.py", "Reload unchanged ZIP hits SHA-256 Parquet cache",
                   "Loaded from local Parquet cache",
                   f"message='{s3_reload.message}', fp={s3_reload.fingerprint}", ok6)

            # Swap store cleanly for forecasting tests
            dl.store = s3
            # Also patch store inside forecasting module
            import app.services.forecasting as fc_mod
            orig_fc_store = fc_mod.store
            fc_mod.store = s3
            try:
                # TC-07: Short history gate
                f_short = generate_forecast(view_id=city_view, location_type="city", location="ShortCity", pollutant="pm25", horizon=7)
                ok7 = (f_short.get("available") is False)
                record("TC-07", "forecasting.py", "ShortCity (10 daily rows < 30 min)",
                       "available=False with clear reason",
                       f"available={f_short.get('available')}, reason='{str(f_short.get('reason',''))[:80]}'", ok7)

                # TC-08: Flat series gate
                f_flat = generate_forecast(view_id=city_view, location_type="city", location="FlatCity", pollutant="pm25", horizon=7)
                ok8 = (f_flat.get("available") is False)
                record("TC-08", "forecasting.py", "FlatCity (constant PM2.5 = 50.0, std=0)",
                       "available=False with clear reason",
                       f"available={f_flat.get('available')}, reason='{str(f_flat.get('reason',''))[:80]}'", ok8)

                # TC-09: 120-day seasonal benchmark Ridge vs baselines
                f_ok = generate_forecast(view_id=city_view, location_type="city", location="Delhi", pollutant="pm25", horizon=14)
                sel_raw = f_ok.get("selected_model")
                winner_label = (sel_raw.get("label") or sel_raw.get("name") or sel_raw.get("key") or str(sel_raw)) if isinstance(sel_raw, dict) else str(sel_raw or "")
                metrics_raw = f_ok.get("metrics") or []
                metrics_summary = [(m.get("model") or m.get("label") or m.get("name"), m.get("mae"), m.get("rmse")) for m in metrics_raw] if isinstance(metrics_raw, list) else metrics_raw
                ok9 = bool(f_ok.get("available")) and "ridge" in winner_label.lower()
                record("TC-09", "forecasting.py", "120-day seasonal PM2.5 chronological 80/20 split",
                       "Ridge beats Naive & Seasonal-Naive",
                       f"winner='{winner_label}', metrics={metrics_summary}", ok9)
            finally:
                fc_mod.store = orig_fc_store
                dl.store = orig_global_store

        finally:
            dl.DEFAULT_ZIP_PATH = orig_zip
            dl.RAW_DIR = orig_raw
            dl.CACHE_DIR = orig_cache

    # TC-10: Precautions classifier & Green City hub structure
    pr_high = get_precautions("pm25", 160.0)
    hub = get_green_city_hub()
    ok10 = pr_high["tier_index"] == 4 and len(hub["pillars"]) == 6 and len(hub["checklist_items"]) == 8
    record("TC-10", "precautions.py", "PM2.5=160 classification & Green City hub",
           "Tier 4 (High), 6 pillars, 8 checklist items",
           f"tier={pr_high['tier_index']} ({pr_high['tier_label']}), pillars={len(hub['pillars'])}, checklist={len(hub['checklist_items'])}", ok10)

    # TC-11: India coordinate bounds guard
    ok11 = is_valid_india_coord(28.6139, 77.2090) and is_valid_india_coord(27.5742, 91.7950) and (not is_valid_india_coord(51.5074, -0.1278))
    record("TC-11", "all_india_forecast.py", "India bounds guard (Delhi, Tawang vs London)",
           "Delhi=True, Tawang=True, London=False",
           f"Delhi={is_valid_india_coord(28.6139, 77.2090)}, Tawang={is_valid_india_coord(27.5742, 91.7950)}, London={is_valid_india_coord(51.5074, -0.1278)}", ok11)

    # TC-12: Static source check for Leaflet popup XSS sanitizer escapeHtml()
    map_tsx = (REPO_ROOT / "frontend/src/pages/MapPage.tsx").read_text(encoding="utf-8")
    has_escape = "function escapeHtml" in map_tsx and map_tsx.count("escapeHtml(") >= 4
    record("TC-12", "MapPage.tsx", "Static audit for popup HTML XSS escaping",
           "escapeHtml() defined & invoked in popups",
           f"defined={'function escapeHtml' in map_tsx}, invocations={map_tsx.count('escapeHtml(')}", has_escape)

    return results


def run_live_checks() -> tuple[list[dict], dict]:
    checks: list[dict] = []
    samples: dict = {}

    def probe(cid: str, cat: str, label: str, method: str, path: str, expect_json: bool = False, save_key: str | None = None):
        url = LIVE_BASE + path
        t0 = time.perf_counter()
        try:
            r = requests.request(method, url, timeout=30)
            ms = round((time.perf_counter() - t0) * 1000, 1)
            ok = (200 <= r.status_code < 300)
            detail = f"HTTP {r.status_code} ({ms} ms, {len(r.content)} B)"
            if expect_json and ok:
                data = r.json()
                if save_key:
                    samples[save_key] = data
                if isinstance(data, dict):
                    st = data.get("status", "")
                    detail += f" | status='{st}'"
            checks.append({
                "id": cid,
                "category": cat,
                "target": label,
                "path": path,
                "http_status": r.status_code,
                "latency_ms": ms,
                "bytes": len(r.content),
                "detail": detail,
                "status": "PASS" if ok else "FAIL",
            })
        except Exception as exc:
            ms = round((time.perf_counter() - t0) * 1000, 1)
            checks.append({
                "id": cid,
                "category": cat,
                "target": label,
                "path": path,
                "http_status": None,
                "latency_ms": ms,
                "bytes": 0,
                "detail": f"ERROR: {exc}",
                "status": "FAIL",
            })

    # 7 SPA routes
    for i, route in enumerate(["/", "/dashboard", "/map", "/forecast", "/green-city", "/insights", "/download"], 1):
        probe(f"UI-0{i}", "spa_route", f"Route {route}", "GET", route)

    # 5 PWA assets
    for i, asset in enumerate(["/manifest.webmanifest", "/sw.js", "/icons/icon-192.png", "/icons/icon-512.png", "/icons/icon.svg"], 1):
        probe(f"PWA-0{i}", "pwa_asset", f"PWA {asset}", "GET", asset)

    # All 20 FastAPI endpoints
    api_specs = [
        ("EP-01", "GET", "/api/health", True, "health"),
        ("EP-02", "GET", "/api/dataset/metadata", True, "metadata"),
        ("EP-03", "POST", "/api/dataset/reload", True, None),
        ("EP-04", "GET", "/api/filters", True, None),
        ("EP-05", "GET", "/api/summary", True, None),
        ("EP-06", "GET", "/api/timeseries", True, None),
        ("EP-07", "GET", "/api/comparisons", True, None),
        ("EP-08", "GET", "/api/records", True, None),
        ("EP-09", "GET", "/api/map", True, None),
        ("EP-10", "GET", "/api/insights", True, None),
        ("EP-11", "GET", "/api/forecast/options", True, None),
        ("EP-12", "GET", "/api/forecast?location=Delhi&pollutant=pm25", True, None),
        ("EP-13", "GET", "/api/precautions?pollutant=pm25&value=95", True, "precautions"),
        ("EP-14", "GET", "/api/green-city", True, "green_city"),
        ("EP-15", "GET", "/api/india/locations", True, "india_locations"),
        ("EP-16", "GET", "/api/india/search?q=Ooty", True, "india_search_ooty"),
        ("EP-17", "GET", "/api/india/map?pollutant=pm25&horizon=24", True, "india_map_summary"),
        ("EP-18", "GET", "/api/india/insights?pollutant=pm25&horizon=24", True, "india_insights_summary"),
        ("EP-19", "GET", "/api/india/forecast?location=Delhi&pollutant=pm25&horizon=24", True, "india_forecast_delhi"),
        ("EP-20", "GET", "/api/export/csv", False, None),
    ]
    for cid, method, path, is_json, skey in api_specs:
        probe(cid, "api_endpoint", f"{method} {path.split('?')[0]}", method, path, expect_json=is_json, save_key=skey)

    # Trim oversized sample payloads for clean documentation
    if "india_map_summary" in samples:
        m = samples["india_map_summary"]
        samples["india_map_summary"] = {
            "status": m.get("status"),
            "source": m.get("source"),
            "marker_count": m.get("marker_count"),
            "tier_counts": m.get("tier_counts"),
            "sample_marker": m.get("markers", [{}])[0] if m.get("markers") else None,
        }
    if "india_insights_summary" in samples:
        ins = samples["india_insights_summary"]
        samples["india_insights_summary"] = {
            "status": ins.get("status"),
            "city_count": ins.get("city_count"),
            "national_mean": ins.get("national_mean"),
            "national_median": ins.get("national_median"),
            "spread_ratio": ins.get("spread_ratio"),
            "highest_city": ins.get("highest_city"),
            "cleanest_city": ins.get("cleanest_city"),
            "regions": ins.get("regions"),
        }
    if "india_forecast_delhi" in samples:
        fc = samples["india_forecast_delhi"]
        samples["india_forecast_delhi"] = {
            "status": fc.get("status"),
            "source": fc.get("source"),
            "location": fc.get("location"),
            "lat": fc.get("lat"),
            "lon": fc.get("lon"),
            "pollutant": fc.get("pollutant"),
            "unit": fc.get("unit"),
            "trend_summary": fc.get("trend_summary"),
            "first_3_forecast_hours": fc.get("forecast", [])[:3],
            "precaution_tier": fc.get("precautions", {}).get("tier_label"),
            "mask_advice": fc.get("precautions", {}).get("mask_advice"),
        }
    if "india_locations" in samples:
        loc = samples["india_locations"]
        samples["india_locations"] = {
            "state_count": len(loc.get("states", [])),
            "city_count": len(loc.get("cities", [])),
            "model_pollutants": [p.get("key") for p in loc.get("pollutants", [])],
        }
    return checks, samples


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat()
    unit = run_unit_tests()
    live, samples = run_live_checks()

    all_tests = unit + live
    passed = sum(1 for t in all_tests if t["status"] == "PASS")
    failed = sum(1 for t in all_tests if t["status"] == "FAIL")

    summary = {
        "executed_at_utc": ts,
        "live_url": LIVE_BASE,
        "total_checks": len(all_tests),
        "passed": passed,
        "failed": failed,
        "unit_tests": unit,
        "live_checks": live,
    }
    (OUT_DIR / "test_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (OUT_DIR / "api_samples.json").write_text(json.dumps(samples, indent=2), encoding="utf-8")

    print(f"EXECUTED={len(all_tests)} PASSED={passed} FAILED={failed}")
    for t in all_tests:
        if t["status"] != "PASS":
            print("FAIL:", t)


if __name__ == "__main__":
    main()
