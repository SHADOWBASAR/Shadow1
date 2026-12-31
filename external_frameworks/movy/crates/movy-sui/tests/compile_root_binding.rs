//! ERSIN5-MOVY-RUNTIME-HARDENING: root/package binding contract for
//! `SuiCompiledPackage` builds.
//!
//! Upgraded on-chain packages (cetus_clmm on mainnet; the in-repo
//! `hello1_published_at` fixture) compile their modules at the ORIGINAL
//! published id from `[addresses]`/Move.lock while `published-at` points at
//! the CURRENT upgraded package id. `build_checked_inner` used to keep only
//! units whose compiled address matched the configured root (published-at)
//! address or 0x0, silently dropping every root module of such packages
//! ("Compiling ... yields 0 modules for root <published-at>", exit-101 panic
//! via `main.rs` former `.expect`). These tests pin the new binding: root
//! modules are kept by package identity, unpublished (0x0) dependencies are
//! still bundled, and genuinely empty production builds still fail closed
//! with a typed, diagnostic error.

use std::path::PathBuf;

use move_core_types::account_address::AccountAddress;
use movy_sui::compile::{BuildIsolation, SuiCompiledPackage};

fn fixture(name: &str) -> PathBuf {
    let path = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../test-data/onchain")
        .join(name);
    assert!(
        path.join("Move.toml").is_file(),
        "in-repo fixture missing: {}",
        path.display()
    );
    path
}

/// The current upgraded id of `hello1_published_at` (see the fixture
/// `Move.toml` `published-at` field and its Readme).
const UPGRADED_ROOT: &str = "0x18f8f4ebada51361c6558c7cfa77cb46be72fca7caacc475dc828858becfaa75";

#[test]
fn upgraded_root_package_binds_modules_by_identity_not_published_at() {
    // hello1 was first published at 0x0bcb... (original id, where the
    // modules compile via `[addresses]`) and upgraded to 0x18f8... with the
    // additional hello1_upgrade module. The root (published-at) address
    // differs from the modules compiled address, which the old
    // root-address filter dropped entirely.
    let path = fixture("hello1_published_at");
    let package = SuiCompiledPackage::build_all_unpublished_from_folder(
        &path,
        false,
        &BuildIsolation::default(),
    )
    .expect("an upgraded root package must compile and keep its modules");

    let mut module_names: Vec<String> = package
        .all_modules_iter()
        .map(|m| m.name().to_string())
        .collect();
    module_names.sort();
    assert_eq!(
        module_names,
        vec!["hello1".to_string(), "hello1_upgrade".to_string()],
        "both production modules must be captured for the configured root"
    );

    // The bundled modules are mocked onto the configured (published-at)
    // root address, not left at the original id.
    let root = AccountAddress::from(package.package_id);
    assert_eq!(package.package_id.to_string(), UPGRADED_ROOT);
    for module in package.all_modules_iter() {
        assert_eq!(
            *module.address(),
            root,
            "module {} must be bound to the published-at root address",
            module.name()
        );
    }
    assert!(
        package.package_names.iter().any(|n| n == "hello1"),
        "the root package name must stay mapped, got {:?}",
        package.package_names
    );
}

fn write_test_only_package(dir: &std::path::Path) {
    std::fs::create_dir_all(dir.join("sources")).unwrap();
    std::fs::write(
        dir.join("Move.toml"),
        "[package]\nname = \"test_only_fixture\"\nedition = \"2024.beta\"\n\n[dependencies]\n[addresses]\ntest_only_fixture = \"0x0\"\n[dev-dependencies]\n[dev-addresses]\n",
    )
    .unwrap();
    std::fs::write(
        dir.join("sources/fixture.move"),
        "#[test_only]\nmodule test_only_fixture::fixture {\n    public fun helper(): u64 {\n        1\n    }\n}\n",
    )
    .unwrap();
}

#[test]
fn strict_production_build_of_test_only_package_fails_closed_with_diagnosis() {
    // The only module is #[test_only], so the non-test (production) module
    // set is empty. The strict path must refuse with a typed, diagnostic
    // error instead of silently producing an empty production package.
    let dir = tempfile::TempDir::new().unwrap();
    write_test_only_package(dir.path());

    let err = SuiCompiledPackage::build(
        dir.path(),
        false,
        true,
        &BuildIsolation::default(),
    )
    .expect_err("strict production build of a test-only package must fail");
    let message = err.to_string();
    assert!(
        message.contains("yields 0 modules"),
        "the empty-build gate must stay typed and explicit: {message}"
    );
    assert!(
        message.contains("root 0x0"),
        "the configured root address must be part of the diagnosis: {message}"
    );
    assert!(
        message.contains("0 compiled unit"),
        "the root package contribution must be part of the diagnosis: {message}"
    );
    assert!(
        message.contains("refusing to silently produce an empty production package"),
        "the fail-closed intent must be stated: {message}"
    );
}

#[test]
fn allow_empty_keeps_the_test_only_fixture_contract() {
    // The documented opt-in for test-only fixture packages: the non-test
    // build is allowed to be empty, and the strict TEST-mode build then
    // captures the fixture module for harness deployment.
    let dir = tempfile::TempDir::new().unwrap();
    write_test_only_package(dir.path());

    let non_test = SuiCompiledPackage::build_checked_allow_empty(
        dir.path(),
        false,
        true,
        true,
        &BuildIsolation::default(),
    )
    .expect("allow-empty non-test build of a test-only package must succeed");
    assert_eq!(
        non_test.all_modules_iter().count(),
        0,
        "non-test ABI of a test-only package is legitimately empty"
    );

    let test_mode = SuiCompiledPackage::build_checked(
        dir.path(),
        true,
        true,
        true,
        &BuildIsolation::default(),
    )
    .expect("strict test-mode build must capture the test-only module");
    assert_eq!(
        test_mode.all_modules_iter().count(),
        1,
        "the #[test_only] module must be present in the test-mode build"
    );
}
