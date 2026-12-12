import json
import time

import requests

import config

def chat(messages, max_tokens=None, temperature=None, retries=3):
    payload = {
        "model": config.MODEL_NAME,
        "messages": messages,
        "max_tokens": max_tokens or config.MAX_TOKENS,
        "temperature": config.TEMPERATURE if temperature is None else temperature,
        "stream": False,
    }
    last = None
    for attempt in range(retries):
        try:
            r = requests.post(config.MODEL_URL, json=payload, timeout=config.TIMEOUT)
            r.raise_for_status()
            d = r.json()
            msg = d["choices"][0]["message"]
            return {
                "content": msg.get("content") or "",
                "reasoning": msg.get("reasoning_content") or "",
                "finish": d["choices"][0].get("finish_reason"),
                "usage": d.get("usage", {}),
            }
        except Exception as e:
            last = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("模型调用失败: %s" % last)

def json_of(text):
    if not text:
        return None
    s = text.strip()
    if s.startswith("```"):
        s = s.split("```")[1] if "```" in s[3:] else s[3:]
        s = s.lstrip("json").strip()
    try:
        return json.loads(s)
    except ValueError:
        pass
    lo = s.find("{")
    while lo != -1:
        depth = 0
        for i in range(lo, len(s)):
            if s[i] == "{":
                depth += 1
            elif s[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(s[lo:i + 1])
                    except ValueError:
                        break
        lo = s.find("{", lo + 1)
    return None
