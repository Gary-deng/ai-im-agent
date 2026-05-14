import os
import aiosqlite

# 使用相对路径，data/ 目录与 backend/ 同级（相对运行目录）
DB_PATH = os.path.join("data", "app.db")

CREATE_SQL = [
    # ── 用户账号 ──────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS users (
        id          TEXT PRIMARY KEY,
        email       TEXT UNIQUE NOT NULL,
        nickname    TEXT NOT NULL,
        avatar_url  TEXT DEFAULT '',
        bio         TEXT DEFAULT '',
        password_hash TEXT NOT NULL,
        created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # ── 会话（私聊 / 群聊 / Agent私聊）────────────────
    """
    CREATE TABLE IF NOT EXISTS conversations (
        id              TEXT PRIMARY KEY,
        type            TEXT NOT NULL DEFAULT 'private',
        peer_user_id    TEXT,
        group_id        TEXT,
        agent_id        TEXT,
        owner_id        TEXT NOT NULL,
        created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS conversation_participants (
        conversation_id TEXT NOT NULL,
        user_id         TEXT NOT NULL,
        last_read_at    DATETIME,
        is_pinned       INTEGER DEFAULT 0,
        is_muted        INTEGER DEFAULT 0,
        PRIMARY KEY (conversation_id, user_id)
    );
    """,
    # ── 消息 ──────────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS messages (
        id              TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL,
        session_id      TEXT,
        sender_id       TEXT,
        sender_type     TEXT NOT NULL DEFAULT 'user',
        role            TEXT,
        content_type    TEXT NOT NULL DEFAULT 'text',
        content         TEXT,
        payload         TEXT DEFAULT '{}',
        is_deleted      INTEGER DEFAULT 0,
        token_count     INTEGER DEFAULT 0,
        created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # ── V4 Sessions（保留兼容）────────────────────────
    """
    CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY,
        user_id TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        summary TEXT,
        message_count INTEGER DEFAULT 0,
        is_escalated INTEGER DEFAULT 0,
        is_complex_session INTEGER DEFAULT 0
    );
    """,
    # ── 用户画像（保留）──────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS user_profiles (
        user_id TEXT PRIMARY KEY,
        language_preference TEXT DEFAULT 'zh',
        communication_style TEXT,
        keywords TEXT,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # ── Agent 配置 ────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS agents (
        id              TEXT PRIMARY KEY,
        owner_id        TEXT NOT NULL,
        name            TEXT NOT NULL,
        avatar_url      TEXT DEFAULT '',
        description     TEXT DEFAULT '',
        welcome_message TEXT DEFAULT '你好！我是你的 AI 助手，有什么可以帮你的？',
        system_prompt   TEXT NOT NULL DEFAULT '',
        model_id        TEXT NOT NULL DEFAULT 'deepseek-v4-flash',
        temperature     REAL DEFAULT 0.20,
        max_tokens      INTEGER DEFAULT 4000,
        tools_config    TEXT NOT NULL DEFAULT '{}',
        kb_ids          TEXT NOT NULL DEFAULT '[]',
        kb_top_k        INTEGER DEFAULT 3,
        kb_must_cite    INTEGER DEFAULT 0,
        web_search_enabled INTEGER DEFAULT 0,
        web_search_quota   INTEGER DEFAULT 20,
        daily_quota        INTEGER DEFAULT 200,
        visibility      TEXT DEFAULT 'private',
        status          TEXT NOT NULL DEFAULT 'active',
        created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # ── 知识库 ────────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS knowledge_bases (
        id          TEXT PRIMARY KEY,
        owner_id    TEXT NOT NULL,
        name        TEXT NOT NULL,
        description TEXT DEFAULT '',
        created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS kb_documents (
        id              TEXT PRIMARY KEY,
        kb_id           TEXT NOT NULL,
        filename        TEXT NOT NULL,
        file_type       TEXT NOT NULL,
        file_url        TEXT NOT NULL,
        file_size_bytes INTEGER,
        status          TEXT NOT NULL DEFAULT 'pending',
        chunk_count     INTEGER,
        error_msg       TEXT,
        created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
        indexed_at      DATETIME
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS kb_chunks (
        id          TEXT PRIMARY KEY,
        doc_id      TEXT NOT NULL,
        kb_id       TEXT NOT NULL,
        chunk_index INTEGER NOT NULL,
        content     TEXT NOT NULL,
        token_count INTEGER DEFAULT 0,
        embedding   TEXT,
        created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # ── Agent 调用日志 ────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS agent_invocation_logs (
        id                    TEXT PRIMARY KEY,
        agent_id              TEXT,
        conversation_id       TEXT,
        user_id               TEXT NOT NULL,
        session_id            TEXT,
        route                 TEXT,
        intent                TEXT,
        classifier_confidence REAL,
        user_message          TEXT NOT NULL,
        agent_reply           TEXT,
        tools_called          TEXT DEFAULT '[]',
        kb_chunks_used        TEXT DEFAULT '[]',
        total_latency_ms      REAL,
        prompt_tokens         INTEGER,
        completion_tokens     INTEGER,
        user_feedback         TEXT,
        created_at            DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # ── 待人工确认行动（销售/运营 Agent 闸门）──────────
    """
    CREATE TABLE IF NOT EXISTS agent_pending_actions (
        id              TEXT PRIMARY KEY,
        agent_id        TEXT NOT NULL,
        invocation_id   TEXT,
        action_type     TEXT NOT NULL,
        payload         TEXT NOT NULL DEFAULT '{}',
        status          TEXT NOT NULL DEFAULT 'pending',
        expires_at      DATETIME NOT NULL,
        reviewed_by     TEXT,
        reviewed_at     DATETIME,
        review_note     TEXT,
        created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # ── 审计日志 ──────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS agent_audit_logs (
        id              TEXT PRIMARY KEY,
        agent_id        TEXT NOT NULL,
        action_id       TEXT,
        content_preview TEXT,
        model_version   TEXT,
        actor           TEXT NOT NULL DEFAULT 'agent',
        executed_at     DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # ── V4 评测日志（保留兼容）────────────────────────
    """
    CREATE TABLE IF NOT EXISTS turn_logs (
        id TEXT PRIMARY KEY,
        session_id TEXT,
        user_message TEXT,
        route TEXT,
        intent TEXT,
        complexity_reason TEXT,
        classifier_confidence REAL,
        route_latency_ms REAL,
        total_latency_ms REAL,
        tools_called TEXT,
        is_success INTEGER DEFAULT 1,
        error TEXT,
        user_feedback TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS escalation_log (
        id TEXT PRIMARY KEY,
        session_id TEXT,
        user_id TEXT,
        reason TEXT,
        ticket_id TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # ── 群组 ──────────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS groups (
        id          TEXT PRIMARY KEY,
        name        TEXT NOT NULL,
        avatar_url  TEXT DEFAULT '',
        description TEXT DEFAULT '',
        owner_id    TEXT NOT NULL,
        bound_agent_id TEXT,
        created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS group_members (
        group_id    TEXT NOT NULL,
        user_id     TEXT NOT NULL,
        role        TEXT NOT NULL DEFAULT 'member',
        joined_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (group_id, user_id)
    );
    """,
    # ── 朋友圈 ────────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS moments (
        id          TEXT PRIMARY KEY,
        author_id   TEXT NOT NULL,
        content     TEXT NOT NULL,
        media_urls  TEXT DEFAULT '[]',
        tags        TEXT DEFAULT '[]',
        visibility  TEXT DEFAULT 'all',
        like_count  INTEGER DEFAULT 0,
        comment_count INTEGER DEFAULT 0,
        source      TEXT DEFAULT 'user',
        created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS moment_likes (
        moment_id   TEXT NOT NULL,
        user_id     TEXT NOT NULL,
        created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (moment_id, user_id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS moment_comments (
        id          TEXT PRIMARY KEY,
        moment_id   TEXT NOT NULL,
        author_id   TEXT NOT NULL,
        content     TEXT NOT NULL,
        created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # ── 广场（信息流帖子 + 线索）─────────────────────
    """
    CREATE TABLE IF NOT EXISTS plaza_posts (
        id          TEXT PRIMARY KEY,
        author_id   TEXT NOT NULL,
        title       TEXT NOT NULL,
        content     TEXT NOT NULL,
        category    TEXT DEFAULT 'general',
        tags        TEXT DEFAULT '[]',
        media_urls  TEXT DEFAULT '[]',
        view_count  INTEGER DEFAULT 0,
        like_count  INTEGER DEFAULT 0,
        comment_count INTEGER DEFAULT 0,
        source      TEXT DEFAULT 'user',
        created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS plaza_leads (
        id          TEXT PRIMARY KEY,
        post_id     TEXT NOT NULL,
        agent_id    TEXT NOT NULL,
        user_id     TEXT NOT NULL,
        lead_score  INTEGER DEFAULT 0,
        tags        TEXT DEFAULT '[]',
        status      TEXT DEFAULT 'new',
        notes       TEXT DEFAULT '',
        source      TEXT DEFAULT 'plaza',
        created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # ── 广场评论区 ──────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS plaza_comments (
        id          TEXT PRIMARY KEY,
        post_id     TEXT NOT NULL,
        author_id   TEXT NOT NULL,
        content     TEXT NOT NULL,
        created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # ── 语音消息 ──────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS voice_messages (
        id              TEXT PRIMARY KEY,
        message_id      TEXT NOT NULL,
        file_url        TEXT NOT NULL,
        duration_secs   REAL DEFAULT 0,
        transcript      TEXT DEFAULT '',
        transcript_status TEXT DEFAULT 'pending',
        created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # ── 智能总结 ──────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS summary_sessions (
        id              TEXT PRIMARY KEY,
        creator_id      TEXT NOT NULL,
        title           TEXT NOT NULL,
        source_type     TEXT NOT NULL DEFAULT 'free',
        source_ids      TEXT NOT NULL DEFAULT '[]',
        source_names    TEXT NOT NULL DEFAULT '[]',
        status          TEXT NOT NULL DEFAULT 'pending',
        summary_content TEXT DEFAULT '',
        created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS summary_participants (
        session_id  TEXT NOT NULL,
        user_id     TEXT NOT NULL,
        role        TEXT NOT NULL DEFAULT 'participant',
        joined_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (session_id, user_id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS summary_messages (
        id          TEXT PRIMARY KEY,
        session_id  TEXT NOT NULL,
        user_id     TEXT NOT NULL,
        role        TEXT NOT NULL DEFAULT 'user',
        content     TEXT NOT NULL,
        created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
    );
    """,
]


async def init_db() -> None:
    os.makedirs(os.path.dirname(DB_PATH) or "data", exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        # 配置SQLite性能参数
        await db.execute("PRAGMA encoding='UTF-8'")  # 确保UTF-8编码
        await db.execute("PRAGMA journal_mode=WAL")   # Write-Ahead Logging，提高并发性能
        await db.execute("PRAGMA synchronous=NORMAL")  # 加快写入速度
        await db.execute("PRAGMA cache_size=-64000")   # 64MB缓存

        for stmt in CREATE_SQL:
            await db.execute(stmt)
        await db.commit()
        # ── 迁移：为旧版数据库补充缺失列 ──────────────────────────────
        migrations = [
            ("messages", "conversation_id", "ALTER TABLE messages ADD COLUMN conversation_id TEXT"),
            ("messages", "sender_id", "ALTER TABLE messages ADD COLUMN sender_id TEXT"),
            ("messages", "sender_type", "ALTER TABLE messages ADD COLUMN sender_type TEXT DEFAULT 'user'"),
            ("messages", "content_type", "ALTER TABLE messages ADD COLUMN content_type TEXT DEFAULT 'text'"),
            ("messages", "payload", "ALTER TABLE messages ADD COLUMN payload TEXT DEFAULT '{}'"),
            ("messages", "is_deleted", "ALTER TABLE messages ADD COLUMN is_deleted INTEGER DEFAULT 0"),
            ("messages", "token_count", "ALTER TABLE messages ADD COLUMN token_count INTEGER DEFAULT 0"),
            ("turn_logs", "agent_id", "ALTER TABLE turn_logs ADD COLUMN agent_id TEXT"),
            ("turn_logs", "conversation_id", "ALTER TABLE turn_logs ADD COLUMN conversation_id TEXT"),
            ("agent_invocation_logs", "user_message", "ALTER TABLE agent_invocation_logs ADD COLUMN user_message TEXT"),
            ("agent_invocation_logs", "agent_reply", "ALTER TABLE agent_invocation_logs ADD COLUMN agent_reply TEXT"),
            ("agents", "daily_quota", "ALTER TABLE agents ADD COLUMN daily_quota INTEGER DEFAULT 200"),
            ("plaza_leads", "source", "ALTER TABLE plaza_leads ADD COLUMN source TEXT DEFAULT 'plaza'"),
        ]
        for table, col, sql in migrations:
            try:
                cur = await db.execute(f"PRAGMA table_info({table})")
                cols = [row[1] for row in await cur.fetchall()]
                if col not in cols:
                    await db.execute(sql)
            except Exception:
                pass
        # 将旧 daily_call_budget 的值迁移至 daily_quota（若两列同时存在）
        try:
            cur = await db.execute("PRAGMA table_info(agents)")
            agent_cols = [row[1] for row in await cur.fetchall()]
            if "daily_call_budget" in agent_cols and "daily_quota" in agent_cols:
                await db.execute(
                    "UPDATE agents SET daily_quota = daily_call_budget WHERE daily_quota = 0 AND daily_call_budget > 0"
                )
        except Exception:
            pass
        await db.commit()
