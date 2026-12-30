"""Display-only 77-bit decoding. Called only after the decision."""

from string import ascii_uppercase, digits


def _characters(number, alphabets):
    v = []
    for alphabet in reversed(alphabets):
        number, k = divmod(number, len(alphabet))
        v.append(alphabet[k])
    if number:
        return None
    return "".join(reversed(v)).strip()


def _call(x):
    a = " " + ascii_uppercase
    if x <= 2:
        return ("DE", "QRZ", "CQ")[x]
    if x < 1003:
        return f"CQ {x - 3:03d}"
    if x < 532444:
        suffix = _characters(x - 1003, [a] * 4)
        return "CQ " + suffix if suffix else None
    x -= 2063592
    if x < 0:
        return None
    if x < 4194304:
        return f"<unresolved:{x}>"
    return _characters(
        x - 4194304, [" " + digits + ascii_uppercase, digits + ascii_uppercase, digits, a, a, a]
    )


def display(b):
    if len(b) != 77 or set(b) - set("01"):
        raise ValueError("expected a 77-bit payload")
    t = int(b[74:], 2)
    if b[-6:] == "000000":
        return _characters(int(b[:71], 2), [" " + digits + ascii_uppercase + "+-./?"] * 13)
    if t not in (1, 2):
        return None
    first, second = _call(int(b[:28], 2)), _call(int(b[29:57], 2))
    if not first or not second:
        return None
    suffix = "/R" if t == 1 else "/P"
    if b[28] == "1":
        first += suffix
    if b[57] == "1":
        second += suffix
    g = int(b[59:74], 2)
    if g < 32400:
        extra = ("R " if b[58] == "1" else "") + _characters(
            g, [ascii_uppercase[:18]] * 2 + [digits] * 2
        )
    elif 32401 <= g <= 32404:
        extra = ("", "RRR", "RR73", "73")[g - 32401]
    elif g >= 32405:
        val = g - 32435
        if val > 50:
            val -= 101
        if not -50 <= val <= 50:
            return None
        extra = ("R" if b[58] == "1" else "") + f"{val:+03d}"
    else:
        return None
    return " ".join([first, second, extra]).strip()
