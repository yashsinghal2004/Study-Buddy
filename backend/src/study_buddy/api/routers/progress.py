from __future__ import annotations

from fastapi import APIRouter

from study_buddy.api.deps import ServiceDep, UserDep
from study_buddy.persistence.repository import TopicProgress

router = APIRouter(prefix="/progress", tags=["learning"])


@router.get("", response_model=list[TopicProgress])
async def progress(service: ServiceDep, user: UserDep) -> list[TopicProgress]:
    return await service.progress(user)
