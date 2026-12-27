import unittest

from subway_analytics.track_simulator import Simulation
from subway_analytics.track_simulator.visualizer import (
    TrackSimulatorVisualizer,
    _train_canvas_pose,
    snap_canvas_position,
)


class RouteSimulationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.simulation = Simulation()
        self.simulation.add_station("A", 0.0, 0.0)
        self.simulation.add_station("B", 10.0, 0.0)
        self.simulation.add_station("C", 10.0, 10.0)
        self.simulation.add_track("A", "B")
        self.simulation.add_track("B", "C")
        self.simulation.add_route("R", ("A", "B", "C"))

    def test_train_accelerates_brakes_and_dwells_at_intermediate_station(self) -> None:
        train = self.simulation.dispatch_train(
            "R", speed=10.0, acceleration=1.0, braking=1.0, dwell_time=3.0
        )

        self.simulation.step(5.0)
        self.assertAlmostEqual(train.x, 10.0 - train.current_speed**2 / 2.0)
        self.assertAlmostEqual(train.current_speed, 1.3245553203)

        self.simulation.step(1.5)
        self.assertEqual((train.x, train.y), (10.0, 0.0))
        self.assertAlmostEqual(train.current_speed, 0.0)
        self.assertAlmostEqual(train.dwell_remaining, 2.8245553203, places=6)

        self.simulation.step(2.9)
        self.assertGreater(train.y, 0.0)
        self.assertEqual(train.dwell_remaining, 0.0)
        self.assertGreater(train.current_speed, 0.0)

    def test_train_respects_maximum_speed(self) -> None:
        train = self.simulation.dispatch_train(
            "R", speed=2.0, acceleration=1.0, braking=1.0, dwell_time=0.0
        )

        self.simulation.step(3.0)

        self.assertAlmostEqual(train.current_speed, 2.0)
        self.assertAlmostEqual(train.x, 4.0)

    def test_train_is_removed_after_reaching_final_terminal(self) -> None:
        train = self.simulation.dispatch_train(
            "R", speed=10.0, acceleration=10.0, braking=10.0, dwell_time=2.0
        )

        self.simulation.step(6.0)

        self.assertNotIn(train.name, self.simulation.trains)
        self.assertEqual(self.simulation.completed_trains, 1)

    def test_reverse_train_travels_in_reverse_route_order_and_dwells(self) -> None:
        train = self.simulation.dispatch_train(
            "R", speed=2.0, acceleration=1.0, braking=1.0,
            dwell_time=3.0, direction="reverse"
        )

        self.assertEqual(train.station_index, 2)
        self.assertEqual((train.x, train.y), (10.0, 10.0))
        self.simulation.step(7.0)
        self.assertEqual((train.x, train.y), (10.0, 0.0))
        self.assertEqual(train.station_index, 1)
        self.assertEqual(train.dwell_remaining, 3.0)

        self.simulation.step(4.5)
        self.assertAlmostEqual(train.x, 8.875)
        self.assertEqual(train.y, 0.0)

    def test_reverse_train_is_removed_at_the_first_route_terminal(self) -> None:
        train = self.simulation.dispatch_train(
            "R", speed=10.0, acceleration=10.0, braking=10.0,
            dwell_time=0.0, direction="reverse"
        )

        self.simulation.step(4.0)

        self.assertNotIn(train.name, self.simulation.trains)
        self.assertEqual(self.simulation.completed_trains, 1)

    def test_reset_restores_train_to_selected_terminal(self) -> None:
        train = self.simulation.dispatch_train("R", speed=2.0, direction="reverse")
        self.simulation.step(1.0)

        self.simulation.reset()

        reset_train = self.simulation.trains[train.name]
        self.assertEqual((reset_train.x, reset_train.y), (10.0, 10.0))
        self.assertEqual(reset_train.station_index, 2)
        self.assertEqual(reset_train.direction, "reverse")

    def test_dispatch_rejects_unknown_route_direction(self) -> None:
        with self.assertRaisesRegex(ValueError, "direction"):
            self.simulation.dispatch_train("R", speed=2.0, direction="north")

    def test_frequency_queue_dispatches_at_interval_from_selected_terminal(self) -> None:
        queue = self.simulation.start_dispatch_queue(
            "R",
            interval=5.0,
            speed=2.0,
            acceleration=1.0,
            braking=1.0,
            dwell_time=0.0,
            direction="reverse",
        )

        self.assertEqual(len(self.simulation.trains), 1)
        first = next(iter(self.simulation.trains.values()))
        self.assertEqual((first.x, first.y), (10.0, 10.0))
        self.assertEqual(queue.direction, "reverse")

        self.simulation.step(5.0)

        self.assertEqual(len(self.simulation.trains), 2)
        self.assertEqual(self.simulation.time, 5.0)
        self.assertEqual(queue.next_departure_time, 10.0)

    def test_stopping_frequency_queue_prevents_future_dispatches(self) -> None:
        queue = self.simulation.start_dispatch_queue(
            "R", interval=5.0, speed=2.0, acceleration=1.0, braking=1.0,
            dwell_time=0.0,
        )
        self.simulation.step(5.0)
        train_names = set(self.simulation.trains)

        self.simulation.stop_dispatch_queue(queue.name)
        self.simulation.step(2.0)

        self.assertEqual(set(self.simulation.trains), train_names)
        self.assertEqual(self.simulation.dispatch_queues, {})

    def test_reset_restarts_frequency_queue_at_its_initial_departure(self) -> None:
        queue = self.simulation.start_dispatch_queue(
            "R", interval=5.0, speed=2.0, acceleration=1.0, braking=1.0,
            dwell_time=0.0,
        )
        self.simulation.step(10.0)
        self.assertEqual(len(self.simulation.trains), 3)

        self.simulation.reset()

        self.assertEqual(self.simulation.time, 0.0)
        self.assertEqual(len(self.simulation.trains), 1)
        self.assertEqual(queue.next_departure_time, 5.0)
        self.simulation.step(5.0)
        self.assertEqual(len(self.simulation.trains), 2)

    def test_dispatch_queue_rejects_nonpositive_interval(self) -> None:
        with self.assertRaisesRegex(ValueError, "interval"):
            self.simulation.start_dispatch_queue("R", interval=0.0, speed=2.0)

    def test_train_canvas_pose_follows_segment_and_directional_track_lane(self) -> None:
        forward = self.simulation.dispatch_train(
            "R", speed=2.0, acceleration=10.0, braking=10.0, dwell_time=0.0
        )
        self.simulation.step(0.5)
        x, y, heading_x, heading_y = _train_canvas_pose(
            self.simulation, forward, pixels_per_metre=10.0
        )

        self.assertEqual((x, y), (8.0, 3.5))
        self.assertEqual((heading_x, heading_y), (1.0, 0.0))

        self.simulation.step(4.7)
        x, y, heading_x, heading_y = _train_canvas_pose(
            self.simulation, forward, pixels_per_metre=10.0
        )
        self.assertAlmostEqual(x, 96.5)
        self.assertAlmostEqual(y, 0.0)
        self.assertEqual((heading_x, heading_y), (0.0, 1.0))

        reverse = self.simulation.dispatch_train("R", speed=2.0, direction="reverse")
        x, y, heading_x, heading_y = _train_canvas_pose(
            self.simulation, reverse, pixels_per_metre=10.0
        )

        self.assertEqual((x, y), (103.5, 100.0))
        self.assertEqual((heading_x, heading_y), (0.0, -1.0))

    def test_reset_restores_dispatched_trains_to_the_origin(self) -> None:
        train = self.simulation.dispatch_train("R", speed=2.0, dwell_time=1.0)
        self.simulation.step(2.0)

        self.simulation.reset()

        reset_train = self.simulation.trains[train.name]
        self.assertEqual((reset_train.x, reset_train.y), (0.0, 0.0))
        self.assertEqual(reset_train.station_index, 0)
        self.assertEqual(self.simulation.time, 0.0)
        self.assertEqual(self.simulation.completed_trains, 0)

    def test_rejects_invalid_route_and_service_parameters(self) -> None:
        with self.assertRaises(ValueError):
            self.simulation.add_route("Short", ("A",))

        with self.assertRaises(ValueError):
            self.simulation.add_route("Unknown", ("A", "missing"))

        with self.assertRaises(ValueError):
            self.simulation.dispatch_train("R", speed=0.0, dwell_time=1.0)

        with self.assertRaisesRegex(ValueError, "acceleration"):
            self.simulation.dispatch_train("R", speed=2.0, acceleration=0.0)

        with self.assertRaisesRegex(ValueError, "braking"):
            self.simulation.dispatch_train("R", speed=2.0, braking=0.0)

        with self.assertRaises(ValueError):
            self.simulation.step(0.0)

    def test_routes_require_connected_station_pairs(self) -> None:
        self.simulation.add_station("D", 20.0, 10.0)

        with self.assertRaisesRegex(ValueError, "track"):
            self.simulation.add_route("Disconnected", ("A", "D"))

    def test_track_pair_exposes_two_opposite_directions(self) -> None:
        track = self.simulation.tracks[("A", "B")]

        self.assertEqual(track.directions, (("A", "B"), ("B", "A")))

    def test_removing_track_removes_routes_and_train_services_that_use_it(self) -> None:
        train = self.simulation.dispatch_train("R", speed=2.0)

        self.simulation.remove_track("A", "B")
        self.simulation.reset()

        self.assertNotIn(("A", "B"), self.simulation.tracks)
        self.assertNotIn("R", self.simulation.routes)
        self.assertNotIn(train.name, self.simulation.trains)
        self.assertEqual(self.simulation.trains, {})

    def test_removing_station_cascades_tracks_routes_and_train_services(self) -> None:
        train = self.simulation.dispatch_train("R", speed=2.0)

        self.simulation.remove_station("B")
        self.simulation.reset()

        self.assertNotIn("B", self.simulation.stations)
        self.assertNotIn(("A", "B"), self.simulation.tracks)
        self.assertNotIn(("B", "C"), self.simulation.tracks)
        self.assertNotIn("R", self.simulation.routes)
        self.assertNotIn(train.name, self.simulation.trains)
        self.assertEqual(self.simulation.trains, {})

    def test_clearing_route_preserves_network_but_forgets_its_trains(self) -> None:
        train = self.simulation.dispatch_train("R", speed=2.0)
        queue = self.simulation.start_dispatch_queue("R", interval=5.0, speed=2.0)

        self.simulation.remove_route("R")
        self.simulation.reset()

        self.assertNotIn("R", self.simulation.routes)
        self.assertIn(("A", "B"), self.simulation.tracks)
        self.assertIn("A", self.simulation.stations)
        self.assertNotIn(train.name, self.simulation.trains)
        self.assertNotIn(queue.name, self.simulation.dispatch_queues)
        self.assertEqual(self.simulation.trains, {})

    def test_station_and_track_validation(self) -> None:
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.simulation.add_track("B", "A")

        with self.assertRaisesRegex(ValueError, "different"):
            self.simulation.add_track("A", "A")

        with self.assertRaisesRegex(ValueError, "unknown"):
            self.simulation.add_track("A", "missing")


