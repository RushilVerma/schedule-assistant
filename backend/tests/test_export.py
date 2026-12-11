import io

import openpyxl

API = "/api/v1"
ACTIVITIES = [
    {"name": "Gym", "category": "health", "start_time": "07:00", "end_time": "08:00"},
    {"name": "=1+1", "category": "other", "start_time": "11:00", "end_time": "12:00"},
]


def save_schedule(client):
    saved = client.post(
        f"{API}/schedule/templates", json={"name": "Day", "activities": ACTIVITIES}
    )
    assert saved.status_code == 201, saved.text


def download(client):
    response = client.get(f"{API}/export/excel")
    assert response.status_code == 200
    assert response.headers["content-disposition"] == 'attachment; filename="dayflow-2026-12-11.xlsx"'
    return response.content


def rows(sheet):
    return [list(row) for row in sheet.iter_rows(values_only=True)]


def test_excel_has_schedule_progress_and_history(client):
    save_schedule(client)
    gym = client.get(f"{API}/dashboard").json()["today"][0]
    entry = {"activity_id": gym["activity_id"], "date": gym["schedule_date"], "status": "completed"}
    assert client.post(f"{API}/activities", json=entry).status_code < 300

    book = openpyxl.load_workbook(io.BytesIO(download(client)))

    assert book.sheetnames == ["Schedule", "Today", "History", "Chat"]
    assert rows(book["Schedule"])[1][:4] == ["Gym", "07:00", "08:00", "health"]
    # It is 10:00: the gym was reported, the 11:00 block has not started.
    assert rows(book["Today"])[1:] == [
        ["07:00", "08:00", "Gym", "health", "Done"],
        ["11:00", "12:00", "=1+1", "other", "Upcoming"],
    ]
    history = rows(book["History"])[1]
    assert history[:4] == ["2026-12-11", "Gym", "health", "Done"]
    assert not history[6] and not history[7]  # no actual times were given, so none appear


def test_names_are_never_formulas(client):
    save_schedule(client)
    book = openpyxl.load_workbook(io.BytesIO(download(client)))
    cell = book["Schedule"]["A3"]
    assert (cell.value, cell.data_type) == ("=1+1", "s")


def test_the_excel_file_can_be_imported_again(client):
    save_schedule(client)
    file = {"file": ("backup.xlsx", download(client))}

    preview = client.post(f"{API}/schedule/import", files=file)

    assert preview.status_code == 200, preview.text
    found = [(a["name"], a["start_time"], a["end_time"]) for a in preview.json()["activities"]]
    assert found == [("Gym", "07:00", "08:00"), ("=1+1", "11:00", "12:00")]


def test_excel_works_before_there_is_any_data(client):
    book = openpyxl.load_workbook(io.BytesIO(download(client)))
    assert [len(rows(sheet)) for sheet in book.worksheets] == [1, 1, 1, 1]


def test_original_file_comes_back_unchanged(client):
    assert client.get(f"{API}/export").json() == {"original_file": None}
    assert client.get(f"{API}/export/original").status_code == 404

    data = b"Activity,Start,End\nGym,07:00,08:00\n"
    preview = client.post(f"{API}/schedule/import", files={"file": ("my day.csv", data)}).json()
    # Not offered until the import is approved.
    assert client.get(f"{API}/export").json() == {"original_file": None}

    confirm = {"name": "Day", "activities": preview["activities"]}
    url = f"{API}/schedule/import/{preview['document_id']}/confirm"
    assert client.post(url, json=confirm).status_code == 201

    assert client.get(f"{API}/export").json() == {"original_file": "my day.csv"}
    response = client.get(f"{API}/export/original")
    assert response.content == data
    assert "attachment" in response.headers["content-disposition"]
    assert "my%20day.csv" in response.headers["content-disposition"]
