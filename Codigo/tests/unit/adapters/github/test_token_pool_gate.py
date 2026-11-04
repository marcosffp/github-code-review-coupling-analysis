import threading
import time

from revarq.adapters.github.http.token_pool import TokenPool

_TOKEN = "ghp_" + "a" * 36


def test_without_an_account_map_one_token_still_has_one_request_in_flight() -> None:
    pool = TokenPool([_TOKEN])
    inflight = peak = 0
    guard = threading.Lock()

    def work() -> None:
        nonlocal inflight, peak
        with pool.gate(_TOKEN):
            with guard:
                inflight += 1
                peak = max(peak, inflight)
            time.sleep(0.02)
            with guard:
                inflight -= 1

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert peak == 1
