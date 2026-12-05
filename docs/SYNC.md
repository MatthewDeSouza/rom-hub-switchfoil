# Syncing a shop when its source is saved

A Tinfoil or CyberFoil shop records a client when the client reads the
shop's index with its identity headers. Ownfoil-style shops list the device
only after that, with the note "Once your client syncs the index
successfully, the device will appear here." The plugin reads an index only
during a search, so a shop does not see ROMarr until someone searches, and
an operator who has just added a shop has no sign that it works.

The expected behaviour is the one a console client has. Saving the sources
reads every shop's index once, ROMarr shows progress while it does, and the
result says per shop whether the sync worked and how many files it found.

## What the plugin provides

`switchfoil/sync.py` holds the `Sync` class. `Sync(ctx).sync()` reads every
configured source through the same `read_source` a search uses, so the shop
sees the same CyberFoil identity headers and the same stable `Uid`. A source
that fails does not stop the others. With no usable source it raises
`SyncRefused`.

The return value is JSON-serialisable:

```json
{
  "ok": false,
  "synced": 1,
  "total": 2,
  "entries": 412,
  "sources": [
    {"name": "Home", "url": "https://shop.example", "ok": true,
     "entries": 412, "skipped": 0, "indexes": 3, "error": ""},
    {"name": "Friend", "url": "https://friend.example", "ok": false,
     "entries": 0, "skipped": 0, "indexes": 0,
     "error": "Friend: https://friend.example answered HTTP 403. ..."}
  ],
  "problems": []
}
```

`ok` is true only when every source synced and every source line parsed.
No URL or message in it carries credentials.

While it runs, the class calls `ctx.progress(done, total, message)` when
the host provides it. `done` and `total` count sources, so `done` moves from
0 to `total`, and the message names the source and the index just read:

```text
0/2  Syncing 2 sources
0/2  Home: reading https://shop.example
0/2  Home: read https://shop.example/api/shop/sections, 412 files so far
1/2  Home: synced 412 files from 1 index
1/2  Friend: reading https://friend.example
2/2  Friend: failed. Friend: https://friend.example answered HTTP 403. ...
```

Without `ctx.progress` the sync runs silently and the result carries the
same information at the end.

## What rom-hub needs

The manifest parser rejects an unknown capability, so `manifest.toml` does
not declare `sync` yet. Declaring it now would stop the plugin installing.

1. **A `sync` capability.** Add `sync` to `KNOWN_CAPABILITIES` in
   `manifest.py`, and a `sync` method to the runner that loads the
   entrypoint and returns `instance.sync()`. A plugin declares it as
   `sync = "switchfoil.sync:Sync"`.
2. **A `progress` host method.** Plugins already send `call` frames for
   `http.get` and `http.post`, so progress needs no new frame kind. The SDK
   gains `ctx.progress(done, total, message)`, which sends a `call` with
   method `progress` and params `{"done", "total", "message"}`. The host
   answers it in `_serve_plugin_call` with an empty result and passes it to
   a callback the caller supplied, or drops it when there is none. It is
   not a network request, so the network policy does not apply. The host
   caps the message length and checks that the counts are integers.
3. **An entry point for callers.** A Python API such as
   `sync_plugin(slug, on_progress=None)`, and a CLI command such as
   `rom-hub plugin sync <slug>` that prints each progress event as one JSON
   line and the result last. ROMarr runs rom-hub through both today.

A sync reads more than one index, so the call needs a longer deadline than
a search. Resetting the watchdog on each progress call is one way to give a
long sync time without letting a stalled one hang.

## What ROMarr needs

1. After `plugin_dashboard.save` succeeds for a plugin that declares
   `sync`, start the sync as a background job instead of reloading the page
   at once.
2. An endpoint that returns the job's state, the latest `done`, `total`
   and `message`, and the result once it has finished.
3. On the plugin page, a progress bar that polls the endpoint, then a table
   of the per-source result with each error. A **Sync now** button runs the
   same job without saving.

## When the host supports it

Declare the capability in `manifest.toml`, bump the plugin version, and
tag the release:

```toml
[capabilities]
search   = "switchfoil.search:Search"
importer = "switchfoil.importer:Importer"
sync     = "switchfoil.sync:Sync"
```
