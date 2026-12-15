"""Extract original invoice pages from public meeting packets."""
import json
from pathlib import Path
import sys
import pymupdf
import requests

URLS = [
    "https://campussuite-storage.s3.amazonaws.com/prod/1559127/7074f8ba-e679-11ec-bfc7-02d5e7e31a7d/3086992/9e8b4c44-31df-11f1-9dd3-0a58a9feac02/file/2026-04-13%20Waterford%20CDD%20-%20Final%20Agenda.pdf",
    "https://campussuite-storage.s3.amazonaws.com/prod/1559246/a833e2b0-dfdd-11ef-990a-0e9571a5bc63/3120837/76035086-7a2e-11f1-b06d-0a58a9feac02/file/2026-07-14%20-New%20Port%20Corners%20CDD%20Final%20Agenda.pdf",
    "https://campussuite-storage.s3.amazonaws.com/prod/1558858/6eb8a84c-ea95-11e9-b6c3-0a20d2c7fac4/3078080/e967b38c-1bfb-11f1-abce-0a58a9feac02/file/2026-03-16%20Wesbridge%20CDD-%20Final%20Agenda.pdf",
    "https://campussuite-storage.s3.amazonaws.com/prod/1558857/4a1a7d6c-ea95-11e9-bba8-0a20d2c7fac4/3138568/138df6f6-a579-11f1-8a2e-0a58a9feac02/file/2026-09-08%20-%20Long%20Lake%20Reserve%20CDD%20Final%20Agenda.pdf",
    "https://campussuite-storage.s3.amazonaws.com/prod/1558911/2b6da47e-eaa0-11e9-8892-0a20d2c7fac4/3077390/60a7fbb8-18d8-11f1-9678-0a58a9feac02/file/2026-03-13%20-%20Lynwood%20CDD%20-%20Final%20Agenda.pdf",
    "https://campussuite-storage.s3.amazonaws.com/prod/1558887/7817edb2-ea9a-11e9-902a-0a31933f87ea/3044265/eef78014-caf9-11f0-a533-0a58a9feac02/file/2025-12-04%20-%20Grand%20Hampton%20Final%20Agenda.pdf",
    "https://campussuite-storage.s3.amazonaws.com/prod/1558887/7817edb2-ea9a-11e9-902a-0a31933f87ea/2999535/3f43e780-8345-11f0-a939-0a58a9feac02/file/2025-09-04%20-%20Grand%20Hampton%20CDD%20-%20Final%20Agenda.pdf",
    "https://campussuite-storage.s3.amazonaws.com/prod/1558887/7817edb2-ea9a-11e9-902a-0a31933f87ea/2933305/55fa7250-0b4a-11f0-bd71-0a58a9feac02/file/2025-04-03%20-%20Grand%20Hampton%20CDD%20-%20Final%20Agenda.pdf",
    "https://campussuite-storage.s3.amazonaws.com/prod/1558911/2b6da47e-eaa0-11e9-8892-0a20d2c7fac4/2938958/5cef6e04-161b-11f0-a853-0e03a1390a99/file/2025-04-18%20Lynwood%20CDD%20-%20Final%20Agenda.pdf",
    "https://campussuite-storage.s3.amazonaws.com/prod/1558857/4a1a7d6c-ea95-11e9-bba8-0a20d2c7fac4/2840064/62f04d6c-66e1-11ef-969f-0a58a9feac02/file/2024-09-09%20Long%20Lake%20Reserve%20CDD%20-%20Final%20Agenda.pdf",
    "https://campussuite-storage.s3.amazonaws.com/prod/1558857/4a1a7d6c-ea95-11e9-bba8-0a20d2c7fac4/2814247/ca3641de-37a7-11ef-a96c-0a58a9feac02/file/2024-07-08-%20Long%20Lake%20Reserve%20CDD%20-%20Final%20Agenda.pdf",
    "https://campussuite-storage.s3.amazonaws.com/prod/1558908/beb63b2a-ea9f-11e9-a5ee-0a20d2c7fac4/2180521/f03c7a0a-1f74-11eb-8654-123a25efeac1/file/2020-11-05%20%20Long%20Lake%20Ranch%20Revised%20Final%20Agenda.pdf",
    "https://campussuite-storage.s3.amazonaws.com/prod/1558857/4a1a7d6c-ea95-11e9-bba8-0a20d2c7fac4/2859128/60fea262-8575-11ef-b3ac-0a58a9feac02/file/2024-10-14%20Long%20Lake%20Reserve%20CDD%20-%20Final%20Agenda.pdf",
    "https://campussuite-storage.s3.amazonaws.com/prod/1558857/4a1a7d6c-ea95-11e9-bba8-0a20d2c7fac4/2751534/71c96c56-da5a-11ee-b0e3-0affdb44b737/file/2024-03-11-Long%20Lake%20Reserve%20CDD%20-%20Final%20Agenda.pdf"
]


def collect(root):
    root.mkdir(parents=True,exist_ok=True)
    (root/"urls.json").write_text(json.dumps(URLS,indent=2))
    for i,url in enumerate(URLS):
        source = root/f"C{i}.pdf"
        if not source.exists():
            response = requests.get(url,timeout=45)
            response.raise_for_status()
            source.write_bytes(response.content)
        with pymupdf.open(source) as doc:
            for page in doc:
                text = page.get_text()
                if "Client Number" not in text or "INV000" not in text:
                    continue
                output = root/f"C{i}-{page.number+1}.pdf"
                if not output.exists():
                    with pymupdf.open() as single:
                        single.insert_pdf(doc,from_page=page.number,to_page=page.number)
                        single.save(output)
                    print(output.name,flush=True)


if __name__=="__main__":
    collect(Path(sys.argv[1]))
