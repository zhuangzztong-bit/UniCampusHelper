"""UniCampusHelper release verification suite.

Checks:
1. All Python modules compile cleanly (py_compile).
2. Centralized metadata (APP_NAME, APP_VERSION, GITHUB_DISPLAY) is consistent.
3. Light-mode QML theme loads with 0 warnings and zero legacy dark hardcodes.
4. Core Unit 4 (ipublish) & Unit 5 (ucontent) anti-regression checks pass.
"""

from __future__ import annotations

import os
import json
import logging
import py_compile
import re
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
venv_site = ROOT / ".venv" / "Lib" / "site-packages"
if venv_site.is_dir():
    sys.path.insert(0, str(venv_site))


def check_py_compile() -> None:
    files = ([ROOT / "UnipusAI_Helper.py"] + sorted((ROOT / "unipus_helper").glob("*.py"))
             + sorted((ROOT / "scripts").glob("*.py")))
    for path in files:
        py_compile.compile(str(path), doraise=True)
    print(f"[PASS] py_compile: {len(files)} Python modules compiled cleanly")


def check_metadata_and_branding() -> None:
    from unipus_helper import meta

    assert meta.APP_NAME == "UniCampusHelper"
    assert re.fullmatch(r"\d+\.\d+\.\d+", meta.APP_VERSION)
    assert f"**v{meta.APP_VERSION}**" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert meta.GITHUB_OWNER == "zhuangzztong-bit"
    assert meta.GITHUB_DISPLAY == "github.com/zhuangzztong-bit/UniCampusHelper"

    qml_dir = ROOT / "unipus_helper" / "qml"
    for qml in sorted(qml_dir.glob("*.qml")):
        text = qml.read_text(encoding="utf-8")
        assert "YSJohnson" not in text, f"Legacy GitHub owner found in {qml.name}"
        assert "UnipusAI-Helper" not in text, f"Legacy app name found in {qml.name}"
    theme_text = (qml_dir / "Theme.qml").read_text(encoding="utf-8")
    assert "Qt.styleHints.colorScheme === Qt.ColorScheme.Dark" in theme_text, (
        "Theme.qml must adapt to OS Light/Dark colorScheme"
    )
    print(f"[PASS] Branding, version (v{meta.APP_VERSION}), GitHub URL, and adaptive Light/Dark Theme.qml verified")


def check_qml_zero_warnings_and_preview() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QMetaObject, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuickControls2 import QQuickStyle
    from unipus_helper.model_api import ModelCheck
    from unipus_helper.native_ui import ConfigEditor

    QQuickStyle.setStyle("Basic")
    app = QGuiApplication.instance() or QGuiApplication([])
    engine = QQmlApplicationEngine()
    warnings: list[str] = []
    engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))

    qml_dir = ROOT / "unipus_helper" / "qml"
    model = ConfigEditor(ROOT / "config.example.json", first_run=True)
    engine.rootContext().setContextProperty("configEditor", model)
    engine.load(QUrl.fromLocalFile(str(qml_dir / "ConfigEditor.qml")))
    assert engine.rootObjects(), "ConfigEditor.qml failed to instantiate"
    window = engine.rootObjects()[0]

    def find_item(item, name):
        if item.objectName() == name:
            return item
        for child in item.childItems():
            match = find_item(child, name)
            if match is not None:
                return match
        return None

    draft_model = find_item(window.contentItem(), "field_model")
    test_button = find_item(window.contentItem(), "testApiButton")
    assert draft_model is not None and test_button is not None
    assert draft_model.setProperty("text", "Draft-Model")
    replies = []
    model.apiTestFinished.connect(lambda message, ok: replies.append((message, ok)))
    with patch("unipus_helper.native_ui.probe_model", return_value=ModelCheck(True, "离线接口通过")) as probe:
        assert QMetaObject.invokeMethod(test_button, "clicked")
        # Qt 需处理来自探针线程的排队信号。
        for _ in range(100):
            app.processEvents()
            if replies:
                break
            threading.Event().wait(0.01)
        probe.assert_called_once()
        assert probe.call_args.args[-1] == "Draft-Model"
    assert replies == [("离线接口通过", True)] and not model.apiTesting
    assert model.values["model"] != "Draft-Model", "API testing must leave saved configuration intact"
    for obj in engine.rootObjects():
        obj.close()
    assert not warnings, f"QML warnings detected: {warnings}"
    print("[PASS] Light-mode ConfigEditor.qml + ConfigForm.qml + ActionButton.qml loaded with 0 warnings")


