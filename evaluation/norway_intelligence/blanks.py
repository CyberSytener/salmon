from collect import *


def scrape(src):
    urls = read(CACHE / (src + ".links.json"))
    sub = {
        "brreg": "/vare-skjema/",
        "kartverket": "/eiendom/skjema/",
        "veg": "/skjema/",
    }
    if src in sub:
        for u in list(dict.fromkeys(urls)):
            if sub[src] in u and not ".pdf" in u.lower():
                urls += links(u)
    if src == "veg":
        urls += [
            "https://www.vegvesen.no/globalassets/forerkort/ta-forerkort/" + s + ".pdf"
            for s in [
                "application-for-driving-licence-and-certificate-of-professional-competence-personal-health-statement",
                "soknad-om-forerkort-og-kompetansebevis-egenerklaering-om-helse",
            ]
        ]
    if src == "ntnu":
        urls += [
            "https://www.ntnu.no/documents/1266530207/1266872071/sokskjema_A4_aug14.pdf/3c4d1fd2-b0f9-4d58-82fe-eded1ad0e6c7",
            "https://www.ntnu.no/documents/1265699716/0/Soknadsskjema-gjovik.pdf/caeea47d-564f-42dd-a1eb-9cd5eaed1a1",
        ]
    result = []
    for u in dict.fromkeys(urls):
        if ".pdf" not in u.lower() and src != "bergen":
            continue
        if re.search(
            "veiled|rettlei|guide|example|eksempel|checklist|sjekkliste|brosj|vedtak|protokoll|vilkar|rapport",
            u,
            re.I,
        ):
            continue
        b = get(u)
        if b.startswith(b"%PDF"):
            result.append(dict(src=src, url=u, sha=sha(b)))
    save(CACHE / (src + ".pdf.json"), result)
    print(src, len(result), flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(scrape, indexes))
