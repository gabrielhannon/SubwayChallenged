import unittest

from subway_analytics.timetable_harmonics import Simulation
from subway_analytics.timetable_harmonics.visualizer import create_demo_simulation


class SimulationTests(unittest.TestCase):
    def test_visualizer_example_has_three_trains_and_two_springs(self) -> None:
        simulation = create_demo_simulation(time_step=0.02)

        self.assertEqual(simulation.time_step, 0.02)
        self.assertEqual(tuple(simulation.trains), ("T1", "T2", "T3"))
        self.assertEqual(len(simulation.springs), 2)
        self.assertTrue(all(spring.damping > 0 for spring in simulation.springs))

    def test_spring_force_is_equal_and_opposite(self) -> None:
        simulation = Simulation()
        simulation.add_train("A", position=0.0)
        simulation.add_train("B", position=12.0, velocity=1.0)
        simulation.add_spring(
            "A", "B", stiffness=3.0, rest_length=10.0, damping=2.0
        )

        self.assertEqual(simulation.calculate_forces(), {"A": 8.0, "B": -8.0})

    def test_damped_pair_settles_at_rest_spacing(self) -> None:
        simulation = Simulation(time_step=0.01)
        simulation.add_train("A", position=0.0)
        simulation.add_train("B", position=20.0)
        simulation.add_spring(
            "A", "B", stiffness=1.0, rest_length=10.0, damping=2.0
        )

        steps_used = simulation.run_until_settled(
            max_steps=20_000, tolerance=1e-3
        )

        self.assertIsNotNone(steps_used)
        self.assertAlmostEqual(
            simulation.trains["B"].position - simulation.trains["A"].position,
            10.0,
            delta=0.01,
        )
        self.assertTrue(simulation.is_settled())

    def test_rejects_missing_spring_endpoint(self) -> None:
        simulation = Simulation()
        simulation.add_train("A", position=0.0)

        with self.assertRaises(ValueError):
            simulation.add_spring("A", "missing", stiffness=1.0, rest_length=1.0)

    def test_rejects_invalid_time_step(self) -> None:
        with self.assertRaises(ValueError):
            Simulation(time_step=0.0)


if __name__ == "__main__":
    unittest.main()