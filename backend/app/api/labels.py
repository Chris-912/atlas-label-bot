from fastapi import APIRouter, HTTPException

from app.schemas import PasteCorrectRequest, PasteCorrectResponse
from app.services.paste_corrector import PasteCorrector

router = APIRouter(prefix="/api/labels", tags=["labels"])


@router.post("/correct", response_model=PasteCorrectResponse)
def correct_pasted_labels(payload: PasteCorrectRequest) -> PasteCorrectResponse:
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Paste text is required.")

    return PasteCorrector().correct(text)
