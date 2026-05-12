"""结构化日志记录器，适合生产环境"""

import logging
import json
import time
from datetime import datetime
from typing import Any, Optional, Dict
from pythonjsonlogger import jsonlogger


class StructuredLogger:
    """结构化日志记录器，输出JSON格式便于日志聚合"""

    def __init__(self, name: str):
        self.logger = logging.getLogger(name)
        self._setup_json_handler()

    def _setup_json_handler(self):
        """设置JSON格式的处理器"""
        handler = logging.StreamHandler()
        formatter = jsonlogger.JsonFormatter(
            '%(timestamp)s %(level)s %(name)s %(message)s'
        )
        handler.setFormatter(formatter)
        self.logger.addHandler(handler)
        self.logger.setLevel(logging.INFO)

    def info(self, message: str, **kwargs):
        """记录信息日志"""
        self.logger.info(message, extra=self._enrich_context(**kwargs))

    def warning(self, message: str, **kwargs):
        """记录警告日志"""
        self.logger.warning(message, extra=self._enrich_context(**kwargs))

    def error(self, message: str, exception: Optional[Exception] = None, **kwargs):
        """记录错误日志"""
        extra = self._enrich_context(**kwargs)
        if exception:
            extra['exception'] = str(exception)
            extra['exception_type'] = type(exception).__name__
        self.logger.error(message, extra=extra, exc_info=exception)

    def debug(self, message: str, **kwargs):
        """记录调试日志"""
        self.logger.debug(message, extra=self._enrich_context(**kwargs))

    def _enrich_context(self, **kwargs) -> Dict[str, Any]:
        """补充上下文信息"""
        context = {
            'timestamp': datetime.utcnow().isoformat(),
            **kwargs
        }
        return context


class PerformanceLogger:
    """性能监控日志记录器"""

    def __init__(self, logger: StructuredLogger):
        self.logger = logger

    def log_operation(self, operation: str, duration_ms: float, success: bool = True, **kwargs):
        """记录操作性能"""
        self.logger.info(
            f"Operation: {operation}",
            operation=operation,
            duration_ms=round(duration_ms, 2),
            success=success,
            **kwargs
        )

    def log_api_request(self, method: str, path: str, status: int, duration_ms: float, **kwargs):
        """记录API请求"""
        self.logger.info(
            f"API: {method} {path}",
            method=method,
            path=path,
            status=status,
            duration_ms=round(duration_ms, 2),
            **kwargs
        )

    def log_db_query(self, query: str, duration_ms: float, rows_affected: int = 0, **kwargs):
        """记录数据库查询"""
        self.logger.debug(
            f"Database: {query[:100]}...",
            query=query,
            duration_ms=round(duration_ms, 2),
            rows_affected=rows_affected,
            **kwargs
        )

    def log_tool_execution(self, tool_name: str, duration_ms: float, success: bool, **kwargs):
        """记录工具执行"""
        self.logger.info(
            f"Tool: {tool_name}",
            tool=tool_name,
            duration_ms=round(duration_ms, 2),
            success=success,
            **kwargs
        )

    def log_agent_invocation(self, agent_id: str, duration_ms: float, tokens_used: int = 0, **kwargs):
        """记录Agent调用"""
        self.logger.info(
            f"Agent: {agent_id}",
            agent_id=agent_id,
            duration_ms=round(duration_ms, 2),
            tokens_used=tokens_used,
            **kwargs
        )


class RateLimitLogger:
    """速率限制日志"""

    def __init__(self, logger: StructuredLogger):
        self.logger = logger

    def log_rate_limit_exceeded(self, client_id: str, endpoint: str, limit: int, window: int):
        """记录速率限制超出"""
        self.logger.warning(
            f"Rate limit exceeded",
            client_id=client_id,
            endpoint=endpoint,
            limit=limit,
            window_seconds=window,
            event_type="rate_limit_exceeded"
        )


def get_logger(name: str) -> StructuredLogger:
    """获取结构化日志记录器"""
    return StructuredLogger(name)


def get_performance_logger(logger: StructuredLogger) -> PerformanceLogger:
    """获取性能日志记录器"""
    return PerformanceLogger(logger)


def get_rate_limit_logger(logger: StructuredLogger) -> RateLimitLogger:
    """获取速率限制日志记录器"""
    return RateLimitLogger(logger)