class EditorStateTests(unittest.TestCase):
    class _Variable:
        def __init__(self, value="") -> None:
            self.value = value

        def get(self):
            return self.value

        def set(self, value) -> None:
            self.value = value

    class _Button:
        def configure(self, **_kwargs) -> None:
            pass

    def test_station_coordinates_snap_to_grid(self) -> None:
        self.assertEqual(snap_canvas_position(21, 59), (400.0, 400.0))

    def test_switching_edit_mode_discards_unfinished_selections(self) -> None:
        visualizer = TrackSimulatorVisualizer.__new__(TrackSimulatorVisualizer)
        visualizer.active_edit_mode = "tracks"
        visualizer.edit_mode_var = self._Variable("tracks")
        visualizer.current_mode_var = self._Variable()
        visualizer.pending_track_station = "A"
        visualizer.pending_route_stations = ["A", "B"]
        visualizer.building_route_name = "Route 2"
        visualizer.running = True
        visualizer.run_button = self._Button()
        visualizer.status_messages = []
        visualizer._set_status = visualizer.status_messages.append
        visualizer._render = lambda: None

        visualizer._set_edit_mode("routes")

        self.assertEqual(visualizer.edit_mode_var.get(), "routes")
        self.assertEqual(visualizer.current_mode_var.get(), "Current step: Build route order")
        self.assertIsNone(visualizer.pending_track_station)
        self.assertEqual(visualizer.pending_route_stations, [])
        self.assertIsNone(visualizer.building_route_name)
        self.assertFalse(visualizer.running)


if __name__ == "__main__":
    unittest.main()