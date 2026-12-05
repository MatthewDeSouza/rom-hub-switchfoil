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

This plugin declares the sync capability as
`sync = "switchfoil.sync:Sync"`. It requires a ROM Hub build with
[brokered plugin sync support](https://github.com/BlizzHacker/rom-hub/pull/73).
Older hosts should keep using v0.1.0.

## What ROMarr needs

1. After `plugin_dashboard.save` succeeds for a plugin that declares
   `sync`, start the sync as a background job instead of reloading the page
   at once.
2. An endpoint that returns the job's state, the latest `done`, `total`
   and `message`, and the result once it has finished.
3. On the plugin page, a progress bar that polls the endpoint, then a table
   of the per-source result with each error. A **Sync now** button runs the
   same job without saving.

## Verify a sync

Run the following with a configured source and a compatible host, or use
**Sync now** in the ROMarr plugin dashboard.

    rom-hub plugin sync switchfoil
