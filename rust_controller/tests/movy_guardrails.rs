use shadow_rust_controller::vm_execution_bridge::VmExecutionBridge;
use std::path::Path;

fn fuzz_args(rpc: &str, seconds: u64) -> Result<Vec<String>, String> {
    VmExecutionBridge::build_movy_sui_fuzz_args(
        Path::new("synthetic-package"),
        rpc,
        seconds,
        Path::new("synthetic-output"),
    )
}

#[test]
fn accepts_explicit_loopback_endpoints() {
    for rpc in [
        "http://localhost:9000",
        "HTTP://LOCALHOST:9000/rpc?email=a@b",
        "https://127.0.0.1:443/rpc",
        "http://127.42.0.1:9000",
        "http://[::1]:9000",
        "https://[0:0:0:0:0:0:0:1]:8443",
        "  http://localhost:9000  ",
    ] {
        let args = fuzz_args(rpc, 30).unwrap_or_else(|error| panic!("{rpc}: {error}"));
        assert_eq!(args[2], "--rpc");
        assert_eq!(args[3], rpc.trim());
        assert_eq!(args[4..6], ["--time-limit", "30"]);
    }
}

#[test]
fn rejects_deceptive_credentialed_and_malformed_endpoints() {
    for rpc in [
        "http://localhost.invalid:9000",
        "http://localhost.attacker.invalid:9000",
        "http://127.0.0.1.attacker.invalid:9000",
        "http://[::1].attacker.invalid:9000",
        "http://localhost:9000@attacker.invalid",
        "http://attacker.invalid@localhost:9000",
        "http://user:fixture-secret@127.0.0.1:9000",
        "http://@localhost:9000",
        "http://:@localhost:9000",
        "http://localhost@127.0.0.1:9000",
        "ftp://localhost:9000",
        "http:localhost",
        "http:///localhost:9000",
        "http://localhost:abc",
        "http://localhost:65536",
        "http://localhost:",
        "http://localhost\\@attacker.invalid",
        "http://localhost\\attacker.invalid",
        "http://localhost\n.invalid",
        "http://10.0.0.1:9000",
        "http://0.0.0.0:9000",
        "http://[::]:9000",
        "http://[::2]:9000",
        "https://[2001:db8::1]:9000",
        "http://0x7f000001:9000",
        "http://%6cocalhost:9000",
    ] {
        let error = fuzz_args(rpc, 30).expect_err(rpc);
        assert!(!error.contains("fixture-secret"));
    }
}

#[test]
fn rejects_zero_and_unrepresentable_timeouts() {
    for seconds in [0, u64::MAX] {
        assert!(
            fuzz_args("http://localhost:9000", seconds).is_err(),
            "accepted invalid timeout {seconds}"
        );
    }
    assert!(fuzz_args("http://localhost:9000", 1).is_ok());
}
