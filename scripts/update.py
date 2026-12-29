#!/usr/bin/env python3
"""Rebuilds one public job list for experienced engineers from the file SpaceJobs.Now writes every night.

SpaceJobs.Now reads each space and defense company's own careers site nightly and files every open job with its kind of
work, its level, its stated pay and who may apply. This script reads those files and writes this repository's README.md, its
pages by state (and by specialty), and data/jobs.csv. Standard library only. Run: python3 scripts/update.py

Which list it writes follows from the repository's name (LISTS). One list a specialty was drawn up and not made (29 Dec 2026):
assistants open a job because a person asks for it, whatever list on GitHub holds it, and the specialties are pages here.
"""
import concurrent.futures
import csv
import datetime as dt
import gzip
import json
import os
import re
import sys
import urllib.error
import urllib.request

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OWNER, _, REPO = os.environ.get("GITHUB_REPOSITORY", "founden-bot/" + os.path.basename(ROOT)).partition("/")
SITE = "https://spacejobs.now"
STORE = os.environ.get("LIST_STORE", "https://v4jmgkewgmoxqrya.public.blob.vercel-storage.com")

# ---- what each repository lists -------------------------------------------------------------------------------------
# kinds: the kinds of work it holds. pages: the pages of the site that go further than a table can. note: what someone who
# does this work should know before applying.
FIELDS = {
    "gnc-flight-software": "GNC and flight software",
    "propulsion": "Propulsion",
    "avionics-electrical": "Avionics and electrical",
    "rf-communications": "RF, antennas and satellite communications",
    "systems-test": "Systems, integration and test",
    "mechanical-structures": "Mechanical, structures and thermal",
    "ground-software": "Software, data and IT",
    "manufacturing": "Manufacturing and technicians",
    "quality-safety": "Quality and mission assurance",
    "launch-mission-ops": "Launch and mission operations",
    "science-imaging": "Science, imaging and Earth data",
}
MAIN = "2027-Aerospace-Defense-Engineering-Jobs"
LISTS = {
    MAIN: {
        "medium": "aerospace-engineering-list", "kinds": list(FIELDS), "levels": ["experienced", "senior"],
        "title": "Aerospace and Defense Engineering Jobs, 2027",
        "what": "experienced aerospace and defense engineering jobs",
        "intro": "Open jobs in the United States for engineers and technicians with experience: rockets, satellites, spacecraft, missile defense and the ground systems behind them, by specialty, with the pay each posting states and whether it is open to US citizens only, to US persons or to anyone.",
        "pages": [("/aerospace-hiring-2027", "Who is hiring in aerospace in 2027, with pay and clearance by specialty"), ("/disciplines", "Twelve engineering disciplines: what each asks for and pays"), ("/pay", "Posted pay by kind of work"), ("/calculators/aerospace-salary-clearance-calculator", "What a clearance adds to aerospace pay"), ("/clearance", "Pay and hiring by security clearance")],
    },
}
# Our lists for people who are not experienced engineers, or who look for something else first.
OTHERS = [
    ("https://github.com/spacejobsnow/Cleared-Space-Jobs", "Space jobs that name a security clearance"),
    ("https://github.com/spacejobsnow/New-Grad-Space-Jobs", "New graduate space jobs"),
    ("https://github.com/spacejobsnow/Summer2027-Space-Internships", "Summer 2027 space internships"),
    ("https://github.com/spacejobsnow/Space-Jobs-for-International-Students", "Space jobs open to people who are not US citizens"),
]
LEVEL_WORD = {"experienced": "Experienced", "senior": "Senior"}
STATES = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE",
    "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA",
    "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
    "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM",
    "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI",
    "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}
STATE_NAME = {code: name for name, code in STATES.items()}
# GitHub shows the first 512,000 bytes of a file: a table that is longer is cut in the middle of a row.
SHOWN_BYTES = 500_000
# ---------------------------------------------------------------------------------------------------------------------


