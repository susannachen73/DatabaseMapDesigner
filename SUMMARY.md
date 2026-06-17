# Database Map Designer

## Purpose
Database Map Designer is a local-first schema planning app for designing database maps visually. It supports tables, columns, primary keys, foreign keys, relationship lines, MySQL-oriented column types, validation, JSON project portability, and MySQL DDL export.

## Key Features
- Visual schema canvas with draggable and resizable table cards, cursor-centered mouse-wheel zoom, middle-click drag pan, hidden-scrollbar pan, and minimap.
- Model-space table editing: column names, types, PK, nullable, unique, indexed, and auto-increment flags are editable directly inside each table card.
- Table cards enforce editor-safe minimum dimensions so inline controls do not overflow when tables or columns are added.
- Primary key, foreign key, unique, indexed, nullable, and auto-increment column attributes.
- Visual relationship drawing by dragging from an output port on one column to an input port on another column.
- In-app modal dialogs are used for project creation, confirmations, relationship editing, and error messages instead of browser-native popups.
- Relationship metadata for cardinality, `ON DELETE`, `ON UPDATE`, labels, and notes.
- MySQL-first type palette with a generic SQL-compatible internal model.
- Validation for duplicate names, missing primary keys, invalid relationship targets, type mismatches, unsafe `SET NULL`, orphan tables, and snake_case naming.
- Local project revision snapshots for future version history.
- Import/export of portable JSON and MySQL SQL.
- Backend-rendered PDF diagram export for tables and relationship lines, with selectable page size, orientation, sheet border, and title block.
- SVG diagram image export from the browser.
- Local stdio MCP server for Codex, GitHub Copilot, and other MCP hosts to inspect, validate, edit, and export maps.
- MCP can provide provider-neutral EF Core schema context so an agent can generate target-solution-specific C# models and DbContext files.

## Architecture
- `main.py` starts the app. In normal mode it opens a PyQt6 desktop shell and runs the FastAPI server on a background thread. In `--headless` mode it runs the server directly for App Launcher use.
- `web_server.py` exposes project CRUD, whole-diagram save/load, validation, JSON import/export, and MySQL SQL export.
- `services.py` contains shared project, validation, SQL, PDF, and MCP-facing mutation logic used by both FastAPI and the MCP server.
- `mcp_server.py` exposes read/write Database Map Designer tools over stdio MCP.
- `models.py` stores projects, schema tables, schema columns, relationships, indexes, and revision snapshots in local SQLite.
- `static/index.html` contains the web UI, diagram canvas, editor panels, and client-side export helpers.

## Data Storage
- SQLite database: `database_map_designer.db`
- Default port: `9060`
- Default dialect: `mysql`

## Future Extension Notes
- Collaboration can be added by introducing users, permissions, comments, and remote sync around the existing project/revision model.
- AI-assisted schema suggestions can be added behind backend service boundaries without changing the project JSON shape.
- Additional SQL dialects should be added by introducing dialect-specific exporter modules while keeping the generic internal schema model.