def check_core_regressions() -> None:
    import UnipusAI_Helper as uah
    from selenium.common.exceptions import StaleElementReferenceException
    from unipus_helper.meta import APP_VERSION

    assert uah.APP_NAME == "UniCampusHelper"
    assert uah.APP_VERSION == APP_VERSION

    # 1. Strict word bank 3-tier alignment + repair hook (Unit 4 Activity 1)
    pe = uah.PublishAnswerExecutor.__new__(uah.PublishAnswerExecutor)
    filled: list[list[str]] = []
    pe._fill_required_inputs = lambda inputs, answers: (filled.append(list(answers)), True)[1]
    bank = ["beverage", "vendor", "verify", "flourishing", "hospitality", "fascinating", "embody", "bustling"]
    q = uah.Question(
        number=1, q_type=uah.QuestionType.FILL_IN, text="...", element=object(),
        inputs=[object()] * 8, blank_count=8, banked_options=bank, strict_word_bank=True,
    )
    ans = "1. beverage\n2. vendor\n3. verify\n4. flourish\n5. hospitality\n6. fascinating\n7. embody\n8. bustling"
    assert pe._fill_fill_in(q, ans) is True and filled[-1][3] == "flourishing"

    # 2. Stale file_input re-query after TTS synthesis (Unit 4 Roundtable discussion)
    class StaleInput:
        def send_keys(self, path):
            raise StaleElementReferenceException("stale")

    class FreshInput:
        def __init__(self):
            self.sent = []
        def send_keys(self, path):
            self.sent.append(path)

    fresh = FreshInput()
    class LiveGroup:
        def find_elements(self, by, sel):
            return [fresh] if "file" in sel else []

    pe2 = uah.PublishAnswerExecutor.__new__(uah.PublishAnswerExecutor)
    pe2.driver = SimpleNamespace(execute_script=lambda *a, **k: None, find_elements=lambda *a, **k: [])
    pe2._upload_file_count = lambda root: 0
    pe2._wait_upload_complete = lambda root, before, timeout=30.0: len(fresh.sent) == 1
    pe2._tts = lambda: None
    tmp_mp3 = Path(tempfile.gettempdir()) / "verify_release_dummy.mp3"
    tmp_mp3.write_bytes(b"ID3DUMMY")
    mq = uah.Question(
        number=1, q_type=uah.QuestionType.RECORD, text="Discuss.",
        element=LiveGroup(), group=LiveGroup(), inputs=[],
        record_items=[{"file_inputs": [StaleInput()], "accept": "audio/*", "has_record_btn": False, "prompt_hint": ""}],
    )
    with patch("unipus_helper.upload_builder.build_upload_attachment", return_value=("mp3", tmp_mp3)):
        assert pe2._fill_media_upload(mq, "Cultural heritage thrives with digital innovation.") is True
    assert len(fresh.sent) == 1

    # 3. Unit 5 retry skips prefetch + bottom-up explicit answer extraction
    solver = uah.AISolver.__new__(uah.AISolver)
    solver.stop_requested = threading.Event()
    solver._retry_hint = "已失败组合 ACD"
    assert solver._start_answer_prefetch([], "") is None
    assert solver._extract_single_answer("根据听力音频转写 1 核对：\n- A 正确\n答案：ACE", 1) == "ACE"

    # 4. Unit 4 Writing skill low-score (<85) reopen
    solver._publish_scope_url = "https://ucontent.unipus.cn/course-v3:unit4"
    solver._publish_record_route_matches = lambda url: True
    solver._current_directory_task = {
        "_record_groups": [{"kind": "task", "scored": True, "score": 60.7, "progress": 100}]
    }
    wg = {"type": "writing_group", "kind": "text", "element": object()}
    assert solver._publish_unrecorded_objective_group([wg]) is wg
    print("[PASS] Core Unit 4 & Unit 5 anti-regression suite passed")


def check_legacy_submission_receipt() -> None:
    import UnipusAI_Helper as uah

    review_page = "答题情况\n客观题 正确 (1/1)\n继续学习"
    task_url = "https://ucontent.unipus.cn/explorationpc_detail/pc.html#/lesson/exercise-1"
    other_task_url = task_url.replace("exercise-1", "exercise-2")

    def observe_review(before, after, url_after=task_url):
        page = SimpleNamespace(text=before)
        solver = uah.AISolver.__new__(uah.AISolver)
        solver.driver = SimpleNamespace(current_url=task_url, find_element=lambda *_: page)
        solver.stop_requested = SimpleNamespace(wait=lambda _: False)
        solver._should_stop = lambda: False
        solver._handle_confirm_dialog_detail = lambda: {}
        solver._get_submit_button_state = lambda: "gone"
        solver._read_task_score = lambda: None
        solver._has_redo_button = lambda: False
        solver._read_answer_analysis = lambda: ""
        solver._post_submit_diagnostic = lambda: ""
        solver._submission_unconfirmed = False

        unreviewed_url = solver._legacy_unreviewed_url()
        page.text = after
        solver.driver.current_url = url_after
        with patch("UnipusAI_Helper.time.time", side_effect=[0, 0, 2]), patch("builtins.print") as output:
            accepted = solver._wait_for_submit_complete(timeout=1, legacy_unreviewed_url=unreviewed_url)
        assert not accepted and solver._submission_unconfirmed, "Completion must await the platform record"
        return [call.args[0] for call in output.call_args_list]

    new_review_log = observe_review("提交", review_page)
    assert any("已显示本次答题情况" in line for line in new_review_log), new_review_log
    assert all("等待超时" not in line for line in new_review_log), new_review_log
    for invalid in (
        observe_review(review_page, review_page),
        observe_review("提交", "继续学习"),
        observe_review("提交", review_page, other_task_url),
    ):
        assert any("等待超时" in line for line in invalid), invalid
        assert all("已显示本次答题情况" not in line for line in invalid), invalid
    print("[PASS] Legacy result transition waits for the platform record")


