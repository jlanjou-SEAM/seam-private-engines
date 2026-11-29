"""New orchestration only; original native source is never edited."""
from pathlib import Path
import json, subprocess, sys, shutil, platform
P=Path(__file__).resolve().parent
R=P/'results'; R.mkdir(exist_ok=True)
W=P/'work'; W.mkdir(exist_ok=True)
if platform.system()=='Windows':
    raise SystemExit('Run in Linux/WSL: archived source hardcodes a Windows path; this harness uses it as a literal relative directory on Linux.')
root=W/r'C:\Continuum Database\continuum'
(root/'config').mkdir(parents=True,exist_ok=True); (root/'output').mkdir(exist_ok=True)
m=P/'input/continuum_master_72h.json'; original=m.read_bytes(); (root/'output/continuum_master_72h.json').write_bytes(original)
(root/'config/pipeline_config.json').write_text(json.dumps({'outputs':{'continuum_master':'output/continuum_master_72h.json'}}))
steps=[('step3',[sys.executable,'-B',str(P/'source/step3_volcanic_analysis_v77.py')]),('step4',[sys.executable,'-B',str(P/'source/continuum_step4_clustered_event_matrix.py'),str(root/'output/volcanic_manifold_analysis.json'),str(R/'SEAM_Event_Matrix.json'),str(R/'SEAM_Event_Matrix_Clusters.json')])]
lines=['Python: '+sys.version,'Platform: '+platform.platform(),'Working directory: '+str(W),'Input entries: '+str(len(json.loads(original)['entries']))]
for label,cmd in steps:
    out=subprocess.run(cmd,cwd=W,text=True,capture_output=True)
    log='COMMAND: '+repr(cmd)+'\n'+out.stdout+'\nSTDERR:\n'+out.stderr+'\nEXIT CODE: '+str(out.returncode)+'\n'
    (R/(label+'_execution.txt')).write_text(log); print(log,end=''); lines.append(log)
    if out.returncode: raise SystemExit(out.returncode)
shutil.copyfile(root/'output/volcanic_manifold_analysis.json',R/'volcanic_manifold_analysis.json')
assert original==m.read_bytes()==(root/'output/continuum_master_72h.json').read_bytes()
lines.append('Manifold byte equality: PASS')
(R/'native_transcript.txt').write_text('\n'.join(lines))
