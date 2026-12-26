"""Import one page at a time into a private project."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from server.auth import current_session, database
from server.models import Observation, Project, Source
from server.parsers.fetch import DEMO, canonical_url, fetch_page
from server.parsers.website import Page, parse_page
from server.routes.projects import ProjectId, owned

router = APIRouter(prefix="/projects/{project_id}/sources", tags=["Sources"])
SourceId = Annotated[int, Path(ge=1, le=2_147_483_647)]


class SourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(max_length=2048, examples=[DEMO])

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        return canonical_url(value)


class SourceView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    url: str
    created_at: datetime


class Result(SourceView):
    title: str
    description: str
    links: list[str]
    fetched_at: datetime | None


def require_owner(db, project_id, user_id, *, lock=False):
    query = select(Project.id).where(owned(project_id, user_id))
    if lock:
        query = query.with_for_update()
    if db.scalar(query) is None:
        raise HTTPException(404, "Project not found")


def check_import(project_id, user_id, url):
    with database() as db:
        require_owner(db, project_id, user_id)
        if db.scalar(select(Source.id).where(Source.project_id == project_id, Source.url == url)):
            raise HTTPException(409, "Source already imported")


def read_result(db, source):
    rows = db.scalars(select(Observation).where(
        Observation.source_id == source.id
    ).order_by(Observation.id)).all()
    fields = {row.field: row.value for row in rows}
    return Result(
        id=source.id, url=source.url, created_at=source.created_at,
        title=fields.get("title", ""), description=fields.get("description", ""),
        links=[row.value for row in rows if row.field == "link"],
        fetched_at=rows[0].fetched_at if rows else None,
    )


def save_page(project_id: int, user_id: int, url: str, page: Page) -> Result:
    with database() as db:
        # The project could have been deleted while waiting for the network.
        require_owner(db, project_id, user_id, lock=True)
        source = db.scalar(insert(Source).values(project_id=project_id, url=url)
                           .on_conflict_do_nothing(constraint="uq_project_url").returning(Source))
        if source is None:
            raise HTTPException(409, "Source already imported")
        fields = [("title", page.title), ("description", page.description)]
        fields.extend(("link", link) for link in page.links)
        db.add_all(Observation(source_id=source.id, field=key, value=value)
                   for key, value in fields if value)
        result = read_result(db, source)
        db.commit()
        return result


@router.post("", status_code=201)
async def import_page(project_id: ProjectId, data: SourceInput,
                      session=Depends(current_session)) -> Result:
    await run_in_threadpool(check_import, project_id, session.id, data.url)
    html = await fetch_page(data.url)
    page = await run_in_threadpool(parse_page, html, data.url)
    if not (page.title or page.description or page.links):
        raise HTTPException(422, "No supported fields found on page")
    return await run_in_threadpool(save_page, project_id, session.id, data.url, page)


@router.get("")
def list_sources(project_id: ProjectId, session=Depends(current_session)) -> list[SourceView]:
    with database() as db:
        require_owner(db, project_id, session.id)
        query = select(Source).where(Source.project_id == project_id).order_by(Source.id.desc())
        return [SourceView.model_validate(source) for source in db.scalars(query)]


@router.get("/{source_id}")
def get_source(project_id: ProjectId, source_id: SourceId, session=Depends(current_session)) -> Result:
    with database() as db:
        require_owner(db, project_id, session.id)
        source = db.scalar(select(Source).where(Source.id == source_id, Source.project_id == project_id))
        if source is None:
            raise HTTPException(404, "Source not found")
        return read_result(db, source)


@router.delete("/{source_id}", status_code=204)
def delete_source(project_id: ProjectId, source_id: SourceId, session=Depends(current_session)):
    with database() as db:
        require_owner(db, project_id, session.id, lock=True)
        statement = delete(Source).where(Source.id == source_id, Source.project_id == project_id)
        if db.scalar(statement.returning(Source.id)) is None:
            raise HTTPException(404, "Source not found")
        db.commit()
    return Response(status_code=204)
