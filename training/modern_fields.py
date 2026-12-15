"""Synthetic modern Norwegian field values. Disjoint strings and typefaces for evaluation."""
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from train_forms import LINE_WIDTH
from handwriting import word_pixels


def examples(split, count):
    rng = random.Random({"train":820,"validation":821,"test":822}[split])
    names = {"train":"åse søren pål bjørn håkon øystein liv gunnar arne mari eva erik ingrid anne bjørk kristin kjetil trond lise helge ole"
             ,"validation":"frøya ragnhild jørgen nils heidi",
             "test":"sigrid børge håvard øyvind astrid elin kari morten"}[split].split()
    fonts = {"train":["segoesc.ttf","segoepr.ttf","comic.ttf","Inkfree.ttf","calibri.ttf"],
             "validation":["ariali.ttf"],"test":["Gabriola.ttf","comicz.ttf"]}[split]
    styles = [ImageFont.truetype(name,52) for name in fonts]
    prefix = {"train":"41","validation":"52","test":"63"}[split]
    seen=set()
    for i in range(count):
        while True:
            a,b = rng.choices(names,k=2)
            digits = prefix+str(rng.randrange(100000,1000000))
            value = [a+" "+b+"sen",a+rng.choice(["veien","gata","åsen","stien"])+" "+str(rng.randrange(1,250)),
                     "+47 "+digits[:3]+" "+digits[3:5]+" "+digits[5:] if i%8==2 else a+digits+"@example.org",
                     digits+str(rng.randrange(100,1000))][i%4]
            if value not in seen or split=="train" or i%4==0:
                break
        seen.add(value)
        font = rng.choice(styles)
        x,y,u,v=font.getbbox(value)
        im=Image.new("L",(u-x+8,v-y+8),255)
        ImageDraw.Draw(im).text((4-x,4-y),value,font=font,fill=0)
        yield word_pixels(np.asarray(im),LINE_WIDTH),value


if __name__=="__main__":
    out=Path(sys.argv[1])
    out.mkdir(exist_ok=True,parents=True)
    for split,n in [("train",12000),("validation",400),("test",512)]:
        x,y=zip(*examples(split,n))
        np.savez(out/("modern-"+split+".npz"),x=np.array(x),y=np.array(y))
