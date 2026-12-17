#!/usr/bin/env python3
"""Publish the Talkbly schedule to Instagram through the PostZen REST API.

Reads POSTZEN_API_KEY from the environment (never commit it). Optional
POSTZEN_ACCOUNT_ID picks the Instagram account; otherwise the first connected
Instagram account is used.

Usage:
  python3 scripts/postzen_publish.py accounts          # list connected accounts + usage
  python3 scripts/postzen_publish.py run [--mode M]    # post the row due now (Damascus time)
  python3 scripts/postzen_publish.py post ID [--mode M] # post a specific row, e.g. D2-C2

--mode: dry (default, prints the request only) | draft (saves a PostZen draft) | publish
Each request carries an x-request-id built from the row ID, so a re-run never
creates a duplicate post.
"""
import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

API = "https://api.postzen.dev/v1"
IMG = "https://raw.githubusercontent.com/walidgoodman0/talkbly-content/main/img/{}.jpg"
TZ = ZoneInfo("Asia/Damascus")
ROOT = Path(__file__).resolve().parent.parent
WINDOW = dt.timedelta(hours=1)

CAPTION = """{q}
{sub} 👀

اسحب للجواب، وجاوب على سؤال آخر شريحة بالتعليقات 👇

📌 احفظ المنشور وشاركه مع صديق بيحتاجه
📱 تعلّم أكتر بتطبيق Talkbly · الرابط بالبايو

#تعلم_الانجليزية #IELTS #Talkbly"""


def api(method, path, body=None, request_id=None):
    key = os.environ.get("POSTZEN_API_KEY")
    if not key:
        sys.exit("POSTZEN_API_KEY is not set")
    req = urllib.request.Request(API + path, method=method)
    req.add_header("Authorization", f"Bearer {key}")
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode()
        req.add_header("Content-Type", "application/json")
    if request_id:
        req.add_header("x-request-id", request_id)
    try:
        with urllib.request.urlopen(req, data, timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {"error": e.reason}


def instagram_account():
    wanted = os.environ.get("POSTZEN_ACCOUNT_ID")
    _, res = api("GET", "/accounts")
    ig = [a for a in res.get("accounts", []) if a.get("platform") == "instagram"]
    if wanted:
        ig = [a for a in ig if a.get("_id") == wanted]
    if not ig:
        sys.exit("No connected Instagram account in PostZen (connect it at https://app.postzen.dev)")
    return ig[0]["_id"]


def load_schedule():
    return json.loads((ROOT / "schedule.json").read_text(encoding="utf-8"))


def due_row(now):
    for row in load_schedule():
        at = dt.datetime.strptime(row["at"], "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
        if at <= now < at + WINDOW:
            return row
    return None


def build(row, account_id, mode, kind):
    if kind == "carousel":
        media = [{"url": IMG.format(f"{row['id']}-S{i}")} for i in range(1, 8)]
        content, post_type = CAPTION.format(q=row["q"], sub=row["sub"]), "carousel"
    else:
        media = [{"url": IMG.format(row["story"])}]
        content, post_type = "", "story"
    body = {
        "content": content,
        "mediaItems": media,
        "platforms": [{"platform": "instagram", "accountId": account_id,
                       "settings": {"postType": post_type}}],
    }
    if mode == "draft":
        body["isDraft"] = True
    else:
        body["publishNow"] = True
    return body


def wait_status(post_id):
    status = "?"
    for _ in range(20):
        _, res = api("GET", f"/posts/{post_id}")
        post = res.get("post", {})
        status = post.get("status", "?")
        if status in ("published", "failed", "partially_failed", "canceled", "draft"):
            return status, post
        time.sleep(6)
    return status, {}


def send(row, mode):
    jobs = [("carousel", f"talkbly-{row['id']}")]
    if row.get("story"):
        jobs.append(("story", f"talkbly-{row['story']}"))
    account_id = "<ACCOUNT_ID>" if mode == "dry" else instagram_account()
    if mode == "publish":
        _, usage = api("GET", "/usage")
        left = usage.get("posts", {}).get("remaining")
        if left is not None and left < len(jobs):
            sys.exit(f"PostZen monthly allowance too low: {left} left, need {len(jobs)}")
    results = []
    for kind, rid in jobs:
        body = build(row, account_id, mode, kind)
        if mode == "dry":
            print(json.dumps(body, ensure_ascii=False, indent=2))
            results.append(f"{kind}: dry run")
            continue
        code, res = api("POST", "/posts", body, request_id=f"{rid}-{mode}")
        post = res.get("post") or res.get("existingPost") or {}
        if code not in (200, 201) or not post.get("_id"):
            results.append(f"{kind}: FAILED HTTP {code} {json.dumps(res, ensure_ascii=False)}")
            if kind == "carousel":
                break  # do not post the story if the carousel failed
            continue
        status, final = wait_status(post["_id"])
        errs = [t.get("errorMessage") for t in final.get("platforms", []) if t.get("errorMessage")]
        results.append(f"{kind}: {status} (post {post['_id']}){' ' + '; '.join(errs) if errs else ''}")
    print(f"{row['id']}: " + " | ".join(results))
    return all("FAILED" not in r and "failed" not in r for r in results)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["accounts", "run", "post"])
    p.add_argument("id", nargs="?")
    p.add_argument("--mode", choices=["dry", "draft", "publish"], default="dry")
    a = p.parse_args()

    if a.cmd == "accounts":
        for path in ("/accounts", "/usage"):
            print(json.dumps(api("GET", path)[1], ensure_ascii=False, indent=2))
        return
    if a.cmd == "post":
        row = next((r for r in load_schedule() if r["id"] == a.id), None)
        if not row:
            sys.exit(f"No row {a.id} in schedule.json")
    else:
        now = dt.datetime.now(TZ)
        row = due_row(now)
        if not row:
            last = max(dt.datetime.strptime(r["at"], "%Y-%m-%d %H:%M") for r in load_schedule())
            print("Schedule finished." if now.replace(tzinfo=None) > last + WINDOW
                  else f"Nothing due at {now:%Y-%m-%d %H:%M} Damascus.")
            return
    sys.exit(0 if send(row, a.mode) else 1)


if __name__ == "__main__":
    main()
