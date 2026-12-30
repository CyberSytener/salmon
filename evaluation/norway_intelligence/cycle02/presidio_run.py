from paths import *
import spacy, psutil
from presidio_analyzer import AnalyzerEngine
from presidio_analyzer.nlp_engine import SpacyNlpEngine
from privaite.pii.detector_presidio import _use_bundled_suffix_list

_use_bundled_suffix_list()
for lang in ["nb", "en"]:
    path = (
        lab / "enmodel/en_core_web_sm/en_core_web_sm-3.7.1"
        if lang == "en"
        else root / "norway-lab/Lib/site-packages/nb_core_news_sm/nb_core_news_sm-3.8.0"
    )
    nlp = SpacyNlpEngine()
    nlp.nlp = {"en": spacy.load(path)}
    engine = AnalyzerEngine(nlp_engine=nlp, supported_languages=["en"])
    for i, d in inputs(sys.argv[1]):
        if (d["lang"] == "en") != (lang == "en"):
            continue
        t = ms()
        found = engine.analyze(
            text=d["text"],
            language="en",
            entities=["PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER", "LOCATION"],
        )
        save(
            local / (i + ".presidio"),
            dict(
                dt=ms() - t,
                pred=[[v.start, v.end, v.entity_type] for v in found],
                ram=psutil.Process().memory_info().peak_wset,
            ),
        )
    print(lang, "OK")
