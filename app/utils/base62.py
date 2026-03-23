BASE62 = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def encode_base62(num: int) -> str:
    """Encode a positive integer to a Base62 string."""
    if num == 0:
        return BASE62[0]
    result = []
    while num:
        result.append(BASE62[num % 62])
        num //= 62
    return "".join(reversed(result))


def decode_base62(s: str) -> int:
    """Decode a Base62 string to a positive integer."""
    result = 0
    for char in s:
        result = result * 62 + BASE62.index(char)
    return result
