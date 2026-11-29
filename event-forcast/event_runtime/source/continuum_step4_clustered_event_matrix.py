#!/usr/bin/env python3
"""
SEAM — Systemic Empirical Atomic Mode — Systemic Empirical Atomic Mode Step 4 Clustered Operational Event Matrix
Version: v34-clustered

Purpose:
- Read Step 3 manifold events.
- Cluster dense events into SEAM — Systemic Empirical Atomic Mode — Systemic Empirical Atomic Mode-style spatial-temporal-regime supernodes.
- Write a Step 4 event matrix that Step 5 can process without O(N^2) blow-up.

Design basis from SEAM — Systemic Empirical Atomic Mode — Systemic Empirical Atomic Mode-Core:
- continuum_spacetime_event_bus.py: bucketed space-time event construction
- continuum_spatial_aggregate.py: region-level aggregate/supernode creation
- continuum_stage2_seam_reconcile.py: source matrix + master event output

This script does NOT pre-filter target meanings.
It compresses the Step 3 output into operational clusters while preserving evidence.
"""

from __future__ import annotations

import json, math, sys
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict, Counter

# -----------------------
# Configuration
# -----------------------

DEFAULT_INPUT = Path(r"C:\Continuum Database\continuum\output\volcanic_manifold_analysis.json")
DEFAULT_OUTPUT = Path(r"C:\Continuum Database\continuum\output\SEAM_Event_Matrix.json")
DEFAULT_CLUSTER_OUTPUT = Path(r"C:\Continuum Database\continuum\output\SEAM_Event_Matrix_Clusters.json")

# Tune these first if Step 5 still hangs.
GRID_PRECISION = 2          # 2 = about county/regional scale; 3 = tighter local scale
TIME_WINDOW_MINUTES = 60    # temporal clustering window
MIN_CLUSTER_EVENTS = 1      # keep all clusters; raise to 2/3 to suppress singleton noise
MAX_STEP5_EVENTS = 2500     # safety cap for event-matrix rows sent downstream

LOCK_BANDS = [
    ("HARD LOCK", 0.95),
    ("TARGET",    0.75),
    ("FOLLOW",    0.50),
    ("MONITOR",   0.00),
]


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def parse_dt(value):
    if not value:
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value, timezone.utc)
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None


def event_time(e):
    for k in (
        "timestamp_utc", "timestamp", "last_seen_utc", "first_seen_utc",
        "created_utc", "decoded_timestamp_utc", "event_time", "time"
    ):
        dt = parse_dt(e.get(k))
        if dt:
            return dt
    return datetime.now(timezone.utc)


def as_float(value, default=None):
    try:
        return float(value)
    except Exception:
        return default


def get_lat_lon(e):
    lat = (
        e.get("latitude") or e.get("lat") or e.get("y") or
        e.get("current_latitude")
    )
    lon = (
        e.get("longitude") or e.get("lon") or e.get("lng") or e.get("x") or
        e.get("current_longitude")
    )
    lat = as_float(lat)
    lon = as_float(lon)
    if lat is None or lon is None:
        # Support region strings like "44.1_-122.7"
        region = str(e.get("spatial_region") or e.get("lat_long") or "")
        parts = region.replace(",", "_").split("_")
        if len(parts) >= 2:
            lat = as_float(parts[0])
            lon = as_float(parts[1])
    return lat, lon


def signature(e):
    for k in ("primary_regime", "signature_class", "signature", "event_type", "type", "regime"):
        v = e.get(k)
        if v:
            return str(v).strip().lower()
    ets = e.get("event_types")
    if isinstance(ets, list) and ets:
        return str(ets[0]).strip().lower()
    return "unknown"


def phi(e):
    for k in ("seam_phi", "phi", "manifold_lock", "lock_percentage", "forecast_confidence"):
        if k in e:
            v = as_float(e.get(k), 0.0)
            if v is None:
                continue
            if v > 1.0:
                return min(1.0, v / 100.0)
            return max(0.0, min(1.0, v))
    obs = as_float(e.get("observation_count"), 1.0) or 1.0
    return max(0.04, min(0.999, obs / 25.0))