def get(url):
    if not url.startswith("http"):
        with open(url) as f:
            return json.load(f)
    req = urllib.request.Request(url, headers={"User-Agent": "spacejobs-github-list", "Accept-Encoding": "gzip"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return json.loads(gzip.decompress(raw) if r.headers.get("Content-Encoding") == "gzip" else raw)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def read_jobs(kinds, levels):
    """Every open US job of these kinds and levels, the newest first."""
    index = get(f"{STORE}/work-access/index.json")
    names = {e["slug"]: e["name"] for e in index["employers"]}
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        files = list(pool.map(lambda slug: (slug, get(f"{STORE}/work-access/at-{slug}.json")), names))
    every = [dict(j, company=names[slug], employer=slug) for slug, f in files if f for j in f["jobs"]]
    if every and not any("level" in j for j in every):
        raise SystemExit("the nightly file does not say levels yet: keeping the last list")
    out = [j for j in every if j.get("kind") in kinds and j.get("level") in levels and "US" in j["countries"]]
    return index, sorted(out, key=lambda j: (j.get("postedAt") or "", j["path"]), reverse=True)


def link(path):
    return f"{SITE}{path}?utm_source=github&utm_medium={CONFIG['medium']}"


def cell(text):
    return re.sub(r"\s+", " ", (text or "").replace("|", "/").replace("\u2014", "-").replace("[", "(").replace("]", ")")).strip()


def posted(job, today):
    try:
        day = dt.date.fromisoformat(job["postedAt"][:10])
    except (ValueError, TypeError, KeyError):
        return ""
    return f"{day:%b} {day.day}" if (today - day).days < 300 else f"{day:%b %Y}"


def pay_of(job):
    return cell(re.sub(r"\s*•.*$", "", job.get("pay") or ""))


def state_of(job):
    """The state of the first place the posting names, or None ("Burlingame, California", "Austin, TX and 1 more")."""
    where = re.sub(r"\s+and \d+ more$", "", job.get("where") or "").strip()
    last = where.split(",")[-1].strip()
    return last if last in STATE_NAME else STATES.get(last)


def row(job, today):
    return (f"| **{cell(job['company'])}** | [{cell(job['title'])}]({link(job['path'])}) | {cell(job.get('where'))} | {pay_of(job)} | "
            f"{job.get('says') or ''} | {posted(job, today)} |")


HEAD = ["| Company | Job | Where | Pay in the posting | Who may apply | Posted |", "|---|---|---|---|---|---|"]


def size(lines):
    return sum(len(line.encode()) + 1 for line in lines)


def share_out(sections, room, today):
    """How many rows of each section fit in the room, one more to each in turn, so none is crowded out by a longer one."""
    lines = [[row(j, today) for j in jobs] for _, jobs in sections]
    taken = [0] * len(sections)
    moving = True
    while moving:
        moving = False
        for i, own in enumerate(lines):
            if taken[i] < len(own) and len(own[taken[i]].encode()) + 1 <= room:
                room -= len(own[taken[i]].encode()) + 1
                taken[i] += 1
                moving = True
    return [own[:n] for own, n in zip(lines, taken)]


def employers_of(jobs):
    count = {}
    for j in jobs:
        count.setdefault(j["employer"], [j["company"], 0])[1] += 1
    return sorted(((slug, name, n) for slug, (name, n) in count.items()), key=lambda x: (-x[2], x[1]))


def write(path, lines, title=None, description=None):
    full = os.path.join(ROOT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    front = ["---", f"title: \"{title}\"", f"description: \"{description}\"", "---", ""] if title else []
    with open(full, "w", encoding="utf-8") as f:
        f.write("\n".join(front + lines) + "\n")


def table_page(path, title, jobs, lead, today):
    top = [name for _, name, _ in employers_of(jobs)][:4]
    head = [f"# {title}", "", f"**{len(jobs):,} open jobs, most at {', '.join(top)}. Updated {today:%b} {today.day}, {today.year}.** {lead}", "", "[The whole list](../README.md)", ""] + HEAD
    rows = share_out([("", jobs)], SHOWN_BYTES - size(head) - 500, today)[0]
    write(path, head + rows, title, f"{len(jobs):,} open jobs at {', '.join(top)} and others, with stated pay and who may apply. Updated every day.")
    return path[:-3]


def main():
    now = dt.datetime.now(dt.timezone.utc)
    today = now.date()
    index, jobs = read_jobs(CONFIG["kinds"], CONFIG["levels"])
    if len(jobs) < 100:
        raise SystemExit(f"only {len(jobs)} jobs read: keeping the last list")
    companies = employers_of(jobs)
    with_pay = sum(1 for j in jobs if pay_of(j))

    sections = [(FIELDS[k], [j for j in jobs if j["kind"] == k]) for k in CONFIG["kinds"]]
    sections = [(name, own) for name, own in sections if own]
    anchor = lambda name: re.sub(r"[^a-z0-9 -]", "", name.lower()).replace(" ", "-")

    pages, by_state = [], {}
    for j in jobs:
        if state_of(j):
            by_state.setdefault(state_of(j), []).append(j)
    states = sorted(((code, own) for code, own in by_state.items() if len(own) >= 5), key=lambda x: (-len(x[1]), x[0]))
    slug = lambda code: STATE_NAME[code].lower().replace(" ", "-")
    for code, own in states:
        name = STATE_NAME[code]
        pages.append(table_page(f"states/{slug(code)}.md", f"{CONFIG['what'][0].upper() + CONFIG['what'][1:]} in {name}", own,
                                f"A job in several places is listed under the first one its posting names. More: [space jobs in {name}]({link('/states/' + slug(code))}).", today))
    for kind in CONFIG["kinds"]:
        own = [j for j in jobs if j["kind"] == kind]
        if own:
            pages.append(table_page(f"specialties/{kind}.md", f"{FIELDS[kind]} jobs for people with experience", own, f"[The same jobs with filters]({link('/roles/' + kind)}).", today))

    said = {}
    for j in jobs:
        if j.get("says"):
            said[j["says"]] = said.get(j["says"], 0) + 1

    head = [
        f"# {CONFIG['title']}", "", CONFIG["intro"], "",
        f"**{len(jobs):,} open jobs at {len(companies)} employers, {with_pay:,} with the pay in the posting. Updated {today:%b} {today.day}, {today.year}.**", "",
        f"[SpaceJobs.Now]({link('/')}), a free job board for the space industry, reads each employer's own careers site every night, and this list follows twice a day. A job leaves it when the employer takes it down. Each link opens the job's page: the whole posting, what it asks for and how to apply.", "",
    ]
    head += ["**Jump to:** " + ", ".join(f"[{name}](#{anchor(name)}) ({len(own):,})" for name, own in sections) + ", [by state](#by-state), [employers](#employers), [who may apply](#who-may-apply)", ""]
    head += ["**Go further on SpaceJobs.Now:** " + ", ".join(f"[{words}]({link(path)})" for path, words in CONFIG["pages"]), ""]

    foot = ["", "## By state", "", "By the first place each posting names.", "", ", ".join(f"[{STATE_NAME[code]}](states/{slug(code)}.md) ({len(own):,})" for code, own in states), "",
            "## Employers", "", "| Employer | Open jobs here |", "|---|---|"]
    foot += [f"| [{cell(name)}]({link('/employers/' + s)}) | {n:,} |" for s, name, n in companies[:40]]
    foot += ["", "## Who may apply", "", "What each posting itself states, read line by line. A US person is a US citizen, a green card holder, a refugee or someone with asylum. Where a posting states nothing, many defense employers still limit the job, so ask before you count on it.", "",
             "| Who may apply | Open jobs here |", "|---|---|"]
    foot += [f"| {says} | {n:,} |" for says, n in sorted(said.items(), key=lambda x: -x[1])]
    foot += ["", f"Which jobs a passport and a visa leave open: [check yours]({link('/space-jobs-non-us-citizens')}).", "",
             "## Our other lists", ""] + [f"- [{words}]({url})" for url, words in OTHERS]
    foot += ["", "## The list as data", "", "[data/jobs.csv](data/jobs.csv) holds every job above and those the tables have no room for. Free to reuse with credit to SpaceJobs.Now (CC BY 4.0).", "",
             "An employer we should read? Open an issue with its careers page."]

    shell = [line for name, _ in sections for line in ["", f"## {name}", "", "x" * 160, ""] + HEAD]
    rows = share_out(sections, SHOWN_BYTES - size(head) - size(foot) - size(shell), today)
    body = []
    for (name, own), shown in zip(sections, rows):
        kind = next(k for k, label in FIELDS.items() if label == name)
        more = f" All {len(own):,}: [{name}](specialties/{kind}.md)." if len(shown) < len(own) else ""
        body += ["", f"## {name}", "", (f"{len(own):,} open, the newest first." if len(shown) == len(own) else f"The newest {len(shown):,} of {len(own):,} open." + more), ""] + HEAD + shown
    write("README.md", head + body[1:] + foot)

    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "jobs.csv"), "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["company", "job", "where", "state", "pay", "who_may_apply", "specialty", "level", "posted", "url"])
        for j in sorted(jobs, key=lambda j: j["path"]):  # by address, so a day's change is the lines that changed
            out.writerow([cell(j["company"]), cell(j["title"]), j.get("where") or "", state_of(j) or "", pay_of(j), j.get("says") or "", FIELDS[j["kind"]], LEVEL_WORD[j["level"]], (j.get("postedAt") or "")[:10], SITE + j["path"]])
    for folder in ("states", "specialties"):  # a page whose jobs are gone goes too
        for old in os.listdir(os.path.join(ROOT, folder)) if os.path.isdir(os.path.join(ROOT, folder)) else []:
            if f"{folder}/{old[:-3]}" not in pages:
                os.remove(os.path.join(ROOT, folder, old))
    base = f"https://{OWNER}.github.io/{REPO}/"
    write("data/pages.txt", [base] + [base + p for p in pages])
    write("_config.yml", [f"title: \"{CONFIG['title']}\"", f"description: \"{CONFIG['intro']}\"", "theme: jekyll-theme-primer", f"url: https://{OWNER}.github.io", f"baseurl: /{REPO}",
                          "plugins:", "  - jekyll-seo-tag", "  - jekyll-sitemap", "  - jekyll-relative-links", "exclude:", "  - scripts", "  - data/pages.txt"])
    print(f"{REPO}: {len(jobs):,} jobs, {len(companies)} employers, {sum(map(len, rows)):,} rows in README ({os.path.getsize(os.path.join(ROOT, 'README.md')):,} bytes), {len(pages)} pages")


if __name__ == "__main__":
    if REPO not in LISTS:
        raise SystemExit(f"no list is named {REPO}: {', '.join(LISTS)}")
    CONFIG = LISTS[REPO]
    main()
