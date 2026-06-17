"""MCP stdio server for Database Map Designer.

Run with:
    python mcp_server.py
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any

from mcp.server.fastmcp import FastMCP

import services
from models import SessionLocal, init_db

init_db()
mcp = FastMCP("database-map-designer")


@contextmanager
def session_scope():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _run(fn: Any) -> Any:
    try:
        with session_scope() as db:
            return fn(db)
    except services.NotFoundError as exc:
        return {"ok": False, "error": str(exc)}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


@mcp.tool()
def list_projects() -> list[dict[str, Any]]:
    """List saved database map projects."""
    return _run(lambda db: services.list_projects(db))


@mcp.tool()
def get_project(project_id: int) -> dict[str, Any]:
    """Return a full project with tables, columns, indexes, and relationships."""
    return _run(lambda db: services.get_project(project_id, db))


@mcp.tool()
def validate_project(project_id: int) -> dict[str, Any]:
    """Validate a project and return warnings/errors."""
    return _run(lambda db: services.validate_schema(services.project_or_raise(project_id, db)))


@mcp.tool()
def create_project(name: str, description: str = "", dialect: str = "mysql") -> dict[str, Any]:
    """Create a new database map project."""
    return _run(lambda db: services.create_project({"name": name, "description": description, "dialect": dialect}, db))


@mcp.tool()
def save_project(project_id: int, project: dict[str, Any]) -> dict[str, Any]:
    """Replace a project with a full project payload."""
    return _run(lambda db: services.save_project(project_id, project, db))


@mcp.tool()
def upsert_table(project_id: int, table: dict[str, Any]) -> dict[str, Any]:
    """Create or update a table. Match by id first, then by name."""
    return _run(lambda db: services.upsert_table(project_id, table, db))


@mcp.tool()
def delete_table(project_id: int, table_id: int) -> dict[str, Any]:
    """Delete a table and any relationships connected to it."""
    return _run(lambda db: services.delete_table(project_id, table_id, db))


@mcp.tool()
def upsert_column(project_id: int, table_id: int, column: dict[str, Any]) -> dict[str, Any]:
    """Create or update a column on a table. Match by id first, then by name."""
    return _run(lambda db: services.upsert_column(project_id, table_id, column, db))


@mcp.tool()
def delete_column(project_id: int, table_id: int, column_id: int) -> dict[str, Any]:
    """Delete a column and any relationships connected to it."""
    return _run(lambda db: services.delete_column(project_id, table_id, column_id, db))


@mcp.tool()
def upsert_relationship(project_id: int, relationship: dict[str, Any]) -> dict[str, Any]:
    """Create or update a relationship. Match by id when present."""
    return _run(lambda db: services.upsert_relationship(project_id, relationship, db))


@mcp.tool()
def delete_relationship(project_id: int, relationship_id: int) -> dict[str, Any]:
    """Delete a relationship."""
    return _run(lambda db: services.delete_relationship(project_id, relationship_id, db))


@mcp.tool()
def export_json(project_id: int) -> dict[str, Any]:
    """Export a project as portable Database Map Designer JSON."""
    return _run(lambda db: services.export_json(project_id, db))


@mcp.tool()
def export_sql(project_id: int) -> str | dict[str, Any]:
    """Export a project as MySQL DDL."""
    return _run(lambda db: services.generate_mysql_sql(services.project_or_raise(project_id, db)))


@mcp.tool()
def export_pdf(project_id: int, output_path: str = "", page_size: str = "tabloid", orientation: str = "landscape") -> dict[str, Any]:
    """Export a visual diagram PDF. If output_path is empty, returns base64 PDF content."""
    if output_path:
        return _run(lambda db: services.write_pdf(project_id, output_path, db, page_size=page_size, orientation=orientation))
    return _run(lambda db: services.pdf_as_base64(project_id, db, page_size=page_size, orientation=orientation))


@mcp.tool()
def get_ef_core_export_context(project_id: int, provider: str = "neutral") -> dict[str, Any]:
    """Return provider-neutral EF Core schema context for an agent to generate files in a target solution."""
    return _run(lambda db: services.get_ef_core_export_context(project_id, db, provider=provider))


if __name__ == "__main__":
    mcp.run()
