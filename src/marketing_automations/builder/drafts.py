"""First drafts as server jobs: one thread per chosen model (ADR 0012 #1, #2), in rounds (ADR 0013 #5, #6).

A round holds what the owner chose and the exact text that was sent. A retry or an added model stays in its round and
sends that text again; a new round sends the current form.

A brief reserves the template ID. The template itself is created only when a draft is kept. This assumes one server
process: drafts still running at start-up were cut off, and are marked failed.
"""

import logging
import threading
import time

from ..catalogue.service import Catalogue
from ..costs.calls import CallLog
from ..costs.pricing import Cost, cost_fields
from ..design.completeness import missing_fields
from ..design.fields import STYLES
from ..settings import Settings
from ..storage.drafts import DraftRepository
from ..storage.references import normalise_tag
from ..storage.templates import Template, TemplateNotFound, TemplateRepository, new_id
from .request import build_request, round_changes
from .service import BuilderError, BuilderService, RoundRejected
from .wording import check_wording

log = logging.getLogger(__name__)

MAX_DRAFTS = 3  # running or successful drafts of one round
WORKERS = 6  # drafts designed at once, over all briefs
INTERRUPTED = "This draft was interrupted by a restart of the tool. Try it again."


class DraftConflict(Exception):
    """The brief no longer allows this; the API answers 409."""


