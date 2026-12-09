from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.client import Client
from app.models.project import Project
from app.models.task import Task
from app.models.time_entry import TimeEntry
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate
from app.security import get_current_user_id

router = APIRouter(prefix="/projects", tags=["projects"])


def get_owned_client(client_id: int, user_id: int, db: Session) -> Client:
    client = (
        db.query(Client)
        .filter(Client.id == client_id, Client.user_id == user_id)
        .first()
    )
    if client is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return client


def get_owned_project(project_id: int, user_id: int, db: Session) -> Project:
    project = (
        db.query(Project)
        .join(Client, Project.client_id == Client.id)
        .filter(Project.id == project_id, Client.user_id == user_id)
        .first()
    )
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def attach_project_totals(projects: list[Project], db: Session) -> list[Project]:
    if not projects:
        return projects

    project_ids = [project.id for project in projects]

    rows = (
        db.query(
            Task.project_id,
            func.coalesce(func.sum(TimeEntry.minutes), 0).label("total_minutes"),
            func.coalesce(
                func.sum(
                    case(
                        (TimeEntry.billed.is_(True), TimeEntry.minutes),
                        else_=0,
                    )
                ),
                0,
            ).label("billed_minutes"),
            func.coalesce(
                func.sum(
                    case(
                        (TimeEntry.billed.is_(False), TimeEntry.minutes),
                        else_=0,
                    )
                ),
                0,
            ).label("unbilled_minutes"),
        )
        .join(TimeEntry, TimeEntry.task_id == Task.id)
        .filter(Task.project_id.in_(project_ids))
        .group_by(Task.project_id)
        .all()
    )

    totals_by_project = {row.project_id: row for row in rows}

    for project in projects:
        totals = totals_by_project.get(project.id)
        project.total_minutes = totals.total_minutes if totals else 0
        project.billed_minutes = totals.billed_minutes if totals else 0
        project.unbilled_minutes = totals.unbilled_minutes if totals else 0

    return projects


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Project:
    get_owned_client(payload.client_id, user_id, db)

    project = Project(client_id=payload.client_id, name=payload.name)
    db.add(project)
    db.commit()
    db.refresh(project)
    return attach_project_totals([project], db)[0]


@router.get("", response_model=list[ProjectResponse])
def list_projects(
    client_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> list[Project]:
    get_owned_client(client_id, user_id, db)

    projects = (
        db.query(Project)
        .filter(Project.client_id == client_id)
        .order_by(Project.id)
        .all()
    )
    return attach_project_totals(projects, db)


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Project:
    project = get_owned_project(project_id, user_id, db)
    return attach_project_totals([project], db)[0]


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: int,
    payload: ProjectUpdate,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Project:
    project = get_owned_project(project_id, user_id, db)
    updates = payload.model_dump(exclude_unset=True)

    if "name" in updates and updates["name"] is None:
        raise HTTPException(status_code=422, detail="Name cannot be null")
    if "status" in updates and updates["status"] is None:
        raise HTTPException(status_code=422, detail="Status cannot be null")

    for field, value in updates.items():
        setattr(project, field, value)

    db.commit()
    db.refresh(project)
    return attach_project_totals([project], db)[0]


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: int,
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Response:
    project = get_owned_project(project_id, user_id, db)
    db.delete(project)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
