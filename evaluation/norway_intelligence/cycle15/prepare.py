"""Only online step specific to Cycle 15. Existing Cycle 14 assets stay read-only."""
from pathlib import Path
from urllib.request import urlopen
from hashlib import sha256

ROOT = Path(__file__).resolve().parent
URL = "https://raw.githubusercontent.com/Skatteetaten/saf-t/e254335340e5ece4626502a2276425be54edf69e/SAF-T_Financial_1.4/Norwegian_SAF-T_Financial_Schema_v_1.40.xsd"
DIGEST = "272d5a3eff9df07cdff15a4792e34a31ab4359e27dc3215951dd017b76b89d01"
if __name__ == "__main__":
    path = ROOT / ".cache" / "v140.xsd"
    path.parent.mkdir(exist_ok=True)
    data = path.read_bytes() if path.exists() else urlopen(URL,timeout=60).read()
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("unexpected 1.40 schema revision")
    if not path.exists():
        path.write_bytes(data)
