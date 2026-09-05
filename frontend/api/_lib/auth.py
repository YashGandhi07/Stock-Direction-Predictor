import hmac
import os


def check_api_key(headers) -> bool:
    """Constant-time comparison of the caller's x-api-key against API_SECRET.

    Fails closed: if API_SECRET isn't configured, no key can ever match.
    """
    expected = os.environ.get("API_SECRET", "")
    provided = headers.get("x-api-key", "")
    return bool(expected) and hmac.compare_digest(expected, provided)
