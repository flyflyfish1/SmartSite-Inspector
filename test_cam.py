import cv2
import time
print("Testing DirectShow (DSHOW)")
cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
time.sleep(1)
if cap.isOpened():
    ret, frame = cap.read()
    if ret:
        print("DSHOW OK, shape:", frame.shape)
    else:
        print("DSHOW Opened but read failed")
cap.release()

print("Testing MSMF (Default)")
cap2 = cv2.VideoCapture(0)
time.sleep(1)
if cap2.isOpened():
    ret, frame = cap2.read()
    if ret:
        print("MSMF OK, shape:", frame.shape)
    else:
        print("MSMF Opened but read failed")
cap2.release()
