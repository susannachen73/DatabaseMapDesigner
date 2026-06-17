from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

import models
import services


@pytest.fixture()
def db_session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False})
    models.SessionLocal.configure(bind=engine)
    models.Base.metadata.create_all(bind=engine)
    db = models.SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def sample_project(db_session):
    project = services.create_project({"name": "Orders Map"}, db_session)
    project = services.upsert_table(
        project["id"],
        {
            "name": "customers",
            "x": 80,
            "y": 100,
            "width": 460,
            "columns": [
                {"name": "id", "column_type": "INT", "nullable": False, "primary_key_order": 1, "auto_increment": True, "position": 0},
                {"name": "email", "column_type": "VARCHAR(255)", "nullable": False, "unique": True, "position": 1},
            ],
        },
        db_session,
    )
    project = services.upsert_table(
        project["id"],
        {
            "name": "orders",
            "x": 650,
            "y": 130,
            "width": 460,
            "columns": [
                {"name": "id", "column_type": "INT", "nullable": False, "primary_key_order": 1, "auto_increment": True, "position": 0},
                {"name": "customer_id", "column_type": "INT", "nullable": False, "indexed": True, "position": 1},
            ],
        },
        db_session,
    )
    customers = next(table for table in project["tables"] if table["name"] == "customers")
    orders = next(table for table in project["tables"] if table["name"] == "orders")
    customer_id = next(column for column in customers["columns"] if column["name"] == "id")
    order_customer_id = next(column for column in orders["columns"] if column["name"] == "customer_id")
    return services.upsert_relationship(
        project["id"],
        {
            "source_table_id": orders["id"],
            "source_column_id": order_customer_id["id"],
            "target_table_id": customers["id"],
            "target_column_id": customer_id["id"],
            "cardinality": "many-to-one",
            "label": "customer",
        },
        db_session,
    )


def test_pdf_layout_empty_project():
    layout = services.pdf_layout({"tables": []})
    assert layout["page_width"] == 1224
    assert layout["page_height"] == 792


def test_pdf_layout_single_and_multi_table(sample_project):
    single = services.pdf_layout({"tables": [sample_project["tables"][0]]})
    multi = services.pdf_layout(sample_project)
    assert single["page_width"] == 1224
    assert single["page_height"] == 792
    assert multi["page_width"] == single["page_width"]
    assert multi["scale"] <= single["scale"]


def test_pdf_page_size_options():
    letter = services.pdf_layout({"tables": []}, page_size="letter", orientation="portrait")
    a3 = services.pdf_layout({"tables": []}, page_size="a3", orientation="landscape")
    arch_e = services.pdf_layout({"tables": []}, page_size="arch_e", orientation="landscape")
    assert letter["page_width"] == 612
    assert letter["page_height"] == 792
    assert a3["page_width"] == 1191
    assert a3["page_height"] == 842
    assert arch_e["page_width"] == 3456
    assert arch_e["page_height"] == 2592


def test_relationship_endpoint_uses_column_row(sample_project):
    layout = services.pdf_layout(sample_project)
    rel = sample_project["relationships"][0]
    source = services.relationship_endpoint(sample_project, rel, "source", layout)
    target = services.relationship_endpoint(sample_project, rel, "target", layout)
    assert source is not None
    assert target is not None
    assert source != target
    source_table = next(table for table in sample_project["tables"] if table["id"] == rel["source_table_id"])
    box = services.table_box(source_table, layout)
    assert box["y"] <= source[1] <= box["y"] + box["height"]


def test_api_pdf_export_returns_pdf(sample_project):
    pytest.importorskip("reportlab")
    web_server = importlib.import_module("web_server")
    client = TestClient(web_server.app)
    response = client.get(f"/api/projects/{sample_project['id']}/export/pdf?page_size=a3&orientation=landscape")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")


def test_sql_and_json_exports_still_work(sample_project, db_session):
    project = services.project_or_raise(sample_project["id"], db_session)
    sql = services.generate_mysql_sql(project)
    exported = services.export_json(sample_project["id"], db_session)
    assert "CREATE TABLE IF NOT EXISTS `customers`" in sql
    assert exported["format"] == "database-map-designer.v1"


