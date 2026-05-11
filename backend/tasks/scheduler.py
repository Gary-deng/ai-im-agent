"""后台定时任务调度器（asyncio 驱动，无需 Celery）。"""

import asyncio
from datetime import datetime

from ..memory.pending_store import PendingStore


async def _cleanup_pending(interval: int = 300):
    """每5分钟将过期的 pending_actions 标记为 expired。"""
    while True:
        try:
            n = await PendingStore.expire_overdue()
            if n:
                print(f"[Scheduler] {datetime.now().strftime('%H:%M:%S')} 清理过期待确认任务 {n} 条")
        except Exception as e:
            print(f"[Scheduler] 清理任务异常: {e}")
        await asyncio.sleep(interval)


def start_background_tasks():
    """在 FastAPI startup 事件中调用，启动所有后台定时任务。"""
    asyncio.create_task(_cleanup_pending(300))
