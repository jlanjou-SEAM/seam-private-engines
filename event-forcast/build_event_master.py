"""Adapt preserved captures to the supplied event runtime's master JSON input."""
import argparse
import base64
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
                'payload_base64': base64.b64encode(raw).decode('ascii'),
            }
            # Keep exact bytes for every payload. Expose text/JSON to the original
            # runtime without truncation, record filtering, or duplicate removal.
            try:
                text = raw.decode('utf-8-sig')
            except UnicodeDecodeError:
                entry['payload_encoding'] = 'base64'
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
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    print(json.dumps({'entries': build(args.store, args.out)['entry_count']}))
