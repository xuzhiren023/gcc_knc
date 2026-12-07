"""Host-side Tier-0 cost arithmetic for S16-242."""
import json
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
EXAMPLES = TOOLS / "xcost" / "examples"
MACHINE = ROOT / "docs" / "research" / "knc-machine.yaml"
sys.path.insert(0, str(TOOLS))


def example(name):
    return json.loads((EXAMPLES / (name + ".json")).read_text(encoding="utf-8"))


def region(name, workload, implementation, execution):
    from xcost.bound import evaluate

    report = evaluate(workload, implementation, execution, knc_machine=MACHINE)
    return report["regions"][name]


class TierZero(unittest.TestCase):
    def setUp(self):
        self.work, self.build, self.run_state = map(example, ("workload", "implementation", "execution"))
        self.counts = self.build["regions"]["triad"]["per_iteration"]
        self.rate = dict(kind="document", source="synthetic fixture, p. 1", clock="1.238 GHz",
                         cores=60, threads_per_core=1, per_second=48e9)

    def report(self):
        from xcost.bound import evaluate
        return evaluate(self.work, self.build, self.run_state, knc_machine=MACHINE)

    def test_triad_full_kernel_rate(self):
        body = self.report()["regions"]["triad"]["forecast"]
        self.assertAlmostEqual(body["seconds"], 1_152_000_000 / 163_700_000_000, delta=1e-12)

    def test_achieved_bandwidth_is_scenario_only(self):
        self.run_state["measurement"] = {"seconds": 0.006848}
        report = self.report()
        self.assertFalse(any("below the floor" in s for s in report["unsupported"]))
        triad = report["regions"]["triad"]
        self.assertEqual(triad["terms"]["memory_bytes"]["class"], "scenario estimate")
        self.assertEqual(triad["dominant"], "issue_bundles")
        self.assertAlmostEqual(triad["floor"]["seconds"], 800_000 / 1_238_000_000, delta=1e-12)

    def test_mismatched_operating_state(self):
        self.run_state["state"]["clock"] = "turbo on"
        self.run_state["library_costs"] = {"log": dict(self.rate, seconds_per_call=1e-8)}
        self.run_state["ceilings"] = {"l1_bytes": self.rate}
        self.counts.update({"l1_bytes": 24, "call:log": 1})
        terms = self.report()["regions"]["triad"]["terms"]
        for key in ("memory_bytes", "call:log", "l1_bytes"):
            with self.subTest(key=key):
                self.assertIsNone(terms[key]["seconds"])

    def test_partial_floor_checks_measurement(self):
        self.work["regions"]["unpriced"] = {"iterations": 1, "parallel": False}
        self.run_state["measurement"] = {"seconds": 0.0006}
        report = self.report()
        floor = report["total"]["floor"]
        self.assertEqual(floor["seconds"], report["regions"]["triad"]["floor"]["seconds"])
        self.assertEqual((floor["status"], floor["unpriced_regions"]), ("partial", 1))
        self.assertTrue(any("below the floor" in s for s in report["unsupported"]))

    def test_l1_service_overlaps_issue(self):
        del self.counts["memory_bytes"]
        self.counts["l1_bytes"] = 1
        self.run_state["ceilings"] = {"l1_bytes": self.rate}
        result = self.report()["regions"]["triad"]
        self.assertAlmostEqual(result["forecast"]["seconds"], 48_000_000 / 48e9, delta=1e-12)

    def test_single_vector_recurrence_is_latency_bound(self):
        execution = example("execution")
        execution["state"]["cores"] = 1
        execution["assumptions"] = ["One serial vector-add dependency chain."]
        workload = {"regions": {"chain": {"iterations": 1000, "parallel": False}}}
        implementation = {"regions": {"chain": {"per_iteration": {
            "issue_bundles": 1, "vector_chain_steps": 1}}}}
        result = region("chain", workload, implementation, execution)
        # knc-machine.yaml:134-143 reports four core cycles per dependent add.
        self.assertEqual(result["dominant"], "vector_chain_steps")
        self.assertAlmostEqual(result["floor"]["seconds"], 4000 / 1_238_000_000,
                               delta=1e-15)

    def test_required_l2_transfer_with_unknown_ceiling(self):
        workload = {"regions": {"transfer": {"iterations": 1, "parallel": False}}}
        implementation = {"regions": {"transfer": {"per_iteration": {"l2_bytes": 64}}}}
        execution = example("execution")
        execution["state"]["cores"] = 1
        execution["assumptions"] = ["One cache line crosses the L1-L2 link."]
        result = region("transfer", workload, implementation, execution)
        term = result["terms"]["l2_bytes"]
        self.assertEqual(term["status"], "unknown")
        self.assertIsNone(term["seconds"])
        self.assertIsNone(result["floor"]["seconds"])
        self.assertIsNone(result["forecast"]["seconds"])


if __name__ == "__main__":
    unittest.main()
