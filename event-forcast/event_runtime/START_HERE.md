# SEAM event-list runtime

## Generate an event list from a supplied Manifold

Linux or WSL; Python 3, standard library only. From this directory:

```
python -B produce_events.py /path/to/continuum_master_72h.json
```

Or use the bundled full May 17 Manifold with `python -B produce_events.py`. The wrapper copies supplied input bytes unchanged to `input/continuum_master_72h.json`, invokes the original `run_native.py` (the only native interface), then the existing evidence helper, and serializes fresh returns. The supplied file outside the package is never changed. The destination is `results/SEAM_Event_List.xml`; raw native returns, extracted earthquake evidence and execution logs remain in `results/`. No frozen forecast data are used in this path. The original runner writes a literal Windows-style relative directory in `work/`; Linux/WSL is necessary. Do not edit it.

`produce_events.py` is a NEW frontend orchestration/serialization script, not SEAM mathematical or structural resolution code. It does not infer radii, physical event subtypes, movement, trends, public forecasts, or cross-snapshot identity. The provisional candidate IDs are local to the snapshot and use `unk` for unknown geographic code. Actual provider earthquake IDs are retained. Never treat provisional IDs as persistent tracking IDs. Full regional/city/type/track fields in the schema remain unresolved when not returned. The original helper is earthquake-specific and also retains lunar diagnostics; it is not a general physical-event resolver.

## AI completion of the event list

The previous detailed 49-record XML required AI interpretation of the full retained evidence and native returns, not merely the two native stages. Consult the complete `reference/SEAM_KB.zip`, `reference/ORIGINAL_OPERATING_METHOD.md`, the supplied Manifold and generated results. Maintain separate physical observations and native candidates, preserve source references and native lock states. Use the previous XML as a format/registry example, not evidence for a different Manifold. Retain existing IDs only when identity is supported; assign new IDs via the established registry if available, otherwise explicitly provisional. Refine event type, region, state, city, coordinates and movement from supported observations. Do not introduce a new solver, invent missing trends/radii, assign cluster phi to individual events, or claim a forecast from a reported observation. Cross-snapshot matching and trends require comparable engine returns and established identity. The full original acronym registry and automatic persistent tracking implementation are not recovered. A new full 49-style event list requires this AI completion, and the number of records can change with input. No automatic generalized end-to-end physical forecasting implementation was demonstrated.

## Exact historical XML reproduction (optional, not a live input path)

`reference/historical_replay/` contains the exact previous projection script and its three original required ZIP inputs. These are included solely because the historical generator depends on all three. In a **clean disposable Linux environment** put the three ZIPs at `/mnt/data/` with their original names, then execute `python -B /path/to/reference/historical_replay/seam_xml.py`. It writes `/mnt/data/SEAM_Event_List_2026-05-17.xml`. This should match `reference/previous_event_list.xml` byte for byte. This script has fixed historical event mappings and reads prior AI-resolved findings; never use it to process a new Manifold. It is not called by `produce_events.py`.

## Verified scope

The bundled full Manifold produced 129 native signature matches, 21 clusters and 10 distinct USGS earthquake records (31 XML records). A second authentic R9.0.0 archived Manifold variant also ran through the new input path. Its observation entries are the same, so this verifies input substitution, not new-event generalization. The separate original projection reproduced all 49 historical records byte for byte. Native source, original runner, helper and bundled input are unchanged. No engine, missing capture, or original lost forecasting backend was reconstructed. See verification logs.
