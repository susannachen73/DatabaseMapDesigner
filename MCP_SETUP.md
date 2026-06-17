# Database Map Designer MCP Setup

`mcp_server.py` exposes a local stdio MCP server that lets Codex, GitHub Copilot, or another MCP host inspect and edit Database Map Designer projects.

## Tools

- `list_projects`
- `get_project`
- `validate_project`
- `create_project`
- `save_project`
- `upsert_table`
- `delete_table`
- `upsert_column`
- `delete_column`
- `upsert_relationship`
- `delete_relationship`
- `export_json`
- `export_sql`
- `export_pdf`
- `get_ef_core_export_context`

These tools can modify local projects. Use an explicit allowlist in hosts that support one.

`get_ef_core_export_context` is read-only. It returns provider-neutral EF Core schema context for an agent to inspect before generating C# files in a target solution. The agent should still ask where model files and DbContext files belong in that solution.

## Codex

Add a stdio MCP server entry that points to `mcp_server.py` inside your app folder
(replace the path with wherever you placed the app):

```toml
[mcp_servers.database-map-designer]
command = "python"
args = ["PATH\\TO\\DatabaseMapDesigner\\mcp_server.py"]
```

## GitHub Copilot / VS Code

If you open the app folder as your VS Code workspace, the included
`.vscode/mcp.json` is already configured using `${workspaceFolder}` and
requires no edits.

For a global MCP config, point to the absolute path of `mcp_server.py`:

```json
{
  "mcpServers": {
    "database-map-designer": {
      "type": "stdio",
      "command": "python",
      "args": [
        "PATH\\TO\\DatabaseMapDesigner\\mcp_server.py"
      ],
      "tools": [
        "list_projects",
        "get_project",
        "validate_project",
        "create_project",
        "save_project",
        "upsert_table",
        "delete_table",
        "upsert_column",
        "delete_column",
        "upsert_relationship",
        "delete_relationship",
        "export_json",
        "export_sql",
        "export_pdf",
        "get_ef_core_export_context"
      ]
    }
  }
}
```

## PDF Export

The API endpoint is:

```text
GET /api/projects/{project_id}/export/pdf?page_size=arch_e&orientation=landscape
```

Supported `page_size` values are `letter`, `legal`, `tabloid`, `arch_d`, `arch_e`, `a4`, `a3`, `a2`, `a1`, and `a0`. Supported orientations are `landscape` and `portrait`.

The browser PDF button saves the active project first, then opens a print view of the current canvas viewport at the current zoom. Larger sheets such as ARCH E preserve readability better when the canvas is zoomed far out.
