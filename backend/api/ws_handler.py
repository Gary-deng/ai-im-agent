"""WebSocket 主入口：支持多用户 + JWT 认证 + Agent DM。"""

import time

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from ..auth.jwt_handler import decode_token
from ..evaluation.eval_logger import EvalLogger
from ..harness.agent_loop import run_agent
from ..memory.conversation_store import ConversationStore
from ..memory.session_store import SessionStore
from ..router.classifier import route
from ..router.fast_path import FAST_PATH_HANDLERS
from ..ws.connection_manager import manager

router = APIRouter()
eval_logger = EvalLogger()


@router.websocket("/ws")
async def ws_endpoint(websocket: WebSocket, token: str = Query(default="")):
    """
    WebSocket 端点。
    连接时通过 ?token=<jwt> 传递认证信息。
    未提供 token 时以 "guest" 用户连接（向后兼容 V4 Demo）。
    """
    # 解析用户身份
    user_id = "guest"
    if token:
        try:
            payload = decode_token(token)
            user_id = payload.get("sub", "guest")
        except Exception:
            pass

    await manager.connect(user_id, websocket)

    async def ws_send(payload: dict):
        await websocket.send_json(payload)

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type", "chat_message")

            # ── 断线重连补偿 ──────────────────────────────────────────
            if msg_type == "reconnect":
                last_id = data.get("last_message_id")
                conv_id = data.get("conversation_id")
                if conv_id:
                    missed = await ConversationStore.get_by_conversation(conv_id, limit=50)
                    await ws_send({"type": "message_catchup", "messages": missed})
                continue

            # ── 普通聊天消息 ──────────────────────────────────────────
            if msg_type in ("chat_message", "message"):
                session_id = data.get("session_id", data.get("conversation_id", user_id))
                agent_id = data.get("agent_id")           # Agent DM 时传递
                conversation_id = data.get("conversation_id")
                message = data.get("text", data.get("message", ""))
                force_agent_loop = bool(data.get("force_agent_loop", False))

                if not message.strip():
                    continue

                await SessionStore.ensure(session_id, user_id)
                await ConversationStore.add_message(
                    session_id=session_id,
                    role="user",
                    content=message,
                    conversation_id=conversation_id,
                    sender_id=user_id,
                )

                start = time.perf_counter()
                await ws_send({"type": "routing", "session_id": session_id})

                # Agent DM：直接走完整 Harness（避免分类误判）
                if agent_id:
                    await SessionStore.set_complex(session_id, True)
                    try:
                        turn_id = await run_agent(
                            session_id=session_id,
                            user_id=user_id,
                            message=message,
                            ws_send=ws_send,
                            eval_logger=eval_logger,
                            agent_id=agent_id,
                            conversation_id=conversation_id,
                        )
                    except Exception as e:
                        import traceback
                        err_text = f"Agent 执行出错：{e}\n{traceback.format_exc()}"
                        print(f"[WS] run_agent error: {err_text}")
                        err_msg = f"⚠️ Agent 处理异常，请重试。错误：{str(e)[:200]}"
                        await ws_send({"type": "agent_reply_chunk", "text": err_msg, "session_id": session_id})
                        await ws_send({"type": "agent_reply_done", "session_id": session_id, "text": err_msg})
                        turn_id = ""
                    total_latency = (time.perf_counter() - start) * 1000
                    await ws_send({
                        "type": "turn_done",
                        "turn_id": turn_id,
                        "ms": total_latency,
                        "route": "agent_loop",
                    })
                    continue

                # 群聊消息：检查是否 @Agent，有则触发 Agent Loop
                group_id = data.get("group_id")
                if group_id:
                    import aiosqlite as _aio
                    from ..memory.db import DB_PATH as _DB
                    async with _aio.connect(_DB) as _db:
                        _db.row_factory = _aio.Row
                        _cur = await _db.execute(
                            "SELECT bound_agent_id FROM groups WHERE id=?", (group_id,)
                        )
                        _grp = await _cur.fetchone()
                    bound_agent = _grp["bound_agent_id"] if _grp else None
                    # 检查 @提及
                    at_triggered = "@" in message and bound_agent
                    if at_triggered:
                        turn_id = await run_agent(
                            session_id=session_id,
                            user_id=user_id,
                            message=message,
                            ws_send=ws_send,
                            eval_logger=eval_logger,
                            agent_id=bound_agent,
                            conversation_id=conversation_id,
                        )
                        total_latency = (time.perf_counter() - start) * 1000
                        await ws_send({
                            "type": "turn_done",
                            "turn_id": turn_id,
                            "ms": total_latency,
                            "route": "agent_loop",
                        })
                        continue
                    # 无 @：存消息，广播给群成员即可（不调用 Agent）
                    await ws_send({"type": "turn_done", "turn_id": "", "ms": 0, "route": "group_relay"})
                    # 向其他群成员广播
                    if conversation_id:
                        async with _aio.connect(_DB) as _db2:
                            _c2 = await _db2.execute(
                                "SELECT user_id FROM conversation_participants WHERE conversation_id=?",
                                (conversation_id,),
                            )
                            members = [r[0] for r in await _c2.fetchall()]
                        for mid in members:
                            if mid != user_id:
                                await manager.send_to_user(mid, {
                                    "type": "group_message",
                                    "conversation_id": conversation_id,
                                    "group_id": group_id,
                                    "sender_id": user_id,
                                    "content": message,
                                })
                    continue

                # 普通对话：混合路由
                route_result = await route(message, session_id, user_id, force_agent_loop=force_agent_loop)
                route_latency = (time.perf_counter() - start) * 1000

                await ws_send({
                    "type": "route_selected",
                    "path": route_result["route"],
                    "intent": route_result.get("intent"),
                    "confidence": route_result.get("confidence"),
                    "reason": route_result.get("reason"),
                })

                if route_result["route"] == "fast_path":
                    intent = route_result.get("intent", "reply")
                    handler = FAST_PATH_HANDLERS.get(intent, FAST_PATH_HANDLERS["reply"])
                    handler_result = await handler(message, session_id, user_id, ws_send)
                    total_latency = (time.perf_counter() - start) * 1000
                    turn_id = await eval_logger.log_turn(
                        session_id=session_id,
                        user_message=message,
                        route="fast_path",
                        intent=intent,
                        classifier_confidence=route_result.get("confidence"),
                        tools_called=handler_result.get("tools", []),
                        total_latency_ms=total_latency,
                        route_latency_ms=route_latency,
                        complexity_reason=route_result.get("reason"),
                    )
                else:
                    await SessionStore.set_complex(session_id, True)
                    turn_id = await run_agent(
                        session_id=session_id,
                        user_id=user_id,
                        message=message,
                        ws_send=ws_send,
                        eval_logger=eval_logger,
                    )
                    total_latency = (time.perf_counter() - start) * 1000

                await ws_send({
                    "type": "turn_done",
                    "turn_id": turn_id,
                    "ms": total_latency,
                    "route": route_result["route"],
                })

    except WebSocketDisconnect:
        manager.disconnect(user_id, websocket)
    except Exception as e:
        import traceback
        print(f"[WS] Unexpected error for user {user_id}: {traceback.format_exc()}")
        try:
            await websocket.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
        manager.disconnect(user_id, websocket)
