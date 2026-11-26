//! DEFREF-R: isolated std-only loopback TCP receipt, not a framework or gRPC test.
//! Run from the repository root:
//!   rustc --edition=2021 --test tests/fixtures/defref_20261122/receipt.rs -o <unique-temp-dir>/receipt-tests.exe
//!   <unique-temp-dir>/receipt-tests.exe --nocapture

use std::io::{self, BufRead, BufReader, Write};
use std::net::{Ipv4Addr, SocketAddrV4, TcpStream};
#[cfg(test)]
use std::net::TcpListener;
#[cfg(test)]
use std::thread;
use std::time::Duration;

#[derive(Debug, PartialEq, Eq)]
enum Receipt {
    Accepted(i64),
    Rejected(String),
}

// Deliberately tiny text protocol. EOF before a full line is a transport error,
// never a domain-level rejection. This is NOT a gRPC implementation.
fn request_add(addr: SocketAddrV4, left: i64, right: i64) -> io::Result<Receipt> {
    let mut stream = TcpStream::connect(addr)?;
    stream.set_read_timeout(Some(Duration::from_secs(2)))?;
    stream.set_write_timeout(Some(Duration::from_secs(2)))?;
    write!(stream, "ADD {left} {right}\n")?;
    stream.flush()?;
    let mut response = String::new();
    let count = BufReader::new(stream).read_line(&mut response)?;
    if count == 0 || !response.ends_with('\n') {
        return Err(io::Error::new(io::ErrorKind::UnexpectedEof, "incomplete receipt"));
    }
    let response = response.trim_end_matches('\n').trim_end_matches('\r');
    if let Some(number) = response.strip_prefix("OK ") {
        let value = number.parse::<i64>().map_err(|_| io::Error::new(
            io::ErrorKind::InvalidData, "invalid numeric receipt"
        ))?;
        return Ok(Receipt::Accepted(value));
    }
    if let Some(reason) = response.strip_prefix("REJECT ") {
        return Ok(Receipt::Rejected(reason.to_owned()));
    }
    Err(io::Error::new(io::ErrorKind::InvalidData, "invalid receipt"))
}

// Local fixture entry point for the Python cross-language regression only.
// No scheduler, external service, or production endpoint is involved.
#[cfg(not(test))]
fn main() {
    let mut args = std::env::args_os().skip(1);
    let port = match (args.next(), args.next()) {
        (Some(port), None) => port.to_str().and_then(|s| s.parse::<u16>().ok()).filter(|p| *p != 0),
        _ => None,
    };
    let result = port.map(|port| request_add(SocketAddrV4::new(Ipv4Addr::LOCALHOST, port), 2, 3));
    let (receipt, code) = match result {
        Some(Ok(Receipt::Accepted(5))) => ("accepted:5", 0),
        Some(Ok(Receipt::Rejected(_))) => ("rejected", 1),
        Some(Err(ref error)) if error.kind() != io::ErrorKind::InvalidData => ("transport_error", 2),
        _ => ("invalid", 3),
    };
    println!("{receipt}");
    std::process::exit(code);
}

#[cfg(test)]
fn with_dummy_server<F>(response: &'static [u8], check: F)
where
    F: FnOnce(SocketAddrV4),
{
    let listener = TcpListener::bind((Ipv4Addr::LOCALHOST, 0)).unwrap();
    let addr = match listener.local_addr().unwrap() {
        std::net::SocketAddr::V4(addr) => addr,
        _ => unreachable!("bound explicitly to IPv4 loopback"),
    };
    let server = thread::spawn(move || {
        let (mut stream, peer) = listener.accept().unwrap();
        assert!(peer.ip().is_loopback());
        stream.set_read_timeout(Some(Duration::from_secs(2))).unwrap();
        let mut line = String::new();
        BufReader::new(stream.try_clone().unwrap()).read_line(&mut line).unwrap();
        assert_eq!(line, "ADD 2 3\n");
        stream.write_all(response).unwrap();
    });
    check(addr);
    server.join().unwrap();
}

#[test]
fn correct_sum_receipt() {
    with_dummy_server(b"OK 5\n", |addr| {
        assert_eq!(request_add(addr, 2, 3).unwrap(), Receipt::Accepted(5));
    });
}

#[test]
fn domain_rejection_is_not_a_transport_error() {
    with_dummy_server(b"REJECT policy_denied\n", |addr| {
        assert_eq!(request_add(addr, 2, 3).unwrap(), Receipt::Rejected("policy_denied".into()));
    });
}

#[test]
fn eof_is_not_a_domain_rejection() {
    with_dummy_server(b"", |addr| {
        assert_eq!(request_add(addr, 2, 3).unwrap_err().kind(), io::ErrorKind::UnexpectedEof);
    });
}

#[test]
fn truncated_reply_is_not_a_domain_rejection() {
    with_dummy_server(b"REJECT policy_denied", |addr| {
        assert_eq!(request_add(addr, 2, 3).unwrap_err().kind(), io::ErrorKind::UnexpectedEof);
    });
}
