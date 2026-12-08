"""M2.18b fix-1: Invariantenprüfung der Stichtagsabfragen (E76/E91/E92, Teststrategie 07).

Die Invarianten folgen direkt aus den Entscheidungen, nicht aus der Implementierung:
(i)  as_known_at hängt nur vom bis Stichtagsende (Folgetag 00:00 UTC, exklusiv) Erfassten ab:
     gleiches Ergebnis bei auf diese Ereignisse gekürzter Historie; kein Ergebnis trägt
     recorded_at/verified_at nach Stichtagsende; nie retroactive.
(ii) Ein as_valid_on-Ergebnis ohne retroactive ist identisch mit dem as_known_at-Ergebnis
     derselben URL am selben Stichtag (alle Felder außer mode/retroactive).
Zufällige, nach den Schreibregeln gültige Ereignisfolgen (add, Statuswechsel, Verifikation,
retire mit/ohne valid_to, erneutes add, Zeitzonen, Mitternachtsgrenzen, gleiche Zeitstempel).
"""

import random
from datetime import UTC, date, datetime, time, timedelta, timezone

from research.ir import IrQueryMode, IrSource
from research.ir.registry import states_on_day

SEED = 20261208
CASES = 5000
BASE = date(2025, 3, 1)
URLS = (("https://ir.example.com/rss", "rss"), ("https://ir.example.com/s.xml", "sitemap"))
ZONES = (UTC, timezone(timedelta(hours=2)), timezone(timedelta(hours=-5)))
CLOCK = (time(0, 0, 0), time(0, 1), time(10, 0), time(23, 59, 59))


def _end(day: date) -> datetime:
    return datetime.combine(day + timedelta(days=1), time(0), tzinfo=UTC)


def _make(**fields) -> IrSource:
    return IrSource.model_validate({"company_id": "c", "origin": "manual"} | fields)


def _times(rng: random.Random, count: int) -> list[datetime]:
    """Non-decreasing recording times; repeats model equal time stamps."""
    out: list[datetime] = []
    for _ in range(count):
        if out and rng.random() < 0.2:
            out.append(out[-1])
            continue
        local = datetime.combine(BASE + timedelta(days=rng.randint(0, 12)), rng.choice(CLOCK))
        stamp = local.replace(tzinfo=rng.choice(ZONES))
        out.append(stamp)
    out.sort(key=lambda t: t.astimezone(UTC))
    return out


def _end_after(rng: random.Random, start: date) -> date:
    return start + timedelta(days=rng.randint(1, 10))


def _case(rng: random.Random) -> list[IrSource]:
    """Event history (sequence order) obeying the registry write rules."""
    history: list[IrSource] = []
    last: dict[str, IrSource | None] = {url: None for url, _ in URLS}
    for stamp in _times(rng, rng.randint(2, 8)):
        url, kind = rng.choice(URLS)
        current = last[url]
        if current is None or current.status == "retired":  # add (new period)
            status = rng.choice(("unverified", "verified"))
            start = BASE + timedelta(days=rng.randint(-3, 10))
            end = _end_after(rng, start) if rng.random() < 0.4 else None
            fields = dict(url=url, kind=kind, status=status, valid_from=start, valid_to=end)
        else:
            choices = [s for s in ("unverified", "verified", "broken") if s != current.status]
            status = "retired" if rng.random() < 0.35 else rng.choice(choices)
            if status == "retired":
                end = _end_after(rng, current.valid_from) if rng.random() < 0.6 else None
                inherited = current.valid_to
                if end is None and inherited is not None:
                    # update_status keeps an inherited end only if not after the recording day.
                    end = inherited if inherited <= stamp.astimezone(UTC).date() else None
            else:
                end = current.valid_to
                if rng.random() < 0.15:
                    end = _end_after(rng, current.valid_from)
            fields = dict(
                url=url, kind=kind, status=status, valid_from=current.valid_from, valid_to=end
            )
        if status == "verified":
            checked = stamp - timedelta(hours=rng.choice((0, 0, 1, 30)))
            fields |= dict(verified_at=checked, verified_by="manual", note="geprüft")
        event = _make(recorded_at=stamp, **fields)
        history.append(event)
        last[url] = event
    return history


def _plain(item) -> dict:
    data = item.model_dump()
    data.pop("mode")
    data.pop("retroactive")
    return data


def _days(rng: random.Random, history: list[IrSource]) -> set[date]:
    days = {item.recorded_at.date() for item in history}
    days |= {item.valid_from for item in history}
    days |= {item.valid_to for item in history if item.valid_to is not None}
    days = {d for d in days} | {d - timedelta(days=1) for d in days}
    return set(rng.sample(sorted(days), min(4, len(days))))


def check_invariants(cases: int = CASES, seed: int = SEED) -> list[str]:
    rng = random.Random(seed)
    violations: list[str] = []
    for case in range(cases):
        history = _case(rng)
        for day in sorted(_days(rng, history)):
            end = _end(day)
            known = states_on_day(history, day, IrQueryMode.AS_KNOWN_AT)
            truncated = [item for item in history if item.recorded_at < end]
            if known != states_on_day(truncated, day, IrQueryMode.AS_KNOWN_AT):
                violations.append(f"{case} {day} (i) Kürzung")
            for item in known:
                late = item.recorded_at >= end or (
                    item.verified_at is not None and item.verified_at >= end
                )
                if late or item.retroactive:
                    violations.append(f"{case} {day} (i) spät/Kennzeichen")
            by_url = {item.url: _plain(item) for item in known}
            for item in states_on_day(history, day, IrQueryMode.AS_VALID_ON):
                if not item.retroactive and by_url.get(item.url) != _plain(item):
                    violations.append(f"{case} {day} (ii) {item.url}")
    return violations


def test_invariants_random_histories():
    assert check_invariants() == []


def test_generator_covers_relevant_shapes():
    rng = random.Random(SEED)
    histories = [_case(rng) for _ in range(500)]
    events = [item for history in histories for item in history]
    statuses = {item.status for item in events}
    assert statuses == {"unverified", "verified", "broken", "retired"}
    assert any(e.status == "retired" and e.valid_to is None for e in events)
    assert any(e.status == "retired" and e.valid_to is not None for e in events)
    readds = sum(
        1
        for history in histories
        for i, item in enumerate(history)
        if any(p.url == item.url and p.status == "retired" for p in history[:i])
    )
    assert readds > 50
    assert any(e.recorded_at.time() == time(0) for e in events)
    assert any(len({e.recorded_at for e in h}) < len(h) for h in histories)
