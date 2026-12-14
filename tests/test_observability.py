import json
from pathlib import Path
import tempfile
import unittest
from ai4ai.control import Control


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.control = Control(self.root)

    def record(self, number, method='sft', session='session-b075aa98-6e1c-4532-92a7-e356ee2a4160'):
        run = {'run_id': f'run-{number:012x}', 'status': 'succeeded', 'stage': 'completed',
               'started_at': '2026-11-19T07:30:00Z', 'finished_at': '2026-11-19T07:31:00Z',
               'plan': {'method': method, 'devices': '0'}, 'log_path': f'runs/{number}.log'}
        with self.control.db() as db:
            db.execute('INSERT INTO runs VALUES (?,?,?)', (run['run_id'], f'{session}:call-{number}', json.dumps(run)))
        return run

    def sample(self, at, util, memory, device=0):
        value = {'observed_at': at, 'chips': [{'id': device, 'utilization': util,
                 'hbm_used_mb': memory, 'hbm_total_mb': 65536}]}
        with self.control.db() as db:
            db.execute('INSERT INTO resource_samples(body) VALUES (?)', (json.dumps(value),))

    def test_mean_uses_only_actual_run_lifetime_and_preserves_peak(self):
        run = self.record(1)
        self.sample('2026-11-19T07:29:59Z', 99, 9999)
        self.sample('2026-11-19T07:30:05Z', 20, 1024)
        self.sample('2026-11-19T07:30:10Z', 80, 3072)
        self.sample('2026-11-19T07:31:01Z', 0, 0)
        history, stats = self.control.resource_observations(run)
        self.assertEqual(len(history), 2)
        chip = stats['chips'][0]
        self.assertEqual(chip['utilization'], 50)
        self.assertEqual(chip['hbm_used_mb'], 2048)
        self.assertEqual(chip['hbm_used_mb_peak'], 3072)

    def test_archive_survives_global_eviction_and_restart(self):
        run = self.record(1)
        self.sample('2026-11-19T07:30:05Z', 75, 4096)
        restarted = Control(self.root)
        with restarted.db() as db:
            db.execute('DELETE FROM resource_samples')
        _, stats = Control(self.root).resource_observations(run)
        self.assertTrue(stats['available'])
        self.assertEqual(stats['chips'][0]['utilization'], 75)

    def test_missing_history_does_not_use_current_hardware(self):
        run = self.record(1)
        self.sample('2026-11-19T08:30:05Z', 99, 12345)
        rows, stats = self.control.resource_observations(run)
        self.assertEqual(rows, [])
        self.assertFalse(stats['available'])

    def test_conversation_exact_group_and_separate_metrics(self):
        runs = [self.record(i+1, method) for i, method in enumerate(['sft', 'rl', 'opd', 'merge'])]
        self.record(5, session='session-a075aa98-6e1c-4532-92a7-e356ee2a4160')
        self.record(6, session='session')
        related = self.control.related_runs(runs[-1]['run_id'])
        self.assertEqual([r['method'] for r in related], ['sft', 'rl', 'opd', 'merge'])
        for i, run in enumerate(runs):
            self.control.index_metrics(run['run_id'], f'step: 1 - train/loss: {i+1}')
        self.assertEqual([self.control.curves(run['run_id'])[0]['train/loss'] for run in runs], [1, 2, 3, 4])
        self.assertEqual(self.control.related_runs('run-000000000006'), [])

    def test_device_averages_are_separate(self):
        run = self.record(1)
        self.sample('2026-11-19T07:30:05Z', 90, 10000, 0)
        self.sample('2026-11-19T07:30:10Z', 10, 2000, 3)
        _, stats = self.control.resource_observations(run)
        self.assertEqual([(c['id'], c['utilization']) for c in stats['chips']], [(0, 90), (3, 10)])

    def test_legacy_campaign_summary_without_methods(self):
        run=self.record(1);run['kind']='campaign'
        self.assertEqual(self.control.run_summary(run)['method'],'sft')

    def test_completion_archives_even_if_no_workbench_was_opened(self):
        run=self.record(1)
        run['status']='running'
        with self.control.db() as db:
            db.execute('UPDATE runs SET body=? WHERE id=?',(json.dumps(run),run['run_id']))
        self.sample('2026-11-19T07:30:05Z',45,2048)
        run['status']='succeeded'
        self.control.save(run)
        with self.control.db() as db:db.execute('DELETE FROM resource_samples')
        _,stats=self.control.resource_observations(run)
        self.assertEqual(stats['sample_count'],1)
        self.assertEqual(stats['chips'][0]['utilization'],45)
