from datetime import datetime, timezone
from pathlib import Path
import tempfile,json,unittest
import xml.etree.ElementTree as ET
from build_event_index import classify,build


class IndexTests(unittest.TestCase):
    now=datetime(2026,11,30,tzinfo=timezone.utc)
    def test_backend_status_rules(self):
        cases=[('<event recordKind="historical-observation" regime="seismic"><eventStatus>active</eventStatus><observation utc="2026-11-29T23:00:00Z"/></event>','past'),
               ('<event><eventStatus>ongoing</eventStatus><actualActivityUtc>2026-11-29T23:00:00Z</actualActivityUtc></event>','active'),
               ('<event><eventStatus>ongoing</eventStatus><activityEndUtc>2026-11-29T23:30:00Z</activityEndUtc></event>','past'),
               ('<event><expectedActivityUtc>2026-12-01T00:00:00Z</expectedActivityUtc></event>','upcoming'),
               ('<event><expectedActivityUtc>2026-11-29T00:00:00Z</expectedActivityUtc></event>','unresolved')]
        for xml,expected in cases:self.assertEqual(classify(ET.fromstring(xml),self.now)[0],expected)

    def test_history_is_paged_and_not_in_current_index(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'events.xml'
            source.write_text('<seamEventList manifoldUtc="2026-11-30T00:00:00Z"><events>'+''.join(f'<event id="usgs:{i}" recordKind="historical-observation" regime="seismic"><observation utc="2026-11-29T00:00:00Z"/></event>' for i in range(101))+'</events></seamEventList>')
            result=build(source,root,now=self.now)
            self.assertEqual(result['events'],[])
            self.assertEqual(result['counts']['past'],101)
            self.assertEqual(len(result['history']['pages']),3)
            self.assertEqual(len(json.loads((root/'history/page-00001.json').read_text())['events']),50)
            self.assertTrue((root/'events/usgs%3A0.xml').exists())
            self.assertEqual(ET.parse(source).findtext('events/event/displayState'),'past')
