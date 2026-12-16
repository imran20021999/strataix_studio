"""Provider routes: HTTP concerns only."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..catalog import ModelCatalog
from ..db import get_db
from ..deps import get_current_user, get_model_catalog
from ..models import User
from ..schemas import ProviderList
from ..services import connections as connections_service
from ..services import providers as providers_service

router = APIRouter(prefix="/providers", tags=["providers"])


@router.get("", response_model=ProviderList)
def list_providers(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    catalog: ModelCatalog = Depends(get_model_catalog),
) -> dict:
    statuses = providers_service.list_providers(
        connections_service.provider_keys(db, user), catalog
    )
    return {
        "providers": [
            {
                "id": status.id,
                "label": status.label,
                "configured": status.configured,
                "models": [{"id": m.id, "label": m.label} for m in status.models],
                "default_model": status.default_model,
                "hosted_tools": sorted(status.hosted_tools),
            }
            for status in statuses
        ]
    }