def check_stopped_batch_verification() -> None:
    from unipus_helper.workbench_controller import WorkbenchController

    class Solver:
        def __init__(self):
            self.stopped = False
            self.calls = 0

        def request_stop(self):
            self.stopped = True

        def _should_stop(self):
            return self.stopped

        def process_selected_tabs(self, tasks, on_task_done, on_task_started):
            self.calls += 1
            on_task_started(tasks[0])
            on_task_done(tasks[0])
            progress = workbench.snapshot()["progress"]
            assert progress == {"completed": 0, "total": 2, "started": 1, "activeTask": "First"}
            workbench.stop()

    url = "https://course.example.invalid/directory"
    first, second = ({"id": str(idx), "l1_title": name, "status": "unknown", "section": "Section",
                       "_directory_url": url, "_unit_idx": idx, "_submission_unconfirmed": True}
                      for idx, name in enumerate(("First", "Second")))
    solver = Solver()
    with patch.object(threading.Thread, "start"):
        workbench = WorkbenchController(driver=object(), solver=solver)
    workbench._tasks = [first, second]
    workbench._selected = {first["id"], second["id"]}
    workbench._total = 2
    workbench._operation = "run"
    pending_record = dict(first, status="doing", _record_matched=False)
    platform_record = dict(first, status="done", _record_matched=True, score=90.0, progress=100)
    with patch.object(workbench._closed, "wait", return_value=False), \
         patch.object(workbench, "refresh_units_from_server", side_effect=[[pending_record], [platform_record]]) as refresh:
        workbench._run_operation("run", [first, second])
        assert refresh.call_args_list == [call(url, {first["_unit_idx"]})] * 2
    assert solver.calls == 1 and workbench._status == "已停止"
    assert workbench._completed == 1 and first["score"] == 90.0
    assert second["status"] == "unknown" and second["id"] in workbench._selected
    print("[PASS] After stopping, delayed platform records are confirmed without restarting any task")


def check_startup_diagnostics() -> None:
    from scripts import launch_workbench
    from unipus_helper.environment_checker import EnvironmentChecker

    checker = EnvironmentChecker()
    with patch.object(type(checker.browser), "detect_install_path", return_value="synthetic browser"), \
         patch("unipus_helper.environment_checker.shutil.which", return_value=None), \
         patch("unipus_helper.environment_checker.os.path.exists", return_value=False):
        assert checker.check_all(require_ffmpeg=False)
        assert any("FFmpeg" in warning for warning in checker.warnings)
        assert not checker.check_all()

    with tempfile.TemporaryDirectory(prefix="ucampus-startup-check-") as folder:
        root = Path(folder)
        main_script = root / "UnipusAI_Helper.py"
        main_script.write_text('raise ModuleNotFoundError("Missing UI", name="PySide6")', encoding="utf-8")
        with patch.object(sys, "stdout", None), patch.object(sys, "stderr", None), \
             patch.object(launch_workbench, "show_startup_error") as alert:
            assert launch_workbench.launch(root) == 1
        assert "PySide6" in alert.call_args.args[0] and "startup.log" in alert.call_args.args[0]
        boot_log = root / "logs" / "startup.log"
        assert "ModuleNotFoundError" in boot_log.read_text(encoding="utf-8")

        (root / "config.json").write_text(json.dumps({"api_key": "example-startup-secret"}), encoding="utf-8")
        main_script.write_text('raise RuntimeError("Driver failure example-startup-secret")', encoding="utf-8")
        with patch.object(launch_workbench, "show_startup_error") as alert:
            assert launch_workbench.launch(root) == 1
            assert "Driver failure" in alert.call_args.args[0] and "example-startup-secret" not in alert.call_args.args[0]
        previous = boot_log.read_text(encoding="utf-8")
        assert "example-startup-secret" not in previous
        main_script.write_text("raise SystemExit(0)", encoding="utf-8")
        with patch.object(launch_workbench, "show_startup_error") as alert:
            assert launch_workbench.launch(root) == 0
            alert.assert_not_called()
        assert boot_log.read_text(encoding="utf-8") == previous
    print("[PASS] Startup without required imports reports a diagnostic, and FFmpeg is optional for core startup")


