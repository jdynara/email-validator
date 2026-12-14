<h1 align="center">mailprobe</h1>

<p align="center"><strong>Check if an email address is real, for free, without sending anything.</strong></p>

<p align="center">
One Python file. No API key, no signup, no per-check fees.<br>
It asks the domain's own mail server whether the mailbox exists, then hangs up before a message is ever sent.
</p>

<p align="center">
  <img alt="Python 3.9+" src="https://img.shields.io/badge/python-3.9%2B-1f6feb?logo=python&logoColor=white">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-1f6feb">
  <img alt="Dependencies: none" src="https://img.shields.io/badge/dependencies-none-1f6feb">
</p>

---

```text
$ mailprobe leads.csv
50 of 212 domains
100 of 212 domains
150 of 212 domains
212 of 212 domains
{'ok': 141, 'catchall': 38, 'bad': 17, 'unknown': 9, 'nomx': 4, 'invalid': 3}
wrote leads.checked.csv and leads.ok.csv
```

## Why

Paid verifiers charge per address to do something your own machine can do: open a connection to the
recipient's mail server and ask. Bounces wreck a sending domain's reputation, so cleaning a list before a
cold campaign matters. It shouldn't cost a subscription.

## How it works

For each domain, mailprobe:

1. Looks up the MX record to find the mail server.
2. Connects on port 25 and starts an SMTP conversation (`HELO`, `MAIL FROM:<>`).
3. Asks about a random made-up address first. If the server accepts that, it accepts everything (a catch-all).
4. Asks about each real address with `RCPT TO` and reads the answer.
5. Disconnects. **No `DATA` command is ever sent, so no email is ever delivered.**

Addresses are grouped by domain, so a list of 1,000 addresses at 300 companies opens 300 connections, 12 at a time.

## Install

```bash
pip install git+https://github.com/jdynara/email-validator
# optional, faster and cross-platform DNS:
pip install "mailprobe[dns] @ git+https://github.com/jdynara/email-validator"
```

Or skip installing: download [`mailprobe.py`](mailprobe.py) and run `python mailprobe.py`.

## Use

```bash
# A CSV with an "email" column. Every other column is kept.
mailprobe leads.csv

# A different column name
mailprobe contacts.csv --column "Work Email"

# Keep catch-alls in the clean file too
mailprobe leads.csv --keep ok,catchall

# A few addresses straight from the terminal
mailprobe --email jane@example.com --email sales@example.org
```

It writes two files next to yours:

| File | What's in it |
|---|---|
| `leads.checked.csv` | every row, plus `check_result` and `check_detail` (the server's own reply) |
| `leads.ok.csv` | only the rows you chose to keep, same columns as the input, ready to upload |

From Python:

```python
from mailprobe import validate

for email, result, detail in validate(["jane@example.com", "nope@example.com"]):
    print(email, result)
```

## Results

| Result | Meaning | Send to it? |
|---|---|---|
| `ok` | The server accepted the mailbox. | Yes |
| `catchall` | The server accepts any address, so this one can't be told apart. | Only if the business published it |
| `bad` | The server says the mailbox doesn't exist. | No |
| `nomx` | The domain has no mail server. | No |
| `invalid` | The address isn't written correctly. | No |
| `unknown` | No clear answer: blocked, greylisted or timed out. | Try again later |

## Limits, honestly

- **Port 25 must be open.** Many home ISPs and most cloud hosts block outbound port 25. If every result comes
  back `unknown`, that's why. Run it from a network that allows it.
- **Google Workspace and Microsoft 365 hide the truth for many domains.** Lots of business domains on them
  answer as catch-alls, and Microsoft often drops connections from residential IPs. Those addresses come back
  `catchall` or `unknown`, never a false `ok`.
- **Greylisting** servers answer "try later" on first contact. Run the same file again later to resolve some `unknown`s.
- **Go easy.** Checking thousands of addresses at one domain from one IP looks like abuse. The defaults stay
  polite; don't crank `--threads` against a single provider.

## Tests

```bash
pip install pytest
pytest
```

The tests use a fake mail server, so they run offline.

## License

MIT. Made by [Dynara Digital](https://dynaradigital.com).
