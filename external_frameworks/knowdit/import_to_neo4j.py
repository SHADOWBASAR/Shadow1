import os
import argparse
import subprocess
import json
import logging
import re
import sys
from pathlib import Path
from typing import Sequence

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SRC_ROOT = _REPO_ROOT / "src"
if _SRC_ROOT.is_dir() and str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))

from sui_audit_workflow.neo4j_auth import neo4j_driver_auth  # noqa: E402
from neo4j import GraphDatabase

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

_ALLOWED_SUI_SUBCOMMANDS = {
    ("--version",),
    ("move", "build"),
}
_ALLOWED_MOVESCANNER_FLAGS_WITH_VALUE = {"-p", "-s", "-o"}
_ALLOWED_MOVESCANNER_STANDALONE_FLAGS = {"--skip-build"}
_FORBIDDEN_ARG_PATTERN = re.compile(r"[;&|`$\r\n\x00]")


def resolve_safe_path(raw_path: str, base_dir: Path, must_exist: bool = False) -> Path:
    """Resolves `raw_path` under `base_dir` and fails closed on path traversal."""
    if not raw_path or "\x00" in raw_path:
        raise ValueError(f"Invalid path argument: {raw_path!r}")
    base_resolved = base_dir.resolve()
    candidate = (base_resolved / raw_path).resolve()
    if not candidate.is_relative_to(base_resolved):
        raise ValueError(f"Path traversal rejected: {raw_path!r} escapes {base_resolved}")
    if must_exist and not candidate.exists():
        raise FileNotFoundError(f"Required path does not exist: {candidate}")
    return candidate


def validate_command_args(command_args: Sequence[str]) -> list[str]:
    """Validates executable and arguments against an explicit allowlist (no shell)."""
    if not isinstance(command_args, (list, tuple)) or not command_args:
        raise ValueError("Command must be a non-empty list or tuple of strings.")
    validated: list[str] = []
    for token in command_args:
        if not isinstance(token, str) or not token:
            raise ValueError(f"Invalid command token: {token!r}")
        if _FORBIDDEN_ARG_PATTERN.search(token):
            raise ValueError(f"Forbidden shell metacharacter in command token: {token!r}")
        validated.append(token)

    exe = validated[0]
    rest = validated[1:]
    if exe == "sui":
        if tuple(rest) not in _ALLOWED_SUI_SUBCOMMANDS:
            raise ValueError(f"Disallowed sui subcommand arguments: {rest!r}")
    elif exe == "./target/release/MoveScanner":
        idx = 0
        while idx < len(rest):
            flag = rest[idx]
            if flag in _ALLOWED_MOVESCANNER_STANDALONE_FLAGS:
                idx += 1
            elif flag in _ALLOWED_MOVESCANNER_FLAGS_WITH_VALUE:
                if idx + 1 >= len(rest):
                    raise ValueError(f"Missing value for MoveScanner flag {flag}")
                val = rest[idx + 1]
                if val.startswith("-"):
                    raise ValueError(f"Invalid path value for {flag}: {val!r}")
                idx += 2
            else:
                raise ValueError(f"Disallowed MoveScanner argument: {flag!r}")
    else:
        raise ValueError(f"Disallowed executable: {exe!r}")

    return validated


