"""Database models for Database Map Designer."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, relationship as orm_relationship, sessionmaker

import config

engine = create_engine(config.DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def now_utc() -> datetime:
    return datetime.utcnow()


def get_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    description = Column(Text, default="")
    dialect = Column(String, default="mysql")
    revision = Column(Integer, default=1)
    metadata_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=now_utc)
    updated_at = Column(DateTime, default=now_utc, onupdate=now_utc)

    tables = orm_relationship("SchemaTable", back_populates="project", cascade="all, delete-orphan")
    relationships = orm_relationship("SchemaRelationship", back_populates="project", cascade="all, delete-orphan")
    revisions = orm_relationship("ProjectRevision", back_populates="project", cascade="all, delete-orphan")
    shapes = orm_relationship("Shape", back_populates="project", cascade="all, delete-orphan")


class SchemaTable(Base):
    __tablename__ = "schema_tables"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    name = Column(String, nullable=False)
    description = Column(Text, default="")
    x = Column(Float, default=120)
    y = Column(Float, default=120)
    width = Column(Float, default=460)
    height = Column(Float, default=172)
    color = Column(String, default="#14a4ab")
    group_name = Column(String, default="")
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=now_utc)
    updated_at = Column(DateTime, default=now_utc, onupdate=now_utc)

    project = orm_relationship("Project", back_populates="tables")
    columns = orm_relationship("SchemaColumn", back_populates="table", cascade="all, delete-orphan", order_by="SchemaColumn.position")
    indexes = orm_relationship("SchemaIndex", back_populates="table", cascade="all, delete-orphan")


class SchemaColumn(Base):
    __tablename__ = "schema_columns"

    id = Column(Integer, primary_key=True, index=True)
    table_id = Column(Integer, ForeignKey("schema_tables.id", ondelete="CASCADE"), nullable=False)
    name = Column(String, nullable=False)
    column_type = Column(String, default="VARCHAR(255)")
    nullable = Column(Boolean, default=True)
    default_value = Column(String, default="")
    primary_key_order = Column(Integer, nullable=True)
    unique = Column(Boolean, default=False)
    indexed = Column(Boolean, default=False)
    auto_increment = Column(Boolean, default=False)
    comments = Column(Text, default="")
    position = Column(Integer, default=0)
    created_at = Column(DateTime, default=now_utc)
    updated_at = Column(DateTime, default=now_utc, onupdate=now_utc)

    table = orm_relationship("SchemaTable", back_populates="columns")


class SchemaRelationship(Base):
    __tablename__ = "schema_relationships"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    source_table_id = Column(Integer, ForeignKey("schema_tables.id", ondelete="CASCADE"), nullable=False)
    source_column_id = Column(Integer, ForeignKey("schema_columns.id", ondelete="CASCADE"), nullable=False)
    target_table_id = Column(Integer, ForeignKey("schema_tables.id", ondelete="CASCADE"), nullable=False)
    target_column_id = Column(Integer, ForeignKey("schema_columns.id", ondelete="CASCADE"), nullable=False)
    cardinality = Column(String, default="many-to-one")
    on_delete = Column(String, default="RESTRICT")
    on_update = Column(String, default="CASCADE")
    label = Column(String, default="")
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=now_utc)
    updated_at = Column(DateTime, default=now_utc, onupdate=now_utc)

    project = orm_relationship("Project", back_populates="relationships")
    source_table = orm_relationship("SchemaTable", foreign_keys=[source_table_id])
    source_column = orm_relationship("SchemaColumn", foreign_keys=[source_column_id])
    target_table = orm_relationship("SchemaTable", foreign_keys=[target_table_id])
    target_column = orm_relationship("SchemaColumn", foreign_keys=[target_column_id])


class SchemaIndex(Base):
    __tablename__ = "schema_indexes"

    id = Column(Integer, primary_key=True, index=True)
    table_id = Column(Integer, ForeignKey("schema_tables.id", ondelete="CASCADE"), nullable=False)
    name = Column(String, nullable=False)
    column_ids_json = Column(Text, default="[]")
    unique = Column(Boolean, default=False)
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=now_utc)

    table = orm_relationship("SchemaTable", back_populates="indexes")


class ProjectRevision(Base):
    __tablename__ = "project_revisions"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    revision = Column(Integer, nullable=False)
    snapshot_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=now_utc)
    note = Column(String, default="autosave")

    project = orm_relationship("Project", back_populates="revisions")


class Shape(Base):
    __tablename__ = "shapes"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    shape_type = Column(String, nullable=False)  # "rectangle", "ellipse", "polygon", "textbox", "line", "polyline"
    x = Column(Float, nullable=False)
    y = Column(Float, nullable=False)
    width = Column(Float, nullable=False)
    height = Column(Float, nullable=False)
    color = Column(String, default="#14a4ab")
    fill_color = Column(String, default="rgba(20,164,171,0.15)")
    stroke_width = Column(Float, default=2.0)
    stroke_style = Column(String, default="solid")  # "solid", "dashed", "dotted"
    text_content = Column(Text, default="")
    text_color = Column(String, default="")
    font_size = Column(Float, default=14.0)
    polygon_points = Column(Text, default="")  # JSON array of [x, y]
    leaders = Column(Text, default="")  # JSON array of leader endpoints [{x, y}]
    stroke_fixed_size = Column(Integer, default=0)  # 0=scale with zoom, 1=fixed screen size
    rotation = Column(Float, default=0.0)
    z_index = Column(Integer, default=0)
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=now_utc)
    updated_at = Column(DateTime, default=now_utc, onupdate=now_utc)

    project = orm_relationship("Project", back_populates="shapes", overlaps="shapes")


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
