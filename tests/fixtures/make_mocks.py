#!/usr/bin/env python3
"""Build mock shipping-label PDFs (Vinted/InPost/Evri-style A4, US Letter, ...) for testing label-crop.

All names and addresses are made up. The 4x6 label artwork is deliberately
dense (barcodes, QR, address blocks, routing boxes, logo-like shapes) so a
test print is comparable in size to a real carrier label. Very small jobs
have been observed to sit in a SATO CG412DT receive buffer over raw socket
9100 until the next job arrives; a full-size mock avoids that when testing.
"""
from __future__ import annotations

import math
import zlib
from pathlib import Path

from pikepdf import Dictionary, Name, Pdf, Stream

HERE = Path(__file__).resolve().parent
A4 = (595.28, 841.89)
LETTER = (612.0, 792.0)
# ~6x4 inches, matching a typical carrier label XObject
LABEL_W, LABEL_H = 432.0, 288.0

# QR version 4 (33x33), error M, contents: https://example.com/mock/VINTEST123456789GB
QR_MATRIX = [
    "111111101011000111110011001111111",
    "100000100010110100101101001000001",
    "101110101010100000101001101011101",
    "101110101101100001100001101011101",
    "101110100001100011111111101011101",
    "100000101100101001111110001000001",
    "111111101010101010101010101111111",
    "000000001010000111100111100000000",
    "010101111100100010000101011101101",
    "101100000000111101001100111100000",
    "000111111011100000110110011110101",
    "000101000011011100100100100011000",
    "110111110000001100111111011111010",
    "000010011100011100100100010010011",
    "011010111001101111000001011111010",
    "010100001001100100000110001000010",
    "010101101010110011111100101010110",
    "101011010000001010101101110101010",
    "001111110101101011000100011000101",
    "001001001010011101001101000100011",
    "000101111000000001110111000010001",
    "011101010011000011111010001001111",
    "111010101100111011010110101001101",
    "010000011001101000100101001001000",
    "100111111110011000001100111110100",
    "000000001100000000011011100011001",
    "111111101000110101001010101011110",
    "100000101100100100001100100010001",
    "101110100011101110101100111111011",
    "101110101111111001110110001011110",
    "101110100100001001100110010010001",
    "100000101001111010000100100000000",
    "111111100100100011010101110010110",
]

# Code 128 patterns: 6 run lengths (bar/space/...) for values 0-105, 7 for stop (106).
_C128 = [
    "212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312",
    "132212", "221213", "221312", "231212", "112232", "122132", "122231", "113222",
    "123122", "123221", "223211", "221132", "221231", "213212", "223112", "312131",
    "311222", "321122", "321221", "312212", "322112", "322211", "212123", "212321",
    "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
    "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121",
    "313121", "211331", "231131", "213113", "213311", "213131", "311123", "311321",
    "331121", "312113", "312311", "332111", "314111", "221411", "431111", "111224",
    "111422", "121124", "121421", "141122", "141221", "112214", "112412", "122114",
    "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
    "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112",
    "421211", "212141", "214121", "412121", "111143", "111341", "131141", "114113",
    "114311", "411113", "411311", "113141", "114131", "311141", "411131", "211412",
    "211214", "211232", "2331112",
]


def _font(pdf: Pdf) -> Dictionary:
    return pdf.make_indirect(
        Dictionary(Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica)
    )


def _bold(pdf: Pdf) -> Dictionary:
    return pdf.make_indirect(
        Dictionary(Type=Name.Font, Subtype=Name.Type1, BaseFont=Name("/Helvetica-Bold"))
    )


def _esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")



def _text(font: str, size: float, x: float, y: float, text: str, fill: str | None = None) -> str:
    """Place a single line with an absolute text matrix (not a relative Td)."""
    color = fill if fill else "0 0 0"
    return (
        f"q {color} rg BT /{font} {size} Tf 1 0 0 1 {x:.2f} {y:.2f} Tm "
        f"({_esc(text)}) Tj ET Q"
    )

