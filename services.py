"""Shared project, export, and diagram services for Database Map Designer."""
from __future__ import annotations

import base64
import json
import math
import re
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

import config
from models import Project, ProjectRevision, SchemaColumn, SchemaIndex, SchemaRelationship, SchemaTable, Shape
from sqlalchemy.orm import Session

MYSQL_TYPES = [
    "INT",
    "BIGINT",
    "VARCHAR(255)",
    "TEXT",
    "DATE",
    "DATETIME",
    "TIMESTAMP",
    "DECIMAL(10,2)",
    "BOOLEAN",
    "JSON",
    "UUID",
]

DEFAULT_TABLE_WIDTH = 460.0
MIN_TABLE_HEIGHT = 172.0
COLUMN_ROW_HEIGHT = 35.0
TABLE_HEADER_HEIGHT = 38.0
TABLE_ROW_TOP = 54.0
TABLE_MARGIN = 36.0
TITLE_BLOCK_HEIGHT = 54.0

PDF_PAGE_SIZES = {
    "letter": (612.0, 792.0),
    "legal": (612.0, 1008.0),
    "tabloid": (792.0, 1224.0),
    "arch_d": (1728.0, 2592.0),
    "arch_e": (2592.0, 3456.0),
    "a4": (595.0, 842.0),
    "a3": (842.0, 1191.0),
    "a2": (1191.0, 1684.0),
    "a1": (1684.0, 2384.0),
    "a0": (2384.0, 3370.0),
}

CSHARP_RESERVED_WORDS = {
    "abstract",
    "as",
    "base",
    "bool",
    "break",
    "byte",
    "case",
    "catch",
    "char",
    "checked",
    "class",
    "const",
    "continue",
    "decimal",
    "default",
    "delegate",
    "do",
    "double",
    "else",
    "enum",
    "event",
    "explicit",
    "extern",
    "false",
    "finally",
    "fixed",
    "float",
    "for",
    "foreach",
    "goto",
    "if",
    "implicit",
    "in",
    "int",
    "interface",
    "internal",
    "is",
    "lock",
    "long",
    "namespace",
    "new",
    "null",
    "object",
    "operator",
    "out",
    "override",
    "params",
    "private",
    "protected",
    "public",
    "readonly",
    "record",
    "ref",
    "return",
    "sbyte",
    "sealed",
    "short",
    "sizeof",
    "stackalloc",
    "static",
    "string",
    "struct",
    "switch",
    "this",
    "throw",
    "true",
    "try",
    "typeof",
    "uint",
    "ulong",
    "unchecked",
    "unsafe",
    "ushort",
    "using",
    "virtual",
    "void",
    "volatile",
    "while",
}


class NotFoundError(ValueError):
    """Raised when a requested project entity does not exist."""


def list_projects(db: Session) -> list[dict[str, Any]]:
    projects = db.query(Project).order_by(Project.updated_at.desc(), Project.name).all()
    return [
        {
            "id": item.id,
            "name": item.name,
            "description": item.description or "",
            "dialect": item.dialect or "mysql",
            "revision": item.revision or 1,
            "table_count": len(item.tables),
            "relationship_count": len(item.relationships),
            "created_at": _iso(item.created_at),
            "updated_at": _iso(item.updated_at),
        }
        for item in projects
    ]