def test_ef_core_export_context_payload(sample_project, db_session):
    context = services.get_ef_core_export_context(sample_project["id"], db_session)
    assert context["format"] == "database-map-designer.ef-core-context.v1"
    assert context["provider"] == "neutral"
    assert context["agent_instructions"]["recommended_style"] == "EF Core fluent configuration"
    customers = next(entity for entity in context["entities"] if entity["table_name"] == "customers")
    orders = next(entity for entity in context["entities"] if entity["table_name"] == "orders")
    assert customers["suggested_class_name"] == "Customers"
    assert customers["primary_key"]["columns"][0]["suggested_property_name"] == "Id"
    email = next(prop for prop in customers["properties"] if prop["column_name"] == "email")
    assert email["csharp_type"] == "string"
    assert email["fluent_hints"]["has_max_length"] == 255
    assert any(index["is_unique"] for index in customers["indexes"])
    relationship = context["relationships"][0]
    assert relationship["source"]["entity_name"] == orders["suggested_class_name"]
    assert relationship["target"]["entity_name"] == customers["suggested_class_name"]
    assert relationship["fluent_hints"]["foreign_key_property"] == "CustomerId"


def test_ef_core_export_context_warnings_and_name_collisions(db_session):
    project = services.create_project({"name": "class"}, db_session)
    project = services.upsert_table(
        project["id"],
        {
            "name": "class",
            "columns": [
                {"name": "namespace", "column_type": "MYSTERY", "nullable": True},
                {"name": "name-value", "column_type": "VARCHAR(20)", "nullable": True},
                {"name": "name_value", "column_type": "VARCHAR(20)", "nullable": True},
            ],
        },
        db_session,
    )
    context = services.get_ef_core_export_context(project["id"], db_session)
    entity = context["entities"][0]
    property_names = [prop["suggested_property_name"] for prop in entity["properties"]]
    assert entity["suggested_class_name"] == "ClassEntity"
    assert "NamespaceProperty" in property_names
    assert "NameValue2" in property_names
    codes = {warning["code"] for warning in context["warnings"]}
    assert "missing_primary_key" in codes
    assert "duplicate_csharp_name" in codes
    assert "unsupported_sql_type" in codes


def test_mcp_read_write_tool_flow(tmp_path):
    pytest.importorskip("mcp")
    engine = create_engine(f"sqlite:///{tmp_path / 'mcp.db'}", connect_args={"check_same_thread": False})
    models.SessionLocal.configure(bind=engine)
    models.Base.metadata.create_all(bind=engine)

    mcp_server = importlib.import_module("mcp_server")
    project = mcp_server.create_project("MCP Orders")
    project = mcp_server.upsert_table(project["id"], {"name": "accounts", "columns": [{"name": "id", "column_type": "INT", "nullable": False, "primary_key_order": 1}]})
    project = mcp_server.upsert_table(project["id"], {"name": "invoices", "columns": [{"name": "id", "column_type": "INT", "nullable": False, "primary_key_order": 1}, {"name": "account_id", "column_type": "INT", "nullable": False}]})
    accounts = next(table for table in project["tables"] if table["name"] == "accounts")
    invoices = next(table for table in project["tables"] if table["name"] == "invoices")
    account_pk = accounts["columns"][0]
    invoice_fk = next(column for column in invoices["columns"] if column["name"] == "account_id")
    project = mcp_server.upsert_relationship(
        project["id"],
        {
            "source_table_id": invoices["id"],
            "source_column_id": invoice_fk["id"],
            "target_table_id": accounts["id"],
            "target_column_id": account_pk["id"],
        },
    )
    assert project["relationships"]
    assert mcp_server.validate_project(project["id"])["ok"] is True
    assert "CREATE TABLE IF NOT EXISTS" in mcp_server.export_sql(project["id"])
    ef_context = mcp_server.get_ef_core_export_context(project["id"])
    assert ef_context["format"] == "database-map-designer.ef-core-context.v1"
    assert ef_context["entities"]
    assert ef_context["relationships"]
