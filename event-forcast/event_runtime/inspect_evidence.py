"""Evidence traversal helper for the AI, NOT a general SEAM answer resolver.
Visits all retained entry trees, decodes JSON strings and recovers complete objects
from truncated JSON. Preserves paths and full matching observations. Does not
assign physical meaning to arbitrary values or change the input.
"""
import json, collections, re
from pathlib import Path
P=Path(__file__).resolve().parent; R=P/'results'; R.mkdir(exist_ok=True)
m=json.loads((P/'input/continuum_master_72h.json').read_bytes())
decoder=json.JSONDecoder(); audit=[]; occurrences=[]; feeds=[]; trajectories=[]

def complete_fragments(s):
    # Only for JSON-looking strings that fail full parsing. Scan outside quoted
    # strings and try complete objects/arrays at original character offsets.
    i=0; quoted=False
    while i<len(s):
        c=s[i]
        if quoted:
            if c=='\\': i+=2; continue
            if c=='"': quoted=False
        elif c=='"': quoted=True
        elif c in '{[':
            try: value,end=decoder.raw_decode(s,i)
            except (ValueError,RecursionError): pass
            else:
                yield i,end,value; i=end; continue
        i+=1

def visit(obj,path,idx,ctx,stats):
    stats['nodes']+=1
    if isinstance(obj,dict):
        if 'url' in obj and ('payload_preview' in obj or 'payload' in obj or 'bytes_read' in obj):
            ctx={**ctx,'url':obj.get('url'),'capture_utc':obj.get('captured_utc',obj.get('fetched_utc'))}
        if obj.get('type')=='FeatureCollection' and isinstance(obj.get('features'),list):
            feeds.append({'entry':idx,'path':path,'context':ctx,'metadata':obj.get('metadata'),'feature_count':len(obj['features'])})
        props=obj.get('properties'); geom=obj.get('geometry')
        if (isinstance(props,dict) and isinstance(geom,dict) and obj.get('id') is not None and props.get('type')=='earthquake' and geom.get('type')=='Point' and isinstance(geom.get('coordinates'),list) and len(geom['coordinates'])>=3):
            occurrences.append({'entry':idx,'path':path,'context':ctx,'event':obj})
        if isinstance(obj.get('lunar_j2000_position'),dict) and obj.get('date') and obj.get('identifier'):
            trajectories.append({'entry':idx,'path':path,'context':ctx,'observation':obj})
        for k,v in obj.items(): visit(v,path+'/'+str(k).replace('~','~0').replace('/','~1'),idx,ctx,stats)
    elif isinstance(obj,list):
        for i,v in enumerate(obj): visit(v,path+'/'+str(i),idx,ctx,stats)
    elif isinstance(obj,str):
        stats['strings']+=1; s=obj.lstrip()
        if not s.startswith(('{','[')): return
        try: parsed=json.loads(s)
        except (ValueError,RecursionError):
            stats['partial_json']+=1
            for start,end,value in complete_fragments(s):
                stats['complete_fragments']+=1; visit(value,path+f'/@fragment[{start}:{end}]',idx,ctx,stats)
        else:
            stats['decoded_json']+=1; visit(parsed,path+'/@decoded',idx,ctx,stats)
for i,e in enumerate(m['entries']):
    stats=collections.Counter(); ctx={'family':e.get('source_family'),'source_file':e.get('source_file'),'source_set':e.get('source_set')}
    visit(e,f'/entries/{i}',i,ctx,stats); audit.append({'entry':i,'context':ctx,**stats})
# Preserve all occurrences, reconcile by recorded event identifier. The two
# serialized representations of one entry are not independent measurements.
groups=collections.defaultdict(list)
for o in occurrences: groups[str(o['event']['id'])].append(o)
# Only recorded captures of this exact hour feed qualify for the worked example.
hour='https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_hour.geojson'
hour_ids=sorted({str(o['event']['id']) for o in occurrences if o['context'].get('url')==hour})
summary=[]
for id in hour_ids:
    os=groups[id]; variants=collections.defaultdict(list)
    for o in os:
        e=o['event']; pr=e['properties']; co=e['geometry']['coordinates']
        v=(pr.get('time'),pr.get('place'),co[0],co[1],co[2],pr.get('mag'),pr.get('magType'))
        variants[v].append({'entry':o['entry'],'path':o['path'],'context':o['context']})
    summary.append({'id':id,'occurrence_count':len(os),'distinct_entries':sorted({o['entry'] for o in os}),'variants':[{'time_ms':v[0],'place':v[1],'longitude':v[2],'latitude':v[3],'depth_km':v[4],'magnitude':v[5],'magnitude_type':v[6],'references':rs} for v,rs in variants.items()]})
output={'scope':'All 232 retained entry trees; JSON-looking strings decoded or salvaged; non-JSON content retained but not interpreted exhaustively.','entries_visited':len(audit),'counts':dict(sum((collections.Counter({k:v for k,v in a.items() if isinstance(v,int) and k!='entry'}) for a in audit),collections.Counter())),'earthquake_occurrences':len(occurrences),'distinct_event_ids':len(groups),'hour_feed_metadata':[f for f in feeds if f['context'].get('url')==hour],'hour_example':summary,'lunar_samples':len({o['observation']['identifier'] for o in trajectories}),'lunar_occurrences':len(trajectories)}
for name,data in [('entry_traversal_audit',audit),('earthquake_observations',occurrences),('feed_metadata',feeds),('lunar_observations',trajectories),('resolution_evidence',output)]:
    (R/(name+'.json')).write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({k:v for k,v in output.items() if k not in ('hour_example','hour_feed_metadata')},indent=2))
for row in summary:
    print(row['id'],row['distinct_entries'],[(v['place'],v['latitude'],v['longitude'],v['depth_km'],v['magnitude'],v['magnitude_type']) for v in row['variants']])
