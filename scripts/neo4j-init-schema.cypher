// After the desktop database starts, run from a terminal and enter its password:
// docker exec -it sui-desktop-neo4j cypher-shell -d neo4j -u neo4j --file /schema/neo4j-init-schema.cypher
// Uniqueness constraints also create backing range indexes over stable identifiers.
CREATE CONSTRAINT desktop_crate_id IF NOT EXISTS FOR (n:Crate) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT desktop_module_id IF NOT EXISTS FOR (n:Module) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT desktop_function_id IF NOT EXISTS FOR (n:Function) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT desktop_move_module_id IF NOT EXISTS FOR (n:MoveModule) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT desktop_audit_finding_id IF NOT EXISTS FOR (n:AuditFinding) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT desktop_leontief_node_id IF NOT EXISTS FOR (n:LeontiefNode) REQUIRE n.id IS UNIQUE;
