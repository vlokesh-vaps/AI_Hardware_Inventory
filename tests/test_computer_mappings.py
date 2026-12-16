"""
Unit and integration tests for Computer-to-User mapping feature.
"""
import pytest

import services.inventory_service as inv_mod
from services.inventory_service import InventoryService
from app import create_app


@pytest.fixture
def isolated_mappings_file(tmp_path, monkeypatch):
    """Provides an isolated temporary user_mappings.json file for tests."""
    mappings_file = tmp_path / "user_mappings.json"
    monkeypatch.setattr(inv_mod, "USER_MAPPINGS_FILE", mappings_file)
    return mappings_file


@pytest.fixture
def client(isolated_mappings_file):
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_service_save_get_update_delete_mapping(tmp_path):
    service = InventoryService(user_mappings_file=tmp_path / "mappings.json")

    # Save valid mapping
    ok, msg, mapping = service.save_computer_user_mapping(
        computer_name="DESKTOP-TEST01",
        user_name="Alice Smith",
        department="Engineering",
        notes="Floor 2"
    )
    assert ok is True
    assert "Alice Smith" in msg
    assert mapping["computer_name"] == "DESKTOP-TEST01"
    assert mapping["user_name"] == "Alice Smith"
    assert mapping["department"] == "Engineering"
    assert mapping["notes"] == "Floor 2"
    assert mapping["assigned_at"]

    # Retrieve case-insensitively
    fetched = service.get_mapping_for_computer("desktop-test01")
    assert fetched is not None
    assert fetched["user_name"] == "Alice Smith"

    # Update existing mapping preserves assigned_at
    ok2, _, updated = service.save_computer_user_mapping(
        computer_name="DESKTOP-TEST01",
        user_name="Bob Jones",
        department="Finance",
        notes="Floor 4"
    )
    assert ok2 is True
    assert updated["user_name"] == "Bob Jones"
    assert updated["assigned_at"] == mapping["assigned_at"]

    # Delete mapping
    del_ok, del_msg = service.delete_computer_user_mapping("DESKTOP-TEST01")
    assert del_ok is True
    assert "Unassigned" in del_msg
    assert service.get_mapping_for_computer("DESKTOP-TEST01") is None

    # Delete non-existent mapping
    del_ok2, _ = service.delete_computer_user_mapping("DESKTOP-TEST01")
    assert del_ok2 is False


def test_service_validation_rejects_empty_fields(tmp_path):
    service = InventoryService(user_mappings_file=tmp_path / "mappings.json")

    ok1, msg1, _ = service.save_computer_user_mapping("", "Alice")
    assert ok1 is False
    assert "Computer name" in msg1

    ok2, msg2, _ = service.save_computer_user_mapping("PC-01", "   ")
    assert ok2 is False
    assert "User name" in msg2


def test_computers_web_routes(client):
    # GET /computers
    res = client.get("/computers")
    assert res.status_code == 200
    assert b"Computer-to-User Mapping" in res.data
    assert b"Map Computer to User Name" in res.data
    assert b"computer-mapping-form" in res.data

    # POST /computers/mapping
    post_res = client.post(
        "/computers/mapping",
        data={
            "computer_name": "TEST-WORKSTATION-99",
            "user_name": "Jane Doe",
            "department": "IT Operations",
            "notes": "Desk 14"
        },
        follow_redirects=True
    )
    assert post_res.status_code == 200
    assert b"Jane Doe" in post_res.data

    # POST /computers/unassign/<computer_name>
    unassign_res = client.post(
        "/computers/unassign/TEST-WORKSTATION-99",
        follow_redirects=True
    )
    assert unassign_res.status_code == 200
    assert b"Unassigned user" in unassign_res.data


def test_computer_mappings_api_crud(client):
    # Initially empty
    res_list = client.get("/api/computers/mappings")
    assert res_list.status_code == 200
    assert res_list.get_json()["count"] == 0

    # Invalid POST
    res_bad = client.post("/api/computers/mappings", json={"computer_name": "PC-1", "user_name": ""})
    assert res_bad.status_code == 400
    assert res_bad.get_json()["success"] is False

    # Valid POST
    res_create = client.post(
        "/api/computers/mappings",
        json={
            "computer_name": "PC-ALPHA",
            "user_name": "Charlie Brown",
            "department": "Support",
            "notes": "Remote"
        }
    )
    assert res_create.status_code == 200
    body = res_create.get_json()
    assert body["success"] is True
    assert body["mapping"]["user_name"] == "Charlie Brown"

    # GET detail
    res_detail = client.get("/api/computers/mappings/PC-ALPHA")
    assert res_detail.status_code == 200
    assert res_detail.get_json()["mapping"]["user_name"] == "Charlie Brown"

    # DELETE
    res_del = client.delete("/api/computers/mappings/PC-ALPHA")
    assert res_del.status_code == 200
    assert res_del.get_json()["success"] is True

    # GET detail after delete -> 404
    res_missing = client.get("/api/computers/mappings/PC-ALPHA")
    assert res_missing.status_code == 404


def test_inventory_page_displays_assigned_user_column(client):
    res = client.get("/inventory")
    assert res.status_code == 200
    assert b"Assigned User" in res.data
