"""本地状态存储工具：原子写 JSON、时间解析、归档与备份"""
import json
import os
import shutil
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from msc.m_base import DT_YMD_HMS


def parse_datetime(value) -> datetime | None:
    """解析常见时间字符串，无法解析返回 None"""
    if not value:
        return None
    text = str(value).strip()
    for fmt in (DT_YMD_HMS, '%Y-%m-%d %H:%M', '%Y/%m/%d %H:%M:%S'):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def is_older_than_days(value, days: int, now: datetime | None = None) -> bool:
    """判断时间是否已超过指定天数；无法解析时返回 False（保守不清理）"""
    dt = parse_datetime(value)
    if dt is None:
        return False
    return (now or datetime.now()) - dt >= timedelta(days=days)


def read_json(path: Path | str, default=None):
    """读取 JSON 文件；文件不存在时返回 default"""
    path = Path(path)
    if not path.is_file():
        return default
    with path.open('r', encoding='utf-8') as f:
        return json.load(f)


def write_json_atomic(path: Path | str, data, indent: int = 2):
    """原子写入 JSON：先写同目录临时文件并 fsync，再 os.replace 替换目标文件"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f'.{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp')
    try:
        with tmp_path.open('w', encoding='utf-8', newline='\n') as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def archive_records(path: Path | str, records: list[dict]) -> Path | None:
    """把记录逐行追加到 JSONL 归档文件，返回归档路径；没有记录时返回 None"""
    if not records:
        return None
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + '\n')
    return path


def backup_files(paths) -> list[Path]:
    """把现有数据文件备份为 <文件名>.bak（先写临时文件再替换）"""
    backups = []
    for path in paths:
        path = Path(path)
        if not path.exists():
            continue
        backup_path = path.with_name(f'{path.name}.bak')
        tmp_path = path.with_name(f'.{backup_path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp')
        shutil.copy2(path, tmp_path)
        tmp_path.replace(backup_path)
        backups.append(backup_path)
    return backups


def make_archive_record(original_key, data_type: str, data, archived_at: str | None = None) -> dict:
    """构建统一格式的归档记录"""
    return {
        '原键': original_key,
        '类型': data_type,
        '归档时间': archived_at or datetime.now().strftime(DT_YMD_HMS),
        '数据': data,
    }


def should_send_login_remind(local_data: dict, key: str) -> bool:
    """登录失败提醒是否允许发送

    同一轮登录失败只提醒一次，记录未清除前不再重复发送；
    登录成功后会清空该记录，下次再登录失败才重新提醒。
    """
    return not bool(local_data.get(key))