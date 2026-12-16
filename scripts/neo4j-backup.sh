#!/usr/bin/env bash
set -euo pipefail

usage() {
  printf '%s\n' \
    "Usage: $0 backup | restore <backup-name>" \
    "Backup requires the desktop Neo4j database to be stopped." \
    "Restore loads only the project database into a new recovery directory."
}

if [[ ${1:-} == --help || ${1:-} == -h ]]; then
  usage
  exit 0
fi

if [[ ( ${1:-} == backup && $# == 1 ) || ( ${1:-} == restore && $# == 2 ) ]]; then
  action=$1
else
  usage >&2
  exit 2
fi

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
root=$(pwd -P)
if [[ ${OSTYPE:-} == msys* || ${OSTYPE:-} == cygwin* ]]; then
  root=$(cygpath -am "$root")
  export MSYS_NO_PATHCONV=1
fi

store="$root/neo4j-persistent"
backup_root="$store/backups"
image=neo4j:5-community
docker image inspect "$image" >/dev/null
runner=(docker run --rm --pull=never --network=none)

if [[ $action == backup ]]; then
  if [[ ! -d "$store/data/databases/neo4j" ]]; then
    printf 'Missing project database under %s/data\n' "$store" >&2
    exit 1
  fi
  mkdir -p -- "$backup_root"
  stamp=$(date -u +%Y%m%dT%H%M%SZ)
  dump_dir=$(mktemp -d "$backup_root/$stamp.XXXXXX")
  "${runner[@]}" \
    --volume "$store/data:/data" --volume "$dump_dir:/backups" \
    "$image" neo4j-admin database dump neo4j --to-path=/backups
  [[ -s "$dump_dir/neo4j.dump" ]]
  printf 'Backup available at %s\n' "$dump_dir"
else
  backup_name=$2
  if [[ ! $backup_name =~ ^[0-9]{8}T[0-9]{6}Z\.[a-zA-Z0-9]{6}$ ]]; then
    printf 'Use the backup directory name printed by the backup command.\n' >&2
    exit 2
  fi
  dump_dir="$backup_root/$backup_name"
  if [[ ! -s "$dump_dir/neo4j.dump" ]]; then
    printf 'Missing dump at %s/neo4j.dump\n' "$dump_dir" >&2
    exit 1
  fi
  mkdir -p -- "$store/restores"
  recovery_dir=$(mktemp -d "$store/restores/$backup_name.XXXXXX")
  "${runner[@]}" \
    --volume "$recovery_dir:/data" --volume "$dump_dir:/backups:ro" \
    "$image" neo4j-admin database load neo4j --from-path=/backups --overwrite-destination=false
  printf 'Recovered project database at %s\n' "$recovery_dir"
fi
