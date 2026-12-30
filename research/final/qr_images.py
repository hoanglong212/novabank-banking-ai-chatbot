"""40 synthetic QR images with known contents: 30 that must fill a payment slip and 10 that must not."""
import random
from binascii import crc_hqx

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
from reportlab.graphics.barcode import qrencoder

NOTES = ['Rent December', 'Lunch share', 'Book order', 'Gym fee', 'Class fund', 'Water bill share', 'Birthday gift', 'Taxi share']
STYLES = ['clean'] * 6 + ['small'] * 4 + ['jpeg'] * 4 + ['rotated'] * 6 + ['poster'] * 6 + ['blurred'] * 2 + ['dim'] * 2


def field(tag, value):
    return f'{tag}{len(value):02}{value}'


def vietqr(bin_, account, amount, note):
    target = field('00', 'A000000727') + field('01', field('00', bin_) + field('01', account)) + field('02', 'QRIBFTTA')
    body = field('00', '01') + field('01', '12' if amount else '11') + field('38', target) + field('53', '704')
    body += (field('54', str(amount)) if amount else '') + field('58', 'VN') + field('62', field('08', note)) + '6304'
    return body + f'{crc_hqx(body.encode(), 0xFFFF):04X}'


def draw(text):
    qr = qrencoder.QRCode(None, 1)
    qr.addData(text)
    qr.make()
    n = qr.getModuleCount()
    image = Image.new('RGB', ((n + 8) * 8,) * 2, 'white')
    pen = ImageDraw.Draw(image)
    for y in range(n):
        for x in range(n):
            if qr.isDark(y, x):
                pen.rectangle(((x + 4) * 8, (y + 4) * 8, (x + 5) * 8 - 1, (y + 5) * 8 - 1), fill='black')
    return image


def styled(image, style, rng):
    if style == 'small':
        return image.resize((image.width * 3 // 8,) * 2, Image.LANCZOS)
    if style == 'rotated':
        return image.rotate(rng.choice([-12, -8, -5, 5, 8, 12]), expand=True, fillcolor='white', resample=Image.BICUBIC)
    if style == 'poster':
        page = Image.new('RGB', (900, 1300), rng.choice(['#0b7a75', '#234', '#f2e8cf']))
        page.paste(image.resize((520, 520)), (rng.randint(60, 300), rng.randint(260, 640)))
        ImageDraw.Draw(page).text((80, 90), 'SCAN TO PAY - DEMO SHOP', fill='white')
        return page
    if style == 'blurred':
        return image.filter(ImageFilter.GaussianBlur(2))
    if style == 'dim':
        return ImageEnhance.Brightness(ImageEnhance.Contrast(image).enhance(.45)).enhance(.7)
    return image


def build(folder, seed, banks, signed):
    """banks: [(bin, shortName)]; signed(account, amount, note) returns a NovaBank payload made by the running bank."""
    rng, cases = random.Random(seed), []
    folder.mkdir(parents=True)

    def save(image, style, expected):
        name = f'{len(cases) + 1:02}.' + ('jpg' if style == 'jpeg' else 'png')
        image.save(folder / name, **({'quality': 35} if style == 'jpeg' else {}))
        cases.append({'file': name, 'style': style, 'expected': expected})

    for number, style in enumerate(STYLES):
        amount = None if number % 6 == 5 else rng.randint(2, 900) * 1000
        note = rng.choice(NOTES)
        if number % 3 == 2:
            amount = amount or 45000
            text, bank, account = signed('ACC-BOB-001', amount, note), 'NovaBank', 'ACC-BOB-001'
        else:
            bin_, bank = rng.choice(banks)
            account = ''.join(rng.choices('123456789', k=rng.randint(8, 14)))
            text = vietqr(bin_, account, amount, note)
        save(styled(draw(text), style, rng), style, {'bank': bank, 'account': account, 'amount': str(amount or ''), 'note': note})
    good = [vietqr(banks[0][0], '1234567890', 50000, 'Rent'), vietqr(banks[1][0], '9876543210', 70000, 'Gift')]
    for text in good + [good[0].replace('1234567890', '1234567899')]:  # changed after the checksum was made
        broken = text[:-4] + f'{int(text[-4:], 16) ^ 1:04X}' if text in good else text
        save(draw(broken), 'bad-checksum', None)
    for text in ('https://example.invalid/pay', 'Call the bank now', 'WIFI:S:demo;T:WPA;P:demo;;'):
        save(draw(text), 'not-a-payment', None)
    for colour in ('white', '#456'):
        save(Image.new('RGB', (600, 600), colour), 'no-code', None)
    for _ in range(2):
        page = Image.new('RGB', (1400, 700), 'white')
        for left, text in zip((20, 720), good):
            page.paste(draw(text).resize((640, 640)), (left, 30))
        save(page, 'two-codes', None)
    return cases
