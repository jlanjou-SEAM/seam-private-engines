"""Publish backend-classified current events and paged, compact event history."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
import xml.etree.ElementTree as ET


def timestamp(value):
    if not value or value == 'unresolved': return None
    try:
        result=datetime.fromisoformat(value.replace('Z','+00:00'))
        return result if result.tzinfo else None
    except ValueError: return None


def classify(event, now):
    if event.get('recordKind') == 'seam-candidate':
        if event.find('tracking/missingSinceUtc') is not None:
            return 'unresolved', None
        return ('tracking' if event.find('tracking').get('status') == 'tracked' else 'unresolved'), None
    actual=timestamp(event.findtext('actualActivityUtc'))
    observation=event.find('observation')
    if actual is None and observation is not None: actual=timestamp(observation.get('utc'))
    if actual is None:
        actual=next((t for r in event.findall('clusteredRecord/officialRecords/record') if (t:=timestamp(r.get('occurredUtc'))) is not None),None)
    eta=timestamp(event.findtext('expectedActivityUtc'))
    end=timestamp(event.findtext('activityEndUtc'))
    status=(event.findtext('eventStatus') or '').strip().lower()
    # Earthquake occurrence records are completed observations, not ongoing activity.
    if event.get('recordKind')=='historical-observation' and event.get('regime')=='seismic':
        return ('past' if actual is None or actual<=now else 'unresolved'),actual
    if end is not None and end<=now: return 'past',actual
    if status in ('active','ongoing') and actual is not None and actual<=now: return 'active',actual
    if actual is not None: return ('past' if actual<=now else 'unresolved'),actual
    if event.get('recordKind')=='historical-observation' or status in ('completed','ended','resolved'):
        return 'past',actual
    if eta is not None and eta>now: return 'upcoming',actual
    return 'unresolved',actual


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':')),encoding='utf-8')


def build(source, output, registry=None, now=None):
    now=now or datetime.now(timezone.utc)
    tree=ET.parse(source);root=tree.getroot();buckets={k:[] for k in ('upcoming','active','tracking','past','unresolved')}
    retained=json.loads(registry.read_text(encoding='utf-8')) if registry else None
    for event in root.findall('events/event'):
        identity=event.get('id');state,actual=classify(event,now)
        marker=event.find('displayState')
        if marker is None: marker=ET.SubElement(event,'displayState')
        marker.text=state
        if retained is not None and identity in retained['events']:
            retained['events'][identity]['display_state']=state
        file='events/'+quote(identity,safe='')+'.xml'
        destination=output/file;destination.parent.mkdir(parents=True,exist_ok=True)
        ET.ElementTree(event).write(destination,encoding='utf-8',xml_declaration=True)
        title=event.findtext('clusteredRecord/officialRecords/record/title')
        if not title:
            title=(event.findtext('phenomenon') or 'Event')+' — '+(event.findtext('localization/eventLocation/cityOrLocality') or 'Location unresolved')
        origin='seam' if event.get('recordKind') in ('seam-forecast','seam-candidate') else 'official' if event.get('recordKind')=='historical-observation' else 'unresolved'
        buckets[state].append({'id':identity,'state':state,'origin':origin,'title':title,'occurred_utc':actual.isoformat() if actual else None,
                               'expected_utc':event.findtext('expectedActivityUtc'),
                               'record_url':'./public/data/'+file.replace('%','%25')})
    buckets['past'].sort(key=lambda r:(timestamp(r['occurred_utc']).timestamp() if r['occurred_utc'] else float('-inf'),r['id']),reverse=True)
    history_pages=[]
    for start in range(0,len(buckets['past']),50):
        filename=f'history/page-{start//50+1:05d}.json'
        write(output/filename,{'events':buckets['past'][start:start+50]})
        history_pages.append('./public/data/'+filename)
    index={'schema':'SEAM_EVENT_INDEX_V1','generated_utc':now.isoformat(),'capture_utc':root.get('manifoldUtc'),
           'counts':{k:len(v) for k,v in buckets.items()},'events':buckets['active']+buckets['upcoming']+buckets['tracking'],
           'history':{'count':len(buckets['past']),'page_size':50,'pages':history_pages},
           'unresolved_count':len(buckets['unresolved'])+len(root.findall('unresolvedCandidates/event'))}
    write(output/'events_index.json',index)
    if retained is not None: write(registry,retained)
    tree.write(source,encoding='utf-8',xml_declaration=True)
    return index


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--registry',type=Path)
    a=p.parse_args();print(json.dumps(build(a.source,a.output,a.registry)['counts']))
