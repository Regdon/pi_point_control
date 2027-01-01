"""Checks that the controls move the right physical points.

A fake I2C bus records every byte that would be sent to the Arduinos, so these
tests need no hardware.
"""

import contextlib
import io
import json
import re
import unittest
from unittest.mock import Mock, patch

from Point_Engine import Point_Engine
from data.Node_Point import Node_Point
from data.Node_Point_Converge import Node_Point_Converge
from data.Node_Point_Diverge import Node_Point_Diverge
from data.Node_Source import Node_Source
from i2c import i2c_control
from server import create_app
import static

STRAIGHT = static.POINT_STATE_STRAIGHT
TURNOUT = static.POINT_STATE_TURNOUT

# Route id -> (far end of the route, where the train should come from).
ROUTE_ENDS = {
    "York A to York Platform": ("york_siding_a_end", "source_york_platform"),
    "York A to Leeds Platform": ("york_siding_a_end", "source_leeds_platform"),
    "York B to York Platform": ("york_siding_b_end", "source_york_platform"),
    "York B to Leeds Platform": ("york_siding_b_end", "source_leeds_platform"),
    "York C to York Platform": ("york_siding_c_end", "source_york_platform"),
    "York C to Leeds Platform": ("york_siding_c_end", "source_leeds_platform"),
    "York Outer Loop to York Platform": ("york_outer_loop_turnout_end", "source_york_platform"),
    "York Outer Loop to Leeds Platform": ("york_outer_loop_turnout_end", "source_leeds_platform"),
    "York Inner Loop to Leeds Platform": ("york_inner_loop_turnout_end", "source_leeds_platform"),
    "Viaduct Crossover": ("viaduct_inner_end", "source_york_platform"),
    "Leeds Viaduct to Leeds A": ("leeds_siding_a_end", "viaduct_inner_end"),
    "York Viaduct to Leeds A": ("leeds_siding_a_end", "viaduct_outer_end"),
    "Leeds Viaduct to Leeds B": ("leeds_siding_b_end", "viaduct_inner_end"),
    "York Viaduct to Leeds B": ("leeds_siding_b_end", "viaduct_outer_end"),
    "Leeds Viaduct to Leeds C": ("leeds_siding_c_end", "viaduct_inner_end"),
    "York Viaduct to Leeds C": ("leeds_siding_c_end", "viaduct_outer_end"),
    "Leeds Viaduct to Leeds D": ("leeds_siding_d_end", "viaduct_inner_end"),
    "York Viaduct to Leeds D": ("leeds_siding_d_end", "viaduct_outer_end"),
    "Leeds Viaduct to Leeds Inner": ("leeds_inner_loop_end", "viaduct_inner_end"),
    "York Viaduct to Leeds Inner": ("leeds_inner_loop_end", "viaduct_outer_end"),
    "York Viaduct to Leeds Outer": ("leeds_outer_loop_end", "viaduct_outer_end"),
}


def opposite(state):
    return TURNOUT if state == STRAIGHT else STRAIGHT


def expected_write(point, state):
    """The I2C address and byte for a point: [state][node][point]."""
    address = point.node << 4
    return address, 0, [((state - STRAIGHT) << 6) | address | point.point]


def trace(node):
    """Follow the track back from node; return the ids a train passes over.

    Stops early if a point is set against the train.
    """
    passed = [node.id]
    while not isinstance(node, Node_Source):
        if isinstance(node, Node_Point_Converge):
            previous = (
                node.parent_straight_id if node.point_state == STRAIGHT
                else node.parent_turnout_id
            )
        else:
            previous = node.parent
        if isinstance(previous, Node_Point_Diverge):
            open_to = (
                previous.child_straight_id if previous.point_state == STRAIGHT
                else previous.child_turnout_id
            )
            if open_to != node.id:
                break
        node = previous
        passed.append(node.id)
    return passed


class PointTestCase(unittest.TestCase):
    def setUp(self):
        output = contextlib.redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

        self.bus = Mock()
        self.engine = self.make_engine(toggles=True)

    def make_engine(self, toggles):
        engine = Point_Engine(i2c=i2c_control(bus=self.bus))
        engine.LoadData()
        engine.SetupAllNodeParents()
        engine.LoadRoutes()
        engine.SetupRoutes()
        if toggles:
            engine.LoadToggles()
        self.bus.reset_mock()
        return engine

    def points(self, engine=None):
        return [
            node for node in (engine or self.engine).node_list
            if isinstance(node, Node_Point)
        ]

    def find(self, item_id, engine=None):
        engine = engine or self.engine
        return next(n for n in engine.node_list if n.id == item_id)

    def route(self, route_id, engine=None):
        engine = engine or self.engine
        return next(r for r in engine.route_list if r.id == route_id)

    def writes(self):
        return [
            call.args for call in self.bus.write_i2c_block_data.call_args_list
        ]

    def click(self, item, engine=None):
        engine = engine or self.engine
        if isinstance(item, Node_Point):
            return engine.HandleClick(item.x, item.y)
        return engine.HandleClick(item.button_centre_x, item.button_centre_y)


