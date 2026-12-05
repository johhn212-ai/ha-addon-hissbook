"""Changing the circuits from the panel, now that the description only adds."""

from __future__ import annotations

from http import HTTPStatus

import httpx2
from sqlalchemy import select

from app.db import session_scope
from app.enums import CircuitKind
from app.ingress import CSRF_COOKIE
from app.models import Cabinet, Circuit, Rack
from tests.conftest import ClientFactory
from tests.test_housing_screens import ENGLISH, _build_housing


def _token(client: httpx2.Client) -> str:
    client.get("/housing/circuits")
    return client.cookies[CSRF_COOKIE]


def _first_circuit() -> Circuit:
    with session_scope() as session:
        circuit = session.scalar(select(Circuit).order_by(Circuit.id))
        assert circuit is not None
        session.expunge(circuit)
        return circuit


def test_the_circuits_are_listed_with_their_protection(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        response = client.get("/housing/circuits")

    assert response.status_code == HTTPStatus.OK
    assert "Add a circuit" in response.text


def test_a_circuit_is_changed_and_its_bimetal_taken_out(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        circuit = _first_circuit()
        with session_scope() as session:
            cabinet = session.scalar(select(Cabinet).order_by(Cabinet.id))
            assert cabinet is not None
            cabinet_id = cabinet.id

        response = client.post(
            f"/housing/circuits/{circuit.id}",
            data={
                "csrf_token": _token(client),
                "name": circuit.name,
                "label": "T4 podložka",
                "kind": CircuitKind.HEATING.value,
                "where": f"cabinet:{cabinet_id}",
                "rated_w": "22",
                "breaker": "R2",
                "bimetal_c": "",
                "thermal_fuse_c": "",
                "notes": "Podložka 22 W, regulace ESP + Shelly 2PM.",
            },
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        saved = session.get(Circuit, circuit.id)
        assert saved is not None
        assert saved.label == "T4 podložka"
        assert saved.rated_w == 22
        assert saved.bimetal_tenths_c is None
        assert saved.cabinet_id == cabinet_id
        assert saved.rack_id is None


def test_a_circuit_moved_to_a_rack_leaves_the_cabinet(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        circuit = _first_circuit()
        with session_scope() as session:
            rack = session.scalar(select(Rack).order_by(Rack.id))
            assert rack is not None
            rack_id = rack.id

        client.post(
            f"/housing/circuits/{circuit.id}",
            data={
                "csrf_token": _token(client),
                "name": circuit.name,
                "kind": CircuitKind.HEATING.value,
                "where": f"rack:{rack_id}",
            },
            follow_redirects=False,
        )

    with session_scope() as session:
        saved = session.get(Circuit, circuit.id)
        assert saved is not None
        assert saved.rack_id == rack_id
        assert saved.cabinet_id is None


def test_a_circuit_is_added_and_removed(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        token = _token(client)
        added = client.post(
            "/housing/circuits",
            data={"csrf_token": token, "name": "S1-T1-HID", "kind": CircuitKind.UVB.value},
            follow_redirects=False,
        )
        with session_scope() as session:
            circuit = session.scalar(select(Circuit).where(Circuit.name == "S1-T1-HID"))
            assert circuit is not None
            circuit_id = circuit.id
        removed = client.post(
            f"/housing/circuits/{circuit_id}/delete",
            data={"csrf_token": token},
            follow_redirects=False,
        )

    assert added.status_code == HTTPStatus.SEE_OTHER
    assert removed.status_code == HTTPStatus.SEE_OTHER
    with session_scope() as session:
        assert session.get(Circuit, circuit_id) is None


def test_a_code_another_circuit_has_is_refused(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        circuit = _first_circuit()
        response = client.post(
            "/housing/circuits",
            data={"csrf_token": _token(client), "name": circuit.name, "kind": "heating"},
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "Another circuit already has that code." in response.text


def test_a_cutout_out_of_range_is_refused(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        _build_housing()
        response = client.post(
            "/housing/circuits",
            data={
                "csrf_token": _token(client),
                "name": "X-1",
                "kind": "heating",
                "bimetal_c": "6000",
            },
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.BAD_REQUEST


def test_an_unknown_circuit_is_not_found(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        response = client.post(
            "/housing/circuits/4242",
            data={"csrf_token": _token(client), "name": "X", "kind": "heating"},
            follow_redirects=False,
        )

    assert response.status_code == HTTPStatus.NOT_FOUND
