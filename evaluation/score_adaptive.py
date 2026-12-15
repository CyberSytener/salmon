"""Score annotated occurrences and verify the pixels after PDF export."""
from adaptive_bench import CASES,TABLES,Path,sys,json
import score_public_forms as scoring
from registry_match import save

# Manually checked numbers by register page. Repeated numbers are separate rows.
CHECKS = {
    "0":["098 111 097 097 094 099 104 110 112","108 101 109","","105"],
    "1":["383 383 383 375 375 375 383 383 383 378 384 384 384","385 385 377 379 386 376"],
    "2":["013 013 006 002 007 008 000 001 009 015","004 005 012 010 014 011"],
    "3":["216 217 227 218 218 219","220 221 226 222 228 213 214 215 225 230","231 223 229 224"],
    "4":["234 244 245 246 240 235 237 238","232 233 236 243 241 239 242"],
    "11":["245 236 242 237 243 230 240 240 231","232 232 232 232 232 229 228 227 238 239 244","233 246 234 235 241 247",""],
    "12":["333 350 358 349 331 344","","","","324 362 345","356 356 334 351 359 363 363 325 338 340 340",
          "325 335 352 343 326 355 364 364 327 341 357","346 346 348 328 330 336 353 360 337 354","361 347 342 339 329 365 332"],
    "13":["264 269 271 270 265 266 272 268 267","274 275 276 273","278 279 277","284 283 280 281 282"],
    "14":["359 360","361 351 346 346 346 346 346 362 356 357 345 355",
          "358 350 363 352 347 353 365 348 349 354","364 366"],
    "15":["058"],
    "16":["067 069 067 070 068 071","066","082 074 075 077 078 079","080 081 073 076 072",
          "087 084 089 087 090 091 085","092 086 088"]
}
BILLS = {"1-153":("INV0000104504","00535"),"1-154":("INV0000104785","00035"),
         "2-60":("INV0000096293","00055"),"2-61":("INV0000096314","00055"),
         "13-55":("INV0000105373","00857"),"13-65":("INV0000106294","00857"),
         "15-11":("INV0000106281","00710")}


def main(root):
    scoring.BILLS = BILLS
    scoring.CHECKS = {}
    for source, pages in TABLES.items():
        offset = {"13":0,"14":1000}.get(source,200000)
        for page,keys in zip(pages,CHECKS[source],strict=True):
            scoring.CHECKS[f"{source}-{page}"] = [offset+int(key) for key in keys.split()]
    report = {}
    for mode in ("previousfast","adaptivefast","updatedfast"):
        records = json.loads((root/(mode+".json")).read_bytes())
        cases = CASES[1:] if mode=="updatedfast" else CASES
        assert [r["file"] for r in records]==[f"{s}-{n}.pdf" for s,n,_ in cases]
        report[mode] = scoring.measure(root,mode)
    save(root/"score.json",report)


if __name__=="__main__":
    main(Path(sys.argv[1]))
