"""Generates computed C-CAT practice items for cf_basics, cf_numsys and cf_office (answers computed in code)."""
import json
import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "content" / "questions"
POS = [2, 0, 3, 1, 1, 3, 0, 2]
rng = random.Random(20261221)


class Bank:
    def __init__(self, topic):
        self.topic = topic
        self.items = []

    def add(self, diff, hy, question, correct, wrongs, expl, tags, pattern):
        correct = str(correct)
        pool = []
        for w in wrongs:
            w = str(w)
            if w != correct and w not in pool:
                pool.append(w)
        assert len(pool) >= 3, (self.topic, question, pool)
        picked = pool[:3]
        i = len(self.items)
        pos = POS[i % 8]
        picked.insert(pos, correct)
        self.items.append({
            "id": f"B-{self.topic}-{500 + i:03d}", "section": "B", "topic": self.topic, "difficulty": diff,
            "question": question, "options": picked, "answer": pos, "explanation": expl,
            "high_yield": hy, "tags": tags, "source_pattern": pattern})

    def save(self):
        path = OUT / f"{self.topic}.gen.json"
        path.write_text(json.dumps(self.items, indent=2, ensure_ascii=False) + "\n")


def b(n, w=0):
    return format(n, "b").zfill(w)


def distinct(lo, hi, k):
    return rng.sample(range(lo, hi), k)


