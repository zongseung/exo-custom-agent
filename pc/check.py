"""Speed and quality check of the PC's Strata server. Standard library only.

  python3 pc/check.py                  everything (math takes the longest)
  python3 pc/check.py speed tools      only these parts: speed, tools, korean, math
  python3 pc/check.py selftest         check this script without a server

Reads STRATA_URL and STRATA_API_KEY from pc/.env or the environment. Adds the results, with
every answer, to pc/check.log (not in git).
"""
import itertools
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL = "nemochonk-compact"
WRITE_GOAL = 40  # tokens per second

# Cyrillic, Hebrew and Arabic, Indic to Lao, Vietnamese, kana, Chinese characters
FOREIGN = re.compile("[\u0400-\u06ff\u0900-\u0eff\u1ea0-\u1eff\u3040-\u30ff\u3400-\u9fff]+")
ANSWER = re.compile(r"답\s*[::][^\d\n-]*(-?\d[\d,]*)")

WRITING = [
    "작은 동네 책방이 살아남는 방법에 대해 다섯 문단으로 칼럼을 써 줘.",
    "면접에서 떨어진 친구에게 보낼 따뜻한 편지를 써 줘.",
    "전세와 월세의 차이를 사회 초년생에게 설명해 줘.",
    "비 오는 날 시골 버스 정류장을 배경으로 짧은 소설의 첫 장면을 써 줘.",
    "회의가 길어지는 이유와 줄이는 방법을 팀장에게 보고하는 글로 써 줘.",
    "커피가 잠에 미치는 영향을 과학적으로 설명해 줘.",
    "제품 배송이 일주일 늦어진다고 고객에게 알리는 정중한 이메일을 써 줘.",
    "조선 시대의 과거 제도를 중학생이 이해하도록 설명해 줘.",
    "파이썬의 비동기 처리를 식당 주방에 비유해서 설명해 줘.",
    "된장찌개를 처음 끓이는 사람을 위한 조리법을 자세히 써 줘.",
]

# Every answer is counted by brute force, so none is typed in by hand.
MATH = [
    ("1부터 2026까지의 자연수 중 3과 5 가운데 정확히 하나로만 나누어떨어지는 수의 개수를 구하시오.",
     lambda: sum((n % 3 == 0) != (n % 5 == 0) for n in range(1, 2027))),
    ("x + y + z = 60이고 x < y < z인 양의 정수 순서쌍 (x, y, z)의 개수를 구하시오.",
     lambda: sum(y < 60 - x - y for x in range(1, 60) for y in range(x + 1, 60))),
    ("7의 2026제곱을 1000으로 나눈 나머지를 구하시오.", lambda: pow(7, 2026, 1000)),
    ("서로 다른 주사위 5개를 던질 때 나온 눈의 합이 18이 되는 경우의 수를 구하시오.",
     lambda: sum(sum(d) == 18 for d in itertools.product(range(1, 7), repeat=5))),
    ("1부터 8까지의 자연수를 일렬로 나열할 때, 이웃한 두 수의 차가 1인 곳이 한 군데도 없는 경우의 수를 구하시오.",
     lambda: sum(all(abs(a - b) != 1 for a, b in zip(p, p[1:])) for p in itertools.permutations(range(8)))),
    ("n^2 + 45n이 완전제곱수가 되는 모든 양의 정수 n의 합을 구하시오.",
     lambda: sum(n for n in range(1, 2000) if round((n * n + 45 * n) ** 0.5) ** 2 == n * n + 45 * n)),
    ("각 자리 숫자의 합이 20인 네 자리 자연수의 개수를 구하시오.",
     lambda: sum(sum(map(int, str(n))) == 20 for n in range(1000, 10000))),
    ("a_1 = 1, a_2 = 1이고 a_(n+2) = a_(n+1) + 2a_n + 1일 때 a_20을 1000으로 나눈 나머지를 구하시오.",
     lambda: recurrence(20) % 1000),
    ("정육각형의 꼭짓점 6개를 각각 빨강, 파랑, 초록 중 하나로 칠한다. 회전해서 겹치는 것을 같은 것으로 볼 때 칠하는 방법의 수를 구하시오.",
     lambda: len({min(c[i:] + c[:i] for i in range(6)) for c in itertools.product(range(3), repeat=6)})),
    ("1000 이하의 자연수 중 양의 약수의 개수가 정확히 6개인 수의 개수를 구하시오.",
     lambda: sum(sum(n % d == 0 for d in range(1, n + 1)) == 6 for n in range(1, 1001))),
]

