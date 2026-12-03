import pytest
import httpx2
from src.models.errors import *

@pytest.mark.parametrize("error_exc", [
    (APIError(code=429, response_json={"Message": "rate limit exceeded"}), RATE_LIMIT),
    (ServerError(code=504, response_json={"Message": "timeout"}), TIMEOUT),
    (ServerError(code=503, response_json={"Message": "internal server error"}), SERVER_ERROR),
    (ClientError(code=400, response_json={"Message": "bad request"}), CLIENT_ERROR),
    (httpx.TimeoutException(message="Request timed out"), TIMEOUT),
    (httpx.TransportError(message="Network error"), NETWORK),
    (httpx2.ReadTimeout("read timed out"), TIMEOUT),
    (httpx2.RemoteProtocolError("Server disconnected without sending a response."), NETWORK),
    (RuntimeError("something else"), UNKNOWN),
])
def test_classify_error(error_exc):
    exc, expected_type = error_exc
    assert classify_error(exc) == expected_type
