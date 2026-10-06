"""Independent-review counterexamples (#87), reconstructed as synthetic fixtures.

Literal expectations come from REVIEW.md, not production selectors. All inputs,
admission records and mutations live in each test's TemporaryDirectory.
"""
import copy
import json
import tempfile
import unittest
import shutil
from pathlib import Path
from unittest import mock

import task7_gm_measurement as gm
import test_task7_gm as fx
import test_task7_qa as qx
import test_task7_stage2 as sx


def rows():
    w = fx.WTS
    return sorted([fx.session_start(w - 300)] + fx.window_rows(
        w, fx.CID, [qx.trade(w + 10.25, (w + 10.25) * 1000)]
    ) + [fx.session_stop(w + 930)], key=lambda r: r['t'])


class ReviewRepairs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def qa(self, rs, extra=None, args=()):
        a, p = qx.build_archive(self.root, {fx.rec_name(): rs, **(extra or {})})
        out = self.root / 'qa'
        qx.run(a, p, out, args)
        return qx.load_day(out)

    def context(self, rs=None):
        a, p, ds = fx.build_archive(self.root, {fx.rec_name(): rows() if rs is None else rs})
        m = fx.build_manifest(self.root, a, p, ds)
        return a, p, m, gm.validate_admission(m, self.root/'admission.json', self.root/'report.md', p)

    def unlisted(self, digest, missing=False):
        a, p, ds = fx.build_archive(self.root, {fx.rec_name(): [fx.session_start(fx.WTS - 300)]})
        rogue = fx.rec_name(day='20260918')
        fx.write_gz(a/rogue, rows())
        m = fx.build_manifest(self.root, a, p, ds)
        obj = json.loads(m.read_text(encoding='utf-8'))
        obj['files'].append(fx.file_entry(rogue, digest))
        m.write_text(json.dumps(obj), encoding='utf-8')
        record = {'name': rogue, 'sha256': digest}
        if missing:
            record.pop('sha256')
        sx.approve_fixture(self.root, m, [{'cid': fx.CID, 'window_ts': fx.WTS}], [record])
        with self.assertRaises(gm.Refused):
            gm.validate_admission(m, self.root/'admission.json', self.root/'report.md', p)

    def test_f1_unlisted_null_digest_refused(self):
        self.unlisted(None)

    def test_f1_unlisted_missing_digest_refused(self):
        self.unlisted(None, missing=True)

    def test_f1_unlisted_real_digest_refused(self):
        self.unlisted('a' * 64)

    def test_f2_malformed_bytes_never_extend_session(self):
        rs = rows()[:-1]
        next(r for r in rs if r.get('ev') == 'window_reap')['t'] = None
        rs.append(('{"t":' + str(fx.WTS + 930) + ',"src":"BIN",').encode())
        d = self.qa(rs)
        self.assertEqual(d['1_integrity_coverage']['malformed_lines'], 1)
        pop = d['7_contract_eligibility_diagnostics']['population_counts']
        self.assertEqual(pop['rules']['R']['eligible'], 0, 'truncated prefix is not coverage')
        self.assertEqual(pop['rules']['V']['eligible'], 0)

    def test_f2_valid_parsed_record_extends_session(self):
        rs = rows()[:-1]
        next(r for r in rs if r.get('ev') == 'window_reap')['t'] = None
        d = self.qa(rs + [{'t': fx.WTS + 930, 'src': 'BIN'}])
        self.assertEqual(d['7_contract_eligibility_diagnostics']['population_counts']['rules']['R']['eligible'], 1)

    def test_f3_next_book_is_clock_ordered(self):
        rs = rows()
        b = next(r for r in rs if r.get('src') == 'PM_BOOK' and r.get('leg') == 'UP' and r['t'] == fx.WTS+11)
        rs.remove(b)
        j = next(i for i, r in enumerate(rs) if r.get('src') == 'PM_BOOK' and r.get('leg') == 'UP' and r['t'] == fx.WTS+12)
        rs.insert(j+1, b)
        v = self.qa(rs)['5_research_availability']['next_eligible_book_within_s']['1']
        self.assertEqual((v['num'], v['den']), (1, 1), '11 - 10.25 = 0.75 seconds')

    def test_f4_reap_compares_complete_input(self):
        rs = rows()
        rs.insert(-1, qx.trade(fx.WTS+925, (fx.WTS+20.25)*1000, tx=qx.tx_hash(42)))
        d = self.qa(rs)
        v = d['2_identity_accounting']['reaps']
        self.assertEqual(v['match'], 0)
        self.assertEqual(v['mismatch'], 1)
        self.assertTrue(d['7_contract_eligibility_diagnostics']['window_ledger'][0]['excluded'])

    def bad_stamp(self, field, value, literal=False):
        rs = rows()
        i = next(i for i,r in enumerate(rs) if r.get('src') == 'PM_BOOK')
        rs[i][field] = value
        if literal:
            rs[i] = json.dumps(rs[i]).replace('Infinity', '1e999').encode()
        d = self.qa(rs)
        f = d['1_integrity_coverage']
        self.assertEqual(f['malformed_lines'], 0)
        # A bad stamp is diagnosed, never allowed to poison extrema or distributions.
        self.assertGreater(d['3_timing_eligibility']['timestamp_diagnostics'].get(field+'_unorderable', 0)
                           + d['3_timing_eligibility']['timestamp_diagnostics'].get(field+'_utc_unrepresentable', 0), 0)

    def test_f5_nan_venue_stamp_counted(self):
        self.bad_stamp('exch', float('nan'))

    def test_f5_overflow_json_venue_stamp_counted(self):
        self.bad_stamp('exch', float('inf'), literal=True)

    def test_f5_finite_unrepresentable_stamp_counted(self):
        self.bad_stamp('exch', 1e100)

    def test_f5_nan_receipt_stamp_counted(self):
        self.bad_stamp('t', float('nan'))

    def test_f5_finite_unrepresentable_receipt_stamp_counted(self):
        self.bad_stamp('t', 1e100)

    def test_f5_sidecar_nonfinite_stamps_counted(self):
        side = qx.sc_trade(qx.tx_hash(7), fx.WTS+10, fx.WTS+300)
        side.update(trade_ts=float('inf'), ts_recorded=float('nan'))
        d = self.qa(rows(), {qx.side_name(): [side]})
        # Full sidecar scan diagnostics are retained in the manifest, even with no match.
        m = json.loads((self.root/'qa/input_manifest.json').read_text(encoding='utf-8'))
        rendered = json.dumps(m)
        self.assertIn('trade_ts_unorderable', rendered)
        self.assertIn('ts_recorded_unorderable', rendered)
        self.assertEqual(d['1_integrity_coverage']['malformed_lines'], 0)

    def test_f9_session_csv_preserves_fractional_time(self):
        rs = rows()
        rs[-1]['t'] += 0.123456
        a,p,m,c = self.context(rs)
        out = self.root/'e1'
        gm.run_measurement(fx.argv_for(m,p,out))
        _, table = fx.read_csv(out/'csv/ledger_sessions.csv')
        self.assertEqual(float(table[0]['last_row_t']), rs[-1]['t'])

    def test_source_listing_binding_refuses_changed_listing(self):
        a, p, m, c = self.context()
        (self.root/'DATA_MAP.md').write_text('Different source listing\n', encoding='utf-8')
        with self.assertRaisesRegex(gm.Refused, 'data_map_sha256'):
            gm.validate_admission(m, self.root/'admission.json', self.root/'report.md', p)

    def test_identical_archive_location_override_preserves_manifest(self):
        a, p, m, c = self.context()
        copied = self.root/'copied_archive'
        shutil.copytree(a, copied)
        # Retain the original directory; the override is proved by the returned file paths.
        rebound = gm.validate_admission(m, self.root/'admission.json', self.root/'report.md', p,
                                       archive_path=copied)
        self.assertTrue(all(f.path.parent == copied for f in rebound.files))
        self.assertEqual(rebound.manifest_bytes, m.read_bytes())
        self.assertEqual(gm.Engine(rebound).run().population['rules']['R']['eligible'], 1)

    def test_f6_unread_context_has_no_arrival_bound(self):
        later = fx.rec_name(day='20260919')
        d = self.qa(rows()[:-1], {later: [qx.trade(fx.WTS+172900, (fx.WTS+20.25)*1000),
                                        fx.session_stop(fx.WTS+172930)]}, ['--days', '20260917'])
        x = d['4_cross_source']
        self.assertTrue(x['unscanned_archive_context'])
        self.assertIn(later, json.dumps(x['per_window']))

    def test_f7_changed_input_after_context_refused(self):
        a, p, m, c = self.context()
        rs = rows()
        tr = next(r for r in rs if r.get('src') == 'PM_TRADE')
        rs.insert(rs.index(tr)+1, copy.deepcopy(tr))
        next(r for r in rs if r.get('ev') == 'window_reap')['trades']['logged'] = 2
        fx.write_gz(a/fx.rec_name(), rs)
        with self.assertRaises(gm.Refused):
            gm.Engine(c).run()

    def test_f8_engine_second_run_refused_without_accumulation(self):
        rs = [fx.session_start(fx.WTS-300)]
        for j in range(5):
            w = fx.WTS + j*900
            rs.extend(fx.window_rows(w, fx.cid_of(j), [fx.trade(w+s, (w+s)*1000, cid=fx.cid_of(j), wts=w)
                                                      for s in (100.25, 110.25)]))
        rs.append(fx.session_stop(w+930))
        a, p, m, c = self.context(sorted(rs, key=lambda r:r['t']))
        e = gm.Engine(c).run()
        before = copy.deepcopy(e.population)
        self.assertEqual(e.store.n, 10)
        with self.assertRaises(gm.Refused):
            e.run()
        self.assertEqual(e.population, before)
        self.assertEqual(e.store.n, 10)
        values = gm.build_tables(e)[('R', 'own')][0]
        cell = [r for r in values if r[1:5] == ('clock', '1', 'BUY', 'UP')
                and r[5] == '[0.40,0.60)' and r[6] == '[480,900]'
                and r[9] == 'window_equal' and r[10] == 'mean']
        # Table rows may be lists or tuples; the check below uses literal keys.
        if not cell:
            cell = [r for r in values if list(r[1:5]) == ['clock','1','BUY','UP']
                    and r[5] == '[0.40,0.60)' and r[6] == '[480,900]'
                    and r[9] == 'window_equal' and r[10] == 'mean']
        self.assertEqual(len(cell), 2)  # one for each fixed era, only one populated
        self.assertEqual(sum(r[-1] == 'counts_only' and r[-2] == '' for r in cell), 1)

    def test_f9_window_csv_preserves_exact_times(self):
        a, p, m, c = self.context()
        out = self.root/'e1'
        gm.run_measurement(fx.argv_for(m,p,out))
        _, csv_rows = fx.read_csv(out/'csv/ledger_windows.csv')
        exact = json.loads((out/'ledger_windows.json').read_text(encoding='utf-8'))[0]
        self.assertEqual(float(csv_rows[0]['end_ts']), exact['end_ts'])
        self.assertEqual(float(csv_rows[0]['end_ts'])-int(csv_rows[0]['wts']), 900)

    def test_f7_change_between_passes_refused(self):
        a, p, m, c = self.context()
        original = gm.eligibility.index_last_rows

        def changed(*args, **kwargs):
            index = original(*args, **kwargs)
            altered = rows()
            next(r for r in altered if r.get('src') == 'PM_BOOK')['bid'] = 0.1
            fx.write_gz(a/fx.rec_name(), altered)
            return index

        with mock.patch.object(gm.eligibility, 'index_last_rows', side_effect=changed):
            with self.assertRaisesRegex(gm.Refused, 'sha256'):
                gm.Engine(c).run()

    def test_f7_output_copies_validated_manifest_bytes(self):
        a, p, m, c = self.context()
        approved_bytes = m.read_bytes()
        original = gm.Engine.run

        def changed(engine):
            m.write_bytes(b'{"changed_after_validation":true}\n')
            return original(engine)

        out = self.root/'e1'
        with mock.patch.object(gm.Engine, 'run', changed):
            gm.run_measurement(fx.argv_for(m, p, out))
        self.assertEqual((out/'input_manifest.json').read_bytes(), approved_bytes)

    def test_retained_window_intervening_buckets_hand_counted(self):
        # Eight UP notifications at .1 increments. At the next integer book:
        # other-notification counts are 7,6,5,4,3,2,1,0 => buckets 1/1/4/2.
        ts = [10 + i/10 for i in range(1, 9)]
        rs = [fx.session_start(fx.WTS-300)] + fx.window_rows(
            fx.WTS, fx.CID,
            [qx.trade(fx.WTS+s, (fx.WTS+s)*1000, tx=qx.tx_hash(i+1)) for i,s in enumerate(ts)]
        ) + [fx.session_stop(fx.WTS+930)]
        d = self.qa(sorted(rs, key=lambda r:r['t']))
        c7 = d['7_contract_eligibility_diagnostics']
        self.assertEqual(c7['population_counts']['windows']['excluded_union'], 0)
        for r in ('R', 'V'):
            counts = c7['3_common_populations']['intervening_notifications'][r]
            self.assertEqual(counts['clock_1'], {'0': 1, '1': 1, '2-5': 4, '>5': 2})
            self.assertEqual(counts['event_1'], {'0': 1, '1': 1, '2-5': 4, '>5': 2})

    def test_four_nonblank_sign_cells_from_literal_midpoints(self):
        # Five windows, four messages per side/leg/window => 20 per cell.
        # Baseline .5; future .75; BUY +.25, SELL -.25 on BOTH legs.
        rs = [fx.session_start(fx.WTS-300)]
        for j in range(5):
            w, cid = fx.WTS+j*900, fx.cid_of(j)
            rs += [fx.feed_start(w-120, cid, w)] + fx.dense_books(w, cid, up=(.375,.625), dn=(.375,.625))
            for side in ('BUY','SELL'):
                for leg in ('UP','DN'):
                    for s in (100,110,120,130):
                        rs.append(fx.trade(w+s+.25,(w+s+.25)*1000,cid=cid,wts=w,side=side,leg=leg))
                        if side == 'BUY':
                            rs.append(fx.book(w+s+1,.6875,.8125,(w+s+1)*1000,cid,w,leg))
            rs.append(fx.reap(w+910,16,cid,w))
        rs.append(fx.session_stop(w+930))
        a,p,m,c = self.context(sorted(rs,key=lambda r:r['t']))
        out = self.root/'e1'
        gm.run_measurement(fx.argv_for(m,p,out))
        for rule in ('R','V'):
            _, table = fx.read_csv(out/f'csv/e1_{rule}_own.csv')
            for side in ('BUY','SELL'):
                for leg in ('UP','DN'):
                    actual = {r['statistic']:r['value'] for r in table if r['side']==side and r['leg']==leg
                              and r['horizon_type']=='clock' and r['horizon']=='1' and r['cell_status']=='ok'
                              and r['weighting']=='window_equal'}
                    v = '0.25' if side=='BUY' else '-0.25'
                    self.assertEqual(actual, {'n_notifications':'20','n_windows':'5','mean':v,'q25':v,
                                             'median':v,'q75':v,'share_positive':'1' if side=='BUY' else '0',
                                             'mean_rev_over_spread':'1' if side=='BUY' else '-1'})


if __name__ == '__main__':
    unittest.main()
