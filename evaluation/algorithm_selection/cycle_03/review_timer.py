"""Optional local pilot timer. No documents, IDs, text or account information."""

from time import perf_counter
import json


def measure():
    input("Press Enter to start the review ")
    start = perf_counter()
    input("Press Enter when done ")
    elapsed = perf_counter() - start
    count = int(input("Number of corrections "))
    if count < 0:
        raise ValueError("negative count")
    print(json.dumps(dict(review_seconds=round(elapsed, 2), corrections=count)))


if __name__ == "__main__":
    measure()
