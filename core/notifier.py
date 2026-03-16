"""
邮件通知模块 - 从环境变量读取配置，不硬编码敏感信息
"""
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage
import threading
import os
from dotenv import load_dotenv

load_dotenv()  # 从项目根目录的 .env 文件加载配置

class EmailNotifier:
    def __init__(self):
        self.sender_email    = os.getenv("EMAIL_SENDER", "")
        self.sender_password = os.getenv("EMAIL_PASSWORD", "")
        self.receiver_email  = os.getenv("EMAIL_RECEIVER", "")
        self.smtp_server     = "smtp.qq.com"
        self.smtp_port       = 465
        self._disabled       = False
        
    def is_configured(self):
        return bool(self.sender_email and self.sender_password and self.receiver_email)

    def _send_email_async(self, subject, body, image_path):
        if not self.is_configured() or getattr(self, '_disabled', False):
            return
            
        try:
            msg = MIMEMultipart()
            msg['From'] = self.sender_email
            msg['To'] = self.receiver_email
            msg['Subject'] = subject
            
            msg.attach(MIMEText(body, 'plain'))
            
            if image_path and os.path.exists(image_path):
                with open(image_path, 'rb') as f:
                    img_data = f.read()
                image = MIMEImage(img_data, name=os.path.basename(image_path))
                msg.attach(image)
                
            server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port)
            server.login(self.sender_email, self.sender_password)
            server.send_message(msg)
            server.quit()
            print(f"[Email] 告警邮件发送成功 → {self.receiver_email}")
        except Exception as e:
            print(f"[Email] 发送失败: {e}")
            error_msg = str(e).lower()
            if "connection unexpectedly closed" in error_msg or "timeout" in error_msg or "timed out" in error_msg:
                print(f"[Email] ⚠️ 检测到 SMTP 端口尝试受阻，为防止刷屏干扰主程序，邮件通知功能已自动暂停。")
                self._disabled = True

    def send_alert(self, description, image_path):
        subject = "[车间安全] 检测到安全违规事件"
        body = (f"紧急通知：监控区域内检测到安全违规。\n\n"
                f"违规描述：{description}\n\n"
                f"请立即查看监控画面及附件截图。")
        thread = threading.Thread(
            target=self._send_email_async,
            args=(subject, body, image_path),
            daemon=True
        )
        thread.start()

notifier = EmailNotifier()
