"""Reading every source's index once, as a client does when it syncs a shop.

A Tinfoil or CyberFoil shop records a client when the client reads the
shop's index with its identity headers, and an Ownfoil-style shop lists the
device only after that ("Once your client syncs the index successfully, the
device will appear here"). The plugin otherwise reads an index only during
a search, so a shop does not see ROMarr until someone searches. A sync
reads every index right after the sources are saved, and reports progress
while it does.

rom-hub has no `sync` capability yet, and its manifest parser rejects an
unknown capability, so manifest.toml does not declare this class until
rom-hub supports it. The host side is described in
docs/SYNC.md.

Progress goes to `ctx.progress(done, total, message)` when the host
provides it, where `done` and `total` count sources. Without it the sync
runs silently and only the result reports what happened.
"""

import sys
from dataclasses import asdict, dataclass

from .shops import SourceError, read_source
from .sources import parse_sources


class SyncRefused(Exception):
    pass


@dataclass(frozen=True)
class SourceSync:
    """What one source's sync found. `error` is set when it failed."""

    name: str
    url: str
    ok: bool
    entries: int = 0
    skipped: int = 0
    indexes: int = 0
    error: str = ""


def warn(message: str) -> None:
    # rom-hub keeps the tail of plugin stderr for diagnostics.
    print(f"switchfoil: {message}", file=sys.stderr)


def plural(count: int, word: str, many: str = "") -> str:
    return f"{count} {word}" if count == 1 else f"{count} {many or word + 's'}"


class Sync:
    def __init__(self, ctx):
        self.ctx = ctx

    def _report(self, done: int, total: int, message: str) -> None:
        report = getattr(self.ctx, "progress", None)
        if callable(report):
            report(done, total, message)

    def _sync_source(self, source, done: int, total: int) -> SourceSync:
        indexes = 0

        def on_index(url: str, entries: int) -> None:
            nonlocal indexes
            indexes += 1
            self._report(
                done,
                total,
                f"{source.name}: read {url}, {plural(entries, 'file')} so far",
            )

        try:
            entries, skipped = read_source(self.ctx.http, source, on_index=on_index)
        except SourceError as exc:
            return SourceSync(source.name, source.url, False, indexes=indexes, error=str(exc))
        return SourceSync(source.name, source.url, True, len(entries), skipped, indexes)

    def sync(self) -> dict:
        """Read every configured source's index and report what each held.

        A source that fails does not stop the others. Raises SyncRefused
        when no usable source is configured.
        """
        config = self.ctx.config or {}
        sources, problems = parse_sources(config.get("sources") or [])
        for problem in problems:
            warn(problem)
        if not sources:
            raise SyncRefused(
                "no usable source is configured. Add a line of the form "
                "name|https://your-server.example to the sources setting"
            )

        total = len(sources)
        self._report(0, total, f"Syncing {plural(total, 'source')}")
        results: list[SourceSync] = []
        for done, source in enumerate(sources):
            self._report(done, total, f"{source.name}: reading {source.url}")
            result = self._sync_source(source, done, total)
            results.append(result)
            if result.ok:
                message = (
                    f"{source.name}: synced {plural(result.entries, 'file')} "
                    f"from {plural(result.indexes, 'index', 'indexes')}"
                )
            else:
                message = f"{source.name}: failed. {result.error}"
                warn(f"sync failed. {result.error}")
            self._report(done + 1, total, message)

        synced = sum(1 for r in results if r.ok)
        return {
            "ok": synced == total and not problems,
            "synced": synced,
            "total": total,
            "entries": sum(r.entries for r in results),
            "sources": [asdict(r) for r in results],
            "problems": problems,
        }
