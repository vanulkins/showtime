"""Fetch only a public Telegram collectible's vector model, pattern and color data."""
import argparse
import hashlib
import shutil
from html import unescape
import json
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.request

from media_io import save_json, sha256


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def get(url):
    if not re.fullmatch(r"https://(?:t\.me/nft/[A-Za-z0-9]+-[0-9]+|cdn[0-9]+\.telesco\.pe/file/[^\s]+)", url):
        raise ValueError("Unexpected Telegram asset location")
    with urllib.request.build_opener(NoRedirect).open(url, timeout=20) as response:
        data = response.read(8 * 1024 * 1024 + 1)
    if len(data) > 8 * 1024 * 1024:
        raise ValueError("Unexpected gift data size")
    return data


def identity(gift):
    fields = ("url", "number", "inner", "outer", "patternColor", "model_sha256", "pattern_sha256", "details")
    payload = json.dumps({k: gift[k] for k in fields}, sort_keys=True).encode()
    return hashlib.sha256(payload).hexdigest()


def details(data, key):
    """Only public visual properties. Do not retain the owner or raw HTML."""
    title = re.search(r'property="og:title" content="([^"]+)"', data)
    if not title or "<th>Model" not in data:
        return None
    title = unescape(title[1])
    if re.sub(r"[^a-z0-9]", "", title.lower()) != key.lower().replace("-", ""):
        return None
    result = {"title": title}
    for field in ("Model", "Backdrop", "Symbol"):
        row = re.search(r"<th>" + field + r"</th><td>([^<]+) <mark>([0-9.]+%)</mark>", data)
        if not row:
            return None
        result[field] = [unescape(row[1]).strip(), row[2]]
    count = re.search(r"<th>Quantity</th><td>([0-9\s]+)/([0-9\s]+) issued", unescape(data))
    if not count:
        return None
    result["quantity"] = [int("".join(v.split())) for v in count.groups()]
    return result


def collect(key, out):
    if not re.fullmatch(r"[A-Za-z0-9]+-[1-9][0-9]*", key):
        raise ValueError("Use the identifier from a public t.me/nft link")
    url = "https://t.me/nft/" + key
    record = out / (key+".json")
    if record.is_file():
        saved = json.loads(record.read_text(encoding="utf-8"))
        if saved["url"] != url or any(
                saved[attr] != key+ext or sha256(out/(key+ext)) != saved[attr+"_sha256"]
                for attr, ext in (("model", ".tgs"), ("pattern", ".png"))):
            raise ValueError(f"{key}: changed cached asset. Use a fresh media directory")
        return saved
    for attempt in range(4):
        if attempt:
            time.sleep(.5 * attempt)
        data = get(url).decode()
        if 'id="giftGradient"' in data:
            break

    def value(pattern):
        match = re.search(pattern, data)
        if not match:
            raise ValueError(f"{key}: missing original media or metadata")
        return unescape(match[1])

    if value(r'content="https://t\.me/nft/([A-Za-z0-9-]+)"').lower() != key.lower():
        raise ValueError("Collectible ID mismatch")
    colors = re.findall(r'<stop stop-color="(#[0-9a-fA-F]{6})"', data)
    if len(colors) < 2:
        raise ValueError(f"{key}: missing backdrop")
    gift = dict(url=url, number=int(key.split("-")[1]), inner=colors[0], outer=colors[1],
                patternColor=value(r'flood-color="(#[0-9a-fA-F]{6})"'), frame=0)
    for attr, ext, pattern in [
        ("model", ".tgs", r'type="application/x-tgsticker" srcset="([^"]+)"'),
        ("pattern", ".png", r'<image id="giftPattern".*?href="([^"]+)"')
    ]:
        path = out / (key+ext)
        content = get(value(pattern))
        if path.exists():
            if path.read_bytes() != content:
                raise ValueError(f"{key}: unexpected existing file. Use a fresh media directory")
        else:
            with path.open("xb") as target:
                target.write(content)
        gift[attr] = path.name
        gift[attr+"_sha256"] = sha256(path)
    info = details(data, key)
    if info:
        gift["details"] = info
        gift["identity"] = identity(gift)
    save_json(record, gift)
    return gift


def cached_or_collect(key, out, cache):
    if not re.fullmatch(r"[A-Za-z0-9]+-[1-9][0-9]*", key):
        raise ValueError("Invalid public gift id")
    if cache and (cache/(key+".json")).is_file():
        saved = collect(key, cache)
        if "identity" in saved and saved["identity"] != identity(saved):
            raise ValueError("Cached gift metadata changed")
        for suffix in (".tgs", ".png", ".json"):
            src = cache/(key+suffix)
            dest = out/src.name
            if dest.exists() and sha256(dest) != sha256(src):
                raise ValueError("Cache conflict. Use a fresh output directory")
            if not dest.exists():
                shutil.copyfile(src, dest)
    return collect(key, out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--cache", type=Path, help="Reuse exact saved .tgs, mask and metadata before network access")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if (args.out / "gifts.json").exists():
        sys.exit("Media set already complete. Reuse gifts.json or choose a fresh directory.")
    gifts = [cached_or_collect(key, args.out, args.cache) for key in args.ids]
    save_json(args.out / "gifts.json", gifts)
    print(json.dumps([g["url"] for g in gifts]))


if __name__ == "__main__":
    try:
        main()
    except urllib.error.URLError:
        sys.exit("Could not retrieve public collectible media. Check the identifier and connectivity.")
    except (OSError, ValueError) as e:
        sys.exit(str(e))
