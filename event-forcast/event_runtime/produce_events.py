"""Frontend orchestration and XML serialization only. No SEAM resolution logic."""
import argparse, collections, datetime, json, shutil, subprocess, sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / 'input' / 'continuum_master_72h.json'
RESULTS = ROOT / 'results'
PREFIX = {'volcanic':'vol','seismic':'sei','severe_weather':'svr','flood':'fld','tornadic':'tor','wildfire':'fir','winter_weather':'wnt','rf_disruption':'rfd','geomagnetic':'geo','drought':'drt'}
RATINGS = {'MONITOR':'NORMAL','FOLLOW':'ADVISORY','TARGET':'WATCH','HARD LOCK':'WARNING'}

def node(parent, name, value=None, **attrs):
    el = ET.SubElement(parent, name, {k:str(v) for k,v in attrs.items()})
    if value is not None: el.text = str(value)
    else: el.set('status', 'unresolved')
    return el

def section(parent, name, **attrs):
    return ET.SubElement(parent, name, {k:str(v) for k,v in attrs.items()})

def utc_ms(ms):
    return datetime.datetime.fromtimestamp(ms/1000, datetime.timezone.utc).isoformat().replace('+00:00','Z') if ms is not None else None

def location(e, lat=None, lon=None, locality=None, role='native-reference-not-forecast'):
    loc=section(e,'localization',level='regional-candidate' if lat is not None and role.startswith('native') else 'observed-point' if lat is not None else 'unresolved')
    ex=section(loc,'expectation',centerRole=role)
    node(ex,'region'); node(ex,'latitude',lat if role.startswith('native') else None,unit='degrees'); node(ex,'longitude',lon if role.startswith('native') else None,unit='degrees'); node(ex,'radius',unit='km')
    ref=section(loc,'eventLocation',coordinateRole=role)
    for name,value in [('region',None),('country',None),('stateOrProvince',None),('cityOrLocality',locality),('latitude',lat),('longitude',lon)]: node(ref,name,value)

