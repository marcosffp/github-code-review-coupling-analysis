import threading

from revarq.adapters.github.http.counting_client import CountingClient
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.adapters.github.http.thread_activity import ThreadActivity
from revarq.ports.request_activity import ActivitySnapshot


def test_each_thread_sees_only_its_own_requests_and_waits() -> None:
    activity = ThreadActivity()
    seen: dict[str, ActivitySnapshot] = {}

    def work(name: str, graphql: int) -> None:
        for _ in range(graphql):
            activity.count("graphql")
        activity.count("search")
        activity.add_wait(0.5)
        seen[name] = activity.snapshot()

    threads = [
        threading.Thread(target=work, args=("a", 3)),
        threading.Thread(target=work, args=("b", 1)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert (seen["a"].graphql_requests, seen["a"].search_requests) == (3, 1)
    assert (seen["b"].graphql_requests, seen["b"].rate_limit_wait_seconds) == (1, 0.5)
    assert activity.snapshot() == ActivitySnapshot()  # a thread principal não fez nada


def test_snapshot_difference_is_the_cost_of_a_stretch() -> None:
    activity = ThreadActivity()
    activity.count("core")
    before = activity.snapshot()
    activity.count("core")
    activity.count("graphql")

    spent = activity.snapshot().minus(before)

    assert (spent.rest_requests, spent.graphql_requests) == (1, 1)


class _Inner:
    def send(self, request: HttpRequest) -> HttpResponse:
        return HttpResponse(200, {}, b"{}")


def test_the_counting_client_classifies_by_resource() -> None:
    activity = ThreadActivity()
    client = CountingClient(_Inner(), activity.count)

    client.send(
        HttpRequest("POST", "https://api.github.com/graphql", json_body={"query": "x"}, scope="t")
    )
    client.send(HttpRequest("GET", "https://api.github.com/search/repositories", scope="t"))
    client.send(HttpRequest("GET", "https://api.github.com/repos/a/b", scope="t"))

    snapshot = activity.snapshot()
    assert (snapshot.graphql_requests, snapshot.search_requests, snapshot.rest_requests) == (
        1,
        1,
        1,
    )
