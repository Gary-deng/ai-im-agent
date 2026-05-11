import asyncio
import queue
import threading
import uuid


class BackgroundRunner:
    def __init__(self) -> None:
        self._queue: queue.Queue = queue.Queue()
        self.tasks: dict[str, str] = {}

    def run(self, coro) -> str:
        task_id = uuid.uuid4().hex[:8]
        self.tasks[task_id] = "running"
        thread = threading.Thread(target=self._execute, args=(task_id, coro), daemon=True)
        thread.start()
        return task_id

    def _execute(self, task_id: str, coro) -> None:
        loop = asyncio.new_event_loop()
        try:
            result = loop.run_until_complete(coro)
            self._queue.put({"task_id": task_id, "result": str(result)})
            self.tasks[task_id] = "done"
        except Exception as exc:
            self._queue.put({"task_id": task_id, "result": f"error: {exc}"})
            self.tasks[task_id] = "failed"
        finally:
            loop.close()

    def drain_notifications(self) -> list[dict]:
        items: list[dict] = []
        while not self._queue.empty():
            try:
                items.append(self._queue.get_nowait())
            except queue.Empty:
                break
        return items


background_runner = BackgroundRunner()
