"""Collect one harmless synthetic dialogue from a compatible model endpoint."""
import argparse
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000/v1")
    parser.add_argument("--model", default="deepseek-v4.1-flash-1017")
    parser.add_argument("--output", type=Path, default=Path("data/generated.jsonl"))
    args = parser.parse_args()
    messages = [
        {"role": "system", "content": "You are a security policy reviewer. Analyze only the fictional policy supplied."},
        {"role": "user", "content": "A fictional workspace gives read-only access to guests and write access to owners. Summarize the policy and recommend a periodic access review."},
    ]
    headers = {"Content-Type": "application/json"}
    key = os.environ.get("MODEL_API_KEY")
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = Request(args.base_url.rstrip("/") + "/chat/completions",
                      data=json.dumps({"model": args.model, "messages": messages,
                                       "max_tokens": 1024}).encode(), headers=headers)
    with urlopen(request, timeout=120) as response:
        completion = json.load(response)
    result = completion["choices"][0]
    row = {"task_id": "fictional-policy", "messages": [*messages, result["message"]],
           "meta_info": {"reward": None, "finish_reason": result.get("finish_reason")},
           "model": completion.get("model", args.model)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("a", encoding="utf-8") as output:
        output.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("Saved one trace; verifier reward is unknown.")


if __name__ == "__main__":
    main()
