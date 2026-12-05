import unittest
from contextlib import redirect_stderr
from io import StringIO

from fakes import BASE, DLC, PASSWORD, PASSWORD_IN_URL, UPDATE, USER, ctx, sections

from switchfoil.sync import Sync, SyncRefused

A = "https://a.your-server.example"
B = "https://b.your-server.example"


def files(*names):
    return {"files": [{"url": f"/f/{name}", "size": 1000} for name in names]}


def with_progress(context):
    events = []
    context.progress = lambda done, total, message: events.append((done, total, message))
    return context, events


def run(context):
    err = StringIO()
    with redirect_stderr(err):
        result = Sync(context).sync()
    return result, err.getvalue()


class SyncTests(unittest.TestCase):
    def test_reads_every_index_and_reports_progress(self):
        routes = {
            A: (200, {**files(BASE), "directories": ["/more"]}),
            A + "/more": (200, files(UPDATE, DLC)),
            B + "/api/shop/sections": (200, sections({"url": f"/f/{BASE}"})),
        }
        context, events = with_progress(ctx(routes, ["ShopA|" + A + "|tinfoil", "ShopB|" + B]))
        result, _ = run(context)

        self.assertTrue(result["ok"])
        self.assertEqual((result["synced"], result["total"], result["entries"]), (2, 2, 4))
        shop_a, shop_b = result["sources"]
        self.assertEqual((shop_a["entries"], shop_a["indexes"]), (3, 2))
        self.assertEqual((shop_b["entries"], shop_b["indexes"]), (1, 1))
        self.assertIn(A + "/more", context.http.urls())

        self.assertEqual(events[0], (0, 2, "Syncing 2 sources"))
        self.assertEqual(events[-1], (2, 2, "ShopB: synced 1 file from 1 index"))
        self.assertIn((1, 2, "ShopA: synced 3 files from 2 indexes"), events)
        self.assertIn((0, 2, f"ShopA: read {A}/more, 3 files so far"), events)
        dones = [done for done, _, _ in events]
        self.assertEqual(dones, sorted(dones))

    def test_a_failing_source_does_not_stop_the_others(self):
        routes = {A: (403, "forbidden"), B: (200, files(BASE))}
        context, events = with_progress(
            ctx(routes, ["ShopA|" + A + "|tinfoil", "ShopB|" + B + "|tinfoil"])
        )
        result, err = run(context)

        self.assertFalse(result["ok"])
        self.assertEqual(result["synced"], 1)
        failed = result["sources"][0]
        self.assertFalse(failed["ok"])
        self.assertIn("HTTP 403", failed["error"])
        self.assertTrue(result["sources"][1]["ok"])
        self.assertEqual(events[-1][:2], (2, 2))
        self.assertIn("ShopA: failed.", events[2][2])
        self.assertIn("HTTP 403", err)

    def test_a_bad_source_line_is_reported_and_the_rest_sync(self):
        routes = {A: (200, files(BASE))}
        result, err = run(ctx(routes, ["ShopA|" + A + "|tinfoil", "not a source line"]))
        self.assertFalse(result["ok"])
        self.assertEqual(result["synced"], 1)
        self.assertEqual(len(result["problems"]), 1)
        self.assertIn("name|url", err)

    def test_no_sources_is_refused_without_a_request(self):
        context = ctx({}, [])
        with self.assertRaises(SyncRefused):
            run(context)
        self.assertEqual(context.http.calls, [])

    def test_runs_without_a_progress_channel(self):
        context = ctx({A: (200, files(BASE))}, ["ShopA|" + A + "|tinfoil"])
        self.assertFalse(hasattr(context, "progress"))
        result, _ = run(context)
        self.assertTrue(result["ok"])

    def test_sends_the_client_identity_the_shop_records(self):
        line = f"ShopA|https://{USER}:{PASSWORD_IN_URL}@a.your-server.example|tinfoil"
        context = ctx({A: (200, files(BASE))}, [line])
        run(context)
        (headers,) = context.http.headers_for(A)
        self.assertEqual(headers["User-Agent"], "cyberfoil")
        self.assertEqual(len(headers["Uid"]), 64)
        self.assertTrue(headers["Authorization"].startswith("Basic "))

    def test_credentials_stay_out_of_progress_and_result(self):
        line = f"ShopA|https://{USER}:{PASSWORD_IN_URL}@a.your-server.example|tinfoil"
        for status in (200, 401):
            context, events = with_progress(ctx({A: (status, files(BASE))}, [line]))
            result, err = run(context)
            text = repr(result) + repr(events) + err
            for secret in (PASSWORD, PASSWORD_IN_URL, USER):
                self.assertNotIn(secret, text)


if __name__ == "__main__":
    unittest.main()
