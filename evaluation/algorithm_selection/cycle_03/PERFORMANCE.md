# Performance and review

Windows, Ryzen 7 5700X3D, 16 logical processors, RTX 4060 8 GiB. System Python 3.12, PyMuPDF 1.28.2 with local OCR data, Pillow 12.3, NumPy 2.4.4, OpenCV 5.0.0.93, psutil 7.2.2, jsonschema 4.26.0. Acquisition uses requests 2.34.2 and beautifulsoup4 4.12.3. Separate training-cuda environment with torch 2.8.0+cu128, transformers 4.53.3, peft 0.16, NumPy 2.5.5. Existing adapters only. No installations.

| Track | n | p50/p95 ms | median export / check ms | process peak MiB | CPU core equivalents |
|---|---:|---|---|---:|---:|
| P0 native |349|218/267|147/56|175|0.99|
| P3 native |349|218/266|146/56|175|0.99|
| P0 raster |10|4360/7057|305/61|267|1.00|
| P2 240 |10|4564/7153|317/59|267|1.00|
| P2 300 |10|4576/7164|305/60|267|1.00|
| MG0 |20|344/426|148/58|307|1.28|
| MG6 |20|355/443|147/59|307|1.28|
| P1 local cascade |10|798/1673|147/60|4056|0.97|
| P4 shadow union |10|1432/2741|146/58|4056|0.97|
| P6 union plus address |10|1433/2750|148/57|4056|0.97|

CPU equals process CPU seconds / wall seconds for the whole track. GPU peak allocated 5018 MiB, initial loading 11.80 s. 62 batches for P1, 100 for each full union route considered separately. Actual common model results were shared between variants. VRAM in CPU tests not applicable. No training. Warm distributions here include the first call of each path across distinct inputs. First calls P0 native 270 ms, P2 240 7354 ms, MG6 443 ms and P1 1852 ms. These are process-first observations rather than separate cold OS trials. Three further warm repetitions on a common development JPEG in stress.json measure incremental retry cost only. No repeated tuning on final data.

Methods reuse common acquisition and inference. Timings sum actual paired stage costs and actual export and verification per method. Geometry excludes preparation of the supplied reference. Disk input, reference rendering for scoring and model startup excluded. Some tracks ran concurrently. Do not interpret small latency changes as speedups. Summary contains proposal counts, CPU times and medians. No review-time pilot or real correction count. P4 emitted 62 hints, not evidence of a faster review.
