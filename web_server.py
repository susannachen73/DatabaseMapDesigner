"""FastAPI web server for Database Map Designer."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import config
import services
from models import get_session, init_db

init_db()

app = FastAPI(title=f"{config.APP_NAME} API", version=config.APP_VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).parent / "static"
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ColumnIn(BaseModel):
    id: int | None = None
    name: str
    column_type: str = "VARCHAR(255)"
    nullable: bool = True
    default_value: str = ""
    primary_key_order: int | None = None
    unique: bool = False
    indexed: bool = False
    auto_increment: bool = False
    comments: str = ""
    position: int = 0


class IndexIn(BaseModel):
    id: int | None = None
    name: str
    column_ids: list[int] = []
    unique: bool = False
    notes: str = ""


class TableIn(BaseModel):
    id: int | None = None
    name: str
    description: str = ""
    x: float = 120
    y: float = 120
    width: float = 460
    height: float = 172
    color: str = "#14a4ab"
    group_name: str = ""
    notes: str = ""
    columns: list[ColumnIn] = []
    indexes: list[IndexIn] = []


class RelationshipIn(BaseModel):
    id: int | None = None
    source_table_id: int
    source_column_id: int
    target_table_id: int
    target_column_id: int
    cardinality: str = "many-to-one"
    on_delete: str = "RESTRICT"
    on_update: str = "CASCADE"
    label: str = ""
    notes: str = ""


class ProjectIn(BaseModel):
    name: str = Field(min_length=1)
    description: str = ""
    dialect: str = "mysql"


class ProjectPayload(ProjectIn):
    id: int | None = None
    revision: int = 1
    metadata: dict[str, Any] = {}
    tables: list[TableIn] = []
    relationships: list[RelationshipIn] = []


@app.get("/", include_in_schema=False)
def root() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "app": config.APP_NAME, "version": config.APP_VERSION}


@app.get("/api/types")
def type_palette() -> dict[str, list[str]]:
    return {"mysql": services.MYSQL_TYPES, "generic": services.MYSQL_TYPES}


@app.get("/api/projects")
def list_projects(db: Session = Depends(get_session)) -> list[dict[str, Any]]:
    return services.list_projects(db)


@app.post("/api/projects", status_code=201)
def create_project(data: ProjectIn, db: Session = Depends(get_session)) -> dict[str, Any]:
    return services.create_project(data.model_dump(), db)


class ShapeIn(BaseModel):
    id: int | None = None
    shape_type: str  # rectangle, ellipse, polygon, textbox, line, polyline
    x: float
    y: float
    width: float
    height: float
    color: str = "#14a4ab"
    fill_color: str = "rgba(20,164,171,0.15)"
    stroke_width: float = 2.0
    font_size: float = 14.0
    stroke_style: str = "solid"
    text_content: str = ""
    text_color: str = ""
    polygon_points: list[list[float]] = []
    leaders: list[dict] = []
    stroke_fixed_size: int = 0  # 0=scale with zoom, 1=fixed screen size
    rotation: float = 0.0
    z_index: int = 0
    notes: str = ""


@app.get("/api/projects/{project_id}")
def get_project(project_id: int, db: Session = Depends(get_session)) -> dict[str, Any]:
    return _or_404(lambda: services.get_project(project_id, db))


@app.put("/api/projects/{project_id}")
def save_project(project_id: int, data: ProjectPayload, db: Session = Depends(get_session)) -> dict[str, Any]:
    return _or_404(lambda: services.save_project(project_id, data.model_dump(), db))


@app.delete("/api/projects/{project_id}")
def delete_project(project_id: int, db: Session = Depends(get_session)) -> dict[str, bool]:
    return _or_404(lambda: services.delete_project(project_id, db))


@app.get("/api/projects/{project_id}/validate")
def validate_project(project_id: int, db: Session = Depends(get_session)) -> dict[str, Any]:
    return _or_404(lambda: services.validate_schema(services.project_or_raise(project_id, db)))


@app.get("/api/projects/{project_id}/export/json")
def export_json(project_id: int, db: Session = Depends(get_session)) -> dict[str, Any]:
    return _or_404(lambda: services.export_json(project_id, db))


@app.post("/api/import/json", status_code=201)
def import_json(payload: ProjectPayload, db: Session = Depends(get_session)) -> dict[str, Any]:
    return services.import_json(payload.model_dump(), db)


@app.get("/api/projects/{project_id}/export/sql", response_class=PlainTextResponse)
def export_sql(project_id: int, db: Session = Depends(get_session)) -> str:
    return _or_404(lambda: services.generate_mysql_sql(services.project_or_raise(project_id, db)))


@app.get("/api/projects/{project_id}/export/pdf")
def export_pdf(
    project_id: int,
    page_size: str = Query("tabloid", pattern="^(letter|legal|tabloid|arch_d|arch_e|a4|a3|a2|a1|a0)$"),
    orientation: str = Query("landscape", pattern="^(portrait|landscape)$"),
    db: Session = Depends(get_session),
) -> Response:
    project = _or_404(lambda: services.project_or_raise(project_id, db))
    try:
        content = services.generate_pdf_bytes(project, page_size=page_size, orientation=orientation)
    except RuntimeError as exc:
        raise HTTPException(500, str(exc)) from exc
    filename = services.safe_filename(project.name) + ".pdf"
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _or_404(fn: Any) -> Any:
    try:
        return fn()
    except services.NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/projects/{project_id}/shapes", status_code=201)
def create_shape(project_id: int, data: ShapeIn, db: Session = Depends(get_session)) -> dict[str, Any]:
    return _or_404(lambda: services.upsert_shape(project_id, data.model_dump(), db))


@app.put("/api/projects/{project_id}/shapes/{shape_id}")
def update_shape(project_id: int, shape_id: int, data: ShapeIn, db: Session = Depends(get_session)) -> dict[str, Any]:
    data_dict = data.model_dump()
    data_dict["id"] = shape_id
    return _or_404(lambda: services.upsert_shape(project_id, data_dict, db))


@app.delete("/api/projects/{project_id}/shapes/{shape_id}")
def delete_shape(project_id: int, shape_id: int, db: Session = Depends(get_session)) -> dict[str, bool]:
    return _or_404(lambda: services.delete_shape(project_id, shape_id, db))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
