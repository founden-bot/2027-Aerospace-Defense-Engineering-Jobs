#!/usr/bin/env python3
"""Rebuilds one public job list for experienced engineers from the file SpaceJobs.Now writes every night.

SpaceJobs.Now reads each space and defense company's own careers site nightly and files every open job with its kind of
work, its level, its stated pay and who may apply. This script reads those files and writes this repository's README.md, its
pages by state, specialty, city and employer, and data/jobs.csv. Standard library only. Run: python3 scripts/update.py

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
import xml.etree.ElementTree as ET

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
# The longest any page here may be. An assistant that opens a page for someone reads its first 100,000 characters, and a
# front page of 499,000 bytes was left out of the page GitHub sends altogether (0 of its 1,751 jobs were in it, 29 Dec 2026;
# one of 341,000 still was). So every page is short, a longer list goes on in parts, and smaller pages hold the rest.
# What it reads is GitHub's page around ours, about 9,000 characters, with every link of ours written out in full (size).
SHOWN_BYTES = 88_000
# The fewest jobs a page of its own is made for.
FEWEST = 5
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


def place_of(job):
    """The first place the posting names, its town and its state, either None ("Burlingame, California", "Austin, TX and 1 more")."""
    parts = [p.strip() for p in re.sub(r"\s+and \d+ more$", "", job.get("where") or "").split(",")]
    code = parts[-1] if parts[-1] in STATE_NAME else STATES.get(parts[-1])
    return (parts[-2] if code and len(parts) > 1 and parts[-2] else None), code


def state_of(job):
    return place_of(job)[1]


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def grouped(jobs, key):
    """The jobs by what `key` says of each, the groups that earn a page of their own, the largest first."""
    out = {}
    for j in jobs:
        if key(j):
            out.setdefault(key(j), []).append(j)
    return sorted(((k, own) for k, own in out.items() if len(own) >= FEWEST), key=lambda x: (-len(x[1]), str(x[0])))


def row(job, today):
    return (f"| **{cell(job['company'])}** | [{cell(job['title'])}]({link(job['path'])}) | {cell(job.get('where'))} | {pay_of(job)} | "
            f"{job.get('says') or ''} | {posted(job, today)} |")


HEAD = ["| Company | Job | Where | Pay in the posting | Who may apply | Posted |", "|---|---|---|---|---|---|"]


def size(lines):
    """How long lines are once GitHub has written each link to a page of this list out in full."""
    full = len(f"https://github.com/{OWNER}/{REPO}/blob/main/")
    return sum(len(line.encode()) + 1 + full * len(re.findall(r"\]\((?!http|#)", line)) for line in lines)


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


def in_turn(jobs):
    """The same jobs with every employer's newest before anyone's second, for a table too short to hold them all."""
    met, turn = {}, []
    for j in jobs:
        met[j["employer"]] = met.get(j["employer"], 0) + 1
        turn.append(met[j["employer"]])
    return [j for _, j in sorted(zip(turn, jobs), key=lambda x: x[0])]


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


def listed(entries, here=""):
    """Links to pages of this list with how many jobs each holds. `here` is the way back to the front from the page they stand on."""
    return ", ".join(f"[{cell(words)}]({here}{path}.md) ({n:,})" for path, words, n in entries)


def table_page(path, title, jobs, lead, today, more=()):
    """One page of jobs, the newest first, in as many parts as it takes to keep each short enough to be read whole.
    `more`: the smaller pages the same jobs are shared over, each (heading, entries), named above the table."""
    top = [name for _, name, _ in employers_of(jobs)][:4]
    here = "../" * path.count("/")
    intro = [f"# {title}", "", f"**{len(jobs):,} open jobs, most at {', '.join(top)}. Updated {today:%b} {today.day}, {today.year}.** {lead}", ""]
    if path in {f"employers/{e[0]}" for e in FAIR_ROLES}:
        intro += fair_notice(dt.datetime.now(dt.timezone.utc), here)
    if path == "specialties/manufacturing":
        intro += training_link(here)
    for heading, entries in more:
        if entries:
            intro += [f"**{heading}:** " + listed(entries, here), ""]
    lines = [row(j, today) for j in jobs]
    parts = [[]]
    room = SHOWN_BYTES - size(intro) - size(HEAD) - 1500
    for line in lines:
        if size(parts[-1]) + len(line.encode()) + 1 > room:
            parts.append([])
            room = SHOWN_BYTES - size(HEAD) - 2500
        parts[-1].append(line)
    name = lambda i: path if i == 0 else f"{path}-{i + 1}"
    for i, own in enumerate(parts):
        way = f"[The whole list]({here}README.md)"
        if len(parts) > 1:
            first = sum(map(len, parts[:i])) + 1
            way += f" | Jobs {first:,} to {first + len(own) - 1:,} of {len(jobs):,} | Part " + ", ".join(str(n + 1) if n == i else f"[{n + 1}]({name(n).split('/')[-1]}.md)" for n in range(len(parts)))
        head = intro if i == 0 else [f"# {title}, part {i + 1}", "", f"Updated {today:%b} {today.day}, {today.year}.", ""]
        write(name(i) + ".md", head + [way, ""] + HEAD + own, title if i == 0 else f"{title}, part {i + 1}",
              f"{len(jobs):,} open jobs at {', '.join(top)} and others, with stated pay and who may apply. Updated every day.")
    return [name(i) for i in range(len(parts))]


# The event and the four recruiting questions were checked against RecruitMilitary's
# All Exhibitors and the employers' requisitions on Dec 30. The open roles come
# from the same feed as the other pages. Never transfer advice to a repost.
FAIR = "recruitmilitary-january-26-2027"
FAIR_END = dt.datetime(2027, 1, 26, 21, tzinfo=dt.timezone.utc)
FAIR_ROLES = (
    ("boeing", "senior-software-engineer-ground-segment-software-lead", "2026-11-25",
     "JR2026530674", "2027-01-04", "CLEAR-US:top-secret:held",
     "Boeing asks for a bachelor's degree and 10+ years each in ground mission software, software engineering and object-oriented design. You need active Top Secret clearance and eligibility for special access programs and SCI.",
     "How much of the lead's time goes to hands-on development versus reviewing designs across teams?"),
    ("boeing", "senior-systems-engineer-spacecraft-systems-architect", "2026-12-10",
     "JR2026529781", "2027-01-08", "CLEAR-US:ts-sci:held",
     "Boeing asks for an eligible science or engineering bachelor's degree, 10+ years in systems engineering and active Top Secret clearance with SCI access.",
     "Who owns the interface between spacecraft requirements and embedded software, and where does the architect get involved in integration?"),
    ("boeing", "satellite-electrical-power-and-harness-systems-engineer-associate", "2026-12-28",
     "JR2026529732", "2027-01-12", "CLEAR-US:ts-sci:get",
     "You can apply without an active clearance. Boeing requires the ability to get Top Secret clearance with SCI access after starting. Check the eligible degrees in the posting. You need 2+ years of related work or equivalent education and experience, including 2+ years with electrical systems or harness design.",
     "Would aircraft wiring and voltage-drop testing count toward the electrical experience requirement?"),
    ("leidos", "satellite-comm-sme", "2026-12-22",
     "R-00198459", None, "CLEAR-US:top-secret:held",
     "Leidos asks for 7+ years in satellite communications, a relevant degree or equivalent experience, current Top Secret clearance and the ability to obtain and maintain program SCI access. Check the requirements for military satellite allocation, communications security, field work and 25% travel.",
     "How much of the job is field installation versus troubleshooting from Charlotte, and what does a typical trip look like?"),
)


def fair_link(path):
    return link(path) + "&utm_campaign=rm-national-20270126"


def fair_notice(now, here=""):
    if now >= FAIR_END:
        return []
    return [f"**Jan 26, 2027 · [RecruitMilitary National Virtual Career Fair]({here}{FAIR}.md)** · Check Boeing and Leidos jobs, clearance requirements and application dates.", ""]


def fair_page(jobs, index, now):
    """Keep shared links useful after each cutoff and retire the invitation after the event."""
    title = "RecruitMilitary National Virtual Career Fair, January 26, 2027"
    more = [f"[Current Boeing jobs]({fair_link('/employers/boeing')}) · [Current Leidos jobs]({fair_link('/employers/leidos')}) · [Space jobs for veterans]({fair_link('/space-jobs-for-veterans')})"]
    if now >= FAIR_END:
        write(FAIR + ".md", ["# " + title, "", "This event has ended. You can still check both employers for new openings.", ""] + more)
        return []
    day = now.date()
    read = dt.date.fromisoformat(index["builtAt"][:10])
    live = {j["path"]: j for j in jobs} if read in (day, day - dt.timedelta(days=1)) else {}
    lines = ["# " + title, "",
             "**Boeing and Leidos** are on the exhibitor list. Apply before a deadline, even if your conversation comes later. Keep the job number and ask about the team or its next opening.", "",
             "**Tuesday, 11 a.m. to 3 p.m. Central, online.** Free for U.S. veterans, transitioning service members, Guard and Reserve members and military spouses. On RecruitMilitary, open **Job Fairs**, select the January 26 national fair and choose **Register Now**. Check **All Exhibitors** before you log in.", "",
             "SpaceJobs.Now checked the roster on December 30, 2026. This independent shortlist covers openings at participating employers. Ask which ones the representatives handle. Each job has its own citizenship and clearance rules.", ""]
    count = 0
    for employer, role, posted_on, req, until, clearance, fit, ask in FAIR_ROLES:
        j = live.get(f"/jobs/{employer}/{role}")
        if not j or (j.get("postedAt") or "")[:10] != posted_on or clearance not in j.get("codes", []):
            continue
        if until and day > dt.date.fromisoformat(until):
            continue
        if not count:
            lines += [f"## Openings checked {read:%B} {read.day}, {read.year}", "",
                      "These roles require U.S. citizenship. SCI means sensitive compartmented information. Check the full posting for every requirement and confirm the role is still accepting applications.", ""]
        count += 1
        closes = "No fixed closing date listed" if not until else f"Apply by January {dt.date.fromisoformat(until).day}"
        lines += [f"### {cell(j['company'])} · [{cell(j['title'])}]({fair_link(j['path'])})", "",
                  " · ".join(filter(None, [f"**{closes}**", req, cell(j.get("where")), pay_of(j)])), "",
                  fit, "", f"**A question to take to the fair**\n\n> {ask}", ""]
    lines += ["## Check both employers for new jobs", ""] + more + ["",
              "Save one example of a problem you solved, the test you ran and what changed. Leave out sensitive details. If a job has closed, give the recruiter its number and ask which team hires for similar work."]
    write(FAIR + ".md", lines, title, "Boeing and Leidos roles, qualifications and questions for veterans and military spouses meeting recruiters online.")
    return [FAIR]


# First jobs are an editorial companion, never counted in the experienced jobs or CSV.
# Import eligibility and pay from the live employer-checked list. Keep the link
# to that list if RSS is unavailable, with no saved copies of expired openings.
TRAINING = "paid-aerospace-training"
TRAINING_URL = f"{SITE}/{TRAINING}?utm_source=github&utm_medium=aerospace-engineering-list&utm_campaign=paid-training"
TRAINING_FEED = f"{SITE}/rss/jobs.xml?list=paid-training&source=github"


def training_page(today):
    title = "Paid aerospace training jobs without a college degree"
    rows = []
    available = False
    try:
        req = urllib.request.Request(TRAINING_FEED, headers={"User-Agent": "spacejobs-github-list"})
        with urllib.request.urlopen(req, timeout=30) as r:
            channel = ET.fromstring(r.read(512_000)).find("channel")
        if channel is None or channel.findtext("link") != f"{SITE}/{TRAINING}":
            raise ValueError("Training feed not available")
        available = True
        for item in channel.findall("item"):
            url = item.findtext("link", "")
            if not url.startswith(f"{SITE}/{TRAINING}?opening=") or any(c in url for c in "() <>\n"):
                continue
            name, detail = (cell(item.findtext(key, "")) for key in ("title", "description"))
            if name and detail:
                rows.extend([f"## {name}", "", detail, "", f"[Check availability and apply for {name}]({url})", ""])
    except (OSError, ValueError, ET.ParseError) as error:
        print("Training feed unavailable:", type(error).__name__)
    lines = ["# " + title, "", "Start with a paid job at a supplier that teaches you on the shop floor. Some shops serve several industries. A welding trainee job can require classes before you start.", ""]
    if available:
        lines += [f"[Check the live list]({TRAINING_URL}) · [Follow by RSS]({TRAINING_FEED}) · [Experienced jobs](README.md)", ""]
    if rows:
        lines += [f"Checked {today:%b} {today.day}, {today.year}. Each link checks the opening again when you visit.", ""] + rows
    else:
        lines += ["No openings could be verified at the last update. Check back for new listings.", ""]
    lines += ["## What to put on a first application", "",
              "Use one example from class, a repair or a home project. Name the tool, how you checked the result and a safety step you followed. If you have welding training, include your program dates and the processes you used. Check the shift and commute before you apply."]
    write(TRAINING + ".md", lines, title, "First paid shop jobs at aerospace suppliers, with hourly pay, location, training and entry requirements.")
    return [TRAINING]


def training_link(here=""):
    return [f"**Starting without experience?** [Paid shop training without a college degree]({here}{TRAINING}.md) lists first jobs separately, with pay and the classes each requires.", ""]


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

    # Every way to a job that has enough of them for a page: its state, its specialty, the two together, its town, its employer.
    what = CONFIG["what"][0].upper() + CONFIG["what"][1:]
    pages = fair_page(jobs, index, now) + training_page(today)
    kind_of = lambda j: j["kind"]
    in_state = lambda code, kind=None: f"states/{slug(STATE_NAME[code])}" + (f"/{kind}" if kind else "")
    states = grouped(jobs, state_of)
    kinds = grouped(jobs, kind_of)
    towns = grouped(jobs, lambda j: place_of(j) if all(place_of(j)) else None)
    hirers = grouped(jobs, lambda j: (j["employer"], j["company"]))
    of_state = {code: grouped(own, kind_of) for code, own in states}
    town_entry = lambda t, own: (f"cities/{slug(t[0] + ' ' + t[1])}", f"{t[0]}, {t[1]}", len(own))
    for code, own in states:
        name = STATE_NAME[code]
        pages += table_page(in_state(code), f"{what} in {name}", own,
                            f"A job in several places is listed under the first one its posting names. More: [space jobs in {name}]({link('/states/' + slug(name))}).", today,
                            [("By specialty", [(in_state(code, k), FIELDS[k], len(v)) for k, v in of_state[code]]), ("By city", [town_entry(t, v) for t, v in towns if t[1] == code][:40])])
        for kind, some in of_state[code]:
            pages += table_page(in_state(code, kind), f"{FIELDS[kind]} jobs in {name} for people with experience", some,
                                f"[All of {name}]({'../' + slug(name)}.md), or [{FIELDS[kind]} in every state](../../specialties/{kind}.md).", today)
    for kind, own in kinds:
        pages += table_page(f"specialties/{kind}", f"{FIELDS[kind]} jobs for people with experience", own, f"[The same work with filters]({link('/roles/' + kind)}).", today,
                            [("By state", [(in_state(code, kind), STATE_NAME[code], len(v)) for code, _ in states for k, v in of_state[code] if k == kind])])
    for (town, code), own in towns:
        pages += table_page(f"cities/{slug(town + ' ' + code)}", f"{what} in {cell(town)}, {code}", own, f"[All of {STATE_NAME[code]}](../{in_state(code)}.md).", today)
    for (key, name), own in hirers:
        pages += table_page(f"employers/{key}", f"{cell(name)}: open jobs for engineers and technicians with experience", own,
                            f"More about the employer: [pay, places and all its jobs]({link('/employers/' + key)}).", today)

    for folder, title, entries in (("cities", f"{what}, by city", [town_entry(t, own) for t, own in towns]),
                                   ("employers", f"{what}, by employer", [(f"employers/{key}", name, len(own)) for (key, name), own in hirers])):
        write(f"{folder}/README.md", [f"# {title}", "", f"With {FEWEST} open jobs or more, the most first. Updated {today:%b} {today.day}, {today.year}. [The whole list](../README.md)", ""]
              + [f"- [{cell(words)}]({path.split('/')[-1]}.md) ({n:,})" for path, words, n in entries])  # no front matter: with it, the list's web copy serves no page at the folder's address
        pages.append(f"{folder}/README")

    said = {}
    for j in jobs:
        if j.get("says"):
            said[j["says"]] = said.get(j["says"], 0) + 1

    head = [
        f"# {CONFIG['title']}", "", CONFIG["intro"], "",
        f"**{len(jobs):,} open jobs at {len(companies)} employers, {with_pay:,} with the pay in the posting. Updated {today:%b} {today.day}, {today.year}.**", "",
        f"[SpaceJobs.Now]({link('/')}), a free job board for the space industry, reads each employer's own careers site every night, and this list follows twice a day. A job leaves it when the employer takes it down. Each link opens the job's page: the whole posting, what it asks for and how to apply.", "",
    ]
    head += training_link()
    head += fair_notice(now)
    head += ["**Jump to:** " + ", ".join(f"[{name}](#{anchor(name)}) ({len(own):,})" for name, own in sections) + ", [by state](#by-state), [by city](#by-city), [employers](#employers), [who may apply](#who-may-apply)", ""]
    head += ["## By state", "", "By the first place each posting names. Each state's page goes on by specialty and by city.", "", listed([(in_state(code), STATE_NAME[code], len(own)) for code, own in states]), "",
             "## By city", "", listed([town_entry(t, own) for t, own in towns][:40]) + f", and [every city](cities/README.md) ({len(towns):,}).", "",
             "## Employers", "", listed([(f"employers/{key}", name, len(own)) for (key, name), own in hirers][:40]) + f", and [every employer](employers/README.md) ({len(hirers):,}).", ""]
    head += ["**Go further on SpaceJobs.Now:** " + ", ".join(f"[{words}]({link(path)})" for path, words in CONFIG["pages"]), ""]

    foot = []
    foot += ["", "## Who may apply", "", "What each posting itself states, read line by line. A US person is a US citizen, a green card holder, a refugee or someone with asylum. Where a posting states nothing, many defense employers still limit the job, so ask before you count on it.", "",
             "| Who may apply | Open jobs here |", "|---|---|"]
    foot += [f"| {says} | {n:,} |" for says, n in sorted(said.items(), key=lambda x: -x[1])]
    foot += ["", f"Which jobs a passport and a visa leave open: [check yours]({link('/space-jobs-non-us-citizens')}).", "",
             "## Our other lists", ""] + [f"- [{words}]({url})" for url, words in OTHERS]
    foot += ["", "## The list as data", "", "[data/jobs.csv](data/jobs.csv) holds every job of the list. Free to reuse with credit to SpaceJobs.Now (CC BY 4.0).", "",
             "An employer we should read? Open an issue with its careers page."]

    def heading(name, own, shown=0):
        kind = next(k for k, label in FIELDS.items() if label == name)
        near = [(in_state(code, kind), STATE_NAME[code], len(v)) for code, _ in states for k, v in of_state[code] if k == kind][:5]
        return ["", f"## {name}", "", f"{shown:,} of the {len(own):,} open, each employer's newest first. All of them: [{name}](specialties/{kind}.md). By state: {listed(near)}.", ""] + HEAD

    shell = [line for name, own in sections for line in heading(name, own)]
    rows = share_out([(name, in_turn(own)) for name, own in sections], SHOWN_BYTES - size(head) - size(foot) - size(shell), today)
    body = []
    for (name, own), shown in zip(sections, rows):
        body += heading(name, own, len(shown)) + shown
    write("README.md", head + body[1:] + foot)

    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "jobs.csv"), "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["company", "job", "where", "state", "pay", "who_may_apply", "specialty", "level", "posted", "url"])
        for j in sorted(jobs, key=lambda j: j["path"]):  # by address, so a day's change is the lines that changed
            out.writerow([cell(j["company"]), cell(j["title"]), j.get("where") or "", state_of(j) or "", pay_of(j), j.get("says") or "", FIELDS[j["kind"]], LEVEL_WORD[j["level"]], (j.get("postedAt") or "")[:10], SITE + j["path"]])
    kept = set(pages)
    for folder in ("states", "specialties", "cities", "employers"):  # a page whose jobs are gone goes too
        for at, _, files in os.walk(os.path.join(ROOT, folder)):
            for old in files:
                if os.path.relpath(os.path.join(at, old), ROOT)[:-3] not in kept:
                    os.remove(os.path.join(at, old))
    longest = max(size(open(os.path.join(ROOT, f), encoding="utf-8").read().split("\n")) for f in ["README.md"] + [p + ".md" for p in pages])
    if longest > SHOWN_BYTES + 4_000:
        raise SystemExit(f"a page is {longest:,} characters long as it is read: keeping the last list")
    base = f"https://{OWNER}.github.io/{REPO}/"
    write("data/pages.txt", [base] + [base + re.sub(r"README$", "", p) for p in pages])
    write("_config.yml", [f"title: \"{CONFIG['title']}\"", f"description: \"{CONFIG['intro']}\"", "theme: jekyll-theme-primer", f"url: https://{OWNER}.github.io", f"baseurl: /{REPO}",
                          "plugins:", "  - jekyll-seo-tag", "  - jekyll-sitemap", "  - jekyll-relative-links", "exclude:", "  - scripts", "  - data/pages.txt"])
    print(f"{REPO}: {len(jobs):,} jobs, {len(companies)} employers, {sum(map(len, rows)):,} rows in README, the longest page {longest:,} characters as it is read, {len(pages)} pages")


if __name__ == "__main__":
    if REPO not in LISTS:
        raise SystemExit(f"no list is named {REPO}: {', '.join(LISTS)}")
    CONFIG = LISTS[REPO]
    main()
