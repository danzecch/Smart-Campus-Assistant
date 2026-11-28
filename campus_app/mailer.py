"""Real email sending over SMTP (settings in .env). Every email is also logged in the outbox table."""
import os, smtplib, ssl, threading, mimetypes
from email.message import EmailMessage
from datetime import datetime
import db

def _tls():
    """TLS context with certifi's CA bundle (python.org builds on macOS ship without system CAs)."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


SKIP_DOMAINS = ("example.com", "example.org", "example.net")   # demo bookings: never mailed


def configured():
    return all(os.getenv(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"))


def send(to_addr, subject, body, kind="info", attachment=None):
    """Queue an email: logged immediately, sent in the background."""
    ts = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    if to_addr.lower().split("@")[-1] in SKIP_DOMAINS:
        status, err = "skipped", "demo address (example.com) – not sent"
    elif not configured():
        status, err = "not sent", "SMTP not configured in .env"
    else:
        status, err = "sending", None
    mid = db.x("INSERT INTO emails (ts, to_addr, subject, body, attachment, kind, status, error) "
               "VALUES (?,?,?,?,?,?,?,?)", (ts, to_addr, subject, body, attachment, kind, status, err))
    if status == "sending":
        threading.Thread(target=_deliver, args=(mid, to_addr, subject, body, attachment), daemon=True).start()
    return mid


def _deliver(mid, to_addr, subject, body, attachment):
    try:
        msg = EmailMessage()
        msg["From"] = os.getenv("MAIL_FROM") or os.getenv("SMTP_USER")
        msg["To"] = to_addr
        msg["Subject"] = subject
        msg.set_content(body)
        if attachment:
            path = os.path.join(db.HERE, "data", "uploads", attachment)
            if os.path.exists(path):
                ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
                main, sub = ctype.split("/", 1)
                with open(path, "rb") as f:
                    msg.add_attachment(f.read(), maintype=main, subtype=sub, filename=attachment)
        host, port = os.getenv("SMTP_HOST"), int(os.getenv("SMTP_PORT", "587"))
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=_tls(), timeout=20) as s:
                s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD")); s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as s:
                s.starttls(context=_tls())
                s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD")); s.send_message(msg)
        db.x("UPDATE emails SET status='sent', error=NULL WHERE id=?", (mid,))
    except Exception as e:  # noqa: BLE001 – report any SMTP problem in the outbox
        db.x("UPDATE emails SET status='failed', error=? WHERE id=?", (str(e)[:300], mid))