TOOLS = [
    {"type": "function", "function": {
        "name": name, "description": about,
        "parameters": {"type": "object", "properties": {key: {"type": "string"}}, "required": [key]}}}
    for name, about, key in [("read_file", "Read one file", "path"), ("search", "Search file contents", "text")]
]


def recurrence(n):
    a, b = 1, 1
    for _ in range(n - 1):
        a, b = b, b + 2 * a + 1
    return a


def settings():
    found = dict(os.environ)
    env = HERE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.lstrip().startswith("#"):
                found[key.strip()] = value.strip().strip("'\"")
    try:
        return found["STRATA_URL"].rstrip("/"), found["STRATA_API_KEY"]
    except KeyError as missing:
        sys.exit(f"{missing} is not set. See pc/README.md.")


def ask(messages, effort="high", limit=32768, tools=None):
    """One streamed request. Times are measured here, so they include the network."""
    url, key = settings()
    body = {"model": MODEL, "messages": messages, "max_tokens": limit, "reasoning_effort": effort,
            "stream": True, "stream_options": {"include_usage": True}}
    if tools:
        body["tools"] = tools
    request = urllib.request.Request(url + "/chat/completions", json.dumps(body).encode(), {
        "Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    text, calls, usage, finish, first = "", {}, {}, None, None
    start = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=1800) as reply:
            for raw in reply:
                line = raw.decode("utf-8").strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                event = json.loads(line[5:])
                if event.get("error"):
                    sys.exit(f"The server reported: {event['error']}")
                usage = event.get("usage") or usage
                for choice in event.get("choices") or []:
                    delta = choice.get("delta") or {}
                    finish = choice.get("finish_reason") or finish
                    if first is None and (delta.get("content") or delta.get("reasoning_content") or delta.get("tool_calls")):
                        first = time.monotonic()
                    text += delta.get("content") or ""
                    for part in delta.get("tool_calls") or []:
                        call = calls.setdefault(part.get("index", 0), {"name": "", "arguments": ""})
                        for field in call:
                            call[field] += (part.get("function") or {}).get(field) or ""
    except urllib.error.HTTPError as error:
        sys.exit(f"HTTP {error.code}: {error.read().decode('utf-8', 'replace')[:500]}")
    except OSError as error:
        sys.exit(f"The PC did not answer: {error}")
    end = time.monotonic()
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    return {"text": text, "calls": list(calls.values()), "finish": finish, "wait": (first or end) - start,
            "writing": end - (first or end), "read": usage.get("prompt_tokens", 0) - cached, "cached": cached,
            "written": usage.get("completion_tokens", 0)}


def system():
    """The instructions OpenCode uses, so that this measures what is really used."""
    config = json.loads((HERE / "opencode.json").read_text(encoding="utf-8"))
    return {"role": "system", "content": config["agents"]["mistral"]["system"]}


def speed():
    # Random numbers from the first line on, so that nothing is already in the cache.
    records = "\n".join(f"{random.randrange(10**6)}번 기록: 온도 {random.randrange(-10, 40)}도, 습도 "
                        f"{random.randrange(100)}%, 전력 {random.randrange(5000)}W" for _ in range(1000))
    talk = [{"role": "user", "content": records + "\n\n이 기록에서 눈에 띄는 점을 열 문장으로 설명해 줘."}]
    cold = ask(talk, "none", 400)
    talk += [{"role": "assistant", "content": cold["text"]}, {"role": "user", "content": "한 문장으로 줄여 줘."}]
    warm = ask(talk, "none", 100)
    reading, writing = cold["read"] / cold["wait"], (cold["written"] - 1) / max(cold["writing"], 1e-9)
    print(f"읽기  {reading:,.0f} 토큰/초 ({cold['read']:,}토큰, 첫 글자까지 {cold['wait']:.1f}초)")
    print(f"쓰기  {writing:.1f} 토큰/초 ({'통과' if writing >= WRITE_GOAL else f'목표 {WRITE_GOAL} 미달'})")
    print(f"이어서 묻기  첫 글자까지 {warm['wait']:.1f}초 ({warm['cached']:,}토큰 재사용)")
    return {"read_per_s": reading, "write_per_s": writing, "cold": cold, "warm": warm}


def tools():
    paths = [f"{folder}/{name}" for folder in ("src", "docs", "설정", "tests/unit", "a b")
             for name in ("main.py", "사용법.md", "config.v2.json", "index.test.ts")]
    results = []
    for path in paths:
        got = ask([system(), {"role": "user", "content": f"{path} 파일을 읽고 요약해 줘."}], tools=TOOLS)
        try:
            ok = [(c["name"], json.loads(c["arguments"])) for c in got["calls"]] == [("read_file", {"path": path})]
        except ValueError:
            ok = False
        results.append({"path": path, "ok": ok, **got})
        if not ok:
            print(f"  실패: {path} -> {got['calls'] or got['text'][:80]}")
    passed = sum(r["ok"] for r in results)
    print(f"도구 호출  {passed}/{len(paths)} ({'통과' if passed == len(paths) else '미달'})")
    return results


def korean():
    results = []
    for prompt in WRITING:
        got = ask([system(), {"role": "user", "content": prompt}])
        got["foreign"] = [got["text"][max(0, m.start() - 12):m.end() + 12] for m in FOREIGN.finditer(got["text"])]
        for around in got["foreign"]:
            print(f"  섞임: ...{around!r}...")
        results.append({"prompt": prompt, **got})
    hangul = sum(len(re.findall("[가-힣]", r["text"])) for r in results)
    mixed, empty = sum(len(r["foreign"]) for r in results), sum(not r["text"].strip() for r in results)
    print(f"한국어  외국 글자 {mixed}곳, 빈 답 {empty}개, 한글 {hangul:,}자 ({'통과' if not mixed + empty else '미달'})")
    return results


def math():
    results = []
    for effort in ("high", "max"):
        right, began = 0, time.monotonic()
        for problem, solve in MATH:
            got = ask([{"role": "user", "content": problem + " 마지막 줄에 '답: 숫자' 형식으로 답만 적으시오."}], effort)
            expected, answer = solve(), last_answer(got["text"])
            right += answer == expected
            if answer != expected:
                print(f"  {effort} 오답: {problem[:30]}... 정답 {expected}, 모델 {answer} (끝난 이유: {got['finish']})")
            results.append({"effort": effort, "problem": problem, "expected": expected, "answer": answer, **got})
        print(f"수학 {effort}  {right}/{len(MATH)} (문제당 평균 {(time.monotonic() - began) / len(MATH):.0f}초)")
    return results


def last_answer(text):
    found = ANSWER.findall(text)
    return int(found[-1].replace(",", "")) if found else None


def selftest():
    assert last_answer("답: 3\n따라서\n**답: 1,234**") == 1234
    assert last_answer("답: **-7**") == -7 and last_answer("모르겠다") is None
    assert FOREIGN.findall("경제(經濟) и かな tiếng Café naïve 한글 ABC α → ①") == ["經濟", "и", "かな", "ế"]
    assert [recurrence(n) for n in range(1, 6)] == [1, 1, 4, 7, 16]
    print([solve() for _, solve in MATH])


if __name__ == "__main__":
    parts = {"speed": speed, "tools": tools, "korean": korean, "math": math, "selftest": selftest}
    names = sys.argv[1:] or ["speed", "tools", "korean", "math"]
    if unknown := set(names) - set(parts):
        sys.exit(f"Unknown part: {', '.join(unknown)}. Choose from {', '.join(parts)}.")
    for name in names:
        result = parts[name]()
        if result is not None:
            with open(HERE / "check.log", "a", encoding="utf-8") as log:
                log.write(json.dumps({"time": time.strftime("%F %T"), "part": name, "result": result}, ensure_ascii=False) + "\n")
