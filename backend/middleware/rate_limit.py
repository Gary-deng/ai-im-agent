"""简单的内存中速率限制器，用于防止滥用"""

from datetime import datetime, timedelta
from collections import defaultdict
from functools import wraps
from fastapi import HTTPException, status


class RateLimiter:
    """内存中的速率限制器，支持基于IP或用户的限制"""

    def __init__(self):
        self.requests = defaultdict(list)  # key: client_id, value: [timestamp, ...]

    def is_allowed(self, client_id: str, limit: int, window_seconds: int) -> bool:
        """
        检查是否允许请求

        Args:
            client_id: 客户端标识（IP或user_id）
            limit: 时间窗口内允许的最大请求数
            window_seconds: 时间窗口大小（秒）

        Returns:
            是否允许请求
        """
        now = datetime.now()
        cutoff = now - timedelta(seconds=window_seconds)

        # 清理过期的请求记录
        self.requests[client_id] = [
            ts for ts in self.requests[client_id]
            if ts > cutoff
        ]

        # 检查是否超限
        if len(self.requests[client_id]) >= limit:
            return False

        # 记录新请求
        self.requests[client_id].append(now)
        return True


# 全局速率限制器实例
_limiter = RateLimiter()


def rate_limit(limit: int = 100, window_seconds: int = 60, key_func=None):
    """
    速率限制装饰器

    Args:
        limit: 时间窗口内允许的最大请求数
        window_seconds: 时间窗口大小（秒）
        key_func: 提取客户端ID的函数，接收request作为参数

    使用示例：
        @router.post("/login")
        @rate_limit(limit=5, window_seconds=60, key_func=lambda req: req.client.host)
        async def login(request: Request, body: LoginRequest):
            ...
    """

    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            # 从参数中提取request对象
            request = kwargs.get('request') or (args[0] if args else None)

            if request is None:
                # 如果无法获取request，直接执行
                return await func(*args, **kwargs)

            # 获取客户端ID
            if key_func:
                client_id = key_func(request)
            else:
                client_id = request.client.host if request.client else "unknown"

            # 检查速率限制
            if not _limiter.is_allowed(client_id, limit, window_seconds):
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"请求过于频繁，请在 {window_seconds} 秒后重试"
                )

            return await func(*args, **kwargs)

        return async_wrapper

    return decorator


def get_limiter() -> RateLimiter:
    """获取全局速率限制器实例"""
    return _limiter
