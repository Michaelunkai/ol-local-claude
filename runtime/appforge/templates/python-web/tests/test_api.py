"""API and page tests. Each test gets a fresh SQLite file from the client fixture."""
from app.main import app


def test_health_reports_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_home_page_renders_title_and_form(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert app.title in r.text
    assert 'id="add-form"' in r.text
    assert "Add item" in r.text


def test_add_item_returns_201_and_list_contains_it(client):
    r = client.post("/api/items", json={"title": "Buy milk", "note": "2 litres"})
    assert r.status_code == 201
    body = r.json()
    assert body["title"] == "Buy milk" and body["note"] == "2 litres" and body["id"] > 0
    items = client.get("/api/items").json()
    assert [i["title"] for i in items] == ["Buy milk"]


def test_home_page_shows_saved_items(client):
    client.post("/api/items", json={"title": "Water plants"})
    assert "Water plants" in client.get("/").text


def test_blank_title_is_rejected_with_422(client):
    r = client.post("/api/items", json={"title": "   "})
    assert r.status_code == 422
    assert client.get("/api/items").json() == []


def test_missing_title_is_rejected_with_422(client):
    r = client.post("/api/items", json={"note": "no title here"})
    assert r.status_code == 422


def test_overlong_note_is_rejected_with_422(client):
    r = client.post("/api/items", json={"title": "ok", "note": "x" * 1001})
    assert r.status_code == 422


def test_delete_removes_item_and_unknown_id_is_404(client):
    item = client.post("/api/items", json={"title": "Temp"}).json()
    assert client.delete(f"/api/items/{item['id']}").status_code == 204
    assert client.get("/api/items").json() == []
    assert client.delete(f"/api/items/{item['id']}").status_code == 404
