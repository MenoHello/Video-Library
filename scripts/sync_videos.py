#!/usr/bin/env python3
"""Build videos.json from the published MenoHello Google Sheet CSV."""
import csv
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from collections import OrderedDict

CSV_URL = os.environ.get("VIDEO_SHEET_CSV_URL", "")
if not CSV_URL:
    raise SystemExit("VIDEO_SHEET_CSV_URL is not configured.")

request = urllib.request.Request(CSV_URL, headers={"User-Agent": "MenoHelloVideoLibrary/1.0"})
with urllib.request.urlopen(request, timeout=30) as response:
    csv_text = response.read().decode("utf-8-sig")

reader = csv.DictReader(io.StringIO(csv_text))
required = {"Video Source", "URL", "Category", "Video Title", "Video Description"}
if not required.issubset(set(reader.fieldnames or [])):
    raise SystemExit("Published CSV is missing one or more expected headers: " + ", ".join(sorted(required)))

def clean(value):
    value = (value or "").replace("\ufeff", "").strip()
    value = re.sub(r"\\s+", " ", value)
    return value.strip().strip('"').strip()

def video_details(source, url):
    parsed = urllib.parse.urlparse(url)
    if source == "YouTube":
        video_id = None
        if parsed.hostname in ("youtu.be", "www.youtu.be"):
            video_id = parsed.path.strip("/").split("/")[0]
        elif parsed.hostname and ("youtube.com" in parsed.hostname or "youtube-nocookie.com" in parsed.hostname):
            parts = [part for part in parsed.path.split("/") if part]
            if parsed.path == "/watch":
                video_id = urllib.parse.parse_qs(parsed.query).get("v", [None])[0]
            elif len(parts) >= 2 and parts[0] in ("embed", "live", "shorts", "v"):
                video_id = parts[1]
        if not video_id:
            raise ValueError("Unrecognized YouTube URL: " + url)
        return video_id, "https://www.youtube.com/embed/" + video_id
    if source == "Instagram":
        match = re.search(r"/(?:reel|p|tv)/([^/?#]+)", parsed.path)
        if not match:
            raise ValueError("Unrecognized Instagram URL: " + url)
        shortcode = match.group(1)
        return shortcode, "https://www.instagram.com/reel/" + shortcode + "/"
    raise ValueError("Unsupported video source: " + source)

items = OrderedDict()
skipped = []
for row_number, row in enumerate(reader, start=2):
    source = clean(row.get("Video Source"))
    url = clean(row.get("URL")).rstrip('"')
    title = clean(row.get("Video Title"))
    description = clean(row.get("Video Description"))
    categories = list(dict.fromkeys(clean(part) for part in (row.get("Category") or "").split(";") if clean(part)))
    if not source or not url or not title:
        skipped.append(f"row {row_number}: missing source, URL, or title")
        continue
    try:
        video_id, embed_url = video_details(source, url)
    except ValueError as error:
        skipped.append(f"row {row_number}: {error}")
        continue
    key = source.lower() + ":" + video_id
    if key not in items:
        items[key] = {
            "source": source,
            "url": url,
            "embedUrl": embed_url,
            "title": title,
            "description": description,
            "categories": categories,
        }
    else:
        existing = items[key]
        existing["categories"] = list(dict.fromkeys(existing["categories"] + categories))
        if len(title) > len(existing["title"]):
            existing["title"] = title
        if len(description) > len(existing["description"]):
            existing["description"] = description

videos = list(items.values())
if not videos:
    raise SystemExit("No valid videos were found; refusing to overwrite videos.json.")
with open("videos.json", "w", encoding="utf-8") as output:
    json.dump({"videos": videos}, output, ensure_ascii=False, indent=2)
    output.write("\n")
print(f"Built videos.json with {len(videos)} unique videos from {len(videos) + len(skipped)} parsed rows.")
if skipped:
    print("Skipped rows:")
    for message in skipped:
        print(" - " + message)
