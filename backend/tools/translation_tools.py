"""翻译工具：有 LLM 时调用模型翻译，无 key 时提供明确 mock 提示。"""

from ..llm_client import get_client, has_real_llm


async def detect_language(text: str) -> str:
    if any("\u4e00" <= ch <= "\u9fff" for ch in text):
        return "zh"
    return "en"


async def translate_text(text: str, target_lang: str) -> str:
    source_lang = await detect_language(text)
    if source_lang == target_lang:
        return text

    lang_names = {
        "zh": "中文",
        "en": "English",
        "ja": "日本語",
        "ko": "한국어",
        "fr": "Français",
        "de": "Deutsch",
        "es": "Español",
    }
    target_name = lang_names.get(target_lang, target_lang)

    if has_real_llm():
        from ..config import settings
        client = get_client()
        resp = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": f"你是专业翻译。将用户输入翻译为{target_name}，只返回翻译结果，不要解释。",
                },
                {"role": "user", "content": text},
            ],
            max_tokens=500,
            temperature=0.1,
        )
        return resp.choices[0].message.content or text
    else:
        # 未配置 API Key 时的 Mock 响应
        if target_lang == "en":
            return f"[Mock Translation → English] {text}"
        elif target_lang == "zh":
            return f"[Mock 翻译 → 中文] {text}"
        else:
            return f"[Mock Translation → {target_name}] {text}"
