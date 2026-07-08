import os
from flask import Flask, request, jsonify

from src.core.config import load_config
from src.cli.app import get_api_key, set_api_key, create_agent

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
    const resp = await fetch('/api/chat', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({message: text})
    });
    const data = await resp.json();
    if (resp.ok) {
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
  const r = await fetch('/api/config');
  const d = await r.json();
  if (d.configured) {
    const change = confirm('API Key 已配置。是否重新设置？');
    if (!change) return;
  }
  const key = prompt(d.configured ? '输入新的 API Key：' : 'API Key 未配置。输入你的 DeepSeek API Key：');
  if (!key) return;
  const resp = await fetch('/api/config', {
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
  const r = await fetch('/api/memory');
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
  await fetch('/api/stop', {method: 'POST'});
  addMsg('会话已清空', 'bot');
}
</script>
</body>
</html>"""


def create_app(workspace: str | None = None, config_path: str = "config.yaml") -> Flask:
    app = Flask(__name__)
    app.config["WORKSPACE"] = workspace or os.getcwd()

    _agent_holder = {"agent": None, "api_key": None}

    def _get_agent():
        if _agent_holder["agent"] is None:
            api_key = get_api_key() or os.environ.get("MY_AGENT_API_KEY")
            if not api_key:
                return None, None
            try:
                config = load_config(_resolve_config_path(config_path))
                _agent_holder["agent"] = create_agent(config, api_key)
                _agent_holder["api_key"] = api_key
            except Exception:
                return None, None
        return _agent_holder["agent"], _agent_holder["api_key"]

    @app.route("/")
    def index():
        return INDEX_HTML

    @app.route("/health")
    def health():
        return jsonify({"status": "ok"})

    @app.route("/api/config", methods=["GET", "POST"])
    def config_route():
        if request.method == "GET":
            key = get_api_key()
            return jsonify({"configured": bool(key)})
        data = request.get_json(force=True, silent=True) or {}
        key = data.get("api_key", "")
        if not key:
            return jsonify({"error": "api_key is required"}), 400
        set_api_key(key)
        _agent_holder["agent"] = None
        return jsonify({"configured": True})

    @app.route("/api/memory", methods=["GET"])
    def memory_route():
        agent, _ = _get_agent()
        if agent is None:
            return jsonify({"items": {}})
        pm = agent.project_memory
        keys = pm.list_keys()
        items = {k: pm.load(k) for k in keys}
        return jsonify({"items": items})

    @app.route("/api/memory/clear", methods=["POST"])
    def memory_clear_route():
        agent, _ = _get_agent()
        if agent is not None:
            pm = agent.project_memory
            for k in pm.list_keys():
                pm.delete(k)
        return jsonify({"status": "cleared"})

    @app.route("/api/stop", methods=["POST"])
    def stop_route():
        agent, _ = _get_agent()
        if agent is not None and hasattr(agent, "_session"):
            agent._session.save("history", [])
        _agent_holder["agent"] = None
        return jsonify({"status": "stopped"})

    @app.route("/api/chat", methods=["POST"])
    def chat_route():
        data = request.get_json(force=True, silent=True) or {}
        message = (data.get("message") or "").strip()
        if not message:
            return jsonify({"error": "message is required"}), 400

        agent, api_key = _get_agent()
        if agent is None:
            return jsonify({"error": "API key 未配置，请先设置 API key"}), 400

        progress = []

        def on_progress(msg):
            progress.append(msg)

        try:
            result = agent.run(message, on_progress=on_progress)
        except Exception as e:
            return jsonify({"error": str(e)}), 500

        return jsonify({"result": result, "progress": progress})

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
    app = create_app()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
