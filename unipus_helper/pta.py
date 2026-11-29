"""Log in to PTA and solve programming questions in the selected exam."""

from __future__ import annotations

import ast
import json
import re
import time
from urllib.parse import urlsplit

from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from .model_api import make_model_client


PROBLEM_LINK = re.compile(r"/exam/problems/type/7\?problemSetProblemId=\d+")
EXAM_PATH = re.compile(r"^/problem-sets/\d+/exam(?:/|$)")
SCORE = re.compile(r"分数\s*(\d+)\s*/\s*(\d+)")
CODE_BLOCK = re.compile(r"```(?:python|py)?\s*\n(.*?)\n```", re.I | re.S)


def validate_problem_set_url(url):
    url = str(url or "").strip()
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "pintia.cn":
        raise ValueError("请输入 pintia.cn 的 HTTPS 题目集链接。")
    if not re.fullmatch(r"/problem-sets/\d+/exam(?:/.*)?", parsed.path):
        raise ValueError("链接必须指向 PTA 的题目集考试页面。")
    return url


def extract_python(text):
    text = str(text or "").strip()
    match = CODE_BLOCK.search(text)
    if match:
        text = match.group(1).strip()
    if not text:
        raise ValueError("模型没有返回 Python 代码。")
    ast.parse(text)
    return text


def parse_result(text):
    match = SCORE.search(text)
    if not match:
        return None
    earned, possible = map(int, match.groups())
    return earned, possible, "答案正确" in text and earned == possible


