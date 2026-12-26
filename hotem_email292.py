"""Branded transactional HOTEM email; no outside image requests or tracking."""
from pathlib import Path
from html import escape
import base64
import re
from email.message import EmailMessage

LOGO_PATH = Path(__file__).resolve().with_name("hotem_email_logo.png")
LOGO_CID = "hotem-logo"
COPY = {
    "register": ("Verify your email", "Welcome, Hero!<br>Enter the code below in HOTEM: Arrows to secure your account and begin your adventure.", "YOUR VERIFICATION CODE"),
    "reset": ("Reset your password", "Hello, Hero!<br>Enter the code below in HOTEM: Arrows to set a new password and regain access to your account.", "YOUR PASSWORD RESET CODE"),
    "invite": ("Your invitation awaits", "Welcome, Hero!<br>You have been invited to join HOTEM: Arrows. Enter your invitation code in the game to create your account.", "YOUR INVITATION CODE"),
}
TEMPLATE = '<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="light dark"><title>__SUBJECT__</title><style>\nbody{margin:0;padding:0;background:#0b1325;font-family:Arial,Helvetica,sans-serif;-webkit-text-size-adjust:100%}\n@media only screen and (max-width:480px){.outer{padding:12px 10px!important}.inner{padding:24px 20px!important}.heading{font-size:26px!important}.code{font-size:35px!important;letter-spacing:5px!important}}\n</style></head>\n<body style="margin:0;background:#0b1325;color:#e9eef8;font-family:Arial,Helvetica,sans-serif">\n<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#0b1325"><tr><td align="center" class="outer" style="padding:32px 20px">\n<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:540px;background:#142039;border:1px solid #ae8c43;border-radius:18px;overflow:hidden">\n<tr><td align="center" style="padding:28px 22px 22px;background:#09162a;border-bottom:1px solid #765f36">\n__LOGO__\n<p style="font-size:13px;color:#f1d99a;margin:13px 0 0;line-height:1.5">Heroes of the Eternal Maze</p>\n</td></tr>\n<tr><td class="inner" style="padding:32px 36px 28px;text-align:center">\n<h1 class="heading" style="font-size:30px;line-height:1.2;margin:0 0 15px;color:#ffe4a1;font-weight:bold">__HEADING__</h1>\n<p style="font-size:16px;line-height:1.6;color:#dce5f5;margin:0 0 26px">__INTRO__</p>\n<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:separate"><tr><td align="center" style="background:#0b172c;border:1px solid #c9a458;border-radius:12px;padding:20px 10px 17px">\n<p style="font-size:12px;letter-spacing:2px;font-weight:bold;color:#e8cb83;margin:0 0 12px">__LABEL__</p>\n<p class="__CODE_CLASS__" style="font-family:Arial,Helvetica,sans-serif;font-weight:bold;__CODE_STYLE__;line-height:1.25;overflow-wrap:anywhere;word-break:break-all;color:#7ce8ff;margin:0;user-select:all">__CODE__</p>\n<p style="font-size:13px;color:#c3d0e2;margin:12px 0 0">Expires in <strong style="color:#ffe4a1">20 minutes</strong></p>\n</td></tr></table>\n<p style="font-size:14px;line-height:1.6;color:#b8cae2;margin:23px 0 0">For your security, never share this code.<br>If you did not request it, you can ignore this email.</p>\n</td></tr>\n<tr><td align="center" style="padding:21px 20px 23px;border-top:1px solid #675838;background:#0c172a">\n<p style="font-size:14px;font-style:italic;color:#e9cc85;margin:0 0 9px">Infinite Challenges. Eternal Glory.</p>\n<p style="font-size:12px;line-height:1.5;color:#a6b4cb;margin:0">HOTEM: Arrows &bull; Account Security<br>Automated message &bull; Please do not reply</p>\n</td></tr>\n</table>\n\n</td></tr></table></body></html>'

def build_email(code, purpose):
    heading, intro, label = COPY[purpose]
    subject = "HOTEM: Arrows — " + heading
    short = bool(re.fullmatch(r"[0-9]{6}", code))
    style = "font-size:44px;letter-spacing:8px" if short else "font-size:18px;letter-spacing:0"
    try:
        logo = LOGO_PATH.read_bytes()
    except OSError:
        # Never interrupt account verification if branding asset is missing.
        logo = None
    logo_html = (
        '<img src="cid:hotem-logo" width="472" alt="HOTEM: Arrows" style="display:block;width:100%;max-width:472px;height:auto;border:0;margin:0 auto">'
        if logo else
        '<p style="font-weight:bold;color:#ffe4a1;font-size:25px;margin:0">HOTEM: Arrows</p>'
    )
    values = {
        "__SUBJECT__": escape(subject), "__HEADING__": escape(heading),
        "__INTRO__": intro, "__LABEL__": escape(label), "__CODE__": escape(code),
        "__CODE_STYLE__": style, "__CODE_CLASS__": "code" if short else "legacy-code",
        "__LOGO__": logo_html,
    }
    html = re.sub(r"__[A-Z_]+__", lambda m: values[m.group(0)], TEMPLATE)
    text = (f"HOTEM: Arrows — {heading}\n\n"
            + intro.replace("<br>", "\n") + f"\n\n{label.title()}:\n{code}\n\n"
            + "Expires in 20 minutes. Never share this code. If you did not request it, ignore this message.\n\n"
            + "Infinite Challenges. Eternal Glory.\nHOTEM: Arrows — Account Security")
    return subject, text, html, logo

def resend_payload(sender, recipient, code, purpose):
    subject, text, html, logo = build_email(code, purpose)
    payload = {"from": sender, "to": [recipient], "subject": subject, "text": text, "html": html}
    if logo:
        payload["attachments"] = [{"filename": "hotem-logo.png",
                                   "content": base64.b64encode(logo).decode("ascii"),
                                   "content_id": LOGO_CID}]
    return payload

def smtp_message(sender, recipient, code, purpose):
    subject, text, html, logo = build_email(code, purpose)
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, recipient, subject
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    if logo:
        msg.get_payload()[-1].add_related(logo, maintype="image", subtype="png",
                                         cid=f"<{LOGO_CID}>", disposition="inline")
    return msg
