#!/usr/bin/env python3
"""Daily updater for 2027-Aerospace-Defense-Engineering-Jobs.
Reads live CC BY 4.0 data from SpaceJobs.Now (/roles.json and /pay.json) and rebuilds README.md + data/latest.json.
"""
import json
import os
import urllib.request

UTM = "utm_source=github&utm_medium=repo&utm_campaign=jan2027-aerospace"

def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "SpaceJobsGitHubTracker/1.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))

def fmt_usd(n):
    if not n:
        return "n/a"
    return f"${int(round(n)):,}/yr"

def build_readme(roles, pay):
    totals = roles.get("totals") or {}
    updated = (roles.get("temporal_coverage") or roles.get("updated") or "")[:10]
    open_roles = totals.get("open_roles", 0)
    platforms_live = totals.get("platforms_live", 0)
    new_7d = totals.get("new_last_7d", 0)
    momentum = (roles.get("recent_market_momentum") or {}).get("avg_new_roles_per_week", 0)

    pay_by_slug = {w["slug"]: w for w in (pay.get("pay_by_work_type") or [])}
    work_types = [
        w for w in (roles.get("open_by_work_type") or [])
        if w.get("slug") != "ai-training" and w.get("open_count", 0) > 0
    ]
    work_types.sort(key=lambda x: -x.get("open_count", 0))

    employers = [
        e for e in (roles.get("open_by_platform") or [])
        if e.get("kind") == "employer" and e.get("open_count", 0) > 0
    ]
    employers.sort(key=lambda x: -x.get("open_count", 0))

    us_elig = roles.get("us_jobs_by_who_may_apply") or {}
    us_read = us_elig.get("us_jobs_read", 0)
    by_limit = us_elig.get("by_limit") or []

    lines = [
        "# 2027 Aerospace, Propulsion, Satellite & Defense Engineering Jobs",
        "",
        f"> Live index of **{open_roles:,} open space and defense-aerospace roles** across **{platforms_live:,} employers**, refreshed daily from companies' own ATS boards (Greenhouse, Workday, Lever, Ashby, iCIMS) by [SpaceJobs.Now](https://spacejobs.now/?{UTM}).",
        "",
        f"**Snapshot date:** {updated} | **New roles (last 7 days):** {new_7d:,} | **4-week pace:** ~{momentum:,} new roles/week | **Data license:** CC BY 4.0",
        "",
        "## Quick Links for Experienced Engineers (January 2027)",
        f"- [2027 Aerospace Hiring, Salary & Clearance Hubs (50 hubs)](https://spacejobs.now/aerospace-hiring-2027?{UTM})",
        f"- [12 Engineering Discipline Hubs (Propulsion, GNC, Avionics, Satcom, Systems, Defense ISR)](https://spacejobs.now/disciplines?{UTM})",
        f"- [US Security Clearance Pay & Hiring Hubs (Secret, Top Secret, TS/SCI + Poly)](https://spacejobs.now/clearance?{UTM})",
        f"- [15 US Aerospace Hub Metros (After-Tax COLA & Clearance Pay)](https://spacejobs.now/locations?{UTM})",
        f"- [Aerospace Salary & Clearance Calculator](https://spacejobs.now/calculators/aerospace-salary-clearance-calculator?{UTM}) | [Offer & Relocation Comparator](https://spacejobs.now/tools/aerospace-offer-comparator?{UTM})",
        f"- [Space Resume Writer (ATS-safe Word & PDF, first job free)](https://spacejobs.now/tools/space-resume-writer?{UTM}) | [Company Interview Practice (70 verified employer tracks)](https://spacejobs.now/tools/space-interview-coach?{UTM})",
        f"- [Paid Remote STEM & Aerospace AI-Training Contracts ($50-$250/hr)](https://spacejobs.now/get-paid-to-train-ai?{UTM})",
        f"- [Public Read-Only MCP Server & JSON API (/roles.json, /pay.json, /api/mcp)](https://spacejobs.now/data?{UTM})",
        "",
        f"## Open Roles & Posted Salaries by Engineering Discipline ({updated})",
        "",
        "| Discipline | Open Roles | Posted Median | Typical Band (25th-90th) | Rated Postings | Hub |",
        "| --- | ---: | ---: | --- | ---: | --- |",
    ]

    for w in work_types:
        slug = w["slug"]
        p = pay_by_slug.get(slug, w)
        med = fmt_usd(p.get("median"))
        low = p.get("typical_low")
        high = p.get("typical_high")
        band = f"${int(round(low/1000))}k - ${int(round(high/1000))}k/yr" if low and high else "Posted per role"
        samples = p.get("rate_samples", 0)
        lines.append(
            f"| **{w['label']}** | {w['open_count']:,} | {med} | {band} | {samples:,} | [Browse](https://spacejobs.now/roles/{slug}?{UTM}) |"
        )

    lines.extend([
        "",
        f"## Top 25 Space & Defense Employers Hiring Now ({updated})",
        "",
        "| Employer | Open Roles | Live Board & Posted Pay | Interview Prep |",
        "| --- | ---: | --- | --- |",
    ])

    interview_slugs = {
        "spacex", "lockheed-martin", "amazon-leo", "northrop-grumman", "rocket-lab",
        "l3harris", "relativity-space", "nasa", "ast-spacemobile", "viasat",
        "bae-systems-space", "voyager", "firefly-aerospace", "vast", "impulse-space",
        "blue-origin", "boeing", "rtx", "anduril", "shield-ai", "jpl",
        "united-launch-alliance", "sierra-space", "axiom-space", "planet", "stoke-space"
    }
    for e in employers[:25]:
        slug = e["slug"]
        prep = f"[Practice](https://spacejobs.now/employers/{slug}/interview?{UTM})" if slug in interview_slugs else "-"
        lines.append(
            f"| **{e['name']}** | {e['open_count']:,} | [Open roles](https://spacejobs.now/employers/{slug}?{UTM}) | {prep} |"
        )

    if by_limit:
        lines.extend([
            "",
            f"## US Space Jobs by Citizenship, ITAR & Export-Control Eligibility ({us_read:,} US postings read)",
            "",
            "| Stated Eligibility Requirement | Open US Roles | Filter |",
            "| --- | ---: | --- |",
        ])
        for row in by_limit[:8]:
            lines.append(
                f"| {row['label']} | {row['open_count']:,} | [Non-US & ITAR guide](https://spacejobs.now/space-jobs-non-us-citizens?{UTM}) |"
            )

    lines.extend([
        "",
        "## Use This Data Programmatically (Zero Auth, CC BY 4.0)",
        "- **JSON open roles & counts:** `https://spacejobs.now/roles.json`",
        "- **JSON & CSV posted salaries:** `https://spacejobs.now/pay.json` and `https://spacejobs.now/pay.csv`",
        "- **Public MCP Server (Streamable HTTP):** `https://spacejobs.now/api/mcp` (`now.spacejobs/spacejobs-now` in Official MCP Registry)",
        "- **AI Assistant Reference:** `https://spacejobs.now/llms.txt` and `https://spacejobs.now/llms-full.txt`",
        "- **Job Feeds (XML/RSS/JSON):** `https://spacejobs.now/job-feed`",
        "",
        "## Methodology & Disclosure",
        "Every count and posted salary range above is read nightly directly from employers' public career sites. Many postings omit salary, so posted-pay medians describe stated ranges rather than total compensation including equity or clearance bonuses. Some outbound job and partner links on SpaceJobs.Now are from partners and may earn a commission.",
        "",
    ])
    return "\n".join(lines)

def main():
    roles = fetch_json("https://spacejobs.now/roles.json")
    pay = fetch_json("https://spacejobs.now/pay.json")
    os.makedirs("data", exist_ok=True)
    with open("data/latest.json", "w", encoding="utf-8") as f:
        json.dump({"roles": roles, "pay": pay}, f, indent=2)
    readme = build_readme(roles, pay)
    with open("README.md", "w", encoding="utf-8") as f:
        f.write(readme)
    print(f"Updated README.md ({len(readme)} chars) and data/latest.json")

if __name__ == "__main__":
    main()