def lock_state(p):
    for label, threshold in LOCK_BANDS:
        if p >= threshold:
            return label
    return "MONITOR"


def load_events(path: Path):
    payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))

    if isinstance(payload, list):
        return payload, payload

    candidate_keys = [
        "manifold_events", "events", "canonical_events", "master_events",
        "records", "targets", "anomalies", "data"
    ]

    for k in candidate_keys:
        if isinstance(payload, dict) and isinstance(payload.get(k), list):
            return payload.get(k), payload

    # Last resort: flatten list-valued top-level fields.
    if isinstance(payload, dict):
        rows = []
        for v in payload.values():
            if isinstance(v, list):
                rows.extend([x for x in v if isinstance(x, dict)])
        return rows, payload

    return [], payload


def time_bucket(dt):
    epoch_minutes = int(dt.timestamp() // 60)
    return epoch_minutes // TIME_WINDOW_MINUTES


def spatial_bucket(lat, lon):
    if lat is None or lon is None:
        return "NOLOC"
    return f"{round(lat, GRID_PRECISION)}_{round(lon, GRID_PRECISION)}"


def cluster_key(e):
    dt = event_time(e)
    lat, lon = get_lat_lon(e)
    sig = signature(e)
    return (sig, spatial_bucket(lat, lon), time_bucket(dt))


def summarize_cluster(cluster_id, rows):
    sigs = Counter(signature(r) for r in rows)
    main_sig = sigs.most_common(1)[0][0] if sigs else "unknown"

    coords = [get_lat_lon(r) for r in rows]
    coords = [(a,b) for a,b in coords if a is not None and b is not None]

    if coords:
        lat = sum(a for a,b in coords) / len(coords)
        lon = sum(b for a,b in coords) / len(coords)
        spread = max(math.hypot((a-lat)*69.0, (b-lon)*69.0) for a,b in coords)
        region = f"{round(lat, GRID_PRECISION)}_{round(lon, GRID_PRECISION)}"
    else:
        lat = lon = None
        spread = None
        region = "NOLOC"

    phis = [phi(r) for r in rows]
    max_phi = max(phis) if phis else 0.0
    mean_phi = sum(phis) / max(len(phis), 1)

    obs_count = sum(int(as_float(r.get("observation_count"), 1) or 1) for r in rows)
    sources = set()
    for r in rows:
        src = r.get("source") or r.get("source_file")
        if src:
            sources.add(str(src))
        for s in r.get("sources", []) if isinstance(r.get("sources"), list) else []:
            sources.add(str(s))

    # Reinforcement rewards dense evidence but prevents high-frequency feeds from running away.
    density = len(rows)
    reinforcement = min(1.0, math.log10(density + 1) / 2.0)
    source_reinforcement = min(1.0, math.log10(len(sources) + 1) / 1.5) if sources else 0.0
    cluster_phi = min(0.999, (0.55 * max_phi) + (0.25 * mean_phi) + (0.12 * reinforcement) + (0.08 * source_reinforcement))

    timestamps = [event_time(r).isoformat() for r in rows]
    return {
        "cluster_id": cluster_id,
        "event_id": cluster_id.replace("CLUSTER", "SEAM — Systemic Empirical Atomic Mode — Systemic Empirical Atomic Mode"),
        "created_utc": utc_now(),
        "primary_regime": main_sig,
        "event_types": sorted(sigs.keys()),
        "spatial_region": region,
        "latitude": round(lat, 6) if lat is not None else None,
        "longitude": round(lon, 6) if lon is not None else None,
        "event_count": len(rows),
        "observation_count": obs_count,
        "source_count": len(sources),
        "sources": sorted(sources)[:50],
        "cluster_spread_miles": round(spread, 3) if spread is not None else None,
        "first_seen_utc": min(timestamps) if timestamps else utc_now(),
        "last_seen_utc": max(timestamps) if timestamps else utc_now(),
        "seam_phi": round(cluster_phi, 4),
        "lock_state": lock_state(cluster_phi),
        "reinforcement_acceleration": round(obs_count / max(len(rows), 1), 4),
        "child_event_count": len(rows),
        "child_event_ids": [
            str(r.get("event_id") or r.get("canonical_event_id") or r.get("manifold_id") or r.get("id") or "")
            for r in rows[:100]
        ],
    }


def main():
    in_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_INPUT
    out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUTPUT
    clusters_path = Path(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_CLUSTER_OUTPUT

    print()
    print("=== STEP 4 CLUSTERED OPERATIONAL EVENT MATRIX v34 ===")
    print()

    if not in_path.exists():
        raise SystemExit(f"[step4] input not found: {in_path}")

    events, source_payload = load_events(in_path)
    print(f"[step4] input events: {len(events)}")

    groups = defaultdict(list)
    missing_loc = 0

    for e in events:
        lat, lon = get_lat_lon(e)
        if lat is None or lon is None:
            missing_loc += 1
        groups[cluster_key(e)].append(e)

    clusters = []
    for idx, (_, rows) in enumerate(groups.items()):
        if len(rows) < MIN_CLUSTER_EVENTS:
            continue
        clusters.append(summarize_cluster(f"CLUSTER-{idx:06d}", rows))

    # Rank clusters before Step 5 receives them.
    clusters = sorted(
        clusters,
        key=lambda c: (c["seam_phi"], c["event_count"], c["source_count"]),
        reverse=True
    )

    # Step 5 safety cap: keep all clusters in cluster file; cap event matrix if needed.
    matrix_events = clusters[:MAX_STEP5_EVENTS]

    source_matrix = []
    by_regime = defaultdict(list)
    for c in clusters:
        by_regime[c["primary_regime"]].append(c)

    for regime, rows in sorted(by_regime.items()):
        max_phi = max(r["seam_phi"] for r in rows)
        source_matrix.append({
            "regime": regime,
            "cluster_count": len(rows),
            "events": sum(r["event_count"] for r in rows),
            "payloads": sum(r["observation_count"] for r in rows),
            "region_count": len(set(r["spatial_region"] for r in rows)),
            "max_phi": round(max_phi, 4),
            "lock_state": lock_state(max_phi),
        })

    matrix = {
        "timestamp_utc": utc_now(),
        "schema": "SEAM — Systemic Empirical Atomic Mode — Systemic Empirical Atomic Mode Operational Event Matrix v34-clustered",
        "input_path": str(in_path),
        "records_in": len(events),
        "clusters_out": len(clusters),
        "matrix_events_out": len(matrix_events),
        "missing_location_events": missing_loc,
        "grid_precision": GRID_PRECISION,
        "time_window_minutes": TIME_WINDOW_MINUTES,
        "max_step5_events": MAX_STEP5_EVENTS,
        "source_matrix": source_matrix,
        "master_events": matrix_events,
    }

    cluster_payload = {
        "timestamp_utc": utc_now(),
        "schema": "SEAM — Systemic Empirical Atomic Mode — Systemic Empirical Atomic Mode Cluster Supernode Payload v34",
        "cluster_count": len(clusters),
        "clusters": clusters,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    clusters_path.parent.mkdir(parents=True, exist_ok=True)

    out_path.write_text(json.dumps(matrix, indent=2), encoding="utf-8")
    clusters_path.write_text(json.dumps(cluster_payload, indent=2), encoding="utf-8")

    print(f"[step4] clusters generated: {len(clusters)}")
    print(f"[step4] matrix events for step5: {len(matrix_events)}")
    print(f"[step4] missing location events: {missing_loc}")
    print(f"[step4] output: {out_path}")
    print(f"[step4] clusters: {clusters_path}")
    print()


if __name__ == "__main__":
    main()
