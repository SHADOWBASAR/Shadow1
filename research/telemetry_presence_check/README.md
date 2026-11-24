# Local telemetry presence check

From this directory, read one local UTF-8 JSON object (optional BOM). No network service, database, or deployment is needed.

```console
python presence.py status.json events a.b
python presence.py status.json --flag-path cpg_vector_table_status.present --count-path bq_corpus_vectors_persisted
```

Positional names are **literal top-level counters**: `a.b` reads the key `"a.b"`, never a child of `a`. With only positional fields the original flat JSON report is unchanged. Supply at least one field or typed path. When combining them, put positional fields before the options. Repeat either option for additional paths.

Typed paths split on literal dots into nonempty object keys. There is no wildcard, array indexing, or escape for embedded dots. When any typed path is requested, the report has separate `fields`, `flag_paths` and `count_paths` maps so identical query names cannot overwrite each other.

| Result state | Meaning |
| --- | --- |
| `parent_missing`, `parent_null`, `parent_wrong_type` | An intermediate key was absent, null, or not an object. The leaf was not observed. |
| `missing`, `null`, `wrong_type` | The leaf was absent, explicitly null, or not of the requested type. |
| `false`, `true` | An actual JSON boolean, only for a flag query. |
| `measured_zero`, `measured_positive` | A nonnegative JSON integer, provided as `count`. Negative values, booleans and decimals are not counters. |

Exit 0 means the report was produced, not that all queried values exist. No source strings, subobjects or unrequested values are returned. Invalid input (including a non-object root, duplicate keys anywhere after JSON escape decoding, and `NaN`/`Infinity`/`-Infinity`) returns exit 2 and no report.

Run the end-to-end CLI tests from the repository root:

```console
python -B research/telemetry_presence_check/test_presence.py -v
```
