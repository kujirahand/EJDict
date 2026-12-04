"""ローカル LLM (Strata / Ollama の OpenAI 互換 API) を呼び出す (標準ライブラリのみ)。

接続先 (OLLAMA_HOST と同じ [scheme://]host[:port] の形式):
  --host (関数では host 引数) > 環境変数 > 既定値
    provider  環境変数      既定値             ポートを省いたとき
    strata    STRATA_HOST   127.0.0.1:47831   47832 (Strata の外部ポート)
    ollama    OLLAMA_HOST   127.0.0.1:11434   11434
  scheme の既定は http (ローカルでの利用のみを想定)。
思考 (thinking) は think を指定しない限り切る。

使い方 (接続の確認):
  python3 tools/text-fixes/scripts/llm.py --provider ollama "Hello"
  echo "Hello" | python3 tools/text-fixes/scripts/llm.py
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

PROVIDERS = {
    "strata": {
        "env": "STRATA_HOST",
        "default_host": "127.0.0.1:47831",
        "default_port": 47832,
        "default_model": "iq3_s",
        # 思考を切るためのリクエストの項目
        "no_think": {"chat_template_kwargs": {"enable_thinking": False}},
    },
    "ollama": {
        "env": "OLLAMA_HOST",
        "default_host": "127.0.0.1:11434",
        "default_port": 11434,
        "default_model": "gemma4:31b-it-qat",
        "no_think": {"reasoning_effort": "none"},
    },
}


def resolve_base_url(provider, host=None):
    """provider の API の URL (/v1 で終わる) を返す。"""
    conf = PROVIDERS[provider]
    host = host or os.environ.get(conf["env"]) or conf["default_host"]
    if "://" not in host:
        host = "http://" + host
    parts = urllib.parse.urlsplit(host)
    hostname = parts.hostname or "127.0.0.1"
    port = parts.port
    if port is None:
        port = conf["default_port"]
    if ":" in hostname:  # IPv6 のアドレス
        hostname = f"[{hostname}]"
    path = parts.path.rstrip("/")
    if not path.endswith("/v1"):
        path += "/v1"
    return f"{parts.scheme}://{hostname}:{port}{path}"


def chat(messages, provider="strata", model=None, host=None, timeout=600, think=False, **options):
    """messages を /v1/chat/completions に送り、応答の JSON を返す。
    think が偽なら思考を切る。options はリクエストにそのまま加える (max_tokens など)。"""
    if provider not in PROVIDERS:
        raise ValueError(f"unknown provider: {provider}")
    body = {
        "model": model or PROVIDERS[provider]["default_model"],
        "messages": messages,
        "stream": False,
    }
    if not think:
        body.update(json.loads(json.dumps(PROVIDERS[provider]["no_think"])))
    for key, value in options.items():
        if isinstance(value, dict) and isinstance(body.get(key), dict):
            body[key] = {**body[key], **value}
        else:
            body[key] = value
    url = resolve_base_url(provider, host) + "/chat/completions"
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return json.load(res)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code} from {url}: {detail}") from e


def content_of(response):
    """応答から返答の文を取り出す。"""
    return response["choices"][0]["message"].get("content") or ""


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("prompt", nargs="?", help="送る文 (省略時は標準入力)")
    ap.add_argument("--provider", choices=PROVIDERS, default="strata")
    ap.add_argument("--model", help="モデル名 (省略時は provider ごとの既定)")
    ap.add_argument("--host", help="[http://]host[:port] (STRATA_HOST / OLLAMA_HOST より優先)")
    ap.add_argument("--timeout", type=float, default=600)
    ap.add_argument("--think", action="store_true", help="思考を有効にする")
    ap.add_argument("--show-url", action="store_true", help="接続先の URL を表示して終了")
    args = ap.parse_args()
    if args.show_url:
        print(resolve_base_url(args.provider, args.host))
        return
    prompt = args.prompt if args.prompt is not None else sys.stdin.read()
    res = chat([{"role": "user", "content": prompt}], provider=args.provider, model=args.model,
               host=args.host, timeout=args.timeout, think=args.think)
    print(content_of(res))


if __name__ == "__main__":
    main()
