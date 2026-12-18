"""Windows-local Gmail credentials and verification mail transport."""
import ctypes
from ctypes import wintypes
from email.message import EmailMessage
import json
import os
from pathlib import Path
import smtplib
import ssl
import tempfile


class Blob(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('data', ctypes.c_void_p)]


def windows_protect(data, *, decrypt=False):
    source = ctypes.create_string_buffer(data)
    incoming = Blob(len(data), ctypes.addressof(source))
    result = Blob()
    crypto = ctypes.windll.crypt32
    operation = crypto.CryptUnprotectData if decrypt else crypto.CryptProtectData
    if not operation(ctypes.byref(incoming), None, None, None, None, 1, ctypes.byref(result)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))


def credentials_file():
    return Path(os.environ['LOCALAPPDATA']) / 'NovaBank' / 'credentials' / 'gmail.dpapi'


def enabled():
    return (os.environ.get('NOVABANK_LOCAL_GMAIL') == '1' and os.name == 'nt'
            and os.environ.get('BANK_WORKER_ENABLED', 'true').lower() == 'true')


def configured():
    return enabled() and credentials_file().is_file()


def connect():
    return smtplib.SMTP_SSL('smtp.gmail.com', 465, context=ssl.create_default_context(), timeout=12)


def configure(address, password):
    with connect() as smtp:
        smtp.login(address, password)
    path = credentials_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    encrypted = windows_protect(json.dumps([address, password]).encode())
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(encrypted)
    os.replace(temp.name, path)


def send_verification(recipient, action_path, origin):
    if not origin.startswith('http://127.0.0.1:') or not origin.rsplit(':', 1)[1].isdigit():
        raise ValueError('Expected a local NovaBank origin')
    sender, password = json.loads(windows_protect(credentials_file().read_bytes(), decrypt=True))
    message = EmailMessage()
    message['From'] = f'NovaBank Demo <{sender}>'
    message['To'] = recipient
    message['Subject'] = 'Verify your email for NovaBank Demo'
    message.set_content(
        'Open this link on the computer running NovaBank, then select Verify email.\n\n'
        f'{origin}{action_path}\n\n'
        'The link expires in 24 hours. Only the latest link works.\n'
        'If you did not register for this demo, ignore this email.'
    )
    with connect() as smtp:
        smtp.login(sender, password)
        smtp.send_message(message, from_addr=sender, to_addrs=[recipient])
