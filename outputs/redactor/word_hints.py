"""Rescore single-edit alternatives using the CTC forward algorithm. Never overwrite raw text."""
from collections import defaultdict
from functools import lru_cache
import json
from pathlib import Path
import re

import numpy as np


def deletions(word):
    for j in range(len(word)):
        yield word[:j]+word[j+1:]


@lru_cache(maxsize=1)
def lexicon():
    counts = json.loads(Path(__file__).with_name("russian_words.json").read_text(encoding="utf-8"))
    index = defaultdict(set)
    for word in counts:
        for key in deletions(word):
            index[key].add(word)
    return counts,index


def candidates(word):
    if not re.fullmatch("[а-яё]{4,20}",word):
        return []
    counts,index = lexicon()
    if word in counts:
        return []
    options = set(index.get(word, ()))
    for key in deletions(word):
        if key in counts:
            options.add(key)
        options.update(other for other in index.get(key, ()) if sum(a!=b for a,b in zip(word,other))==1)
    return sorted(options)


def hints(probs, words, alphabet):
    result = [""]*len(words)
    owners, texts = [], []
    for i, word in enumerate(words):
        options = candidates(word)
        if options:
            owners.extend([i]*(1+len(options)))
            texts.extend([word]+options)
    if not texts:
        return result
    counts,_ = lexicon()
    lengths = np.array(list(map(len,texts)))
    rows = np.arange(len(texts))
    source = np.array(owners)[:,None]
    symbols = np.zeros((len(texts), 2*lengths.max()+1), dtype=int)
    for j, text in enumerate(texts):
        symbols[j,1:2*len(text):2] = [alphabet.index(c) for c in text]
    skip = (symbols[:,2:]!=0) & (symbols[:,2:]!=symbols[:,:-2])
    paths = np.zeros_like(symbols,dtype=np.float64)
    paths[:,0] = 1
    for t in range(probs.shape[2]):
        next_paths = paths.copy()
        next_paths[:,1:] += paths[:,:-1]
        next_paths[:,2:] += paths[:,:-2]*skip
        paths = next_paths*probs[source,symbols,t]
    likelihood = paths[rows,2*lengths] + paths[rows,2*lengths-1]
    scores = np.log(likelihood+1e-120)
    best = {}
    for i,text,score in zip(owners,texts,scores):
        if text in counts:
            score += 3+.5*np.log(counts[text])
        if i not in best or score>best[i]:
            best[i] = score
            result[i] = "" if text==words[i] else text
    return result
