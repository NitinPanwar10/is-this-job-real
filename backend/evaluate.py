"""Measures the checker on written test messages, and optionally on 17,880 real job ads.

  python evaluate.py                         fixed rules only
  python evaluate.py --ai                    rules plus the AI (50 + 30 requests, so it takes about 10 minutes)
  python evaluate.py --ads fake_job_postings.csv   false alarms on real ads (the EMSCAD dataset)
"""
import argparse
import asyncio
import csv
import json
import os
import sys
from collections import Counter
from pathlib import Path

os.environ.setdefault("LOOKUPS", "0")
from app import ai  # noqa: E402
from app.check import check  # noqa: E402

ALARM = ("scam", "careful")
args = argparse.ArgumentParser()
args.add_argument("--ai", action="store_true")
args.add_argument("--ads")
args = args.parse_args()


async def messages():
    for name in ("messages", "fresh"):
        data = json.loads((Path(__file__).parent / "tests" / f"{name}.json").read_text())
        for kind in ("scam", "real"):
            seen, skipped = Counter(), 0
            for text in data[kind]:
                r = await check(text, use_ai=args.ai, look=False)
                if args.ai:
                    skipped += r.ai is False
                    await asyncio.sleep(7)  # stay under the free limit per minute
                seen[r.verdict] += 1
                if (kind == "scam") != (r.verdict in ALARM):
                    print(f"  {'missed' if kind == 'scam' else 'false alarm'}: {text[:100]}")
            alarms = sum(seen[v] for v in ALARM)
            print(f"{name}.json, {kind}: {alarms} of {len(data[kind])} warned about ({dict(seen)})" + (f", AI unavailable for {skipped}" if skipped else ""))


async def ads(path: str):
    csv.field_size_limit(10**9)
    seen = {"0": Counter(), "1": Counter()}
    for row in csv.DictReader(open(path, encoding="utf-8")):
        text = " ".join([row["title"] + ".", row["company_profile"], row["description"], row["requirements"], row["benefits"]])
        seen[row["fraudulent"]][(await check(text[:8000], use_ai=False, look=False)).verdict] += 1
    for label, name in (("0", "real"), ("1", "fake")):
        n = sum(seen[label].values())
        print(f"{n:,} {name} ads: {seen[label]['scam']} called a scam ({seen[label]['scam'] / n:.2%}), {seen[label]['careful']} marked careful ({seen[label]['careful'] / n:.2%})")


if args.ai and not ai.GROQ_API_KEY:
    sys.exit("Put GROQ_API_KEY in .env first.")
asyncio.run(ads(args.ads) if args.ads else messages())
