import uuid

import pytest

from app.core.errors import AppError
from app.services.media_service import MediaService


def test_pending_path_is_bound_to_owner_and_target():
    owner_id = uuid.uuid4()
    property_id = uuid.uuid4()
    path = f"pending/properties/{property_id}/{owner_id}/{uuid.uuid4()}.png"

    assert MediaService._validate_pending_path(
        "properties", property_id, owner_id, path
    ) == path

    with pytest.raises(AppError) as raised:
        MediaService._validate_pending_path(
            "properties", uuid.uuid4(), owner_id, path
        )
    assert raised.value.code == "VALIDATION_ERROR"
