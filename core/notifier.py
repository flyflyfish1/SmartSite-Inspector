import os
import smtplib
import threading
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from dotenv import load_dotenv

load_dotenv()


class EmailNotifier:
    def __init__(self):
        self.sender_email = os.getenv("EMAIL_SENDER", "")
        self.sender_password = os.getenv("EMAIL_PASSWORD", "")
        self.receiver_email = os.getenv("EMAIL_RECEIVER", "")
        self.smtp_server = "smtp.qq.com"
        self.smtp_port = 465
        self._disabled = False

    def is_configured(self):
        return bool(self.sender_email and self.sender_password and self.receiver_email)

    def _send_email_async(self, subject, body, image_path=None):
        if not self.is_configured() or self._disabled:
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
            print(f"[Email] 邮件发送成功 -> {self.receiver_email}")
        except Exception as exc:
            print(f"[Email] 发送失败: {exc}")
            error_msg = str(exc).lower()
            if "connection unexpectedly closed" in error_msg or "timeout" in error_msg or "timed out" in error_msg:
                print("[Email] SMTP 连接异常，邮件通知已自动暂停。")
                self._disabled = True

    def send_text(self, subject, body, image_path=None):
        thread = threading.Thread(
            target=self._send_email_async,
            args=(subject, body, image_path),
            daemon=True,
        )
        thread.start()

    def send_alert(self, description, image_path, subject=None, body=None):
        subject = subject or "[车间安全] 检测到安全预警事件"
        body = body or (
            f"紧急通知：监控区域内检测到安全预警。\n\n"
            f"预警描述：{description}\n\n"
            f"请立即查看监控画面及附件截图。"
        )
        self.send_text(subject, body, image_path=image_path)


notifier = EmailNotifier()
