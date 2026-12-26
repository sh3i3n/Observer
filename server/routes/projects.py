"""Private projects for authenticated operators."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, insert, select, update

from server.auth import current_session, database
from server.models import Project

router = APIRouter(prefix="/projects", tags=["Projects"])
ProjectId = Annotated[int, Path(ge=1, le=2_147_483_647)]


class ProjectInput(BaseModel):
    # Reject owner_id and other unexpected fields from clients.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f]+$")


class ProjectView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    created_at: datetime


def owned(project_id: int, owner_id: int):
    return (Project.id == project_id) & (Project.owner_id == owner_id)


def require_project(project: Project | None) -> ProjectView:
    if project is None:
        raise HTTPException(404, "Project not found")
    return ProjectView.model_validate(project)


@router.post("", status_code=201)
def create_project(data: ProjectInput, session=Depends(current_session)) -> ProjectView:
    with database() as db:
        statement = insert(Project).values(owner_id=session.id, name=data.name).returning(Project)
        result = require_project(db.scalar(statement))
        db.commit()
        return result


@router.get("")
def list_projects(session=Depends(current_session)) -> list[ProjectView]:
    with database() as db:
        statement = select(Project).where(Project.owner_id == session.id).order_by(Project.id.desc())
        return [ProjectView.model_validate(row) for row in db.scalars(statement)]


@router.get("/{project_id}")
def get_project(project_id: ProjectId, session=Depends(current_session)) -> ProjectView:
    with database() as db:
        statement = select(Project).where(owned(project_id, session.id))
        return require_project(db.scalar(statement))


@router.patch("/{project_id}")
def rename_project(project_id: ProjectId, data: ProjectInput,
                   session=Depends(current_session)) -> ProjectView:
    with database() as db:
        statement = (
            update(Project)
            .where(owned(project_id, session.id))
            .values(name=data.name)
            .returning(Project)
        )
        result = require_project(db.scalar(statement))
        db.commit()
        return result


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: ProjectId, session=Depends(current_session)):
    with database() as db:
        statement = delete(Project).where(owned(project_id, session.id)).returning(Project.id)
        if db.scalar(statement) is None:
            raise HTTPException(404, "Project not found")
        db.commit()
    return Response(status_code=204)