def progression(e,state=None,phi=None,acc=None):
    p=section(e,'progression'); node(p,'state',state); node(p,'publicRating',RATINGS.get(state)); node(p,'coherence',phi,scale='0-1'); node(p,'reinforcementAcceleration',acc); node(p,'trendDirection'); node(p,'pointOfNoReturn'); section(p,'history',status='single-snapshot' if state else 'unavailable')
    t=section(e,'track',status='unresolved'); node(t,'direction'); node(t,'speed'); node(t,'observedUtc')

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('manifold',nargs='?',type=Path,help='Full supplied Manifold JSON; default uses input/continuum_master_72h.json')
    args=ap.parse_args()
    if args.manifold and args.manifold.resolve()!=INPUT.resolve():
        raw=args.manifold.read_bytes(); json.loads(raw); INPUT.parent.mkdir(exist_ok=True); INPUT.write_bytes(raw)
    original=INPUT.read_bytes(); man=json.loads(original)
    if not isinstance(man.get('entries'),list): raise SystemExit('Expected native Manifold object containing entries list.')
    RESULTS.mkdir(exist_ok=True)
    for name in ('SEAM_Event_List.xml','earthquake_observations.json','SEAM_Event_Matrix_Clusters.json','volcanic_manifold_analysis.json'):
        (RESULTS/name).unlink(missing_ok=True)
    for script in ('run_native.py','inspect_evidence.py'):
        result=subprocess.run([sys.executable,'-B',str(ROOT/script)],cwd=ROOT,text=True,capture_output=True)
        (RESULTS/(script+'.log')).write_text(result.stdout+'\nSTDERR:\n'+result.stderr+'\nEXIT CODE: '+str(result.returncode)+'\n')
        print(result.stdout,end=''); print(result.stderr,end='',file=sys.stderr); result.check_returncode()
    assert INPUT.read_bytes()==original
    clusters=json.loads((RESULTS/'SEAM_Event_Matrix_Clusters.json').read_text())['clusters']
    matches={m['event_id']:m for m in json.loads((RESULTS/'volcanic_manifold_analysis.json').read_text())['matches']}
    observations=json.loads((RESULTS/'earthquake_observations.json').read_text())
    root=ET.Element('seamEventList',schemaVersion='1.0-draft',manifoldUtc=str(man.get('generated_utc','unresolved')),mode='native-return-projection',operationalAlert='false')
    meta=section(root,'metadata'); node(meta,'purpose','Native cluster and existing earthquake evidence projection; AI physical resolution remains separate.'); node(meta,'identityPolicy','Native cluster IDs are snapshot-local. Public candidate IDs are provisional; no cross-snapshot event matching is inferred. Earthquake provider IDs are retained for reconciliation.'); node(meta,'localizationPolicy','Native coordinates are reference coordinates, not forecast centers. Cluster spread is not expectation radius.'); node(meta,'trendPolicy','One snapshot does not establish trend or commitment.'); node(meta,'ratingMapping','MONITOR=NORMAL; FOLLOW=ADVISORY; TARGET=WATCH; HARD LOCK=WARNING; not official agency alerts.')
    events=section(root,'events'); native=section(root,'nativeClusters'); counts=collections.Counter(); year=str(man.get('generated_utc',''))[2:4]; year=year if year.isdigit() else '00'
    # IDs allocated locally, never presented as recovered persistent registry.
    def event(regime,desc,kind):
        pref=PREFIX.get(regime,'unk')+'unk'+year; counts[pref]+=1; eid=pref+f'{counts[pref]:04d}'
        e=section(events,'event',id=eid,regime=regime,recordKind=kind,idStatus='provisional-snapshot-local'); node(e,'phenomenon',desc); return e,eid
    for c in clusters:
        regime=c['primary_regime']; e,eid=event(regime,regime.replace('_',' ')+' structural candidate; physical subtype unresolved','native-cluster-candidate')
        node(e,'eventStatus','unresolved'); location(e,c.get('latitude'),c.get('longitude')); progression(e,c.get('lock_state'),c.get('seam_phi'),c.get('reinforcement_acceleration')); node(e,'clusterRef',c['cluster_id'])
        nc=section(native,'cluster',id=c['cluster_id'],registryId=eid)
        for k,v in c.items():
            if k=='cluster_id': continue
            if isinstance(v,list):
                lst=section(nc,k)
                for item in v: node(lst,'item',item if not isinstance(item,(dict,list)) else json.dumps(item,ensure_ascii=False))
            else: node(nc,k,v)
        for child in c['child_event_ids']:
            m=matches[child]; ch=section(nc,'child',id=child); node(ch,'seam_phi',m.get('seam_phi'))
            for ref in m.get('source_refs',[]): node(ch,'sourceRef',ref)
    groups=collections.defaultdict(list)
    for o in observations: groups[str(o['event']['id'])].append(o)
    for key,group in sorted(groups.items()):
        o=max(group,key=lambda x:x['event']['properties'].get('updated') or 0); f=o['event']; p=f['properties']; lon,lat,dep=f['geometry']['coordinates'][:3]
        e,eid=event('seismic','Earthquake','historical-observation'); node(e,'eventStatus','reported-observation'); location(e,lat,lon,p.get('place'),role='epicenter'); progression(e)
        obs=section(e,'observation',utc=utc_ms(p.get('time')) or 'unresolved'); node(obs,'magnitude',p.get('mag'),type=p.get('magType') or 'unresolved'); node(obs,'depth',dep,unit='km'); node(obs,'sourceRef',key,provider='recorded-feed',manifoldPath=o['path']); node(obs,'retainedOccurrenceCount',len(group))
        refs=section(obs,'retainedReferences')
        for record in group: node(refs,'sourcePath',record['path'])
    section(meta,'recordCounts',historicalObservations=len(groups),nativeClusterCandidates=len(clusters),totalRegistryRecords=len(groups)+len(clusters))
    ET.indent(root,space='  '); dest=RESULTS/'SEAM_Event_List.xml'; ET.ElementTree(root).write(dest,encoding='utf-8',xml_declaration=True)
    parsed=ET.parse(dest); ids=[e.get('id') for e in parsed.findall('./events/event')]; assert len(set(ids))==len(ids)
    print(f'XML written: {dest}; {len(clusters)} native clusters, {len(groups)} recovered earthquake identities; Manifold unchanged.')

if __name__=='__main__': main()