def create_project(data: dict[str, Any], db: Session) -> dict[str, Any]:
    project = Project(
        name=(data.get("name") or "Untitled Database Map").strip(),
        description=data.get("description") or "",
        dialect=data.get("dialect") or "mysql",
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project_to_dict(project)


def get_project(project_id: int, db: Session) -> dict[str, Any]:
    return project_to_dict(project_or_raise(project_id, db))


def save_project(project_id: int, data: dict[str, Any], db: Session) -> dict[str, Any]:
    project = project_or_raise(project_id, db)
    _store_revision(project, db)
    project.name = (data.get("name") or project.name or "Untitled Database Map").strip()
    project.description = data.get("description") or ""
    project.dialect = data.get("dialect") or "mysql"
    project.metadata_json = json.dumps(data.get("metadata") or {})
    project.revision = (project.revision or 1) + 1

    for item in list(project.relationships):
        db.delete(item)
    for item in list(project.tables):
        db.delete(item)
    db.flush()

    table_id_map: dict[int, SchemaTable] = {}
    column_id_map: dict[int, SchemaColumn] = {}
    for table_data in data.get("tables") or []:
        table = SchemaTable(
            project=project,
            name=(table_data.get("name") or "unnamed_table").strip(),
            description=table_data.get("description") or "",
            x=float(table_data.get("x") or 120),
            y=float(table_data.get("y") or 120),
            width=float(table_data.get("width") or DEFAULT_TABLE_WIDTH),
            height=float(table_data.get("height") or table_height_for(table_data)),
            color=table_data.get("color") or "#14a4ab",
            group_name=table_data.get("group_name") or "",
            notes=table_data.get("notes") or "",
        )
        db.add(table)
        db.flush()
        if table_data.get("id") is not None:
            table_id_map[int(table_data["id"])] = table
        for index, column_data in enumerate(table_data.get("columns") or []):
            column = SchemaColumn(
                table=table,
                name=(column_data.get("name") or f"column_{index + 1}").strip(),
                column_type=column_data.get("column_type") or "VARCHAR(255)",
                nullable=bool(column_data.get("nullable", True)),
                default_value=column_data.get("default_value") or "",
                primary_key_order=column_data.get("primary_key_order"),
                unique=bool(column_data.get("unique", False)),
                indexed=bool(column_data.get("indexed", False)),
                auto_increment=bool(column_data.get("auto_increment", False)),
                comments=column_data.get("comments") or "",
                position=int(column_data.get("position") if column_data.get("position") is not None else index),
            )
            db.add(column)
            db.flush()
            if column_data.get("id") is not None:
                column_id_map[int(column_data["id"])] = column
        for index_data in table_data.get("indexes") or []:
            db.add(
                SchemaIndex(
                    table=table,
                    name=(index_data.get("name") or f"idx_{table.name}").strip(),
                    column_ids_json=json.dumps(index_data.get("column_ids") or []),
                    unique=bool(index_data.get("unique", False)),
                    notes=index_data.get("notes") or "",
                )
            )

    db.flush()
    for rel_data in data.get("relationships") or []:
        source_table = table_id_map.get(int(rel_data.get("source_table_id")))
        source_column = column_id_map.get(int(rel_data.get("source_column_id")))
        target_table = table_id_map.get(int(rel_data.get("target_table_id")))
        target_column = column_id_map.get(int(rel_data.get("target_column_id")))
        if not all([source_table, source_column, target_table, target_column]):
            continue
        db.add(
            SchemaRelationship(
                project=project,
                source_table_id=source_table.id,
                source_column_id=source_column.id,
                target_table_id=target_table.id,
                target_column_id=target_column.id,
                cardinality=rel_data.get("cardinality") or "many-to-one",
                on_delete=(rel_data.get("on_delete") or "RESTRICT").upper(),
                on_update=(rel_data.get("on_update") or "CASCADE").upper(),
                label=rel_data.get("label") or "",
                notes=rel_data.get("notes") or "",
            )
        )

    db.commit()
    db.refresh(project)
    return project_to_dict(project)


def delete_project(project_id: int, db: Session) -> dict[str, bool]:
    db.delete(project_or_raise(project_id, db))
    db.commit()
    return {"ok": True}


def export_json(project_id: int, db: Session) -> dict[str, Any]:
    payload = get_project(project_id, db)
    payload["exported_at"] = datetime.utcnow().isoformat()
    payload["format"] = "database-map-designer.v1"
    return payload


def import_json(payload: dict[str, Any], db: Session) -> dict[str, Any]:
    project = Project(
        name=(payload.get("name") or "Imported Project").strip(),
        description=payload.get("description") or "",
        dialect=payload.get("dialect") or "mysql",
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    payload = dict(payload)
    payload["id"] = project.id
    return save_project(project.id, payload, db)


def upsert_table(project_id: int, table_data: dict[str, Any], db: Session) -> dict[str, Any]:
    project = project_or_raise(project_id, db)
    table = None
    if table_data.get("id") is not None:
        table = db.query(SchemaTable).filter(SchemaTable.project_id == project.id, SchemaTable.id == int(table_data["id"])).first()
    if table is None and table_data.get("name"):
        table = db.query(SchemaTable).filter(SchemaTable.project_id == project.id, SchemaTable.name == table_data["name"]).first()
    if table is None:
        table = SchemaTable(project=project, name=(table_data.get("name") or "new_table").strip())
        db.add(table)
        db.flush()
    _apply_table_fields(table, table_data)
    if "columns" in table_data:
        for index, column_data in enumerate(table_data.get("columns") or []):
            column = None
            if column_data.get("id") is not None:
                column = db.query(SchemaColumn).filter(SchemaColumn.table_id == table.id, SchemaColumn.id == int(column_data["id"])).first()
            if column is None and column_data.get("name"):
                column = db.query(SchemaColumn).filter(SchemaColumn.table_id == table.id, SchemaColumn.name == column_data["name"]).first()
            if column is None:
                column = SchemaColumn(table=table, name=(column_data.get("name") or f"column_{index + 1}").strip(), position=index)
                db.add(column)
            if "position" not in column_data:
                column_data = {**column_data, "position": index}
            _apply_column_fields(column, column_data)
    table.height = max(float(table.height or MIN_TABLE_HEIGHT), table_height_for(table_to_dict(table)))
    db.commit()
    db.refresh(project)
    return project_to_dict(project)


def delete_table(project_id: int, table_id: int, db: Session) -> dict[str, Any]:
    project = project_or_raise(project_id, db)
    table = db.query(SchemaTable).filter(SchemaTable.project_id == project.id, SchemaTable.id == table_id).first()
    if not table:
        raise NotFoundError("Table not found")
    db.query(SchemaRelationship).filter(
        SchemaRelationship.project_id == project.id,
        (SchemaRelationship.source_table_id == table_id) | (SchemaRelationship.target_table_id == table_id),
    ).delete(synchronize_session=False)
    db.delete(table)
    db.commit()
    db.refresh(project)
    return project_to_dict(project)


def upsert_column(project_id: int, table_id: int, column_data: dict[str, Any], db: Session) -> dict[str, Any]:
    project = project_or_raise(project_id, db)
    table = db.query(SchemaTable).filter(SchemaTable.project_id == project.id, SchemaTable.id == table_id).first()
    if not table:
        raise NotFoundError("Table not found")
    column = None
    if column_data.get("id") is not None:
        column = db.query(SchemaColumn).filter(SchemaColumn.table_id == table.id, SchemaColumn.id == int(column_data["id"])).first()
    if column is None and column_data.get("name"):
        column = db.query(SchemaColumn).filter(SchemaColumn.table_id == table.id, SchemaColumn.name == column_data["name"]).first()
    if column is None:
        column = SchemaColumn(table=table, name=(column_data.get("name") or f"column_{len(table.columns) + 1}").strip(), position=len(table.columns))
        db.add(column)
    _apply_column_fields(column, column_data)
    table.height = max(float(table.height or MIN_TABLE_HEIGHT), table_height_for(table_to_dict(table)))
    db.commit()
    db.refresh(project)
    return project_to_dict(project)


def delete_column(project_id: int, table_id: int, column_id: int, db: Session) -> dict[str, Any]:
    project = project_or_raise(project_id, db)
    column = db.query(SchemaColumn).join(SchemaTable).filter(
        SchemaTable.project_id == project.id,
        SchemaTable.id == table_id,
        SchemaColumn.id == column_id,
    ).first()
    if not column:
        raise NotFoundError("Column not found")
    db.query(SchemaRelationship).filter(
        SchemaRelationship.project_id == project.id,
        (SchemaRelationship.source_column_id == column_id) | (SchemaRelationship.target_column_id == column_id),
    ).delete(synchronize_session=False)
    db.delete(column)
    db.commit()
    db.refresh(project)
    return project_to_dict(project)


def upsert_relationship(project_id: int, rel_data: dict[str, Any], db: Session) -> dict[str, Any]:
    project = project_or_raise(project_id, db)
    _require_project_table(project.id, int(rel_data["source_table_id"]), db)
    _require_project_table(project.id, int(rel_data["target_table_id"]), db)
    _require_project_column(project.id, int(rel_data["source_column_id"]), db)
    _require_project_column(project.id, int(rel_data["target_column_id"]), db)
    rel = None
    if rel_data.get("id") is not None:
        rel = db.query(SchemaRelationship).filter(
            SchemaRelationship.project_id == project.id,
            SchemaRelationship.id == int(rel_data["id"]),
        ).first()
    if rel is None:
        rel = SchemaRelationship(project=project)
        db.add(rel)
    rel.source_table_id = int(rel_data["source_table_id"])
    rel.source_column_id = int(rel_data["source_column_id"])
    rel.target_table_id = int(rel_data["target_table_id"])
    rel.target_column_id = int(rel_data["target_column_id"])
    rel.cardinality = rel_data.get("cardinality") or "many-to-one"
    rel.on_delete = (rel_data.get("on_delete") or "RESTRICT").upper()
    rel.on_update = (rel_data.get("on_update") or "CASCADE").upper()
    rel.label = rel_data.get("label") or ""
    rel.notes = rel_data.get("notes") or ""
    db.commit()
    db.refresh(project)
    return project_to_dict(project)


def delete_relationship(project_id: int, relationship_id: int, db: Session) -> dict[str, Any]:
    project = project_or_raise(project_id, db)
    rel = db.query(SchemaRelationship).filter(
        SchemaRelationship.project_id == project.id,
        SchemaRelationship.id == relationship_id,
    ).first()
    if not rel:
        raise NotFoundError("Relationship not found")
    db.delete(rel)
    db.commit()
    db.refresh(project)
    return project_to_dict(project)


def upsert_shape(project_id: int, shape_data: dict[str, Any], db: Session) -> dict[str, Any]:
    project = project_or_raise(project_id, db)
    shape = None
    if shape_data.get("id") is not None:
        shape = db.query(Shape).filter(Shape.project_id == project.id, Shape.id == int(shape_data["id"])).first()
    if shape is None:
        shape = Shape(project=project)
        db.add(shape)
    shape.shape_type = shape_data.get("shape_type") or "rectangle"
    shape.x = float(shape_data.get("x") or 0)
    shape.y = float(shape_data.get("y") or 0)
    shape.width = float(shape_data.get("width") or 100)
    shape.height = float(shape_data.get("height") or 100)
    shape.color = shape_data.get("color") or "#14a4ab"
    shape.fill_color = shape_data.get("fill_color") or "rgba(20,164,171,0.15)"
    shape.stroke_width = float(shape_data.get("stroke_width") or 2.0)
    shape.stroke_style = shape_data.get("stroke_style") or "solid"
    shape.text_content = shape_data.get("text_content") or ""
    shape.text_color = shape_data.get("text_color") or ""
    shape.font_size = float(shape_data.get("font_size") or 14.0)
    shape.polygon_points = json.dumps(shape_data.get("polygon_points") or [])
    shape.leaders = json.dumps(shape_data.get("leaders") or [])
    shape.stroke_fixed_size = int(shape_data.get("stroke_fixed_size") or 0)
    shape.rotation = float(shape_data.get("rotation") or 0.0)
    shape.z_index = int(shape_data.get("z_index") or 0)
    shape.notes = shape_data.get("notes") or ""
    db.commit()
    db.refresh(project)
    return project_to_dict(project)


def delete_shape(project_id: int, shape_id: int, db: Session) -> dict[str, bool]:
    project = project_or_raise(project_id, db)
    shape = db.query(Shape).filter(Shape.project_id == project.id, Shape.id == shape_id).first()
    if not shape:
        raise NotFoundError("Shape not found")
    db.delete(shape)
    db.commit()
    db.refresh(project)
    return {"ok": True}


def shape_to_dict(shape: Shape) -> dict[str, Any]:
    return {
        "id": shape.id,
        "shape_type": shape.shape_type,
        "x": shape.x or 0,
        "y": shape.y or 0,
        "width": shape.width or 100,
        "height": shape.height or 100,
        "color": shape.color or "#14a4ab",
        "fill_color": shape.fill_color or "rgba(20,164,171,0.15)",
        "stroke_width": shape.stroke_width or 2.0,
        "stroke_style": shape.stroke_style or "solid",
        "text_content": shape.text_content or "",
        "text_color": shape.text_color or "",
        "font_size": shape.font_size or 14.0,
        "polygon_points": _loads(shape.polygon_points, []),
        "leaders": _loads(shape.leaders, []),
        "stroke_fixed_size": shape.stroke_fixed_size or 0,
        "rotation": shape.rotation or 0.0,
        "z_index": shape.z_index or 0,
        "notes": shape.notes or "",
    }


def project_or_raise(project_id: int, db: Session) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise NotFoundError("Project not found")
    return project


def project_to_dict(project: Project) -> dict[str, Any]:
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description or "",
        "dialect": project.dialect or "mysql",
        "revision": project.revision or 1,
        "metadata": _loads(project.metadata_json, {}),
        "created_at": _iso(project.created_at),
        "updated_at": _iso(project.updated_at),
        "tables": [table_to_dict(item) for item in sorted(project.tables, key=lambda table: table.name.lower())],
        "relationships": [relationship_to_dict(item) for item in project.relationships],
        "shapes": [shape_to_dict(item) for item in sorted(project.shapes, key=lambda s: s.z_index or 0)],
    }


def table_to_dict(table: SchemaTable) -> dict[str, Any]:
    return {
        "id": table.id,
        "name": table.name,
        "description": table.description or "",
        "x": table.x or 0,
        "y": table.y or 0,
        "width": table.width or DEFAULT_TABLE_WIDTH,
        "height": table.height or MIN_TABLE_HEIGHT,
        "color": table.color or "#14a4ab",
        "group_name": table.group_name or "",
        "notes": table.notes or "",
        "columns": [column_to_dict(item) for item in sorted(table.columns, key=lambda col: col.position or 0)],
        "indexes": [index_to_dict(item) for item in table.indexes],
    }


def column_to_dict(column: SchemaColumn) -> dict[str, Any]:
    return {
        "id": column.id,
        "name": column.name,
        "column_type": column.column_type or "VARCHAR(255)",
        "nullable": bool(column.nullable),
        "default_value": column.default_value or "",
        "primary_key_order": column.primary_key_order,
        "unique": bool(column.unique),
        "indexed": bool(column.indexed),
        "auto_increment": bool(column.auto_increment),
        "comments": column.comments or "",
        "position": column.position or 0,
    }


def relationship_to_dict(rel: SchemaRelationship) -> dict[str, Any]:
    return {
        "id": rel.id,
        "source_table_id": rel.source_table_id,
        "source_column_id": rel.source_column_id,
        "target_table_id": rel.target_table_id,
        "target_column_id": rel.target_column_id,
        "cardinality": rel.cardinality or "many-to-one",
        "on_delete": rel.on_delete or "RESTRICT",
        "on_update": rel.on_update or "CASCADE",
        "label": rel.label or "",
        "notes": rel.notes or "",
    }


def index_to_dict(index: SchemaIndex) -> dict[str, Any]:
    return {
        "id": index.id,
        "name": index.name,
        "column_ids": _loads(index.column_ids_json, []),
        "unique": bool(index.unique),
        "notes": index.notes or "",
    }


def validate_schema(project: Project) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    infos: list[dict[str, str]] = []
    table_names: dict[str, int] = {}
    referenced_tables = {rel.source_table_id for rel in project.relationships} | {rel.target_table_id for rel in project.relationships}

    for table in project.tables:
        name_key = table.name.lower()
        table_names[name_key] = table_names.get(name_key, 0) + 1
        if not _is_snake_case(table.name):
            issues.append({"severity": "warning", "message": f"Table '{table.name}' does not follow snake_case naming."})
        pk_cols = [col for col in table.columns if col.primary_key_order is not None]
        if not pk_cols:
            issues.append({"severity": "warning", "message": f"Table '{table.name}' has no primary key."})
        column_names: dict[str, int] = {}
        for column in table.columns:
            column_names[column.name.lower()] = column_names.get(column.name.lower(), 0) + 1
            if not _is_snake_case(column.name):
                issues.append({"severity": "warning", "message": f"Column '{table.name}.{column.name}' does not follow snake_case naming."})
        for column_name, count in column_names.items():
            if count > 1:
                issues.append({"severity": "error", "message": f"Table '{table.name}' has duplicate column '{column_name}'."})
        if len(table.columns) == 2 and len(pk_cols) == 2 and len([rel for rel in project.relationships if rel.source_table_id == table.id]) >= 2:
            infos.append({"severity": "info", "message": f"'{table.name}' looks like a join table."})
        if table.id not in referenced_tables and len(project.tables) > 1:
            issues.append({"severity": "info", "message": f"Table '{table.name}' is not connected to other tables."})

    for table_name, count in table_names.items():
        if count > 1:
            issues.append({"severity": "error", "message": f"Duplicate table name '{table_name}'."})

    columns = {column.id: column for table in project.tables for column in table.columns}
    tables = {table.id: table for table in project.tables}
    for rel in project.relationships:
        source = columns.get(rel.source_column_id)
        target = columns.get(rel.target_column_id)
        if not source or not target or rel.source_table_id not in tables or rel.target_table_id not in tables:
            issues.append({"severity": "error", "message": f"Relationship {rel.id} points to a missing table or column."})
            continue
        if _type_family(source.column_type) != _type_family(target.column_type):
            issues.append({"severity": "warning", "message": f"Type mismatch in {source.name} -> {target.name} relationship."})
        if (rel.on_delete or "").upper() == "SET NULL" and not source.nullable:
            issues.append({"severity": "warning", "message": f"{source.name} uses ON DELETE SET NULL but is not nullable."})
        if not (target.primary_key_order is not None or target.unique):
            issues.append({"severity": "warning", "message": f"Foreign key target {target.name} is not a primary or unique key."})

    return {"ok": not any(item["severity"] == "error" for item in issues), "issues": issues + infos}


def generate_mysql_sql(project: Project) -> str:
    lines = [
        f"-- {project.name}",
        f"-- Generated by {config.APP_NAME}",
        "SET FOREIGN_KEY_CHECKS=0;",
        "",
    ]
    for table in sorted(project.tables, key=lambda item: item.name.lower()):
        lines.extend(_create_table_sql(table))
        lines.append("")
    for rel in project.relationships:
        lines.extend(_relationship_sql(rel))
    lines.extend(["", "SET FOREIGN_KEY_CHECKS=1;"])
    return "\n".join(lines).strip() + "\n"


def get_ef_core_export_context(project_id: int, db: Session, provider: str = "neutral") -> dict[str, Any]:
    project = project_or_raise(project_id, db)
    payload = project_to_dict(project)
    warnings: list[dict[str, str]] = []
    entity_names = _unique_suggested_names(
        [(table["id"], table["name"]) for table in payload["tables"]],
        suffix="Entity",
        warnings=warnings,
        scope="entity",
    )
    table_by_id = {int(table["id"]): table for table in payload["tables"]}
    column_lookup: dict[int, dict[str, Any]] = {}
    property_names_by_table: dict[int, dict[int, str]] = {}
    entities: list[dict[str, Any]] = []

    for table in payload["tables"]:
        table_id = int(table["id"])
        property_names = _unique_suggested_names(
            [(column["id"], column["name"]) for column in table.get("columns") or []],
            suffix="Property",
            warnings=warnings,
            scope=f"property:{table['name']}",
        )
        property_names_by_table[table_id] = property_names
        primary_key_columns = sorted(
            [column for column in table.get("columns") or [] if column.get("primary_key_order") is not None],
            key=lambda column: column.get("primary_key_order") or 0,
        )
        if not primary_key_columns:
            warnings.append({"severity": "warning", "code": "missing_primary_key", "message": f"Table '{table['name']}' has no primary key. Agent may need HasNoKey() or a manual key choice."})

        properties = []
        for column in table.get("columns") or []:
            column_lookup[int(column["id"])] = {**column, "table_id": table_id, "table_name": table["name"]}
            type_info = suggest_csharp_type(column, is_primary_key=column in primary_key_columns)
            if type_info.get("warning"):
                warnings.append({"severity": "warning", "code": "unsupported_sql_type", "message": f"Column '{table['name']}.{column['name']}' uses '{column.get('column_type')}', mapped to {type_info['type']}."})
            properties.append(
                {
                    "column_id": column["id"],
                    "column_name": column["name"],
                    "suggested_property_name": property_names[int(column["id"])],
                    "sql_type": column.get("column_type") or "",
                    "csharp_type": type_info["type"],
                    "nullable": type_info["nullable"],
                    "is_primary_key": column in primary_key_columns,
                    "primary_key_order": column.get("primary_key_order"),
                    "is_unique": bool(column.get("unique")),
                    "is_indexed": bool(column.get("indexed")),
                    "default_value": column.get("default_value") or "",
                    "comments": column.get("comments") or "",
                    "fluent_hints": _property_fluent_hints(column),
                }
            )

        entities.append(
            {
                "table_id": table_id,
                "table_name": table["name"],
                "suggested_class_name": entity_names[table_id],
                "description": table.get("description") or "",
                "group_name": table.get("group_name") or "",
                "properties": properties,
                "primary_key": {
                    "is_composite": len(primary_key_columns) > 1,
                    "columns": [
                        {
                            "column_id": column["id"],
                            "column_name": column["name"],
                            "suggested_property_name": property_names[int(column["id"])],
                            "order": column.get("primary_key_order"),
                        }
                        for column in primary_key_columns
                    ],
                },
                "indexes": _ef_indexes(table, property_names),
            }
        )

    relationships = []
    nav_name_counts: dict[tuple[int, str], int] = {}
    for rel in payload["relationships"]:
        source_table = table_by_id.get(int(rel["source_table_id"]))
        target_table = table_by_id.get(int(rel["target_table_id"]))
        source_col = column_lookup.get(int(rel["source_column_id"]))
        target_col = column_lookup.get(int(rel["target_column_id"]))
        if not source_table or not target_table or not source_col or not target_col:
            warnings.append({"severity": "warning", "code": "invalid_relationship", "message": f"Relationship {rel.get('id')} references a missing table or column."})
            continue
        source_entity = entity_names[int(source_table["id"])]
        target_entity = entity_names[int(target_table["id"])]
        reference_nav = _unique_navigation_name(int(source_table["id"]), target_entity, nav_name_counts)
        collection_nav = _unique_navigation_name(int(target_table["id"]), _pluralize(source_entity), nav_name_counts)
        if reference_nav != target_entity or collection_nav != _pluralize(source_entity):
            warnings.append({"severity": "warning", "code": "ambiguous_navigation_name", "message": f"Relationship {rel.get('id')} needed disambiguated navigation names."})
        relationships.append(
            {
                "relationship_id": rel.get("id"),
                "cardinality": rel.get("cardinality") or "many-to-one",
                "delete_behavior": _ef_delete_behavior(rel.get("on_delete") or "RESTRICT"),
                "update_behavior": rel.get("on_update") or "CASCADE",
                "label": rel.get("label") or "",
                "source": {
                    "table_id": source_table["id"],
                    "table_name": source_table["name"],
                    "entity_name": source_entity,
                    "column_id": source_col["id"],
                    "column_name": source_col["name"],
                    "property_name": property_names_by_table[int(source_table["id"])][int(source_col["id"])],
                    "navigation_name": reference_nav,
                },
                "target": {
                    "table_id": target_table["id"],
                    "table_name": target_table["name"],
                    "entity_name": target_entity,
                    "column_id": target_col["id"],
                    "column_name": target_col["name"],
                    "property_name": property_names_by_table[int(target_table["id"])][int(target_col["id"])],
                    "navigation_name": collection_nav,
                },
                "fluent_hints": {
                    "has_one": reference_nav,
                    "with_many": collection_nav,
                    "foreign_key_property": property_names_by_table[int(source_table["id"])][int(source_col["id"])],
                    "principal_key_property": property_names_by_table[int(target_table["id"])][int(target_col["id"])],
                },
            }
        )

    return {
        "format": "database-map-designer.ef-core-context.v1",
        "provider": provider or "neutral",
        "generated_at": datetime.utcnow().isoformat(),
        "project": {
            "id": payload["id"],
            "name": payload["name"],
            "description": payload.get("description") or "",
            "dialect": payload.get("dialect") or "mysql",
            "revision": payload.get("revision") or 1,
            "suggested_db_context_name": _to_pascal_identifier(payload["name"], suffix="DbContext"),
            "suggested_root_namespace": _to_pascal_identifier(payload["name"], suffix=""),
        },
        "agent_instructions": {
            "purpose": "Use this payload as schema context only. Ask the user where entity models and DbContext files belong in the target C# solution before writing files.",
            "recommended_style": "EF Core fluent configuration",
            "provider_policy": "Provider-neutral by default. Inspect target solution before adding provider-specific APIs or column type mappings.",
        },
        "entities": entities,
        "relationships": relationships,
        "warnings": warnings,
    }


def generate_pdf_bytes(project: Project, page_size: str = "tabloid", orientation: str = "landscape") -> bytes:
    try:
        from reportlab.lib import colors
        from reportlab.pdfgen import canvas
    except ImportError as exc:
        raise RuntimeError("PDF export requires reportlab. Install dependencies from requirements.txt.") from exc

    payload = project_to_dict(project)
    layout = pdf_layout(payload, page_size=page_size, orientation=orientation)
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(layout["page_width"], layout["page_height"]))
    pdf.setTitle(f"{payload['name']} database map")
    pdf.setFillColor(colors.HexColor("#ffffff"))
    pdf.rect(0, 0, layout["page_width"], layout["page_height"], fill=1, stroke=0)
    _draw_pdf_sheet(pdf, payload, layout, colors)

    for rel in payload["relationships"]:
        start = relationship_endpoint(payload, rel, "source", layout)
        end = relationship_endpoint(payload, rel, "target", layout)
        if not start or not end:
            continue
        pdf.setStrokeColor(colors.HexColor("#7b2d8b"))
        pdf.setFillColor(colors.HexColor("#7b2d8b"))
        pdf.setLineWidth(max(0.5, 1.5 * layout["scale"]))
        mid = max(24.0 * layout["scale"], abs(end[0] - start[0]) / 2.0)
        pdf.bezier(start[0], start[1], start[0] + mid, start[1], end[0] - mid, end[1], end[0], end[1])
        _draw_arrowhead(pdf, start, end, max(5.0, 8.0 * layout["scale"]))
        if rel.get("label"):
            pdf.setFillColor(colors.HexColor("#333333"))
            pdf.setFont("Helvetica", max(5, 8 * layout["scale"]))
            pdf.drawCentredString((start[0] + end[0]) / 2, (start[1] + end[1]) / 2 + 8 * layout["scale"], _truncate(rel["label"], 36))

    fk_columns = {int(rel["source_column_id"]) for rel in payload["relationships"]}
    for table in payload["tables"]:
        box = table_box(table, layout)
        scale = layout["scale"]
        header_h = TABLE_HEADER_HEIGHT * scale
        row_top = TABLE_ROW_TOP * scale
        row_h = COLUMN_ROW_HEIGHT * scale
        row_pad_x = 8 * scale
        row_rect_h = 24 * scale
        radius = max(2.0, 7 * scale)
        pdf.setStrokeColor(colors.HexColor("#b8bcc8"))
        pdf.setFillColor(colors.HexColor("#f8f9fb"))
        pdf.roundRect(box["x"], box["y"], box["width"], box["height"], radius, fill=1, stroke=1)
        pdf.setFillColor(_safe_hex(colors, table.get("color") or "#14a4ab"))
        pdf.roundRect(box["x"], box["y"] + box["height"] - header_h, box["width"], header_h, radius, fill=1, stroke=0)
        pdf.setFillColor(colors.white)
        pdf.setFont("Helvetica-Bold", max(5, 11 * scale))
        pdf.drawString(box["x"] + 12 * scale, box["y"] + box["height"] - 23 * scale, _truncate(table["name"], 42))
        pdf.setFont("Helvetica", max(4, 7 * scale))
        pdf.drawRightString(box["x"] + box["width"] - 10 * scale, box["y"] + box["height"] - 22 * scale, _truncate(table.get("group_name") or "Ungrouped", 24))

        y = box["y"] + box["height"] - row_top
        for column in table.get("columns") or []:
            pdf.setFillColor(colors.HexColor("#ffffff"))
            pdf.rect(box["x"] + row_pad_x, y - 20 * scale, box["width"] - row_pad_x * 2, row_rect_h, fill=1, stroke=0)
            pdf.setFillColor(colors.HexColor("#1f2937"))
            pdf.setFont("Helvetica-Bold", max(4, 8 * scale))
            pdf.drawString(box["x"] + 13 * scale, y - 9 * scale, _truncate(column["name"], 28))
            pdf.setFont("Helvetica", max(4, 7 * scale))
            pdf.setFillColor(colors.HexColor("#4b5563"))
            pdf.drawString(box["x"] + box["width"] * 0.42, y - 9 * scale, _truncate(column.get("column_type") or "", 24))
            pdf.drawRightString(box["x"] + box["width"] - 12 * scale, y - 9 * scale, " ".join(column_flags(column, fk_columns)))
            y -= row_h

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def pdf_layout(project: dict[str, Any], page_size: str = "tabloid", orientation: str = "landscape") -> dict[str, float]:
    page_width, page_height = pdf_page_dimensions(page_size, orientation)
    tables = project.get("tables") or []
    if not tables:
        return {"min_x": 0.0, "min_y": 0.0, "page_width": page_width, "page_height": page_height, "scale": 1.0, "margin": TABLE_MARGIN, "drawing_bottom": TABLE_MARGIN + TITLE_BLOCK_HEIGHT, "drawing_top": page_height - TABLE_MARGIN}
    min_x = min(float(table.get("x") or 0) for table in tables)
    min_y = min(float(table.get("y") or 0) for table in tables)
    max_x = max(float(table.get("x") or 0) + float(table.get("width") or DEFAULT_TABLE_WIDTH) for table in tables)
    max_y = max(float(table.get("y") or 0) + table_height_for(table) for table in tables)
    width = max_x - min_x
    height = max_y - min_y
    drawing_width = max(1.0, page_width - TABLE_MARGIN * 2)
    drawing_height = max(1.0, page_height - TABLE_MARGIN * 2 - TITLE_BLOCK_HEIGHT)
    scale = min(1.0, drawing_width / max(width, 1.0), drawing_height / max(height, 1.0))
    return {"min_x": min_x, "min_y": min_y, "page_width": page_width, "page_height": page_height, "scale": scale, "margin": TABLE_MARGIN, "drawing_bottom": TABLE_MARGIN + TITLE_BLOCK_HEIGHT, "drawing_top": page_height - TABLE_MARGIN}


