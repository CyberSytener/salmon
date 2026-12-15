"""Prepare multilingual real handwriting and synthetic field values. Keep test images separate."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import random
import sys
from zipfile import ZipFile

import cv2
import numpy as np
from PIL import Image, ImageFont, ImageDraw
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outputs/redactor"))
from handwriting import LINE_ALPHABET, LINE_WIDTH, word_pixels

cv2.setNumThreads(1)


def normalize(text):
    text = text.lower().translate(str.maketrans("–—’«»", "--'\"\""))
    return " ".join("".join(c for c in text if c in LINE_ALPHABET[1:]).split())


def real(root, lang, split):
    if lang == "NO":
        for batch in pq.ParquetFile(root / (split+".parquet")).iter_batches(128):
            for row in batch.to_pylist():
                yield row["image"]["bytes"], row["text"]
    else:
        with ZipFile(root / "cyrillic.zip") as z:
            source = "test" if split == "test" else "train"
            for row in z.read(source+".tsv").decode("utf-8-sig").splitlines():
                if not row.strip():
                    continue
                name, label = row.split("\t", 1)
                if source == "train" and (int(sha256(name.encode()).hexdigest()[:8],16)%20 == 0) != (split == "validation"):
                    continue
                yield z.read(source+"/"+name), label


def synthetic():
    rng = random.Random(230)
    fonts = [ImageFont.truetype(name,42) for name in
             ("segoepr.ttf", "segoeprb.ttf", "comic.ttf", "comici.ttf", "ariali.ttf", "calibri.ttf")]
    addresses = ["ул. Садовая", "пер. Зелёный", "пр. Мирный", "ул. Озёрная", "Åsveien", "Sjøgata", "Sætre", "Fjordveien"]
    names = ["Андрей", "Мария", "Елена", "Николай", "Воронова", "Ильин", "Романова", "Петров",
             "Søren", "Åse", "Kjær", "Øystein", "Lærum", "Løken", "Håkon", "Fjell"]
    for i in range(10000):
        value = rng.randrange(100000,999999)
        text = [f"+47 00 {value}", f"+7 000 {value}0", f"AB {value}", f"{value} {i:04d}",
                f"{rng.choice(addresses)} {i%129+1}", f"id{i}@example.org",
                f"{rng.choice(names)} {rng.choice(names)}", f"{value}"][i%8]
        font = rng.choice(fonts)
        x,y,u,v = font.getbbox(text)
        im = Image.new("L",(u-x+8,v-y+8),255)
        ImageDraw.Draw(im).text((4-x,4-y),text,font=font,fill=0)
        yield np.asarray(im), text.lower()


def main(root, previous):
    report = {}
    # Protect the notebook evaluation sets even if the Cyrillic corpus includes the same crops.
    reserved = set()
    for lang in ("RU","EN"):
        for split in ("test","val","train"):
            with np.load(previous/lang/(split+".npz")) as data:
                reserved.update(sha256(x).digest() for x in data["x"])
    for lang in ("NO", "RU"):
        width = LINE_WIDTH if lang=="NO" else 256
        for split in ("test", "validation", "train"):
            images, labels, skipped = [], [], Counter()
            for data, text in real(root,lang,split):
                word = normalize(text)
                if not word or len(word)>width//8:
                    skipped["length"] += 1
                    continue
                gray = cv2.imdecode(np.frombuffer(data,np.uint8),0)
                if gray is None or min(gray.shape)<5:
                    skipped["image"] += 1
                    continue
                key = sha256(word_pixels(gray)).digest()
                if key in reserved:
                    skipped["duplicate"] += 1
                    continue
                reserved.add(key)
                images.append(word_pixels(gray,width))
                labels.append(word)
            key = f"{lang}-{split}"
            np.savez(root/(key+".npz"),x=np.array(images),y=np.array(labels))
            report[key] = dict(kept=len(labels), skipped=dict(skipped))
            print(key,report[key],flush=True)
    images, labels = zip(*[(word_pixels(x,256), t) for x,t in synthetic()])
    np.savez(root/"fields.npz",x=np.array(images),y=np.array(labels))
    report["synthetic"] = len(labels)
    (root/"preparation.json").write_text(json.dumps(report,indent=2))


if __name__=="__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
