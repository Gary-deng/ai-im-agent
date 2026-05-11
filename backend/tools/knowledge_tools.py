async def search_knowledge_base(query: str, top_k: int = 2) -> list[dict]:
    q = query.lower()
    docs = [
        {
            "text": "退款政策：在支付后7天内可申请全额退款，超过7天需人工审核。",
            "keywords": ["退款", "policy", "refund"],
        },
        {
            "text": "联系客服方式：在应用内点击“我的-帮助与客服”提交工单。",
            "keywords": ["客服", "contact", "help"],
        },
    ]
    hits = [d for d in docs if any(k in q for k in d["keywords"])]
    return hits[:top_k]
