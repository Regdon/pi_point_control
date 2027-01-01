from data.Node import Node
from data.Node_Point import Node_Point
from data.Node_Source import Node_Source
from data.Node_Point_Diverge import Node_Point_Diverge
from data.Node_Point_Converge import Node_Point_Converge
from data.Graphic_Platform import Graphic_Platform
from data.Graphic_Tunnel import Graphic_Tunnel
from data.config import validate_configuration, validate_graphic_configuration
from data.route import Route
from data.toggle import Toggle
import static

import json
from pathlib import Path

class Point_Engine:
    def __init__(self, i2c=None):
        self.node_list = []
        self.graphic_list = []
        self.route_list = []
        self.toggle_list = []
        self._route_data = None
        self._toggle_data = None
        self._i2c = i2c

    def _send_point_state(self, node, point, point_state):
        if self._i2c is None:
            from i2c import i2c_control

            self._i2c = i2c_control()

        i2c_state = point_state - static.POINT_STATE_STRAIGHT
        self._i2c.SendState(node, point, i2c_state)

    # def GetNodeByID(self, id):
    #     for node in self.nodeList:
    #         if (node.id == id):
    #             return node
            
    # def GetRoute(self, id_from, id_to):
    #     result = []

    #     node_current = self.GetNodeByID(id_from)
    #     # print(f"Starting routing for {node_current}")

    #     while True:            
    #         if (node_current.id == id_to):
    #             # print(f"Target node {node_current} found, stopping")
    #             result.append(node_current) 
    #             return result
    #         elif isinstance(node_current, Node_Source):
    #             #If we get here, no route has been found, return 0
    #             # print(f"Source node {node_current} found, unable to find target")
    #             return 0
    #         elif isinstance(node_current, Node_Point):
    #             if (node_current.point_type == static.POINT_TYPE_CONVERGE):
    #                 #This is the tricky siutation, because we don't know which way to go to our destination. 
    #                 route_straight = self.GetRoute(node_current.set_straight_id, id_to)
    #                 route_turnout = self.GetRoute(node_current.set_turnout_id, id_to)
    #                 if (route_straight):
    #                     # print(f"Following straight from point {node_current}")
    #                     result.append(node_current)
    #                     for part in route_straight:
    #                         result.append(part)
    #                     return result
    #                 elif (route_turnout):
    #                     # print(f"Following turnout from point {node_current}")
    #                     result.append(node_current)
    #                     for part in route_turnout:
    #                         result.append(part)
    #                     return result
    #                 else:
    #                     # print(f"Routing error from point {node_current}, this shouldn't happen")
    #                     return 0
    #             else:
    #                 # print(f"Divering point {node_current} found, continuing to parent")
    #                 result.append(node_current)
    #                 node_current = node_current.GetParent()                
    #         else:
    #             # print(f"node {node_current} found, continuing to parent")
    #             result.append(node_current)
    #             node_current = node_current.GetParent()
            
    # def Setup(self):
    #     for node in self.nodeList:
    #         node.Setup(self.nodeList)

    # def CalculateOrder(self):
    #     #Type Node_Source defaults to order 1 at initilisation
    #     #Now need to loop through other objects to find correct ordering
    #     changes = 1
    #     while changes == 1:
    #         changes = 0
    #         for node in self.nodeList:
    #             if node.order == 0:
    #                 if node.GetParentOrder() != 0:
    #                     node.order = node.GetParentOrder() + 1
    #                     changes = 1

    # def ResetState(self):
    #     for node in self.nodeList:
    #         node.state = "None"

    # def CalculateState(self):
    #     self.ResetState()

    #     for node in self.nodeList:
    #         node.CalculateState()

    #     for route in self.routeList:
    #         route.CheckBlocked()
            

    def SetupAllNodeParents(self):
        for node in self.node_list:
            node.SetupParent(self.node_list)

    def CalculateAllNodeDrawColours(self):
        for node in self.node_list:
            node.CalculateDrawColour()

    def GetAllDrawScripts(self):
        draw_scripts = []
        for point in self.node_list:
            if isinstance(point, Node_Point) and point.locked == 1:
                draw_scripts.append({
                    "type": "locked_point",
                    "x": point.GetGridX(),
                    "y": point.GetGridY(),
                })

        for node in self.node_list:
            value = node.GetDrawScript()
            if value is not None:
                if isinstance(value, list):
                    draw_scripts.extend(value)
                else:
                    draw_scripts.append(value)

        locked_by = self._locked_by()
        for point in self.node_list:
            if isinstance(point, Node_Point):
                draw_scripts.append({
                    "type": "point",
                    "id": point.id,
                    "x": point.GetGridX(),
                    "y": point.GetGridY(),
                    "turnout": point.point_state == static.POINT_STATE_TURNOUT,
                    "locked": point.locked == 1,
                    "locked_by": locked_by.get(point.id),
                })

        draw_scripts.append({
            "type": "hardware",
            "connected": getattr(self._i2c, "bus", None) is not None,
        })

        for route in self.route_list:
            draw_scripts.append(route.GetDrawScript())

        for toggle in self.toggle_list:
            draw_scripts.append(toggle.GetDrawScript())

        for graphic in self.graphic_list:
            draw_scripts.append(graphic.GetDrawScript())

        return json.dumps(draw_scripts)

    def LoadData(self):
        data_directory = Path(__file__).resolve().parent / 'data'
        with (data_directory / 'node_data.json').open(
            'r', encoding='utf-8'
        ) as file:
            node_data = json.load(file)

        with (data_directory / 'route_data.json').open(
            'r', encoding='utf-8'
        ) as file:
            route_data = json.load(file)

        with (data_directory / 'toggle_data.json').open(
            'r', encoding='utf-8'
        ) as file:
            toggle_data = json.load(file)

        with (data_directory / 'graphic_data.json').open(
            'r', encoding='utf-8'
        ) as file:
            graphic_data = json.load(file)

        validate_configuration(node_data, route_data, toggle_data)
        validate_graphic_configuration(graphic_data)
        self._route_data = route_data
        self._toggle_data = toggle_data
        graphic_classes = {
            "Platform": Graphic_Platform,
            "Tunnel": Graphic_Tunnel,
        }
        self.graphic_list = [
            graphic_classes[graphic["type"]](graphic)
            for graphic in graphic_data["graphics"]
        ]

        for node in node_data["nodes"]:
            if (node["type"] == "node"):
                obj = Node(node["id"], node["x"], node["y"], node["parent"])
                self.node_list.append(obj)

            if (node["type"] == "node_source"):
                obj = Node_Source(node["id"], node["x"], node["y"], node["colour"])
                self.node_list.append(obj)
            
            if (node["type"] == "node_point_diverge"):
                obj = Node_Point_Diverge(
                    node["id"], node["x"], node["y"], node["parent"],
                    node["child_straight_id"], node["child_turnout_id"],
                    node["point_default_state"], node["node"], node["point"],
                    self._send_point_state,
                )
                self.node_list.append(obj)

            if (node["type"] == "node_point_converge"):
                obj = Node_Point_Converge(
                    node["id"], node["x"], node["y"],
                    node["parent_straight_id"], node["parent_turnout_id"],
                    node["point_default_state"], node["node"], node["point"],
                    self._send_point_state,
                )
                self.node_list.append(obj)

        self._send_default_point_states()

    def _send_default_point_states(self):
        for point in self.node_list:
            if isinstance(point, Node_Point):
                self._send_point_state(
                    point.node,
                    point.point,
                    point.point_state,
                )

    def ResetPointsToDefault(self):
        points = [
            point for point in self.node_list
            if isinstance(point, Node_Point)
        ]
        # Toggles keep their points locked even when off, so those locks must
        # not block a reset. Switching the toggle off restores its points.
        toggle_point_ids = {
            point_id for toggle in self.toggle_list
            for point_id in toggle.point_ids
        }
        locked_point_ids = [
            point.id for point in points
            if point.locked == 1 and point.id not in toggle_point_ids
        ]
        if locked_point_ids:
            return False, locked_point_ids

        for toggle in self.toggle_list:
            toggle.SetOff()
        self._apply_toggle_route_colours()
        for point in points:
            if point.id not in toggle_point_ids:
                point.SetPointState(point.point_default_state)

        return True, []

    def ReleaseAllRoutes(self):
        """Unlock every set route; points stay where they are."""
        return sum(route.Release() for route in self.route_list)

    def _locked_by(self):
        owners = {}
        for route in self.route_list:
            if route.route_set == 1:
                for point_id in route.route:
                    owners[point_id] = route.id
        for toggle in self.toggle_list:
            for point_id in toggle.point_ids:
                owners[point_id] = toggle.id
        return owners

    def LoadRoutes(self):
        if self._route_data is None:
            raise RuntimeError("LoadData must be called before LoadRoutes")

        route_data = self._route_data
        for route in route_data["routes"]:
            obj = Route(route)
            self.route_list.append(obj)

    def SetupRoutes(self):
        for route in self.route_list:
            route.SetupRoute(self.node_list)

    def LoadToggles(self):
        if self._toggle_data is None:
            raise RuntimeError("LoadData must be called before LoadToggles")

        self.toggle_list = [
            Toggle(data) for data in self._toggle_data["toggles"]
        ]
        for toggle in self.toggle_list:
            toggle.Setup(self.node_list, self.route_list)
        self._apply_toggle_route_colours()

    def HandleClick(self, x, y):
        print("----------Button Click-------------")
        for toggle in self.toggle_list:
            if toggle.HandleClick(x, y):
                print(f"Toggle ID: '{toggle.id}' clicked")
                self._apply_toggle_route_colours()
                return 1

        for node in self.node_list:
            if node.HandleClick(x, y):
                print(f"Node ID: '{node.id}' clicked")
                return 1
                
        for route in self.route_list:
            if route.HandleClick(x, y):
                print(f"Route ID: '{route.id}' clicked")
                return 1

        return 0

    def _apply_toggle_route_colours(self):
        for route in self.route_list:
            route.SetToggleColourScheme(None)
        for toggle in self.toggle_list:
            if toggle.is_on:
                for route_id, colour in toggle.route_colours.items():
                    toggle.routes[route_id].SetToggleColourScheme(colour)

    def CalculateAllRouteStates(self):
        for route in self.route_list:
            route.CalculateState()


#Sorting list by order::
# # Sample dictionary with nested objects
# my_dict = {
#     'item1': {'name': 'banana', 'order': 3},
#     'item2': {'name': 'apple', 'order': 2},
#     'item3': {'name': 'cherry', 'order': 5}
# }

# # Sort the dictionary by the 'order' property of nested objects
# ordered_dict = dict(sorted(my_dict.items(), key=lambda item: item[1]['order']))

# print(ordered_dict)
