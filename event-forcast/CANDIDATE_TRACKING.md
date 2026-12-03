# Persistent native candidate tracking

Each native capture replaces `raw_event_list.json`. Reconciliation appends that
capture to candidate histories in `event_registry.json`; it never replaces the
registry with the raw list. Replaying the same capture and cluster is idempotent.
Out-of-order captures are rejected. Snapshot cluster numbers are provenance,
not persistent IDs.

All native candidates are retained. FOLLOW (0.50) is the display threshold from
the supplied runtime. Candidates below FOLLOW remain in the registry without
being mislabeled as completed physical events. At or above FOLLOW they appear
as possible events, separately from confirmed current activity and official
messages. The last two matched scores give strengthening, steady or weakening.
One sample gives insufficient history. Weakening cards show Dissolving until
they fall below FOLLOW. Missing samples do not manufacture a zero score or an
event completion. Unmatched histories are retained outside the current card
list until a subsequent capture matches them again.

Continuity requires the same regime and native two-decimal reference region,
plus overlapping source discovery IDs. Unlocated candidates require exactly
the same source set. Matching must be unique in both directions. This is
provisional native candidate continuity, not proof of a physical identity.
Ambiguous matches start separate retained tracks. These conservative rules may
split moving events or changing unlocated groups; they do not merge unrelated
groups merely because they have the same type or snapshot-local number.

History retains original candidate XML, score, state, cluster ID, member count,
source identity and capture time. Score trends are native coherence trends,
not measured physical intensity. Explicit native event-time estimates are
preserved. No formula mapping these scores to an eruption or wind peak is
provided by the supplied runtime. Therefore no capture time or extrapolated
score-band crossing is published as an event ETA.
