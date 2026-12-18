"""Configure the local Windows demo with a Gmail app password."""
from pathlib import Path
import re
import smtplib
import sys
import tkinter as tk
from tkinter import ttk
import webbrowser

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app import gmail


def save():
    address = sender.get().strip()
    password = ''.join(secret.get().split())
    if not re.fullmatch(r'[a-zA-Z0-9._+-]+@[a-zA-Z0-9.-]+', address) or len(password) != 16:
        status.set('Kiểm tra địa chỉ Gmail và mật khẩu ứng dụng 16 ký tự.')
        return
    status.set('Đang kiểm tra kết nối Gmail…')
    button.state(['disabled'])
    window.update_idletasks()
    try:
        gmail.configure(address, password)
    except smtplib.SMTPAuthenticationError:
        status.set('Gmail từ chối đăng nhập. Kiểm tra lại email và mật khẩu ứng dụng.')
    except (OSError, ValueError):
        status.set('Không thể kết nối Gmail hoặc lưu cấu hình. Vui lòng thử lại.')
    else:
        status.set('Đã kết nối Gmail. Bạn có thể đóng cửa sổ và đăng ký hoặc gửi lại thư.')
        button.configure(text='Đóng', command=window.destroy)
    finally:
        secret.delete(0, tk.END)
        button.state(['!disabled'])


window = tk.Tk()
window.title('NovaBank · Cấu hình Gmail')
frame = ttk.Frame(window, padding=24)
frame.pack(fill='both', expand=True)
ttk.Label(frame, text='Gửi email xác minh từ Gmail', font=('Segoe UI', 15, 'bold')).pack(anchor='w')
ttk.Label(frame, text='Địa chỉ Gmail gửi thư').pack(anchor='w', pady=(18, 4))
sender = ttk.Entry(frame, width=50, font=('Segoe UI', 11))
sender.pack(fill='x')
ttk.Label(frame, text='Mật khẩu ứng dụng Google (16 ký tự)').pack(anchor='w', pady=(14, 4))
secret = ttk.Entry(frame, show='•', font=('Segoe UI', 11))
secret.pack(fill='x')
ttk.Button(frame, text='Mở trang tạo mật khẩu ứng dụng', command=lambda: webbrowser.open(
    'https://myaccount.google.com/apppasswords')).pack(anchor='w', pady=10)
status = tk.StringVar(value='Thông tin được mã hóa bằng tài khoản Windows của bạn.')
ttk.Label(frame, textvariable=status, wraplength=390).pack(anchor='w', pady=8)
button = ttk.Button(frame, text='Kết nối và lưu', command=save)
button.pack(anchor='e')
sender.focus_set()
window.mainloop()
