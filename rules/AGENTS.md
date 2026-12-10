# IDrive MCP Agent Rules

- **Credential Protection**: Never log, print, or commit OAuth tokens (`access_token`, `refresh_token`), `client_id` credentials, or `~/.mcp-auth/mcp-remote-v1/*` files.
- **Exact Path Fidelity**: Copy paths character-for-character from `cloud_backup_get_items`, `cloud_backup_search_items`, `cloud_drive_get_items`, or `cloud_drive_search_items`. Never normalize, retype, or alter Unicode characters in file/folder names.
- **Re-Verify Before Write Actions**: Listings can go stale. Call the listing/search tool immediately before `cloud_drive_move_item`, `cloud_drive_copy_item`, `cloud_drive_rename_item`, or `cloud_drive_set_item_version`.
- **Confirm Destructive / Irreversible Intent**: Moving items removes them from their original location; setting a file version changes the active version; generated share/download links may be accessible to anyone holding the URL.