def _code128_modules(data: str) -> list[int]:
    """Return bar/space run lengths (in modules) for Code 128B, including start/checksum/stop."""
    start = 104  # Start Code B
    values = [ord(ch) - 32 for ch in data]
    if any(v < 0 or v > 95 for v in values):
        raise ValueError(f"Code 128B cannot encode {data!r}")
    checksum = (start + sum((i + 1) * v for i, v in enumerate(values))) % 103
    codes = [start, *values, checksum, 106]
    runs: list[int] = []
    for code in codes:
        runs.extend(int(d) for d in _C128[code])
    return runs


def _barcode_ops(data: str, x: float, y: float, width: float, height: float) -> str:
    runs = _code128_modules(data)
    total = sum(runs)
    unit = width / total
    ops = ["0 0 0 rg"]
    pos = x
    for i, run in enumerate(runs):
        w = run * unit
        if i % 2 == 0:  # bar
            ops.append(f"{pos:.3f} {y:.3f} {w:.3f} {height:.3f} re f")
        pos += w
    return "\n".join(ops)


def _image_xobject(pdf: Pdf, width: int, height: int, data: bytes, bits: int = 8) -> Stream:
    return Stream(
        pdf,
        zlib.compress(data, 9),
        Dictionary(
            Type=Name.XObject,
            Subtype=Name.Image,
            Width=width,
            Height=height,
            ColorSpace=Name.DeviceGray,
            BitsPerComponent=bits,
            Filter=Name.FlateDecode,
        ),
    )