def relationship_endpoint(project: dict[str, Any], rel: dict[str, Any], end: str, layout: dict[str, float]) -> tuple[float, float] | None:
    table_id_key = "source_table_id" if end == "source" else "target_table_id"
    column_id_key = "source_column_id" if end == "source" else "target_column_id"
    side = "right" if end == "source" else "left"
    table = next((item for item in project.get("tables") or [] if int(item["id"]) == int(rel[table_id_key])), None)
    if not table:
        return None
    columns = table.get("columns") or []
    column_index = next((index for index, item in enumerate(columns) if int(item["id"]) == int(rel[column_id_key])), None)
    if column_index is None:
        return None
    box = table_box(table, layout)
    x = box["x"] + box["width"] if side == "right" else box["x"]
    y = box["y"] + box["height"] - (TABLE_ROW_TOP + column_index * COLUMN_ROW_HEIGHT + 8) * layout["scale"]
    return (x, y)


def table_box(table: dict[str, Any], layout: dict[str, float]) -> dict[str, float]:
    scale = layout["scale"]
    height = table_height_for(table) * scale
    x = layout["margin"] + (float(table.get("x") or 0) - layout["min_x"]) * scale
    top = layout["margin"] + (float(table.get("y") or 0) - layout["min_y"]) * scale
    y = layout["drawing_top"] - top - height
    return {"x": x, "y": y, "width": float(table.get("width") or DEFAULT_TABLE_WIDTH) * scale, "height": height}


