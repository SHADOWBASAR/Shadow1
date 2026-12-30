use std::fs;
use std::path::Path;
use std::process::Command;
use std::time::{SystemTime, UNIX_EPOCH};

fn scratch_directory(name: &str) -> std::path::PathBuf {
    let nonce = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    let directory = std::env::temp_dir().join(format!(
        "shadow-sync-input-{name}-{}-{nonce}",
        std::process::id()
    ));
    fs::create_dir(&directory).unwrap();
    directory
}

fn run_sync(directory: &Path) -> std::process::Output {
    Command::new(env!("CARGO_BIN_EXE_shadow-rust-controller"))
        .args(["sync", "--dry-run"])
        .current_dir(directory)
        .env_remove("SHADOW_BQ_ACCESS_TOKEN")
        .env_remove("GOOGLE_OAUTH_ACCESS_TOKEN")
        .output()
        .unwrap()
}

#[test]
fn sync_without_a_source_rejects_demo_fallback() {
    let directory = scratch_directory("missing");
    let output = run_sync(&directory);
    fs::remove_dir(&directory).unwrap();

    assert!(!output.status.success());
    assert!(String::from_utf8_lossy(&output.stderr).contains("No finding file"));
}

#[test]
fn sync_rejects_and_preserves_unverified_memory_input() {
    let directory = scratch_directory("legacy");
    let data = directory.join("data");
    let memory = data.join("memory");
    fs::create_dir(&data).unwrap();
    fs::create_dir(&memory).unwrap();
    let source = memory.join("latest_verified_bounties.json");
    let content = r#"{"bounties":[{"finding_id":"synthetic"}]}"#;
    fs::write(&source, content).unwrap();

    let output = run_sync(&directory);
    let retained = fs::read_to_string(&source).unwrap();
    fs::remove_file(&source).unwrap();
    fs::remove_dir(&memory).unwrap();
    fs::remove_dir(&data).unwrap();
    fs::remove_dir(&directory).unwrap();

    assert!(!output.status.success());
    assert!(String::from_utf8_lossy(&output.stderr).contains("Failed to parse the memory file"));
    assert_eq!(retained, content);
}
