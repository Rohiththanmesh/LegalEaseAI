from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings

settings = get_settings()

use_memory = (
    settings.app_env == "test"
    or settings.dev_local_mode
    or settings.effective_task_runner in ("inline", "sync")
    or not settings.has_real_redis
)

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[settings.rate_limit_default],
    storage_uri="memory://" if use_memory else settings.redis_url,
    headers_enabled=False,
)