def check_startup_driver_cache() -> None:
    import UnipusAI_Helper as uah
    from unipus_helper import browser

    with tempfile.TemporaryDirectory(prefix="ucampus-driver-cache-") as folder:
        cache = Path(folder) / "selenium"
        chrome = browser.CHROME
        exact = cache / "chromedriver/win64/156.0.8078.80/chromedriver.exe"
        compatible = cache / "chromedriver/win64/156.0.8078.91/chromedriver.exe"
        other_build = cache / "chromedriver/win64/156.0.8079.1/chromedriver.exe"
        edge = cache / "msedgedriver/win64/156.0.8078.80/msedgedriver.exe"
        for executable in (exact, compatible, other_build, edge):
            executable.parent.mkdir(parents=True)
            executable.touch()
        with patch.object(browser.platform, "system", return_value="Windows"), \
                patch.object(browser.platform, "machine", return_value="AMD64"), \
                patch.object(browser, "_windows_product_version", return_value=(156, 0, 8078, 80)) as version, \
                patch.object(type(chrome), "detect_install_path", return_value="chrome.exe"), \
                patch.dict(os.environ, {"SE_CACHE_PATH": str(cache)}):
            assert chrome.cached_driver_path(str(cache), "chrome.exe") == str(exact)
            assert browser.EDGE.cached_driver_path(str(cache), "msedge.exe") == str(edge)
            version.return_value = (156, 0, 8078, 92)
            assert chrome.cached_driver_path(str(cache), "chrome.exe") == str(compatible)
            version.return_value = (156, 0, 8080, 1)
            assert chrome.cached_driver_path(str(cache), "chrome.exe") is None
            version.return_value = (156, 0, 8078, 80)

            bot = uah.UCampusBot.__new__(uah.UCampusBot)
            bot.browser = chrome
            options, _, _ = browser.driver_api(chrome)
            driver = Mock()
            open_browser = Mock(return_value=driver)
            service = Mock(side_effect=lambda **kwargs: SimpleNamespace(path=None))
            with patch.object(uah, "driver_api", return_value=(options, open_browser, service)):
                assert bot._start_browser(folder) is driver
                assert open_browser.call_args.kwargs["service"].path == str(exact)

                open_browser.reset_mock()
                open_browser.side_effect = [uah.NoSuchDriverException("removed cached driver"), driver]
                assert bot._start_browser(folder) is driver
                assert [c.kwargs["service"].path for c in open_browser.call_args_list] == [str(exact), None]

                open_browser.reset_mock()
                open_browser.side_effect = None
                service.side_effect = None
                service.return_value = SimpleNamespace(path="configured-driver.exe")
                assert bot._start_browser(folder) is driver
                assert open_browser.call_args.kwargs["service"].path == "configured-driver.exe"
    print("[PASS] Windows browser/driver cache matching, discovery fallback, and explicit override")


def check_configuration_and_run_log() -> None:
    from PySide6.QtGui import QGuiApplication
    from unipus_helper.config_store import read_config, write_config
    from unipus_helper.diagnostics import RedactingFormatter, redact_log
    from unipus_helper.native_ui import NativeBridge
    from unipus_helper.workbench_controller import WorkbenchController

    with tempfile.TemporaryDirectory(prefix="ucampus-config-check-") as folder:
        config = Path(folder) / "config.json"
        previous = {"api_key": "synthetic-model-key", "voice_clone_api_key": "synthetic-voice-key"}
        config.write_text(json.dumps(previous), encoding="utf-8-sig")
        assert read_config(config) == previous
        with patch("unipus_helper.config_store.os.replace", side_effect=PermissionError("simulated lock")):
            try:
                write_config(config, {"model": "custom"})
            except PermissionError:
                pass
            else:
                raise AssertionError("Expected configuration replacement failure")
        assert read_config(config) == previous and not list(config.parent.glob(".config-*.tmp"))
        write_config(config, dict(previous, model="custom"))
        assert read_config(config) == dict(previous, model="custom")

        app = QGuiApplication.instance() or QGuiApplication([])
        logger = logging.Logger("synthetic-run")
        file_handler = logging.FileHandler(Path(folder) / "run.log", encoding="utf-8")
        file_handler.setFormatter(RedactingFormatter("%(message)s"))
        logger.addHandler(file_handler)
        redact_log.add_config(previous)
        try:
            with patch.object(threading.Thread, "start"):
                controller = WorkbenchController(app_globals={"logger": logger})
            logger.info("Oldest entry still present")
            for index in range(501):
                logger.info("Line %d", index)
            raw_line = ("api_key='synthetic-model-key' voice: synthetic-voice-key "
                        "https://gateway.invalid/?ticket=ST-abcd&view=menu Bearer test-header")
            logger.warning(raw_line)
            controller._add_log(raw_line)
            bridge = NativeBridge(controller)
            try:
                bridge.copyLogs()
                copied = app.clipboard().text()
                on_disk = controller.current_run_log()
                ui_line = controller.snapshot()["logs"][-1]["message"]
                assert "Oldest entry still present" in copied and "Line 500" in copied
                for text in (on_disk, copied, ui_line):
                    assert "view=menu" in text
                    assert all(secret not in text for secret in (*previous.values(), "ST-abcd", "test-header"))
            finally:
                bridge.timer.stop()
        finally:
            file_handler.close()
    print("[PASS] Atomic configuration failure leaves old JSON intact, and disk, UI and full log exports redact credentials")


