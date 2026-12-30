"""Real LadybugDB 0.24.0 Movy AST/CFP/CPG/L2 ingestion tests (no Kùzu import)."""
from __future__ import annotations

from edge_memory.ladybug_graph_engine import LadybugGraphEngine


def _rows():
    contracts = [
        ("movy-pkg:alpha:contract:1", "alpha::0x1::vault", "alpha/sources/vault.move"),
        ("movy-pkg:beta:contract:1", "beta::0x1::vault", "beta/sources/vault.move"),
    ]
    functions = [
        (
            "movy-pkg:alpha:function:1",
            "alpha::0x1::vault::withdraw#movy-1@alpha",
            "&mut Pool, &mut TxContext, &Clock, AdminCap",
            "alpha/sources/vault.move",
        ),
        (
            "movy-pkg:beta:function:1",
            "beta::0x1::vault::withdraw#movy-1@beta",
            "&mut Pool, &mut TxContext, &Clock, AdminCap",
            "beta/sources/vault.move",
        ),
        (
            "movy-pkg:alpha:function:2",
            "alpha::0x1::vault::entry_withdraw#movy-2@alpha",
            "&mut Pool, &mut TxContext",
            "alpha/sources/vault.move",
        ),
        (
            "movy-pkg:beta:function:2",
            "beta::0x1::vault::entry_withdraw#movy-2@beta",
            "&mut Pool, &mut TxContext",
            "beta/sources/vault.move",
        ),
    ]
    calls = [
        (functions[0][1], functions[2][1]),
        (functions[1][1], functions[3][1]),
        ("missing::function", functions[0][1]),
    ]
    structs = [
        (1, "alpha::0x1::vault", "Pool", "", "uid, id, wrapper"),
        (1, "beta::0x1::vault", "Pool", "", "uid, id, wrapper"),
    ]
    skry_edges = [
        (functions[0][1], "WRITES_SHARED", "OBJ-SHARED-alpha::0x1::vault"),
        (functions[0][1], "READS_FEED", "OBJ-FEED-alpha::0x1::vault-oracle"),
        (functions[0][1], "TAKES_CAP", "OBJ-CAP-alpha::0x1::vault-admin"),
        (functions[0][1], "CHECKS_SENDER", functions[0][1]),
        (functions[0][1], "GUARDS", functions[0][1]),
        ("OBJ-SHARED-alpha::0x1::vault-Pool", "WRAPS_OBJECT", "OBJ-INNER-alpha::0x1::vault-Pool"),
        (functions[1][1], "WRITES_SHARED", "OBJ-SHARED-beta::0x1::vault"),
    ]
    return contracts, functions, calls, structs, skry_edges


def test_movy_ingest_is_scoped_idempotent_and_readable(tmp_path):
    db_path = tmp_path / "movy_ingest.lbug"
    contracts, functions, calls, structs, skry_edges = _rows()
    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=2) as engine:
        before = engine.count_summary()
        stats = engine.ingest_movy_repo_graph(
            contracts=contracts,
            functions=functions,
            calls=calls,
            structs=structs,
            skry_edges=skry_edges,
            source_generation="gen-test-1",
        )
        after = engine.count_summary()
        second_stats = engine.ingest_movy_repo_graph(
            contracts=contracts,
            functions=functions,
            calls=calls,
            structs=structs,
            skry_edges=skry_edges,
            source_generation="gen-test-1",
        )
        after_second = engine.count_summary()

        assert before["node:ProgramNode"] == 0
        assert stats["source_generation"] == "gen-test-1"
        assert stats["contracts_ingested"] == 2
        assert stats["functions_ingested"] == 4
        assert stats["structs_ingested"] == 2
        assert stats["calls_ingested"] == 2
        assert stats["calls_skipped_missing_endpoint"] == 1
        assert stats["skry_writes_shared"] == 2
        assert stats["skry_reads_feed"] == 1
        assert stats["skry_takes_cap"] == 1
        assert stats["skry_checks_sender"] == 1
        assert stats["skry_guards"] == 1
        assert stats["skry_wraps_object"] == 1
        assert stats["skry_edges_skipped_missing_endpoint"] == 0
        assert stats["skry_edges_skipped_unsupported"] == 0
        assert second_stats == stats
        assert after_second == after

        assert after["node:ProgramNode"] == 6
        assert after["node:CpgNode"] == 4
        assert after["node:StateObjectNode"] == 7
        assert after["node:EconomicNode"] == 1
        assert after["rel:CALLS_CPG"] == 2
        assert after["rel:WRITES_SHARED"] == 2
        assert after["rel:READS_FEED"] == 1
        assert after["rel:TAKES_CAP"] == 1
        assert after["rel:CHECKS_SENDER"] == 1
        assert after["rel:GUARDS"] == 1
        assert after["rel:WRAPS_OBJECT"] == 1

        program_ids = {row[0] for row in engine._exec("MATCH (p:ProgramNode) RETURN p.node_id")}
        assert "MOD-alpha::0x1::vault" in program_ids
        assert "MOD-beta::0x1::vault" in program_ids
        assert "FN-alpha::0x1::vault::withdraw#movy-1@alpha" in program_ids
        assert "FN-beta::0x1::vault::withdraw#movy-1@beta" in program_ids
        cpg_ids = {row[0] for row in engine._exec("MATCH (c:CpgNode) RETURN c.cpg_id")}
        assert cpg_ids == {f"CPG_FN_{function[1]}" for function in functions}
        object_ids = {row[0] for row in engine._exec("MATCH (s:StateObjectNode) RETURN s.object_id")}
        assert "STRUCT-alpha::0x1::vault::Pool" in object_ids
        assert "STRUCT-beta::0x1::vault::Pool" in object_ids
        feed_ids = {row[0] for row in engine._exec("MATCH (e:EconomicNode) RETURN e.econ_id")}
        assert feed_ids == {"OBJ-FEED-alpha::0x1::vault-oracle"}
        object_protocols = {row[0] for row in engine._exec("MATCH (s:StateObjectNode) RETURN s.protocol")}
        assert object_protocols == {"alpha", "beta"}
        assert all(not protocol.startswith("OBJ-") for protocol in object_protocols)
        feed_protocols = {row[0] for row in engine._exec("MATCH (e:EconomicNode) RETURN e.protocol")}
        assert feed_protocols == {"alpha"}
        digests = {row[0] for row in engine._exec("MATCH (p:ProgramNode) RETURN p.content_digest")}
        assert digests == {"gen-test-1"}

    with LadybugGraphEngine(db_path, read_only=True, buffer_pool_mb=64, max_num_threads=1) as reader:
        assert reader.count_summary() == after


