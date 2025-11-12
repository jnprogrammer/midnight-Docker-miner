#!/usr/bin/env python3
import os
import json
import time
import threading
import subprocess
from datetime import datetime
from typing import Any, Dict, List, Tuple, Union

from mnemonic import Mnemonic
from pycardano import HDWallet, Address, Network
from pycardano.key import PaymentVerificationKey

MINER_NAME = os.environ.get('MINER_NAME', 'default-miner')
LOGS_DIR = '/app/logs'
WALLET_DIR = '/app/wallets'
SEED_FILE = f"{LOGS_DIR}/{MINER_NAME}-nightseed.txt"
TOTAL_FILE = f"{LOGS_DIR}/{MINER_NAME}-nighttotal.txt"
API_BASE = "https://scavenger.prod.gd.midnighttge.io/"
NETWORK = getattr(Network, "PREPROD", getattr(Network, "TESTNET", Network.MAINNET))

# Bip39 strength by word count (per spec)
WORD_COUNT_TO_STRENGTH = {
    12: 128,
    15: 160,
    18: 192,
    21: 224,
    24: 256,
}


def generate_wallet(words_num: int = 15, language: str = "english") -> Tuple[HDWallet, List[str], str]:
    """Return an HDWallet along with mnemonic words (as list + string)."""
    strength = WORD_COUNT_TO_STRENGTH.get(words_num)
    if not strength:
        raise RuntimeError(f"Unsupported mnemonic word count: {words_num}")

    try:
        mnemonic_phrase = Mnemonic(language).generate(strength=strength)
    except KeyError as exc:
        raise ValueError(
            f"Unsupported mnemonic language '{language}'. "
            "Valid options: english, french, italian, spanish, chinese_simplified, "
            "chinese_traditional, japanese, korean."
        ) from exc

    hdw = HDWallet.from_mnemonic(mnemonic_phrase)
    mnemonic_words = mnemonic_phrase.split()
    return hdw, mnemonic_words, mnemonic_phrase


def export_wallet_secret(hdw: HDWallet, mnemonic_words: List[str]) -> Union[Dict[str, Any], Any]:
    """Produce a serializable secret representation compatible with older pycardano dump()."""
    dump_fn = getattr(hdw, "dump", None)
    if callable(dump_fn):
        return dump_fn()

    def _to_hex(value: Any) -> Union[str, None]:
        if value is None:
            return None
        if isinstance(value, (bytes, bytearray)):
            return value.hex()
        return str(value)

    return {
        "mnemonic": mnemonic_words,
        "root_xprivate_key": _to_hex(getattr(hdw, "root_xprivate_key", None)),
        "root_public_key": _to_hex(getattr(hdw, "root_public_key", None)),
        "root_chain_code": _to_hex(getattr(hdw, "root_chain_code", None)),
        "xprivate_key": _to_hex(getattr(hdw, "xprivate_key", None)),
        "public_key": _to_hex(getattr(hdw, "public_key", None)),
        "chain_code": _to_hex(getattr(hdw, "chain_code", None)),
        "path": getattr(hdw, "_path", "m"),
    }


def main() -> None:
    # Generate single wallet (Lace-compatible, 15 words, English)
    hdw, mnemonic_words, mnemonic_phrase = generate_wallet(words_num=15, language="english")
    if hasattr(hdw, "derive_key"):
        payment_key = hdw.derive_key(0).derive(0)
    else:
        payment_key = hdw.derive_from_path("m/1852'/1815'/0'/0/0")

    public_key = getattr(payment_key, "public_key", None)
    if public_key is None:
        raise RuntimeError("Derived payment key does not expose a public key.")

    if hasattr(public_key, "hash"):
        payment_hash = public_key.hash()
    else:
        payment_hash = PaymentVerificationKey(
            bytes(public_key) if not isinstance(public_key, (bytes, bytearray)) else public_key
        ).hash()

    addr = Address(payment_hash, network=NETWORK)

    # Log seed phrase
    with open(SEED_FILE, 'w') as f:
        f.write(f"Address: {str(addr)}\n")
        f.write(f"Seed Phrase: {mnemonic_phrase}\n")
        f.write(f"Generated: {datetime.utcnow().isoformat()} UTC\n")
        f.write("Import to Lace: Settings > Import > From Mnemonic (Preprod network)\n")

    print(f"[+] Wallet generated: {SEED_FILE}")

    # Save to wallets.json (repo format)
    wallet_data = [{'address': str(addr), 'skey': export_wallet_secret(hdw, mnemonic_words)}]
    with open(f"{WALLET_DIR}/wallets.json", 'w') as f:
        json.dump(wallet_data, f)

    # Track successful solutions (parse miner output)
    total_solutions = 0

    def log_total():
        nonlocal total_solutions
        while True:
            with open(TOTAL_FILE, 'w') as f:
                f.write(f"Total Successful Solutions (Proxy for NIGHT Mined): {total_solutions}\n")
                f.write(f"Last Update: {datetime.utcnow().isoformat()} UTC\n")
                f.write("Note: Rewards proportional to solutions; redeem via Lace post-phase.\n")
            time.sleep(300)  # Every 5 min

    threading.Thread(target=log_total, daemon=True).start()

    # Run miner CLI (1 worker, no donation)
    print("[*] Starting miner (1 worker, no donation)...")
    process = subprocess.Popen(
        ['python', 'miner.py', '--workers', '1', '--no-donation'],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        bufsize=1
    )

    # Parse output for "solution submitted" (or similar; adjust if logs differ)
    for line in iter(process.stdout.readline, ''):
        print(line.strip())
        if 'submitted' in line.lower() and 'solution' in line.lower():
            total_solutions += 1
            print(f"[+] Solution #{total_solutions} counted!")

    process.wait()


if __name__ == "__main__":
    main()