"""Image cleanup HTTP API (ADR 0010 #3). Stateless: nothing is stored here."""

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile

from ..ai.images import MAX_UPLOAD_BYTES, InvalidImage
from ..cleanup.removers import AlreadyTransparent, BackgroundRemover, RemovalFailed, RemoverUnavailable
from ..cleanup.service import remove_background


def build_images_router(removers: list[BackgroundRemover]) -> APIRouter:
    r = APIRouter(prefix="/api/images")
    methods = {m.key: m for m in removers}

    @r.get("/removers")
    def list_removers() -> list[dict]:
        out = []
        for m in removers:
            reason = m.unavailable_reason()
            out.append({"key": m.key, "label": m.label, "note": m.note, "available": reason is None, "reason": reason})
        return out

    @r.post("/remove-background", response_class=Response, responses={200: {"content": {"image/png": {}}}})
    def remove(image: UploadFile = File(...), method: str = Form(...)) -> Response:
        if method not in methods:
            raise HTTPException(422, detail="Unknown background removal method")
        try:
            png = remove_background(image.file.read(MAX_UPLOAD_BYTES + 1), methods[method])
        except InvalidImage as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        except AlreadyTransparent as exc:
            raise HTTPException(409, detail={"code": "already_transparent", "message": str(exc)}) from exc
        except RemoverUnavailable as exc:
            raise HTTPException(503, detail=str(exc)) from exc
        except RemovalFailed as exc:
            raise HTTPException(502, detail=str(exc)) from exc
        return Response(png, media_type="image/png")

    return r
