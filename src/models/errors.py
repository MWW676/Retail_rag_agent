import httpx
from google.genai.errors import APIError, ClientError, ServerError

try:
    import httpx2
except ImportError:
    httpx2 = None

RATE_LIMIT = "rate_limit"
SERVER_ERROR = "server_error"
TIMEOUT = "timeout"
NETWORK = "network"
CLIENT_ERROR = "client_error"
UNKNOWN = "unknown"
EMPTY_RESPONSE = "empty_response"
INVALID_OUTPUT = "invalid_output"

# Only these are retried inside the client (single API call level).
RETRYABLE_ERRORS = {RATE_LIMIT, SERVER_ERROR, TIMEOUT, NETWORK}

_HTTP_LIBS = [lib for lib in (httpx, httpx2) if lib is not None]
TIMEOUT_EXCEPTIONS = tuple(lib.TimeoutException for lib in _HTTP_LIBS)
TRANSPORT_EXCEPTIONS = tuple(lib.TransportError for lib in _HTTP_LIBS)

def classify_error(exc: BaseException) -> str:
    """Map an exception to one of the error_type categories above."""
    if isinstance(exc, APIError):
        if exc.code == 429:
            return RATE_LIMIT
        if exc.code == 504:
            return TIMEOUT
        if isinstance(exc, ServerError):
            return SERVER_ERROR
        if isinstance(exc, ClientError):
            return CLIENT_ERROR
        return UNKNOWN
    # TimeoutException is a subclass of TransportError, so check it first.
    if isinstance(exc, TIMEOUT_EXCEPTIONS):
        return TIMEOUT
    if isinstance(exc, TRANSPORT_EXCEPTIONS):
        return NETWORK
    return UNKNOWN


def is_retryable(error_type: str) -> bool:
    return error_type in RETRYABLE_ERRORS

def is_retryable_exception(exc: BaseException) -> bool:
    """For tenacity's retry_if_exception, which passes the exception itself."""
    return is_retryable(classify_error(exc))
