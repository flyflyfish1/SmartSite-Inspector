"""
快速测试：发一封测试邮件到 1925454700@qq.com
"""
import sys
sys.path.insert(0, '.')
from core.notifier import notifier

print(f"发件人: {notifier.sender_email}")
print(f"收件人: {notifier.receiver_email}")
print(f"配置是否完整: {notifier.is_configured()}")

if notifier.is_configured():
    print("\n正在发送测试邮件，请稍等...")
    notifier.send_alert(
        description="【测试】Missing Helmet - ID:1 在禁区内被检测到未佩戴安全帽",
        image_path=None   # 无附图
    )
    import time
    time.sleep(4)  # 等邮件线程完成
    print("发送完成，请检查收件箱（也检查垃圾邮件夹）")
else:
    print("❌ 配置不完整，跳过发送")
