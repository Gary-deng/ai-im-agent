import json
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..auth.dependencies import get_current_user_id
from ..memory.agent_store import AgentStore
from ..memory.pending_store import PendingStore
from ..ws.connection_manager import manager

router = APIRouter(prefix="/agents", tags=["pending-actions"])


class ReviewRequest(BaseModel):
    decision: str   # approved | rejected
    note: str = ""


async def _execute_approved_action(action_type: str, payload: dict, user_id: str) -> str:
    """审批通过后实际执行动作，返回执行结果描述。"""
    try:
        if action_type == "post_to_moments":
            from ..tools.social_tools import post_to_moments
            result = await post_to_moments(
                content=payload.get("content", ""),
                user_id=user_id,  # 始终使用认证用户 ID，忽略 payload 中可能被 LLM 伪造的 user_id
            )
            return f"✅ 朋友圈已发布：{result.get('content', '')[:50]}…" if result.get("success") else "❌ 发布失败"

        if action_type == "post_to_plaza":
            from ..tools.social_tools import post_to_plaza
            result = await post_to_plaza(
                title=payload.get("title", ""),
                content=payload.get("content", ""),
                category=payload.get("category", "其他"),
                user_id=user_id,  # 始终使用认证用户 ID
            )
            return f"✅ 广场帖子已发布：{result.get('title', '')}" if result.get("success") else "❌ 发布失败"

        if action_type == "send_summary_to_group":
            from ..tools.social_tools import send_summary_to_group
            result = await send_summary_to_group(
                group_id=payload.get("group_id", ""),
                summary=payload.get("summary", ""),
                user_id=user_id,  # 始终使用认证用户 ID
            )
            return "✅ 总结已发送到群聊" if result.get("success") else f"❌ 发送失败：{result.get('error', '')}"

        if action_type == "escalate_to_human":
            return "✅ 人工工单已记录"

        if action_type == "engage_lead":
            from ..tools.lead_tools import engage_lead as _engage_lead
            result = await _engage_lead(
                lead_id=payload.get("lead_id", ""),
                agent_id=payload.get("agent_id", ""),
                comment_text=payload.get("comment_text", ""),
                user_id=user_id,
            )
            return f"✅ 已在帖子下评论互动" if result.get("success") else f"❌ 评论失败：{result.get('error', '')}"

        if action_type == "send_lead_dm":
            from ..tools.lead_tools import send_lead_dm as _send_lead_dm
            result = await _send_lead_dm(
                lead_id=payload.get("lead_id", ""),
                agent_id=payload.get("agent_id", ""),
                message=payload.get("message", ""),
                user_id=user_id,
            )
            return f"✅ 已向线索发送私聊消息" if result.get("success") else f"❌ 私聊失败：{result.get('error', '')}"

        return f"✅ 动作「{action_type}」已执行"
    except Exception as e:
        return f"❌ 执行失败：{str(e)}"


@router.get("/{agent_id}/pending-actions")
async def list_pending(agent_id: str, user_id: str = Depends(get_current_user_id)):
    agent = await AgentStore.get(agent_id)
    if not agent or agent["owner_id"] != user_id:
        raise HTTPException(status_code=403, detail="无权限")
    return await PendingStore.list_pending(agent_id)


@router.post("/{agent_id}/pending-actions/{action_id}/review")
async def review_action(
    agent_id: str,
    action_id: str,
    body: ReviewRequest,
    user_id: str = Depends(get_current_user_id),
):
    agent = await AgentStore.get(agent_id)
    if not agent or agent["owner_id"] != user_id:
        raise HTTPException(status_code=403, detail="无权限")

    if body.decision not in ("approved", "rejected"):
        raise HTTPException(status_code=400, detail="decision 必须为 approved 或 rejected")

    result = await PendingStore.review(action_id, body.decision, user_id, body.note)
    if not result:
        raise HTTPException(status_code=404, detail="待确认任务不存在")

    action_type = result.get("action_type", "")
    payload = result.get("payload", {})
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except Exception:
            payload = {}

    # WebSocket 通知：审批决定
    await manager.send_to_user(user_id, {
        "type": "pending_action_reviewed",
        "action_id": action_id,
        "decision": body.decision,
        "agent_name": agent.get("name", ""),
    })

    execute_msg = ""
    if body.decision == "approved":
        execute_msg = await _execute_approved_action(action_type, payload, user_id)
        # WebSocket 通知：执行结果
        await manager.send_to_user(user_id, {
            "type": "pending_action_executed",
            "action_id": action_id,
            "action_type": action_type,
            "message": execute_msg,
        })
    else:
        execute_msg = f"❌ 操作「{action_type}」已拒绝"

    return {**result, "execute_result": execute_msg}
