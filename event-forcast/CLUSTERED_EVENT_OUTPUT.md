# Clustered event output contract

`SEAM_Event_List.xml` remains the card data source. Each event has one provider identity and may contain `clusteredRecord schema="SEAM_OFFICIAL_CLUSTER_V1"`:

- `eventId`, `snapshotUtc`: provider identity and capture snapshot.
- `seamClusters/cluster`: native cluster ID and snapshot, complete native member count, number linked to this identity, state, coherence, coordinates, first/last capture times, and linked native member provenance. Native magnitude/depth stay unresolved when not extracted.
- `officialRecords/record`: provider/event ID, source URL, capture time, actual occurrence time, title, coordinates, magnitude, depth, review status, and every retained source path.
- `matchBasis` and `independence`: explain the source-identity join and shared evidence.

Duplicate serialized forms of one captured feature count as one feed representation, with both paths retained. Hourly and daily feed captures remain two representations of one event. They do not become independent detections. A native cluster can contain additional members; `linkedMemberCount` is explicitly separate from `nativeMemberCount`.

The enrichment step runs after the supplied runtime and before registry reconciliation. It resolves only the exact first-feature lineage actually used by the current native engine, with matching coordinates and source file. It does not match events merely because locations are nearby. Missing native fields remain missing. Registry refreshes retain prior cluster links and capture representations.

The compact card presents SEAM and official fields side by side. Capture time is never substituted for occurrence time. This contract describes source-event condensation, not forecasting or common-cause spatial clustering.
