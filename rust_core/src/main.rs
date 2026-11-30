use serde::{Deserialize, Serialize};
use std::io::{self, BufRead, Write};

#[derive(Debug, Deserialize)]
struct WorkerRequest {
    op: String,
    #[serde(default)]
    payload: serde_json::Value,
}

#[derive(Debug, Serialize)]
struct WorkerResponse {
    ok: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    result: Option<serde_json::Value>,
    #[serde(skip_serializing_if = "Option::is_none")]
    error: Option<String>,
}

fn serve_stdio() -> io::Result<()> {
    let stdin = io::stdin();
    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());

    for line_res in stdin.lock().lines() {
        let line = line_res?;
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        let response = match serde_json::from_str::<WorkerRequest>(trimmed) {
            Ok(req) => match ytcc_core::dispatch(&req.op, req.payload) {
                Ok(val) => WorkerResponse {
                    ok: true,
                    result: Some(val),
                    error: None,
                },
                Err(msg) => WorkerResponse {
                    ok: false,
                    result: None,
                    error: Some(msg),
                },
            },
            Err(err) => WorkerResponse {
                ok: false,
                result: None,
                error: Some(format!("invalid json request: {err}")),
            },
        };
        let encoded = serde_json::to_string(&response)
            .unwrap_or_else(|_| r#"{"ok":false,"error":"serialization failed"}"#.to_string());
        writeln!(out, "{encoded}")?;
        out.flush()?;
    }
    Ok(())
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() >= 2 && args[1] == "--serve" {
        if let Err(err) = serve_stdio() {
            eprintln!("ytcc-core stdio server error: {err}");
            std::process::exit(1);
        }
        return;
    }

    if args.len() >= 2 {
        let op = &args[1];
        let mut input = String::new();
        if let Err(err) = io::Read::read_to_string(&mut io::stdin(), &mut input) {
            eprintln!("failed reading stdin: {err}");
            std::process::exit(1);
        }
        let payload: serde_json::Value = if input.trim().is_empty() {
            serde_json::json!({})
        } else {
            match serde_json::from_str(&input) {
                Ok(v) => v,
                Err(err) => {
                    eprintln!("invalid JSON stdin: {err}");
                    std::process::exit(2);
                }
            }
        };
        match ytcc_core::dispatch(op, payload) {
            Ok(val) => {
                println!(
                    "{}",
                    serde_json::to_string(&val).unwrap_or_else(|_| "{}".to_string())
                );
            }
            Err(err) => {
                eprintln!("{err}");
                std::process::exit(1);
            }
        }
        return;
    }

    eprintln!(
        "ytcc-core {} — usage: ytcc-core --serve | ytcc-core <op> < payload.json",
        env!("CARGO_PKG_VERSION")
    );
    std::process::exit(2);
}
