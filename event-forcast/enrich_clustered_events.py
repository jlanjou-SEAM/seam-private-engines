"""Attach traceable SEAM/official sides to each physical event identity."""
import argparse
import importlib.util
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
import xml.etree.ElementTree as ET


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def add(parent, tag, value):
    child=ET.SubElement(parent,tag)
    if value is None: child.set('status','unresolved')
    else: child.text=str(value)
    return child


def enrich(manifold_path, results, source, output):
    master=load(manifold_path);results=Path(results)
    matches=load(results/'volcanic_manifold_analysis.json')['matches']
    clusters=load(results/'SEAM_Event_Matrix_Clusters.json')['clusters']
    occurrences=load(results/'earthquake_observations.json')
    by_file={e['source_file']:e for e in master['entries']}
    spec=importlib.util.spec_from_file_location('native_clustering',Path(__file__).parent/'event_runtime/source/continuum_step4_clustered_event_matrix.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    raw_by_id={e['event_id']:e for e in matches}
    clusters_by_key={}
    for cluster in clusters:
        members=[raw_by_id[x] for x in cluster['child_event_ids'] if x in raw_by_id]
        if members: clusters_by_key[module.cluster_key(members[0])]=cluster
    native_by_identity=defaultdict(list)
    for record in matches:
        if record.get('primary_regime')!='seismic': continue
        for ref in record.get('source_refs',[]):
            entry=by_file.get(ref)
            if not entry or urlparse(entry.get('source_url') or '').hostname!='earthquake.usgs.gov': continue
            payload=entry.get('payload_json')
            features=payload.get('features',[]) if isinstance(payload,dict) else []
            if not features: continue
            feature=features[0];coords=(feature.get('geometry') or {}).get('coordinates') or []
            if len(coords)<2 or feature.get('id') is None: continue
            if record.get('latitude')!=coords[1] or record.get('longitude')!=coords[0]: continue
            cluster=clusters_by_key.get(module.cluster_key(record))
            if cluster:
                native_by_identity[str(feature['id'])].append((record,cluster,entry))
    official_by_identity=defaultdict(dict)
    for occurrence in occurrences:
        feature=occurrence['event'];identity=str(feature['id']);entry=master['entries'][occurrence['entry']]
        if urlparse(entry.get('source_url') or '').hostname!='earthquake.usgs.gov': continue
        # Parsed and text-decoded copies of the same capture are one representation.
        key=(occurrence['entry'],json.dumps(feature,sort_keys=True))
        group=official_by_identity[identity].setdefault(key,{'feature':feature,'entry':entry,'paths':[]})
        group['paths'].append(occurrence['path'])
    tree=ET.parse(source);root=tree.getroot();enriched=linked=0
    for event in root.findall('./events/event'):
        reference=event.find('observation/sourceRef')
        if reference is None or not reference.text or reference.text not in official_by_identity: continue
        identity=reference.text
        old=event.find('clusteredRecord')
        if old is not None: event.remove(old)
        node=ET.SubElement(event,'clusteredRecord',schema='SEAM_OFFICIAL_CLUSTER_V1',eventId=identity,snapshotUtc=master['generated_utc'])
        add(node,'identityPolicy','One provider event identity; repeated feed records are representations, not independent events.')
        official=ET.SubElement(node,'officialRecords')
        for value in official_by_identity[identity].values():
            f,e=value['feature'],value['entry'];p=f['properties'];lon,lat,depth=f['geometry']['coordinates'][:3]
            row=ET.SubElement(official,'record',provider='USGS',eventId=identity,
                              sourceUrl=e['source_url'],capturedUtc=e['captured_utc'],
                              occurredUtc=datetime.fromtimestamp(p['time']/1000,timezone.utc).isoformat())
            for tag,v in [('title',p.get('title')),('latitude',lat),('longitude',lon),('depthKm',depth),('magnitude',p.get('mag')),('reviewStatus',p.get('status')),('providerUrl',p.get('url'))]: add(row,tag,v)
            for path in value['paths']: add(row,'sourcePath',path)
        seam=ET.SubElement(node,'seamClusters');grouped=defaultdict(list)
        for record,cluster,entry in native_by_identity.get(identity,[]): grouped[cluster['cluster_id']].append((record,cluster,entry))
        for cluster_id,members in grouped.items():
            c=members[0][1]
            row=ET.SubElement(seam,'cluster',id=cluster_id,snapshotUtc=master['generated_utc'],
                              nativeMemberCount=str(c['event_count']),linkedMemberCount=str(len(members)))
            for tag,v in [('state',c.get('lock_state')),('coherence',c.get('seam_phi')),('latitude',c.get('latitude')),('longitude',c.get('longitude')),('firstCapturedUtc',c.get('first_seen_utc')),('lastCapturedUtc',c.get('last_seen_utc')),('magnitude',None),('depthKm',None)]: add(row,tag,v)
            for raw,_,entry in members:
                ET.SubElement(row,'member',nativeEventId=raw['event_id'],sourceFile=entry['source_file'],sourceUrl=entry['source_url'],capturedUtc=entry['captured_utc'])
        add(node,'matchBasis','Exact source-file lineage and first-feature coordinates' if grouped else 'No resolved native identity match in this capture')
        add(node,'independence','Native and official sides use the same captured provider evidence; not independent detections.')
        enriched+=1;linked+=bool(grouped)
    ET.indent(root,space='  ');tree.write(output,encoding='utf-8',xml_declaration=True)
    return {'enriched':enriched,'linked':linked}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('manifold','results','source','output'): p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();print(json.dumps(enrich(a.manifold,a.results,a.source,a.output)))
