from django.test import Client


def test_health_returns_ok():
    res = Client().get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}
