"""Vocabulary page English-Chinese store and fuzzy lookup helpers."""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

CJK_CHAR_PATTERN = re.compile(r'[\u4e00-\u9fff]')


def _normalize_vocab_key(text: str) -> str:
    """中文释义归一化：去括注、去标点、去空格，降低对照表命中难度。"""
    value = (text or '').strip()
    value = re.sub(r'[（(].*?[)）]', '', value)
    value = re.sub(r'[\s，,。.；;、:：!！?？\'"“”‘’…—-]+', '', value)
    return value.lower()


def _similarity(left: str, right: str) -> float:
    """两个归一化中文串的相似度（0-1），用于兜住「老年大学/老年大学校」这类变体。"""
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    common = len(set(left) & set(right))
    base = max(len(set(left)), len(set(right))) or 1
    return common / base * 0.9


class VocabularyStore:
    """Vocabulary 页的中英对照缓存。

    Exercise 1 的填空题就是把 Vocabulary 里的词按中文提示还原成英文，让模型
    自由发挥时经常写错搭配（例如把「老年大学」译成 the elderly university）。
    这里把页面上的对照表收下来：能直接命中的空完全不问模型，命不中的则把整张
    对照表塞进提示词，要求模型优先使用已有译法。
    """

    MAX_PAIRS = 80

    def __init__(self):
        self.pairs: Dict[str, str] = {}       # 归一化中文 → 英文
        self.rows: List[Tuple[str, str]] = []  # (英文, 中文) 按页面出现顺序

    def __len__(self) -> int:
        return len(self.rows)

    def add_rows(self, rows) -> int:
        """批量写入 [(en, zh)] 或 [{'en':..,'zh':..}]，返回新增条数。"""
        added = 0
        for row in rows or []:
            if isinstance(row, dict):
                en, zh = row.get('en') or row.get('english'), row.get('zh') or row.get('chinese')
            elif isinstance(row, (list, tuple)) and len(row) >= 2:
                en, zh = row[0], row[1]
            else:
                continue
            if self.add(en, zh):
                added += 1
        return added

    def add(self, en: str, zh: str) -> bool:
        en = re.sub(r'\s+', ' ', (en or '')).strip(' .;:-')
        # 原声 <audio> 的 name 参数常带 .wav/.mp3 后缀，不是词本身
        en = re.sub(r'\.(wav|mp3|m4a|ogg|flac)$', '', en, flags=re.I).strip()
        zh = re.sub(r'\s+', ' ', (zh or '')).strip(' .;:-')
        if not en or not zh:
            return False
        if not re.search(r'[A-Za-z]{2}', en) or not CJK_CHAR_PATTERN.search(zh):
            return False
        if len(en) > 80 or len(zh) > 40:
            return False
        key = _normalize_vocab_key(zh)
        if not key:
            return False
        if self.pairs.get(key, '').lower() == en.lower():
            return False
        if key not in self.pairs and len(self.rows) >= self.MAX_PAIRS:
            return False
        self.pairs[key] = en
        self.rows = [row for row in self.rows if _normalize_vocab_key(row[1]) != key]
        self.rows.append((en, zh))
        return True

    def lookup(self, hint: str) -> Optional[str]:
        """按中文提示找英文原词：先精确、再包含、最后模糊匹配。"""
        key = _normalize_vocab_key(hint)
        if not key:
            return None
        if key in self.pairs:
            return self.pairs[key]

        for candidate, en in self.pairs.items():
            if not candidate:
                continue
            if len(key) >= 2 and (key in candidate or candidate in key):
                return en

        best, best_score = None, 0.0
        for candidate, en in self.pairs.items():
            score = _similarity(key, candidate)
            if score > best_score:
                best, best_score = en, score
        return best if best_score >= 0.84 else None

    def prompt_lines(self, limit: int = 40) -> List[str]:
        lines = []
        for en, zh in self.rows[:limit]:
            lines.append(f"     {zh} = {en}")
        return lines

    def clear(self):
        self.pairs.clear()
        self.rows.clear()
