"""Accumulate native candidates across captures without treating capture time as ETA."""
from datetime import datetime
import re
import xml.etree.ElementTree as ET

TRACK_THRESHOLD = 0.50  # Supplied native FOLLOW band.


def utc(value):
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('Capture timestamp requires timezone')
    return result


def put(parent, path, value):
    node = parent.find(path)
    if node is None:
        node = ET.SubElement(parent, path)
    node.attrib.pop('status', None)
    node.text = str(value)
    return node


def signature(event, native):
    # Source discovery IDs survive dated raw filenames. Never match on provider
    # labels alone, nor on the snapshot-local CLUSTER number.
    sources = set()
    for ref in native.findall('child/sourceRef') if native is not None else []:
        value = ref.text or ''
        match = re.search(r'(DISC-[A-Za-z0-9]+)', value)
        if match:
            sources.add(match.group(1))
        elif value.startswith(('https://', 'http://')):
            sources.add(value)
    latitude = event.findtext('localization/eventLocation/latitude')
    longitude = event.findtext('localization/eventLocation/longitude')
    region = None
    if latitude and longitude:
        region = [round(float(latitude), 2), round(float(longitude), 2)]
    return {'regime': event.get('regime'), 'region': region, 'sources': sorted(sources)}


def compatible(a, b):
    if a['regime'] != b['regime'] or a['region'] != b['region']:
        return False
    left, right = set(a['sources']), set(b['sources'])
    if not left or not right:
        return False
    # Unlocated clusters require an unchanged source set. This tracks the native
    # source group, without asserting that it is one geographically resolved event.
    return bool(left & right) if a['region'] is not None else left == right


def accumulate(root, records, captured):
    candidates = root.findall('events/event[@recordKind="native-cluster-candidate"]')
    native = {c.get('id'): c for c in root.findall('nativeClusters/cluster')}
    existing = {key: row for key, row in records.items() if row['category'] == 'seam_candidate'}
    if any(utc(row['samples'][-1]['captured_utc']) > utc(captured) for row in existing.values()):
        raise ValueError('Refusing out-of-order candidate capture')
    incoming = [(event, signature(event, native.get(event.findtext('clusterRef')))) for event in candidates]
    # Require unique matches in both directions; ambiguous groups start separate
    # histories rather than blending conflicting event trajectories.
    options = [[key for key, row in existing.items() if compatible(sig, row['identity'])]
               for event, sig in incoming]
    matched = set()
    raw = []
    for (event, sig), choices in zip(incoming, options):
        cluster = event.findtext('clusterRef')
        replay = next((key for key, row in existing.items() if any(
            s['captured_utc'] == captured and s['cluster_id'] == cluster for s in row['samples'])), None)
        key = replay
        if key is None and len(choices) == 1 and sum(choices[0] in x for x in options) == 1:
            key = choices[0]
        if key is None:
            serial = 1
            while f'seam-candidate-{serial:06d}' in records:
                serial += 1
            key = f'seam-candidate-{serial:06d}'
            records[key] = {'category': 'seam_candidate', 'first_seen_utc': captured,
                            'identity': sig, 'samples': []}
        row = records[key]
        score = float(event.findtext('progression/coherence'))
        if not 0 <= score <= 1:
            raise ValueError('Invalid native coherence')
        nc = native.get(cluster)
        sample = {'captured_utc': captured, 'cluster_id': cluster, 'score': score,
                  'state': event.findtext('progression/state'), 'identity': sig,
                  'member_count': int(nc.findtext('event_count', '0')) if nc is not None else None,
                  'xml': ET.tostring(event, encoding='unicode')}
        if not replay:
            row['samples'].append(sample)
        row['identity'] = sig
        row['last_seen_utc'] = captured
        row['missing_since_utc'] = None
        matched.add(key)
        raw.append({'registry_id': key, **{k: v for k, v in sample.items() if k != 'xml'}})
        render(row, key)
    for key, row in existing.items():
        if key not in matched:
            row['missing_since_utc'] = row.get('missing_since_utc') or captured
            render(row, key)
    return {'schema': 'SEAM_RAW_CANDIDATES_V1', 'captured_utc': captured, 'candidates': raw}


def render(row, key):
    samples = row['samples']
    latest = samples[-1]
    event = ET.fromstring(latest['xml'])
    event.set('id', key)
    event.set('idStatus', 'persistent-native-track')
    event.set('recordKind', 'seam-candidate')
    progression = event.find('progression')
    # Score change is a native coherence trend, not measured wind speed/magma flux.
    delta = round(latest['score'] - samples[-2]['score'], 4) if len(samples) > 1 else None
    trend = 'strengthening' if delta is not None and delta > 0 else 'weakening' if delta is not None and delta < 0 else 'steady' if delta == 0 else 'insufficient-history'
    put(progression, 'trendDirection', trend)
    history = progression.find('history')
    if history is not None:
        progression.remove(history)
    history = ET.SubElement(progression, 'history', status='accumulating', samples=str(len(samples)))
    for sample in samples:
        ET.SubElement(history, 'sample', capturedUtc=sample['captured_utc'],
                      coherence=str(sample['score']), state=sample['state'] or '',
                      clusterId=sample['cluster_id'])
    tracking = ET.SubElement(event, 'tracking', threshold=str(TRACK_THRESHOLD),
                             status='tracked' if latest['score'] >= TRACK_THRESHOLD else 'below-threshold')
    put(tracking, 'firstSeenUtc', row['first_seen_utc'])
    put(tracking, 'lastSeenUtc', row['last_seen_utc'])
    put(tracking, 'sampleCount', len(samples))
    put(tracking, 'memberCount', latest['member_count'])
    put(tracking, 'identityBasis', 'Native regime, reference region and source lineage; provisional candidate continuity')
    if delta is not None:
        put(tracking, 'scoreChange', delta)
    if row.get('missing_since_utc'):
        put(tracking, 'missingSinceUtc', row['missing_since_utc'])
    # Preserve explicit timing if produced; never substitute capture time or a
    # coherence-band crossing for an eruption / peak-intensity prediction.
    if not event.findtext('expectedActivityUtc'):
        put(tracking, 'etaStatus', 'No event-time estimate supplied by native output')
    put(event, 'eventStatus', 'possible-event' if latest['score'] >= TRACK_THRESHOLD else 'below-tracking-threshold')
    row['xml'] = ET.tostring(event, encoding='unicode')
