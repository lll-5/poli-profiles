import json
from pathlib import Path


def load_seen(path):
    path = Path(path)
    if path.exists():
        try:
            return set(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            return set()
    return set()


def save_seen(path, seen):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sorted(seen), ensure_ascii=False), encoding="utf-8")


def load_records(path):
    """读已有结果（json 数组），不存在或损坏时返回空列表。"""
    path = Path(path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    return data if isinstance(data, list) else []


def save_records(path, records):
    """整份覆盖写 json 数组，随时是一个完整可解析的文件。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")


def save_json(path, obj):
    """覆盖写任意 json 对象。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def load_people(path):
    return json.load(open(path, encoding="utf-8"))


def load_templates(path):
    """关键词模板，一行一个，# 开头为注释。"""
    tpl = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s and not s.startswith("#"):
                tpl.append(s)
    return tpl
