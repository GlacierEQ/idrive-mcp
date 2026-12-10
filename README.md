# idrive-mcp

Resilient OAuth bridge, multi-runtime provisioner, Antigravity plugin, and diagnostics for the official **IDrive MCP server** (`https://mcp.idrive.com/mcp`).

## Why this exists

IDrive's official MCP server speaks Streamable HTTP with OAuth 2.0 PKCE (`https://www.idrive.com`). Different AI runtimes handle remote MCP OAuth differently:
- Some runtimes (Codex, Cursor, Claude Code, OpenCode) support Streamable HTTP OAuth natively.
- Others (Antigravity IDE/CLI, Gemini CLI, Kilo, Hermes) connect via stdio (`mcp-remote`) and expect cached OAuth tokens under `~/.mcp-auth/mcp-remote-v1/`.

`idrive-mcp` solidifies that stack in one repository:
1. **`idrive-mcp serve`**: Automatically checks macOS Keychain (`Codex MCP Credentials`) for fresher IDrive OAuth tokens, syncs them safely (`0600`, atomic write) into `~/.mcp-auth/mcp-remote-v1/` without clobbering newer local refreshes, and `exec`s `mcp-remote https://mcp.idrive.com/mcp` with an augmented `PATH`.
2. **`idrive-mcp provision`**: Idempotently registers `idrive` across Antigravity (`~/.gemini/config/mcp_config.json`), Antigravity/Gemini CLI (`~/.gemini/settings.json`), Kilo (`~/.config/kilo/kilo.jsonc`), Cursor (`~/.cursor/mcp.json`), Claude Code (`~/.claude.json`), OpenCode (`~/.config/opencode/opencode.json`), Codex (`~/.codex/config.toml`), Hermes (`~/.hermes/config.yaml`), and `connectors/configs/mcp-unified.json`.
3. **`idrive-mcp doctor [--live] [--live-call]`**: Verifies OAuth discovery endpoints, inspects local/Keychain token TTL without exposing secret bytes, audits all agent runtime configs, and optionally runs a live `initialize` + `tools/list` (+ read-only `cloud_backup_list_devices`) check over stdio.
4. **Antigravity Plugin & Skill**: Includes `plugin.json`, `mcp_config.json`, `rules/AGENTS.md`, and `skills/idrive/SKILL.md`.

## Installation

```bash
git clone https://github.com/GlacierEQ/idrive-mcp.git
cd idrive-mcp
python3 -m pip install --user -e .
```

Or install into a dedicated virtualenv and symlink `~/.local/bin/idrive-mcp`.

## Usage

```bash
# 1. Provision across all detected AI client configs (preview first with --dry-run)
idrive-mcp provision --dry-run
idrive-mcp provision

# 2. Verify discovery, redacted token TTL, runtime wiring, and live stdio RPC
idrive-mcp doctor --live --live-call

# 3. Sync Keychain -> mcp-remote cache explicitly
idrive-mcp sync-auth

# 4. Run stdio MCP bridge (configured automatically in client mcpServers)
idrive-mcp serve
```

## Security & Credential Hygiene

- No tokens, client secrets, or personal device IDs are stored in this repository.
- Cached OAuth credentials under `~/.mcp-auth/mcp-remote-v1/` are written atomically with mode `0600`.
- `doctor` and `sync-auth` report only boolean presence, scopes, and expiration TTLs.

## License

MIT — see [LICENSE](LICENSE).
