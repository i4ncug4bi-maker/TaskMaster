"""End-to-end tests against a real Uvicorn server and Chromium.

Install Chromium with python -m playwright install chromium.
The optional CHROMIUM_PATH variable selects a system-installed browser.
Set CAPTURE_SCREENSHOTS=1 to refresh the README screenshots using synthetic data.
"""
from datetime import date, timedelta
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    root = tmp_path_factory.mktemp("browser-db")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = os.environ.copy()
    env.update(SECRET_KEY=secrets.token_urlsafe(48), DATABASE_URL="sqlite:///" + str(root / "browser.db"), APP_ENV="development")
    base = f"http://127.0.0.1:{port}"
    with (root / "server.log").open("w+") as log:
        process = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)], cwd=ROOT, env=env, stdout=log, stderr=log)
        try:
            for _ in range(100):
                if process.poll() is not None:
                    break
                try:
                    if httpx.get(base + "/health", timeout=1, trust_env=False).status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(.1)
            else:
                pytest.fail("Uvicorn did not start")
            if process.poll() is not None:
                log.seek(0)
                pytest.fail(log.read())
            yield base
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        path = os.getenv("CHROMIUM_PATH")
        chromium = playwright.chromium.launch(executable_path=path or None, args=["--no-sandbox"])
        yield chromium
        chromium.close()


def capture(page, filename):
    if os.getenv("CAPTURE_SCREENSHOTS") == "1":
        (ROOT / "docs").mkdir(exist_ok=True)
        expect(page.locator("#toast")).not_to_be_visible(timeout=5000)
        page.screenshot(path=ROOT / "docs" / filename, full_page=True, animations="disabled")


def sign_in(page, email, password):
    page.get_by_label("Email address").fill(email)
    page.get_by_label("Password", exact=True).fill(password)
    page.locator("#auth-submit").click()
    expect(page.locator("#workspace")).to_be_visible()


def create_task(page, title, category="", priority="Medium", due=None, done=False):
    page.locator("#new-task").click()
    page.get_by_label("Task name").fill(title)
    page.get_by_label("Category (optional)").fill(category)
    page.get_by_label("Priority", exact=True).select_option(priority)
    if due:
        page.get_by_label("Deadline (optional)").fill(due)
    if done:
        page.get_by_label("Mark as completed").check()
    page.locator("#save-task").click()
    expect(page.locator("#task-dialog")).not_to_be_visible()
    expect(page.locator("#task-list").get_by_text(title, exact=True)).to_be_visible()


