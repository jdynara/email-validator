import mailprobe as ev


class FakeSMTP:
    """Pretends to be a mail server that knows exactly one mailbox."""
    known = {"real@example.com"}
    catchall = False

    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def ehlo_or_helo_if_needed(self): pass
    def mail(self, sender): pass

    def rcpt(self, addr):
        if self.catchall or addr in self.known:
            return 250, b"2.1.5 OK"
        return 550, b"5.1.1 The email account that you tried to reach does not exist"


def patch(monkeypatch, catchall=False, mx=("mx.example.com",)):
    FakeSMTP.catchall = catchall
    monkeypatch.setattr(ev, "mx_hosts", lambda d: list(mx))
    monkeypatch.setattr(ev.socket, "getaddrinfo", lambda *a, **k: [(None, None, None, None, ("192.0.2.1", 25))])
    monkeypatch.setattr(ev.smtplib, "SMTP", FakeSMTP)


def results(emails):
    return {e: r for e, r, _ in ev.validate(emails, threads=2)}


def test_ok_and_bad(monkeypatch):
    patch(monkeypatch)
    assert results(["real@example.com", "nobody@example.com"]) == {
        "real@example.com": "ok", "nobody@example.com": "bad"}


def test_catchall(monkeypatch):
    patch(monkeypatch, catchall=True)
    assert results(["real@example.com"]) == {"real@example.com": "catchall"}


def test_no_mx(monkeypatch):
    patch(monkeypatch, mx=())
    assert results(["a@example.org"]) == {"a@example.org": "nomx"}


def test_syntax_and_dedupe(monkeypatch):
    patch(monkeypatch)
    out = ev.validate(["bad@@x", "real@example.com", "real@example.com", ""], threads=2)
    assert sorted(r for _, r, _ in out) == ["invalid", "ok"]


def test_csv_files(monkeypatch, tmp_path):
    patch(monkeypatch)
    src = tmp_path / "leads.csv"
    src.write_text("name,Email\nA,real@example.com\nB,nobody@example.com\n", encoding="utf-8")
    assert ev.main([str(src), "--column", "email"]) == 0
    checked = (tmp_path / "leads.checked.csv").read_text(encoding="utf-8")
    ok = (tmp_path / "leads.ok.csv").read_text(encoding="utf-8")
    assert "real@example.com,ok" in checked and "nobody@example.com,bad" in checked
    assert "real@example.com" in ok and "nobody@example.com" not in ok