def _qr_image(pdf: Pdf, scale: int = 12, quiet: int = 4) -> Stream:
    """1-bit QR image, black modules on white, with a quiet zone."""
    n = len(QR_MATRIX)
    dim = (n + 2 * quiet) * scale
    row_bytes = (dim + 7) // 8
    buf = bytearray(row_bytes * dim)  # 0 = black in a raw bitmap... we want 1=white
    # Fill white (all bits 1)
    for i in range(len(buf)):
        buf[i] = 0xFF

    def set_black(px: int, py: int) -> None:
        # PDF image y=0 is the bottom row; matrix row 0 is the top.
        bit_y = py
        i = bit_y * row_bytes + (px // 8)
        buf[i] &= ~(0x80 >> (px % 8))

    for my, row in enumerate(QR_MATRIX):
        for mx, ch in enumerate(row):
            if ch != "1":
                continue
            x0 = (mx + quiet) * scale
            y0 = (my + quiet) * scale
            for dy in range(scale):
                for dx in range(scale):
                    set_black(x0 + dx, y0 + dy)
    return _image_xobject(pdf, dim, dim, bytes(buf), bits=1)


def _banner_image(pdf: Pdf, width_pt: float, height_pt: float, dpi: int = 320) -> Stream:
    """Decorative 8-bit banner: guilloche + mock carrier mark. Unique enough not to flatten to a few KB."""
    w = max(8, int(width_pt * dpi / 72))
    h = max(8, int(height_pt * dpi / 72))
    pix = bytearray(w * h)
    for y in range(h):
        for x in range(w):
            # Light paper with a fine guilloche so the stream stays reasonably large
            nx = x / w
            ny = y / h
            wave = (
                math.sin(nx * 38 + math.sin(ny * 22) * 1.7)
                + math.sin(ny * 47 + nx * 9)
                + math.sin((nx + ny) * 63)
                + math.sin((nx * 3 - ny * 5) * 29)
            )
            # 0=black, 255=white; keep it light so it does not steal the dark-corner marker
            val = 232 + int(18 * math.sin(wave * 1.4)) + int((x * 13 + y * 37) % 7) - 3
            pix[y * w + x] = max(210, min(250, val))

    def fill_rect(x0, y0, x1, y1, color):
        x0, x1 = max(0, int(x0)), min(w, int(x1))
        y0, y1 = max(0, int(y0)), min(h, int(y1))
        for y in range(y0, y1):
            row = y * w
            for x in range(x0, x1):
                pix[row + x] = color

    def disk(cx, cy, r, color, inner=None):
        r2 = r * r
        ir2 = inner * inner if inner else -1
        for y in range(max(0, int(cy - r)), min(h, int(cy + r) + 1)):
            for x in range(max(0, int(cx - r)), min(w, int(cx + r) + 1)):
                d = (x - cx) ** 2 + (y - cy) ** 2
                if d <= r2 and d >= ir2:
                    pix[y * w + x] = color

    # Stylised "carrier mark" on the left: rings + a chevron, not a real logo
    cy = h / 2
    disk(h * 0.55, cy, h * 0.42, 40, inner=h * 0.30)
    disk(h * 0.55, cy, h * 0.22, 40)
    # Chevron pointing right
    for y in range(h):
        dist = abs(y - cy) / (h * 0.28)
        if dist <= 1:
            x0 = h * 0.95
            x1 = h * 1.22 - dist * h * 0.22
            fill_rect(x0, y, x1, y + 1, 30)

    return _image_xobject(pdf, w, h, bytes(pix), bits=8)


def _label_form(pdf: Pdf, width: float, height: float, caption: str) -> Stream:
    """A filled shipping label with border, addresses, barcodes, QR, routing boxes.

    A solid 48x48 black square in the label's top-right corner is the orientation
    marker that tests/check.py looks for. Keep it there.
    """
    qr = _qr_image(pdf)
    # Banner sits in the header, left of the orientation marker
    banner_w = max(40, width - 86)
    banner_h = 44 if height >= 360 else 32
    banner = _banner_image(pdf, banner_w, banner_h)

    tracking = "VINTEST123456789GB"
    routing = "EX1 2PL"
    ref = "MOCK-ORDER-0001"

    # Vertical layout, tighter on short (4x4) labels
    top = height
    header_bottom = top - 78
    route_h = 54 if height >= 360 else 44
    route_top = header_bottom - 6
    route_bot = route_top - route_h
    qr_size = 78 if height >= 360 else 62
    addr_top = route_bot - 8
    barcode_h = 46 if height >= 360 else 36
    footer_h = 36 if height >= 360 else 28
    barcode2_h = 32 if height >= 360 else 24
    # Stack from the bottom so the barcodes always fit
    footer_bot = 8
    footer_top = footer_bot + footer_h
    bar2_bot = footer_top + 16
    bar2_top = bar2_bot + barcode2_h
    bar1_bot = bar2_top + 18
    bar1_top = bar1_bot + barcode_h
    addr_bot = bar1_top + 10

    # Left address column; QR on the right, below the orientation marker
    qr_x = width - 12 - qr_size
    qr_y = min(addr_top - qr_size, height - 70 - 8 - qr_size)
    if qr_y < addr_bot:
        qr_y = addr_bot
    addr_right = qr_x - 10

    lines: list[str] = []
    # Background and outer border
    lines.append("q")
    lines.append(f"0.98 0.98 1 rg 0 0 {width:.2f} {height:.2f} re f")
    lines.append(f"0 0 0 RG 2.2 w 3 3 {width-6:.2f} {height-6:.2f} re S")
    lines.append("Q")

    # Header banner image (light guilloche + mock mark)
    lines.append(f"q {banner_w:.2f} 0 0 {banner_h:.2f} 8 {height-8-banner_h:.2f} cm /ImBanner Do Q")

    # Header rule
    lines.append("q 0 0 0 RG 1 w")
    lines.append(f"8 {header_bottom:.2f} m {width-8:.2f} {header_bottom:.2f} l S")
    lines.append("Q")

    # Routing boxes: service + zone + large postcode (filled centre box, not a corner)
    box_gap = 6
    box_w1 = width * 0.30
    box_w2 = width * 0.18
    box_w3 = width - 16 - box_w1 - box_w2 - 2 * box_gap
    bx = 8
    lines.append("q 0 0 0 RG 1.4 w")
    lines.append(f"{bx:.2f} {route_bot:.2f} {box_w1:.2f} {route_h:.2f} re S")
    lines.append(f"{bx+box_w1+box_gap:.2f} {route_bot:.2f} {box_w2:.2f} {route_h:.2f} re S")
    # Dark routing box with white text lives in the middle of the label, not a corner
    lines.append("0 0 0 rg")
    lines.append(
        f"{bx+box_w1+box_w2+2*box_gap:.2f} {route_bot:.2f} {box_w3:.2f} {route_h:.2f} re f"
    )
    lines.append("Q")

    # Address frame
    lines.append("q 0 0 0 RG 0.8 w")
    lines.append(f"8 {addr_bot:.2f} {addr_right-8:.2f} {addr_top-addr_bot:.2f} re S")
    lines.append("Q")

    # QR (and a thin frame)
    lines.append("q 0 0 0 RG 0.8 w")
    lines.append(f"{qr_x-2:.2f} {qr_y-2:.2f} {qr_size+4:.2f} {qr_size+4:.2f} re S")
    lines.append("Q")
    lines.append(f"q {qr_size:.2f} 0 0 {qr_size:.2f} {qr_x:.2f} {qr_y:.2f} cm /ImQR Do Q")

    # Two Code 128 barcodes
    bar_x, bar_w = 14, width - 28
    lines.append(_barcode_ops(tracking, bar_x, bar1_bot, bar_w, barcode_h))
    lines.append(_barcode_ops(ref, bar_x + 20, bar2_bot, bar_w - 40, barcode2_h))

    # Caption, addresses, routing text, footer — Tm is absolute, Td is not
    cap_size = 13 if width < 300 else 14
    lines.append(_text("FB", cap_size, 86, height - 28, caption))
    lines.append(_text("F1", 7, 86, height - 39, "MOCKSHIP  STANDARD  4x6"))

    service_label = "TRACKED 48"
    zone_label = "ZONE 4"
    lines.append(_text("F1", 7, bx + 6, route_top - 12, "SERVICE"))
    lines.append(_text("FB", 12, bx + 6, route_bot + 12, service_label))
    lines.append(_text("F1", 7, bx + box_w1 + box_gap + 6, route_top - 12, "SORT"))
    lines.append(_text("FB", 12, bx + box_w1 + box_gap + 6, route_bot + 12, zone_label))
    pc_x = bx + box_w1 + box_w2 + 2 * box_gap + 8
    lines.append(_text("F1", 7, pc_x, route_top - 12, "ROUTE TO", fill="1 1 1"))
    lines.append(_text("FB", 18, pc_x, route_bot + 10, routing, fill="1 1 1"))

    # Addresses — all fake. Each block starts with Tm; Td steps down from there.
    to_size = 10 if height >= 360 else 9
    lines.append("q 0 0 0 rg BT")
    lines.append(f"/F1 7 Tf 1 0 0 1 14 {addr_top-12:.2f} Tm (SHIP TO) Tj")
    lines.append(f"/FB {to_size} Tf 0 -14 Td (Jane Example) Tj")
    lines.append("/F1 10 Tf 0 -12 Td (123 Sample Street) Tj")
    lines.append("0 -12 Td (Testtown, EX1 2PL) Tj")
    lines.append("0 -12 Td (United Kingdom) Tj")
    lines.append("0 -14 Td (Tel 01632 960000) Tj")
    lines.append("ET Q")
    from_y = addr_top - 100
    if from_y < addr_bot + 28:
        from_y = addr_bot + 36
    lines.append("q 0 0 0 rg BT")
    lines.append(f"/F1 7 Tf 1 0 0 1 14 {from_y:.2f} Tm (FROM) Tj")
    lines.append("/F1 9 Tf 0 -11 Td (Example Seller) Tj")
    lines.append("0 -11 Td (1 Sample Road, Testville, TS2 3AB) Tj")
    lines.append("ET Q")

    lines.append(_text("FB", 10, bar_x, bar1_bot - 12, tracking))
    lines.append(_text("F1", 7, bar_x, bar2_bot - 10, f"REF  {ref}   WT  0.50 kg   PIECES  1/1"))
    lines.append(_text("F1", 7, 12, footer_top - 10, "MOCK LABEL  -  NOT A REAL SHIPMENT"))
    lines.append(_text("F1", 7, 12, footer_top - 20,
                       "Leave at a mock locker. This sheet uses only fictional names and addresses."))
    if height >= 300:
        lines.append(_text("F1", 7, 12, footer_top - 30,
                           "No postage paid. For software tests only. Do not affix to a parcel."))

    # Orientation marker: solid black square in the label's top-right corner.
    # tests/check.py asserts this is the darkest corner after crop + rotate.
    lines.append(f"q 0 0 0 rg {width-70:.2f} {height-70:.2f} 48 48 re f Q")

    content = ("\n".join(lines) + "\n").encode()
    return Stream(
        pdf,
        content,
        Dictionary(
            Type=Name.XObject,
            Subtype=Name.Form,
            BBox=[0, 0, width, height],
            Resources=Dictionary(
                Font=Dictionary(F1=_font(pdf), FB=_bold(pdf)),
                XObject=Dictionary(ImQR=qr, ImBanner=banner),
            ),
        ),
    )


def write_landscape_xobject(path: Path) -> None:
    """A4 with a 4x6 portrait label placed sideways — the common InPost case.

    The Form XObject itself is 4x6 portrait (text upright in form space). It is
    drawn with a 90-degree clockwise CTM so it sits as a 6x4 landscape box on
    the A4 sheet (text appears sideways). Crop + 270 then stands it back up.
    """
    pdf = Pdf.new()
    page = pdf.add_blank_page(page_size=A4)
    # Portrait form: 288 x 432 (4x6)
    form = _label_form(pdf, LABEL_H, LABEL_W, "VINTED  INPOST")
    decoy = Stream(
        pdf,
        b"q 0.95 0.95 0.95 rg 0 0 595.28 841.89 re f Q\n",
        Dictionary(Type=Name.XObject, Subtype=Name.Form, BBox=[0, 0, 595.28, 841.89], Resources=Dictionary()),
    )
    f1 = _font(pdf)
    page.Resources = Dictionary(
        XObject=Dictionary(Lb1=form, Bg=decoy),
        Font=Dictionary(F1=f1),
    )
    # 90 CW matrix [0 -1 1 0 80 688] places the 4x6 form as a 6x4 box at (80,400)
    page.Contents = Stream(
        pdf,
        b"q /Bg Do Q\n"
        b"q 0 -1 1 0 80 688 cm /Lb1 Do Q\n"
        b"BT /F1 12 Tf 50 800 Td (Vinted shipping document - A4 sheet) Tj\n"
        b"0 -16 Td (Instructions: take this parcel to an InPost locker.) Tj\n"
        b"0 -16 Td (MOCK DOCUMENT - fictional addresses only. Not a real shipment.) Tj ET\n",
    )
    pdf.save(path)
    print(f"wrote {path}")


def write_portrait_xobject(path: Path) -> None:
    """A4 with a portrait 4x6 Form XObject, already upright."""
    pdf = Pdf.new()
    page = pdf.add_blank_page(page_size=A4)
    form = _label_form(pdf, LABEL_H, LABEL_W, "VINTED  EVRI")
    f1 = _font(pdf)
    page.Resources = Dictionary(
        XObject=Dictionary(Lb1=form),
        Font=Dictionary(F1=f1),
    )
    page.Contents = Stream(
        pdf,
        b"q 1 0 0 1 72 200 cm /Lb1 Do Q\n"
        b"BT /F1 12 Tf 50 800 Td (Vinted shipping document - portrait label) Tj\n"
        b"0 -16 Td (MOCK DOCUMENT - fictional addresses only. Not a real shipment.) Tj ET\n",
    )
    pdf.save(path)
    print(f"wrote {path}")


def write_ink_only(path: Path) -> None:
    """A4 with a 4x6 label drawn directly (no Form XObject) for the ink fallback."""
    pdf = Pdf.new()
    page = pdf.add_blank_page(page_size=A4)
    f1 = _font(pdf)
    fb = _bold(pdf)
    page.Resources = Dictionary(Font=Dictionary(F1=f1, FB=fb))
    # Draw a portrait 4x6 inch box at (100, 220)
    x, y, w, h = 100, 220, 288, 432
    page.Contents = Stream(
        pdf,
        f"""
q
0.96 0.96 0.98 rg {x} {y} {w} {h} re f
0 0 0 RG 3 w {x+3} {y+3} {w-6} {h-6} re S
0 0 0 rg
{x+20} {y+40} 248 60 re f
Q
BT
/FB 18 Tf {x+16} {y+h-36} Td (VINTED  ROYAL MAIL) Tj
/F1 12 Tf 0 -22 Td (Tracking  MOCKRM000111222GB) Tj
0 -20 Td (Drawn directly, no Form XObject) Tj
0 -20 Td (Jane Example, 123 Sample Street, Testtown) Tj
ET
BT /F1 12 Tf 50 800 Td (Vinted A4 sheet with a drawn 4x6 label) Tj ET
""".encode(),
    )
    pdf.save(path)
    print(f"wrote {path}")


def write_already_4x6(path: Path) -> None:
    """An already-cropped 4x6 portrait PDF (reprint / pass-through)."""
    pdf = Pdf.new()
    page = pdf.add_blank_page(page_size=(288, 432))
    f1 = _font(pdf)
    page.Resources = Dictionary(Font=Dictionary(F1=f1))
    page.Contents = Stream(
        pdf,
        b"q 0 0 0 RG 2 w 4 4 280 424 re S Q\n"
        b"BT /F1 16 Tf 20 400 Td (Already 4x6 portrait) Tj ET\n",
    )
    pdf.save(path)
    print(f"wrote {path}")


def write_no_label(path: Path) -> None:
    """A4 with only sparse text — must fail detection."""
    pdf = Pdf.new()
    page = pdf.add_blank_page(page_size=A4)
    f1 = _font(pdf)
    page.Resources = Dictionary(Font=Dictionary(F1=f1))
    page.Contents = Stream(
        pdf,
        b"BT /F1 14 Tf 72 720 Td (This A4 page has no shipping label.) Tj ET\n",
    )
    pdf.save(path)
    print(f"wrote {path}")


def _placed_form_page(path: Path, page_size, form_w, form_h, cm: bytes, caption: str, header: bytes) -> None:
    pdf = Pdf.new()
    page = pdf.add_blank_page(page_size=page_size)
    form = _label_form(pdf, form_w, form_h, caption)
    page.Resources = Dictionary(XObject=Dictionary(Lb1=form), Font=Dictionary(F1=_font(pdf)))
    page.Contents = Stream(pdf, b"q " + cm + b" cm /Lb1 Do Q\n" + header)
    pdf.save(path)
    print(f"wrote {path}")


def write_letter_xobject(path: Path) -> None:
    """US Letter sheet with an upright 4x6 label XObject (eBay/Etsy US style)."""
    _placed_form_page(
        path, LETTER, LABEL_H, LABEL_W, b"1 0 0 1 162 300", "GENERIC  US LETTER",
        b"BT /F1 12 Tf 50 750 Td (Letter sheet: print the label below) Tj ET\n",
    )


def write_a4_100x150(path: Path) -> None:
    """A4 with a 100x150 mm label (283.5 x 425.2 pt), common in Europe."""
    w, h = 100 / 25.4 * 72, 150 / 25.4 * 72
    _placed_form_page(
        path, A4, w, h, b"1 0 0 1 60 360", "GENERIC  100x150MM",
        b"BT /F1 12 Tf 50 800 Td (A4 sheet with a 100x150 mm label) Tj ET\n",
    )


def write_a4_4x4(path: Path) -> None:
    """A4 with a 4x4 inch label, for LABEL_WIDTH_IN=4 LABEL_HEIGHT_IN=4 tests."""
    _placed_form_page(
        path, A4, 288, 288, b"1 0 0 1 150 400", "GENERIC  4X4",
        b"BT /F1 12 Tf 50 800 Td (A4 sheet with a 4x4 inch label) Tj ET\n",
    )


def main() -> None:
    write_landscape_xobject(HERE / "mock-vinted-a4-landscape.pdf")
    write_portrait_xobject(HERE / "mock-vinted-a4-portrait.pdf")
    write_ink_only(HERE / "mock-vinted-a4-ink.pdf")
    write_already_4x6(HERE / "mock-already-4x6.pdf")
    write_no_label(HERE / "mock-a4-no-label.pdf")
    write_letter_xobject(HERE / "mock-generic-letter.pdf")
    write_a4_100x150(HERE / "mock-generic-a4-100x150mm.pdf")
    write_a4_4x4(HERE / "mock-generic-a4-4x4.pdf")


if __name__ == "__main__":
    main()
