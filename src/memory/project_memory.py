import json
import logging
import os
import shutil
from datetime import datetime

from src.memory.store import MemoryStore

logger = logging.getLogger(__name__)


def _default_path():
    pkg_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(pkg_dir, "memory", "project.json")


class ProjectMemory(MemoryStore):
    def __init__(self, filepath: str | None = None):
        self._filepath = filepath or _default_path()
        self._data: dict = {}
        self._ensure_file()

    def _ensure_file(self):
        if os.path.exists(self._filepath):
            try:
                with open(self._filepath, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if not isinstance(loaded, dict):
                    raise ValueError("JSON 顶层结构不是对象")
                self._data = loaded
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                backup_path = self._backup_corrupt_file()
                logger.warning(
                    "项目记忆文件损坏，已备份到 %s，将重建空文件", backup_path
                )
                self._data = {}
                self._flush()
        else:
            os.makedirs(os.path.dirname(self._filepath), exist_ok=True)
            self._flush()

    def _backup_corrupt_file(self) -> str:
        """损坏时把原文件复制为带时间戳的备份，返回备份路径。

        备份失败时直接抛错中止初始化，原文件保持不动，避免坏内容被静默覆盖后
        无留存、只剩日志告警。
        """
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = f"{self._filepath}.corrupt-{ts}"
        # 同一秒内多次损坏时追加序号避免互相覆盖
        counter = 1
        while os.path.exists(backup_path):
            backup_path = f"{self._filepath}.corrupt-{ts}-{counter}"
            counter += 1
        try:
            shutil.copy2(self._filepath, backup_path)
        except OSError as e:
            raise OSError(
                f"项目记忆文件损坏但备份失败（{e}），请人工处理原文件: {self._filepath}"
            ) from e
        self._rotate_corrupt_backups()
        return backup_path

    def _rotate_corrupt_backups(self, keep: int = 5) -> None:
        """损坏备份只保留最近 keep 份，超出按文件名排序删除最旧，避免目录噪音无限累积。"""
        dir_path = os.path.dirname(self._filepath)
        prefix = os.path.basename(self._filepath) + ".corrupt-"
        try:
            backups = sorted(n for n in os.listdir(dir_path) if n.startswith(prefix))
        except OSError:
            return
        for old in backups[:-keep]:
            old_path = os.path.join(dir_path, old)
            try:
                os.remove(old_path)
            except OSError:
                logger.warning("删除过期损坏备份失败: %s", old_path)

    def _flush(self):
        os.makedirs(os.path.dirname(self._filepath), exist_ok=True)
        tmp_path = f"{self._filepath}.tmp"
        try:
            # 先写临时文件再原子替换，避免写一半崩溃导致主文件损坏
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2, ensure_ascii=False)
            os.replace(tmp_path, self._filepath)
        finally:
            # 异常或替换失败时清理残留临时文件；清理失败不掩盖原始异常
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    logger.warning("清理临时文件失败: %s", tmp_path)

    def save(self, key: str, value) -> None:
        self._data[key] = value
        self._flush()

    def load(self, key: str):
        return self._data.get(key)

    def list_keys(self) -> list[str]:
        return list(self._data.keys())

    def delete(self, key: str) -> None:
        self._data.pop(key, None)
        self._flush()
