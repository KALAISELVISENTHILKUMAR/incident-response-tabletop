import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve().parent


def run(*args):
    return subprocess.run([sys.executable,"tabletop.py",*map(str,args)],cwd=HERE,capture_output=True,text=True)


class TabletopTests(unittest.TestCase):
    def test_healthy_replay_is_deterministic(self):
        before=(HERE/"healthy.jsonl").read_bytes()
        early=run("healthy.jsonl","--at",7)
        self.assertEqual(json.loads(early.stdout)["queue"][0]["state"],"escalated")
        args=("healthy.jsonl","--at",25,"--gate")
        final=run(*args)
        self.assertEqual(final.returncode,0,final.stderr)
        self.assertEqual(json.loads(final.stdout)["queue"][0]["state"],"closed")
        self.assertEqual(final.stdout,run(*args).stdout)
        self.assertEqual(before,(HERE/"healthy.jsonl").read_bytes())

    def test_denial_leaves_state_and_catches_pending_sla(self):
        r=run("blocked.jsonl","--at",40,"--gate")
        self.assertEqual(r.returncode,1,r.stderr)
        o=json.loads(r.stdout)
        self.assertEqual(o["rejected"][0]["event"],"e3")
        self.assertEqual(o["queue"][0]["state"],"triaged")
        self.assertEqual(o["queue"][1]["sla"],"breached_pending")

    def test_future_and_invalid_events(self):
        r=run("blocked.jsonl","--at",11)
        self.assertEqual(json.loads(r.stdout)["rejected"],[])
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/"bad.jsonl"
            f.write_text((HERE/"healthy.jsonl").read_text().replace('"seq":2','"seq":4'))
            r=run(f,"--at",40)
            self.assertEqual(r.returncode,2)
            self.assertIn("line 2",r.stderr)
