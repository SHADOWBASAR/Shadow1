use serde_json::json;
use shadow_rust_controller::invariant_synthesizer::DomainKnowledgeIndex;
use std::{fs, path::PathBuf, time::SystemTime};

struct Fixture(PathBuf);

impl Drop for Fixture {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

#[test]
fn only_confirmed_assertions_supply_rules_without_pruning_structure() {
    let nonce = SystemTime::now()
        .duration_since(SystemTime::UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    let root =
        std::env::temp_dir().join(format!("graphnosis-status-{}-{nonce}", std::process::id()));
    fs::create_dir(&root).unwrap();
    let fixture = Fixture(root);
    let memory = fixture.0.join("data").join("memory");
    fs::create_dir_all(&memory).unwrap();
    let mut assertions = serde_json::Map::new();
    for (id, subject, status) in [
        ("good", "p", Some("CONFIRMED")),
        ("old", "q", Some("STALE")),
        ("wrong", "p", Some("CONTRADICTED")),
        ("unknown", "p", Some("UNRECOGNIZED")),
        ("missing", "p", None),
    ] {
        let mut record = json!({"subject_node_id": subject, "invariant_rule": id});
        if let Some(status) = status {
            record["status"] = json!(status);
        }
        assertions.insert(id.to_owned(), record);
    }
    let gai = json!({
        "nodes": {"p": {"kind": "SecurityProperty"}, "q": {"kind": "SecurityProperty"}, "f": {"kind": "Function", "label": "example"}},
        "edges": {"e": {"source_id": "q", "target_id": "f"}},
        "assertions": assertions,
    });
    fs::write(memory.join("graphnosis.gai"), gai.to_string()).unwrap();
    let index = DomainKnowledgeIndex::load_from_root(&fixture.0);
    assert_eq!(index.graphnosis_assertions_count, 5);
    assert_eq!(index.graphnosis_properties.len(), 2);
    let find = |id| {
        index
            .graphnosis_properties
            .iter()
            .find(|p| p.property_node_id == id)
            .unwrap()
    };
    assert_eq!(find("q").linked_functions, ["example"]);
    assert!(find("q").assertion_rules.is_empty());
    assert_eq!(find("p").assertion_rules, ["good"]);
}
