import logging

from src.core.types import ToolCall, Message
from src.llm.provider import ChatResponse

logger = logging.getLogger(__name__)


def _unescape_unicode(s: str, i: int, n: int, chars: list[str]) -> int:
    """解析 \\uXXXX，返回推进后的索引。

    无效十六进制（非 4 位十六进制）与孤立代理按字面量保留（含反斜杠）；
    高代理项 \\uD800-\\uDBFF 后紧跟低代理项 \\uDC00-\\uDFFF 时组合为单个码点，
    避免产出孤立 surrogate 导致后续 UTF-8 写出时报 UnicodeEncodeError。
    """
    hex4 = s[i + 2:i + 6]
    try:
        code = int(hex4, 16)
    except ValueError:
        chars.append('\\')
        chars.append('u')
        return i + 2
    if 0xD800 <= code <= 0xDBFF:
        # 高代理项：检查后面是否紧跟合法的低代理项
        if i + 12 <= n and s[i + 6:i + 8] == '\\u':
            try:
                low = int(s[i + 8:i + 12], 16)
            except ValueError:
                low = -1
            if 0xDC00 <= low <= 0xDFFF:
                chars.append(chr(0x10000 + (code - 0xD800) * 0x400 + (low - 0xDC00)))
                return i + 12
        chars.append('\\')
        chars.append('u')
        chars.append(hex4)
        return i + 6
    if 0xDC00 <= code <= 0xDFFF:
        # 孤立低代理：按字面量保留
        chars.append('\\')
        chars.append('u')
        chars.append(hex4)
        return i + 6
    chars.append(chr(code))
    return i + 6


def unescape_json_string(s: str) -> str:
    """手写 JSON 字符串转义解析，替代 unicode_escape。

    unicode_escape 会按字节解码 \\uXXXX，导致 UTF-8 中文被逐字节拆解成 mojibake
    （且可能抛 UnicodeEncodeError）。这里只处理 JSON 规定的转义：\\\\ \\" \\/ \\b \\f
    \\n \\r \\t 与 \\uXXXX（int(hex, 16) + chr），其余字符原样保留，不破坏中文字节。
    无效 \\u（非 4 位十六进制）与截断输入保留反斜杠原样输出；\\uXXXX 中的代理对
    （\\uD800-\\uDBFF 后跟 \\uDC00-\\uDFFF）组合为单个码点，孤立代理保留字面量，
    避免产出孤立 surrogate。
    """
    chars = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch != '\\' or i + 1 >= n:
            chars.append(ch)
            i += 1
            continue
        nxt = s[i + 1]
        if nxt in '\\"/':
            chars.append(nxt)
            i += 2
        elif nxt == 'b':
            chars.append('\b')
            i += 2
        elif nxt == 'f':
            chars.append('\f')
            i += 2
        elif nxt == 'n':
            chars.append('\n')
            i += 2
        elif nxt == 'r':
            chars.append('\r')
            i += 2
        elif nxt == 't':
            chars.append('\t')
            i += 2
        elif nxt == 'u' and i + 6 <= n:
            i = _unescape_unicode(s, i, n, chars)
        else:
            # 未知转义（含被截断的 \uXXXX）：连反斜杠一起原样保留，避免丢字符
            chars.append('\\')
            chars.append(nxt)
            i += 2
    return "".join(chars)


class ActionParser:
    def parse(self, response: ChatResponse) -> ToolCall | Message:
        if response.tool_calls and len(response.tool_calls) > 0:
            if response.content:
                logger.warning(
                    "响应同时包含工具调用与文本内容，文本被丢弃（返回结构无法携带）：%s",
                    response.content[:200],
                )
            return response.tool_calls[0]
        return Message(role="assistant", content=response.content)