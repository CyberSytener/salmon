"""Official public blank forms only, no user uploads, cookies or authenticated downloads."""

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit, unquote
import bs4, requests, json, hashlib, re, time
from collections import Counter

BASE = Path(__file__).resolve().parent
CACHE = BASE.parents[2] / "norway-data"
CACHE.mkdir(exist_ok=True)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def save(path, obj):
    path.write_text(
        json.dumps(obj, indent=2, ensure_ascii=True, allow_nan=False), encoding="utf8"
    )


def read(path):
    return json.loads(path.read_bytes())


indexes = {
    "brreg": [
        "https://www.brreg.no/tinglysing/skjema-for-tinglysing/",
        "https://www.brreg.no/hvordan-kan-vi-hjelpe-deg/vare-skjema/",
    ],
    "udi": [
        "https://www.udi.no/ord-og-begreper/skjemaer/",
        "https://www.udi.no/en/word-definitions/forms/",
    ],
    "kartverket": ["https://www.kartverket.no/eiendom/skjema/alleskjema"],
    "domstol": [
        "https://www.domstol.no/no/dodsfall-arv-og-skifte/skjema/",
        "https://www.domstol.no/no/innsending-til-domstolene/send-inn-dokument-i-sak/",
    ],
    "skatt": [
        "https://www.skatteetaten.no/skjema/",
        "https://www.skatteetaten.no/skjema/soknad-om-skattekort-for-utenlandske-borgere/",
    ],
    "veg": [
        "https://www.vegvesen.no/om-oss/kontakt-oss/skjema/",
        "https://www.vegvesen.no/om-oss/kontakt-oss/skjema/forerkort-og-tilrettelagt-teoriprove/",
    ],
    "arbeid": [
        "https://www.arbeidstilsynet.no/lonn-og-ansettelse/arbeidsavtale/maler-for-arbeidsavtaler/"
    ],
    "nav": ["https://www.nav.no/soknader"],
    "oslo": [
        "https://www.oslo.kommune.no/helse-og-omsorg/sok-helse-og-omsorgstjenester/sok-helse-og-omsorgstjenester/"
    ],
    "trondheim": [
        "https://www.trondheim.kommune.no/tema/helse-og-omsorg/soke-tjenester/helse--og-velferdskontor/"
    ],
    "bergen": [
        "https://skjema.bergen.kommune.no/api/bergen/templates/pdf/BK227-Bymiljo-matvogn/nb"
    ],
    "helse": [
        "https://www.helsedirektoratet.no/lov-og-forskrift/sterilisering/begjaering-og-soknad-om-sterilisering"
    ],
    "hus": ["https://www.husbanken.no/person/bostotte/slik-soker-du/"],
    "politiet": ["https://www.politiet.no/tjenester/vapen/skjemaer"],
    "altinn": ["https://info.altinn.no/skjemaoversikt/statsforvalteren/fullmakt/"],
    "ntnu": ["https://i.ntnu.no/skjema"],
    "dibk": ["https://www.dibk.no/soknad-og-skjema/soknadsskjemaer-for-byggesak/"],
    "ldir": [
        "https://www.landbruksdirektoratet.no/nb/filarkiv/skjema",
        "https://www.landbruksdirektoratet.no/nb/skjema",
    ],
    "rent": ["https://www.forbrukerradet.no/kontrakter/hus/husleigekontrakt/"],
}


def get(url):
    host = urlsplit(url).hostname
    if urlsplit(url).scheme != "https" or not any(
        host == d or host.endswith("." + d)
        for d in [
            urlsplit(x).hostname.removeprefix("www.")
            for a in indexes.values()
            for x in a
        ]
        + ["husbanken.no", "ntnu.no", "arbeidstilsynet.no", "forbrukerradet.no"]
    ):
        return b""
    f = CACHE / sha(url.encode())
    if f.exists():
        return f.read_bytes()
    time.sleep(0.3)
    try:
        with requests.get(url, timeout=15, stream=True, allow_redirects=False) as resp:
            if resp.status_code != 200:
                return b""
            b = resp.raw.read(12000001, decode_content=True)
            if len(b) > 12000000:
                return b""
            f.write_bytes(b)
            return b
    except Exception:
        return b""


def links(u):
    b = get(u)
    if not b:
        return []
    if b.startswith(b"%PDF"):
        return [u]
    return list(
        dict.fromkeys(
            urljoin(u, a["href"]).split("#")[0]
            for a in bs4.BeautifulSoup(b, "html.parser").select("a[href]")
            if a["href"]
        )
    )


def index(src):
    urls = []
    for u in indexes[src]:
        l = links(u)
        urls += l
        print(src, len(l), sum(".pdf" in x.lower() for x in l), flush=True)
    save(CACHE / (src + ".links.json"), urls)


if __name__ == "__main__":
    with ThreadPoolExecutor(5) as p:
        list(p.map(index, indexes))
