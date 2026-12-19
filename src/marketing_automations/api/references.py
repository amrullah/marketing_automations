"""Reference library HTTP API (ADR 0007). Thin: storage lives in storage.references and ai.images."""

import logging

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from ..ai.images import MAX_UPLOAD_BYTES, InvalidImage, UnsupportedImage, check_image, save_library_reference
from ..settings import Settings
from ..storage.references import (
    ReferenceAd, ReferenceInvalid, ReferenceNotFound, ReferenceRepository, content_hash, default_name, new_id,
)

log = logging.getLogger(__name__)


class ReferenceEdit(BaseModel):
    """Only fields that are sent are changed; tags, when sent, is the complete list."""

    name: str | None = None
    source_url: str | None = None
    note: str | None = None
    tags: list[str] | None = None


def build_references_router(settings: Settings, repo: ReferenceRepository) -> APIRouter:
    r = APIRouter(prefix="/api/references")

    def out(ref: ReferenceAd) -> dict:
        return {
            "id": ref.id, "name": ref.name, "source_url": ref.source_url, "note": ref.note, "status": ref.status,
            "tags": ref.tags, "template_count": ref.template_count, "created_at": ref.created_at,
            "thumb_url": settings.media_url(ref.thumb_uri), "image_url": settings.media_url(ref.image_uri),
        }

    def found(reference_id: str) -> ReferenceAd:
        try:
            return repo.get(reference_id)
        except ReferenceNotFound:
            raise HTTPException(404, detail="Reference not found") from None

    @r.get("")
    def list_references(tag: str | None = None, include_retired: bool = False) -> list[dict]:
        return [out(x) for x in repo.list(tag=tag, include_retired=include_retired)]

    @r.get("/tags")
    def tags() -> list[dict]:
        return repo.tag_counts()

    @r.post("")
    def upload(file: UploadFile = File(...), name: str | None = Form(None)):
        """One image per request; the page sends a batch a few at a time, so one bad image never stops the rest."""
        data = file.file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, detail="The image is larger than 5 MB")
        try:
            check_image(data)
        except UnsupportedImage as exc:
            raise HTTPException(415, detail=str(exc)) from exc
        except InvalidImage as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        digest = content_hash(data)
        existing = repo.by_hash(digest)
        if existing is not None:
            return _json({**out(existing), "existing": True}, 200)
        try:
            chosen = (name or "").strip() or default_name(file.filename)
            rid = new_id()
            uris = save_library_reference(settings, rid, data)
            ref = repo.create(reference_id=rid, name=chosen, digest=digest, image_uri=uris[0], ai_uri=uris[1],
                              thumb_uri=uris[2])
        except ReferenceInvalid as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        except InvalidImage as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        return _json({**out(ref), "existing": False}, 201)

    @r.get("/{reference_id}")
    def detail(reference_id: str) -> dict:
        ref = found(reference_id)
        return {**out(ref), "templates": repo.templates_made_from(reference_id)}

    @r.patch("/{reference_id}")
    def edit(reference_id: str, body: ReferenceEdit) -> dict:
        found(reference_id)
        try:
            return out(repo.update(reference_id, body.model_dump(exclude_unset=True)))
        except ReferenceInvalid as exc:
            raise HTTPException(422, detail=str(exc)) from exc

    @r.post("/{reference_id}/retire")
    def retire(reference_id: str) -> dict:
        found(reference_id)
        return out(repo.set_status(reference_id, "retired"))

    @r.post("/{reference_id}/restore")
    def restore(reference_id: str) -> dict:
        found(reference_id)
        return out(repo.set_status(reference_id, "active"))

    return r


def _json(body: dict, status: int):
    from fastapi.responses import JSONResponse

    return JSONResponse(body, status_code=status)
