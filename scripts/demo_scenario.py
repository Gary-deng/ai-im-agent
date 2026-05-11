import asyncio
import json

import websockets


async def run() -> None:
    session_id = "demo-session-v4"
    user_id = "demo-user"
    scenarios = [
        "帮我翻译 hello world",
        "总结一下我们刚才聊了什么",
        "退款政策是什么",
        "我要投诉，问题一直没解决",
        "除了翻译，再帮我总结一下重点",
    ]

    async with websockets.connect("ws://127.0.0.1:8000/ws/chat") as ws:
        for text in scenarios:
            print(f"\n>>> USER: {text}")
            await ws.send(
                json.dumps(
                    {
                        "type": "user_message",
                        "session_id": session_id,
                        "user_id": user_id,
                        "text": text,
                    }
                )
            )
            while True:
                raw = await ws.recv()
                event = json.loads(raw)
                if event["type"] in {"route_selected", "turn_done"}:
                    print("EVENT:", event)
                if event["type"] == "turn_done":
                    break


if __name__ == "__main__":
    asyncio.run(run())
