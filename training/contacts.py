"""Adapt the Norwegian line reader to names, contacts and postal lines."""
import sys
import random
from pathlib import Path
import numpy as np
from PIL import Image, ImageFont, ImageDraw
from balance_forms import train, LINE_WIDTH
from handwriting import word_pixels


def generate(n, seed):
    rng=random.Random(seed)
    fonts=[ImageFont.truetype(f+".ttf",48) for f in
           ("comic","segoepr","segoesc","Inkfree","georgia","timesi","calibri","times","segoescb","comici")]
    syllables="an el ben mar sø tek ran jør si un is he lov dag ja da vik fjell løk mo berg li fin ås bratt holm dal strø fos vår æn".split()
    domains=["example.net","sample.test","example.com","example.org"]
    for i in range(n):
        def word():
            return "".join(rng.choices(syllables,k=rng.randint(2,3)))
        a,b=word(),word()
        value=[a+" "+b,a+" "+b+"sen",a+str(rng.randrange(10000000,99999999))+"@"+rng.choice(domains),
               a+"."+b+"@"+rng.choice(domains),str(rng.randrange(1000,9999))+" "+b,
               a+"gata "+str(rng.randint(1,300)),a+" "+b,"+47 00 "+str(rng.randint(100000,999999))][i%8]
        font=rng.choice(fonts)
        printed=value.title() if i%8 in (0,1,6) and rng.random()<.4 else value
        x,y,u,v=font.getbbox(printed)
        p=rng.randint(0,6)
        im=Image.new("L",(u-x+2*p,v-y+2*p),255)
        ImageDraw.Draw(im).text((p-x,p-y),printed,fill=0,font=font)
        yield word_pixels(np.asarray(im),LINE_WIDTH),value


if __name__=="__main__":
    root,old,out=map(Path,sys.argv[1:])
    out.mkdir(parents=True,exist_ok=True)
    for split,n,seed in [("train",16000,1445),("validation",512,1450)]:
        x,y=zip(*generate(n,seed))
        np.savez(out/f"modern-{split}.npz",x=np.array(x),y=np.array(y))
    train(root,old,epochs=4,modern=out,resume=root/"modern")
