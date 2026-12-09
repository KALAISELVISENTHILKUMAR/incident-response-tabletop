import json
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from threading import Thread
import unittest

HERE=Path(__file__).resolve().parent


class LiveQueueTest(unittest.TestCase):
    def launch(self):
        self.proc=subprocess.Popen([sys.executable,str(HERE/"live.py")],text=True,
                                   stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        self.results=Queue()

        def reader():
            for line in self.proc.stdout:
                self.results.put(json.loads(line))

        Thread(target=reader,daemon=True).start()

        def cleanup():
            if self.proc.poll() is None:
                self.proc.terminate()
                self.proc.wait(timeout=5)
            self.proc.stdin.close()
            self.proc.stdout.close()
            self.proc.stderr.close()

        self.addCleanup(cleanup)
        self.assertEqual(self.results.get(timeout=5)["type"],"ready")

    def feed(self, text):
        self.proc.stdin.write(text)
        self.proc.stdin.flush()

    def event(self,seq,role,action,minute,**extra):
        obj={"seq":seq,"id":f"E-{seq}","role":role,"action":action,"minute":minute,**extra}
        self.feed(json.dumps(obj)+"\n")
        return self.results.get(timeout=5)

    def test_actual_arrivals_and_approval_boundary(self):
        self.launch()
        self.assertEqual(self.event(1,"analyst","open",0,case="a",severity="high")["queue"]["a"]["state"],"new")
        self.assertEqual(self.event(2,"observer","tick",31)["queue"]["a"]["sla"],"pending_overdue")
        self.assertEqual(self.event(3,"analyst","triage",32,case="a")["queue"]["a"]["state"],"triaged")
        self.assertEqual(self.event(4,"lead","escalate",33,case="a")["queue"]["a"]["state"],"escalated")
        bad=self.event(5,"lead","approve",34,case="a")
        self.assertEqual((bad["decision"],bad["queue"]["a"]["state"]),("denied","escalated"))
        self.assertEqual(self.event(6,"commander","approve",35,case="a")["queue"]["a"]["state"],"approved")
        self.assertEqual(self.event(7,"lead","contain",36,case="a")["queue"]["a"]["state"],"contained")
        self.proc.stdin.close()
        self.assertEqual(self.results.get(timeout=5)["denied_count"],1)
        self.assertEqual(self.proc.wait(timeout=5),1)

    def test_partial_waits_and_bad_metadata_not_echoed(self):
        self.launch()
        self.feed('{"seq":1,"id":"e-1","role":"observer",')
        with self.assertRaises(Empty):
            self.results.get(timeout=.18)
        self.feed('"action":"tick","minute":1,"raw":"PRIVATE"}\n')
        invalid=self.results.get(timeout=5)
        self.assertEqual(invalid["type"],"invalid")
        self.assertEqual(invalid["expected_seq"],1)
        self.assertNotIn("PRIVATE",json.dumps(invalid))
        self.assertEqual(self.event(1,"observer","tick",2)["decision"],"accepted")
        self.proc.stdin.close()
        self.assertEqual(self.results.get(timeout=5)["accepted_count"],1)
        self.assertEqual(self.proc.wait(timeout=5),2)
