"""CRC-16/CCITT-FALSE implementation as required by EMVCo QR specification.

Polynomial : 0x1021
Initial value: 0xFFFF
Input reflected : No
Output reflected: No
XOR out        : 0x0000
"""


def crc16_ccitt_false(data: str) -> str:
    """Compute CRC-16/CCITT-FALSE over *data* (UTF-8 encoded) and return the
    4-character uppercase hex string that is appended to the QR payload."""
    crc = 0xFFFF
    for byte in data.encode("utf-8"):
        for _ in range(8):
            if (crc ^ (byte << 8)) & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
            byte <<= 1
    return format(crc, "04X")


def compute_payload_crc(payload_without_crc_value: str) -> str:
    """Given the payload string that already ends with the CRC TLV header
    ``6304`` (ID=63, length=04) but not yet the CRC value itself, compute
    and return the 4-character CRC string.

    Usage::

        body  = build_tlv_body()          # everything before 6304
        stub  = body + "6304"             # append CRC header
        value = compute_payload_crc(stub) # compute over stub
        final = stub + value              # complete QR string
    """
    return crc16_ccitt_false(payload_without_crc_value)
