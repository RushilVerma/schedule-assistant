from fastapi.testclient import TestClient

from app.main import create_app
from conftest import make_config
from files import CSV_SCHEDULE, pdf_lines, xlsx_schedule

API = "/api/v1"


def upload(client, name="plan.csv", data=CSV_SCHEDULE):
    return client.post(f"{API}/schedule/import", files={"file": (name, data)})


def approve(client, preview, name="My plan"):
    return client.post(
        f"{API}/schedule/import/{preview['document_id']}/confirm",
        json={"name": name, "activities": preview["activities"]},
    )


def test_health_and_time(client):
    assert client.get(f"{API}/health").json()["database"] == "ok"
    now = client.get(f"{API}/time").json()
    assert now["timezone"] == "Asia/Kolkata"
    assert now["local"].startswith("2026-12-11T10:00:00")
    assert now["utc_offset_minutes"] == 330


def test_dashboard_before_any_schedule(client):
    body = client.get(f"{API}/dashboard").json()
    assert body["schedule_name"] is None
    assert body["today"] == []
    assert body["greeting"] == "Good morning"


def test_pdf_import_is_previewed_then_saved_only_after_approval(client):
    response = upload(client, "plan.pdf", pdf_lines(["07:00 Wake up", "07:15 Gym"]))
    assert response.status_code == 200
    preview = response.json()
    assert [a["name"] for a in preview["activities"]] == ["Wake up", "Gym"]
    assert client.get(f"{API}/schedule/original").json() is None

    assert approve(client, preview).status_code == 201
    saved = client.get(f"{API}/schedule/original").json()
    assert saved["source"] == "pdf"
    assert saved["activity_count"] == 2


def test_dashboard_shows_current_and_next_from_the_approved_schedule(client):
    approve(client, upload(client).json())
    body = client.get(f"{API}/dashboard").json()
    assert [i["name"] for i in body["current"]] == ["HLD"]
    assert body["next"]["name"] == "Job search"
    assert body["today"][0]["name"] == "Sleep"
    assert body["today"][0]["from_previous_day"] is True
    statuses = {i["name"]: i["status"] for i in body["today"][1:]}
    assert statuses["Gym"] == "past"
    assert statuses["Project work"] == "upcoming"


def test_xlsx_import(client):
    preview = upload(client, "plan.xlsx", xlsx_schedule()).json()
    assert approve(client, preview).status_code == 201


def test_another_day_can_be_viewed(client):
    approve(client, upload(client).json())
    saturday = client.get(f"{API}/schedule/day", params={"date": "2026-12-12"}).json()
    assert "Gym" not in [i["name"] for i in saturday["items"]]


def test_an_import_cannot_be_approved_twice(client):
    preview = upload(client).json()
    approve(client, preview)
    assert approve(client, preview).status_code == 409


def test_invalid_rows_block_approval(client):
    preview = upload(client).json()
    preview["activities"][0]["start_time"] = ""
    response = approve(client, preview)
    assert response.status_code == 422
    assert response.json()["detail"]["issues"][0]["field"] == "start_time"
    assert client.get(f"{API}/schedule/original").json() is None


def test_discarding_deletes_the_uploaded_file(client, config):
    preview = upload(client).json()
    assert len(list(config.uploads_dir.iterdir())) == 1
    assert client.delete(f"{API}/schedule/import/{preview['document_id']}").status_code == 204
    assert list(config.uploads_dir.iterdir()) == []
    assert approve(client, preview).status_code == 409


def test_saving_keeps_earlier_versions(client):
    approve(client, upload(client).json(), "First")
    activities = [{"name": "Only thing", "start_time": "09:00", "end_time": "10:00"}]
    assert (
        client.post(
            f"{API}/schedule/templates", json={"name": "Second", "activities": activities}
        ).status_code
        == 201
    )
    versions = client.get(f"{API}/schedule/templates").json()
    assert [(v["name"], v["is_active"]) for v in versions] == [("Second", True), ("First", False)]

    client.post(f"{API}/schedule/templates/{versions[1]['id']}/activate")
    assert client.get(f"{API}/schedule/original").json()["name"] == "First"


def test_validate_does_not_save(client):
    activities = [{"name": "", "start_time": "09:00", "end_time": "10:00"}]
    issues = client.post(f"{API}/schedule/validate", json={"activities": activities}).json()
    assert issues["issues"][0]["field"] == "name"
    assert client.get(f"{API}/schedule/templates").json() == []


def test_rejects_bad_and_oversized_files(client, config):
    assert upload(client, "notes.txt", b"hello").status_code == 422
    too_big = b"a" * (config.max_upload_bytes + 1)
    assert upload(client, "big.csv", too_big).status_code == 413


def test_uploaded_filename_cannot_escape_the_upload_folder(client, config):
    assert upload(client, "../../evil.csv").json()["filename"] == "evil.csv"
    [stored] = list(config.uploads_dir.iterdir())
    assert "evil" not in stored.name  # stored under a random name
    assert not (config.data_dir.parent / "evil.csv").exists()


def test_other_websites_cannot_write(client):
    response = client.put(
        f"{API}/settings", json={"display_name": "x"}, headers={"Origin": "https://evil.example"}
    )
    assert response.status_code == 403
    local = client.put(
        f"{API}/settings", json={"display_name": "x"}, headers={"Origin": "http://127.0.0.1:8000"}
    )
    assert local.status_code == 200


def test_unknown_host_header_is_refused(client):
    assert client.get(f"{API}/health", headers={"Host": "attacker.example"}).status_code == 400


def test_settings_persist_and_are_validated(client):
    update = {"model": "qwen3.5:2b", "num_ctx": 2048, "cpu_only": True, "display_name": "Sam"}
    assert client.put(f"{API}/settings", json=update).status_code == 200
    saved = client.get(f"{API}/settings").json()
    assert {k: saved[k] for k in update} == update

    for bad in (
        {"ollama_url": "http://example.com:11434"},
        {"ollama_url": "http://127.0.0.1@example.com"},
        {"timezone": "Mars/Olympus"},
        {"num_ctx": 10},
        {"unknown": 1},
    ):
        assert client.put(f"{API}/settings", json=bad).status_code == 422, bad


def test_models_report(client):
    body = client.get(f"{API}/models").json()
    assert body["reachable"] and body["selected_installed"]
    assert body["models"][0]["processor"] == "75% GPU / 25% CPU"
    assert "slower" in body["warnings"][0]


def test_model_test_streams_tokens_and_timing(client):
    response = client.post(f"{API}/models/test")
    assert response.headers["content-type"].startswith("text/event-stream")
    assert 'data: {"text": "Ready "}' in response.text
    assert "event: done" in response.text
    assert '"tokens_per_second": 8.0' in response.text


def test_model_test_checks_availability_first(client):
    client.put(f"{API}/settings", json={"model": "missing:1b"})
    assert client.post(f"{API}/models/test").status_code == 404


def test_everything_else_works_while_ollama_is_offline(tmp_path, clock):
    # Real Ollama adapter pointed at a port nothing listens on.
    config = make_config(tmp_path, ollama_url="http://127.0.0.1:9")
    with TestClient(create_app(config, clock=clock, gpu_probe=lambda: [])) as client:
        status = client.get(f"{API}/models").json()
        assert status["reachable"] is False
        assert "Ollama is not running" in status["warnings"][0]
        assert client.post(f"{API}/models/test").status_code == 503

        assert approve(client, upload(client).json()).status_code == 201
        assert client.get(f"{API}/dashboard").json()["today"]
