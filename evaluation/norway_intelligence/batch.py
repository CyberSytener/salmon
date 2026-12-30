from export import *
from concurrent.futures import ProcessPoolExecutor


def process(args):
    run(*args)


if __name__ == "__main__":
    with ProcessPoolExecutor(5) as pool:
        list(
            pool.map(
                process,
                [(i, n) for i in read(here / "test.json") for n in sys.argv[1:]],
            )
        )
