"""Read and write registers through the REMKO HTTP API."""

import asyncio

from httpx import AsyncClient, HTTPError, HTTPStatusError, InvalidURL  # noqa: TID251

from .const import DEVICE_INFO_KEYS, HTTP_SMT_ID, HTTP_TIMEOUT, SLEEP_TIME_AFTER_SET_REQ


class RemkoResponseError(Exception):
    """The endpoint responded without usable register data."""


class RemkoWriteError(Exception):
    """A register write failed before the verification read."""


async def async_read_registers(
    client: AsyncClient, url: str, register_ids: list[int]
) -> tuple[dict[int, str], str | None]:
    """Read the requested registers and the reported firmware version."""
    response = await client.post(
        url,
        json={"SMT_ID": HTTP_SMT_ID, "query_list": list(register_ids)},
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


async def async_write_register(
    client: AsyncClient, url: str, register_id: int, raw_value: str
) -> None:
    """Send an encoded value to one REMKO register.

    Use the supplied HTTP client and endpoint to write raw_value to register_id.
    Accept an HTTP success response containing a JSON object with an optional
    register values object. Raise RemkoWriteError if the request fails or the
    response is malformed. A successful response returns None, without
    establishing whether the device has applied the requested value.
    """
    payload = {
        "SMT_ID": HTTP_SMT_ID,
        "query_list": [register_id],
        "values": {str(register_id): raw_value},
    }
    try:
        response = await client.post(url, json=payload, timeout=HTTP_TIMEOUT)
        response.raise_for_status()
    except (HTTPError, InvalidURL) as err:
        raise RemkoWriteError(f"Unable to write register {register_id}") from err

    try:
        data = response.json()
    except ValueError as err:
        raise RemkoWriteError("Invalid REMKO write response: malformed JSON") from err

    # Die tatsächliche Übernahme des Wertes wird durch die separate
    # Kontrollabfrage gemäß REQ-WRITE-002 und REQ-WRITE-003 bestätigt.
    if not isinstance(data, dict) or not isinstance(data.get("values", {}), dict):
        raise RemkoWriteError("Invalid REMKO write response")


async def async_write_and_read_register(
    client: AsyncClient | None, url: str, register_id: int, raw_value: str
) -> str | None:
    """Write a register and read it back after the configured delay.

    Use client and url for both requests to the resolved register_id. After
    sending raw_value successfully, wait for the device to apply the change.
    Return the raw readback of the requested register as a nonempty string, or
    None if the value is missing, empty or not a string. The caller must hold
    the device lock throughout the transaction and compare the returned value
    before publishing it.

    Raise RemkoWriteError when the client is missing or the write fails. Propagate
    HTTPError, InvalidURL and RemkoResponseError from the separate verification
    read.
    """
    if client is None:
        raise RemkoWriteError("No REMKO HTTP session")

    await async_write_register(client, url, register_id, raw_value)
    # REQ-WRITE-002: Die Wärmepumpe benötigt vor dem Rücklesen Zeit zur Übernahme.
    await asyncio.sleep(SLEEP_TIME_AFTER_SET_REQ)
    registers, _ = await async_read_registers(client, url, [register_id])
    value = registers.get(register_id)
    return value if isinstance(value, str) and value else None
