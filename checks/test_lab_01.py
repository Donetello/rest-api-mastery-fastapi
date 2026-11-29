"""Lab 1: the standard-library bookstore API and its Postman collection."""

import json

from harness import lab_dir

LAB = 1


def test_list_books_returns_200_and_json_array(api):
    resp = api.get("/books")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/json")
    assert isinstance(resp.json(), list)
    assert len(resp.json()) == 3


def test_create_book_returns_201_with_location_header(api):
    resp = api.post("/books", json={"title": "Refactoring", "author": "Martin Fowler"})
    assert resp.status_code == 201
    created = resp.json()
    assert resp.headers["location"] == f"/books/{created['id']}"
    assert api.get(resp.headers["location"]).json() == created


def test_unknown_book_returns_404(api):
    assert api.get("/books/9999").status_code == 404


def test_delete_returns_204_then_404(api):
    book_id = api.post("/books", json={"title": "Temp", "author": "Nobody"}).json()["id"]
    assert api.delete(f"/books/{book_id}").status_code == 204
    assert api.delete(f"/books/{book_id}").status_code == 404


def test_unrestful_endpoint_exists_for_the_exercise(api):
    resp = api.post("/getBookById", json={"id": 1})
    assert resp.status_code == 200
    assert resp.json()["id"] == 1


def test_postman_collection_is_valid_v2_1_json():
    path = lab_dir(LAB) / "lab-01.postman_collection.json"
    collection = json.loads(path.read_text(encoding="utf-8"))
    assert collection["info"]["schema"] == "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"
    assert collection["info"]["name"]
    assert collection["item"], "collection has no requests"
    for item in collection["item"]:
        assert item["name"]
        assert item["request"]["method"]
        assert item["request"]["url"]
