"""Capture README screenshots from a running local dev stack.

Prerequisites:
  - Backend: http://localhost:8000
  - Frontend: http://localhost:5173
  - pip install playwright && python -m playwright install chromium
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"
BASE = "http://localhost:5173"
API = "http://localhost:8000"

EMAIL = "readme_demo@example.com"
PASSWORD = "Demo1234!"
NICKNAME = "README演示"


def api_register_or_login() -> tuple[dict, str]:
    with httpx.Client(base_url=API, timeout=30.0) as c:
        r = c.post("/auth/register", json={"email": EMAIL, "password": PASSWORD, "nickname": NICKNAME})
        if r.status_code == 200:
            data = r.json()
            return data["user"], data["access_token"]
        r = c.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})
        r.raise_for_status()
        data = r.json()
        return data["user"], data["access_token"]


def seed_demo(token: str) -> None:
    with httpx.Client(base_url=API, timeout=120.0) as c:
        c.post("/demo/seed", headers={"Authorization": f"Bearer {token}"})


def ensure_demo_agents(token: str) -> None:
    """Create summary / sales / operations agents if the account has none."""
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client(base_url=API, timeout=60.0) as c:
        existing = c.get("/agents", headers=headers).json()
        if existing:
            return
        templates = c.get("/agents/meta/templates").json()
        want = {"summary", "sales", "operations"}
        for tpl in templates:
            if tpl.get("key") not in want:
                continue
            payload = {
                "name": tpl["name"],
                "description": tpl.get("description", ""),
                "welcome_message": tpl.get("welcome_message", ""),
                "system_prompt": tpl.get("system_prompt", ""),
                "model_id": tpl.get("default_model_id", "deepseek-v4-flash"),
                "temperature": tpl.get("default_temperature", 0.2),
                "tools_config": tpl.get("default_tools_config", {}),
                "kb_ids": [],
            }
            c.post("/agents", headers=headers, json=payload)


def inject_auth(page, user: dict, token: str) -> None:
    store = {"state": {"user": user, "token": token}, "version": 0}
    page.goto(f"{BASE}/login")
    page.evaluate(
        """([store, token]) => {
            localStorage.setItem('auth-store', JSON.stringify(store));
            localStorage.setItem('access_token', token);
        }""",
        [store, token],
    )


def shot(page, name: str, url: str, *, wait_ms: int = 1200, full_page: bool = False) -> None:
    page.goto(url)
    page.wait_for_load_state("networkidle")
    time.sleep(wait_ms / 1000)
    path = OUT / name
    page.screenshot(path=str(path), full_page=full_page)
    print(f"  OK {name}")


def click_agent_by_keyword(page, keyword: str) -> bool:
  """Click first agent card whose text contains keyword."""
  cards = page.locator(".agent-card, .agent-list .card, [class*='agent-card']")
  n = cards.count()
  for i in range(n):
    text = cards.nth(i).inner_text()
    if keyword in text:
      cards.nth(i).click()
      return True
  # fallback: any configure/detail button
  btn = page.get_by_role("button", name="配置").first
  if btn.count():
    btn.click()
    return True
  return False


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)

    try:
        httpx.get(f"{API}/health", timeout=5).raise_for_status()
        httpx.get(BASE, timeout=5).raise_for_status()
    except Exception as e:
        print(f"ERROR: 请先启动前后端 ({BASE}, {API}): {e}", file=sys.stderr)
        return 1

    user, token = api_register_or_login()
    print("Seeding demo data…")
    try:
        seed_demo(token)
    except Exception as e:
        print(f"  (seed skipped: {e})")
    ensure_demo_agents(token)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN")
        page = ctx.new_page()
        inject_auth(page, user, token)

        print("Capturing screenshots…")
        shot(page, "01-login.png", f"{BASE}/login", wait_ms=800)

        shot(page, "02-chat.png", f"{BASE}/chat", wait_ms=1500)
        shot(page, "03-contacts.png", f"{BASE}/contacts", wait_ms=1200)
        shot(page, "04-moments.png", f"{BASE}/moments", wait_ms=1200)
        shot(page, "05-plaza.png", f"{BASE}/plaza", wait_ms=1200)
        shot(page, "06-smart-summary.png", f"{BASE}/summary", wait_ms=1200)

        # Agent list
        shot(page, "07-agent-list.png", f"{BASE}/agent", wait_ms=1500)

        # Open create wizard
        page.goto(f"{BASE}/agent")
        page.wait_for_load_state("networkidle")
        time.sleep(1)
        create_btn = page.get_by_role("button", name="新建 Agent")
        if create_btn.count():
            create_btn.first.click()
            time.sleep(1.0)
            # 展示模板选择 + 系统提示词预览
            tpl_btn = page.get_by_role("button", name="开始配置").first
            if tpl_btn.count():
                tpl_btn.click()
                time.sleep(1.2)
            page.screenshot(path=str(OUT / "08-agent-create.png"))
            print("  OK 08-agent-create.png")
            close = page.locator(".wizard-close, .modal-close, button:has-text('取消')")
            if close.count():
                close.first.click()
                time.sleep(0.5)

        # Agent detail panels — click card to open config
        for key, slug in [
            ("总结", "09-agent-summary-config.png"),
            ("销售", "10-agent-sales-config.png"),
            ("运营", "11-agent-operations-config.png"),
        ]:
            page.goto(f"{BASE}/agent")
            page.wait_for_load_state("networkidle")
            time.sleep(1)
            card = page.locator(".agent-card").filter(has_text=key)
            if not card.count():
                continue
            card.first.click()
            time.sleep(1.2)
            page.screenshot(path=str(OUT / slug))
            print(f"  OK {slug}")

            if key == "销售":
                pg = page.get_by_role("button", name="试用对话")
                if pg.count():
                    pg.click()
                    time.sleep(1)
                    page.screenshot(path=str(OUT / "12-agent-sales-playground.png"))
                    print("  OK 12-agent-sales-playground.png")
                kb = page.get_by_role("button", name="知识库")
                if kb.count():
                    kb.click()
                    time.sleep(1)
                    page.screenshot(path=str(OUT / "13-agent-kb.png"))
                    print("  OK 13-agent-kb.png")

        browser.close()

    print(f"\nDone: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
