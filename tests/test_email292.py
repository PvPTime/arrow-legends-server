"""Royal verification email rendering and transports; never send real messages."""
import base64
import os
from pathlib import Path
from unittest.mock import patch
import pytest
from fastapi import HTTPException
from email import policy
from email.parser import BytesParser
import auth291
import hotem_email292 as email

@pytest.mark.parametrize("purpose,heading", [
    ("register", "Verify your email"),
    ("reset", "Reset your password"),
    ("invite", "Your invitation awaits"),
])
def test_all_resend_templates(purpose, heading):
    with patch.dict(os.environ, {"HOTEM_RESEND_API_KEY": "test-only",
                                  "HOTEM_EMAIL_FROM": "HOTEM <accounts@example.com>"}), patch("requests.post") as post:
        auth291.send_email("hero@example.com", "000042", purpose)
    args, kwargs = post.call_args
    assert args == ("https://api.resend.com/emails",)
    assert kwargs["headers"]["Authorization"] == "Bearer test-only"
    assert kwargs["timeout"] == 10
    payload = kwargs["json"]
    assert payload["from"] == "HOTEM <accounts@example.com>"
    assert payload["to"] == ["hero@example.com"]
    assert heading in payload["subject"] and "000042" not in payload["subject"]
    for key in ("text", "html"):
        assert heading in payload[key]
        assert "000042" in payload[key]
        assert "20 minutes" in payload[key]
        assert "Infinite Challenges. Eternal Glory." in payload[key]
        assert "never share" in payload[key].lower()
    assert "cid:hotem-logo" in payload["html"]
    assert "data:image" not in payload["html"]
    assert "Design preview" not in payload["html"]
    assert "__CODE__" not in payload["html"]
    a = payload["attachments"][0]
    assert a["filename"] == "hotem-logo.png"
    assert a["content_id"] == email.LOGO_CID
    assert base64.b64decode(a["content"]) == email.LOGO_PATH.read_bytes()
    assert base64.b64decode(a["content"]).startswith(b"\x89PNG\r\n\x1a\n")
    post.return_value.raise_for_status.assert_called_once()

def test_legacy_and_safe_html():
    _, text, html, _ = email.build_email("ab" * 16, "register")
    assert "ab" * 16 in text and "ab" * 16 in html
    assert 'class="legacy-code"' in html
    assert "font-size:18px;letter-spacing:0" in html
    _, _, html, _ = email.build_email("<img src=x>", "register")
    assert "&lt;img src=x&gt;" in html and "<img src=x>" not in html

def test_branding_missing_does_not_break_email():
    with patch.object(email, "LOGO_PATH", Path("/missing/hotem.png")):
        payload = email.resend_payload("a@example.com", "b@example.com", "000042", "register")
        assert "attachments" not in payload
        assert "cid:" not in payload["html"]
        assert "HOTEM: Arrows" in payload["html"] and "000042" in payload["html"]

def test_smtp_inline_and_alternatives():
    with patch.dict(os.environ, {"HOTEM_RESEND_API_KEY": "", "HOTEM_SMTP_HOST": "smtp.example.com",
                                  "HOTEM_SMTP_FROM": "accounts@example.com", "HOTEM_SMTP_PORT": "465",
                                  "HOTEM_SMTP_USER": ""}), patch("smtplib.SMTP_SSL") as smtp:
        auth291.send_email("hero@example.com", "000042", "invite")
    msg = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
    decoded = BytesParser(policy=policy.default).parsebytes(msg.as_bytes())
    assert decoded.get_content_type() == "multipart/alternative"
    assert "000042" in decoded.get_body(preferencelist=("plain",)).get_content()
    assert "000042" in decoded.get_body(preferencelist=("html",)).get_content()
    related = [p for p in decoded.walk() if p.get_content_type() == "image/png"]
    assert len(related) == 1
    assert related[0]["Content-ID"] == "<hotem-logo>"
    assert related[0].get_content_disposition() == "inline"
    assert related[0].get_payload(decode=True) == email.LOGO_PATH.read_bytes()

def test_resend_error_keeps_safe_generic_message():
    with patch.dict(os.environ, {"HOTEM_RESEND_API_KEY": "test-only", "HOTEM_EMAIL_FROM": "accounts@example.com"}), patch("requests.post") as post:
        post.return_value.raise_for_status.side_effect = RuntimeError("provider secret")
        with pytest.raises(HTTPException) as err:
            auth291.send_email("hero@example.com", "000042", "reset")
        assert err.value.status_code == 503
        assert "provider secret" not in err.value.detail and "000042" not in err.value.detail
