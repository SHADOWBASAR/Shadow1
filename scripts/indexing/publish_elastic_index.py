"""Publish the allowlisted SHADOW source manifest to Elasticsearch Cloud."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath
from typing import Any, Iterable

SOURCE_EXTENSIONS = {
    ".bicep", ".c", ".cfg", ".cpp", ".cs", ".css", ".go", ".h", ".hpp",
    ".html", ".ini", ".java", ".js", ".jsx", ".json", ".jsonc", ".kt",
    ".kts", ".md", ".move", ".php", ".properties", ".proto", ".py", ".rb",
    ".rs", ".scss", ".sh", ".sql", ".svelte", ".tf", ".toml", ".ts", ".tsx",
    ".vue", ".xml", ".yaml", ".yml",
}
SPECIAL_FILENAMES = {"Dockerfile", "Makefile", "Justfile", "LICENSE", ".gitignore"}
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_BULK_BYTES = 4 * 1024 * 1024
INDEX_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,254}$")
SENSITIVE_NAME_RE = re.compile(
    r"(^\.env(?:\.|$)|credential|private[-_]?key|secret[-_]?file|"
    r"\.(?:pem|p12|pfx|signed-tx)$)",
    re.IGNORECASE,
)
PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
    re.DOTALL,
)
KNOWN_TOKEN_RE = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"glpat-[A-Za-z0-9_-]{20,}|xox[baprs]-[A-Za-z0-9-]{20,}|"
    r"AKIA[A-Z0-9]{16})\b"
)
ASSIGNMENT_SECRET_RE = re.compile(
    r"""(?ix)
    (["']?(?:api[_-]?key|access[_-]?token|client[_-]?secret|password|secret)["']?
    \s*[:=]\s*)
    (["'])(?!\$\{|YOUR_|<)[^"'\r\n]{8,}\2
    """
)


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def redact_secrets(text: str) -> str:
    """Redact common credential forms before source text leaves the repository."""
    text = PRIVATE_KEY_RE.sub("[REDACTED PRIVATE KEY]", text)
    text = KNOWN_TOKEN_RE.sub("[REDACTED TOKEN]", text)
    return ASSIGNMENT_SECRET_RE.sub(r"\1\2[REDACTED]\2", text)


def _validate_endpoint(endpoint: str) -> str:
    parsed = urllib.parse.urlsplit(endpoint)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("ELASTICSEARCH_URL must be an HTTPS endpoint without embedded credentials or query data")
    return endpoint.rstrip("/")


def _config(*, read_only: bool = False, environ: dict[str, str] | None = None) -> tuple[str, str, str]:
    env = os.environ if environ is None else environ
    endpoint = _validate_endpoint(env.get("ELASTICSEARCH_URL", "").strip())
    index = env.get("ELASTICSEARCH_INDEX", "").strip()
    key_name = "ELASTICSEARCH_READ_API_KEY" if read_only else "ELASTICSEARCH_WRITE_API_KEY"
    api_key = env.get(key_name, "").strip()
    if not INDEX_RE.fullmatch(index):
        raise ValueError("ELASTICSEARCH_INDEX must be a lowercase Elasticsearch index name")
    if not api_key:
        raise ValueError(f"{key_name} is required")
    return endpoint, index, api_key


def _request(
    method: str,
    url: str,
    api_key: str,
    *,
    body: bytes | None = None,
    content_type: str = "application/json",
    allow_not_found: bool = False,
) -> tuple[int, bytes]:
    request = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={
            "Authorization": f"ApiKey {api_key}",
            "Content-Type": content_type,
            "Accept": "application/json",
        },
    )
    opener = urllib.request.build_opener(NoRedirectHandler())
    try:
        with opener.open(request, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        if allow_not_found and error.code == 404:
            return error.code, b""
        raise RuntimeError(f"Elasticsearch request failed with HTTP {error.code}") from None


def _load_sidecar(path: Path) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    if not path.exists():
        return grouped
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            source_path = record.get("path") or record.get("from")
            if source_path:
                grouped.setdefault(source_path, []).append(record)
    return grouped


def build_documents(
    root: Path,
    manifest_path: Path,
    *,
    commit: str,
    system_index_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], int]:
    root = root.resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 1 or not isinstance(manifest.get("files"), list):
        raise ValueError("Unsupported clean-index manifest")
    if manifest.get("missing_include_dirs"):
        raise ValueError("Clean-index manifest reports missing allowlisted directories")

    symbols: dict[str, list[dict[str, Any]]] = {}
    imports: dict[str, list[dict[str, Any]]] = {}
    if system_index_dir:
        symbols = _load_sidecar(system_index_dir / "symbols.jsonl")
        for path, records in _load_sidecar(system_index_dir / "framework-symbols.jsonl").items():
            symbols.setdefault(path, []).extend(records)
        imports = _load_sidecar(system_index_dir / "imports.jsonl")

    generated_at = dt.datetime.now(dt.timezone.utc).isoformat()
    documents: list[dict[str, Any]] = []
    skipped = 0
    for record in manifest["files"]:
        rel = PurePosixPath(str(record.get("path", "")))
        if rel.is_absolute() or ".." in rel.parts or not rel.parts:
            raise ValueError("Clean-index manifest contains an unsafe path")
        if SENSITIVE_NAME_RE.search(rel.name):
            skipped += 1
            continue
        if rel.suffix.lower() not in SOURCE_EXTENSIONS and rel.name not in SPECIAL_FILENAMES:
            skipped += 1
            continue
        path = root.joinpath(*rel.parts)
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Allowlisted source is missing or is a symlink: {rel.as_posix()}")
        resolved = path.resolve()
        if root not in resolved.parents:
            raise ValueError(f"Allowlisted source escapes the repository: {rel.as_posix()}")
        raw = path.read_bytes()
        if len(raw) > MAX_FILE_BYTES:
            skipped += 1
            continue
        if len(raw) != record.get("bytes") or hashlib.sha256(raw).hexdigest() != record.get("sha256"):
            raise ValueError(f"Allowlisted source changed after manifest generation: {rel.as_posix()}")
        text = redact_secrets(raw.decode("utf-8-sig", errors="replace"))
        language = rel.suffix.lower().lstrip(".")
        documents.append(
            {
                "path": rel.as_posix(),
                "language": language,
                "content": text,
                "symbols": symbols.get(rel.as_posix(), []),
                "imports": imports.get(rel.as_posix(), []),
                "commit": commit,
                "current": False,
                "source_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "indexed_at": generated_at,
            }
        )
    if not documents:
        raise ValueError("The clean-index manifest contains no eligible source documents")
    return documents, skipped


def _bulk_lines(index: str, documents: Iterable[dict[str, Any]]) -> Iterable[bytes]:
    for document in documents:
        doc_id = hashlib.sha256(document["path"].encode("utf-8")).hexdigest()
        yield json.dumps({"index": {"_index": index, "_id": doc_id}}, separators=(",", ":")).encode()
        yield json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _ensure_index(endpoint: str, index: str, api_key: str) -> None:
    status, _ = _request("HEAD", f"{endpoint}/{index}", api_key, allow_not_found=True)
    if status == 404:
        mapping = {
            "mappings": {
                "properties": {
                    "path": {"type": "keyword"},
                    "language": {"type": "keyword"},
                    "content": {"type": "text"},
                    "symbols": {
                        "properties": {
                            "name": {"type": "text"},
                            "kind": {"type": "keyword"},
                            "path": {"type": "keyword"},
                            "line": {"type": "integer"},
                            "end_line": {"type": "integer"},
                        }
                    },
                    "imports": {"type": "object", "enabled": False},
                    "commit": {"type": "keyword"},
                    "current": {"type": "boolean"},
                    "source_sha256": {"type": "keyword"},
                    "indexed_at": {"type": "date"},
                }
            }
        }
        _request(
            "PUT",
            f"{endpoint}/{index}",
            api_key,
            body=json.dumps(mapping).encode("utf-8"),
        )


def publish_documents(
    documents: list[dict[str, Any]],
    *,
    endpoint: str,
    index: str,
    api_key: str,
) -> int:
    if not documents:
        raise ValueError("No Elastic documents to publish")
    commit = documents[0].get("commit")
    if not commit or any(document.get("commit") != commit for document in documents):
        raise ValueError("Elastic documents must all belong to one non-empty commit")
    _ensure_index(endpoint, index, api_key)
    _, inactive_response = _request(
        "POST",
        f"{endpoint}/{index}/_update_by_query?refresh=true&conflicts=proceed",
        api_key,
        body=json.dumps(
            {
                "query": {"term": {"current": True}},
                "script": {"source": "ctx._source.current = false", "lang": "painless"},
            }
        ).encode("utf-8"),
    )
    inactive_result = json.loads(inactive_response)
    if (
        inactive_result.get("failures")
        or inactive_result.get("timed_out")
        or inactive_result.get("version_conflicts", 0)
    ):
        raise RuntimeError("Elasticsearch could not deactivate the previous current index")
    batch: list[bytes] = []
    batch_size = 0
    indexed = 0

    def send(rows: list[bytes]) -> int:
        payload = b"\n".join(rows) + b"\n"
        _, response = _request(
            "POST",
            f"{endpoint}/_bulk?refresh=wait_for",
            api_key,
            body=payload,
            content_type="application/x-ndjson",
        )
        result = json.loads(response)
        if result.get("errors"):
            failed = sum(1 for item in result.get("items", []) if item.get("index", {}).get("error"))
            raise RuntimeError(f"Elasticsearch rejected {failed} bulk index operation(s)")
        return len(rows) // 2

    for line in _bulk_lines(index, documents):
        if batch and batch_size + len(line) + 1 > MAX_BULK_BYTES:
            indexed += send(batch)
            batch, batch_size = [], 0
        batch.append(line)
        batch_size += len(line) + 1
    if batch:
        indexed += send(batch)
    _, activation_response = _request(
        "POST",
        f"{endpoint}/{index}/_update_by_query?refresh=true&conflicts=proceed",
        api_key,
        body=json.dumps(
            {
                "query": {"term": {"commit": commit}},
                "script": {"source": "ctx._source.current = true", "lang": "painless"},
            }
        ).encode("utf-8"),
    )
    activation_result = json.loads(activation_response)
    if (
        activation_result.get("failures")
        or activation_result.get("timed_out")
        or activation_result.get("version_conflicts", 0)
        or activation_result.get("updated") != indexed
    ):
        raise RuntimeError("Elasticsearch could not activate the new project index")
    return indexed


def search_index(query: str, top_k: int = 5) -> dict[str, Any]:
    if not query.strip() or len(query) > 500:
        raise ValueError("query must contain 1 to 500 characters")
    if isinstance(top_k, bool) or not isinstance(top_k, int):
        raise ValueError("top_k must be an integer")
    top_k = max(1, min(top_k, 10))
    endpoint, index, api_key = _config(read_only=True)
    body = {
        "size": top_k,
        "_source": ["path", "language", "commit"],
        "query": {
            "bool": {
                "filter": [{"term": {"current": True}}],
                "must": [
                    {
                        "multi_match": {
                            "query": query,
                            "fields": ["path^4", "symbols.name^3", "content"],
                            "type": "best_fields",
                        }
                    }
                ],
            }
        },
        "highlight": {
            "number_of_fragments": 2,
            "fragment_size": 900,
            "pre_tags": [""],
            "post_tags": [""],
            "fields": {"content": {}},
        },
    }
    _, response = _request(
        "POST",
        f"{endpoint}/{index}/_search",
        api_key,
        body=json.dumps(body).encode("utf-8"),
    )
    result = json.loads(response)
    hits = result.get("hits", {}).get("hits", [])
    return {
        "index": index,
        "count": len(hits),
        "results": [
            {
                **(hit.get("_source") or {}),
                "snippets": hit.get("highlight", {}).get("content", []),
            }
            for hit in hits
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--system-index-dir", type=Path)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()

    endpoint, index, api_key = _config()
    documents, skipped = build_documents(
        args.root, args.manifest, commit=args.commit, system_index_dir=args.system_index_dir
    )
    indexed = publish_documents(documents, endpoint=endpoint, index=index, api_key=api_key)
    print(json.dumps({"indexed_documents": indexed, "skipped_files": skipped, "index": index}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
