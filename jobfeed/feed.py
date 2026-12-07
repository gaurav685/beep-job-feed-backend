"""Tiny job feed for freshers. Read data/jobs.json, clean it, and filter it."""
import json, re
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

CITY_ALIASES = {"bangalore": "Bengaluru", "gurgaon": "Gurugram", "delhi": "New Delhi", "navi mumbai": "Mumbai"}

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "jobs.json"

def load(path=DATA_PATH):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def normalize_city(city):
    c = re.sub(r"\s+", " ", city.strip())
    return CITY_ALIASES.get(c.casefold(), c.title())

def min_years(experience):
    """Smallest number of years a post accepts. 'Fresher'/'Internship' = 0."""
    e = experience.lower()
    if "fresher" in e or "intern" in e:
        return 0
    nums = re.findall(r"\d+", e)
    return min(int(n) for n in nums) if nums else None

def is_fresher(job):
    """A post is for freshers if it accepts 0 or 1 years."""
    y = min_years(job["experience"])
    return y is not None and y <= 1

_TRACKING_PARAMS = {"fbclid", "gclid", "ref"}

def _canonical_url(url):
    """Lowercase scheme/host, drop fragment, drop trailing '/' and tracking params."""
    parts = urlsplit(url)
    path = parts.path
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    kept = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS]
    kept.sort()
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(kept), ""))

def _text_key(job):
    company = re.sub(r"\s+", " ", job["company"].strip()).casefold()
    title = re.sub(r"\s+", " ", job["title"].strip()).casefold()
    city = normalize_city(job["city"]).casefold()
    return (company, title, city)

def dedupe(jobs):
    """Remove duplicate posts: same (company, title, city) ignoring case/spacing,
    OR same canonical URL (scheme/host lowercased, fragment and tracking params dropped)."""
    seen_text, seen_url, out = set(), set(), []
    for j in jobs:
        text_key = _text_key(j)
        url = j.get("url")
        url_key = _canonical_url(url) if url else None
        if text_key in seen_text or (url_key is not None and url_key in seen_url):
            continue
        seen_text.add(text_key)
        if url_key is not None:
            seen_url.add(url_key)
        out.append(j)
    return out

def fresher_feed(jobs):
    return [dict(j, city=normalize_city(j["city"])) for j in dedupe(jobs) if is_fresher(j)]

def search(jobs, city=None, role_contains=None, fresher_only=True):
    """Filter deduped jobs by city (alias/case-insensitive) and title substring
    (case-insensitive). Returns new dicts, sorted newest posted_on first."""
    base = dedupe(jobs)
    if fresher_only:
        base = [j for j in base if is_fresher(j)]
    results = [dict(j, city=normalize_city(j["city"])) for j in base]

    city = city.strip() if city else city
    if city:
        target = normalize_city(city).casefold()
        results = [j for j in results if j["city"].casefold() == target]

    role_contains = role_contains.strip() if role_contains else role_contains
    if role_contains:
        needle = re.sub(r"\s+", " ", role_contains).casefold()
        results = [j for j in results
                   if needle in re.sub(r"\s+", " ", j["title"]).casefold()]

    # Python's sort is stable, so same-date posts keep their current (input) order.
    return sorted(results, key=lambda j: j.get("posted_on") or "", reverse=True)
