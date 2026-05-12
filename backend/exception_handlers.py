"""统一的异常处理器，提供详细的错误信息"""

import logging
from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

logger = logging.getLogger(__name__)


def register_exception_handlers(app: FastAPI):
    """注册所有异常处理器"""

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request, exc):
        """处理Pydantic验证错误，返回详细信息"""
        logger.warning(f"验证错误: {exc.errors()}")

        errors = []
        for error in exc.errors():
            field = ".".join(str(loc) for loc in error["loc"][1:])  # 跳过'body'
            errors.append({
                "field": field or error["loc"][-1],
                "message": error["msg"],
                "type": error["type"]
            })

        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "detail": "请求数据验证失败",
                "errors": errors
            }
        )

    @app.exception_handler(Exception)
    async def general_exception_handler(request, exc):
        """处理未预期的异常"""
        logger.error(f"未处理的异常: {exc}", exc_info=True)

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "服务器内部错误，请稍后重试",
                "error_id": id(exc)  # 用于后续追踪
            }
        )