def pdf_page_dimensions(page_size: str = "tabloid", orientation: str = "landscape") -> tuple[float, float]:
    width, height = PDF_PAGE_SIZES.get((page_size or "tabloid").lower(), PDF_PAGE_SIZES["tabloid"])
    if (orientation or "landscape").lower() == "portrait":
        return (min(width, height), max(width, height))
    return (max(width, height), min(width, height))


def table_height_for(table: dict[str, Any]) -> float:
    count = max(1, len(table.get("columns") or []))
    return max(float(table.get("height") or MIN_TABLE_HEIGHT), 116.0 + count * COLUMN_ROW_HEIGHT)


def column_flags(column: dict[str, Any], fk_columns: set[int]) -> list[str]:
    flags = []
    if column.get("primary_key_order") is not None:
        flags.append("PK")
    if int(column.get("id") or 0) in fk_columns:
        flags.append("FK")
    if column.get("unique"):
        flags.append("UQ")
    if column.get("indexed"):
        flags.append("IDX")
    if column.get("nullable"):
        flags.append("NULL")
    if column.get("auto_increment"):
        flags.append("AUTO")
    return flags


def pdf_as_base64(project_id: int, db: Session, page_size: str = "tabloid", orientation: str = "landscape") -> dict[str, str]:
    project = project_or_raise(project_id, db)
    pdf_bytes = generate_pdf_bytes(project, page_size=page_size, orientation=orientation)
    return {
        "filename": safe_filename(project.name) + ".pdf",
        "content_type": "application/pdf",
        "base64": base64.b64encode(pdf_bytes).decode("ascii"),
    }


