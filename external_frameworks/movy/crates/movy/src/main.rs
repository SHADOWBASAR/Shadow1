use clap::{Parser, Subcommand};

use crate::{analysis::AnlaysisArgs, sui::SuiArgs};
use movy_types::error::MovyError;
use std::io::IsTerminal;

mod analysis;
mod aptos;
mod sui;

#[derive(Subcommand)]
pub enum MovySubcommand {
    Sui(SuiArgs),
    Analysis(AnlaysisArgs), // Aptos(AptosArgs)
}

#[derive(Parser)]
#[command(name = "movy", version)]
pub struct MovyCommand {
    #[clap(subcommand)]
    pub cmd: MovySubcommand,
}

/// Render a typed [`MovyError`] for the command line: the outermost error
/// first, then every underlying cause in order (one `caused by:` line per
/// level).
///
/// ERSIN5-MOVY-RUNTIME-HARDENING: `main_entry` used to `.expect(...)` on
/// the subcommand result, which turned every typed error into a panic (exit
/// code 101) wrapped in an unreadable `sui command failed: ...` payload.
/// Subcommand failures now terminate with exit code 1 and this ordered
/// chain; the exit-code contract is pinned by
/// `tests/cli_exit_contract.rs` (0 success, 1 typed runtime failure,
/// 2 clap usage error).
fn render_cli_error(err: &MovyError) -> String {
    let mut lines = vec![format!("movy: {err}")];
    match err {
        // eyre reports carry their own ordered chain; its first entry is the
        // outermost message already rendered above, so print the rest.
        MovyError::Other(report) => {
            for cause in report.chain().skip(1) {
                lines.push(format!("  caused by: {cause}"));
            }
        }
        typed => {
            let mut source = std::error::Error::source(typed);
            while let Some(cause) = source {
                lines.push(format!("  caused by: {cause}"));
                source = cause.source();
            }
        }
    }
    lines.join("\n")
}

async fn main_entry() -> std::process::ExitCode {
    let args = MovyCommand::parse();
    let outcome = match args.cmd {
        MovySubcommand::Sui(args) => args.run().await,
        MovySubcommand::Analysis(args) => args.run().await,
    };
    match outcome {
        Ok(()) => std::process::ExitCode::SUCCESS,
        Err(err) => {
            eprintln!("{}", render_cli_error(&err));
            std::process::ExitCode::FAILURE
        }
    }
}

fn main() -> std::process::ExitCode {
    // Respect the NO_COLOR convention (https://no-color.org) — any
    // non-empty value disables colors. Also disable when either of
    // stdout / stderr is not a TTY (so output piped into another
    // process is plain text). The combined flag drives both the
    // panic display (color_eyre) and the tracing subscriber.
    let no_color_env = std::env::var_os("NO_COLOR").is_some_and(|v| !v.is_empty());
    let tty = std::io::stdout().is_terminal() && std::io::stderr().is_terminal();
    let use_colors = tty && !no_color_env;
    let hook = if use_colors {
        color_eyre::install()
    } else {
        // `Theme::new()` is the no-styling theme — every span style
        // collapses to a no-op so panic display is plain text.
        color_eyre::config::HookBuilder::new()
            .theme(color_eyre::config::Theme::new())
            .install()
    };
    if let Err(err) = hook {
        eprintln!("movy: cannot install color_eyre panic hook: {err}");
    }
    if let Ok(dot_file) = std::env::var("DOT") {
        // Used to `.expect("can not read dotenvy")` (panic, exit 101). Keep
        // the fail-fast semantics, but ordered and typed: message + exit 1.
        if let Err(err) = dotenvy::from_path(&dot_file) {
            eprintln!("movy: cannot read dotenv file {dot_file}: {err}");
            return std::process::ExitCode::FAILURE;
        }
    } else {
        // Allows failure
        let _ = dotenvy::dotenv();
    }
    // A non-utf8 RUST_LOG used to abort via `.expect("env contains
    // non-utf8")`; fall back to the default INFO filter instead.
    let env_filter = tracing_subscriber::EnvFilter::builder()
        .with_default_directive(tracing::Level::INFO.into())
        .from_env()
        .unwrap_or_else(|err| {
            eprintln!("movy: ignoring invalid RUST_LOG filter ({err}); defaulting to info");
            tracing_subscriber::EnvFilter::new("info")
        });
    let sub = tracing_subscriber::FmtSubscriber::builder()
        .with_env_filter(env_filter)
        .with_ansi(use_colors)
        .finish();
    if let Err(err) = tracing::subscriber::set_global_default(sub) {
        eprintln!("movy: cannot install tracing subscriber: {err}");
    }
    let runtime = match tokio::runtime::Builder::new_multi_thread()
        .enable_all()
        .build()
    {
        Ok(runtime) => runtime,
        // Used to `.expect("can not build tokio")` (panic, exit 101).
        Err(err) => {
            eprintln!("movy: cannot build tokio runtime: {err}");
            return std::process::ExitCode::FAILURE;
        }
    };
    runtime.block_on(main_entry())
}

