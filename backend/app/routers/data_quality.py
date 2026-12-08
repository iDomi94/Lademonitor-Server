"""Datenqualitaets-Karte (siehe data_quality.py).

Nur Server und Web. Alles liest vorhandene Daten, keine Quelle wird abgefragt.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import data_quality, models
from ..auth import get_current_user
from ..database import get_db

router = APIRouter(prefix="/api/data-quality", tags=["data-quality"])

_ERRORS = {
    "not_found": (404, "Nicht gefunden"),
    "same_session": (422, "Ein Vorgang kann nicht mit sich selbst zusammengefuehrt werden"),
    "different_vehicle": (422, "Die Vorgaenge gehoeren zu verschiedenen Fahrzeugen"),
    "already_undone": (409, "Bereits rueckgaengig gemacht"),
    "kept_missing": (409, "Der behaltene Ladevorgang existiert nicht mehr"),
    "vehicle_missing": (409, "Das Fahrzeug existiert nicht mehr"),
    "unknown_source": (422, "Unbekannte Quelle"),
}


def _raise(err: data_quality.RepairError):
    status, detail = _ERRORS.get(str(err), (400, str(err)))
    raise HTTPException(status, detail)


def _check(check: str) -> str:
    if check not in data_quality.CHECKS:
        raise HTTPException(404, "Unbekannte Pruefung")
    return check


class MergeIn(BaseModel):
    keep_id: str
    drop_id: str


class DiscardIn(BaseModel):
    source: str
    vehicle_id: str


@router.get("")
def get_report(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return data_quality.report(db, user.id)


@router.post("/{check}/review")
def review(check: str, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    added = data_quality.mark_reviewed(db, user.id, _check(check))
    db.commit()
    return {"reviewed": added}


@router.delete("/{check}/review")
def unreview(check: str, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    removed = data_quality.unmark_reviewed(db, user.id, _check(check))
    db.commit()
    return {"removed": removed}


@router.post("/merge")
def merge(payload: MergeIn, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    try:
        undo = data_quality.merge_duplicates(db, user.id, payload.keep_id, payload.drop_id)
    except data_quality.RepairError as err:
        _raise(err)
    db.commit()
    return {"merge_id": undo.id, "kept_id": undo.kept_id}


@router.post("/merge/{merge_id}/undo")
def undo_merge(merge_id: str, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    try:
        restored = data_quality.undo_merge(db, user.id, merge_id)
    except data_quality.RepairError as err:
        _raise(err)
    db.commit()
    return {"restored_id": restored.id}


@router.post("/discard-open")
def discard_open(payload: DiscardIn, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    try:
        data_quality.discard_open(db, user.id, payload.source, payload.vehicle_id)
    except data_quality.RepairError as err:
        _raise(err)
    db.commit()
    return {"ok": True}