def write_pdf(project_id: int, output_path: str, db: Session, page_size: str = "tabloid", orientation: str = "landscape") -> dict[str, Any]:
    project = project_or_raise(project_id, db)
    target = Path(output_path).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(generate_pdf_bytes(project, page_size=page_size, orientation=orientation))
    return {"path": str(target), "bytes": target.stat().st_size}


def safe_filename(name: str) -> str:
    return re.sub(r"(^_+|_+$)", "", re.sub(r"[^a-z0-9]+", "_", (name or "database_map").lower())) or "database_map"


def _apply_table_fields(table: SchemaTable, table_data: dict[str, Any]) -> None:
    for field in ["name", "description", "color", "group_name", "notes"]:
        if field in table_data:
            setattr(table, field, table_data.get(field) or (table.name if field == "name" else ""))
    for field in ["x", "y", "width", "height"]:
        if field in table_data:
            setattr(table, field, float(table_data[field]))


def _apply_column_fields(column: SchemaColumn, column_data: dict[str, Any]) -> None:
    for field in ["name", "column_type", "default_value", "comments"]:
        if field in column_data:
            setattr(column, field, column_data.get(field) or (column.name if field == "name" else ""))
    for field in ["nullable", "unique", "indexed", "auto_increment"]:
        if field in column_data:
            setattr(column, field, bool(column_data[field]))
    for field in ["primary_key_order", "position"]:
        if field in column_data:
            setattr(column, field, column_data[field])


