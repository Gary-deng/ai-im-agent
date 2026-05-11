import json
from pathlib import Path


def main() -> None:
    seed = [
        {"id": "faq-1", "text": "退款政策：支付后7天内可申请全额退款。"},
        {"id": "faq-2", "text": "联系客服：应用内“我的-帮助与客服”提交工单。"},
        {"id": "faq-3", "text": "翻译功能支持中英日互译。"},
    ]
    out = Path("D:/AI/ai-im-agent/data/mock_kb.json")
    out.write_text(json.dumps(seed, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Seeded mock KB to {out}")


if __name__ == "__main__":
    main()
