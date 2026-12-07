"""Host acceptance examples for the S16-246 regional cost model."""
import json
import unittest

from test_xcost import MACHINE, TOOLS, example

from xcost.bound import evaluate


RUNTIME = TOOLS / "xcost" / "machines" / "knc-7120-runtime.json"


class RegionalCosts(unittest.TestCase):
    def setUp(self):
        self.work = {"regions": {}}
        self.build = {"regions": {}}
        self.execution = example("execution")
        self.state = self.execution["state"]

    def region(self, name, counts, *, iterations=1, parallel=True, pattern=None, **work):
        self.work["regions"][name] = dict(iterations=iterations, parallel=parallel, **work)
        self.build["regions"][name] = dict(per_iteration=counts, memory_pattern=pattern)

    def report(self):
        return evaluate(self.work, self.build, self.execution, knc_machine=MACHINE)

    def runtime(self):
        self.execution["runtime_table"] = str(RUNTIME)
        self.state.update(clock="turbo on", clock_khz=1333332)

    def parameter(self, **values):
        return dict(kind="microbenchmark", source="synthetic host fixture, row 1",
                    **self.state, **values)

    def test_region_team_and_charges_per_visit(self):
        self.runtime()
        self.state["core_clock"] = self.parameter(ghz=1.333332)
        self.execution["regions"] = {}
        for name, cores, density, visits in (("spmv", 15, 1, 3), ("waxpby", 60, 2, 5)):
            self.region(name, {"issue_bundles": 1}, iterations=1200, visits=visits)
            team_state = {"cores": cores, "threads_per_core": density, "placement": "spread"}
            self.execution["regions"][name] = {
                "state": team_state,
                "team": {"fork_join_seconds": {"runtime": "omp.fork_join"},
                         "imbalance_seconds": {**self.parameter(seconds=2e-6), **team_state}}}
        regions = self.report()["regions"]
        for name, visits, ns, cycles in (("spmv", 3, 9720.875, 160), ("waxpby", 5, 61959.25, 20)):
            result = regions[name]
            self.assertAlmostEqual(result["team"]["fork_join_seconds"]["seconds"], visits * ns * 1e-9, delta=1e-14)
            self.assertAlmostEqual(result["team"]["imbalance_seconds"]["seconds"], visits * 2e-6, delta=1e-14)
            self.assertAlmostEqual(result["forecast"]["seconds"],
                                   cycles / 1.333332e9 + visits * (ns * 1e-9 + 2e-6), delta=1e-14)

    def test_pattern_selects_ceiling_within_one_program(self):
        rates = {"triad_useful_ngo": 80, "indirect_rows": 20, "gather_one_line": 16,
                 "gather_sixteen_lines": 4}
        self.execution["pattern_ceilings"] = {
            pattern: {"memory_bytes": self.parameter(per_second=rate)} for pattern, rate in rates.items()}
        for pattern in (*rates, "strided"):
            self.region(pattern, {"memory_bytes": 160}, pattern=pattern)
        regions = self.report()["regions"]
        self.assertEqual({key: region["forecast"]["seconds"] for key, region in regions.items()},
                         {**{key: 160 / rate for key, rate in rates.items()}, "strided": None})

    def test_declared_machine_terms_enter_body_and_unmapped_work_is_unknown(self):
        # The tick-valued rows use characterization_tsc_clock, distinct from core GHz.
        cases = [("rng_dependency", "x87_dependency", "divide", 1, "chain", 39.25),
                 ("rng_throughput", "x87_core_reciprocal_throughput", "multiply", 4, "core", 2.0),
                 ("scalar_step", "scalar_add_dependency", "threads_1", 1, "chain", 2.08),
                 ("pointer_chase", "l2_load_latency_idle", "threads_1", 1, "chain", 24.42)]
        self.execution.update(term_costs={}, regions={})
        for name, row, key, density, scale, ticks in cases:
            self.execution["term_costs"][name] = {"row": row, "key": key, "scale": scale,
                                                  "threads_per_core": density}
            self.execution["regions"][name] = {"state": {"cores": 1, "threads_per_core": density}}
            self.region(name, {name: 3})
        self.region("unmapped", {"missing_cost": 1})
        regions = self.report()["regions"]
        for name, _, _, _, _, ticks in cases:
            self.assertAlmostEqual(regions[name]["forecast"]["seconds"], 3 * ticks / 1.232e9, delta=1e-16)
        self.assertIsNone(regions["unmapped"]["terms"]["missing_cost"]["seconds"])
        self.assertIsNone(regions["unmapped"]["forecast"]["seconds"])

    def test_symgs_span_per_level_and_per_iteration(self):
        self.region("symgs", {"issue_bundles": 1}, iterations=600, levels=7)
        self.build["regions"]["symgs"]["per_level"] = {"vector_chain_steps": 10}
        self.region("single_row", {"vector_chain_steps": 10})
        regions = self.report()["regions"]
        for name, steps in (("symgs", 70), ("single_row", 10)):
            self.assertAlmostEqual(regions[name]["forecast"]["seconds"], steps * 4 / 1.238e9, delta=1e-16)

    def test_ep_libm_only_at_measured_density_placement_and_clock(self):
        self.region("ep", {"call:log": 1}, iterations=600)
        self.execution["library_costs"] = {"log": self.parameter(seconds_per_call=20e-9)}
        for change, expected in (({}, 200e-9), ({"threads_per_core": 4}, None),
                                 ({"placement": "compact"}, None), ({"clock": "turbo on"}, None)):
            with self.subTest(change=change):
                self.execution["state"] = {**self.state, **change}
                value = self.report()["regions"]["ep"]["forecast"]["seconds"]
                if expected is None:
                    self.assertIsNone(value)
                else:
                    self.assertAlmostEqual(value, expected, delta=1e-16)

    def test_forecast_reports_central_80_percent_interval(self):
        self.region("ep", {"call:log": 1}, parallel=False)
        self.state.update(cores=1)
        self.execution["library_costs"] = {"log": self.parameter(seconds_per_call={"min": 1, "median": 2, "max": 5})}
        self.execution["startup_seconds"] = self.parameter(seconds=3)
        report = self.report()
        body, total = report["regions"]["ep"]["forecast"], report["total"]["forecast"]
        self.assertEqual((body["seconds"], total["seconds"]), (2, 5))
        lo, hi = body["interval_80"]
        self.assertTrue(1 < lo < 2 < hi < 5)
        for actual, expected in zip(total["interval_80"], (lo + 3, hi + 3), strict=True):
            self.assertAlmostEqual(actual, expected)

    def test_runtime_loader_prices_named_call_and_preserves_source(self):
        self.runtime()
        self.region("ep", {"call:log": 1}, iterations=600)
        self.execution["library_costs"] = {"log": {"runtime": "libm.x87.log"}}
        row = json.loads(RUNTIME.read_text(encoding="utf-8"))
        term = self.report()["regions"]["ep"]["terms"]["call:log"]
        self.assertAlmostEqual(term["seconds"], 10 * row["costs"]["libm.x87.log"]["median"] * 1e-9, delta=1e-16)
        self.assertEqual(term["class"], "scenario estimate")
        self.assertIn(row["provenance"]["math"]["run"], " ".join(term["provenance"]))

    def test_rule_four_refuses_program_time_as_parameter(self):
        self.region("triad", {"issue_bundles": 1})
        self.execution["measurement"] = {"source": "triad-capture.out", "seconds": 1}
        for kind, source in (("program_time", "another-capture.out"), ("microbenchmark", "triad-capture.out"),
                             ("microbenchmark", "triad-capture.out, line 9")):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.execution["io_seconds"] = {"kind": kind, "source": source, "seconds": 0.9}
                self.report()

    def test_turbo_combines_cycle_and_runtime_rows(self):
        self.runtime()
        self.state["core_clock"] = self.parameter(ghz=1.333332)
        self.execution["term_costs"] = {"rng": {"row": "x87_dependency", "key": "multiply"}}
        self.execution["library_costs"] = {"log": {"runtime": "libm.x87.log"}}
        self.region("ep", {"rng": 20, "vector_chain_steps": 1, "call:log": 1})
        ep = self.report()["regions"]["ep"]
        cycles = 20 * 3.02 * 1.238 / 1.232 + 4
        self.assertAlmostEqual(ep["forecast"]["seconds"], cycles / 1.333332e9 + 168.445e-9, delta=1e-16)

    def test_parallel_process_boundary(self):
        self.runtime()
        self.region("body", {"issue_bundles": 0})
        self.execution.update(startup_seconds={"runtime": "process.start_exit"},
                              io_seconds={"runtime": "process.output", "count": 2})
        self.assertAlmostEqual(self.report()["total"]["forecast"]["seconds"],
                               (2267234.938 + 2 * 1609193.5) * 1e-9)

    def test_visit_charge_excludes_the_probe_body(self):
        self.runtime()
        self.region("decline", {"issue_bundles": 0}, visits=2)
        self.execution["team"]["fork_join_seconds"] = {"runtime": "autopar.adaptive.chooser_decline"}
        self.assertAlmostEqual(self.report()["total"]["forecast"]["seconds"], 2 * (6591.701 - 3858.572) * 1e-9)

    def test_runtime_libm_uses_density_and_busiest_worker(self):
        self.runtime()
        self.execution["library_costs"] = {"log": {"runtime": "libm.x87.log"}}
        self.region("serial", {"call:log": 1}, parallel=False)
        self.region("spread", {"call:log": 1}, iterations=61)
        self.region("dense", {"call:log": 1})
        self.execution["regions"] = {"dense": {"state": {"threads_per_core": 4}}}
        regions = self.report()["regions"]
        for name, expected in (("serial", 168.445e-9), ("spread", 2 * 168.445e-9)):
            self.assertAlmostEqual(regions[name]["forecast"]["seconds"], expected, delta=1e-16)
        self.assertIsNone(regions["dense"]["forecast"]["seconds"])

    def test_independent_chains_only_constrain_scenario(self):
        for name, dependent in (("independent", False), ("recurrence", True)):
            self.region(name, {"vector_chain_steps": 10}, iterations=6000, dependent_iterations=dependent)
        regions = self.report()["regions"]
        self.assertEqual(regions["independent"]["terms"]["vector_chain_steps"]["class"], "scenario estimate")
        self.assertIsNone(regions["independent"]["floor"]["seconds"])
        self.assertAlmostEqual(regions["recurrence"]["floor"]["seconds"], 240000 / 1.238e9, delta=1e-16)

    def test_level_resources_overlap_on_one_worker(self):
        self.region("wave", {}, levels=7)
        self.build["regions"]["wave"]["per_level"] = {"issue_bundles": 100, "fp_vector_ops": 100, "vector_chain_steps": 10}
        wave = self.report()["regions"]["wave"]
        self.assertAlmostEqual(wave["terms"]["fp_vector_ops"]["seconds"], 700 / 1.238e9, delta=1e-16)
        self.assertAlmostEqual(wave["forecast"]["seconds"], 1400 / 1.238e9, delta=1e-16)


if __name__ == "__main__":
    unittest.main()
