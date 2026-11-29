"""Adapt preserved captures to the supplied event runtime's master JSON input."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def build(store, output):
    store, output = Path(store), Path(output)
    raw_root = store / 'raw'
    if not raw_root.is_dir():
        raise ValueError(f'Missing capture store: {raw_root}')
    manifests = {}
    for path in sorted((store / 'manifests').rglob('*.json')):
        metadata = json.loads(path.read_text(encoding='utf-8'))
        raw_path = metadata.get('raw_path', '').replace('\\', '/')
        relative = raw_path.split('/raw/', 1)[-1]
        manifests.setdefault(relative, []).append(metadata)
    entries = []
    for path in sorted(raw_root.rglob('*')):
        if not path.is_file():
            continue
        relative = path.relative_to(raw_root).as_posix()
        records = manifests.get(relative)
        if not records:
            raise ValueError(f'Capture has no provenance manifest: {relative}')
        raw = path.read_bytes()
        for metadata in records:
            entry = {
                'source_set': 'realtime_capture',
                'source_family': metadata.get('provider') or path.relative_to(raw_root).parts[0],
                'source_file': relative,
                'captured_utc': metadata['retrieved_utc'],
                'source_url': metadata.get('final_url') or metadata.get('request_url'),
                'capture_metadata': metadata,
                'raw_file': 'raw/' + relative,
            }
            # Downloads stay unchanged in raw/. Expose text/JSON directly, without
            # base64 conversion, truncation, filtering, or duplicate removal.
            try:
                text = raw.decode('utf-8-sig')
            except UnicodeDecodeError:
                entry['payload_format'] = 'binary-file'
            else:
                entry['payload_text'] = text
                try:
                    entry['payload_json'] = json.loads(text)
                except ValueError:
                    pass
            entries.append(entry)
    if not entries:
        raise ValueError('No preserved captures available for the event engine')
    master = {'generated_utc': datetime.now(timezone.utc).isoformat(),
              'entry_count': len(entries), 'entries': entries}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(master, ensure_ascii=False), encoding='utf-8')
    return master


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--store', required=True)
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument('--out')
    destination.add_argument('--out-dir')
    parser.add_argument('--print-path', action='store_true')
    args = parser.parse_args()
    output = Path(args.out) if args.out else Path(args.out_dir) / (
        'manifold+' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ') + '.json')
    master = build(args.store, output)
    print(str(output.resolve()) if args.print_path else json.dumps({
        'entries': master['entry_count'], 'path': str(output.resolve())}))