def numsys():
    bank = Bank("cf_numsys")
    # binary -> decimal
    for n in distinct(37, 120, 3):
        s = b(n)
        rev = int(s[::-1], 2)
        bank.add("easy", True, f"Convert the binary number {s} to decimal.", n, [rev, n + 2, n - 1, n + 8],
                 f"Add place values: {' + '.join(str(2 ** (len(s) - 1 - i)) for i, c in enumerate(s) if c == '1')} = {n}. Reading the bits in reverse gives {rev}, a common slip.",
                 ["binary-to-decimal"], "binary to decimal conversion")
    # decimal -> binary
    for n in distinct(25, 200, 3):
        s = b(n)
        bank.add("easy", True, f"What is the binary equivalent of decimal {n}?", s, [b(n + 1), b(n - 1), s[::-1] if s[::-1] != s else b(n + 2), b(n ^ 4)],
                 f"Repeated division by 2, remainders read bottom-up, give {s}. Check: {int(s, 2)} = {n}.",
                 ["decimal-to-binary"], "decimal to binary conversion")
    # hex -> decimal
    for n in distinct(40, 250, 2):
        h = format(n, "X")
        sw = int(h[::-1], 16)
        bank.add("medium", True, f"The hexadecimal number {h} equals which decimal value?", n, [sw, n + 16, n - 1, n + 10],
                 f"{h[0]} x 16 + {h[1]} = {int(h[0], 16)*16} + {int(h[1], 16)} = {n}. Swapping the digits gives {sw}.",
                 ["hex-to-decimal"], "hex to decimal conversion")
    # decimal -> hex
    for n in distinct(100, 4000, 2):
        h = format(n, "X")
        bank.add("medium", True, f"Express decimal {n} in hexadecimal.", h, [format(n + 16, "X"), format(n - 1, "X"), format(n ^ 0x30, "X"), h[::-1]],
                 f"Divide by 16 repeatedly: remainders give {h}. Check: int('{h}', 16) = {int(h, 16)}.",
                 ["decimal-to-hex"], "decimal to hex conversion")
    # binary -> hex and hex -> binary
    for n in distinct(60, 250, 2):
        s = b(n, 8)
        h = format(n, "X")
        bank.add("easy", True, f"Convert binary {s} to hexadecimal.", h, [format(int(s[4:] + s[:4], 2), "X"), format(n + 1, "X"), format(n - 1, "X"), format(n ^ 0x11, "X")],
                 f"Group in nibbles: {s[:4]} = {int(s[:4], 2)} -> {h[0]}, {s[4:]} = {int(s[4:], 2)} -> {h[1]}, so {h}.",
                 ["binary-to-hex"], "binary to hex grouping")
    n = rng.randrange(0x30, 0xF0)
    h = format(n, "X")
    bank.add("easy", True, f"What is the binary form of hexadecimal {h}?", b(n, 8), [b(int(h[::-1], 16), 8), b(n ^ 1, 8), b(n ^ 0x10, 8)],
             f"Expand each hex digit to 4 bits: {h[0]} = {b(int(h[0], 16), 4)}, {h[1]} = {b(int(h[1], 16), 4)}, giving {b(n, 8)}.",
             ["hex-to-binary"], "hex to binary expansion")
    # octal
    for n in distinct(64, 500, 2):
        o = format(n, "o")
        bank.add("medium", True, f"Convert octal {o} to binary.", b(n), [b(n + 1), b(n ^ 2), "".join(b(int(d)) for d in o)],
                 f"Replace each octal digit by 3 bits: {' '.join(b(int(d), 3) for d in o)} = {b(n, 3 * len(o)).lstrip('0')}. Dropping leading zeros inside groups gives wrong strings.",
                 ["octal"], "octal to binary conversion")
    n = rng.randrange(100, 400)
    bank.add("medium", False, f"Which is the octal equivalent of binary {b(n)}?", format(n, "o"), [format(n + 1, "o"), format(n ^ 8, "o"), format(n, "X")],
             f"Group bits in threes from the right: {b(n, 3 * math.ceil(len(b(n)) / 3))} -> {format(n, 'o')}.",
             ["octal"], "binary to octal grouping")
    # 2's complement of negative number
    for x in distinct(3, 120, 3):
        bank.add("medium", True, f"What is the 8-bit 2's complement representation of -{x}?", b(256 - x, 8), [b(255 - x, 8), b(128 | x, 8), b(x, 8)],
                 f"+{x} = {b(x, 8)}; invert to {b(255 - x, 8)}; add 1 to get {b(256 - x, 8)}. The inverted pattern alone is the 1's complement, and {b(128 | x, 8)} is sign-magnitude.",
                 ["twos-complement"], "2's complement representation")
    # value of an 8-bit 2's complement pattern
    for p in rng.sample(range(130, 250), 3):
        bank.add("medium", True, f"The 8-bit 2's complement number {b(p, 8)} represents which decimal value?", p - 256, [-(p & 127), p, -(255 - p), p - 255],
                 f"The sign bit is 1, so value = {p} - 256 = {p - 256}. Reading it as sign-magnitude would give {-(p & 127)}.",
                 ["twos-complement"], "2's complement value")
    # range of n-bit signed
    for n in (6, 10):
        bank.add("medium", True, f"The range of integers representable in {n}-bit 2's complement is:", f"-{2 ** (n - 1)} to {2 ** (n - 1) - 1}",
                 [f"-{2 ** (n - 1) - 1} to {2 ** (n - 1) - 1}", f"0 to {2 ** n - 1}", f"-{2 ** n} to {2 ** n - 1}"],
                 f"With n = {n}, the range is -2^(n-1) to 2^(n-1) - 1. The symmetric range is sign-magnitude, and 0 to 2^n - 1 is unsigned.",
                 ["range"], "signed integer range")
    # binary addition
    for a, c in [(rng.randrange(20, 40), rng.randrange(20, 40)), (rng.randrange(40, 60), rng.randrange(10, 30))]:
        bank.add("easy", True, f"Add the binary numbers {b(a)} and {b(c)}.", b(a + c), [b(a ^ c), b(a | c), b(a + c + 1), b(a + c - 1), b(a + c + 2)],
                 f"{a} + {c} = {a + c}, which is {b(a + c)}. XOR ({b(a ^ c)}) forgets the carries.",
                 ["binary-arithmetic"], "binary addition")
    # binary subtraction
    a, c = rng.randrange(40, 63), rng.randrange(10, 30)
    bank.add("medium", True, f"Subtract in binary: {b(a)} - {b(c)}.", b(a - c), [b(a - c + 1), b(a - c - 1), b(a + c)],
             f"{a} - {c} = {a - c} = {b(a - c)} (borrow from the next higher 1 whenever 0 - 1 occurs).",
             ["binary-arithmetic"], "binary subtraction")
    # binary fractions
    for ip, fb in [(rng.randrange(3, 12), rng.choice(["101", "011", "110"])), (rng.randrange(12, 30), rng.choice(["01", "11", "111"]))]:
        val = ip + int(fb, 2) / 2 ** len(fb)
        bits = f"{b(ip)}.{fb}"
        bank.add("medium", True, f"The binary number {bits} equals which decimal value?", val,
                 [ip + int(fb[::-1], 2) / 2 ** len(fb), ip + int(fb, 2) / 10, val + 0.5, ip + len(fb) / 2],
                 f"Integer part = {ip}; fraction = {' + '.join(f'{c}/{2 ** (i + 1)}' for i, c in enumerate(fb) if c == '1')} = {int(fb, 2) / 2 ** len(fb)}. Total {val}.",
                 ["fractions"], "binary fraction to decimal")
    # BCD
    for n in rng.sample(range(40, 99), 2):
        bcd = " ".join(b(int(d), 4) for d in str(n))
        wrong = [b(n), " ".join(b(int(d) + 3, 4) for d in str(n)), " ".join(b(int(d), 4) for d in str(n))[::-1]]
        bank.add("easy", True, f"What is the 8421 BCD code of decimal {n}?", bcd, wrong,
                 f"Encode each digit separately: {' | '.join(f'{d} = {b(int(d), 4)}' for d in str(n))}. Plain binary of {n} is {b(n)} and excess-3 is different.",
                 ["bcd"], "BCD encoding")
    # Gray code
    for n in rng.sample(range(5, 31), 2):
        g = n ^ (n >> 1)
        w = 5
        bank.add("medium", True, f"Convert the binary number {b(n, w)} to Gray code.", b(g, w), [b(n, w), b(n ^ (n >> 1) ^ 1, w), b(((n + 1) ^ ((n + 1) >> 1)), w), b(n << 1 & 31, w)],
                 f"Keep the MSB, then XOR each adjacent pair of bits: {b(n, w)} -> {b(g, w)} (G = B XOR (B >> 1)).",
                 ["gray-code"], "binary to Gray conversion")
    # ASCII
    for ch, k in [("D", rng.randrange(3, 9)), ("g", rng.randrange(2, 7))]:
        tgt = chr(ord(ch) + k)
        bank.add("easy", False, f"If the ASCII code of '{ch}' is {ord(ch)}, what character has code {ord(ch) + k}?", tgt,
                 [chr(ord(ch) + k + 1), chr(ord(ch) + k - 1), chr(ord(ch) + k).swapcase()],
                 f"Characters are consecutive: '{ch}' + {k} steps = '{tgt}'. Lower- and upper-case letters differ by 32.",
                 ["ascii"], "ASCII character offsets")
    # bits needed
    for n in (rng.choice([300, 500, 700]), rng.choice([5000, 9000, 20000])):
        k = math.ceil(math.log2(n))
        bank.add("medium", True, f"Minimum number of bits needed to give {n} distinct items unique binary codes?", k, [k - 1, k + 1, k + 2],
                 f"Need 2^k >= {n}: 2^{k - 1} = {2 ** (k - 1)} is too small and 2^{k} = {2 ** k} suffices, so k = {k}.",
                 ["bits"], "bits needed for N codes")
    # hex addition
    x, y = rng.randrange(0x20, 0x60), rng.randrange(0x20, 0x60)
    bank.add("medium", True, f"Add the hexadecimal numbers {x:X} and {y:X}.", f"{x + y:X}", [f"{x + y + 1:X}", f"{x + y - 16:X}", f"{x + y + 16:X}"],
             f"Convert: {x} + {y} = {x + y} = {x + y:X} in hex. Remember a column sum of 16 or more carries 1.",
             ["hex-arithmetic"], "hex addition")
    # 1's complement addition style: bits in a number
    n = rng.randrange(200, 255)
    bank.add("medium", False, f"How many 1 bits are there in the binary form of decimal {n}?", bin(n).count("1"),
             [bin(n).count("1") + 1, bin(n).count("1") - 1, bin(n).count("0")],
             f"{n} = {b(n)}, which has {bin(n).count('1')} ones.", ["binary"], "population count")
    bank.save()
    return len(bank.items)


