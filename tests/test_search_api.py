import copy
import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

from jobfeed.feed import load, search, fresher_feed, is_fresher
from app import Handler, handle_request


# ---- search() ----

def test_search_default_matches_fresher_feed_sorted_and_same_ids():
    data = load()
    results = search(data)
    expected_ids = {j["id"] for j in fresher_feed(data)}
    assert {j["id"] for j in results} == expected_ids
    dates = [j.get("posted_on") or "" for j in results]
    assert dates == sorted(dates, reverse=True)


def test_search_fresher_only_false_includes_more_and_a_non_fresher():
    data = load()
    fresher_only_true = search(data, fresher_only=True)
    fresher_only_false = search(data, fresher_only=False)
    assert len(fresher_only_false) >= len(fresher_only_true)
    assert any(not is_fresher(j) for j in fresher_only_false)


def test_search_city_case_insensitive():
    data = load()
    a = search(data, city="pune", fresher_only=False)
    b = search(data, city="PUNE", fresher_only=False)
    c = search(data, city="Pune", fresher_only=False)
    assert {j["id"] for j in a} == {j["id"] for j in b} == {j["id"] for j in c}
    assert len(a) > 0
    assert all(j["city"] == "Pune" for j in a)


def test_search_city_alias():
    data = load()
    bangalore = search(data, city="bangalore", fresher_only=False)
    assert len(bangalore) > 0
    assert all(j["city"] == "Bengaluru" for j in bangalore)

    gurgaon = search(data, city="gurgaon", fresher_only=False)
    assert len(gurgaon) > 0
    assert all(j["city"] == "Gurugram" for j in gurgaon)


def test_search_role_contains_case_insensitive_substring():
    data = load()
    results = search(data, role_contains="ANALYST", fresher_only=False)
    assert len(results) > 0
    assert all("analyst" in j["title"].casefold() for j in results)


def test_search_combined_city_and_role_no_match_returns_empty_list():
    data = load()
    results = search(data, city="Atlantis", role_contains="analyst", fresher_only=False)
    assert results == []


def test_search_blank_city_and_role_behave_like_none():
    data = load()
    assert search(data, city="   ", fresher_only=False) == search(data, city=None, fresher_only=False)
    assert search(data, role_contains="  ", fresher_only=False) == search(data, role_contains=None, fresher_only=False)


def test_search_does_not_mutate_input_and_returns_new_dicts():
    data = load()
    snapshot = copy.deepcopy(data)
    results = search(data, city="Pune", fresher_only=False)
    assert data == snapshot
    for r in results:
        for j in data:
            assert r is not j


def test_search_synthetic_sort_and_tie_order():
    jobs = [
        {"id": 1, "company": "A", "title": "Dev", "city": "Pune", "experience": "Fresher",
         "url": "https://x/1", "posted_on": "2026-01-01"},
        {"id": 2, "company": "B", "title": "Dev", "city": "Pune", "experience": "Fresher",
         "url": "https://x/2", "posted_on": "2026-01-03"},
        {"id": 3, "company": "C", "title": "Dev", "city": "Pune", "experience": "Fresher",
         "url": "https://x/3", "posted_on": "2026-01-02"},
        {"id": 4, "company": "D", "title": "Dev", "city": "Pune", "experience": "Fresher",
         "url": "https://x/4", "posted_on": "2026-01-03"},
    ]
    results = search(jobs, fresher_only=False)
    assert [j["id"] for j in results] == [2, 4, 3, 1]


def test_load_works_from_a_different_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data = load()
    assert len(data) == 325


# ---- handle_request() ----

def test_handle_request_health():
    status, body, headers = handle_request("GET", "/health")
    assert status == 200
    assert body["status"] == "ok"
    assert body["jobs_loaded"] == len(load())


def test_handle_request_jobs_city_and_q():
    status, body, headers = handle_request("GET", "/jobs?city=Pune&q=analyst")
    assert status == 200
    assert isinstance(body, list)
    assert headers["X-Total-Count"] == str(len(body))
    assert all(j["city"] == "Pune" for j in body)


def test_handle_request_trailing_slash_equivalent():
    a = handle_request("GET", "/jobs?city=Pune")
    b = handle_request("GET", "/jobs/?city=Pune")
    assert a == b


def test_handle_request_fresher_only_false_and_mixed_case():
    status1, body1, _ = handle_request("GET", "/jobs?fresher_only=false")
    status2, body2, _ = handle_request("GET", "/jobs?fresher_only=FALSE")
    assert status1 == status2 == 200
    assert body1 == body2


def test_handle_request_fresher_only_invalid_is_400():
    status, body, _ = handle_request("GET", "/jobs?fresher_only=maybe")
    assert status == 400
    assert "error" in body


def test_handle_request_unknown_path_is_404():
    status, body, _ = handle_request("GET", "/nope")
    assert status == 404
    assert body == {"error": "not found", "path": "/nope"}


def test_handle_request_post_is_405():
    status, body, headers = handle_request("POST", "/jobs")
    assert status == 405
    assert headers["Allow"] == "GET, HEAD"


def test_handle_request_unknown_param_is_ignored():
    status, body, _ = handle_request("GET", "/jobs?city=Pune&bogus=xyz")
    assert status == 200
    assert all(j["city"] == "Pune" for j in body)


def test_handle_request_root_path():
    status, body, _ = handle_request("GET", "/")
    assert status == 200
    assert body["service"] == "beep-job-feed-backend"


def test_handle_request_empty_path_same_as_root():
    status, body, _ = handle_request("GET", "")
    assert status == 200
    assert body["service"] == "beep-job-feed-backend"


def test_handle_request_health_trailing_slash():
    status, body, _ = handle_request("GET", "/health/")
    assert status == 200
    assert body["status"] == "ok"


# ---- real socket ----

def test_live_server_get_jobs():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        url = f"http://127.0.0.1:{port}/jobs?city=Pune&q=analyst"
        with urllib.request.urlopen(url, timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers["Content-Type"] == "application/json; charset=utf-8"
            data = json.loads(resp.read().decode("utf-8"))
            assert isinstance(data, list)
            assert all(j["city"] == "Pune" for j in data)
    finally:
        server.shutdown()
        server.server_close()


def test_live_server_head_jobs_empty_body():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        url = f"http://127.0.0.1:{port}/jobs?city=Pune"
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers["Content-Type"] == "application/json; charset=utf-8"
            assert resp.read() == b""
    finally:
        server.shutdown()
        server.server_close()
