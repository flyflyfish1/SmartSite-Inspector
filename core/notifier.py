import json
import os
import smtplib
import threading
import time
import urllib.parse
import urllib.request
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from dotenv import load_dotenv

load_dotenv()


class Notifier:
    def __init__(self):
        self.sender_email = os.getenv("EMAIL_SENDER", "")
        self.sender_password = os.getenv("EMAIL_PASSWORD", "")
        self.receiver_email = os.getenv("EMAIL_RECEIVER", "")

        self.wecom_webhook = os.getenv("WECOM_WEBHOOK", "")
        self.wecom_mentions = os.getenv("WECOM_MENTIONED_MOBILES", "")

        self.wecom_corp_id = os.getenv("WECOM_CORP_ID", "")
        self.wecom_agent_id = os.getenv("WECOM_AGENT_ID", "")
        self.wecom_app_secret = os.getenv("WECOM_APP_SECRET", "")
        self.wecom_touser = os.getenv("WECOM_TOUSER", "")

        self.smtp_server = "smtp.qq.com"
        self.smtp_port = 465
        self._email_disabled = False
        self._wecom_token = ""
        self._wecom_token_expire_at = 0.0

    def is_email_configured(self):
        return bool(self.sender_email and self.sender_password and self.receiver_email)

    def is_wecom_webhook_configured(self):
        return bool(self.wecom_webhook)

    def is_wecom_app_configured(self):
        return bool(self.wecom_corp_id and self.wecom_agent_id and self.wecom_app_secret and self.wecom_touser)

    def is_wecom_configured(self):
        return self.is_wecom_app_configured() or self.is_wecom_webhook_configured()

    def is_configured(self):
        return self.is_email_configured()

    def set_runtime_config(
        self,
        email: str | None = None,
        wecom_webhook: str | None = None,
        wecom_mentions: str | None = None,
        wecom_corp_id: str | None = None,
        wecom_agent_id: str | None = None,
        wecom_app_secret: str | None = None,
        wecom_touser: str | None = None,
    ):
        if email is not None:
            self.receiver_email = email.strip()
        if wecom_webhook is not None:
            self.wecom_webhook = wecom_webhook.strip()
        if wecom_mentions is not None:
            self.wecom_mentions = wecom_mentions.strip()
        if wecom_corp_id is not None:
            self.wecom_corp_id = wecom_corp_id.strip()
        if wecom_agent_id is not None:
            self.wecom_agent_id = wecom_agent_id.strip()
        if wecom_app_secret is not None:
            self.wecom_app_secret = wecom_app_secret.strip()
            self._wecom_token = ""
            self._wecom_token_expire_at = 0.0
        if wecom_touser is not None:
            self.wecom_touser = wecom_touser.strip()

    def _send_email_async(self, subject, body, image_path=None):
        if not self.is_email_configured() or self._email_disabled:
            return
        try:
            msg = MIMEMultipart()
            msg["From"] = self.sender_email
            msg["To"] = self.receiver_email
            msg["Subject"] = subject
            msg.attach(MIMEText(body, "plain", "utf-8"))

            if image_path and os.path.exists(image_path):
                with open(image_path, "rb") as file_obj:
                    img_data = file_obj.read()
                msg.attach(MIMEImage(img_data, name=os.path.basename(image_path)))

            server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port)
            server.login(self.sender_email, self.sender_password)
            server.send_message(msg)
            server.quit()
            print(f"[Email] sent -> {self.receiver_email}")
        except Exception as exc:
            print(f"[Email] send failed: {exc}")
            error_msg = str(exc).lower()
            if "connection unexpectedly closed" in error_msg or "timeout" in error_msg or "timed out" in error_msg:
                print("[Email] SMTP connection error, email notifications disabled temporarily.")
                self._email_disabled = True

    def _build_wecom_markdown(self, title: str, body: str):
        lines = [f"## {title}", ""]
        for line in str(body or "").splitlines():
            clean = line.strip()
            if not clean:
                continue
            lines.append(f"> {clean}")
        mentions = [item.strip() for item in self.wecom_mentions.split(",") if item.strip()]
        if mentions:
            lines.append("")
            lines.append("提醒对象: " + " ".join(f"<@{mobile}>" for mobile in mentions))
        return "\n".join(lines)

    def _http_post_json(self, url: str, payload: dict):
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            text = response.read().decode("utf-8", errors="ignore")
        return text

    def _http_get_json(self, url: str):
        with urllib.request.urlopen(url, timeout=10) as response:
            text = response.read().decode("utf-8", errors="ignore")
        return json.loads(text)

    def _get_wecom_access_token(self):
        if not self.is_wecom_app_configured():
            raise RuntimeError("WeCom app is not configured")
        now = time.time()
        if self._wecom_token and now < self._wecom_token_expire_at - 60:
            return self._wecom_token

        query = urllib.parse.urlencode(
            {
                "corpid": self.wecom_corp_id,
                "corpsecret": self.wecom_app_secret,
            }
        )
        url = f"https://qyapi.weixin.qq.com/cgi-bin/gettoken?{query}"
        data = self._http_get_json(url)
        if int(data.get("errcode", -1)) != 0:
            raise RuntimeError(f"WeCom token error: {data}")
        self._wecom_token = str(data.get("access_token") or "")
        expires_in = int(data.get("expires_in") or 7200)
        self._wecom_token_expire_at = now + expires_in
        return self._wecom_token

    def _post_wecom_webhook(self, payload: dict):
        if not self.is_wecom_webhook_configured():
            return
        text = self._http_post_json(self.wecom_webhook, payload)
        print(f"[WeCom webhook] sent -> {text}")

    def _send_wecom_webhook_async(self, title: str, body: str):
        if not self.is_wecom_webhook_configured():
            return
        try:
            payload = {
                "msgtype": "markdown",
                "markdown": {
                    "content": self._build_wecom_markdown(title, body),
                },
            }
            self._post_wecom_webhook(payload)
        except Exception as exc:
            print(f"[WeCom webhook] send failed: {exc}")

    def _send_wecom_app_sync(self, title: str, body: str, touser: str | None = None):
        token = self._get_wecom_access_token()
        url = f"https://qyapi.weixin.qq.com/cgi-bin/message/send?access_token={token}"
        content = f"{title}\n\n{body}".strip()
        payload = {
            "touser": (touser or self.wecom_touser).strip(),
            "msgtype": "text",
            "agentid": int(self.wecom_agent_id),
            "text": {
                "content": content[:2048],
            },
            "safe": 0,
        }
        text = self._http_post_json(url, payload)
        print(f"[WeCom app] sent -> {text}")

    def _send_wecom_app_async(self, title: str, body: str, touser: str | None = None):
        if not self.is_wecom_app_configured():
            return
        try:
            self._send_wecom_app_sync(title, body, touser=touser)
        except Exception as exc:
            print(f"[WeCom app] send failed: {exc}")

    def send_email(self, subject, body, image_path=None):
        thread = threading.Thread(
            target=self._send_email_async,
            args=(subject, body, image_path),
            daemon=True,
        )
        thread.start()

    def send_wecom(self, title, body):
        if self.is_wecom_app_configured():
            thread = threading.Thread(
                target=self._send_wecom_app_async,
                args=(title, body),
                daemon=True,
            )
            thread.start()
            return
        if self.is_wecom_webhook_configured():
            thread = threading.Thread(
                target=self._send_wecom_webhook_async,
                args=(title, body),
                daemon=True,
            )
            thread.start()

    def send_wecom_to_user(self, title: str, body: str, touser: str):
        if self.is_wecom_app_configured():
            thread = threading.Thread(
                target=self._send_wecom_app_async,
                args=(title, body, touser),
                daemon=True,
            )
            thread.start()
            return
        self.send_wecom(title, body)

    def send_text(self, subject, body, image_path=None):
        self.send_email(subject, body, image_path=image_path)

    def send_alert(self, description, image_path, subject=None, body=None):
        subject = subject or "[车间安全] 检测到安全预警事件"
        body = body or (
            "紧急通知：监控区域内检测到安全预警。\n\n"
            f"预警描述：{description}\n\n"
            "请立即查看监控画面并进行处置。"
        )
        if self.is_email_configured():
            self.send_email(subject, body, image_path=image_path)
        if self.is_wecom_configured():
            wecom_body = body
            if image_path:
                wecom_body += f"\n\n抓拍路径：{image_path}"
            self.send_wecom(subject, wecom_body)


notifier = Notifier()
