"""Encryption of stored secrets."""

import base64
from uuid import uuid4

import pytest

from app.crypto import SecretBox, SecretError, load_box

TENANT, ROW = uuid4(), uuid4()


def test_a_secret_round_trips_and_is_not_stored_in_clear():
    box = SecretBox(b"k" * 32)

    sealed = box.seal("sk-very-secret", tenant_id=TENANT, row_id=ROW)

    assert b"sk-very-secret" not in sealed
    assert box.open(sealed, tenant_id=TENANT, row_id=ROW) == "sk-very-secret"
    assert sealed != box.seal("sk-very-secret", tenant_id=TENANT, row_id=ROW)


@pytest.mark.parametrize(
    "opened_with",
    [
        {"tenant_id": uuid4(), "row_id": ROW},
        {"tenant_id": TENANT, "row_id": uuid4()},
    ],
)
def test_a_secret_moved_to_another_row_or_workspace_does_not_open(opened_with):
    box = SecretBox(b"k" * 32)
    sealed = box.seal("value", tenant_id=TENANT, row_id=ROW)

    with pytest.raises(SecretError):
        box.open(sealed, **opened_with)


def test_wrong_key_and_tampering_fail():
    sealed = SecretBox(b"k" * 32).seal("value", tenant_id=TENANT, row_id=ROW)
    tampered = sealed[:-1] + bytes([sealed[-1] ^ 1])

    for box, data in [(SecretBox(b"x" * 32), sealed), (SecretBox(b"k" * 32), tampered)]:
        with pytest.raises(SecretError):
            box.open(data, tenant_id=TENANT, row_id=ROW)
    with pytest.raises(SecretError):
        SecretBox(b"k" * 32).open(b"", tenant_id=TENANT, row_id=ROW)


@pytest.mark.parametrize("encoded", [None, "", "not base64!", base64.b64encode(b"short").decode()])
def test_an_unusable_master_key_is_refused(encoded):
    with pytest.raises(SecretError):
        load_box(encoded)