def basics():
    bank = Bank("cf_basics")
    for kb in (rng.choice([4, 8]), rng.choice([32, 64]), rng.choice([256, 512])):
        n = int(math.log2(kb * 1024))
        bank.add("medium", True, f"How many address lines are needed to address a byte-addressable memory of {kb} KB?", n, [n - 1, n + 1, n + 2],
                 f"{kb} KB = {kb} x 1024 = {kb * 1024} bytes = 2^{n}, so {n} address lines.",
                 ["address-lines"], "address lines for memory size")
    for n, w in [(rng.choice([10, 12]), 8), (14, 16)]:
        size = 2 ** n * w // 8 // 1024
        bank.add("medium", True, f"A memory has {n} address lines and a {w}-bit word. Its capacity in KB is:", size, [size * 2, size // 2, size * 8],
                 f"Locations = 2^{n} = {2 ** n}; bytes = {2 ** n} x {w // 8} = {2 ** n * w // 8}; KB = {size}.",
                 ["capacity"], "memory capacity from address lines")
    for mb in rng.sample([4, 6, 12, 20], 2):
        bank.add("easy", False, f"How many kilobytes are there in {mb} MB (binary convention)?", mb * 1024, [mb * 1000, mb * 128, mb * 8],
                 f"1 MB = 1024 KB so {mb} MB = {mb} x 1024 = {mb * 1024} KB.", ["units"], "unit conversion")
    for ch in (rng.choice([2048, 4096]), rng.choice([10240, 20480])):
        bank.add("easy", False, f"A text file holds {ch} ASCII characters at 1 byte each. Its size in KB is:", ch // 1024, [ch // 1000 + 1, ch // 512, ch // 8],
                 f"{ch} bytes / 1024 = {ch // 1024} KB.", ["units"], "text file size")
    n = rng.choice([12, 20])
    bank.add("medium", False, f"How many different values can {n} bits hold?", 2 ** n, [n ** 2, 2 * n, 2 ** (n - 1)],
             f"Each bit doubles the choices: 2^{n} = {2 ** n}.", ["units", "bits"], "values in n bits")
    bank.save()
    return len(bank.items)


def office():
    bank = Bank("cf_office")
    for mb, mbps in [(rng.choice([50, 75]), 20), (rng.choice([120, 200]), 80)]:
        t = mb * 8 / mbps
        bank.add("medium", True, f"A {mb} MB file is downloaded at a steady {mbps} Mbps. Time taken (ignore overheads)?", f"{t:g} s", [f"{mb / mbps:g} s", f"{t * 2:g} s", f"{t / 2:g} s"],
                 f"{mb} MB = {mb * 8} megabits; time = {mb * 8} / {mbps} = {t:g} s. Forgetting bytes-to-bits gives {mb / mbps:g}.",
                 ["bandwidth"], "download time from size and speed")
    for p in (24, 27):
        hosts = 2 ** (32 - p) - 2
        bank.add("medium", True, f"How many usable host addresses does an IPv4 /{p} network have?", hosts, [hosts + 2, 2 ** (32 - p) - 1, 2 ** (p - 24)],
                 f"Host bits = 32 - {p} = {32 - p}; 2^{32 - p} = {2 ** (32 - p)} minus network and broadcast = {hosts}.",
                 ["ip", "subnet"], "usable hosts in a subnet")
    for w, h, d in [(rng.choice([800, 1024]), rng.choice([600, 768]), 24)]:
        kb = w * h * d // 8 / 1024
        bank.add("hard", False, f"An uncompressed {w} x {h} image uses {d} bits per pixel. Its size in KB is:", f"{kb:g}", [f"{w * h * d / 1024:g}", f"{w * h / 1024:g}", f"{kb * 2:g}"],
                 f"Pixels = {w * h}; bytes = {w * h} x {d // 8}; KB = {kb:g}. Skipping the divide-by-8 gives {w * h * d / 1024:g}.",
                 ["image", "units"], "uncompressed image size")
    c = rng.choice([8, 12])
    bank.add("easy", False, f"How many distinct colours can a {c}-bit colour depth represent?", 2 ** c, [c ** 2, 2 * c, 2 ** (c - 1)],
             f"{c} bits give 2^{c} = {2 ** c} combinations.", ["image"], "colour depth")
    bank.save()
    return len(bank.items)


if __name__ == "__main__":
    print(numsys(), basics(), office())