def check_all_tasks_completion_fixes() -> None:
    import UnipusAI_Helper as uah
    from unipus_helper.task_grading import selectable_task
    from unipus_helper.workbench_controller import WorkbenchController

    # 1. Talk with AI 可被勾选，且不被误标为“需手动对话”
    talk_task = {"l1_title": "Talk with AI", "is_compulsory": False, "is_scored": True, "status": "todo"}
    assert selectable_task(talk_task, exclude_ungraded=False) is True

    with patch.object(threading.Thread, "start"):
        wb = WorkbenchController()
    wb._tasks = [dict(talk_task, id="task-0")]
    snap = wb.snapshot()
    assert snap["tasks"][0]["manual_conversation"] is False
    assert wb._can_retry_after_verification({
        "_catalog_matched": True, "_record_groups": [{"kind": "text", "required": True, "progress": 0}]
    }) is True
    assert wb._can_retry_after_verification({
        "_catalog_matched": True, "_record_groups": [{"kind": "discussion", "required": True, "progress": 0}]
    }) is True

    # 2. discussion_group 分类、平台进度判定与低分客观题重做
    assert uah.PublishQuestionParser.classify_group("discussion_group") == "discussion"
    solver = uah.AISolver.__new__(uah.AISolver)
    solver._publish_scope_url = "https://ucontent.unipus.cn/course-v3:unit4"
    solver._publish_record_route_matches = lambda url: True
    solver.publish_parser = SimpleNamespace(group_submitted=lambda g: False)
    solver._current_directory_task = {
        "_record_matched": True,
        "_record_groups": [{"kind": "discussion", "required": True, "progress": 0}],
    }
    assert solver._publish_discussion_already_done(object()) is False
    solver._current_directory_task["_record_groups"][0]["progress"] = 100
    assert solver._publish_discussion_already_done(object()) is True

    solver._current_directory_task = {
        "_record_groups": [{"kind": "task", "scored": True, "score": 75.0, "progress": 100}]
    }
    obj_group = {"type": "multi_choice_group", "kind": "choice", "element": object()}
    disc_group = {"type": "discussion_group", "kind": "discussion", "element": object()}
    assert solver._publish_unrecorded_objective_group([obj_group, disc_group]) is obj_group

    # 3. 服务端已达标任务快跳（兼容新版 group 记录与旧版黄皮书空 group 叶子记录）
    assert solver._is_task_fully_satisfied_on_server({
        "_directory_url": "https://ucloud.unipus.cn/app/cmgt/resource-detail/1",
        "status": "done", "_record_matched": True,
        "_record_groups": [{"kind": "video", "required": True, "progress": 100, "scored": True, "score": 87.5}],
    }) is True
    assert solver._is_task_fully_satisfied_on_server({
        "_directory_url": "https://ucloud.unipus.cn/app/cmgt/resource-detail/1",
        "status": "done", "_record_matched": True, "is_scored": True, "score": 100.0, "progress": 100,
        "_record_groups": [],
    }) is True
    assert solver._is_task_fully_satisfied_on_server({
        "_directory_url": "https://ucloud.unipus.cn/app/cmgt/resource-detail/1",
        "status": "done", "_record_matched": True, "is_scored": True, "score": 75.0, "progress": 100,
        "_record_groups": [],
    }) is False
    print("[PASS] All-tasks completion, discussion, objective-reopen, and fast-skip checks passed")


def check_setup_logging_flushes_and_handles_none_stdout() -> None:
    import UnipusAI_Helper as uah

    test_logger = logging.getLogger("UCampusBot")
    orig_handlers = list(test_logger.handlers)
    orig_stdout = sys.stdout
    tmp_base = Path(tempfile.mkdtemp(prefix="uc_log_test_"))
    try:
        test_logger.handlers.clear()
        sys.stdout = None
        with patch.object(uah, "BASE_DIR", str(tmp_base)):
            ret_logger = uah.setup_logging()
            assert ret_logger is test_logger
            ret_logger.info("flush-check-under-pythonw")
            log_files = sorted((tmp_base / "logs").glob("ucampus_*.log"))
            assert len(log_files) == 1
            # 不关闭 handler 直接读磁盘文件，确认已即时 flush
            disk_text = log_files[0].read_text(encoding="utf-8")
            assert "flush-check-under-pythonw" in disk_text
    finally:
        for h in list(test_logger.handlers):
            try:
                h.close()
            except Exception:
                pass
        test_logger.handlers[:] = orig_handlers
        sys.stdout = orig_stdout
        if (tmp_base / "logs").is_dir():
            for child in (tmp_base / "logs").glob("*"):
                child.unlink(missing_ok=True)
            (tmp_base / "logs").rmdir()
        if tmp_base.is_dir():
            tmp_base.rmdir()
    print("[PASS] setup_logging flushes immediately and safely handles sys.stdout=None")