#[cfg(test)]
mod tests {
    use clap::Parser;

    use super::{MovyCommand, MovySubcommand};

    #[test]
    fn version_flag_reports_crate_version_via_display_version() {
        // Before PKG-159-P0 `movy --version` aborted with clap exit code 2
        // (unknown argument): MovyCommand carried no version attribute.
        let err = match MovyCommand::try_parse_from(["movy", "--version"]) {
            Err(err) => err,
            Ok(_) => panic!("--version must terminate parsing as a display-version error"),
        };
        assert_eq!(err.kind(), clap::error::ErrorKind::DisplayVersion);
        let rendered = err.to_string();
        assert!(
            rendered.contains("0.0.4"),
            "version output must contain the crate version 0.0.4, got: {rendered}"
        );
    }

    #[test]
    fn existing_cli_surface_is_unchanged() {
        // The default-args subcommand still parses (SuiFuzzArgs has defaults).
        let parsed = MovyCommand::try_parse_from(["movy", "sui", "fuzz"])
            .expect("movy sui fuzz must keep parsing without arguments");
        assert!(matches!(
            parsed,
            MovyCommand {
                cmd: MovySubcommand::Sui(_)
            }
        ));

        // Missing subcommands keep failing (required subcommand contract).
        assert!(MovyCommand::try_parse_from(["movy"]).is_err());
        assert!(MovyCommand::try_parse_from(["movy", "sui"]).is_err());
        assert!(MovyCommand::try_parse_from(["movy", "analysis"]).is_err());

        // The commented-out Aptos arm must not become callable.
        assert!(MovyCommand::try_parse_from(["movy", "aptos"]).is_err());
    }

    #[test]
    fn cli_error_chain_renders_eyre_report_cause_in_order() {
        // The dominant error shape in this codebase: MovyError::Other
        // wrapping a color_eyre report (`eyre!(...)` / `.wrap_err(...)`).
        // The chain must print the outermost context first and the
        // underlying cause after, never a panic.
        use color_eyre::eyre::WrapErr;

        let report = color_eyre::eyre::Report::new(std::io::Error::new(
            std::io::ErrorKind::NotFound,
            "fixture bytecode missing",
        ))
        .wrap_err("cannot compile package");
        let err: super::MovyError = report.into();
        let rendered = super::render_cli_error(&err);
        let lines: Vec<&str> = rendered.lines().collect();
        assert_eq!(
            lines[0], "movy: cannot compile package",
            "outermost context must come first: {rendered}"
        );
        assert_eq!(
            lines[1], "  caused by: fixture bytecode missing",
            "the report's cause must follow in order: {rendered}"
        );
        assert_eq!(lines.len(), 2, "no extra chain levels: {rendered}");
    }

    #[test]
    fn cli_error_chain_renders_plain_typed_errors() {
        // thiserror variants (e.g. IO) print their message and walk
        // source() for any further causes.
        let err = super::MovyError::IO(std::io::Error::new(
            std::io::ErrorKind::PermissionDenied,
            "output dir not writable",
        ));
        let rendered = super::render_cli_error(&err);
        assert!(
            rendered.starts_with("movy: io error: output dir not writable"),
            "io variant must render its message: {rendered}"
        );
    }
}
