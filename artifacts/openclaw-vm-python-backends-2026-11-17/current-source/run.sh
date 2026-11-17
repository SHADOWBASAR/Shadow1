set -eu
S=/mnt/disks/shadow-data/scratch/openclaw_vm_python_backends_20261117/current_20261117T001940Z
P=/mnt/disks/shadow-data/scratch/openclaw_vm_python_backends_20261117/venv/bin/python
mkdir "$S"
mkdir "$S/source" "$S/out"
tar -xzf "${S}.tar.gz" -C "$S/source"
cd "$S/source"
find . -type f -exec sha256sum {} \; | sort > "$S/out/source_before.sha256"
export PYTHONPATH="$S/source" PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
"$P" -c 'import sys,json,kuzu,z3,pandas,pyarrow,networkx,pytest; print(json.dumps(dict(interpreter=sys.executable,python=sys.version,kuzu=kuzu.__version__,z3=z3.get_version_string(),pandas=pandas.__version__,arrow=pyarrow.__version__,networkx=networkx.__version__,pytest=pytest.__version__),indent=2))' > "$S/out/environment.json"
"$P" -m pip freeze > "$S/out/freeze.txt"
set +e
"$P" -m pytest -v -p no:cacheprovider --basetemp="$S/tmp" --junitxml="$S/out/junit.xml" tests/test_v11_dataflow_domain_openclaw.py::test_kuzu_canonical_30_defect_classes_and_14_protocols tests/test_v11_dataflow_domain_openclaw.py::test_kuzu_movy_ingest_and_8_skry_tables tests/test_v11_dataflow_domain_openclaw.py::test_kuzu_dual_graph_and_4_formats_export tests/test_v11_dataflow_domain_openclaw.py::test_z3_formal_prover_dom_069_to_074 > "$S/out/pytest.log" 2>&1
RC=$?
set -e
echo "$RC" > "$S/out/exit_code.txt"
find . -type f -exec sha256sum {} \; | sort > "$S/out/source_after.sha256"
cd "$S/out"
sha256sum environment.json freeze.txt junit.xml pytest.log source_before.sha256 source_after.sha256 exit_code.txt > evidence.sha256
cat environment.json pytest.log evidence.sha256
tar -czf "$S/evidence.tar.gz" -C "$S/out" .
