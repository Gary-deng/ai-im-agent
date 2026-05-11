def estimate_tokens(messages: list[dict]) -> int:
    return sum(len(str(m.get("content", ""))) for m in messages) // 4


def micro_compact(messages: list[dict], keep_recent: int = 3) -> None:
    tool_results = [m for m in messages if m.get("type") == "tool_result"]
    if len(tool_results) <= keep_recent:
        return
    for item in tool_results[:-keep_recent]:
        item["content"] = "[Previous tool result]"