class SinglePointTests(PointTestCase):
    def test_i2c_byte_is_unique_for_every_address_and_state(self):
        control = i2c_control(bus=self.bus)
        for node in range(4):
            for point in range(8):
                for state in range(2):
                    control.SendState(node, point, state)

        writes = self.writes()
        self.assertEqual(len({(w[0], w[2][0]) for w in writes}), 64)
        for address, _, (value,) in writes:
            self.assertEqual(address, value & 0b110000)

    def test_clicking_each_unlocked_point_moves_only_that_point(self):
        for point in self.points():
            if point.locked:
                continue
            with self.subTest(point=point.id):
                others = {
                    p.id: p.point_state for p in self.points() if p is not point
                }
                start = point.point_state
                self.bus.reset_mock()

                self.assertEqual(self.click(point), 1)
                self.assertEqual(point.point_state, opposite(start))
                self.assertEqual(self.click(point), 1)
                self.assertEqual(point.point_state, start)

                self.assertEqual(self.writes(), [
                    expected_write(point, opposite(start)),
                    expected_write(point, start),
                ])
                self.assertEqual(others, {
                    p.id: p.point_state for p in self.points() if p is not point
                })

    def test_locked_points_ignore_clicks(self):
        for point in self.points():
            with self.subTest(point=point.id):
                point.LockToState(point.point_state)
                start = point.point_state
                self.bus.reset_mock()

                self.assertEqual(self.click(point), 0)
                self.assertEqual(point.point_state, start)
                self.assertEqual(self.writes(), [])

    def test_clicking_empty_space_does_nothing(self):
        self.assertEqual(self.engine.HandleClick(0, 0), 0)
        self.assertEqual(self.writes(), [])


class RouteTests(PointTestCase):
    def test_every_route_has_an_expected_destination(self):
        self.assertEqual(
            {route.id for route in self.engine.route_list}, set(ROUTE_ENDS)
        )

    def test_every_route_gives_a_complete_path(self):
        # Start with every point the wrong way round, so a route only passes if
        # it sets every point it depends on. Viaduct points belong to a switch,
        # so paths are only followed as far as the viaduct.
        for route_id, (far_end, origin) in ROUTE_ENDS.items():
            with self.subTest(route=route_id):
                engine = self.make_engine(toggles=False)
                route = self.route(route_id, engine)
                needed = {
                    p["node"].id: p["state"] for p in route.route.values()
                }
                for start in (STRAIGHT, TURNOUT):
                    for point in self.points(engine):
                        point.SetPointState(
                            opposite(needed[point.id])
                            if point.id in needed else start
                        )
                    self.click(route, engine)
                    self.assertIn(origin, trace(self.find(far_end, engine)))
                    self.click(route, engine)

    def test_setting_a_route_locks_its_points_and_releasing_unlocks_them(self):
        for route in self.engine.route_list:
            if route.id == "Viaduct Crossover":
                continue  # covered by the switch at the same position
            with self.subTest(route=route.id):
                points = [p["node"] for p in route.route.values()]
                self.click(route)
                self.assertTrue(all(p.locked for p in points))
                self.assertEqual(
                    [p.point_state for p in points],
                    [p["state"] for p in route.route.values()],
                )

                self.bus.reset_mock()
                self.click(route)
                self.assertFalse(any(p.locked for p in points))
                self.assertEqual(self.writes(), [], "releasing moved a point")

    def test_conflicting_route_cannot_steal_points(self):
        first = self.route("York A to York Platform")
        second = self.route("York B to York Platform")
        self.click(first)
        before = {p.id: p.point_state for p in self.points()}
        self.bus.reset_mock()

        self.click(second)

        self.assertEqual(second.route_set, 0)
        self.assertEqual(second.GetDrawScript()["status"], "blocked")
        self.assertEqual(before, {p.id: p.point_state for p in self.points()})
        self.assertEqual(self.writes(), [])

    def test_release_all_unlocks_routes_without_moving_points(self):
        self.click(self.route("York A to York Platform"))
        self.click(self.route("York Viaduct to Leeds A"))
        self.bus.reset_mock()

        self.assertEqual(self.engine.ReleaseAllRoutes(), 2)

        self.assertEqual(self.writes(), [])
        self.assertEqual(
            {p.id for p in self.points() if p.locked},
            {"viaduct_crossover_outer", "viaduct_crossover_inner"},
        )
        self.assertEqual(self.engine.ReleaseAllRoutes(), 0)


