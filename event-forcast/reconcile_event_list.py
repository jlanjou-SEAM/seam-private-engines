"""Retain event actualities and explicit forecast links without guessing matches."""
import argparse
import json
from datetime import datetime
from pathlib import Path
import xml.etree.ElementTree as ET
from track_native_candidates import accumulate


def stamp(value):
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Event time requires a timezone')
    return parsed


def reconcile(source, registry_path, output):
    root = ET.parse(source).getroot()
    captured = root.get('manifoldUtc')
    stamp(captured)
    registry = json.loads(registry_path.read_text(encoding='utf-8')) if registry_path.exists() else {
        'schema': 'SEAM_EVENT_LIFECYCLE_V1', 'coverage_start_utc': captured, 'events': {}}
    records = registry['events']
    raw_candidates = accumulate(root, records, captured)
    candidates = []
    incoming = list(root.findall('./events/event'))
    # Register only explicit physical forecasts; clusters are not forecasts.
    for event in incoming:
        if event.get('recordKind') != 'seam-forecast':
            continue
        key = event.get('id')
        issued = event.findtext('forecastIssuedUtc')
        eta = event.findtext('expectedActivityUtc')
        if not key or not issued or not eta:
            raise ValueError('Forecast requires identity, issue time and expected activity time')
        if stamp(issued) >= stamp(eta) or stamp(issued) > stamp(captured):
            raise ValueError('Invalid forecast chronology')
        previous = records.get(key)
        if previous and previous['category'] == 'forecast_confirmed':
            continue  # A later cycle must have a new forecast identity.
        row = records.setdefault(key, {'category': 'forecast_pending', 'first_seen_utc': captured, 'versions': []})
        serialized = ET.tostring(event, encoding='unicode')
        if not row['versions'] or row['versions'][-1]['xml'] != serialized:
            row['versions'].append({'recorded_utc': captured, 'xml': serialized})
        row['xml'] = serialized
    for event in incoming:
        if event.get('recordKind') == 'native-cluster-candidate':
            continue
        if event.get('recordKind') != 'historical-observation':
            continue
        observation = event.find('observation')
        reference = event.find('observation/sourceRef')
        if observation is None or reference is None or not reference.text:
            raise ValueError('Actuality requires an official source identity')
        occurred = observation.get('utc')
        stamp(occurred)
        key = 'official:' + reference.get('provider', '') + ':' + reference.text
        event.set('id', key)
        event.set('idStatus', 'provider-identity')
        link = event.findtext('linkedForecastId')
        if link:
            forecast = records.get(link)
            if not forecast or forecast['category'] not in ('forecast_pending', 'forecast_confirmed'):
                raise ValueError('Unknown forecast link')
            original = ET.fromstring(forecast['versions'][0]['xml'])
            if stamp(forecast['first_seen_utc']) >= stamp(occurred) or stamp(original.findtext('forecastIssuedUtc')) >= stamp(occurred):
                raise ValueError('Cannot retroactively confirm a forecast')
            if forecast.get('official_id') not in (None, key):
                raise ValueError('Forecast already linked to a different actuality')
            forecast.update(category='forecast_confirmed', official_id=key, actual_utc=occurred,
                            actual_xml=ET.tostring(event, encoding='unicode'))
            records.pop(key, None)
        else:
            if any(row.get('official_id') == key for row in records.values()):
                continue
            previous = records.get(key)
            if previous:
                prior = ET.fromstring(previous['xml']).find('clusteredRecord')
                current = event.find('clusteredRecord')
                if prior is not None:
                    if current is None:
                        event.append(prior)
                    else:
                        # Retain actual capture lineage and native matches across refreshes.
                        for section, tag, attrs in [('seamClusters','cluster',('id','snapshotUtc')),('officialRecords','record',('sourceUrl','capturedUtc','eventId'))]:
                            target=current.find(section)
                            if target is None: target=ET.SubElement(current,section)
                            keys={tuple(n.get(k) for k in attrs) for n in target.findall(tag)}
                            for child in prior.findall(section+'/'+tag):
                                identity=tuple(child.get(k) for k in attrs)
                                if identity not in keys: target.append(child);keys.add(identity)
            records[key] = {'category': 'official_only', 'xml': ET.tostring(event, encoding='unicode'),
                            'actual_utc': occurred, 'first_seen_utc': records.get(key, {}).get('first_seen_utc', captured)}
    events = root.find('events')
    events.clear()
    for key, row in records.items():
        event = ET.fromstring(row['xml'])
        ET.SubElement(event, 'lifecycle').text = row['category']
        if row['category'] == 'forecast_confirmed':
            ET.SubElement(event, 'actualActivityUtc').text = row['actual_utc']
            ET.SubElement(event, 'officialEventId').text = row['official_id']
            event.append(ET.fromstring(row['actual_xml']).find('observation'))
        events.append(event)
    diagnostics = ET.SubElement(root, 'unresolvedCandidates')
    diagnostics.extend(candidates)
    meta = root.find('metadata')
    ET.SubElement(meta, 'forecastCoverageStartUtc').text = registry['coverage_start_utc']
    ET.SubElement(meta, 'matchingPolicy').text = 'Official-only means no linked forecast in this retained registry; it is not a claim about unrecorded SEAM history. Confirmation requires an explicit evidence-backed forecast link.'
    counts = meta.find('recordCounts')
    if counts is not None:
        meta.remove(counts)
    ET.SubElement(meta, 'recordCounts', **{category: str(sum(r['category'] == category for r in records.values()))
                 for category in ('forecast_pending', 'forecast_confirmed', 'official_only')}, unresolvedCandidates=str(len(candidates)))
    registry['updated_utc'] = captured
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding='utf-8')
    (registry_path.parent / 'raw_event_list.json').write_text(json.dumps(raw_candidates, ensure_ascii=False, indent=2), encoding='utf-8')
    ET.indent(root, space='  ')
    ET.ElementTree(root).write(output, encoding='utf-8', xml_declaration=True)
    return registry


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--registry', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = reconcile(args.source, args.registry, args.output)
    print(json.dumps({'retained_events': len(result['events']), 'coverage_start': result['coverage_start_utc']}))
