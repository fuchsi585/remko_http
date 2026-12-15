"""Read registers from the REMKO HTTP API."""

from httpx import AsyncClient, HTTPStatusError  # noqa: TID251

from .const import DEVICE_INFO_KEYS, HTTP_TIMEOUT


class RemkoResponseError(Exception):
    """The endpoint responded without usable register data."""


async def async_read_registers(
    client: AsyncClient, url: str, register_ids: list[int]
) -> tuple[dict[int, str], str | None]:
    """Read the requested registers and the reported firmware version."""
    response = await client.post(
        url,
        json={"SMT_ID": "0" * 16, "query_list": list(register_ids)},
        timeout=HTTP_TIMEOUT,
    )
    response.raise_for_status()

    try:
        data = response.json()
    except ValueError as err:
        raise RemkoResponseError("Invalid REMKO response: malformed JSON") from err

    values = data.get("values") if isinstance(data, dict) else None
    if not isinstance(values, dict):
        raise RemkoResponseError("Invalid REMKO response: missing or invalid 'values'")

    registers = {
        register_id: value
        for register_id in register_ids
        if (value := values.get(str(register_id))) is not None
    }
    if not registers:
        raise RemkoResponseError("REMKO response contains no requested values")

    return registers, data.get("SMT_VERSION", "unknown")


async def async_read_device_info(
    client: AsyncClient, url: str
) -> tuple[dict[int, str], str | None]:
    """Read device metadata and fall back to the model after an unusable reply."""
    for register_ids in (list(DEVICE_INFO_KEYS.values()), [DEVICE_INFO_KEYS["model"]]):
        try:
            registers, firmware = await async_read_registers(client, url, register_ids)
        except (HTTPStatusError, RemkoResponseError):
            continue

        device_info = {
            register_id: value
            for register_id, value in registers.items()
            if isinstance(value, str) and value.strip()
        }
        if device_info:
            return device_info, firmware

    raise RemkoResponseError("REMKO response contains no usable device information")