def _require_project_table(project_id: int, table_id: int, db: Session) -> SchemaTable:
    table = db.query(SchemaTable).filter(SchemaTable.project_id == project_id, SchemaTable.id == table_id).first()
    if not table:
        raise NotFoundError("Table not found")
    return table


def _require_project_column(project_id: int, column_id: int, db: Session) -> SchemaColumn:
    column = db.query(SchemaColumn).join(SchemaTable).filter(SchemaTable.project_id == project_id, SchemaColumn.id == column_id).first()
    if not column:
        raise NotFoundError("Column not found")
    return column


def _store_revision(project: Project, db: Session) -> None:
    snapshot = json.dumps(project_to_dict(project))
    db.add(ProjectRevision(project=project, revision=project.revision or 1, snapshot_json=snapshot))


def suggest_csharp_type(column: dict[str, Any], is_primary_key: bool = False) -> dict[str, Any]:
    sql_type = (column.get("column_type") or "").upper()
    nullable = bool(column.get("nullable")) and not is_primary_key
    warning = False
    if "BIGINT" in sql_type:
        type_name = "long"
    elif any(token in sql_type for token in ["INT", "SMALLINT", "TINYINT"]):
        type_name = "int"
    elif any(token in sql_type for token in ["DECIMAL", "NUMERIC", "MONEY"]):
        type_name = "decimal"
    elif any(token in sql_type for token in ["FLOAT", "DOUBLE", "REAL"]):
        type_name = "double"
    elif any(token in sql_type for token in ["DATETIME", "TIMESTAMP", "DATE", "TIME"]):
        type_name = "DateTime"
    elif "BOOL" in sql_type or sql_type == "BIT":
        type_name = "bool"
    elif "UUID" in sql_type or "UNIQUEIDENTIFIER" in sql_type:
        type_name = "Guid"
    elif any(token in sql_type for token in ["CHAR", "TEXT", "JSON", "XML"]):
        type_name = "string"
    else:
        type_name = "string"
        warning = True
    csharp_type = type_name
    if nullable and type_name != "string":
        csharp_type += "?"
    if nullable and type_name == "string":
        csharp_type += "?"
    return {"type": csharp_type, "nullable": nullable, "warning": warning}