def run_command(command, cwd=None):
    """Runs an allowlisted argv command without a shell and checks for errors."""
    validated_args = validate_command_args(command)
    resolved_cwd = None
    if cwd is not None:
        cwd_path = Path(cwd).resolve()
        if not cwd_path.is_dir():
            raise ValueError(f"Working directory does not exist: {cwd_path}")
        resolved_cwd = str(cwd_path)

    logging.info("Running command: %s", validated_args)
    try:
        result = subprocess.run(
            validated_args,
            shell=False,
            cwd=resolved_cwd,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        return result.stdout
    except subprocess.CalledProcessError as e:
        logging.error(f"Command failed: {e.stderr}")
        raise


def build_move_project(project_path):
    """Attempts to build the Move project to generate bytecode."""
    project_dir = Path(project_path).resolve()
    move_toml_path = project_dir / "Move.toml"

    # If explicit Move project
    if move_toml_path.is_file():
        logging.info(f"Found Move.toml in {project_dir}. Building...")
        try:
            # Check if sui is installed
            run_command(["sui", "--version"])
            # Build
            run_command(["sui", "move", "build"], cwd=project_dir)
            logging.info("Build successful.")
        except FileNotFoundError:
            logging.error("Error: 'sui' command not found. Please install Sui CLI.")
            raise
        except subprocess.CalledProcessError as e:
            logging.error(f"Build failed: {e.stderr}")
            raise RuntimeError("Project build failed. Cannot proceed without bytecode.")
    else:
        logging.warning(f"No Move.toml found in {project_dir}. Assuming bytecode files are manually placed.")


def find_bytecode_dir(project_path):
    """Finds the directory containing .mv files to scan."""
    project_dir = Path(project_path).resolve()
    # After build, artifacts are usually in build/
    build_dir = (project_dir / "build").resolve()

    if build_dir.is_relative_to(project_dir) and build_dir.exists():
        # Recursive scanner will handle subdirectories in build/
        return str(build_dir)

    # Check if user passed a raw bytecode dir
    return str(project_dir)

def import_to_neo4j(uri, user, password, project_name, graph_data):
    """Imports graph data into Neo4j."""
    driver = GraphDatabase.driver(uri, auth=neo4j_driver_auth(uri, (user, password)))
    
    def create_nodes_and_edges(tx, data):
        # 1. Project Namespace handling
        
        def to_global_id(local_id):
            return f"{project_name}:{local_id}"

        # 2. Project Node
        tx.run("MERGE (p:Project {name: $name})", name=project_name)

        # 3. Analyze Nodes & Edges to finding Ghost Nodes
        known_ids = set()
        for node in data.get("nodes", []):
            known_ids.add(node.get("id"))
        
        ghost_node_types = {} # id -> set(types)

        # 3.1 scan edges to find unknown targets
        for edge in data.get("edges", []):
            target_id = edge.get("to")
            if target_id not in known_ids:
                # Ghost Node detected
                edge_type = edge.get("type", "RELATED_TO")
                if target_id not in ghost_node_types:
                    ghost_node_types[target_id] = set()
                
                # Infer type
                if edge_type == "Calls":
                    ghost_node_types[target_id].add("Function")
                elif edge_type in ["Packs", "Unpacks", "Acquires"]:
                    ghost_node_types[target_id].add("Struct")

        # 4. Create Ghost Nodes
        logging.info(f"Creating {len(ghost_node_types)} Ghost Nodes...")
        for gid, types in ghost_node_types.items():
            global_id = to_global_id(gid)
            labels = ":External"
            if "Function" in types:
                labels += ":Function"
            if "Struct" in types:
                labels += ":Struct"
            
            # Create Ghost + Link to Project
            query = f"""
            MERGE (n{labels} {{id: $id}})
            ON CREATE SET n.name = $name, n.is_external = true, n.project = $project
            MERGE (p:Project {{name: $project}})
            MERGE (p)-[:INCLUDES]->(n)
            """
            tx.run(query, id=global_id, name=gid, project=project_name)

        # 5. Process Known Nodes
        def _process_module(tx, node):
            global_id = to_global_id(node['id'])
            props = {k: v for k, v in node.items() if k != "type" and k != "id"}
            query = """
            MERGE (n:Module {id: $id})
            ON CREATE SET n += $props, n.project = $project
            ON MATCH SET n += $props
            MERGE (p:Project {name: $project})
            MERGE (p)-[:INCLUDES]->(n)
            """
            tx.run(query, id=global_id, props=props, project=project_name)

        def _process_struct(tx, node):
            global_id = to_global_id(node['id'])
            props = {k: v for k, v in node.items() if k != "type" and k != "id"}
            
            # Explicit Booleans for abilities
            abilities = set(props.get("abilities", []))
            for ability in ["key", "store", "copy", "drop"]:
                props[f"is_{ability}"] = (ability in abilities)
            
            # Source code handlinzg
            source_code = node.get("source", "")
            props['source_code'] = source_code
            if 'source' in props: del props['source']

            query = """
            MERGE (n:Struct {id: $id})
            ON CREATE SET n += $props, n.project = $project
            ON MATCH SET n += $props
            MERGE (p:Project {name: $project})
            MERGE (p)-[:INCLUDES]->(n)
            """
            tx.run(query, id=global_id, props=props, project=project_name)

        def _process_function(tx, node):
            global_id = to_global_id(node['id'])
            props = {k: v for k, v in node.items() if k != "type" and k != "id"}
            
            source_code = node.get("source", "")
            props['source_code'] = source_code
            if 'source' in props: del props['source']

            # Derived description
            name = props.get("name", "")
            module_id = props.get("module_id", "")
            props['node_description'] = f"Function {name} defined in {module_id}. Code: {source_code}"

            query = """
            MERGE (n:Function {id: $id})
            ON CREATE SET n += $props, n.project = $project
            ON MATCH SET n += $props
            MERGE (p:Project {name: $project})
            MERGE (p)-[:INCLUDES]->(n)
            """
            tx.run(query, id=global_id, props=props, project=project_name)

        logging.info("Creating Internal Nodes...")
        for node in data.get("nodes", []):
            node_type = node.get("type", "Unknown")
            if node_type == "Function":
                _process_function(tx, node)
            elif node_type == "Struct":
                _process_struct(tx, node)
            elif node_type == "Module":
                _process_module(tx, node)
            else:
                # Generic
                global_id = to_global_id(node['id'])
                props = {k: v for k, v in node.items() if k != "type" and k != "id"}
                query = f"""
                MERGE (n:{node_type} {{id: $id}}) 
                SET n += $props, n.project = $project
                MERGE (p:Project {{name: $project}})
                MERGE (p)-[:INCLUDES]->(n)
                """
                tx.run(query, id=global_id, props=props, project=project_name)

        # 6. Process Edges
        logging.info("Creating Edges...")
        for edge in data.get("edges", []):
            edge_type = edge.get("type", "RELATED_TO")
            source_id = to_global_id(edge.get("from"))
            target_id = to_global_id(edge.get("to"))
            
            if not edge.get("from") or not edge.get("to"): continue
            
            # Use MERGE for relationship
            query = f"""
            MATCH (a {{id: $source_id}})
            MATCH (b {{id: $target_id}})
            MERGE (a)-[r:{edge_type}]->(b)
            """
            tx.run(query, source_id=source_id, target_id=target_id)

    
    with driver.session() as session:
        session.execute_write(create_nodes_and_edges, graph_data)
    
    driver.close()
    logging.info("Import completed successfully.")

def main():
    parser = argparse.ArgumentParser(description="MoveScanner Automation Script")
    parser.add_argument("project_path", help="Path to the Move project directory")
    parser.add_argument("--project-name", required=True, help="Unique name for the project (Namespace)")

    parser.add_argument("--neo4j-uri", default="bolt://localhost:7687", help="Neo4j URI")
    parser.add_argument("--neo4j-user", default="neo4j", help="Neo4j User")
    parser.add_argument("--neo4j-pass", default="password", help="Neo4j Password")
    parser.add_argument("--output-dir", default="./res", help="Output directory for JSON")
    
    args = parser.parse_args()
    if not re.match(r'^[a-zA-Z0-9_]+$', args.project_name):
        logging.error("Project name must contain only alphanumeric characters and underscores.")
        return

    workspace_root = Path(os.environ.get("KNOWDIT_WORKSPACE_ROOT", os.getcwd())).resolve()
    output_root = Path.cwd().resolve()
    try:
        project_dir = resolve_safe_path(args.project_path, workspace_root, must_exist=True)
        if not project_dir.is_dir():
            raise ValueError(f"Project path is not a directory: {project_dir}")
        output_dir = resolve_safe_path(args.output_dir, output_root, must_exist=False)
        output_json = resolve_safe_path("output.json", output_dir, must_exist=False)
        graph_json = resolve_safe_path("output_graph.json", output_dir, must_exist=False)
    except (ValueError, FileNotFoundError) as exc:
        logging.error("Path validation failed: %s", exc)
        return

    # 1. Build Project
    build_move_project(project_dir)

    # 2. Determine Bytecode Path
    bytecode_path = find_bytecode_dir(project_dir)
    if not Path(bytecode_path).resolve().is_relative_to(project_dir):
        logging.error("Bytecode path escapes project directory: %s", bytecode_path)
        return
    logging.info(f"Scanning bytecode in: {bytecode_path}")

    # 3. Run Scanner
    # Ensure output dir exists
    output_dir.mkdir(parents=True, exist_ok=True)

    # Use cargo run or binary
    scanner_bin = "./target/release/MoveScanner"
    run_command(
        [
            scanner_bin,
            "-p",
            str(bytecode_path),
            "-s",
            str(project_dir),
            "--skip-build",
            "-o",
            str(output_json),
        ]
    )

    # 4. Read Graph JSON
    if not graph_json.is_file():
        logging.error(f"Graph file not found: {graph_json}")
        return

    with graph_json.open('r', encoding='utf-8') as f:
        graph_data = json.load(f)

    # 5. Import to Neo4j
    try:
        import_to_neo4j(args.neo4j_uri, args.neo4j_user, args.neo4j_pass, args.project_name, graph_data)
    except Exception as e:
        logging.error(f"Neo4j Import Failed: {e}")

if __name__ == "__main__":
    main()
