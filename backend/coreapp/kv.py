import hashlib
import ipaddress
import logging
import threading
import time
from functools import lru_cache

from django.conf import settings
from django.http.request import HttpRequest
from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from .error import ScratchCreationLimitExceeded
from .middleware import Request
from .models.github import GitHubUser

logger = logging.getLogger(__name__)

_COUNT_SCRIPT = """
local count = tonumber(redis.call("GET", KEYS[1]) or "0")
if count >= tonumber(ARGV[1]) then
    return math.max(1, redis.call("TTL", KEYS[1]))
end

if redis.call("INCR", KEYS[1]) == 1 then
    redis.call("EXPIRE", KEYS[1], ARGV[2])
end
return 0
"""

_failure_log_lock = threading.Lock()
_last_failure_log = 0.0


@lru_cache(maxsize=1)
def get_redis_client() -> Redis | None:
    if not settings.REDIS_URL:
        return None

    timeout = max(0.01, settings.REDIS_TIMEOUT_SECONDS)
    return Redis.from_url(
        settings.REDIS_URL,
        socket_connect_timeout=timeout,
        socket_timeout=timeout,
        decode_responses=True,
        protocol=2,
        retry=Retry(NoBackoff(), 0),
    )


def trusted_client_ip(request: Request | HttpRequest) -> str | None:
    """Read only the single-hop IP header overwritten by the trusted nginx proxy."""
    value = request.META.get("HTTP_X_REAL_IP")
    if not isinstance(value, str):
        return None

    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def _counter_key(client_ip: str) -> str:
    digest = hashlib.sha256(client_ip.encode("ascii")).hexdigest()
    return f"decompme:scratch-create:count:v1:{digest}"


def _log_redis_failure(error: Exception) -> None:
    global _last_failure_log
    now = time.monotonic()
    with _failure_log_lock:
        if now - _last_failure_log < 60:
            return
        _last_failure_log = now

    logger.warning(
        "Redis unavailable for scratch creation limits; allowing the request (%s)",
        error,
    )


def consume_scratch_creation(client_ip: str, limit: int) -> None:
    window = max(1, settings.SCRATCH_CREATE_WINDOW_SECONDS)
    try:
        redis_client = get_redis_client()
        if redis_client is None:
            return
        retry_after = redis_client.eval(
            _COUNT_SCRIPT, 1, _counter_key(client_ip), limit, window
        )
    except (RedisError, OSError, ValueError) as error:
        _log_redis_failure(error)
        return

    if retry_after:
        raise ScratchCreationLimitExceeded(limit, window, int(retry_after))


def enforce_scratch_creation_limit(request: Request) -> None:
    client_ip = trusted_client_ip(request)
    if client_ip is None:
        return

    limit = settings.SCRATCH_CREATE_ANONYMOUS_LIMIT
    if (
        request.user.is_authenticated
        and GitHubUser.objects.filter(user=request.user).exists()
    ):
        limit = settings.SCRATCH_CREATE_AUTHENTICATED_LIMIT
    consume_scratch_creation(client_ip, max(1, limit))