def _unique_suggested_names(items: list[tuple[int, str]], suffix: str, warnings: list[dict[str, str]], scope: str) -> dict[int, str]:
    result: dict[int, str] = {}
    seen: dict[str, int] = {}
    for item_id, raw_name in items:
        base = _to_pascal_identifier(raw_name, suffix=suffix)
        name = base
        if base in seen:
            seen[base] += 1
            name = f"{base}{seen[base]}"
            warnings.append({"severity": "warning", "code": "duplicate_csharp_name", "message": f"{scope} name '{raw_name}' collided after C# sanitization; suggested '{name}'."})
        else:
            seen[base] = 1
        if name != raw_name and name.lower() != str(raw_name).replace("_", "").lower():
            warnings.append({"severity": "info", "code": "sanitized_identifier", "message": f"{scope} name '{raw_name}' was sanitized to '{name}'."})
        result[int(item_id)] = name
    return result


def _to_pascal_identifier(value: str, suffix: str = "Value") -> str:
    words = re.findall(r"[A-Za-z0-9]+", value or "")
    if not words:
        words = [suffix or "Value"]
    name = "".join(word[:1].upper() + word[1:] for word in words)
    if not name or name[0].isdigit():
        name = (suffix or "Value") + name
    if name.lower() in CSHARP_RESERVED_WORDS:
        name += suffix or "Value"
    return name


def _property_fluent_hints(column: dict[str, Any]) -> dict[str, Any]:
    hints: dict[str, Any] = {"has_column_name": column.get("name")}
    sql_type = column.get("column_type") or ""
    length_match = re.search(r"\b(?:VAR)?CHAR\((\d+)\)", sql_type, re.IGNORECASE)
    precision_match = re.search(r"\bDECIMAL\((\d+),\s*(\d+)\)", sql_type, re.IGNORECASE)
    if length_match:
        hints["has_max_length"] = int(length_match.group(1))
    if precision_match:
        hints["has_precision"] = [int(precision_match.group(1)), int(precision_match.group(2))]
    if not column.get("nullable"):
        hints["is_required"] = True
    if column.get("default_value"):
        hints["has_default_value_sql"] = column.get("default_value")
    return hints


def _ef_indexes(table: dict[str, Any], property_names: dict[int, str]) -> list[dict[str, Any]]:
    indexes: list[dict[str, Any]] = []
    for column in table.get("columns") or []:
        if column.get("indexed") or column.get("unique"):
            indexes.append(
                {
                    "name": f"IX_{table['name']}_{column['name']}",
                    "columns": [{"column_id": column["id"], "column_name": column["name"], "suggested_property_name": property_names[int(column["id"])]}],
                    "is_unique": bool(column.get("unique")),
                    "source": "column_flags",
                }
            )
    for index in table.get("indexes") or []:
        columns = [
            {"column_id": column_id, "suggested_property_name": property_names.get(int(column_id), f"Column{column_id}")}
            for column_id in index.get("column_ids") or []
        ]
        indexes.append({"name": index.get("name") or f"IX_{table['name']}", "columns": columns, "is_unique": bool(index.get("unique")), "source": "schema_indexes"})
    return indexes


def _unique_navigation_name(table_id: int, base_name: str, counts: dict[tuple[int, str], int]) -> str:
    key = (table_id, base_name)
    counts[key] = counts.get(key, 0) + 1
    return base_name if counts[key] == 1 else f"{base_name}{counts[key]}"


