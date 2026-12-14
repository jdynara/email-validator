"""mailprobe: a free email validator. Asks each domain's mail server whether a mailbox exists.

It never sends an email: it stops at the RCPT step of SMTP.

    mailprobe leads.csv                 # column "email", writes leads.checked.csv + leads.ok.csv
    mailprobe leads.csv --column Email  # a different column name
    mailprobe --email someone@example.com --email other@example.org

Results:
    ok        the server accepted the address
    bad       the server says the mailbox does not exist
    catchall  the server accepts any address, so this one can't be told apart
    nomx      the domain has no mail server
    invalid   the address is not written correctly
    unknown   no clear answer (blocked, greylisted, timeout)

Needs outbound port 25. Many home and cloud networks block it; then every result is "unknown".
"""
import argparse
import csv
import random
import re
import smtplib
import socket
import string
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SYNTAX = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")
NO_SUCH = re.compile(r"5\.1\.[1-3]|no such|does not exist|unknown|not found|no mailbox|invalid recipient", re.I)


def mx_hosts(domain):
    try:
        import dns.resolver  # dnspython, if installed
        answers = dns.resolver.resolve(domain, "MX", lifetime=10)
        return [str(r.exchange).rstrip(".") for r in sorted(answers, key=lambda r: r.preference)]
    except ImportError:
        pass
    except Exception:
        return []
    out = subprocess.run(["nslookup", "-type=mx", domain], capture_output=True, text=True, timeout=30).stdout
    found = re.findall(r"preference = (\d+), mail exchanger = (\S+)", out)
    if not found:
        found = re.findall(r"mail exchanger = (\d+) (\S+)", out)
    return [h.rstrip(".") for _, h in sorted(found, key=lambda x: int(x[0]))]


def check_domain(item, helo=None):
    domain, emails = item
    try:
        hosts = mx_hosts(domain)
        if not hosts:
            return [(e, "nomx", "no MX record") for e in emails]
        ip = socket.getaddrinfo(hosts[0], 25, socket.AF_INET)[0][4][0]  # IPv4: IPv6 port 25 often hangs
        with smtplib.SMTP(ip, 25, local_hostname=helo or socket.getfqdn(), timeout=10) as s:
            s.ehlo_or_helo_if_needed()
            s.mail("<>")
            fake = "".join(random.choices(string.ascii_lowercase, k=14)) + "@" + domain
            catchall = s.rcpt(fake)[0] in (250, 251)
            out = []
            for e in emails:
                code, raw = s.rcpt(e)
                msg = raw.decode("utf-8", "replace")[:150]
                if code in (250, 251):
                    result = "catchall" if catchall else "ok"
                elif code in (550, 551, 553) and NO_SUCH.search(msg):
                    result = "bad"
                else:
                    result = "unknown"
                out.append((e, result, f"{code} {msg}"))
            return out
    except Exception as ex:
        return [(e, "unknown", type(ex).__name__) for e in emails]


def validate(emails, threads=12, helo=None, progress=None):
    """Check a list of addresses. Returns [(email, result, detail)] in no fixed order."""
    results, by_domain = [], defaultdict(list)
    for e in dict.fromkeys(x.strip() for x in emails if x and x.strip()):
        if SYNTAX.match(e):
            by_domain[e.split("@")[1].lower()].append(e)
        else:
            results.append((e, "invalid", "bad syntax"))
    with ThreadPoolExecutor(threads) as pool:
        for n, group in enumerate(pool.map(lambda it: check_domain(it, helo), by_domain.items()), 1):
            results += group
            if progress:
                progress(n, len(by_domain), group)
    return results


def main(argv=None):
    ap = argparse.ArgumentParser(description="Free email validator (SMTP RCPT check, sends nothing).")
    ap.add_argument("csv", nargs="?", help="CSV file with an email column")
    ap.add_argument("--column", default="email", help="name of the email column (default: email)")
    ap.add_argument("--email", action="append", default=[], help="check one address (repeatable)")
    ap.add_argument("--threads", type=int, default=12)
    ap.add_argument("--helo", help="hostname to greet mail servers with (default: this machine's name)")
    ap.add_argument("--keep", default="ok", help="results kept in the .ok.csv file, comma-separated (default: ok)")
    a = ap.parse_args(argv)

    if a.email:
        for e, res, detail in validate(a.email, a.threads, a.helo):
            print(f"{e}\t{res}\t{detail}")
        return 0
    if not a.csv:
        ap.error("give a CSV file or --email")

    src = Path(a.csv)
    with open(src, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        print("empty file"); return 1
    col = next((k for k in rows[0] if k.strip().lower() == a.column.lower()), None)
    if not col:
        print(f"no '{a.column}' column; columns are: {', '.join(rows[0])}"); return 1

    def progress(n, total, _):
        if n % 50 == 0 or n == total:
            print(f"{n} of {total} domains", flush=True)

    results = validate([r[col] for r in rows], a.threads, a.helo, progress)
    by_email = {e: (res, detail) for e, res, detail in results}
    keep = {k.strip() for k in a.keep.split(",")}

    checked = src.with_name(src.stem + ".checked.csv")
    good = src.with_name(src.stem + ".ok.csv")
    fields = list(rows[0]) + ["check_result", "check_detail"]
    with open(checked, "w", newline="", encoding="utf-8") as f1, open(good, "w", newline="", encoding="utf-8") as f2:
        w1, w2 = csv.DictWriter(f1, fieldnames=fields), csv.DictWriter(f2, fieldnames=list(rows[0]))
        w1.writeheader(); w2.writeheader()
        for r in rows:
            res, detail = by_email.get((r[col] or "").strip(), ("invalid", "empty"))
            w1.writerow({**r, "check_result": res, "check_detail": detail})
            if res in keep:
                w2.writerow(r)
    print(dict(Counter(res for res, _ in by_email.values())))
    print(f"wrote {checked.name} and {good.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