class PtaRunner:
    def __init__(self, driver, config, stop_requested, log, progress):
        self.driver = driver
        self.config = config
        self.stop_requested = stop_requested
        self.log = log
        self.progress = progress

    def _wait_for(self, predicate, seconds, message):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if self.stop_requested.is_set():
                raise InterruptedError("已停止 PTA 处理。")
            try:
                result = predicate()
                if result:
                    return result
            except (NoSuchElementException, StaleElementReferenceException):
                pass
            self.stop_requested.wait(0.5)
        raise TimeoutError(message)

    def _links(self):
        links = []
        for element in self.driver.find_elements(By.CSS_SELECTOR, 'a[href*="problemSetProblemId="]'):
            href = element.get_attribute("href") or ""
            if PROBLEM_LINK.search(href) and href not in links:
                links.append(href)
        return links

    def _official_login_host(self):
        hostname = urlsplit(self.driver.current_url).hostname or ""
        if hostname != "pintia.cn" and not hostname.endswith(".pintia.cn"):
            raise RuntimeError("PTA 登录页面跳转到非官方域名，已停止填写账号密码。")

    def _login_fields(self):
        self._official_login_host()
        passwords = [item for item in self.driver.find_elements(By.CSS_SELECTOR, 'input[type="password"]')
                     if item.is_displayed()]
        if not passwords:
            return None
        password = passwords[0]
        try:
            container = password.find_element(By.XPATH, "./ancestor::form[1]")
        except NoSuchElementException:
            container = self.driver
        fields = [item for item in container.find_elements(By.CSS_SELECTOR, "input")
                  if item.is_displayed() and item.is_enabled()]
        candidates = []
        for item in fields:
            kind = (item.get_attribute("type") or "text").lower()
            if kind not in ("text", "email", "tel"):
                continue
            label = " ".join(item.get_attribute(name) or "" for name in
                             ("name", "id", "placeholder", "autocomplete")).lower()
            if any(word in label for word in ("验证码", "verify", "captcha", "code", "ticket")):
                continue
            priority = 1 + 10 * any(word in label for word in
                                     ("邮箱", "手机", "账号", "账户", "email", "phone", "user", "account"))
            candidates.append((priority, item))
        if not candidates:
            raise RuntimeError("PTA 登录页缺少账号输入框，请检查页面是否已加载。")
        username = max(candidates, key=lambda pair: pair[0])[1]
        return username, password, container

    def _login(self):
        if not self.config.pta_username or not self.config.pta_password:
            raise RuntimeError("请先在 PTA 系统配置中保存账号和密码，然后重新打开程序。")
        self.driver.get("https://pintia.cn/auth/login")
        self.log("正在打开 PTA 登录页并使用已保存的账号登录。", "info")
        switched_to_password = False

        def login_form_or_session():
            nonlocal switched_to_password
            self._official_login_host()
            form = self._login_fields()
            if form:
                return form
            path = urlsplit(self.driver.current_url).path
            if urlsplit(self.driver.current_url).hostname == "pintia.cn" and (
                    path in ("", "/") or path.startswith("/home")
                    or path.startswith("/problem-sets/")):
                return "signed-in"
            if not switched_to_password:
                choices = self.driver.find_elements(
                    By.XPATH,
                    "//*[self::button or self::a or @role='tab'][contains(normalize-space(.),'密码登录') or contains(normalize-space(.),'账号登录')]",
                )
                for choice in choices:
                    if choice.is_displayed() and choice.is_enabled():
                        choice.click()
                        switched_to_password = True
                        break
            return None

        fields = self._wait_for(login_form_or_session, 45, "PTA 登录页未显示账号密码输入框。")
        if fields == "signed-in":
            self.log("PTA 已有登录会话。", "success")
            return
        username, password, container = fields
        for field, value, label in ((username, self.config.pta_username, "账号"),
                                    (password, self.config.pta_password, "密码")):
            field.click()
            field.send_keys(Keys.CONTROL, "a")
            field.send_keys(value)
            if field.get_attribute("value") != value:
                raise RuntimeError(f"PTA {label}未能正确填入，已停止登录。")
        buttons = container.find_elements(By.CSS_SELECTOR, 'button, input[type="submit"]')
        login_button = next((button for button in buttons if button.is_displayed() and button.is_enabled()
                             and "登录" in button.text and "微信" not in button.text), None)
        if login_button is None:
            login_button = next((button for button in buttons if button.is_displayed() and button.is_enabled()
                                 and (button.get_attribute("type") or "").lower() == "submit"), None)
        if login_button is None:
            raise RuntimeError("PTA 登录页缺少提交按钮，未提交账号密码。")
        login_button.click()
        self.log("已提交 PTA 登录，若出现验证码或二次验证，请在浏览器中手动完成。", "info")

        def login_completed():
            self._official_login_host()
            path = urlsplit(self.driver.current_url).path
            if urlsplit(self.driver.current_url).hostname == "pintia.cn" and (
                    path in ("", "/") or path.startswith("/home")
                    or path.startswith("/problem-sets/")):
                return True
            alerts = [item.text.strip() for item in self.driver.find_elements(
                By.CSS_SELECTOR, '[role="alert"], .ant-message-error, .ant-notification-notice-error')
                if item.is_displayed()]
            error = next((text for text in alerts if any(word in text for word in
                          ("密码错误", "账号错误", "登录失败", "账号或密码", "用户名或密码"))), "")
            if error:
                raise RuntimeError(f"PTA 登录失败：{error[:160]}")
            return False

        self._wait_for(login_completed, 180, "PTA 登录尚未完成，请检查账号、密码或在浏览器中完成人机验证。")
        self.log("PTA 登录成功。", "success")

    def _active_exam(self):
        """Find the exam the user entered, or the sole exam linked on the page."""
        current = self.driver.current_url
        try:
            if EXAM_PATH.match(urlsplit(validate_problem_set_url(current)).path):
                return current
        except ValueError:
            pass
        exams = []
        for element in self.driver.find_elements(By.CSS_SELECTOR, 'a[href*="/problem-sets/"]'):
            href = element.get_attribute("href") or ""
            try:
                path = urlsplit(validate_problem_set_url(href)).path
            except ValueError:
                continue
            if EXAM_PATH.match(path) and href not in exams:
                exams.append(href)
        if len(exams) == 1:
            return exams[0]
        return None

    def _dialog_text(self):
        for dialog in self.driver.find_elements(By.CSS_SELECTOR, '[role="dialog"]'):
            if dialog.is_displayed() and "提交结果" in dialog.text:
                return dialog.text
        return ""

    def _previous_result(self):
        buttons = self.driver.find_elements(By.XPATH, "//button[normalize-space()='查看上次提交']")
        if not buttons:
            return None
        buttons[0].click()
        def graded_dialog():
            text = self._dialog_text()
            return text if parse_result(text) else ""

        text = self._wait_for(graded_dialog, 15, "未读取到上次提交结果。")
        result = parse_result(text)
        self._close_dialog()
        return result

    def _close_dialog(self):
        for dialog in self.driver.find_elements(By.CSS_SELECTOR, '[role="dialog"]'):
            if dialog.is_displayed():
                buttons = dialog.find_elements(By.XPATH, ".//button[normalize-space()='确认']")
                if buttons:
                    buttons[0].click()
                else:
                    dialog.send_keys(Keys.ESCAPE)
                return

    def _problem_text(self):
        main = self.driver.find_element(By.TAG_NAME, "main")
        text = main.text.split("代码长度限制", 1)[0].strip()
        if len(text) < 30:
            raise RuntimeError("题目描述尚未加载完成。")
        return text[:24000]

    def _ensure_python(self):
        if "Python (python3)" in self.driver.find_element(By.TAG_NAME, "main").text:
            return
        fields = self.driver.find_elements(By.CSS_SELECTOR, 'input[id^="react-select-"]')
        if not fields:
            raise RuntimeError("未找到 PTA 的编译器选择框。")
        fields[0].click()
        fields[0].send_keys("Python (python3)", Keys.ENTER)
        self._wait_for(
            lambda: "Python (python3)" in self.driver.find_element(By.TAG_NAME, "main").text,
            10, "未能切换到 Python (python3) 编译器。",
        )

    def _generate(self, client, description, feedback, previous_codes):
        prompt = (
            "阅读下面的 PTA Python3 编程题。返回完整、可直接运行的 Python3 程序，"
            "包含所需输入和输出。严格遵守样例格式，处理边界情况。只输出代码。\n\n"
            + description
        )
        if feedback:
            prompt += "\n\n上次提交未满分。评测回执：\n" + feedback[:3000]
            prompt += "\n请修正逻辑或输入输出格式，禁止重复之前的代码。"
        for generation in range(2):
            response = client.chat.completions.create(
                model=self.config.model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=min(int(getattr(self.config, "max_tokens", 4096) or 4096), 4096),
            )
            try:
                code = extract_python(response.choices[0].message.content)
                break
            except (SyntaxError, ValueError):
                if generation:
                    raise RuntimeError("模型连续两次未返回可运行的 Python 程序。")
                prompt += "\n上次输出无法通过 Python 语法检查。请只返回完整、可运行的代码。"
        if code in previous_codes:
            raise RuntimeError("模型重复了已失败的代码，已停止本题重试。")
        return code

    def _enter_code(self, code):
        editor = self.driver.find_element(By.CSS_SELECTOR, '.cm-content[contenteditable="true"]')
        editor.click()
        editor.send_keys(Keys.CONTROL, "a")
        editor.send_keys(Keys.BACKSPACE)
        # A single-line wrapper avoids editor auto-indent while retaining the generated program.
        source = "exec(" + json.dumps(code, ensure_ascii=True) + ")"
        if len(source.encode("utf-8")) > 16 * 1024:
            raise ValueError("生成的代码超过平台 16 KB 限制。")
        for offset in range(0, len(source), 5):
            if self.stop_requested.is_set():
                raise InterruptedError("已停止 PTA 处理。")
            editor.send_keys(source[offset:offset + 5])
        actual = editor.get_attribute("textContent").strip()
        if actual != source:
            raise RuntimeError("代码编辑器内容与待提交程序不一致，已停止提交。")

    def _submit(self):
        button = self.driver.find_element(By.XPATH, "//button[normalize-space()='提交本题作答']")
        button.click()
        def graded_dialog():
            text = self._dialog_text()
            return text if parse_result(text) else ""

        text = self._wait_for(
            graded_dialog,
            90, "提交后未收到完整判分回执，请在 PTA 提交列表核对。",
        )
        feedback = text.split("状态", 1)[-1].split("提交代码", 1)[0]
        return parse_result(text), feedback

    def run(self):
        exam_url = self._active_exam()
        self._login()
        self.log("正在查找 PTA 编程题考试；如有多个考试，请在浏览器中进入要处理的考试。", "info")
        if not exam_url:
            exam_url = self._wait_for(
                self._active_exam, 300,
                "等待考试页面超时。请进入要处理的 PTA 考试，然后在工作台重试。",
            )
        match = re.match(r"(/problem-sets/\d+/exam)", urlsplit(exam_url).path)
        listing_url = f"https://pintia.cn{match.group(1)}/problems/type/7"
        self.driver.get(listing_url)
        links = self._wait_for(self._links, 60, "未找到编程题。请核对当前考试是否包含编程题。")
        self.log(f"已识别考试，共 {len(links)} 道编程题。", "info")
        self.progress(total=len(links))
        passed = 0
        failures = []
        with make_model_client(self.config.base_url, self.config.api_key) as client:
            for index, link in enumerate(links, 1):
                if self.stop_requested.is_set():
                    break
                title = f"第 {index} 题"
                try:
                    self.driver.get(link)
                    self._wait_for(
                        lambda: self.driver.find_elements(By.CSS_SELECTOR, '.cm-content[contenteditable="true"]'),
                        30, f"{title}的代码编辑器未加载。",
                    )
                    description = self._problem_text()
                    title = description.splitlines()[0]
                    self.progress(started=index, title=title)
                    self._ensure_python()
                    previous = self._previous_result()
                    if previous and previous[2]:
                        passed += 1
                        self.progress(completed=passed)
                        self.log(f"{title}：平台已有满分记录，已核对。", "success")
                        continue
                    feedback = ""
                    tried = set()
                    for attempt in range(4):
                        if self.stop_requested.is_set():
                            break
                        if attempt:
                            self._close_dialog()
                        code = self._generate(client, description, feedback, tried)
                        tried.add(code)
                        self._enter_code(code)
                        result, feedback = self._submit()
                        if result and result[2]:
                            passed += 1
                            self.progress(completed=passed)
                            self.log(f"{title}：答案正确，{result[0]}/{result[1]}。", "success")
                            break
                        self.log(f"{title}：第 {attempt + 1} 次提交得分 {result[0]}/{result[1]}。", "warning")
                    else:
                        failures.append(title)
                    # A fresh navigation closes the result dialog before the next question.
                except InterruptedError:
                    raise
                except Exception as exc:
                    failures.append(title)
                    self.log(f"{title}：处理失败，{exc}", "error")
        if failures:
            raise RuntimeError("以下编程题仍未满分：" + "、".join(failures))
        if not self.stop_requested.is_set():
            self.log(f"PTA 平台确认满分 {passed}/{len(links)} 题。", "success")