def check_ucontent_ai_spoken_sdk_and_no_header_false_positive() -> None:
    import UnipusAI_Helper as uah

    def _make_solver():
        s = uah.AISolver.__new__(uah.AISolver)
        s.stop_requested = threading.Event()
        s._publish_processed_groups = set()
        s._current_directory_task = {"l1_title": "Talk with AI 1"}
        s._publish_scope = None
        s._get_transcriber = lambda: None
        s.ai_client = SimpleNamespace(
            ask=lambda prompt, **kw: '[{"ai": "What brings you here?", "user": "I would like to practice booking a hotel room for my trip next month."}]'
        )
        s.publish_executor = SimpleNamespace(
            RECORD_MAX_SECONDS=90,
            RECORD_LEAD_PAD=0.5,
            _tts=lambda: SimpleNamespace(
                synthesize=lambda text, max_sec: ("mp3", b"ID3-fake-cloned-audio-bytes"),
                last_error="",
            ),
            _speech_audio=lambda text, idx: b"ID3-fake-cloned-audio-bytes",
            _publish_submit_diagnostic=lambda root: "no-controls",
        )
        return s

    # 1. 不支持 PC 端提示页 + 仅标题DOM时，绝不误点标题伪报完成
    class FakeUnsupportedDriver:
        def __init__(self, submit_pass):
            self.submit_pass = submit_pass
            self.submitted_payloads = []
            self.scripts = []

        def set_script_timeout(self, t):
            pass

        def execute_async_script(self, script, *args):
            if "hasUnsupportedNotice" in script:
                return {
                    "found": True,
                    "hasUnsupportedNotice": True,
                    "courseId": "course-v1:test",
                    "groupId": "u5g1",
                    "allIds": ["q_ai_1"],
                    "alreadyPassed": False,
                    "aiQuestions": [{
                        "quesId": "q_ai_1", "title": "Talk with AI 1", "role": "Traveler",
                        "replyType": "ai-spoken", "subQuesNum": 0, "direction": "Role-play hotel check-in",
                    }],
                }
            if "uploader.create" in script:
                self.submitted_payloads = list(args)
                if self.submit_pass:
                    return {
                        "ok": True, "passed": True, "targetSubmitQid": "q_ai_1",
                        "uploadedSummary": [{"quesId": "q_ai_1", "audioUrl": "https://cdn.example.com/1.mp3", "turns": 1, "preview": "I would like"}],
                    }
                return {"ok": False, "passed": False, "error": "server_rejected"}
            return {"ok": False}

        def execute_script(self, script, *args):
            self.scripts.append(script)
            return None

    solver_ok = _make_solver()
    solver_ok.driver = FakeUnsupportedDriver(submit_pass=True)
    with patch.object(threading.Event, "wait", return_value=False):
        assert solver_ok._handle_ai_oral_conversation(None, is_publish=False, topic_hint="Talk with AI 1") is True
    assert len(solver_ok.driver.submitted_payloads) == 3
    assert solver_ok.driver.submitted_payloads[0] == "u5g1"
    assert solver_ok.driver.scripts == []  # 直接通过 SDK 完成，未触碰任何可疑标题点击

    solver_fail = _make_solver()
    solver_fail.driver = FakeUnsupportedDriver(submit_pass=False)
    assert solver_fail._handle_ai_oral_conversation(None, is_publish=False, topic_hint="Talk with AI 1") is False
    print("[PASS] ucontent AISpoken SDK submission (pass/fail) & header-click false-positive prevention passed")


def check_ipublish_jingdukewen_spacer_and_nested_discussion() -> None:
    import UnipusAI_Helper as uah
    from contextlib import contextmanager

    solver = uah.AISolver.__new__(uah.AISolver)
    solver.stop_requested = threading.Event()
    solver._publish_processed_groups = set()
    solver._current_directory_task = {
        "_record_matched": True,
        "_record_groups": [{"kind": "discussion", "required": True, "progress": 0}],
    }
    solver._publish_scope = SimpleNamespace(title="Unit 4 Task")
    solver.ai_client = SimpleNamespace(
        ask=lambda prompt, **kw: "Digital preservation of the Mogao Grottoes allows scholars worldwide to study ancient murals without exposing delicate pigments to humidity."
    )
    solver.publish_parser = SimpleNamespace(
        group_direction=lambda g: "Discuss digital heritage.",
        _answer_textareas=lambda root: [],
        group_submitted=lambda g: False,
    )
    solver.publish_executor = SimpleNamespace(
        find_submit_button=lambda ctx: None,
        _fill_text_input_verified=lambda inp, val: True,
        _dismiss_publish_confirm_modal=lambda: None,
        rejection_message=lambda: "",
        _publish_submit_diagnostic=lambda ctx: "ok",
    )

    # 1. jingdukewen + spacer scroll
    marker_el = object()
    rg_el = object()
    read_el = object()
    executed_js = []
    clicked_els = []

    class FakePublishDriver:
        def __init__(self):
            self.frames = []
            self.parent_switches = 0

        class _Switch:
            def __init__(self, outer):
                self.outer = outer

            def frame(self, f):
                self.outer.frames.append(f)

            def parent_frame(self):
                self.outer.parent_switches += 1

        @property
        def switch_to(self):
            return FakePublishDriver._Switch(self)

        def execute_script(self, script, *args):
            executed_js.append(script)
            if "jingdukewen" in script and "getBoundingClientRect" in script:
                return marker_el
            if "window.finishNodeStudy" in script:
                return "anchor_disc_1"
            if "const g = arguments[0];" in script and "querySelectorAll('iframe')" in script:
                return "nested_iframe_el"
            if "我的评论" in script:
                # 嵌套 iframe 内已有历史本人评论
                return len(self.frames) > 0
            return None

    solver.driver = FakePublishDriver()

    @contextmanager
    def fake_scan(selector, fallback_selector=""):
        if "rich_text_read_group" in selector:
            yield [rg_el]
        else:
            yield [read_el]

    solver._publish_scan_nodes = fake_scan
    with patch.object(uah.WebDriverHelper, "safe_click", side_effect=lambda d, el: clicked_els.append(el) or True):
        with patch.object(threading.Event, "wait", return_value=False):
            triggered = solver._publish_trigger_jingdukewen()
            scrolled = solver._publish_scroll_readable([read_el])
            disc_res = solver._publish_handle_discussion_group(object(), "disc_key", lambda: object())

    assert triggered == 1 and marker_el in clicked_els
    assert scrolled == 1
    assert any("__uc_study_track_spacer__" in s and "appendChild" in s for s in executed_js)
    assert any("__uc_study_track_spacer__" in s and "removeChild" in s for s in executed_js)
    assert solver.driver.frames == ["nested_iframe_el"]
    assert solver.driver.parent_switches == 1
    assert any("window.finishNodeStudy" in s for s in executed_js)
    assert disc_res == "submitted" and "disc_key" in solver._publish_processed_groups
    print("[PASS] ipublish jingdukewen click, viewport-exit spacer scroll, and nested discussion iframe passed")


