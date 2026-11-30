import tempfile
import unittest
from pathlib import Path
from reconcile_event_list import reconcile


class LifecycleTests(unittest.TestCase):
    def test_cluster_links_survive_later_unmatched_capture(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'input.xml'
            base='<event recordKind="historical-observation"><observation utc="2026-11-29T00:00:00Z"><sourceRef provider="USGS">event1</sourceRef></observation>{}</event>'
            def run(time,extra):
                source.write_text(f'<seamEventList manifoldUtc="{time}"><metadata/><events>'+base.format(extra)+'</events></seamEventList>')
                return reconcile(source,root/'registry.json',root/'output.xml')
            run('2026-11-29T01:00:00Z','<clusteredRecord><seamClusters><cluster id="one" snapshotUtc="2026-11-29T01:00:00Z"/></seamClusters><officialRecords><record sourceUrl="https://example.test/feed" capturedUtc="2026-11-29T01:00:00Z" eventId="event1"/></officialRecords></clusteredRecord>')
            result=run('2026-11-29T02:00:00Z','<clusteredRecord><seamClusters/><officialRecords/></clusteredRecord>')
            self.assertIn('id="one"',result['events']['official:USGS:event1']['xml'])
            self.assertIn('https://example.test/feed',result['events']['official:USGS:event1']['xml'])

    def test_forecast_actuality_and_next_cycle_remain_separate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def run(time, records):
                source=root/'input.xml'
                source.write_text(f'<seamEventList manifoldUtc="{time}"><metadata/><events>{records}</events></seamEventList>')
                return reconcile(source,root/'registry.json',root/'output.xml')
            forecast='<event id="cycle1" recordKind="seam-forecast"><forecastIssuedUtc>2026-11-28T01:00:00Z</forecastIssuedUtc><expectedActivityUtc>2026-11-29T00:00:00Z</expectedActivityUtc></event>'
            self.assertEqual(run('2026-11-28T02:00:00Z',forecast)['events']['cycle1']['category'],'forecast_pending')
            actual='<event recordKind="historical-observation"><linkedForecastId>cycle1</linkedForecastId><observation utc="2026-11-29T00:30:00Z"><sourceRef provider="test">event1</sourceRef></observation></event>'
            result=run('2026-11-29T01:00:00Z',actual)
            self.assertEqual(result['events']['cycle1']['category'],'forecast_confirmed')
            self.assertIn('2026-11-29T00:00:00Z',result['events']['cycle1']['versions'][0]['xml'])
            next_cycle=forecast.replace('cycle1','cycle2').replace('2026-11-28T01:00:00Z','2026-11-29T01:00:00Z').replace('2026-11-29T00:00:00Z','2026-11-30T00:00:00Z')
            result=run('2026-11-29T02:00:00Z',next_cycle)
            self.assertEqual(len(result['events']),2)
            self.assertEqual(result['events']['cycle2']['category'],'forecast_pending')
            unmatched=actual.replace('<linkedForecastId>cycle1</linkedForecastId>','').replace('event1','event2')
            result=run('2026-11-29T03:00:00Z',unmatched)
            self.assertEqual(result['events']['official:test:event2']['category'],'official_only')
            result=run('2026-11-29T04:00:00Z',unmatched)
            self.assertEqual(len(result['events']),3)

    def test_retroactive_forecast_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            source=root/'input.xml'
            source.write_text('<seamEventList manifoldUtc="2026-11-29T02:00:00Z"><metadata/><events><event id="f" recordKind="seam-forecast"><forecastIssuedUtc>2026-11-28T00:00:00Z</forecastIssuedUtc><expectedActivityUtc>2026-11-30T00:00:00Z</expectedActivityUtc></event><event recordKind="historical-observation"><linkedForecastId>f</linkedForecastId><observation utc="2026-11-29T00:00:00Z"><sourceRef>o</sourceRef></observation></event></events></seamEventList>')
            with self.assertRaisesRegex(ValueError,'retroactively'):
                reconcile(source,root/'registry.json',root/'output.xml')
