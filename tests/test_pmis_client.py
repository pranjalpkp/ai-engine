import httpx
import pytest

from app.clients.pmis_client import PMISClient, PMISClientError
from app.core.config import Settings


def make_settings(**overrides):
    values = {
        "pmis_base_url": "http://pmis.test",
        "pmis_bearer_token": "test-token",
        "request_timeout_seconds": 2,
    }
    values.update(overrides)
    return Settings(**values)


def test_get_candidate_info_sends_expected_request():
    def handler(request):
        assert request.method == "POST"
        assert request.url.path == "/recommendations/getCandidateInfo"
        assert request.headers["Authorization"] == "Bearer test-token"
        assert request.read() == b'{"user":1303255}'

        return httpx.Response(
            200,
            json={"user_id": 1303255, "skills": ["Python"]},
        )

    transport = httpx.MockTransport(handler)

    with PMISClient(
        settings=make_settings(),
        transport=transport,
    ) as client:
        result = client.get_candidate_info(1303255)

    assert result["user_id"] == 1303255
    assert result["skills"] == ["Python"]


def test_get_internship_page_sends_pagination():
    def handler(request):
        assert request.method == "POST"
        assert request.url.path == "/recommendations/getInternshipDetails"

        import json

        payload = json.loads(request.read())
        assert payload == {
            "pagination": {"page": 2, "size": 50},
            "search": None,
        }

        return httpx.Response(
            200,
            json={
                "items": [{"id": 10, "title": "Python Intern"}],
                "page": 2,
                "size": 50,
                "totalItems": 101,
                "totalPages": 3,
            },
        )

    with PMISClient(
        settings=make_settings(),
        transport=httpx.MockTransport(handler),
    ) as client:
        result = client.get_internship_page(page=2, size=50)

    assert result["page"] == 2
    assert len(result["items"]) == 1
    assert result["totalPages"] == 3


@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("get_candidate_info", {"user_id": 0}),
        ("get_candidate_info", {"user_id": -1}),
        ("get_internship_page", {"page": -1}),
        ("get_internship_page", {"size": 0}),
        ("get_internship_page", {"size": 101}),
    ],
)
def test_invalid_arguments_are_rejected(method, args):
    with PMISClient(settings=make_settings()) as client:
        with pytest.raises(ValueError):
            getattr(client, method)(**args)


def test_http_error_is_converted_to_pmis_client_error():
    def handler(request):
        return httpx.Response(503, json={"error": "Unavailable"})

    with PMISClient(
        settings=make_settings(),
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(PMISClientError, match="HTTP 503"):
            client.get_candidate_info(1303255)


def test_timeout_is_converted_to_pmis_client_error():
    def handler(request):
        raise httpx.ReadTimeout(
            "Simulated timeout",
            request=request,
        )

    with PMISClient(
        settings=make_settings(),
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(PMISClientError, match="timed out"):
            client.get_candidate_info(1303255)


def test_invalid_json_is_rejected():
    def handler(request):
        return httpx.Response(200, text="not-json")

    with PMISClient(
        settings=make_settings(),
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(PMISClientError, match="invalid JSON"):
            client.get_candidate_info(1303255)