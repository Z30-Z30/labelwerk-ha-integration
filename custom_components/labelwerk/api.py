"""Client for the Labelwerk label API (/api/v1)."""

import json
from typing import Any

import aiohttp
from yarl import URL

TIMEOUT = aiohttp.ClientTimeout(total=30)
# The server answers a print request only when the printer is done
PRINT_TIMEOUT = aiohttp.ClientTimeout(total=300, connect=15)


class LabelwerkError(Exception):
    """Base error of the Labelwerk client."""


class LabelwerkConnectionError(LabelwerkError):
    """The server cannot be reached."""


class LabelwerkTimeoutError(LabelwerkConnectionError):
    """The server did not answer in time."""


class LabelwerkUnsupportedError(LabelwerkError):
    """Something answers, but not the label API of Labelwerk 0.4.0 or newer."""


class LabelwerkApiError(LabelwerkError):
    """Labelwerk refused the request, and says why."""

    def __init__(self, status: int, code: str, message: str) -> None:
        """Initialize the error."""
        super().__init__(message)
        self.status = status
        self.code = code


class LabelwerkAuthError(LabelwerkApiError):
    """The API token is missing or wrong."""


def normalize_url(value: str) -> str:
    """Return the base address of a server; raise ValueError if it is none."""
    value = value.strip()
    if "://" not in value:
        value = f"http://{value}"
    url = URL(value)
    if url.scheme not in ("http", "https") or not url.host or url.user or url.password:
        raise ValueError("Not an http(s) address")
    return str(url.with_query(None).with_fragment(None)).rstrip("/")


class LabelwerkClient:
    """Talks to one Labelwerk server."""

    def __init__(
        self, session: aiohttp.ClientSession, url: str, token: str | None = None
    ) -> None:
        """Initialize the client."""
        self._session = session
        self._url = url
        self._headers = {"Authorization": f"Bearer {token}"} if token else {}

    async def about(self) -> dict[str, Any]:
        """Return name and version of the server."""
        about = await self._request("GET", "")
        if about.get("name") != "Labelwerk":
            raise LabelwerkUnsupportedError("This is not a Labelwerk server")
        return about

    async def printers(self) -> list[dict[str, Any]]:
        """Return the printers with their state."""
        printers = (await self._request("GET", "/printers")).get("printers")
        if not isinstance(printers, list):
            raise LabelwerkUnsupportedError("The list of printers is missing")
        return printers

    async def preview(self, label: dict[str, Any]) -> dict[str, Any]:
        """Draw a label without printing it; the picture is base64 in `image`."""
        return await self._request("POST", "/preview?format=json", label)

    async def print(self, label: dict[str, Any]) -> dict[str, Any]:
        """Print a label. Never repeated here: that could print it twice."""
        return await self._request("POST", "/print", label, PRINT_TIMEOUT)

    async def _request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        timeout: aiohttp.ClientTimeout = TIMEOUT,
    ) -> dict[str, Any]:
        try:
            async with self._session.request(
                method,
                f"{self._url}/api/v1{path}",
                json=body,
                headers=self._headers,
                timeout=timeout,
                # A redirect would turn a POST into a GET
                allow_redirects=False,
            ) as response:
                status = response.status
                raw = await response.read()
        except TimeoutError as error:
            raise LabelwerkTimeoutError("Labelwerk did not answer in time") from error
        except aiohttp.ClientError as error:
            raise LabelwerkConnectionError(str(error)) from error

        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise LabelwerkUnsupportedError(
                f"Unexpected answer from the server (HTTP {status})"
            )
        if status == 200:
            return data

        code = str(data.get("code", "error"))
        message = str(data.get("error", f"HTTP {status}"))
        if status == 401 or code == "token-needed":
            raise LabelwerkAuthError(status, code, message)
        raise LabelwerkApiError(status, code, message)
