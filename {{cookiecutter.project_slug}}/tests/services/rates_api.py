"""A fake rates API that answers from a script and never sleeps."""

import dataclasses
from http import HTTPStatus
from typing import Final, Self

import httpx

from app.services import retry
from app.services.rates import ExchangeRates

RATES: Final = "rates"
EURO: Final = "EUR"
QUOTE: Final = 0.93502

type Answer = httpx.Response | Exception


def quote(code: str = EURO, rate: float = QUOTE) -> httpx.Response:
    """Answer with the rate of the currency."""
    body = {"amount": 1.0, "base": "USD", RATES: {code: rate}}
    return httpx.Response(HTTPStatus.OK, json=body)


@dataclasses.dataclass
class Api:
    """The rates API: gives its answers in turn, then the last one for good.

    It remembers the requests it served, and the pauses of the client that
    asked, which it does not wait for.
    """

    answers: tuple[Answer, ...]
    seen: list[httpx.Request] = dataclasses.field(default_factory=list)
    pauses: list[float] = dataclasses.field(default_factory=list)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        """Serve one request, as the transport asks."""
        last = len(self.answers) - 1
        answer = self.answers[min(len(self.seen), last)]
        self.seen.append(request)
        if isinstance(answer, Exception):
            raise answer
        return answer

    @classmethod
    def answering(cls, *answers: Answer) -> Self:
        """Build an API that gives the answers in turn."""
        return cls(answers)

    @classmethod
    def quoting(cls, code: str, rate: float) -> Self:
        """Build an API that quotes the rate of the currency."""
        return cls((quote(code, rate),))

    async def pause(self, seconds: float) -> None:
        """Note a pause of the client, without waiting for it."""
        self.pauses.append(seconds)

    def client(
        self,
        attempts: int = retry.DEFAULT_ATTEMPTS,
        backoff: float = retry.DEFAULT_BACKOFF,
    ) -> ExchangeRates:
        """Build the client of this API, with the attempts and backoff."""
        return ExchangeRates(
            httpx.AsyncClient(
                transport=httpx.MockTransport(self),
                base_url="https://rates.test",
            ),
            attempts=attempts,
            backoff=backoff,
            sleep=self.pause,
        )
