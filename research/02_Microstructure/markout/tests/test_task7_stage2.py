"""QMS 86 stage-2 counterexamples. All measurement inputs and approvals are synthetic."""

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import test_task7_gm as fx
import test_task7_qa as qx
import test_task7_eligibility as ex
import task7_gm_measurement as gm


def approve_fixture(root, manifest, windows, files=None):
    """Create an approval only within a test-owned temporary directory."""
    m = json.loads(manifest.read_text(encoding="utf-8"))
    report = root / "report.md"
    report.write_text(
        "Synthetic contract; no authority outside this temporary test.\n", encoding="utf-8", newline="\n"
    )
    if not (root / "DATA_MAP.md").exists():
        (root / "DATA_MAP.md").write_bytes(b"Synthetic source listing; no real source authorization.\n")
    admission = dict(
        fx.GRANTED,
        data_map_sha256=hashlib.sha256((root / "DATA_MAP.md").read_bytes()).hexdigest(),
        report_sha256=hashlib.sha256(report.read_bytes()).hexdigest(),
        input_manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
        recorder_files=(
            files
            if files is not None
            else [
                {"name": f["name"], "sha256": f["sha256"]}
                for f in m["files"]
                if f["class"] == "v3_recorder"
            ]
        ),
        windows=windows,
    )
    p = root / "admission.json"
    p.write_text(json.dumps(admission, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return p


class Stage2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_rows(self, rows, windows):
        arch, pin, digests = fx.build_archive(self.root, {fx.rec_name(): rows})
        manifest = fx.build_manifest(self.root, arch, pin, digests)
        approve_fixture(self.root, manifest, windows)
        out = self.root / "e1"
        self.assertEqual(gm.run_measurement(fx.argv_for(manifest, pin, out)), 0)
        return out

    def test_late_books_change_mean_to_point_two(self):
        rows = [fx.session_start(fx.WTS - 300)]
        windows = []
        for j in range(5):
            w = fx.WTS + j * 1800
            cid = fx.cid_of(j + 1)
            windows.append({"cid": cid, "window_ts": w})
            trades = [
                fx.trade(w + s, (w + s) * 1000, cid=cid, wts=w) for s in (100.25, 110.25, 120.25, 130.25)
            ]
            rows.extend(sorted(fx.window_rows(w, cid, trades), key=lambda x: x["t"]))
            rows.append({"src": "BIN", "t": w + 1203, "exch": (w + 1203) * 1000})
            for k, t in enumerate(trades):
                rows.append(fx.book(w + 1204 + k, 0.70, 0.72, t["exch"] + 950, cid=cid, wts=w))
        rows.append(fx.session_stop(fx.WTS + 9000))
        out = self.run_rows(rows, windows)
        _, values = fx.read_csv(out / "csv/e1_V_own.csv")
        c = [
            r
            for r in values
            if r["statistic"] == "mean"
            and r["horizon_type"] == "clock"
            and r["horizon"] == "1"
            and r["weighting"] == "window_equal"
            and r["cell_status"] == "ok"
        ]
        self.assertEqual(len(c), 1)
        self.assertEqual(c[0]["value"], "0.2", "all 20 late books belong to the V candidate population")

    def test_last_venue_observation_is_not_shutdown(self):
        w, cid = fx.WTS, fx.CID
        rows = [fx.session_start(w - 300)] + fx.window_rows(
            w, cid, [fx.trade(w + 898.25, (w + 898.25) * 1000)]
        )
        rows.append(fx.session_stop(w + 920))
        out = self.run_rows(sorted(rows, key=lambda x: x["t"]), [{"cid": cid, "window_ts": w}])
        _, led = fx.read_csv(out / "csv/excl_V_own.csv")
        self.assertEqual(
            sum(
                int(r["n_rev_defined"])
                for r in led
                if r["horizon_type"] == "clock" and r["horizon"] == "1"
            ),
            1,
        )

    def test_strict_reap_and_identity_exclude(self):
        w, cid = fx.WTS, fx.CID
        rows = [fx.session_start(w - 300)] + fx.window_rows(
            w, cid, [fx.trade(w + 10.25, (w + 10.25) * 1000)], reap_logged=True
        )
        rows.extend([fx.feed_start(w + 920, cid, w, end_ts=w + 901), fx.session_stop(w + 930)])
        out = self.run_rows(sorted(rows, key=lambda x: x["t"]), [{"cid": cid, "window_ts": w}])
        _, led = fx.read_csv(out / "csv/excl_R_own.csv")
        self.assertEqual(
            sum(
                int(r["n_eligible"]) for r in led if r["horizon_type"] == "clock" and r["horizon"] == "1"
            ),
            0,
        )

    def test_engine_without_context_refused(self):
        with self.assertRaises((gm.Refused, TypeError)):
            gm.Engine(None)

    def test_changed_report_refused(self):
        """A syntactically valid approval hash does not authorize different report bytes."""
        self.refused_manifest(edit_admission=lambda a: a.update(report_sha256="0" * 64))

    def test_changed_manifest_binding_refused(self):
        self.refused_manifest(edit_admission=lambda a: a.update(input_manifest_sha256="0" * 64))

    def test_requested_file_date_outside_admission_refused(self):
        rows = [fx.session_start(fx.WTS - 300)] + fx.window_rows(
            fx.WTS, fx.CID, [fx.trade(fx.WTS + 10.25, (fx.WTS + 10.25) * 1000)]
        ) + [fx.session_stop(fx.WTS + 920)]
        arch, pin, ds = fx.build_archive(self.root, {fx.rec_name(): rows})
        manifest = fx.build_manifest(self.root, arch, pin, ds)
        approve_fixture(self.root, manifest, [{"cid": fx.CID, "window_ts": fx.WTS}])
        out = self.root / "refused_date"
        with self.assertRaisesRegex(gm.Refused, "outside admitted file population"):
            gm.run_measurement(fx.argv_for(manifest, pin, out) + ["--days", "20261001"])
        self.assertFalse(out.exists())

    def test_boolean_keepalive_is_anomaly_not_coverage(self):
        rows = qx.standard_window(trades=1) + [qx.session_stop(qx.WTS + 920)]
        n = 0
        for row in rows:
            if row.get("src") == "PM_BOOK":
                row["k"] = True
                n += 1
        arch, pin = qx.build_archive(self.root, {qx.rec_name(): rows})
        out = self.root / "qa"
        qx.run(arch, pin, out)
        day = qx.load_day(out)
        counts = day["1_integrity_coverage"]["rows_by_stream"]
        self.assertEqual(counts.get("PM_BOOK_keepalive", 0), 0)
        self.assertEqual(counts["PM_BOOK_keepalive_anomaly"], n)
        self.assertEqual(counts.get("PM_BOOK_genuine", 0), 0)
        pop = day["7_contract_eligibility_diagnostics"]["population_counts"]
        self.assertEqual(pop["windows"]["flags"]["observation_silence"], 1)
        self.assertEqual(pop["rules"]["R"]["eligible"], 0)

    def refused_manifest(self, edit_manifest=None, edit_admission=None):
        rows = [fx.session_start(fx.WTS - 300)] + fx.window_rows(
            fx.WTS, fx.CID, [fx.trade(fx.WTS + 10.25, (fx.WTS + 10.25) * 1000)]
        )
        rows.append(fx.session_stop(fx.WTS + 920))
        arch, pin, ds = fx.build_archive(self.root, {fx.rec_name(): sorted(rows, key=lambda x: x["t"])})
        m = fx.build_manifest(self.root, arch, pin, ds)
        if edit_manifest:
            obj = json.loads(m.read_text())
            edit_manifest(obj)
            m.write_text(json.dumps(obj), encoding="utf-8")
        a = approve_fixture(self.root, m, [{"cid": fx.CID, "window_ts": fx.WTS}])
        if edit_admission:
            obj = json.loads(a.read_text())
            edit_admission(obj)
            a.write_text(json.dumps(obj), encoding="utf-8")
        out = self.root / "refused"
        with self.assertRaises(gm.Refused):
            gm.run_measurement(fx.argv_for(m, pin, out))
        self.assertFalse(out.exists())

    def test_duplicate_manifest_refused(self):
        self.refused_manifest(edit_manifest=lambda m: m["files"].append(copy.deepcopy(m["files"][0])))

    def test_classification_is_not_admission(self):
        self.refused_manifest(edit_admission=lambda a: a.update(recorder_files=[]))

    def test_window_outside_admission_refused(self):
        self.refused_manifest(
            edit_admission=lambda a: a.update(windows=[{"cid": fx.CID, "window_ts": fx.WTS + 900}])
        )

    def test_sidecar_two_daily_files_later(self):
        t = qx.WTS + 1
        rows = qx.standard_window(trades=1) + [qx.session_stop(qx.WTS + 920)]
        files = {
            qx.rec_name(): rows,
            qx.side_name("20260917"): [],
            qx.side_name("20260919"): [qx.sc_trade(qx.tx_hash(1), t, t + 172800)],
            qx.side_name("20260920"): [],
        }
        arch, pin = qx.build_archive(self.root, files)
        out = self.root / "qa"
        qx.run(arch, pin, out, ["--days", "20260917"])
        day = qx.load_day(out)
        self.assertEqual(day["4_cross_source"]["totals"]["shared"], 1)

    def test_keepalive_only_has_no_contract_coverage(self):
        rows = qx.standard_window(trades=1) + [qx.session_stop(qx.WTS + 920)]
        for row in rows:
            if row.get("src") == "PM_BOOK":
                row["k"] = 1
        arch, pin = qx.build_archive(self.root, {qx.rec_name(): rows})
        out = self.root / "qa"
        qx.run(arch, pin, out)
        pop = qx.load_day(out)["7_contract_eligibility_diagnostics"]["population_counts"]
        self.assertEqual(pop["windows"]["flags"]["observation_silence"], 1)
        self.assertEqual(pop["rules"]["R"]["eligible"], 0)

    def test_hand_computed_full_population_parity(self):
        """Seven windows and sixteen notifications: hand census in the stage-1 fixture,
        now exercised through both independent consumers including all exclusion flags.
        Expectations below are constants, not outputs of a selector under test.
        """
        sid = "1789554400"
        wc = 1789554600
        w1, w2, w3, w4, w5, w6 = (ex.WTS + 900 * i for i in range(6))
        cids = {
            name: ex.cid_of(100 + i) for i, name in enumerate(("C", "W1", "W2", "W3", "W4", "W5", "W6"))
        }
        body = []
        tx = iter(range(1, 1000))

        def win(name, wts, trades, reap_logged=None, inv_field=0, extra_feed=None, **dense_kw):
            cid = cids[name]
            body.append(ex.feed_start(wts - 121.0, cid, wts))
            if extra_feed is not None:
                body.append(ex.feed_start(wts - 100.0, cid, wts, end_ts=extra_feed))
            body.extend(ex.dense(wts, cid, **dense_kw))
            for x, exch, inv in trades:
                body.append(
                    ex.pm_trade(
                        float(wts) + x,
                        ex.ms(wts, x) if exch is ex._ABSENT else exch,
                        cid,
                        wts,
                        n=next(tx),
                        inv=inv,
                    )
                )
            if reap_logged is not None:
                body.append(
                    ex.reap(wts + 910.0, cid, wts, ex.counters(reap_logged, inv_field=inv_field))
                )

        t = lambda x: (x, ex._ABSENT, None)  # noqa: E731 -- a plain trade at offset x
        win("C", wc, [t(100), t(-50)], 2)
        win("W1", w1, [t(100), t(700), t(880), t(-50), (300, None, ["exch"])], 5, inv_field=1)
        win("W2", w2, [t(10), t(302), t(199.5)], 3, up_from=30, skip_up=(300, 301), crossed_up=(199,))
        win(
            "W3",
            w3,
            [t(400.5), t(600.5), t(700.5)],
            3,
            crossed_up=(401,),
            skip_up=(608, 609, 610, 702, 703, 704),
        )
        win("W4", w4, [t(100)], None, skip_dn=tuple(range(201, 261)))
        win("W5", w5, [t(100)], 1, skip_dn=tuple(range(201, 261)))
        win("W6", w6, [t(100)], 1, extra_feed=float(w6 + 905))
        rows = (
            [ex.session_start(wc - 200.0, sid)] + ex.by_time(body) + [ex.session_stop(w6 + 920.0, sid)]
        )
        arch, pin = qx.build_archive(self.root, {qx.rec_name(sid=sid): rows})
        qo = self.root / "qa"
        qx.run(arch, pin, qo)
        day = qx.load_day(qo)["7_contract_eligibility_diagnostics"]
        manifest = qo / "input_manifest.json"
        admission = approve_fixture(
            self.root,
            manifest,
            [
                {"cid": cids[n], "window_ts": w}
                for n, w in zip(("C", "W1", "W2", "W3", "W4", "W5", "W6"), (wc, w1, w2, w3, w4, w5, w6))
            ],
        )
        eo = self.root / "e1"
        gm.run_measurement(
            fx.argv_for(manifest, pin, eo)
            + ["--admission", str(admission), "--report", str(self.root / "report.md"), "--data-map", str(self.root / "DATA_MAP.md")]
        )
        got = json.loads((eo / "population_counts.json").read_text())
        self.assertEqual(got, day["population_counts"])
        self.assertEqual(got, day["run_population_counts"])
        w = got["windows"]
        self.assertEqual(
            [
                w[k]
                for k in (
                    "n_windows",
                    "excluded_union",
                    "retained",
                    "notifications",
                    "notifications_in_excluded_windows",
                )
            ],
            [7, 4, 3, 16, 5],
        )
        self.assertEqual(
            w["flags"],
            {"session_boundary": 1, "cutover": 1, "observation_silence": 2, "identity_conflict": 1},
        )
        hand = {
            "clock_1": (6, 1),
            "clock_10": (5, 2),
            "clock_60": (4, 3),
            "clock_300": (2, 5),
            "event_1": (6, 1),
            "event_5": (6, 1),
            "event_20": (4, 3),
        }
        for r, minus in [("R", 0), ("V", 1)]:
            L = got["rules"][r]
            self.assertEqual(
                [
                    L[k]
                    for k in (
                        "archive",
                        "excluded_union",
                        "eligible",
                        "baseline_undefined",
                        "baseline_defined",
                        "horizon_common",
                    )
                ],
                [16, 6 + minus, 10 - minus, 3, 7 - minus, 2 - minus],
            )
            self.assertEqual(
                L["baseline_undefined_by_reason"], {"no_row": 1, "ineligible_book": 1, "freshness": 1}
            )
            for key, (defined, undefined) in hand.items():
                H = L["horizons"][key]
                self.assertEqual((H["h_defined"], H["h_undefined"]), (defined - minus, undefined))
                for basis, expected in [
                    ("own", defined - minus),
                    ("rule_common", defined - 1),
                    ("horizon_common", 2 - minus),
                ]:
                    self.assertEqual(H[basis], expected)
                    _, ledger = fx.read_csv(eo / f"csv/excl_{r}_{basis}.csv")
                    typ, h = key.split("_")
                    chosen = [x for x in ledger if x["horizon_type"] == typ and x["horizon"] == h]
                    self.assertEqual(sum(int(x["n_in_cell"]) for x in chosen), expected)
                    self.assertEqual(sum(int(x["n_excluded_union"]) for x in chosen), 6 + minus)
        self.assertTrue(all(x["closed"] for x in got["identities"]))


if __name__ == "__main__":
    unittest.main()