class DraftService:
    def __init__(self, settings: Settings, builder: BuilderService, repo: DraftRepository,
                 templates: TemplateRepository, calls: CallLog, catalogue: Catalogue) -> None:
        self.settings, self.builder, self.repo = settings, builder, repo
        self.templates, self.calls, self.catalogue = templates, calls, catalogue
        self._lock = threading.RLock()  # limits hold, and a draft is not kept, saved or discarded halfway
        self._workers = threading.BoundedSemaphore(WORKERS)
        repo.fail_running(INTERRUPTED)

    # ---- reading
    def _request(self, template_id: str) -> dict:
        request = self.repo.request(template_id)
        if request is None:
            raise TemplateNotFound(template_id)
        return request

    def _candidate(self, template_id: str, candidate_id: str) -> dict:
        c = self.repo.candidate(candidate_id)
        if c is None or c["template_id"] != template_id:
            raise TemplateNotFound(candidate_id)
        return c

    def _draft(self, c: dict) -> dict:
        model = self.catalogue.repo.model(c["model_id"])
        style = self._request(c["template_id"])["style"]
        missing = missing_fields(c["html"], c["settings"], style) if c["html"] is not None else []
        return {"id": c["id"], "round": c["round"], "model": c["model_id"], "model_label": model.label if model else c["model_id"],
                "effort": c["effort"], "status": c["status"], "error": c["error"], "note": c["note"],
                "has_design": c["html"] is not None, "missing": missing, "duration_ms": c["duration_ms"],
                **cost_fields("cost", Cost(c["cost_micro_usd"], c["cost_up_to"], c["cost_estimated"]))}

    def drafts(self, template_id: str) -> list[dict]:
        """The drafts that can still be kept: none after the first save."""
        with self._lock:
            request = self.repo.request(template_id)
            if request is None or request["saved_at"]:
                return []
            return [{**self._draft(c), "kept": c["id"] == request["kept_candidate_id"]}
                    for c in self.repo.candidates(template_id)]

    def view(self, template_id: str) -> dict:
        with self._lock:
            request = self._request(template_id)
            thumb, rounds = request["reference_thumb_uri"], self.repo.rounds(template_id)
            return {
                **{k: request[k] for k in ("template_id", "name", "style", "reference_id", "created_at", "saved_at",
                                           "kept_candidate_id")},
                "prompt": rounds[-1]["free_text"],
                "rounds": [self._round_view(r, before) for r, before in zip(rounds, [None, *rounds])],
                "reference_url": self.settings.media_url(thumb) if thumb else None,
                "has_template": self.templates.exists(template_id),
                "drafts": [self._draft(c) for c in self.repo.candidates(template_id)],
                **cost_fields("total_cost", self.calls.total_for_template(template_id)),
            }

    @staticmethod
    def _round_view(r: dict, before: dict | None) -> dict:
        return {**{k: r[k] for k in ("number", "inputs", "tags_used", "tags_removed", "request_text", "created_at")},
                "prompt": r["free_text"], "changes": round_changes(before, r) if before else []}

    def unfinished(self) -> list[dict]:
        return [self.view(tid) for tid in self.repo.unfinished()]

    def preview(self, template_id: str, candidate_id: str, **options) -> str:
        c = self._candidate(template_id, candidate_id)
        if c["html"] is None:
            raise TemplateNotFound(candidate_id)
        return self.builder.preview_design(c["html"], c["css"], c["settings"], c["manifest"], **options)

    # ---- starting
    def _images(self, request: dict) -> list[bytes]:
        uri = request["reference_thumb_uri"]
        return [self.settings.media_path(uri).read_bytes()] if uri else []

    def _checked(self, choice: dict | None, with_image: bool):
        """(choice, model) for one draft, refusing what is known to fail before anything is sent."""
        chosen = choice or self.builder.config.current()["template_create"]
        fm = self.builder.config.for_choice(chosen)
        self.builder.check_can_send("template_create", fm, with_image)
        if choice:
            self.builder.check_choice("template_create", choice)
        return chosen, fm

    @staticmethod
    def _tags(tags: list[str], has_reference: bool) -> list[str]:
        """Tags come from a reference, so without one there are none."""
        return list(dict.fromkeys(t for t in map(normalise_tag, tags) if t)) if has_reference else []

    def check(self, *, style: str, inputs: dict, tags: list[str], prompt: str, has_reference: bool) -> dict:
        """What the AI would be asked, and the wording to point out. Stores nothing and calls no AI."""
        chosen = self.builder.check_guided(style, inputs)
        return {"request_text": build_request(style=style, inputs=chosen, tags=self._tags(tags, has_reference),
                                              free_text=prompt, has_reference=has_reference),
                "findings": check_wording(prompt)}

    def _add_round(self, template_id: str, *, style: str, inputs: dict, tags_used: list[str], tags_removed: list[str],
                   prompt: str, has_reference: bool) -> dict:
        """`inputs` are checked. Stores the round with the text that all its drafts send."""
        used, removed = self._tags(tags_used, has_reference), self._tags(tags_removed, has_reference)
        text = build_request(style=style, inputs=inputs, tags=used, free_text=prompt, has_reference=has_reference)
        return self.repo.add_round(template_id, inputs=inputs, tags_used=used, tags_removed=removed, free_text=prompt,
                                   request_text=text)

    def start(self, *, style: str, name: str | None, prompt: str, reference, choices: list[dict],
              inputs: dict | None = None, tags_used: list[str] = (), tags_removed: list[str] = ()) -> str:
        """`reference` is a storage.references.ReferenceAd or None. No choices: the Settings default."""
        chosen = self.builder.check_brief(style, prompt, reference is not None, inputs)
        checked = [self._checked(c, reference is not None) for c in (choices or [None])]
        tid = new_id()
        with self._lock:
            self.repo.create_request(
                template_id=tid, name=name, style=style,
                reference_id=reference.id if reference else None,
                reference_image_uri=reference.image_uri if reference else None,
                reference_thumb_uri=reference.ai_uri if reference else None)
            rnd = self._add_round(tid, style=style, inputs=chosen, tags_used=tags_used, tags_removed=tags_removed,
                                  prompt=prompt, has_reference=reference is not None)
            ids = self.repo.add_candidates(tid, rnd["id"], [c for c, _ in checked])
        self._run(tid, ids, [fm for _, fm in checked])
        return tid

    def _open(self, template_id: str) -> dict:
        """The brief, if it still takes drafts."""
        request = self._request(template_id)
        if request["saved_at"]:
            raise DraftConflict("The template has been saved, so no more drafts can be made for it.")
        return request

    def new_round(self, template_id: str, *, inputs: dict, tags_used: list[str], tags_removed: list[str], prompt: str,
                  choices: list[dict]) -> None:
        """Ask again with the current form. Earlier rounds, and drafts still running, are left alone."""
        with self._lock:
            request = self._open(template_id)
            has_reference = bool(request["reference_thumb_uri"])
            chosen = self.builder.check_brief(request["style"], prompt, has_reference, inputs)
            checked = [self._checked(c, has_reference) for c in choices]
            rnd = self._add_round(template_id, style=request["style"], inputs=chosen, tags_used=tags_used,
                                  tags_removed=tags_removed, prompt=prompt, has_reference=has_reference)
            ids = self.repo.add_candidates(template_id, rnd["id"], [c for c, _ in checked])
        self._run(template_id, ids, [fm for _, fm in checked])

    def add(self, template_id: str, choice: dict, number: int | None = None) -> dict:
        """Retry, or try another model, within one round (the latest if none is named), with its stored request."""
        with self._lock:
            request = self._open(template_id)
            rounds = self.repo.rounds(template_id)
            rnd = rounds[-1] if number is None else next((r for r in rounds if r["number"] == number), None)
            if rnd is None:
                raise TemplateNotFound(f"{template_id}, round {number}")
            if sum(c["status"] in ("running", "ok") for c in self.repo.candidates(template_id)
                   if c["round_id"] == rnd["id"]) >= MAX_DRAFTS:
                raise DraftConflict(f"A round can have {MAX_DRAFTS} drafts at most.")
            chosen, fm = self._checked(choice, bool(request["reference_thumb_uri"]))
            if rnd["request_text"] is None:  # from before rounds stored their request (#9)
                self.repo.set_request_text(rnd["id"], build_request(
                    style=request["style"], inputs=rnd["inputs"], tags=rnd["tags_used"], free_text=rnd["free_text"],
                    has_reference=bool(request["reference_thumb_uri"])))
            [cid] = self.repo.add_candidates(template_id, rnd["id"], [chosen])
        self._run(template_id, [cid], [fm])
        return self._draft(self.repo.candidate(cid))

    def _run(self, template_id: str, ids: list[str], models: list) -> None:
        for cid, fm in zip(ids, models):
            threading.Thread(target=self._job, args=(template_id, cid, fm), name=f"draft-{cid}", daemon=True).start()

    def _job(self, template_id: str, candidate_id: str, fm) -> None:
        with self._workers:
            started, spent, design, error = time.monotonic(), [], None, None
            label = self.builder.model_label(fm.model)
            try:
                request = self._request(template_id)
                rnd = self.repo.round(self._candidate(template_id, candidate_id)["round_id"])
                cand, _ = self.builder.first_draft(
                    template_id=template_id, style=request["style"], name=request["name"], request=rnd["request_text"],
                    tone=rnd["inputs"].get("tone"), images=self._images(request), model=fm, spent=spent)
                design = {"design_name": cand.ai_name, "html": cand.html, "css": cand.css, "settings": cand.settings,
                          "manifest": cand.manifest, "note": cand.notes}
            except RoundRejected as exc:
                error = f"{label}: the design didn't follow the template rules, even after a retry. " \
                        + "; ".join(exc.violations[:5])
            except Exception as exc:  # anything else must not leave the draft running for ever
                log.error("Draft failed: template=%s model=%s: %s", template_id, fm.model, exc, exc_info=True)
                error = f"{label}: {exc}"
            duration = round((time.monotonic() - started) * 1000)
            try:
                self._finish(template_id, candidate_id, design, error, sum(spent, Cost()), duration)
            except Exception:
                log.exception("Could not record a draft: template=%s candidate=%s", template_id, candidate_id)

    def _finish(self, template_id: str, candidate_id: str, design, error, cost, duration: int) -> None:
        with self._lock:
            request = self.repo.request(template_id)
            if request is None or request["saved_at"]:  # discarded or saved while it ran: only its cost is kept
                design = None
            self.repo.finish(candidate_id, design=design, error=error, cost=cost, duration_ms=duration)

    # ---- keeping, discarding
    def keep(self, template_id: str, candidate_id: str) -> None:
        with self._lock:
            request = self._request(template_id)
            c = self._candidate(template_id, candidate_id)
            if request["saved_at"]:
                raise DraftConflict("The template has been saved, so its other drafts are gone.")
            if c["status"] != "ok":
                raise DraftConflict("Only a finished draft can be kept.")
            if request["kept_candidate_id"] == candidate_id:
                return
            design = {k: c[k] for k in ("html", "css", "settings", "manifest")}
            choice = {"model": c["model_id"], "effort": c["effort"]}
            if self.templates.exists(template_id):
                name = self.templates.get(template_id).name
                design["manifest"] = {**design["manifest"], "name": name}
                self.templates.add_revision(template_id, source="ai_create", note=c["note"] or "", **design)
                self.templates.set_choice(template_id, "template_create", choice)
            else:
                name = (request["name"] or c["design_name"] or STYLES[request["style"]]["label"]).strip()
                self.templates.create(
                    template_id=template_id, name=name, style=request["style"], source="ai_create",
                    note=c["note"] or "", reference_id=request["reference_id"],
                    reference_image_uri=request["reference_image_uri"],
                    reference_thumb_uri=request["reference_thumb_uri"],
                    ai_choices={"template_create": choice}, **design)
            self.repo.set_kept(template_id, candidate_id)

    def discard(self, template_id: str) -> None:
        with self._lock:
            self._request(template_id)
            if self.templates.exists(template_id):
                raise DraftConflict("This brief is a template now. Retire the template instead.")
            self.repo.discard(template_id)

    def saved(self, template: Template) -> None:
        with self._lock:
            self.repo.mark_saved(template.id)

    # ---- results (#7)
    def results(self) -> list[dict]:
        out = []
        for r in self.repo.results():
            model = self.catalogue.repo.model(r["model_id"])
            out.append({"model": r["model_id"], "model_label": model.label if model else r["model_id"],
                        "effort": r["effort"], "compared": r["compared"], "kept": r["kept"], "failed": r["failed"],
                        "avg_duration_ms": r["duration_ms"],
                        **(cost_fields("avg_cost", Cost(r["cost"], r["up_to"], r["estimated"])) if r["cost"] is not None
                           else {"avg_cost_micro_usd": None})})
        return out