def test_desktop_auth_task_workflow_and_dashboard(server, browser):
    context = browser.new_context(viewport={"width": 1440, "height": 1120}, color_scheme="light")
    page = context.new_page()
    console_errors = []
    page.on("pageerror", lambda exc: console_errors.append(str(exc)))
    page.on("console", lambda message: console_errors.append(message.text) if "Content Security Policy" in message.text else None)
    page.goto(server)
    expect(page.locator("#auth-view")).to_be_visible()
    capture(page, "sign-in.png")
    page.get_by_label("Email address").fill("nobody@example.com")
    page.get_by_label("Password", exact=True).fill("wrong-password")
    page.locator("#auth-submit").click()
    expect(page.locator("#auth-error")).to_contain_text("Incorrect email or password")
    page.locator("#register-tab").click()
    page.get_by_label("Email address").fill("alex.morgan@example.com")
    password = secrets.token_urlsafe(24)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Show password").click()
    expect(page.locator("#password")).to_have_attribute("type", "text")
    page.get_by_role("button", name="Hide password").click()
    page.locator("#auth-submit").click()
    expect(page.locator("#workspace")).to_be_visible()
    expect(page.locator("#empty-title")).to_have_text("A fresh start")

    today = date.today()
    create_task(page, "Review project proposal", "Work", "High", (today - timedelta(days=1)).isoformat())
    create_task(page, "Prepare weekly report", "Work", "Medium", today.isoformat())
    create_task(page, "Python practice session", "Learning", "Medium", (today + timedelta(days=2)).isoformat())
    create_task(page, "Book gym session", "Personal", "Low", (today + timedelta(days=3)).isoformat())
    create_task(page, "Update portfolio README", "Learning", "High", (today + timedelta(days=4)).isoformat(), True)
    create_task(page, "Organize meeting notes", "Work", "Low", (today - timedelta(days=2)).isoformat(), True)
    expect(page.locator("#stat-total")).to_have_text("6")
    expect(page.locator("#stat-done")).to_have_text("2")
    expect(page.locator("#stat-overdue")).to_have_text("1")
    expect(page.locator("#nav-today")).to_have_text("1")
    capture(page, "dashboard.png")

    page.get_by_role("searchbox").fill("Python")
    expect(page.locator("#task-list tr")).to_have_count(1)
    expect(page.locator("#task-list")).to_contain_text("Python practice session")
    page.get_by_role("searchbox").fill("")
    page.locator("#filter-priority").select_option("High")
    expect(page.locator("#task-list tr")).to_have_count(2)
    page.locator("#filter-priority").select_option("all")
    page.locator("#filter-category").select_option("cat:Learning")
    expect(page.locator("#task-list tr")).to_have_count(2)
    page.locator("#filter-status").select_option("done")
    expect(page.locator("#task-list tr")).to_have_count(1)
    page.locator("#filter-category").select_option("all")
    page.locator("#filter-status").select_option("all")
    page.locator("#sort").select_option("title")
    expect(page.locator("#task-list tr").first).to_contain_text("Book gym session")
    page.locator("#sort").select_option("deadline")
    expect(page.locator("#task-list tr").first).to_contain_text("Organize meeting notes")
    page.locator("#sort").select_option("priority")
    expect(page.locator("#task-list tr").first).to_contain_text("High")
    page.locator('[data-view="today"]').click()
    expect(page.locator("#task-list tr")).to_have_count(1)
    page.locator('[data-view="overdue"]').click()
    expect(page.locator("#task-list tr")).to_have_count(1)
    page.locator('[data-view="completed"]').click()
    expect(page.locator("#task-list tr")).to_have_count(2)
    page.locator('[data-view="all"]').click()

    page.get_by_role("button", name="Edit Python practice session").click()
    page.get_by_label("Task name").fill("Practice SQL queries")
    page.get_by_label("Priority", exact=True).select_option("High")
    page.locator("#save-task").click()
    expect(page.locator("#task-list")).to_contain_text("Practice SQL queries")
    page.get_by_role("checkbox", name="Complete Practice SQL queries").check()
    expect(page.locator("#stat-done")).to_have_text("3")
    page.get_by_role("checkbox", name="Reopen Practice SQL queries").uncheck()
    expect(page.locator("#stat-done")).to_have_text("2")
    page.get_by_role("button", name="Delete Book gym session").click()
    page.locator("#cancel-delete").click()
    expect(page.locator("#task-list")).to_contain_text("Book gym session")
    page.get_by_role("button", name="Delete Book gym session").click()
    page.locator("#confirm-delete").click()
    expect(page.locator("#stat-total")).to_have_text("5")
    expect(page.locator("#task-list")).not_to_contain_text("Book gym session")

    # Untrusted text must remain text, not executable markup.
    create_task(page, "<img src=x onerror=alert(1)>", "Security", "Low")
    assert page.locator("#task-list img").count() == 0
    page.get_by_role("button", name="Delete <img src=x onerror=alert(1)>").click()
    page.locator("#confirm-delete").click()
    expect(page.locator("#stat-total")).to_have_text("5")

    page.get_by_role("button", name="Dark mode").click()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.reload()
    expect(page.locator("#stat-total")).to_have_text("5")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    capture(page, "dashboard-dark.png")
    page.locator("#logout").click()
    expect(page.locator("#auth-view")).to_be_visible()
    assert page.evaluate("sessionStorage.getItem('taskmaster-token')") is None

    sign_in(page, "alex.morgan@example.com", password)
    expect(page.locator("#stat-total")).to_have_text("5")
    # Trigger expiration/invalid-session behavior on a real network request.
    page.evaluate("sessionStorage.setItem('taskmaster-token', 'invalid')")
    page.reload()
    expect(page.locator("#auth-error")).to_contain_text("session has expired")
    assert not console_errors, console_errors
    context.close()


def test_mobile_layout_and_task_controls(server, browser):
    context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, color_scheme="light")
    page = context.new_page()
    page.goto(server)
    page.locator("#register-tab").click()
    page.get_by_label("Email address").fill("mobile@example.com")
    page.get_by_label("Password", exact=True).fill(secrets.token_urlsafe(24))
    page.locator("#auth-submit").click()
    expect(page.locator("#workspace")).to_be_visible()
    create_task(page, "Prepare presentation", "Work", "High", date.today().isoformat())
    create_task(page, "Read a chapter", "Learning", "Low", (date.today() + timedelta(days=1)).isoformat())
    create_task(page, "Plan tomorrow", "Personal", "Medium")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    capture(page, "mobile.png")
    page.get_by_role("button", name="Edit Prepare presentation").click()
    expect(page.locator("#task-dialog")).to_be_visible()
    assert page.evaluate("document.querySelector('dialog[open]').getBoundingClientRect().width <= window.innerWidth")
    page.get_by_label("Task name").fill("Prepare slides")
    page.locator("#save-task").click()
    expect(page.locator("#task-list")).to_contain_text("Prepare slides")
    page.get_by_role("checkbox", name="Complete Prepare slides").check()
    expect(page.locator("#stat-done")).to_have_text("1")
    page.get_by_role("button", name="Delete Read a chapter").click()
    page.locator("#confirm-delete").click()
    expect(page.locator("#stat-total")).to_have_text("2")
    page.locator("#mobile-logout").click()
    expect(page.locator("#auth-view")).to_be_visible()
    context.close()
