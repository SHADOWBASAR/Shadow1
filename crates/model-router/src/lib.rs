//! Multi-Provider Model Router (Argon / Flash / Azure Foundry 500k TPM) with PUMA Context Hygiene.
use serde::{Deserialize, Serialize};
use std::io::{BufRead, BufReader, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum ModelTier {
    LocalDeterministicZeroToken,
    FastWorkerFlashOrQwen,
    MathSpecialistDeepSeekR1,
    StrategicChiefScientistArgon,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RouteDecision {
    pub tier: ModelTier,
    pub provider: String,
    pub model_name: String,
    pub puma_context_hygiene_verified: bool,
}

pub const OPENCLAW_ROLES: [&str; 7] = [
    "shadow-coordinator",
    "shadow-framework-engineer",
    "shadow-knowledge-engineer",
    "shadow-evidence-reviewer",
    "shadow-gcp-operator",
    "shadow-azure-devops",
    "shadow-indexer",
];

pub const PROFILE_SHADOW_FOUNDRY_SOL: &str = "shadow-foundry-sol"; // gpt-6.1-sol
pub const PROFILE_SHADOW_FOUNDRY: &str = "shadow-foundry"; // model-router
pub const PROFILE_SHADOW_FOUNDRY_ASTRA: &str = "shadow-foundry-astra"; // gpt-6.2-astra
pub const ACTIVE_OPENCLAW_MODELS: [&str; 7] = [
    "model-router",
    "shadow-foundry/model-router",
    "gpt-6.2-astra",
    "shadow-foundry/gpt-6.2-astra",
    "gpt62astra/gpt-6.2-astra",
    "gpt-6-astra",
    "gpt-6.1-sol",
];
pub const DEFAULT_OPENCLAW_MCP_SCRIPT: &str = r"C:\Users\User\.codex\cloud-tools\setup\Start-OpenClawMcp.ps1";

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct OpenClawGatewayStatus {
    pub port_18790_active_clean: bool,
    pub port_18789_legacy: bool,
    pub port_18766_foundry_bridge: bool,
    pub primary_port: Option<u16>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SolConsultationRequest {
    pub role: String,
    pub profile: String,
    pub prompt: String,
    #[serde(default)]
    pub thread_id: Option<String>,
    #[serde(default)]
    pub max_tokens_approx: Option<usize>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SolConsultationResponse {
    pub thread_id: String,
    pub role: String,
    pub profile: String,
    pub reply: String,
    pub usage: serde_json::Value,
    pub gateway_port_used: Option<u16>,
    pub execution_duration_ms: u64,
}

#[derive(Debug, Clone)]
pub struct OpenClawSolBridge {
    pub custom_mcp_script: Option<PathBuf>,
}

impl Default for OpenClawSolBridge {
    fn default() -> Self {
        Self::new()
    }
}

impl OpenClawSolBridge {
    pub fn new() -> Self {
        Self {
            custom_mcp_script: None,
        }
    }

    pub fn with_custom_script(script: impl Into<PathBuf>) -> Self {
        Self {
            custom_mcp_script: Some(script.into()),
        }
    }

    /// Verifies that the prompt conforms to PUMA context hygiene (budget <= 1500 tokens).
    pub fn verify_puma_context_hygiene(prompt: &str, max_tokens_approx: usize) -> bool {
        let budget_cap = if max_tokens_approx == 0 { 1500 } else { max_tokens_approx };
        if budget_cap > 1500 {
            return false;
        }
        // Approximate token heuristic: ~4 characters per token
        let estimated_tokens = prompt.len().div_ceil(4);
        estimated_tokens <= budget_cap
    }

    /// Checks whether a profile or model identifier is an active sanctioned OpenClaw / Foundry model
    /// (`model-router` / `shadow-foundry/model-router` or `gpt-6.2-astra` / `shadow-foundry-astra` / `shadow-foundry-sol`).
    pub fn is_valid_openclaw_profile(profile: &str) -> bool {
        let trimmed = profile.trim();
        matches!(
            trimmed,
            PROFILE_SHADOW_FOUNDRY
                | PROFILE_SHADOW_FOUNDRY_ASTRA
                | PROFILE_SHADOW_FOUNDRY_SOL
        ) || ACTIVE_OPENCLAW_MODELS.contains(&trimmed)
    }

    /// Deterministically routes a reasoning task tier to the active OpenClaw / Foundry model
    /// (`shadow-foundry/model-router` or `shadow-foundry/gpt-6.2-astra`) with PUMA context hygiene verification.
    pub fn route_tier(tier: ModelTier, prompt: &str, max_tokens_approx: usize) -> RouteDecision {
        let (provider, model_name) = match tier {
            ModelTier::LocalDeterministicZeroToken => (
                "local-zero-token".to_string(),
                "bit-vector-kuzu-cpg".to_string(),
            ),
            ModelTier::FastWorkerFlashOrQwen => (
                PROFILE_SHADOW_FOUNDRY.to_string(),
                "shadow-foundry/model-router".to_string(),
            ),
            ModelTier::MathSpecialistDeepSeekR1 => (
                PROFILE_SHADOW_FOUNDRY_ASTRA.to_string(),
                "shadow-foundry/gpt-6.2-astra".to_string(),
            ),
            ModelTier::StrategicChiefScientistArgon => (
                PROFILE_SHADOW_FOUNDRY_ASTRA.to_string(),
                "gpt62astra/gpt-6.2-astra".to_string(),
            ),
        };
        RouteDecision {
            tier,
            provider,
            model_name,
            puma_context_hygiene_verified: Self::verify_puma_context_hygiene(
                prompt,
                max_tokens_approx,
            ),
        }
    }
}

/// Standalone helper for PUMA context hygiene verification.
pub fn verify_puma_context_hygiene(prompt: &str, max_tokens_approx: usize) -> bool {
    OpenClawSolBridge::verify_puma_context_hygiene(prompt, max_tokens_approx)
}

impl OpenClawSolBridge {

    /// Probes OpenClaw Gateway ports with 150ms timeout:
    /// - 127.0.0.1:18790 (active clean profile)
    /// - 127.0.0.1:18789 (legacy port)
    /// - 127.0.0.1:18766 (foundry bridge)
    pub fn probe_gateway_ports() -> OpenClawGatewayStatus {
        let timeout = Duration::from_millis(150);
        let check_port = |port: u16| -> bool {
            let addr = SocketAddr::from(([127, 0, 0, 1], port));
            TcpStream::connect_timeout(&addr, timeout).is_ok()
        };

        let p18790 = check_port(18790);
        let p18789 = check_port(18789);
        let p18766 = check_port(18766);

        let primary = if p18790 {
            Some(18790)
        } else if p18789 {
            Some(18789)
        } else if p18766 {
            Some(18766)
        } else {
            None
        };

        OpenClawGatewayStatus {
            port_18790_active_clean: p18790,
            port_18789_legacy: p18789,
            port_18766_foundry_bridge: p18766,
            primary_port: primary,
        }
    }

    /// Resolves the MCP launcher script path.
    pub fn resolve_mcp_script_path(&self) -> PathBuf {
        if let Some(ref path) = self.custom_mcp_script {
            return path.clone();
        }
        if let Ok(env_override) = std::env::var("OPENCLAW_MCP_SCRIPT") {
            if !env_override.trim().is_empty() {
                return PathBuf::from(env_override);
            }
        }
        PathBuf::from(DEFAULT_OPENCLAW_MCP_SCRIPT)
    }

    /// Consults the Sol specialist via the sanctioned OpenClaw MCP JSON-RPC 2.0 interface.
    /// Strictly adheres to ZERO-MOCK: If the script or endpoint is unavailable, returns typed error.
    pub fn consult_via_openclaw_mcp(&self, req: &SolConsultationRequest) -> Result<SolConsultationResponse, String> {
        let start = Instant::now();

        // 1. Validate role against canonical 7 specialist roles
        if !OPENCLAW_ROLES.contains(&req.role.as_str()) {
            return Err(format!(
                "InvalidRole: '{}' is not one of canonical 7 OpenClaw roles: {:?}",
                req.role, OPENCLAW_ROLES
            ));
        }

        // 2. Validate profile (supports shadow-foundry / model-router, shadow-foundry-astra / gpt-6.2-astra, shadow-foundry-sol)
        if !Self::is_valid_openclaw_profile(&req.profile) {
            return Err(format!(
                "InvalidProfile: '{}'. Expected '{}', '{}', or '{}'",
                req.profile,
                PROFILE_SHADOW_FOUNDRY,
                PROFILE_SHADOW_FOUNDRY_ASTRA,
                PROFILE_SHADOW_FOUNDRY_SOL
            ));
        }

        // 3. PUMA Context Hygiene check
        if let Some(budget) = req.max_tokens_approx {
            if !Self::verify_puma_context_hygiene(&req.prompt, budget) {
                return Err(format!(
                    "PumaContextHygieneViolation: prompt length {} chars exceeds token budget {}",
                    req.prompt.len(), budget
                ));
            }
        }

        let script_path = self.resolve_mcp_script_path();
        if !script_path.exists() {
            // Check for HTTP fallback credentials
            let has_token = std::env::var("OPENCLAW_GATEWAY_TOKEN").is_ok()
                || std::env::var("SHADOW_FOUNDRY_KEY").is_ok();
            if has_token {
                let status = Self::probe_gateway_ports();
                if let Some(port) = status.primary_port {
                    return Err(format!(
                        "Offline: MCP script not found at '{}', but HTTP port {} is open. Native HTTP transport not bound in model-router.",
                        script_path.display(), port
                    ));
                }
            }
            return Err(format!(
                "ToolUnavailable: MCP script not found at '{}' and no live OpenClaw HTTP gateway credentials reachable.",
                script_path.display()
            ));
        }

        // 4. Launch powershell.exe with the sanctioned MCP script
        let mut child = Command::new("powershell.exe")
            .args(["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script_path.to_str().unwrap_or("")])
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .map_err(|e| format!("ToolUnavailable: Failed to spawn OpenClaw MCP process: {}", e))?;

        let mut stdin = child.stdin.take().ok_or_else(|| "ToolUnavailable: stdin capture failed".to_string())?;
        let stdout = child.stdout.take().ok_or_else(|| "ToolUnavailable: stdout capture failed".to_string())?;
        let mut reader = BufReader::new(stdout);

        // Send JSON-RPC 2.0 initialize (id=1)
        let init_req = serde_json::json!({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {
                    "name": "shadow-model-router",
                    "version": "0.3.0"
                }
            }
        });
        let mut init_line = serde_json::to_string(&init_req).map_err(|e| e.to_string())?;
        init_line.push('\n');
        stdin.write_all(init_line.as_bytes()).map_err(|e| format!("ToolUnavailable: write init failed: {}", e))?;
        stdin.flush().map_err(|e| format!("ToolUnavailable: flush init failed: {}", e))?;

        let mut init_resp_raw = String::new();
        reader.read_line(&mut init_resp_raw).map_err(|e| format!("ToolUnavailable: read init failed: {}", e))?;
        let init_val: serde_json::Value = serde_json::from_str(&init_resp_raw)
            .map_err(|e| format!("ToolUnavailable: parse init json failed: {} (raw: {})", e, init_resp_raw))?;
        if init_val.get("error").is_some() {
            return Err(format!("OpenClawMcpInitError: {:?}", init_val["error"]));
        }

        // Send tools/call (id=2) for codex_run_agent
        let tool_req = serde_json::json!({
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "codex_run_agent",
                "arguments": {
                    "profile": req.profile,
                    "role": req.role,
                    "prompt": req.prompt,
                    "thread_id": req.thread_id,
                    "allow_write": false
                }
            }
        });
        let mut tool_line = serde_json::to_string(&tool_req).map_err(|e| e.to_string())?;
        tool_line.push('\n');
        stdin.write_all(tool_line.as_bytes()).map_err(|e| format!("ToolUnavailable: write tool call failed: {}", e))?;
        stdin.flush().map_err(|e| format!("ToolUnavailable: flush tool call failed: {}", e))?;

        let mut tool_resp_raw = String::new();
        reader.read_line(&mut tool_resp_raw).map_err(|e| format!("ToolUnavailable: read tool resp failed: {}", e))?;
        let tool_val: serde_json::Value = serde_json::from_str(&tool_resp_raw)
            .map_err(|e| format!("ToolUnavailable: parse tool resp failed: {} (raw: {})", e, tool_resp_raw))?;

        if let Some(err) = tool_val.get("error") {
            return Err(format!("OpenClawToolError: {:?}", err));
        }

        let result = tool_val.get("result").ok_or_else(|| "Missing result in MCP response".to_string())?;
        let reply = result.get("reply")
            .and_then(|r| r.as_str())
            .unwrap_or_else(|| result.get("content").and_then(|c| c.as_str()).unwrap_or(""))
            .to_string();
        let thread_id = result.get("thread_id")
            .and_then(|t| t.as_str())
            .unwrap_or("thread_unassigned")
            .to_string();
        let usage = result.get("usage").cloned().unwrap_or(serde_json::json!({}));

        let duration_ms = start.elapsed().as_millis() as u64;
        let ports = Self::probe_gateway_ports();

        Ok(SolConsultationResponse {
            thread_id,
            role: req.role.clone(),
            profile: req.profile.clone(),
            reply,
            usage,
            gateway_port_used: ports.primary_port,
            execution_duration_ms: duration_ms,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_openclaw_foundry_profiles_and_astra_model_routing() {
        assert_eq!(PROFILE_SHADOW_FOUNDRY, "shadow-foundry");
        assert_eq!(PROFILE_SHADOW_FOUNDRY_ASTRA, "shadow-foundry-astra");
        assert_eq!(PROFILE_SHADOW_FOUNDRY_SOL, "shadow-foundry-sol");
        assert!(OpenClawSolBridge::is_valid_openclaw_profile(PROFILE_SHADOW_FOUNDRY));
        assert!(OpenClawSolBridge::is_valid_openclaw_profile(PROFILE_SHADOW_FOUNDRY_ASTRA));
        assert!(OpenClawSolBridge::is_valid_openclaw_profile(PROFILE_SHADOW_FOUNDRY_SOL));
        assert!(OpenClawSolBridge::is_valid_openclaw_profile("model-router"));
        assert!(OpenClawSolBridge::is_valid_openclaw_profile("shadow-foundry/model-router"));
        assert!(OpenClawSolBridge::is_valid_openclaw_profile("gpt-6.2-astra"));
        assert!(OpenClawSolBridge::is_valid_openclaw_profile("shadow-foundry/gpt-6.2-astra"));
        assert!(OpenClawSolBridge::is_valid_openclaw_profile("gpt62astra/gpt-6.2-astra"));
        assert!(OpenClawSolBridge::is_valid_openclaw_profile("gpt-6-astra"));
        assert!(!OpenClawSolBridge::is_valid_openclaw_profile("gemini-3.8-flash"));

        let fast_route = OpenClawSolBridge::route_tier(
            ModelTier::FastWorkerFlashOrQwen,
            "verify cetus::pool::swap flash invariant",
            1500,
        );
        assert_eq!(fast_route.model_name, "shadow-foundry/model-router");
        assert!(fast_route.puma_context_hygiene_verified);

        let astra_route = OpenClawSolBridge::route_tier(
            ModelTier::MathSpecialistDeepSeekR1,
            "verify Q64.64 shift boundary",
            1500,
        );
        assert_eq!(astra_route.model_name, "shadow-foundry/gpt-6.2-astra");
        assert!(astra_route.puma_context_hygiene_verified);
    }
}
