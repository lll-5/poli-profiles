import json
import re
import requests

from config import LLM_BASE, LLM_MODEL, LLM_TIMEOUT


def chat(messages, temperature=0.3, max_tokens=4096, presence_penalty=0.4,
         frequency_penalty=0.3, repeat_penalty=1.1):
    payload = {
        "model": LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "presence_penalty": presence_penalty,
        "frequency_penalty": frequency_penalty,
        "repeat_penalty": repeat_penalty,
    }
    r = requests.post(LLM_BASE + "/chat/completions", json=payload, timeout=LLM_TIMEOUT)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def extract_json(text):
    if not text:
        return None
    s = text.strip()
    s = re.sub(r"<\|?think\|?>[\s\S]*?<\|?/think\|?>", " ", s)
    s = re.sub(r"^\s*Thinking[\s\S]*?\.\.\.", " ", s)
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", s)
    if m:
        s = m.group(1).strip()
    try:
        return json.loads(s)
    except Exception:
        pass
    a = s.find("{")
    b = s.rfind("}")
    if a != -1 and b > a:
        try:
            return json.loads(s[a:b + 1])
        except Exception:
            return None
    return None


def ask_json(system, user, retries=2, temperature=0.1, max_tokens=4096):
    last = ""
    for _ in range(retries + 1):
        try:
            last = chat([{"role": "system", "content": system},
                         {"role": "user", "content": user}],
                        temperature=temperature, max_tokens=max_tokens)
        except Exception as e:
            last = ""
            continue
        obj = extract_json(last)
        if isinstance(obj, dict):
            return obj, last
    return None, last