class ResetAndSwitchTests(PointTestCase):
    def test_viaduct_switch_moves_both_points_together(self):
        switch = self.engine.toggle_list[0]
        self.click(switch)
        self.assertCountEqual(
            self.writes(),
            [expected_write(p, TURNOUT) for p in switch.points],
        )
        self.assertTrue(all(p.locked for p in switch.points))

    def test_reset_works_with_switch_on_and_restores_everything(self):
        switch = self.engine.toggle_list[0]
        self.click(switch)
        self.click(self.find("york_siding_a_b"))

        self.assertEqual(self.engine.ResetPointsToDefault(), (True, []))

        self.assertFalse(switch.is_on)
        self.assertTrue(all(p.locked for p in switch.points))
        for point in self.points():
            self.assertEqual(point.point_state, point.point_default_state)

    def test_reset_is_refused_while_a_route_is_set(self):
        self.click(self.engine.toggle_list[0])
        self.click(self.route("York A to York Platform"))
        self.bus.reset_mock()

        success, locked = self.engine.ResetPointsToDefault()

        self.assertFalse(success)
        self.assertIn("york_siding_a_b", locked)
        self.assertEqual(self.writes(), [])


class PageDataTests(PointTestCase):
    def scripts(self, kind):
        return {
            s.get("id"): s for s in json.loads(self.engine.GetAllDrawScripts())
            if s.get("type") == kind
        }

    def test_page_is_told_point_state_and_who_locked_it(self):
        self.click(self.route("York A to York Platform"))
        points = self.scripts("point")

        self.assertEqual(len(points), len(self.points()))
        siding = points["york_siding_a_b"]
        self.assertTrue(siding["turnout"])
        self.assertTrue(siding["locked"])
        self.assertEqual(siding["locked_by"], "York A to York Platform")
        self.assertIsNone(points["leeds_siding_c_b_point"]["locked_by"])

    def test_page_is_told_when_hardware_stops_responding(self):
        self.assertTrue(self.scripts("hardware")[None]["connected"])

        self.bus.write_i2c_block_data.side_effect = OSError(5, "I/O error")
        with self.assertLogs("i2c", level="WARNING"):
            self.click(self.find("york_siding_a_b"))

        self.assertFalse(self.scripts("hardware")[None]["connected"])


class ServerTests(PointTestCase):
    def setUp(self):
        super().setUp()
        control = i2c_control(bus=self.bus)
        with patch("i2c.i2c_control", return_value=control):
            self.app = create_app()
        self.socketio = self.app.extensions["socketio"]
        self.first = self.socketio.test_client(self.app)
        self.second = self.socketio.test_client(self.app)
        self.first.get_received()
        self.second.get_received()

    def test_page_loads_everything_from_this_server(self):
        browser = self.app.test_client()
        page = browser.get("/").get_data(as_text=True)
        files = re.findall(r'<(?:script|link|img)[^>]*(?:src|href)="([^"]+)"', page)

        self.assertIn("/static/socket.io.min.js", files)
        for file in files:
            with self.subTest(file=file):
                self.assertTrue(file.startswith("/static/"), "needs internet")
                with browser.get(file) as response:
                    self.assertEqual(response.status_code, 200)

    def test_all_open_pages_see_a_change(self):
        point = self.find("york_siding_a_b")
        self.first.emit("click", {"x": point.GetGridX(), "y": point.GetGridY()})

        for client in (self.first, self.second):
            (event,) = client.get_received()
            self.assertEqual(event["name"], "update")
            script = next(
                s for s in json.loads(event["args"][0])
                if s.get("id") == point.id
            )
            self.assertTrue(script["turnout"])

    def test_release_then_reset_from_the_toolbar(self):
        route = self.route("York A to York Platform")
        self.first.emit("click", {
            "x": route.button_centre_x * static.GRID_SIZE_X,
            "y": route.button_centre_y * static.GRID_SIZE_Y,
        })
        self.first.get_received()

        self.first.emit("reset_points")
        (refused,) = self.first.get_received()
        self.assertFalse(refused["args"][0]["success"])

        self.first.emit("release_routes")
        self.assertEqual(
            [e["name"] for e in self.first.get_received()],
            ["update", "release_result"],
        )
        self.first.emit("reset_points")
        update, result = self.first.get_received()
        self.assertEqual(update["name"], "update")
        self.assertTrue(result["args"][0]["success"])


if __name__ == "__main__":
    unittest.main()
