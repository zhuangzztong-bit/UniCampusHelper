"""OpenAI-compatible LLM client with deduplicated context and bounded retries."""
from __future__ import annotations

import base64
import hashlib
import random
import threading
import time
from typing import Any, Dict, List, Optional

from .model_api import (
    MODEL_REQUEST_TIMEOUT,
    MODEL_RETRY_BUDGET,
    describe_model_error,
    make_model_client,
    model_error_retryable,
    model_error_status,
)


class OpenAICompatibleClient:
    """OpenAI兼容 API客户端 - 职责：仅处理API通信"""

    SYSTEM_PROMPT = """你是一个专业的英语教学助手，擅长分析英语题目。
请根据题目要求给出准确答案，注意区分不同题型：
- 词汇匹配题：根据英文选中文，或根据中文选英文
- 选词填空：选择最合适的单词填入
- 阅读理解：基于文章内容作答
- 听力选择题：基于音频转写内容作答
- 视频选择题：基于视频转写内容作答
- 排序题：根据材料出现顺序返回选项字母序列"""

    def __init__(self, config: Any):
        self.config = config
        self.client = make_model_client(config.base_url, config.api_key)
        self.conversation_history: List[Dict] = []
        self.material_messages: List[Dict] = []  # 材料独立保留，不随问答窗口裁剪
        self.current_chapter_id: Optional[str] = None
        self.accumulated_passages: set = set()  # 已累积的原文哈希，防重复

    def start_new_chapter(self, chapter_id: str):
        """开始新章节，记录章节ID（不自动清空历史）"""
        self.current_chapter_id = chapter_id
        print(f" 记录章节: {chapter_id[:50]}")

    def force_reset(self, chapter_id: str):
        """强制清空所有历史，无论章节是否相同"""
        self.conversation_history = []
        self.material_messages = []
        self.current_chapter_id = chapter_id
        self.accumulated_passages = set()
        print(f" 强制重置章节: {chapter_id[:50]}")

    def add_passage_if_new(self, passage: str) -> bool:
        """添加原文（如果是新的），返回是否添加成功"""
        return self._add_context_if_new(passage, "阅读材料", "材料")

    def add_audio_transcript_if_new(self, transcript: str) -> bool:
        """添加音频转写（如果是新的），返回是否添加成功"""
        return self._add_context_if_new(transcript, "听力音频转写", "音频转写")

    def add_video_transcript_if_new(self, transcript: str) -> bool:
        """添加视频转写（如果是新的），返回是否添加成功"""
        return self._add_context_if_new(transcript, "视频转写", "视频转写")

    def _add_context_if_new(self, content: str, label: str, ack_label: str) -> bool:
        """添加可复用上下文，按内容哈希去重"""
        if not content or not content.strip() or (label == '阅读材料' and len(content) < 50):
            return False

        passage_hash = hashlib.md5(content.encode()).hexdigest()[:16]

        if passage_hash in self.accumulated_passages:
            print(f"    {ack_label}已存在，跳过")
            return False

        self.accumulated_passages.add(passage_hash)
        material_index = len(self.accumulated_passages)

        passage_msg = {
            "role": "user",
            "content": f"【{label} {material_index}】\n\n{content}\n\n请理解以上内容，等待后续问题。"
        }
        self.material_messages.append(passage_msg)
        self.material_messages.append({
            "role": "assistant",
            "content": f"我已理解{ack_label} {material_index}。请提出问题。"
        })

        print(f"    新增{ack_label}（{len(content)}字符），当前共{len(self.accumulated_passages)}份上下文")
        return True

    @staticmethod
    def _is_image_unsupported_error(exc: Exception) -> bool:
        text = str(exc).lower()
        if not any(word in text for word in
                   ('image', 'vision', 'multimodal', 'image_url', 'unsupported content')):
            return False
        status = getattr(exc, 'status_code', None)
        if status is None:
            status = getattr(getattr(exc, 'response', None), 'status_code', None)
        return status is None or status in (400, 404, 413, 415, 422)

    def ask(self, prompt: str, retry_count: int = 3, stop_requested: Optional[threading.Event] = None,
            screenshot: Optional[bytes] = None, remember: bool = True,
            require_image: bool = False) -> Optional[str]:
        """Retry recoverable failures within the configured output limit and retry budget."""
        try:
            max_tokens = max(1, int(self.config.max_tokens))
        except (ValueError, TypeError, OverflowError):
            max_tokens = 32768
        deadline = time.monotonic() + MODEL_RETRY_BUDGET
        print(f"当前ai对话历史共{len(self.conversation_history)}条")

        for attempt in range(retry_count):
            if stop_requested is not None and stop_requested.is_set():
                return None
            if time.monotonic() >= deadline:
                break
            ask_prompt = prompt
            if attempt:
                ask_prompt += "\n\n【重要】请直接给出最终答案，不要输出推理过程，不要解释。"
            user_message: Dict[str, Any] = {"role": "user", "content": ask_prompt}
            if screenshot:
                user_message["content"] = [
                    {"type": "text", "text": ask_prompt},
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64," +
                                                       base64.b64encode(screenshot).decode("ascii")}},
                ]
            messages = [
                {"role": "system", "content": self.SYSTEM_PROMPT},
                *getattr(self, "material_messages", []),
                *self.conversation_history,
                user_message,
            ]
            shot = f"，附截图 {len(screenshot) // 1024} KB" if screenshot else ""
            print(f"【请求】{self.config.model}（{len(ask_prompt)} 字{shot}，max_tokens={max_tokens}，"
                  f"第 {attempt + 1}/{retry_count} 次）")
            request_started = time.monotonic()
            try:
                remaining = deadline - request_started
                if remaining <= 0:
                    break
                response = self.client.chat.completions.create(
                    model=self.config.model,
                    messages=messages,
                    temperature=self.config.temperature,
                    max_tokens=max_tokens,
                    timeout=min(MODEL_REQUEST_TIMEOUT, remaining),
                )
                if stop_requested is not None and stop_requested.is_set():
                    return None
                choices = getattr(response, "choices", None)
                if not isinstance(choices, (list, tuple)) or not choices:
                    print("模型未返回有效作答数据，请检查 API 地址和响应格式")
                    return None
                choice = choices[0]
                finish_reason = choice.finish_reason
                answer = (choice.message.content or "").strip()
                elapsed = time.monotonic() - request_started
                print(f"【返回】AI 已返回（耗时 {elapsed:.1f}s，finish_reason={finish_reason}，{len(answer)} 字）")
                usage = getattr(response, "usage", None)
                if usage is not None:
                    print(f"模型用量：输入 {getattr(usage, 'prompt_tokens', 0)} Token，"
                          f"输出 {getattr(usage, 'completion_tokens', 0)} Token")
                if not answer:
                    if finish_reason == "length" and attempt + 1 < retry_count:
                        print("模型耗尽本次输出预算，使用简化问法重试")
                        continue
                    print(f"模型未返回正文（finish_reason={finish_reason}）")
                    return None
                if remember:
                    self.conversation_history.extend((
                        {"role": "user", "content": prompt},
                        {"role": "assistant", "content": answer},
                    ))
                    self.conversation_history = self.conversation_history[-20:]
                print(f"AI回答: {answer}")
                return answer
            except Exception as exc:
                if stop_requested is not None and stop_requested.is_set():
                    return None
                error = describe_model_error(exc)
                if screenshot is not None and self._is_image_unsupported_error(exc):
                    if require_image:
                        print("接口无法识别本题所需图片")
                        return None
                    if attempt + 1 < retry_count:
                        screenshot = None
                        print("接口拒绝图片，使用文本重试")
                        continue
                message = str(exc).lower()
                if (model_error_status(exc) in (400, 422) and max_tokens > 4096
                        and ("max_tokens" in message or "max output" in message)
                        and attempt + 1 < retry_count):
                    max_tokens //= 2
                    print(f"接口拒绝当前输出上限，减半至 {max_tokens} Token 重试")
                    continue
                if not model_error_retryable(exc) or attempt + 1 >= retry_count:
                    print(f"AI调用失败：{error.message}")
                    return None
                delay = (2 ** attempt) + random.random()
                if delay >= deadline - time.monotonic():
                    break
                print(f"AI调用暂时失败：{error.message}，{delay:.1f}s 后重试")
                if stop_requested is not None:
                    if stop_requested.wait(delay):
                        return None
                else:
                    time.sleep(delay)
        print("模型请求已达到重试时限或次数上限")
        return None
