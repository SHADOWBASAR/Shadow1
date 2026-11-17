import pathlib,json,hashlib,tarfile,xml.etree.ElementTree as ET,datetime
r=pathlib.Path(r'C:\Users\User\Desktop\Shadow1');o=r/'artifacts/openclaw-vm-python-backends-2026-11-17/current-source'
with tarfile.open(o/'evidence.tar.gz') as t:t.extractall(o,filter='data')
h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
for line in (o/'evidence.sha256').read_text().splitlines():
 digest,name=line.split(maxsplit=1);assert h(o/name)==digest,(name,'copyback mismatch')
b=json.loads((o/'before.json').read_text());a={f:h(r/f) for f in b};(o/'after.json').write_text(json.dumps(a,indent=2))
for f,digest in b.items():assert h(o/'source'/f)==digest
vm={line.split(maxsplit=1)[1].removeprefix('./'):line.split()[0] for line in (o/'source_before.sha256').read_text().splitlines()}
assert vm==b
assert (o/'source_before.sha256').read_bytes()==(o/'source_after.sha256').read_bytes()
x=ET.parse(o/'junit.xml');cases=list(x.iter('testcase'));counts=dict(tests=len(cases),failures=len(list(x.iter('failure'))),errors=len(list(x.iter('error'))),skipped=len(list(x.iter('skipped'))));counts['passed']=counts['tests']-counts['failures']-counts['errors']-counts['skipped']
entry=dict(generated_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),scope='Current local source, isolated seeded calibration only; exactly four Kuzu/Z3 tests',vm='shadow-control',project='shadow-511912',zone='europe-west3-a',account='silaeren2018@protonmail.com',transport='IAP',scratch='/mnt/disks/shadow-data/scratch/openclaw_vm_python_backends_20261117/current_20261117T001940Z',environment=json.loads((o/'environment.json').read_text()),command=(o/'run.sh').read_text().split('set +e\n')[1].split('\nRC=')[0],input_sha256_before=b,input_sha256_after=a,concurrent_edits=[f for f in b if b[f]!=a[f]],vm_source_unchanged=True,local_vm_source_hashes_match=True,counts=counts,exit_code=int((o/'exit_code.txt').read_text()),artifact_sha256={p.name:h(p) for p in o.iterdir() if p.is_file() and p.name!='report.json'},source_evidence='artifacts/openclaw-vm-python-backends-2026-11-17/current-source/source',initializer_import_closure='Additional source copies strictly required by unmodified sui_audit_workflow/__init__.py transitive imports; no stubs or altered init',independent_review_caveat='Historical EDA5D455 pass did not bind current E66F87F5 source. This rerun binds the retained current snapshot only. Earlier live-acceptance wording is overstated: historical real-store scalar sample is not live four-format graph-edge acceptance, closed-loop acceptance, or verified vulnerabilities. Existing assertions still have the independent review content/topology limitations; no code changes authorized.',live_graph_acceptance=False,verified_vulnerabilities=False,no_installs=True,no_live_stores=True,blockers=[])
(o/'report.json').write_text(json.dumps(entry,indent=2)+'\n')
entry['report_sha256']=h(o/'report.json')
p=r/'docs/reports/openclaw-vm-python-backends-2026-11-17.json';original=p.read_bytes();data=json.loads(original.decode('utf-8-sig'));data['current_source_rerun']=entry
assert p.read_bytes()==original,'Concurrent report edit; do not overwrite'
p.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
assert json.loads(p.read_text())['current_source_rerun']['counts']==counts
print(json.dumps(dict(counts=counts,report_sha256=entry['report_sha256'],concurrent_edits=entry['concurrent_edits'],evidence_hashes=entry['artifact_sha256']),indent=2))
