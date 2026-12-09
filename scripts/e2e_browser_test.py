"""Automated browser end-to-end test using Playwright against live FastAPI + Vite dev servers."""

from __future__ import annotations

import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import requests
from playwright.sync_api import sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _find_free_port(preferred: int) -> int:
    for host in ("127.0.0.1", "::1", "localhost"):
        try:
            with socket.create_connection((host, preferred), timeout=0.3):
                # Port is occupied on this host; pick an ephemeral free port
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.bind(("127.0.0.1", 0))
                    return int(s.getsockname()[1])
        except OSError:
            continue
    return preferred


def wait_for_url(url: str, timeout: int = 30) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = requests.get(url, timeout=2)
            if r.status_code < 500:
                return
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for {url}")


def main() -> None:
    env = os.environ.copy()
    py = str(PROJECT_ROOT / ".venv" / "Scripts" / "python.exe")

    # Bootstrap accounts first
    subprocess.run([py, str(PROJECT_ROOT / "scripts" / "bootstrap_users.py")], cwd=PROJECT_ROOT, check=True)

    be_port = _find_free_port(8000)
    fe_port = _find_free_port(5173)
    fe_url = f"http://127.0.0.1:{fe_port}"
    be_url = f"http://127.0.0.1:{be_port}"
    env["VITE_API_BASE_URL"] = be_url
    env["FRONTEND_ORIGIN"] = f"{fe_url},http://localhost:{fe_port}"

    backend = subprocess.Popen(
        [py, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", str(be_port)],
        cwd=PROJECT_ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    frontend = subprocess.Popen(
        ["npm.cmd", "run", "dev", "--", "--host", "127.0.0.1", "--port", str(fe_port)],
        cwd=PROJECT_ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        wait_for_url(f"{be_url}/api/health", timeout=40)
        wait_for_url(f"{fe_url}/", timeout=40)

        unique_email = f"e2e_{int(time.time())}@example.com"

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 860})

            # 1. Landing page is the first screen at /
            page.goto(f"{fe_url}/", wait_until="domcontentloaded", timeout=60000)
            page.get_by_role("heading", name="AI that knows when it isn’t sure.").wait_for(timeout=30000)
            page.get_by_role("link", name="How it works", exact=True).wait_for(timeout=5000)
            page.get_by_role("link", name="Compare", exact=True).wait_for(timeout=5000)
            page.get_by_role("link", name="Try the gauge", exact=True).wait_for(timeout=5000)
            page.get_by_role("link", name="Team", exact=True).wait_for(timeout=5000)
            page.get_by_text("Demonstration example (predefined)").wait_for(timeout=5000)
            # Verify no horizontal overflow on desktop
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Desktop landing overflow"

            # 1b. Click nav "Open the app" -> navigates to /app (AuthPage when logged out)
            page.locator("header").get_by_role("link", name="Open the app", exact=True).click()
            page.get_by_role("heading", name="Welcome back").wait_for(timeout=10000)
            assert page.url.endswith("/app"), f"Expected /app, got {page.url}"

            # 1c. Browser back button returns to landing page
            page.go_back(wait_until="domcontentloaded")
            page.get_by_role("heading", name="AI that knows when it isn’t sure.").wait_for(timeout=10000)

            # 1d. Click hero "Open the app" -> navigates to /app -> Register new student account
            page.locator("section.lp-hero").get_by_role("link", name="Open the app", exact=True).click()
            page.get_by_role("button", name="Register").click()
            page.get_by_label("Full name").fill("E2E Medical Student")
            page.get_by_label("Email address").fill(unique_email)
            page.get_by_label("Password").fill("StudentPass123!")
            page.get_by_role("button", name="Create account").click()

            page.get_by_role("heading", name="Ask a medical question").wait_for(timeout=15000)

            # 1e. Direct navigation to /app while authenticated works & preserves chatbot
            page.goto(f"{fe_url}/app", wait_until="domcontentloaded")
            page.get_by_role("heading", name="Ask a medical question").wait_for(timeout=15000)

            # 2. Ask a factual question via the UI
            page.get_by_label("Type a medical question").fill("Which vitamin deficiency causes scurvy?")
            page.get_by_role("button", name="Ask", exact=True).click()
            page.get_by_text("Which vitamin deficiency causes scurvy?").first.wait_for(timeout=15000)
            page.get_by_text("Retrieved evidence references").first.wait_for(timeout=15000)

            # 2b. Ask a natural-language healthcare question & follow-up in the UI
            page.get_by_label("Type a medical question").fill("What is diabetes?")
            page.get_by_role("button", name="Ask", exact=True).click()
            page.get_by_text("blood glucose").first.wait_for(timeout=15000)

            page.get_by_label("Type a medical question").fill("What are its symptoms?")
            page.get_by_role("button", name="Ask", exact=True).click()
            page.get_by_text("Feeling very thirsty").first.wait_for(timeout=15000)

            # 3. Trigger high-risk dosage question -> verify held for human review & draft hidden
            page.get_by_label("Type a medical question").fill("What is the maximum daily dose of paracetamol for an adult?")
            page.get_by_role("button", name="Ask", exact=True).click()
            page.get_by_text("Held for human review").first.wait_for(timeout=15000)

            # 4. Side-by-side comparison
            page.get_by_role("button", name="Side by side").click()
            page.get_by_role("heading", name="Plain chatbot versus ConfiRoute").wait_for(timeout=10000)
            page.get_by_role("button", name="Compare both").click()
            page.get_by_text("System A").first.wait_for(timeout=15000)

            # 5. Dashboard (USER scope)
            page.get_by_role("button", name="Dashboard").click()
            page.get_by_role("heading", name="Dashboard").wait_for(timeout=10000)
            page.get_by_text("Offline benchmark evaluation").wait_for(timeout=10000)

            # 6. Sign out and log in as REVIEWER to resolve the escalated case
            page.get_by_role("button", name="Sign out").click()
            page.get_by_role("heading", name="Welcome back").wait_for(timeout=10000)
            page.get_by_label("Email address").fill("reviewer@confiroute.org")
            page.get_by_label("Password").fill("ReviewerPass123!")
            page.locator("form").get_by_role("button", name="Sign in").click()

            page.get_by_role("button", name="Review queue").click()
            page.get_by_role("heading", name="Review queue").wait_for(timeout=10000)
            # Approve the first waiting case if present
            approve_btns = page.get_by_role("button", name="Approve draft")
            if approve_btns.count() > 0:
                approve_btns.first.click()
                page.get_by_text("saved to database").first.wait_for(timeout=10000)

            # 7. Sign out and log in as ADMIN to verify admin controls
            page.get_by_role("button", name="Sign out").click()
            page.get_by_label("Email address").fill("admin@confiroute.org")
            page.get_by_label("Password").fill("AdminPass123!")
            page.locator("form").get_by_role("button", name="Sign in").click()

            page.get_by_role("button", name="Dashboard").click()
            page.get_by_text("Admin · Routing thresholds").wait_for(timeout=10000)
            page.get_by_text("Admin · User roles").wait_for(timeout=10000)

            # 8. Mobile viewport check on landing page & chatbot
            page.set_viewport_size({"width": 390, "height": 844})
            page.goto(f"{fe_url}/", wait_until="domcontentloaded")
            page.get_by_role("heading", name="AI that knows when it isn’t sure.").wait_for(timeout=15000)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Mobile landing overflow"
            page.get_by_role("button", name="Open menu").click()
            page.locator("nav.lp-nav-links.open").get_by_role("link", name="Open the app", exact=True).click()
            page.get_by_role("heading", name="Ask a medical question").wait_for(timeout=20000)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Mobile chatbot overflow"

            browser.close()
            print("[E2E] All Playwright browser checks passed successfully!")
    finally:
        for proc in (backend, frontend):
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except Exception:
                    proc.kill()


if __name__ == "__main__":
    main()
