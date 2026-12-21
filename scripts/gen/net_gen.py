"""Deterministic generator for networking questions (net_* topics); answers are computed, never hard-coded."""
from __future__ import annotations

import ipaddress
import json
import math
import random
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parents[2] / "content" / "questions"
SEED = 1607
START = 500


class Bank:
    """Collects questions for one topic and places the key at a rotating position."""

    def __init__(self, topic: str, rotate: int = 0) -> None:
        self.topic, self.items, self.rotate = topic, [], rotate

    def add(self, question: str, correct: str, wrong: list[str], explanation: str, difficulty: str,
            high_yield: bool, tags: list[str], pattern: str | None = None) -> None:
        options = [w for i, w in enumerate(wrong) if w != correct and w not in wrong[:i]]
        assert len(options) >= 3, (self.topic, question, wrong)
        options = options[:3]
        pos = (len(self.items) + self.rotate) % 4
        options.insert(pos, correct)
        assert len(set(options)) == 4, (question, options)
        item = {
            "id": f"B-{self.topic}-{START + len(self.items):03d}", "section": "B", "topic": self.topic,
            "difficulty": difficulty, "question": question, "options": options, "answer": pos,
            "explanation": explanation, "high_yield": high_yield, "tags": tags,
        }
        if pattern:
            item["source_pattern"] = pattern
        self.items.append(item)

    def write(self) -> None:
        path = OUT_DIR / f"{self.topic}.gen.json"
        path.write_text(json.dumps(self.items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def dotted(mask_prefix: int) -> str:
    return str(ipaddress.IPv4Network(f"0.0.0.0/{mask_prefix}").netmask)


def ip_gen(rng: random.Random) -> Bank:
    bank = Bank("net_ip", rotate=1)

    def rand_host(prefix_lo: int, prefix_hi: int):
        prefix = rng.randint(prefix_lo, prefix_hi)
        base = rng.choice([(192, 168), (172, 16), (10, 4), (172, 20), (192, 0)])
        host = ipaddress.IPv4Address((base[0] << 24) | (base[1] << 16) | rng.randint(0, 65535))
        return host, ipaddress.IPv4Interface(f"{host}/{prefix}")

    def addr_wrongs(net, correct, extra):
        pool = [str(extra_ip) for extra_ip in extra if str(extra_ip) != correct]
        return pool

    for _ in range(3):
        host, iface = rand_host(26, 29)
        net = iface.network
        correct = str(net.network_address)
        step = net.num_addresses
        wrong = [str(net.broadcast_address), str(net.network_address + step), str(net.network_address - step),
                 str(host)]
        bank.add(
            f"A host has the address {host} with subnet mask {iface.netmask}. What is the network address of its subnet?",
            correct, wrong,
            f"Block size = 256 - {iface.netmask.packed[3]} = {step} in the last octet. {host} lies in the block "
            f"starting at {net.network_address}, which is the network address (AND of address and mask).",
            "medium", True, ["network-address", "subnet-mask"], "network address from IP and mask")
    for _ in range(3):
        host, iface = rand_host(25, 29)
        net = iface.network
        correct = str(net.broadcast_address)
        wrong = [str(net.network_address), str(net.broadcast_address - 1), str(net.broadcast_address + 1),
                 str(net.network_address + net.num_addresses)]
        bank.add(
            f"What is the directed broadcast address of the subnet containing {iface}?",
            correct, wrong,
            f"/{iface.network.prefixlen} gives blocks of {net.num_addresses} addresses; the subnet is "
            f"{net.network_address}-{net.broadcast_address}. The broadcast address is the last address, all host bits 1.",
            "medium", True, ["broadcast", "cidr"], "broadcast address of a subnet")
    for prefix in rng.sample([22, 27, 28], 2):
        hosts = 2 ** (32 - prefix) - 2
        bank.add(
            f"How many usable host addresses does a /{prefix} IPv4 subnet provide?",
            str(hosts), [str(hosts + 2), str(hosts // 2), str(2 ** (32 - prefix) - 1), str(hosts * 2 + 2)],
            f"Host bits = 32 - {prefix} = {32 - prefix}; 2^{32 - prefix} - 2 = {hosts} (network and broadcast are excluded).",
            "easy", True, ["usable-hosts", "cidr"], "number of hosts per subnet")
    prefix = rng.choice([19, 21, 26])
    bank.add(
        f"Which dotted-decimal subnet mask corresponds to the prefix /{prefix}?",
        dotted(prefix), [dotted(prefix + 1), dotted(prefix - 1), dotted(prefix + 2), dotted(prefix - 2)],
        f"/{prefix} means {prefix} one-bits followed by {32 - prefix} zero-bits, which is {dotted(prefix)}.",
        "easy", False, ["subnet-mask", "cidr"], "prefix to mask conversion")
    prefix = rng.choice([20, 23, 29])
    mask = dotted(prefix)
    bank.add(
        f"The subnet mask {mask} is written in CIDR notation as:",
        f"/{prefix}", [f"/{prefix + 1}", f"/{prefix - 1}", f"/{prefix + 2}", f"/{prefix - 2}"],
        f"Count the one-bits in {mask}: {prefix}. CIDR length = {prefix}.",
        "easy", False, ["subnet-mask", "cidr"], "mask to prefix conversion")
    subnet_phrasings = [
        "A Class C network 200.10.5.0/24 is divided into equal subnets using the mask {m}. How many subnets are obtained?",
        "An administrator applies the mask {m} to the whole of 10.20.30.0/24 to carve out equal-sized subnets. "
        "How many such subnets exist?",
    ]
    for borrowed_to, phrasing in zip(rng.sample([27, 28, 26, 29], 2), subnet_phrasings):
        count = 2 ** (borrowed_to - 24)
        bank.add(
            phrasing.format(m=dotted(borrowed_to)),
            str(count), [str(count * 2), str(count // 2), str(count - 2), str(count + 2)],
            f"Bits borrowed = {borrowed_to} - 24 = {borrowed_to - 24}; subnets = 2^{borrowed_to - 24} = {count}.",
            "medium", True, ["subnetting"], "number of subnets from borrowed bits")
    host, iface = rand_host(26, 28)
    net = iface.network
    correct = str(net.network_address + 1)
    bank.add(
        f"What is the first usable host address in the subnet containing {iface}?",
        correct, [str(net.network_address), str(net.network_address + 2), str(net.broadcast_address - 1),
                  str(net.network_address - 1)],
        f"The subnet starts at {net.network_address}; the network address is reserved, so the first host is {correct}.",
        "medium", False, ["usable-hosts"], None)
    for same in (True, False):
        prefix = rng.randint(26, 28)
        base = ipaddress.IPv4Network(f"192.168.{rng.randint(1, 200)}.0/{prefix}")
        size = base.num_addresses
        a = base.network_address + rng.randint(1, size - 2)
        if same:
            b = base.network_address + rng.choice([x for x in range(1, size - 1) if base.network_address + x != a])
        else:
            b = base.network_address + size + rng.randint(1, size - 2)
        same_subnet = ipaddress.IPv4Interface(f"{a}/{prefix}").network == ipaddress.IPv4Interface(f"{b}/{prefix}").network
        assert same_subnet == same
        correct = "Same subnet, direct delivery" if same else "Different subnets, a router is needed"
        wrong = ["Same subnet, a router is needed", "Different subnets, direct delivery",
                 "Cannot be decided without the gateway address", "Both hosts get the same broadcast address only if on a switch"]
        wrong = [w for w in wrong if w != ("Same subnet, a router is needed" if same else "Different subnets, direct delivery")] + \
            [("Same subnet, a router is needed" if same else "Different subnets, direct delivery")]
        bank.add(
            (f"Hosts {a} and {b} both use the mask {dotted(prefix)}. How do they reach each other?" if same else
             f"Two machines, {a} and {b}, are configured with netmask {dotted(prefix)}. What does the first need in order to talk to the second?"),
            correct, wrong,
            f"Network of {a} = {ipaddress.IPv4Interface(f'{a}/{prefix}').network}; network of {b} = "
            f"{ipaddress.IPv4Interface(f'{b}/{prefix}').network}. "
            + ("They are equal, so the hosts deliver frames directly." if same else "They differ, so traffic must pass through a router."),
            "hard", True, ["same-subnet", "subnet-mask"], "same-subnet test with mask")
    need = rng.choice([50, 100, 500])
    host_bits = math.ceil(math.log2(need + 2))
    prefix = 32 - host_bits
    bank.add(
        f"What is the longest prefix length that still gives at least {need} usable host addresses in one subnet?",
        f"/{prefix}", [f"/{prefix + 1}", f"/{prefix - 1}", f"/{prefix + 2}", f"/{prefix - 2}"],
        f"Need 2^h - 2 >= {need}: h = {host_bits} gives {2 ** host_bits - 2} hosts (h = {host_bits - 1} gives {2 ** (host_bits - 1) - 2}). "
        f"Prefix = 32 - {host_bits} = /{prefix}.",
        "hard", True, ["vlsm", "usable-hosts"], "smallest subnet for N hosts")
    return bank


def models_gen(rng: random.Random) -> Bank:
    bank = Bank("net_models", rotate=2)
    phrasings = [
        "An application sends {p} bytes of data over TCP/IPv4 on Ethernet. Headers added are TCP 20 bytes, "
        "IP 20 bytes, Ethernet header plus trailer 18 bytes. What is the size of the frame in bytes?",
        "After encapsulation by TCP (20-byte header), IPv4 (20 bytes) and Ethernet (18 bytes of header and FCS), "
        "a {p}-byte message leaves the NIC as one frame. How long is that frame?",
    ]
    for payload, phrasing in zip(rng.sample([200, 460, 980, 1200], 2), phrasings):
        frame = payload + 20 + 20 + 18
        bank.add(
            phrasing.format(p=payload),
            str(frame), [str(payload + 40), str(payload + 58 + 8), str(payload + 20 + 18), str(payload + 18)],
            f"Encapsulation adds headers at each layer: {payload} + 20 (TCP) + 20 (IP) + 18 (Ethernet) = {frame} bytes.",
            "easy", False, ["encapsulation", "pdu"], "frame size after encapsulation")
    total = rng.choice([8000, 14600, 29200])
    segments = math.ceil(total / 1460)
    bank.add(
        f"A file of {total} bytes is sent over TCP on Ethernet. Each segment carries at most 1460 bytes of data "
        f"(MTU 1500 less 40 bytes of headers). How many segments are needed?",
        str(segments), [str(segments + 1), str(segments - 1), str(math.ceil(total / 1500)), str(segments + 2)],
        f"ceil({total} / 1460) = {segments}; a partly filled last segment still counts as one segment.",
        "medium", False, ["mtu", "segmentation"], None)
    nodes = rng.choice([9, 12, 15])
    links = nodes * (nodes - 1) // 2
    bank.add(
        f"How many point-to-point links are required to connect {nodes} nodes in a full mesh topology?",
        str(links), [str(nodes * (nodes - 1)), str(nodes), str(nodes - 1), str(links + nodes)],
        f"A full mesh needs n(n-1)/2 links: {nodes} x {nodes - 1} / 2 = {links}.",
        "medium", True, ["mesh", "topology"], "links in a full mesh")
    nodes = rng.choice([10, 16, 24])
    bank.add(
        f"In a full mesh of {nodes} devices, how many network interface ports does each device need?",
        str(nodes - 1), [str(nodes), str(nodes // 2), str(nodes * (nodes - 1) // 2), str(nodes - 2)],
        f"Each device connects directly to every other device, so it needs n - 1 = {nodes - 1} ports.",
        "easy", False, ["mesh", "topology"], None)
    return bank


def proto_gen(rng: random.Random) -> Bank:
    bank = Bank("net_proto", rotate=3)

    def cwnd_after(rtts: int, ssthresh: int) -> int:
        cwnd = 1
        for _ in range(rtts):
            cwnd = min(cwnd * 2, ssthresh) if cwnd < ssthresh else cwnd + 1
        return cwnd

    for ssthresh, rtts in ((16, 6), (8, 7)):
        value = cwnd_after(rtts, ssthresh)
        bank.add(
            f"A TCP sender starts with cwnd = 1 MSS and ssthresh = {ssthresh} MSS. cwnd doubles every RTT until it reaches "
            f"ssthresh (never exceeding it) and then grows by 1 MSS per RTT. No loss occurs. What is cwnd after {rtts} RTTs?",
            f"{value} MSS", [f"{value + 1} MSS", f"{value - 1} MSS", f"{2 ** rtts} MSS", f"{value + 3} MSS"],
            "Sequence of cwnd values (MSS): " + ", ".join(str(cwnd_after(k, ssthresh)) for k in range(rtts + 1))
            + f". After {rtts} RTTs it is {value}.",
            "hard", True, ["slow-start", "congestion-control"], "TCP slow start growth")
    for seq, size in ((5000, 400), (12000, 1460)):
        bank.add(
            f"A TCP segment with sequence number {seq} carries {size} bytes of data and arrives intact. "
            f"What acknowledgement number does the receiver send back?",
            str(seq + size), [str(seq + size + 1), str(seq + size - 1), str(seq), str(seq + 1)],
            f"The ACK names the next byte expected: {seq} + {size} = {seq + size}.",
            "medium", True, ["tcp", "sequence-number"], "TCP acknowledgement number")
    window, rtt = rng.choice([(64, 80), (128, 40)])
    throughput = window * 1024 * 8 / (rtt / 1000) / 1e6
    bank.add(
        f"A TCP connection has an effective window of {window} KB and a round-trip time of {rtt} ms. "
        f"What is the maximum throughput (1 KB = 1024 bytes, answer in Mbit/s, 1 Mbit = 10^6 bits)?",
        f"{throughput:.2f} Mbit/s",
        [f"{throughput / 8:.2f} Mbit/s", f"{throughput * 2:.2f} Mbit/s", f"{throughput / 2:.2f} Mbit/s", f"{throughput * 8:.2f} Mbit/s"],
        f"One window is sent per RTT: {window} x 1024 x 8 bits / {rtt / 1000} s = {throughput:.2f} Mbit/s.",
        "hard", False, ["window", "throughput"], None)
    cwnd, rwnd = rng.choice([(30, 18), (14, 22)])
    bank.add(
        f"A sender has cwnd = {cwnd} MSS and the receiver advertises rwnd = {rwnd} MSS. How many MSS can it have in flight?",
        f"{min(cwnd, rwnd)} MSS", [f"{max(cwnd, rwnd)} MSS", f"{cwnd + rwnd} MSS", f"{abs(cwnd - rwnd)} MSS", f"{cwnd * rwnd} MSS"],
        f"Sending window = min(cwnd, rwnd) = min({cwnd}, {rwnd}) = {min(cwnd, rwnd)}.",
        "easy", True, ["flow-control", "congestion-control"], "min of cwnd and rwnd")
    return bank


def crc_remainder(data: str, gen: str) -> str:
    bits = list(data + "0" * (len(gen) - 1))
    for i in range(len(data)):
        if bits[i] == "1":
            for j, g in enumerate(gen):
                bits[i + j] = "0" if bits[i + j] == g else "1"
    return "".join(bits[-(len(gen) - 1):])


def phys_gen(rng: random.Random) -> Bank:
    bank = Bank("net_phys", rotate=0)
    for bw, levels in ((4000, 4), (3000, 8)):
        rate = 2 * bw * int(math.log2(levels))
        bank.add(
            f"A noiseless channel of bandwidth {bw} Hz carries a signal with {levels} levels. "
            f"What is the maximum bit rate by Nyquist's theorem?",
            f"{rate} bps", [f"{2 * bw * levels} bps", f"{rate // 2} bps", f"{bw * int(math.log2(levels))} bps", f"{rate + bw} bps"],
            f"C = 2 B log2(L) = 2 x {bw} x log2({levels}) = 2 x {bw} x {int(math.log2(levels))} = {rate} bps.",
            "medium", True, ["nyquist"], "Nyquist maximum bit rate")
    for bw, snr in ((3000, 255), (4000, 15)):
        cap = bw * int(math.log2(1 + snr))
        bank.add(
            f"A noisy channel has bandwidth {bw} Hz and signal-to-noise ratio {snr} (linear, not dB). "
            f"What is its Shannon capacity?",
            f"{cap} bps", [f"{cap * 2} bps", f"{cap // 2} bps", f"{bw * snr} bps", f"{bw * int(math.log2(snr))} bps"],
            f"C = B log2(1 + SNR) = {bw} x log2({1 + snr}) = {bw} x {int(math.log2(1 + snr))} = {cap} bps.",
            "medium", True, ["shannon"], "Shannon channel capacity")
    data_bits = "".join(rng.choice("01") for _ in range(7))
    ones = data_bits.count("1")
    parity = str(ones % 2)
    bank.add(
        f"Even parity is used on the 7-bit data {data_bits}. What parity bit is appended?",
        parity, [str(1 - int(parity)), "Both 0 and 1 give even parity", "Parity cannot be computed for 7 bits"],
        f"The data has {ones} ones. For even parity the total number of ones must be even, so the parity bit is {parity}.",
        "easy", True, ["parity"], "even parity bit")
    for data, gen in (("1101011", "1011"), ("110101", "1001")):
        rem = crc_remainder(data, gen)
        wrong = []
        for k in range(1, 8):
            cand = format((int(rem, 2) + k) % (2 ** len(rem)), f"0{len(rem)}b")
            if cand != rem and cand not in wrong:
                wrong.append(cand)
        bank.add(
            f"Using CRC with generator polynomial bits {gen}, what remainder is appended to the data {data}?",
            rem, wrong,
            f"Append {len(gen) - 1} zeros giving {data + '0' * (len(gen) - 1)} and divide by {gen} using XOR; the remainder is {rem}.",
            "hard", True, ["crc"], "CRC remainder computation")
    m = rng.choice([11, 26, 57])
    r = 1
    while 2 ** r < m + r + 1:
        r += 1
    bank.add(
        f"What is the minimum number of check bits needed for a single-error-correcting Hamming code on {m} data bits?",
        str(r), [str(r + 1), str(r - 1), str(r + 2), str(math.ceil(m / 4))],
        f"Need 2^r >= m + r + 1. For m = {m}: r = {r} gives {2 ** r} >= {m + r + 1}, while r = {r - 1} gives {2 ** (r - 1)} < {m + r}.",
        "medium", True, ["hamming"], "Hamming code check bits")
    a = "".join(rng.choice("01") for _ in range(8))
    b = "".join(rng.choice("01") for _ in range(8))
    dist = sum(x != y for x, y in zip(a, b))
    bank.add(
        f"What is the Hamming distance between the codewords {a} and {b}?",
        str(dist), [str(dist + 1), str(max(dist - 1, 0)), str(8 - dist), str(dist + 2)],
        f"Compare bit by bit; the words differ in {dist} positions.",
        "easy", False, ["hamming"], None)
    words = [rng.randint(1, 100) for _ in range(3)]
    total = sum(words)
    folded = total
    while folded > 255:
        folded = (folded & 255) + (folded >> 8)
    chk = 255 - folded
    bank.add(
        f"An 8-bit one's-complement checksum is computed over the three byte values {words[0]}, {words[1]} and {words[2]}. "
        f"What is the checksum value (decimal)?",
        str(chk), [str(folded), str(chk + 1), str(total % 256), str(chk + 2)],
        f"Sum = {total}; no carry beyond 8 bits so folded sum = {folded}; one's complement = 255 - {folded} = {chk}.",
        "medium", False, ["checksum"], None)
    length, rate_mbps, prop_us = rng.choice([(1000, 10, 50), (1500, 100, 20)])
    tt = length * 8 / (rate_mbps * 1e6) * 1e6
    eff = tt / (tt + 2 * prop_us)
    bank.add(
        f"A stop-and-wait link sends {length}-byte frames at {rate_mbps} Mbps with one-way propagation delay {prop_us} microseconds. "
        f"What is the link utilisation (ack time ignored)?",
        f"{eff * 100:.1f}%", [f"{tt / (tt + prop_us) * 100:.1f}%", f"{(1 - eff) * 100:.1f}%", f"{tt / (2 * prop_us) * 100:.1f}%",
                             f"{min(eff * 200, 99.9):.1f}%"],
        f"Transmission time = {length * 8} / {rate_mbps} Mbps = {tt:.0f} us. Utilisation = Tt / (Tt + 2Tp) = {tt:.0f} / ({tt:.0f} + {2 * prop_us}) = {eff * 100:.1f}%.",
        "hard", True, ["stop-and-wait", "utilisation"], "stop-and-wait efficiency")
    return bank


def security_gen(rng: random.Random) -> Bank:
    bank = Bank("net_security", rotate=1)
    for p, q, e, m in ((3, 11, 7, 4), (5, 11, 3, 9)):
        n, phi = p * q, (p - 1) * (q - 1)
        d = pow(e, -1, phi)
        c = pow(m, e, n)
        assert pow(c, d, n) == m
        bank.add(
            (f"In a toy RSA setup p = {p}, q = {q} and public exponent e = {e}. What is the private exponent d?" if p == 3 else
             f"Primes {p} and {q} are chosen for a small RSA key with e = {e}. Find the decryption exponent d."),
            str(d), [str(d + 1), str(e), str(phi - d), str(phi)],
            f"n = {n}, phi = ({p}-1)({q}-1) = {phi}. d is the inverse of {e} mod {phi}: {e} x {d} = {e * d} = 1 mod {phi}.",
            "hard", True, ["rsa"], "RSA private key computation")
        bank.add(
            f"With RSA public key (e = {e}, n = {n}), what is the ciphertext of the message m = {m}?",
            str(c), [str((c + 1) % n), str(m * e % n), str((c * 2) % n), str(m ** 2 % n)],
            f"c = m^e mod n = {m}^{e} mod {n} = {c}.",
            "hard", True, ["rsa"], "RSA encryption")
    for word, shift in (("NETWORK", 3), ("PACKET", 5)):
        enc = "".join(chr((ord(ch) - 65 + shift) % 26 + 65) for ch in word)
        wrong = ["".join(chr((ord(ch) - 65 + s) % 26 + 65) for ch in word) for s in (shift + 1, shift - 1, shift + 2, shift - 2)]
        bank.add(
            f"Encrypt {word} with a Caesar cipher using a right shift of {shift}.",
            enc, wrong,
            f"Shift each letter {shift} places forward (wrapping after Z): {word} -> {enc}.",
            "easy", False, ["caesar", "substitution-cipher"], "Caesar cipher encryption")
    for p, g, a, b in ((23, 5, 6, 15), (13, 2, 5, 7)):
        A, B = pow(g, a, p), pow(g, b, p)
        s = pow(B, a, p)
        assert s == pow(A, b, p)
        bank.add(
            f"In Diffie-Hellman with p = {p} and g = {g}, Alice's secret is {a} and Bob's secret is {b}. What is the shared secret key?",
            str(s), [str((s + 1) % p), str(A), str(B), str(pow(g, a + b + 1, p))],
            f"Alice sends A = {g}^{a} mod {p} = {A}, Bob sends B = {g}^{b} mod {p} = {B}. Key = B^{a} mod {p} = {s} (= A^{b} mod {p}).",
            "hard", True, ["diffie-hellman"], "Diffie-Hellman shared secret")
    for users in (20, 50):
        sym, asym = users * (users - 1) // 2, 2 * users
        bank.add(
            f"{users} users want to communicate pairwise using symmetric-key cryptography. How many secret keys are needed in total?",
            str(sym), [str(asym), str(users * (users - 1)), str(users), str(sym + users)],
            f"One key per pair: n(n-1)/2 = {users} x {users - 1} / 2 = {sym}. Public-key cryptography would need only {asym} keys.",
            "medium", True, ["key-management"], "number of symmetric keys for n users")
    return bank


def main() -> None:
    rng = random.Random(SEED)
    for builder in (models_gen, ip_gen, proto_gen, phys_gen, security_gen):
        builder(rng).write()


if __name__ == "__main__":
    main()
