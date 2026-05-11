import re


COMPLEXITY_PATTERNS = [
    r"(翻译|摘要|总结).{0,10}(并且|然后|同时|还要).{0,10}(翻译|摘要|总结|回复|查)",
    r"(如果|假如|假设).{0,20}(那么|就|则)",
    r"(刚才|之前|上面|刚刚).{0,10}(那个|那条|那里|提到的)",
]


def is_complex_message(message: str) -> bool:
    return any(re.search(pattern, message) for pattern in COMPLEXITY_PATTERNS)
