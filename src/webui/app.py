import logging
import os
import secrets
import sys
from urllib.parse import urlparse
from flask import Flask, request, jsonify

from src.core.config import load_config
from src.cli.app import get_api_key, set_api_key, create_agent

logger = logging.getLogger(__name__)

# 本机回环地址集合：监听这些地址时才允许自动生成 token 并打印到终端
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


def _normalize_netloc(host_header: str, scheme: str) -> str:
    """把 host[:port] 归一为小写 hostname + 端口（无显式端口时按 scheme 默认端口：http=80、https=443）。
    用于 Origin 与请求 Host 的等价比较：兼容反向代理 https 转发到 http 后端时两者都无显式端口的场景"""
    parsed = urlparse(f"{scheme}://{host_header}")
    hostname = (parsed.hostname or "").lower()
    port = parsed.port or (443 if scheme == "https" else 80)
    return f"{hostname}:{port}"

INDEX_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Coding Agent Harness</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: system-ui, sans-serif; background: #1e1e2e; color: #cdd6f4; display: flex; flex-direction: column; height: 100vh; }
  header { background: #313244; padding: 12px 20px; display: flex; justify-content: space-between; align-items: center; }
  header h1 { font-size: 18px; }
  .status { font-size: 13px; color: #a6adc8; }
  #chat { flex: 1; overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 8px; }
  .msg { max-width: 80%; padding: 10px 14px; border-radius: 8px; white-space: pre-wrap; word-break: break-word; }
  .user { align-self: flex-end; background: #89b4fa; color: #1e1e2e; }
  .bot { align-self: flex-start; background: #313244; }
  .progress { align-self: flex-start; color: #f9e2af; font-size: 13px; font-family: monospace; }
  .error { color: #f38ba8; }
  #input-bar { background: #313244; padding: 12px 16px; display: flex; gap: 8px; }
  #msg-input { flex: 1; padding: 10px; border: 1px solid #45475a; border-radius: 6px; background: #1e1e2e; color: #cdd6f4; font-size: 14px; }
  button { padding: 10px 18px; border: none; border-radius: 6px; cursor: pointer; font-size: 14px; }
  #send { background: #89b4fa; color: #1e1e2e; }
  #send:disabled { opacity: 0.5; cursor: not-allowed; }
  .toolbar button { background: #45475a; color: #cdd6f4; font-size: 12px; padding: 6px 10px; }
</style>
</head>
<body>
<header>
  <h1>Coding Agent Harness</h1>
  <div class="toolbar">
    <button onclick="loadConfig()">配置</button>
    <button onclick="loadMemory()">记忆</button>
    <button onclick="stopSession()">清空会话</button>
  </div>
</header>
<div id="chat"></div>
<div id="input-bar">
  <input id="msg-input" placeholder="输入消息..." autofocus>
  <button id="send" onclick="sendMessage()">发送</button>
</div>
<script>
const chat = document.getElementById('chat');
const input = document.getElementById('msg-input');
const sendBtn = document.getElementById('send');

// 访问令牌：优先用 localStorage 记住，否则提示输入（自动生成时打印在启动终端，或由 WEBUI_TOKEN 环境变量注入）
let AUTH_TOKEN = localStorage.getItem('webui_token') || '';

function ensureToken() {
  if (!AUTH_TOKEN) {
    AUTH_TOKEN = prompt('请输入访问令牌（启动终端打印或由 WEBUI_TOKEN 环境变量注入）：') || '';
    if (AUTH_TOKEN) localStorage.setItem('webui_token', AUTH_TOKEN);
  }
  return AUTH_TOKEN;
}

async function apiFetch(url, opts = {}) {
  opts.headers = Object.assign({'X-Auth-Token': ensureToken()}, opts.headers || {});
  const resp = await fetch(url, opts);
  if (resp.status === 401) {
    localStorage.removeItem('webui_token');
    AUTH_TOKEN = '';
    ensureToken();
    opts.headers = Object.assign({'X-Auth-Token': AUTH_TOKEN}, opts.headers || {});
    return fetch(url, opts);
  }
  return resp;
}

input.addEventListener('keydown', e => { if (e.key === 'Enter' && !sendBtn.disabled) sendMessage(); });

function addMsg(text, cls) {
  const d = document.createElement('div');
  d.className = 'msg ' + cls;
  d.textContent = text;
  chat.appendChild(d);
  chat.scrollTop = chat.scrollHeight;
}

async function sendMessage() {
  const text = input.value.trim();
  if (!text) return;
  input.value = '';
  sendBtn.disabled = true;
  addMsg(text, 'user');
  try {
    let payload = {message: text};
    const resp = await apiFetch('/api/chat', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload)
    });
    let data = await resp.json();
    // 需要用户确认（如 git push）：弹窗询问后带 confirm 重发同一条消息
    if (resp.ok && data.need_confirm) {
      const ok = confirm(data.confirm_message || '该操作需要确认，是否执行？');
      const retry = await apiFetch('/api/chat', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({message: text, confirm: ok})
      });
      data = await retry.json();
      addMsg((data.progress || []).map(p => '  ' + p).join('\n'), 'progress');
      if (retry.ok) {
        addMsg(data.result, 'bot');
      } else {
        addMsg(data.error || '请求失败', 'bot error');
      }
    } else if (resp.ok) {
      addMsg(data.result, 'bot');
      (data.progress || []).forEach(p => addMsg(p, 'progress'));
    } else {
      addMsg(data.error || '请求失败', 'bot error');
    }
  } catch (e) {
    addMsg('网络错误: ' + e.message, 'bot error');
  }
  sendBtn.disabled = false;
  input.focus();
}

async function loadConfig() {
  const r = await apiFetch('/api/config');
  const d = await r.json();
  if (d.configured) {
    const change = confirm('API Key 已配置。是否重新设置？');
    if (!change) return;
  }
  const key = prompt(d.configured ? '输入新的 API Key：' : 'API Key 未配置。输入你的 DeepSeek API Key：');
  if (!key) return;
  const resp = await apiFetch('/api/config', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({api_key: key})
  });
  const result = await resp.json();
  if (resp.ok && result.configured) {
    addMsg('API Key 已设置', 'bot');
  } else {
    addMsg(result.error || '设置失败', 'bot error');
  }
}

async function loadMemory() {
  const r = await apiFetch('/api/memory');
  const d = await r.json();
  const items = d.items || {};
  const keys = Object.keys(items);
  if (keys.length === 0) {
    addMsg('项目记忆为空', 'bot');
  } else {
    let text = '项目记忆：\n';
    keys.forEach(k => { text += `  ${k}: ${items[k]}\n`; });
    addMsg(text, 'bot');
  }
}

async function stopSession() {
  await apiFetch('/api/stop', {method: 'POST'});
  addMsg('会话已清空', 'bot');
}
</script>
</body>
</html>"""


def create_app(workspace: str | None = None, config_path: str = "config.yaml") -> Flask:
    app = Flask(__name__)
    app.config["WORKSPACE"] = workspace or os.getcwd()
    app.config["WEBUI_TOKEN"] = os.environ.get("WEBUI_TOKEN") or secrets.token_urlsafe(32)

    _agent_holder = {"agent": None, "api_key": None, "pending_confirm": None}

    @app.before_request
    def _check_origin():
        """CSRF 防护：仅校验 /api/* 请求的 Origin 头；无 Origin 的请求放行（如测试客户端、同源工具）。
        比较 host + 端口全等（无显式端口时按各自 scheme 默认端口归一，避免 http 80/https 443 的假跨站）。
        反代场景：请求 scheme 优先取 X-Forwarded-Proto，需反代设置该头（Caddy 默认，Nginx 需配置）"""
        if not request.path.startswith("/api/"):
            return None
        origin = request.headers.get("Origin")
        if not origin:
            return None
        parsed_origin = urlparse(origin)
        scheme = request.headers.get("X-Forwarded-Proto") or request.scheme
        origin_key = _normalize_netloc(parsed_origin.netloc, parsed_origin.scheme)
        request_key = _normalize_netloc(request.host, scheme)
        if origin_key != request_key:
            return jsonify({"error": "跨站请求被拒绝"}), 403
        return None

    @app.before_request
    def _require_token():
        """Token 鉴权：除静态页面与健康检查外，所有 /api/* 请求必须携带 X-Auth-Token。
        compare_digest 不支持非 ASCII str（会抛 TypeError），统一先转字节比较"""
        if not request.path.startswith("/api/"):
            return None
        provided = request.headers.get("X-Auth-Token")
        if not provided:
            return jsonify({"error": "未授权: 缺少或错误的 X-Auth-Token"}), 401
        matches = secrets.compare_digest(
            provided.encode("utf-8"), app.config["WEBUI_TOKEN"].encode("utf-8")
        )
        if not matches:
            return jsonify({"error": "未授权: 缺少或错误的 X-Auth-Token"}), 401
        return None

    def _require_json():
        """校验 Content-Type 为 application/json，防止 text/plain 跨站发 JSON 绕过 CSRF"""
        if not request.is_json:
            return jsonify({"error": "Content-Type 必须是 application/json"}), 415
        return None

    def _get_agent():
        """返回 (agent, api_key, create_error)；create_error 为 None 表示正常"""
        if _agent_holder["agent"] is None:
            api_key = get_api_key() or os.environ.get("MY_AGENT_API_KEY")
            if not api_key:
                return None, None, None
            try:
                config = load_config(_resolve_config_path(config_path))
                _agent_holder["agent"] = create_agent(config, api_key)
                _agent_holder["api_key"] = api_key
            except Exception as e:
                logger.error("agent 创建失败（API key 已配置）", exc_info=True)
                return None, None, str(e)
        return _agent_holder["agent"], _agent_holder["api_key"], None

    @app.route("/")
    def index():
        return INDEX_HTML

    @app.after_request
    def _set_security_headers(resp):
        """安全响应头：CSP 限制资源来源（前端有内联 script/style/onclick，需放行 unsafe-inline 以免破坏功能）；
        X-Frame-Options 防点击劫持。用 setdefault 避免覆盖已有头"""
        resp.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'",
        )
        resp.headers.setdefault("X-Frame-Options", "DENY")
        return resp

    @app.route("/health")
    def health():
        return jsonify({"status": "ok"})

    @app.route("/api/config", methods=["GET", "POST"])
    def config_route():
        if request.method == "GET":
            key = get_api_key()
            return jsonify({"configured": bool(key)})
        content_error = _require_json()
        if content_error is not None:
            return content_error
        data = request.get_json(silent=True) or {}
        key = data.get("api_key", "")
        if not key:
            return jsonify({"error": "api_key is required"}), 400
        try:
            set_api_key(key)
        except Exception as e:
            logger.warning("WebUI 保存 API key 失败：%s", e)
            return jsonify({"error": f"API key 保存失败: {e}"}), 500
        _agent_holder["agent"] = None
        return jsonify({"configured": True})

    @app.route("/api/memory", methods=["GET"])
    def memory_route():
        agent, _, create_error = _get_agent()
        if agent is None:
            if create_error:
                return jsonify({"error": f"Agent 创建失败: {create_error}"}), 500
            return jsonify({"items": {}})
        pm = agent.project_memory
        keys = pm.list_keys()
        items = {k: pm.load(k) for k in keys}
        return jsonify({"items": items})

    @app.route("/api/memory/clear", methods=["POST"])
    def memory_clear_route():
        agent, _, create_error = _get_agent()
        if agent is None:
            if create_error:
                return jsonify({"error": f"Agent 创建失败: {create_error}"}), 500
            return jsonify({"status": "cleared"})
        pm = agent.project_memory
        for k in pm.list_keys():
            pm.delete(k)
        return jsonify({"status": "cleared"})

    @app.route("/api/stop", methods=["POST"])
    def stop_route():
        agent, _, create_error = _get_agent()
        if agent is not None:
            agent.stop()
            if hasattr(agent, "_session"):
                agent._session.save("history", [])
        elif create_error:
            return jsonify({"error": f"Agent 创建失败: {create_error}"}), 500
        _agent_holder["agent"] = None
        return jsonify({"status": "stopped"})

    @app.route("/api/chat", methods=["POST"])
    def chat_route():
        content_error = _require_json()
        if content_error is not None:
            return content_error
        data = request.get_json(silent=True) or {}
        message = (data.get("message") or "").strip()
        if not message:
            return jsonify({"error": "message is required"}), 400

        # 两阶段确认：上次响应 need_confirm=true 后，本次请求带 confirm=true 才放行一次。
        # 用 dict.pop 原子完成"读取+清除"，避免并发 confirm=true 请求同时拿到 allow_once（threaded/多 worker 下暴露）
        confirm_flag = data.get("confirm")
        allow_once = confirm_flag is True and _agent_holder.pop("pending_confirm", None) is not None

        agent, api_key, create_error = _get_agent()
        if agent is None:
            if create_error:
                return jsonify({"error": f"Agent 创建失败: {create_error}"}), 500
            return jsonify({"error": "API key 未配置，请先设置 API key"}), 400

        progress = []

        def on_progress(msg):
            progress.append(msg)

        def on_confirm(msg):
            nonlocal allow_once
            if allow_once:
                allow_once = False
                return True
            _agent_holder["pending_confirm"] = msg
            return False

        try:
            result = agent.run(message, on_progress=on_progress, on_confirm=on_confirm)
        except Exception as e:
            return jsonify({"error": str(e)}), 500

        resp = {"result": result, "progress": progress}
        pending = _agent_holder.get("pending_confirm")
        if pending:
            resp["need_confirm"] = True
            resp["confirm_message"] = pending
        return jsonify(resp)

    return app


def _resolve_config_path(path: str) -> str:
    if os.path.isabs(path) and os.path.exists(path):
        return path
    pkg_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    candidate = os.path.join(pkg_dir, path)
    if os.path.exists(candidate):
        return candidate
    return path


def main():
    port = int(os.environ.get("PORT", 5000))
    host = os.environ.get("WEBUI_HOST", "127.0.0.1")
    token_from_env = bool(os.environ.get("WEBUI_TOKEN"))
    if host not in LOOPBACK_HOSTS and not token_from_env:
        # 阻断级：公网/容器监听（非回环）且未设置 WEBUI_TOKEN 时拒绝启动，防止无 token 暴露
        print("错误: 监听非回环地址（公网/容器）时必须设置 WEBUI_TOKEN 环境变量，已拒绝启动", file=sys.stderr)
        sys.exit(1)
    app = create_app()
    token = app.config["WEBUI_TOKEN"]
    if host not in LOOPBACK_HOSTS:
        print("警告: WEBUI_HOST 已暴露到网络，请确认已启用 token 鉴权和反向代理 TLS")
    if token_from_env:
        print("WebUI token 已通过 WEBUI_TOKEN 环境变量注入")
    else:
        print(f"WebUI 访问令牌: {token}（自动生成，仅本机监听，请妥善保管，勿对外公开）")
    app.run(host=host, port=port)


if __name__ == "__main__":
    main()
