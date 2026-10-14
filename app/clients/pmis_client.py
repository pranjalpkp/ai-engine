from typing import Any

import httpx

from app.core.config import Settings, get_settings


class PMISClientError(RuntimeError):
    """Raised when a PMIS API request fails."""


class PMISClient:
    """HTTP client for the existing PMIS Spring Boot APIs."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.settings = settings or get_settings()

        base_url = self.settings.pmis_base_url.strip().rstrip("/")
        if not base_url:
            raise ValueError("PMIS_BASE_URL must be configured")

        headers = {"Accept": "application/json"}

        token = self.settings.pmis_bearer_token.strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"

        self.client = httpx.Client(
            base_url=base_url,
            headers=headers,
            timeout=self.settings.request_timeout_seconds,
            transport=transport,
        )

    def close(self) -> None:
        """Close the underlying HTTP connection pool."""
        self.client.close()

    def __enter__(self) -> "PMISClient":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()

    def _post(
        self,
        path: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        try:
            response = self.client.post(path, json=payload)
            response.raise_for_status()

        except httpx.TimeoutException as exc:
            raise PMISClientError(
                "PMIS request timed out"
            ) from exc

        except httpx.HTTPStatusError as exc:
            raise PMISClientError(
                f"PMIS returned HTTP {exc.response.status_code}"
            ) from exc

        except httpx.RequestError as exc:
            raise PMISClientError(
                "Unable to connect to PMIS"
            ) from exc

        try:
            data = response.json()
        except ValueError as exc:
            raise PMISClientError(
                "PMIS returned invalid JSON"
            ) from exc

        if not isinstance(data, dict):
            raise PMISClientError(
                "PMIS returned an unexpected response format"
            )

        return data

    def get_candidate_info(self, user_id: int) -> dict[str, Any]:
        """Fetch a candidate profile using the PMIS user ID."""
        if isinstance(user_id, bool) or not isinstance(user_id, int):
            raise ValueError("user_id must be an integer")

        if user_id <= 0:
            raise ValueError("user_id must be positive")

        return self._post(
            self.settings.pmis_candidate_info_path,
            {"user": user_id},
        )

    def get_internship_page(
        self,
        *,
        page: int = 0,
        size: int = 100,
        search: str | None = None,
    ) -> dict[str, Any]:
        """Fetch one page of published internships from PMIS."""
        if isinstance(page, bool) or not isinstance(page, int):
            raise ValueError("page must be an integer")

        if page < 0:
            raise ValueError("page must be non-negative")

        if isinstance(size, bool) or not isinstance(size, int):
            raise ValueError("size must be an integer")

        if not 1 <= size <= 100:
            raise ValueError("size must be between 1 and 100")

        if search is not None and not isinstance(search, str):
            raise ValueError("search must be a string or None")

        return self._post(
            self.settings.pmis_internship_details_path,
            {
                "pagination": {
                    "page": page,
                    "size": size,
                },
                "search": search,
            },
        )