def test_movy_reingest_preserves_enrichment_fields(tmp_path):
    """A new source generation must not erase independent graph enrichments."""
    contracts, functions, calls, structs, skry_edges = _rows()
    # The 37-table superset needs more metadata headroom on the second write.
    with LadybugGraphEngine(tmp_path / "enrichment.lbug", buffer_pool_mb=128, max_num_threads=1) as engine:
        engine.ingest_movy_repo_graph(
            contracts=contracts, functions=functions, calls=calls, structs=structs,
            skry_edges=skry_edges, source_generation="gen-before-enrichment",
        )
        engine._exec(
            "MATCH (p:ProgramNode) SET p.abilities_json = '[\"key\"]', "
            "p.imported_at = 'keep-import', p.describes_code_at = 'keep-source', "
            "p.modeled_effect_lag = 7, p.first_affected = 11, p.first_fixed = 22, p.is_stale = true"
        )
        engine._exec(
            "MATCH (o:StateObjectNode) SET o.object_kind = 'EnrichedObject', "
            "o.owner_kind = 'enriched-owner', o.version = 42, o.is_shared = false, "
            "o.imported_at = 'keep-object-import'"
        )
        engine._exec(
            "MATCH (e:EconomicNode) SET e.econ_kind = 'EnrichedFeed', e.tvl_usd = 123.5, "
            "e.sink_distance = 4, e.imported_at = 'keep-feed-import'"
        )
        engine._exec(
            "MATCH (c:CpgNode) SET c.defect_tags = 'keep-defect', c.cpg_vec_64 = $vec, "
            "c.first_affected = 31, c.first_fixed = 32, c.is_stale = true",
            {"vec": [0.25] * 64},
        )

        engine.ingest_movy_repo_graph(
            contracts=contracts, functions=functions, calls=calls, structs=structs,
            skry_edges=skry_edges, source_generation="gen-after-enrichment",
        )

        assert engine._exec(
            "MATCH (p:ProgramNode) RETURN DISTINCT p.abilities_json, p.imported_at, "
            "p.describes_code_at, p.modeled_effect_lag, p.first_affected, p.first_fixed, p.is_stale"
        ) == [['["key"]', "keep-import", "keep-source", 7, 11, 22, True]]
        assert engine._exec(
            "MATCH (o:StateObjectNode) RETURN DISTINCT o.object_kind, o.owner_kind, "
            "o.version, o.is_shared, o.imported_at"
        ) == [["EnrichedObject", "enriched-owner", 42, False, "keep-object-import"]]
        assert engine._exec(
            "MATCH (e:EconomicNode) RETURN DISTINCT e.econ_kind, e.tvl_usd, e.sink_distance, e.imported_at"
        ) == [["EnrichedFeed", 123.5, 4, "keep-feed-import"]]
        cpg_rows = engine._exec(
            "MATCH (c:CpgNode) RETURN DISTINCT c.defect_tags, c.cpg_vec_64, "
            "c.first_affected, c.first_fixed, c.is_stale"
        )
        assert len(cpg_rows) == 1
        assert cpg_rows[0][0] == "keep-defect"
        assert list(cpg_rows[0][1]) == [0.25] * 64
        assert cpg_rows[0][2:] == [31, 32, True]
        assert {row[0] for row in engine._exec("MATCH (c:CpgNode) RETURN c.content_digest")} == {
            "gen-after-enrichment"
        }
