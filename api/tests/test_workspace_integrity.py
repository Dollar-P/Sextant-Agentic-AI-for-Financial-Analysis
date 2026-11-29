import io
import json
import zipfile

from api import portable


def test_workspace_is_lazy_and_read_only(client):
    result = client.get("/api/assets/PAM/workspace/overview")
    assert result.status_code == 200
    value = result.json()
    assert value["instrument"]["issuer"] == "Pampa Energía"
    assert value["instrument"]["shares_per_ads"] == 25
    assert "statements" not in value["data"]
    crypto = client.get("/api/assets/BTC-USD/workspace/fundamentals").json()
    assert "statements" not in crypto["data"]
    assert client.get("/api/assets/NVDA/workspace/macro?series=unknown").status_code == 422


def test_run_export_is_portable_and_redacted(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fixture-secret-value")
    monkeypatch.setattr(portable.queries, "run_detail", lambda rid: {
        "run": {"run_id": rid, "name": "Pampa Energía"},
        "snapshots": [{"id": 4}],
        "configuration": {"api_key": "fixture-secret-value", "risk": "available"},
    })
    monkeypatch.setattr(portable.queries, "snapshot", lambda sid: {
        "run_id": "fixture", "payload": {"text": "fixture-secret-value", "url": "https://example.org/?token=secret"},
    })
    response = client.get("/api/runs/fixture/export")
    assert response.status_code == 200 and response.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
        assert z.namelist() == ["manifest.json", "report.json", "evidence/snapshot_4.json"]
        report = z.read("report.json")
        assert "Pampa Energía".encode() in report
        assert json.loads(report)["export_schema_version"] == 1
        assert b"fixture-secret-value" not in b"".join(z.read(name) for name in z.namelist())
