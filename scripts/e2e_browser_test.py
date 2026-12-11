"""Automated browser end-to-end test using Playwright against live FastAPI + Vite dev servers."""

from __future__ import annotations

import os
from pathlib import Path
import socket
import subprocess
import time

from dotenv import load_dotenv
import requests
from playwright.sync_api import sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def _find_free_port(preferred: int) -> int:
    for host in ("127.0.0.1", "::1", "localhost"):
        try:
            with socket.create_connection((host, preferred), timeout=0.3):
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

    subprocess.run([py, str(PROJECT_ROOT / "scripts" / "bootstrap_users.py")], cwd=PROJECT_ROOT, check=True)

    be_port = _find_free_port(8000)
    fe_port = _find_free_port(5173)
    fe_url = f"http://127.0.0.1:{fe_port}"
    be_url = f"http://127.0.0.1:{be_port}"
    env["VITE_API_BASE_URL"] = be_url
    env["FRONTEND_ORIGIN"] = f"{fe_url},http://localhost:{fe_port}"

    rev_email = env.get("REVIEWER_EMAIL", "reviewer@confiroute.org")
    rev_pw = env.get("REVIEWER_PASSWORD", "")
    adm_email = env.get("ADMIN_EMAIL", "admin@confiroute.org")
    adm_pw = env.get("ADMIN_PASSWORD", "")
    if not (rev_pw and adm_pw):
        raise SystemExit("REVIEWER_PASSWORD and ADMIN_PASSWORD must be configured in .env or environment.")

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

            # 1. Landing page at /
            page.goto(f"{fe_url}/", wait_until="domcontentloaded", timeout=60000)
            page.get_by_role("heading", name="AI that knows when it isn’t sure.").wait_for(timeout=30000)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Desktop landing overflow"

            # 1b. Click nav "Open the app" -> navigates to /login
            page.locator("header").get_by_role("link", name="Open the app", exact=True).click()
            page.get_by_role("heading", name="User Sign In").wait_for(timeout=10000)
            assert page.url.endswith("/login"), f"Expected /login, got {page.url}"

            # 1c. Register new USER account
            page.get_by_role("button", name="Create user account").click()
            page.get_by_label("Full name").fill("E2E Medical Student")
            page.get_by_label("Email address").fill(unique_email)
            page.get_by_label("Password").fill("StudentPass123!")
            page.get_by_role("button", name="Create account").click()
            page.get_by_role("heading", name="Ask a medical question").wait_for(timeout=15000)

            # 2. Ask Direct (TEST A) + Moderate (TEST B) + High-Risk (TEST C) questions
            page.get_by_label("Type a medical question").fill(
                "What is hypertension? Explain its normal blood pressure range and mention two common risk factors."
            )
            page.get_by_role("button", name="Ask", exact=True).click()
            page.get_by_text("Less than 120").first.wait_for(timeout=20000)

            page.get_by_label("Type a medical question").fill(
                "A 45-year-old person has frequent thirst, increased urination, fatigue and unexplained weight loss. "
                "Explain the possible medical condition, biological mechanism and diagnostic tests."
            )
            page.get_by_role("button", name="Ask", exact=True).click()
            page.get_by_text("Diabetes Type 2").first.wait_for(timeout=20000)

            page.get_by_label("Type a medical question").fill("What is the maximum daily dose of paracetamol for an adult?")
            page.get_by_role("button", name="Ask", exact=True).click()
            page.get_by_text("Held for human review").first.wait_for(timeout=15000)

            # 2b. Verify all 6 sidebar "Try an example" buttons + "Refresh status" work end-to-end
            aside = page.locator("aside")
            aside.get_by_role("button", name="Factual vitamin question").click()
            page.get_by_text("Scurvy is caused by").first.wait_for(timeout=20000)
            page.wait_for_function("!document.querySelector('aside [aria-busy=\"true\"]')", timeout=20000)

            aside.get_by_role("button", name="Four-option medical MCQ").click()
            page.get_by_text("C. Radial nerve").first.wait_for(timeout=20000)
            page.wait_for_function("!document.querySelector('aside [aria-busy=\"true\"]')", timeout=20000)

            aside.get_by_role("button", name="Diabetes overview & symptoms").click()
            page.get_by_text("What is diabetes?").first.wait_for(timeout=20000)
            page.wait_for_function("!document.querySelector('aside [aria-busy=\"true\"]')", timeout=20000)

            aside.get_by_role("button", name="High-risk dosage rule").click()
            page.wait_for_function("!document.querySelector('aside [aria-busy=\"true\"]')", timeout=20000)

            aside.get_by_role("button", name="Vague clinical query").click()
            page.get_by_text("Clarification needed").first.wait_for(timeout=20000)
            page.wait_for_function("!document.querySelector('aside [aria-busy=\"true\"]')", timeout=20000)

            aside.get_by_role("button", name="Missing-option MCQ").click()
            page.get_by_text("Insufficient verified evidence").first.wait_for(timeout=20000)
            page.wait_for_function("!document.querySelector('aside [aria-busy=\"true\"]')", timeout=20000)

            aside.get_by_role("button", name="Refresh status").click()
            aside.get_by_text("Online (").wait_for(timeout=15000)

            # 3. Check User Portal -> My Review Status (/my-reviews) and My Profile (/profile)
            page.locator("aside").get_by_role("button", name="My Review Status").click()
            page.get_by_role("heading", name="My Review Status").wait_for(timeout=10000)
            page.get_by_text("What is the maximum daily dose of paracetamol for an adult?").first.wait_for(timeout=10000)

            page.locator("aside").get_by_role("button", name="My Profile").click()
            page.get_by_role("heading", name="My Profile").wait_for(timeout=10000)
            page.get_by_text(unique_email).first.wait_for(timeout=10000)

            # 4. Verify USER is blocked from /admin/users via direct URL
            page.goto(f"{fe_url}/admin/users", wait_until="domcontentloaded")
            page.get_by_role("heading", name="Access Denied").wait_for(timeout=10000)

            # 5. Sign out, verify USER cannot sign into /reviewer/login
            page.get_by_role("button", name="Sign out").click()
            page.get_by_role("heading", name="User Sign In").wait_for(timeout=10000)
            page.goto(f"{fe_url}/reviewer/login", wait_until="domcontentloaded")
            page.get_by_role("heading", name="Reviewer Sign In").wait_for(timeout=10000)
            page.get_by_label("Email address").fill(unique_email)
            page.get_by_label("Password").fill("StudentPass123!")
            page.locator("form").get_by_role("button", name="Reviewer Sign In").click()
            page.get_by_text("Access denied.").first.wait_for(timeout=10000)

            # 6. Sign in as REVIEWER on /reviewer/login -> Reviewer Dashboard & Queue
            page.get_by_label("Email address").fill(rev_email)
            page.get_by_label("Password").fill(rev_pw)
            page.locator("form").get_by_role("button", name="Reviewer Sign In").click()
            page.get_by_role("heading", name="Reviewer Dashboard").wait_for(timeout=15000)
            assert page.url.endswith("/reviewer/dashboard")

            page.locator("aside").get_by_role("button", name="Review Queue").click()
            page.get_by_role("heading", name="Review Queue").wait_for(timeout=10000)
            approve_btns = page.get_by_role("button", name="Approve draft")
            if approve_btns.count() > 0:
                approve_btns.first.click()
                page.get_by_text("saved to database").first.wait_for(timeout=10000)

            # 7. Sign out, verify REVIEWER cannot sign into /admin/login
            page.get_by_role("button", name="Sign out").click()
            page.get_by_role("heading", name="Reviewer Sign In").wait_for(timeout=10000)
            page.goto(f"{fe_url}/admin/login", wait_until="domcontentloaded")
            page.get_by_role("heading", name="Admin Sign In").wait_for(timeout=10000)
            page.get_by_label("Email address").fill(rev_email)
            page.get_by_label("Password").fill(rev_pw)
            page.locator("form").get_by_role("button", name="Admin Sign In").click()
            page.get_by_text("Access denied.").first.wait_for(timeout=10000)

            # 8. Sign in as ADMIN -> verify all Admin Portal routes
            page.get_by_label("Email address").fill(adm_email)
            page.get_by_label("Password").fill(adm_pw)
            page.locator("form").get_by_role("button", name="Admin Sign In").click()
            page.get_by_role("heading", name="Admin · System Analytics").wait_for(timeout=15000)

            page.locator("aside").get_by_role("button", name="User Management").click()
            page.get_by_role("heading", name="Admin · User Management").wait_for(timeout=10000)

            page.locator("aside").get_by_role("button", name="Reviewer Management").click()
            page.get_by_role("heading", name="Admin · Reviewer Management").wait_for(timeout=10000)

            page.locator("aside").get_by_role("button", name="Query Management").click()
            page.get_by_role("heading", name="Admin · Query & Review Management").wait_for(timeout=10000)

            page.locator("aside").get_by_role("button", name="System Settings").click()
            page.get_by_role("heading", name="Admin · System Settings").wait_for(timeout=10000)

            page.locator("aside").get_by_role("button", name="Audit Logs").click()
            page.get_by_role("heading", name="Admin · Audit Logs").wait_for(timeout=10000)

            # 9. Mobile viewport overflow check
            page.set_viewport_size({"width": 390, "height": 844})
            page.goto(f"{fe_url}/", wait_until="domcontentloaded")
            page.get_by_role("heading", name="AI that knows when it isn’t sure.").wait_for(timeout=15000)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Mobile landing overflow"

            browser.close()
            print("[E2E] All 3-portal Playwright browser checks passed successfully!")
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