def _pluralize(value: str) -> str:
    if value.endswith("y") and len(value) > 1 and value[-2].lower() not in "aeiou":
        return value[:-1] + "ies"
    if value.endswith("s"):
        return value + "Collection"
    return value + "s"


def _ef_delete_behavior(on_delete: str) -> str:
    value = (on_delete or "").upper()
    if value == "CASCADE":
        return "Cascade"
    if value == "SET NULL":
        return "SetNull"
    if value == "NO ACTION":
        return "NoAction"
    return "Restrict"


def _create_table_sql(table: SchemaTable) -> list[str]:
    defs: list[str] = []
    pk_cols = sorted([col for col in table.columns if col.primary_key_order is not None], key=lambda col: col.primary_key_order or 0)
    for column in sorted(table.columns, key=lambda col: col.position or 0):
        line = f"  {_q(column.name)} {column.column_type or 'VARCHAR(255)'}"
        if column.auto_increment:
            line += " AUTO_INCREMENT"
        if column.primary_key_order is not None or not column.nullable:
            line += " NOT NULL"
        if column.default_value:
            line += f" DEFAULT {column.default_value}"
        if column.unique and column.primary_key_order is None:
            line += " UNIQUE"
        if column.comments:
            line += f" COMMENT '{_escape(column.comments)}'"
        defs.append(line)
    if pk_cols:
        defs.append("  PRIMARY KEY (" + ", ".join(_q(col.name) for col in pk_cols) + ")")
    for column in table.columns:
        if column.indexed and column.primary_key_order is None and not column.unique:
            defs.append(f"  INDEX {_q('idx_' + table.name + '_' + column.name)} ({_q(column.name)})")
    sql = [f"CREATE TABLE IF NOT EXISTS {_q(table.name)} ("]
    sql.append(",\n".join(defs))
    sql.append(") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;")
    return sql


def _relationship_sql(rel: SchemaRelationship) -> list[str]:
    source_table = rel.source_table
    source_col = rel.source_column
    target_table = rel.target_table
    target_col = rel.target_column
    if not all([source_table, source_col, target_table, target_col]):
        return []
    name = f"fk_{source_table.name}_{source_col.name}_{target_table.name}_{target_col.name}"[:60]
    return [
        f"ALTER TABLE {_q(source_table.name)}",
        f"  ADD CONSTRAINT {_q(name)} FOREIGN KEY ({_q(source_col.name)})",
        f"  REFERENCES {_q(target_table.name)} ({_q(target_col.name)})",
        f"  ON DELETE {(rel.on_delete or 'RESTRICT').upper()} ON UPDATE {(rel.on_update or 'CASCADE').upper()};",
        "",
    ]


def _draw_pdf_sheet(pdf: Any, project: dict[str, Any], layout: dict[str, float], colors: Any) -> None:
    margin = layout["margin"]
    page_width = layout["page_width"]
    page_height = layout["page_height"]
    title_h = TITLE_BLOCK_HEIGHT
    pdf.setStrokeColor(colors.HexColor("#243447"))
    pdf.setLineWidth(1.25)
    pdf.rect(margin / 2, margin / 2, page_width - margin, page_height - margin, fill=0, stroke=1)
    pdf.setLineWidth(0.8)
    pdf.line(margin / 2, margin / 2 + title_h, page_width - margin / 2, margin / 2 + title_h)
    pdf.line(page_width * 0.58, margin / 2, page_width * 0.58, margin / 2 + title_h)
    pdf.line(page_width * 0.78, margin / 2, page_width * 0.78, margin / 2 + title_h)
    pdf.setFillColor(colors.HexColor("#111827"))
    pdf.setFont("Helvetica-Bold", 15)
    pdf.drawString(margin, margin / 2 + 31, _truncate(project.get("name") or "Database Map", 64))
    pdf.setFont("Helvetica", 8)
    pdf.setFillColor(colors.HexColor("#4b5563"))
    pdf.drawString(margin, margin / 2 + 16, f"{len(project.get('tables') or [])} tables / {len(project.get('relationships') or [])} relationships")
    pdf.setFont("Helvetica-Bold", 8)
    pdf.drawString(page_width * 0.595, margin / 2 + 32, "EXPORT")
    pdf.setFont("Helvetica", 8)
    pdf.drawString(page_width * 0.595, margin / 2 + 16, datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"))
    pdf.setFont("Helvetica-Bold", 8)
    pdf.drawString(page_width * 0.795, margin / 2 + 32, "SCALE")
    pdf.setFont("Helvetica", 8)
    pdf.drawString(page_width * 0.795, margin / 2 + 16, f"{layout['scale'] * 100:.1f}%")


def _draw_arrowhead(pdf: Any, start: tuple[float, float], end: tuple[float, float], size: float = 8.0) -> None:
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    points = [
        end,
        (end[0] - size * math.cos(angle - math.pi / 6), end[1] - size * math.sin(angle - math.pi / 6)),
        (end[0] - size * math.cos(angle + math.pi / 6), end[1] - size * math.sin(angle + math.pi / 6)),
    ]
    path = pdf.beginPath()
    path.moveTo(*points[0])
    path.lineTo(*points[1])
    path.lineTo(*points[2])
    path.close()
    pdf.drawPath(path, fill=1, stroke=0)


def _safe_hex(colors: Any, value: str) -> Any:
    try:
        return colors.HexColor(value)
    except Exception:
        return colors.HexColor("#14a4ab")


def _truncate(value: str, max_len: int) -> str:
    text = str(value or "")
    return text if len(text) <= max_len else text[: max_len - 1] + "..."


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except Exception:
        return default


def _q(identifier: str) -> str:
    return "`" + identifier.replace("`", "``") + "`"


def _escape(value: str) -> str:
    return value.replace("'", "''")


def _is_snake_case(value: str) -> bool:
    return bool(re.match(r"^[a-z][a-z0-9_]*$", value or ""))


def _type_family(value: str) -> str:
    upper = (value or "").upper()
    if any(token in upper for token in ["INT", "DECIMAL", "NUMERIC", "FLOAT", "DOUBLE"]):
        return "number"
    if any(token in upper for token in ["DATE", "TIME", "YEAR"]):
        return "datetime"
    if any(token in upper for token in ["CHAR", "TEXT", "UUID"]):
        return "text"
    if "BOOL" in upper:
        return "boolean"
    if "JSON" in upper:
        return "json"
    return "other"
