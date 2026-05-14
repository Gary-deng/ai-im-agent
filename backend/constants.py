"""全局常量定义，避免魔法字符串散布在代码中"""


class MessageTypes:
    """WebSocket消息类型"""
    CHAT_MESSAGE = "chat_message"
    MESSAGE = "message"
    RECONNECT = "reconnect"
    ROUTING = "routing"
    TOOL_CALL_START = "tool_call_start"
    TOOL_CALL_DONE = "tool_call_done"
    AGENT_REPLY_CHUNK = "agent_reply_chunk"
    AGENT_REPLY_DONE = "agent_reply_done"
    MESSAGE_CATCHUP = "message_catchup"


class SessionKeys:
    """会话和消息中的关键字段"""
    SESSION_ID = "session_id"
    USER_ID = "user_id"
    AGENT_ID = "agent_id"
    CONVERSATION_ID = "conversation_id"
    TEXT = "text"
    MESSAGE = "message"
    TYPE = "type"
    FORCE_AGENT_LOOP = "force_agent_loop"
    LAST_MESSAGE_ID = "last_message_id"


class Routes:
    """路由决策相关的常量"""
    FAST_PATH = "fast_path"
    AGENT_LOOP = "agent_loop"
    LLM_CLASSIFY = "llm_classify"


class Intents:
    """意图分类"""
    TRANSLATE = "translate"
    SUMMARIZE = "summarize"
    ESCALATE = "escalate"
    REPLY = "reply"


class ConversationTypes:
    """会话类型"""
    PRIVATE = "private"
    GROUP = "group"
    AGENT = "agent"


class SenderTypes:
    """发送者类型"""
    USER = "user"
    AGENT = "agent"
    SYSTEM = "system"


class AgentStatus:
    """Agent状态"""
    ACTIVE = "active"
    INACTIVE = "inactive"
    ARCHIVED = "archived"


class ContentTypes:
    """内容类型"""
    TEXT = "text"
    IMAGE = "image"
    VOICE = "voice"
    VIDEO = "video"
    FILE = "file"


class PendingActionStatus:
    """待审批操作状态"""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class ErrorMessages:
    """统一的错误消息"""
    INVALID_CREDENTIALS = "邮箱或密码错误"
    EMAIL_ALREADY_REGISTERED = "该邮箱已被注册"
    PASSWORD_TOO_SHORT = "密码至少需要8个字符"
    PASSWORD_MISSING_UPPERCASE = "密码必须包含至少一个大写字母"
    PASSWORD_MISSING_LOWERCASE = "密码必须包含至少一个小写字母"
    PASSWORD_MISSING_DIGIT = "密码必须包含至少一个数字"
    AGENT_NOT_FOUND = "Agent不存在"
    UNAUTHORIZED = "未授权"
    RATE_LIMIT_EXCEEDED = "请求过于频繁，请稍后重试"
    INTERNAL_ERROR = "服务器内部错误"


class DefaultValues:
    """默认值"""
    DEFAULT_AGENT_NAME = "未命名 Agent"
    DEFAULT_WELCOME_MESSAGE = "你好！我是你的 AI 助手，有什么可以帮你的？"
    DEFAULT_SYSTEM_PROMPT = "你是一个智能 IM 助手，可以帮助用户解答问题、完成任务。请用简洁专业的语言回复。"
    DEFAULT_MODEL = "deepseek-v4-flash"
    DEFAULT_TEMPERATURE = 0.2
    DEFAULT_MAX_TOKENS = 4000
    DEFAULT_KB_TOP_K = 3
    DEFAULT_WEB_SEARCH_QUOTA = 20
    DEFAULT_DAILY_QUOTA = 200
    DEFAULT_VISIBILITY = "private"
    DEFAULT_AGENT_STATUS = "active"


class RateLimits:
    """速率限制配置"""
    LOGIN_ATTEMPTS_PER_MINUTE = 5
    REGISTER_ATTEMPTS_PER_HOUR = 10
    WEBSOCKET_MESSAGES_PER_MINUTE = 100
    API_REQUESTS_PER_MINUTE = 1000


class RegexPatterns:
    """正则表达式模式"""
    TRANSLATION_KEYWORDS = r"翻译|translate"
    SUMMARIZE_KEYWORDS = r"总结|摘要|概括|summarize|sum up"
    ESCALATE_KEYWORDS = r"投诉|退款|人工|转客服|问题(没有|无法)解决"
    CHINESE_ONLY = r"^[一-鿿\s，。！？、]+$"
    SHORT_MESSAGE = 30  # 短消息的最大长度


class DatabaseDefaults:
    """数据库相关的默认值"""
    CHUNK_SIZE = 512
    CHUNK_OVERLAP = 64
    EMBEDDING_CACHE_SIZE = 1000
    MAX_RETRIES = 3


class HTTPStatusCodes:
    """HTTP状态码相关的常量"""
    OK = 200
    CREATED = 201
    BAD_REQUEST = 400
    UNAUTHORIZED = 401
    FORBIDDEN = 403
    NOT_FOUND = 404
    CONFLICT = 409
    TOO_MANY_REQUESTS = 429
    INTERNAL_SERVER_ERROR = 500
    SERVICE_UNAVAILABLE = 503
