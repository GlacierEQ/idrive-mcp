---
name: idrive
description: Connect and operate IDrive Cloud Backup and Cloud Drive via the official IDrive MCP server (https://mcp.idrive.com/mcp) with resilient OAuth sync, diagnostics, and multi-runtime provisioning.
---

# IDrive MCP Skill

Operate the user's IDrive Cloud Backup and Cloud Drive accounts through the official Streamable HTTP MCP endpoint (`https://mcp.idrive.com/mcp`), bridged locally via `idrive-mcp serve` (wrapping `mcp-remote` with automatic Keychain/cache OAuth synchronization).

## Tool Categories

### Cloud Backup (Read + Star/Rename)
- `cloud_backup_list_devices` — list backed-up devices (`deviceId`, `nickName`, `os`, `lastBackupTime`). Call this first to resolve opaque `deviceId` values.
- `cloud_backup_get_items` — list files/folders on a device at an absolute `/` path.
- `cloud_backup_search_items` — search by name or file type across devices or on a specific `deviceId`.
- `cloud_backup_get_recent_items` — list recently modified backed-up items.
- `cloud_backup_get_folder_properties` — folder size, file count, and `lmdWeb` timestamp.
- `cloud_backup_get_item_versions` — enumerate available backup versions (`ver`, size, `lmdWeb`).
- `cloud_backup_get_starred_items` / `cloud_backup_star_item` — list or star/unstar backed-up items.
- `cloud_backup_rename_device` — rename a backed-up device nickname.

### Cloud Drive (Read + Organize)
- `cloud_drive_get_items` / `cloud_drive_search_items` / `cloud_drive_get_recent_items` / `cloud_drive_get_folder_properties` / `cloud_drive_get_item_versions`
- `cloud_drive_get_starred_items` / `cloud_drive_star_item`
- `cloud_drive_create_folder`, `cloud_drive_copy_item`, `cloud_drive_move_item`, `cloud_drive_rename_item`, `cloud_drive_set_item_version`

### Account
- `user_get_current_user` — inspect authenticated IDrive account profile.

## Presentation & Safety Rules

1. **Tabular Output**: Present lists of devices, files, folders, and versions as clean Markdown tables with all documented fields.
2. **Human-Readable Units**: Format epochs in local time and byte counts in KB/MB/GB — never raw epoch numbers or raw bytes alone.
3. **Exact Paths**: Copy paths verbatim with `/` separators from tool output; never normalize Unicode characters.
4. **Fresh State Before Writes**: Re-list or re-search immediately before `move`, `copy`, `rename`, or `set_item_version`.
5. **Share/Download Links**: Format as `[Download link](url)` followed by the plain URL, and note that links expire.

## CLI Operations (`idrive-mcp`)

- `idrive-mcp serve` — syncs fresher OAuth tokens from macOS Keychain (`Codex MCP Credentials`) if available, then execs `mcp-remote https://mcp.idrive.com/mcp`.
- `idrive-mcp doctor [--live]` — verifies OAuth metadata endpoints, token TTL (redacted), all configured agent runtimes, and optionally runs a live `initialize` + `tools/list` + `cloud_backup_list_devices` check.
- `idrive-mcp provision [--dry-run]` — idempotently registers `idrive` across Antigravity, Gemini CLI, Cursor, Claude Code, Codex, OpenCode, Kilo, Hermes, and workspace unified mesh.
- `idrive-mcp sync-auth` — syncs valid OAuth tokens from macOS Keychain to `~/.mcp-auth/mcp-remote-v1/` (`0600`).