def check_unit6_missing_read_dwell_and_writing_redo() -> None:
    """回归：非可点击缺失阅读项必须走完整停留+离场上报，且 Writing skill 含 evaluation_group 时低分可重做。"""
    import UnipusAI_Helper as uah
    from contextlib import contextmanager

    solver = uah.AISolver.__new__(uah.AISolver)
    solver.stop_requested = threading.Event()
    solver._publish_scope = SimpleNamespace(document_url="https://ipub.unipus.cn/course/u6")
    solver._publish_scope_url = "https://ipub.unipus.cn/course/u6"
    solver._publish_record_route_matches = lambda url: True

    # 1. Writing skill (84 分 < 85 分) 与 3 个 evaluation_group 共存时，仍能锁定 writing_group 重做提分
    solver._current_directory_task = {
        "_record_groups": [{"kind": "task", "scored": True, "progress": 100, "score": 84}],
    }
    wg = {"type": "writing_group", "kind": "text", "element": object()}
    evals = [{"type": "evaluation_group", "kind": "choice", "element": object()} for _ in range(3)]
    assert solver._publish_unrecorded_objective_group([wg, *evals]) is wg

    # 2. _publish_open_missing_read_items 遇到 clickable=False 的段落/折叠块时，调用 _publish_scroll_record_list(premarked=True)
    scroll_calls = []

    class FakeDriver:
        window_handles = ["h1"]
        current_window_handle = "h1"

        def execute_script(self, script, *args):
            if "readBlock.setAttribute" in script:
                needles = args[0]
                if any("align" in n for n in needles):
                    return {
                        "el": object(),
                        "clickEl": None,
                        "readAnchor": "anc_vocab_align",
                        "tag": "DIV",
                        "href": "",
                        "nodeType": "collapsible-content",
                    }
                return {
                    "el": object(),
                    "clickEl": None,
                    "readAnchor": "",
                    "tag": "P",
                    "href": "",
                    "nodeType": "base-paragraph",
                }
            return None

    solver.driver = FakeDriver()
    solver._publish_scroll_record_list = lambda anchor, premarked=False: scroll_calls.append((anchor, premarked)) or True

    @contextmanager
    def fake_ctx(driver):
        yield SimpleNamespace(entered=True)

    with patch.object(uah, "PublishFrameContext", side_effect=fake_ctx):
        handled = solver._publish_open_missing_read_items([
            "A feature article is a non-fiction piece",
            "New words align /@9laIn/ vt. 1 (~ with)",
        ])
    assert handled == {
        "A feature article is a non-fiction piece",
        "New words align /@9laIn/ vt. 1 (~ with)",
    }
    assert scroll_calls == [("", True), ("anc_vocab_align", True)]

    # 3. _publish_scroll_record_list 对已标记 data-uc-read-done 的元素直接跳过，避免重复停留
    solver._publish_scroll_record_list = uah.AISolver._publish_scroll_record_list.__get__(solver)
    solver.publish_executor = SimpleNamespace(dismiss_rules_popup=lambda: False)
    solver._publish_read_target_info = lambda key, premarked=False: {
        "key": "anc_vocab_align",
        "tag": "DIV",
        "type": "collapsible-block",
        "chars": 3787,
        "height": 800,
        "done": True,
    }
    assert solver._publish_scroll_record_list("anc_vocab_align", premarked=True) is True

    # 4. 平台目录「已锁定」任务必须识别为 locked、禁止自动勾选，且批处理前置跳过不触发连续出错熔断
    from unipus_helper.course_catalog import CourseCatalogMixin
    from unipus_helper.task_grading import selectable_task

    assert CourseCatalogMixin._status_key("已锁定") == "locked"
    assert CourseCatalogMixin._status_key("暂未开放") == "locked"
    locked_task = {"l1_title": "Key facts about China", "status": "locked", "status_text": "已锁定", "is_scored": False}
    assert selectable_task(locked_task, exclude_ungraded=False) is False
    assert selectable_task({"l1_title": "Activity 1", "status": "todo", "is_scored": True}, exclude_ungraded=True) is True

    click_called = []
    solver.ai_client = SimpleNamespace(force_reset=lambda *a, **kw: None)
    solver.processed_hashes = set()
    solver._is_task_fully_satisfied_on_server = lambda t: False
    solver._process_selected_tab = lambda *a, **kw: click_called.append(a) or "error"
    solver.driver = SimpleNamespace(current_url="https://ucloud.unipus.cn/app/cmgt/resource-detail/20001291674")
    solver.process_selected_tabs([dict(locked_task) for _ in range(5)])
    assert click_called == [], "Locked tasks must be skipped before clicking"
    assert solver._aborted_by_errors is False

    # 5. 音频转写失败返回空字符串时绝不能污染缓存，二次重试必须重新转写主音频
    attempts = []

    class FlakyTranscriber:
        def transcribe(self, url, language="en", predownloaded_path=None):
            attempts.append(url)
            if len(attempts) == 1:
                return ""
            return "Main listening passage transcript about AI education."

    added_transcripts = []
    solver._audio_transcript_cache = {}
    solver._processed_audio_tabs = set()
    solver._section_transcript_cache = {}
    solver._current_section_key = ("u6", "listening")
    solver._has_video_on_page = lambda: False
    solver._has_audio_on_page = lambda: True
    solver._extract_audio_urls_from_page = lambda: ["https://cdn.example.com/main.mp3"]
    solver.video_handler = SimpleNamespace(transcriber=FlakyTranscriber())
    solver.ai_client = SimpleNamespace(
        force_reset=lambda *a, **kw: None,
        add_audio_transcript_if_new=lambda text: added_transcripts.append(text) or True,
    )
    with patch.object(uah, "find_record_buttons", return_value=[]):
        with patch.object(uah.AudioStrategy, "is_audio_only_page", return_value=False):
            solver._preprocess_audio_if_needed("Exercise 1", 0, 0, skip_transcription=False)
            assert "https://cdn.example.com/main.mp3" not in solver._audio_transcript_cache
            assert "https://cdn.example.com/main.mp3" not in solver._processed_audio_tabs
            assert added_transcripts == []
            solver._preprocess_audio_if_needed("Exercise 1", 0, 0, skip_transcription=False)
            assert len(attempts) == 2
            assert solver._audio_transcript_cache["https://cdn.example.com/main.mp3"].startswith("Main listening")
            assert len(added_transcripts) == 1

    # 6. 旧版 ucontent 纯阅读页会关闭学习时间弹窗并滚动停留
    dialog_closed = []
    js_calls = []
    solver.executor = SimpleNamespace(_handle_confirm_dialog=lambda timeout=1.5: dialog_closed.append(timeout))
    solver.driver = SimpleNamespace(execute_script=lambda script, *a: js_calls.append(script) or True)
    with patch.object(threading.Event, "wait", return_value=False):
        assert solver._handle_legacy_reading_page(dwell_seconds=0.1) is True
    assert dialog_closed == [1.5]
    assert len(js_calls) == 2

    # 7. 提交确认弹窗优先级：confirm 按钮必须在 .know-box .iKnow 引导提示之前，且引导提示受 ucOnboardingTries 防死循环保护
    import inspect
    dialog_src = inspect.getsource(uah.AISolver._handle_confirm_dialog_detail)
    assert "knownConfirmSelectors" in dialog_src and "onboardingSelectors" in dialog_src
    assert "ucOnboardingTries" in dialog_src
    assert dialog_src.index("globalConfirmTexts.has(text)") < dialog_src.index("for (const sel of onboardingSelectors)")

    # 8. _wait_for_submit_complete 行为验证：
    # (a) 点击「确定」后页面已出现重做按钮（返回修改）且提交按钮消失时，立刻返回 True，不重复狂点残留确定弹窗
    confirm_calls = []
    solver._handle_confirm_dialog_detail = lambda: confirm_calls.append(1) or {"clicked": "确定", "kind": "confirm", "message": ""}
    solver._get_submit_button_state = lambda: "gone"
    solver._read_task_score = lambda: None
    solver._has_redo_button = lambda: True
    solver._read_answer_analysis = lambda: ""
    with patch.object(threading.Event, "wait", return_value=False):
        assert solver._wait_for_submit_complete(timeout=5) is True
    assert len(confirm_calls) == 1

    # (b) 首次点击提交被「我知道了」遮罩吃掉后，关窗且提交按钮仍 active 时自动补点一次 submit()
    resubmits = []
    seq = iter([
        {"clicked": "我知道了", "kind": "onboarding", "message": "本单元学习时间"},
        {"clicked": "", "kind": "", "message": ""},
        {"clicked": "确定", "kind": "confirm", "message": ""},
    ])
    solver._handle_confirm_dialog_detail = lambda: next(seq, {"clicked": "", "kind": "", "message": ""})
    solver._get_submit_button_state = lambda: "gone" if resubmits else "active"
    solver._has_redo_button = lambda: bool(resubmits)
    solver.executor = SimpleNamespace(submit=lambda: resubmits.append(1) or True)
    clock = iter([0.0, 0.5, 2.0, 2.5, 3.0, 3.5])
    with patch.object(uah.time, "time", side_effect=lambda: next(clock, 4.0)):
        with patch.object(threading.Event, "wait", return_value=False):
            assert solver._wait_for_submit_complete(timeout=10) is True
    assert len(resubmits) == 1

    print("[PASS] Unit 6 non-clickable read dwell, Writing redo, locked guard, audio cache, legacy reading & confirm priority passed")


def main() -> int:
    from unipus_helper.meta import APP_VERSION

    check_py_compile()
    check_metadata_and_branding()
    check_qml_zero_warnings_and_preview()
    check_core_regressions()
    check_legacy_submission_receipt()
    check_stopped_batch_verification()
    check_startup_diagnostics()
    check_startup_driver_cache()
    check_configuration_and_run_log()
    check_all_tasks_completion_fixes()
    check_setup_logging_flushes_and_handles_none_stdout()
    check_ucontent_ai_spoken_sdk_and_no_header_false_positive()
    check_ipublish_jingdukewen_spacer_and_nested_discussion()
    check_unit6_missing_read_dwell_and_writing_redo()
    print(f"=== ALL UniCampusHelper v{APP_VERSION} RELEASE CHECKS PASSED ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
