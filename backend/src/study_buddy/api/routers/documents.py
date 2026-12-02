from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Response, UploadFile

from study_buddy.api.deps import ServiceDep, SettingsDep, UserDep
from study_buddy.persistence.repository import DocumentInfo

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=DocumentInfo, status_code=201)
async def upload_document(
    service: ServiceDep,
    user: UserDep,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
) -> DocumentInfo:
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    return await service.ingest_document(user, file.filename or "upload.txt", data)


@router.get("", response_model=list[DocumentInfo])
async def list_documents(service: ServiceDep, user: UserDep) -> list[DocumentInfo]:
    return await service.list_documents(user)


@router.delete("/{document_id}", status_code=204)
async def delete_document(document_id: str, service: ServiceDep, user: UserDep) -> Response:
    await service.delete_document(user, document_id)
    return Response(status_code=204)
