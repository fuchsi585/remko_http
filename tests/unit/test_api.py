"""Unit tests for writing and reading back REMKO registers."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call

from httpx import Request, Response
import pytest

from custom_components.remko_http.api import (
    async_write_and_read_register,
    async_write_register,
)

URL = "http://192.0.2.1/cgi-bin/webapi.cgi"


@pytest.mark.requirement("REQ-HTTP-003", "REQ-HTTP-010")
@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"values": {"1082": "0190"}}, id="echoed-value"),
        pytest.param({"values": {}}, id="empty-values"),
        pytest.param({"SMT_VERSION": "4.25"}, id="no-values"),
    ],
)
async def test_async_write_register(payload: dict[str, object]) -> None:
    """Send the target register and accept a valid write acknowledgement.

    The simulated client returns a JSON object with or without register values.
    Verify the exact request and that the write returns normally in all cases.
    """
    response = Response(200, json=payload, request=Request("POST", URL))
    client = MagicMock(post=AsyncMock(return_value=response))

    await async_write_register(client, URL, 1082, "0190")

    client.post.assert_awaited_once_with(
        URL,
        json={
            "SMT_ID": "0" * 16,
            "query_list": [1082],
            "values": {"1082": "0190"},
        },
        timeout=15,
    )


@pytest.mark.requirement("REQ-WRITE-002")
@pytest.mark.parametrize(
    ("values", "expected"),
    [
        pytest.param({"1082": "01A0", "1083": "0001"}, "01A0", id="valid"),
        pytest.param(
            {"1083": "0001"},
            None,
            id="missing",
            marks=pytest.mark.requirement("REQ-WRITE-007"),
        ),
        pytest.param(
            {"1082": None},
            None,
            id="null",
            marks=pytest.mark.requirement("REQ-WRITE-007"),
        ),
        pytest.param(
            {"1082": ""},
            None,
            id="empty",
            marks=pytest.mark.requirement("REQ-WRITE-007"),
        ),
        pytest.param(
            {"1082": 400},
            None,
            id="nontext",
            marks=pytest.mark.requirement("REQ-WRITE-007"),
        ),
    ],
)
async def test_async_write_and_read_register_waits_for_readback(
    monkeypatch: pytest.MonkeyPatch,
    values: dict[str, object],
    expected: str | None,
) -> None:
    """Await the configured delay between writing and reading the same register.

    Return the raw value of the requested register only, even when the response
    includes additional registers or firmware metadata. Missing, empty and
    nontextual readback values must return None. The mocked delay checks the
    call order without waiting in real time.
    """
    request = Request("POST", URL)
    post = AsyncMock(
        side_effect=[
            Response(200, json={"values": {"1082": "0190"}}, request=request),
            Response(
                200,
                json={"values": values, "SMT_VERSION": "4.25"},
                request=request,
            ),
        ]
    )
    client = MagicMock(post=post)

    async def pause(_delay: float) -> None:
        """Check that only the write request has run when the delay starts."""
        post.assert_awaited_once()

    sleep = AsyncMock(side_effect=pause)
    monkeypatch.setattr(
        "custom_components.remko_http.api.asyncio", SimpleNamespace(sleep=sleep)
    )

    result = await async_write_and_read_register(client, URL, 1082, "0190")

    sleep.assert_awaited_once_with(0.4)
    assert post.await_args_list == [
        call(
            URL,
            json={
                "SMT_ID": "0" * 16,
                "query_list": [1082],
                "values": {"1082": "0190"},
            },
            timeout=15,
        ),
        call(
            URL,
            json={"SMT_ID": "0" * 16, "query_list": [1082]},
            timeout=15,
        ),
    ]
    assert result == expected
