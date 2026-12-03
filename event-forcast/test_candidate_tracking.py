import unittest
import tempfile,json
from pathlib import Path
import xml.etree.ElementTree as E
from track_native_candidates import accumulate
from build_event_index import classify
from datetime import datetime, timezone
from reconcile_event_list import reconcile


def capture(score=.6, cluster='CLUSTER-1', region=True, source='DISC-ABC'):
    root=E.fromstring(f'''<seamEventList><events><event id="local" regime="volcanic" recordKind="native-cluster-candidate">
    <phenomenon>volcanic candidate</phenomenon><localization><eventLocation><latitude>{'19.4' if region else ''}</latitude><longitude>{'-155.2' if region else ''}</longitude></eventLocation></localization>
    <progression><state>FOLLOW</state><coherence>{score}</coherence><history/></progression><clusterRef>{cluster}</clusterRef></event></events>
    <nativeClusters><cluster id="{cluster}"><event_count>2</event_count><child><sourceRef>weather/2026/11/30/{source}/capture.json</sourceRef></child></cluster></nativeClusters></seamEventList>''')
    return root


class TrackingTests(unittest.TestCase):
    def test_raw_replacement_and_registry_append(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);source=p/'source.xml';registry=p/'event_registry.json'
            for i,score in enumerate((.6,.7)):
                root=capture(score,cluster='CLUSTER-'+str(i))
                root.set('manifoldUtc',f'2026-11-30T{10+i}:00:00Z');E.SubElement(root,'metadata')
                E.ElementTree(root).write(source)
                reconcile(source,registry,p/'output.xml')
            saved=json.loads(registry.read_text());row=next(iter(saved['events'].values()))
            self.assertEqual(len(saved['events']),1);self.assertEqual(len(row['samples']),2)
            raw=json.loads((p/'raw_event_list.json').read_text())
            self.assertEqual(len(raw['candidates']),1);self.assertEqual(raw['candidates'][0]['score'],.7)

    def test_accumulation_replay_trend_and_dropout(self):
        rows={}
        first='2026-11-30T10:00:00Z'
        accumulate(capture(),rows,first)
        key=next(iter(rows));self.assertEqual(len(rows),1)
        accumulate(capture(),rows,first)
        self.assertEqual(len(rows[key]['samples']),1)
        accumulate(capture(.7,'CLUSTER-99'),rows,'2026-11-30T11:00:00Z')
        self.assertEqual(len(rows),1)
        self.assertEqual(len(rows[key]['samples']),2)
        event=E.fromstring(rows[key]['xml'])
        self.assertEqual(event.findtext('progression/trendDirection'),'strengthening')
        self.assertIsNone(event.find('expectedActivityUtc'))
        accumulate(capture(.6),rows,'2026-11-30T12:00:00Z')
        self.assertEqual(E.fromstring(rows[key]['xml']).findtext('progression/trendDirection'),'weakening')
        accumulate(capture(.4),rows,'2026-11-30T13:00:00Z')
        event=E.fromstring(rows[key]['xml'])
        self.assertEqual(classify(event,datetime.now(timezone.utc))[0],'unresolved')
        self.assertEqual(len(rows[key]['samples']),4)

    def test_missing_is_not_decay_or_completion(self):
        rows={};accumulate(capture(),rows,'2026-11-30T10:00:00Z')
        accumulate(E.fromstring('<root/>'),rows,'2026-11-30T11:00:00Z')
        row=next(iter(rows.values()));event=E.fromstring(row['xml'])
        self.assertEqual(len(row['samples']),1)
        self.assertEqual(classify(event,datetime.now(timezone.utc))[0],'unresolved')
        self.assertEqual(event.find('tracking').get('status'),'tracked')
        self.assertIsNotNone(event.find('tracking/missingSinceUtc'))

    def test_no_location_or_source_false_merge(self):
        rows={};accumulate(capture(region=False),rows,'2026-11-30T10:00:00Z')
        accumulate(capture(region=False,source='DISC-DEF'),rows,'2026-11-30T11:00:00Z')
        self.assertEqual(len(rows),2)
        with self.assertRaises(ValueError):
            accumulate(capture(),rows,'2026-11-30T09:00:00Z')

    def test_steady_requires_two_samples(self):
        rows={};accumulate(capture(),rows,'2026-11-30T10:00:00Z')
        row=next(iter(rows.values()))
        self.assertEqual(E.fromstring(row['xml']).findtext('progression/trendDirection'),'insufficient-history')
        accumulate(capture(cluster='CLUSTER-2'),rows,'2026-11-30T11:00:00Z')
        self.assertEqual(E.fromstring(row['xml']).findtext('progression/trendDirection'),'steady')


if __name__=='__main__':unittest.main()
