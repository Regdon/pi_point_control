import os
import socket
import sys

from flask import Flask, render_template
from flask_socketio import SocketIO, emit

from Point_Engine import Point_Engine

import static

# macOS uses port 5000 for AirPlay Receiver, so default to 5001 there.
DEFAULT_PORT = 5001 if sys.platform == "darwin" else 5000


def get_server_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
        connection.connect(("8.8.8.8", 80))
        return connection.getsockname()[0]


def create_app() -> Flask:
    app = Flask(__name__)
    socketio = SocketIO(app)
    engine = Point_Engine()
    engine.LoadData()
    engine.SetupAllNodeParents()
    engine.LoadRoutes()
    engine.SetupRoutes()
    engine.LoadToggles()
    engine.CalculateAllNodeDrawColours()
    engine.CalculateAllRouteStates()

    @app.route('/')
    def home():
        data = {'message': 'Hello, World!'}
        try:
            data['server_ip'] = get_server_ip()
        except OSError:
            app.logger.exception("Unable to determine the server IP address")
            data['server_ip'] = None
        return render_template('index.html', data=data)

    def broadcast_update():
        # Every open page must show the same track state, not just the one
        # that was clicked.
        engine.CalculateAllNodeDrawColours()
        engine.CalculateAllRouteStates()
        emit('update', engine.GetAllDrawScripts(), broadcast=True)

    @socketio.on('connect')
    def handle_connect():
        emit('update', engine.GetAllDrawScripts())

    @socketio.on('click')
    def handle_click(data):
        print("click")
        gridX = int(data['x']) / static.GRID_SIZE_X
        gridY = int(data['y']) / static.GRID_SIZE_Y
        isChange = engine.HandleClick(gridX, gridY)
        print(f"X={data['x']}, Y={data['y']}, GridX={gridX}, GridY={gridY}")
        if isChange == 1:
            broadcast_update()

    @socketio.on('reset_points')
    def handle_reset_points():
        success, locked_point_ids = engine.ResetPointsToDefault()
        if success:
            broadcast_update()

        emit(
            'reset_result',
            {
                'success': success,
                'locked_points': locked_point_ids,
            },
        )

    @socketio.on('release_routes')
    def handle_release_routes():
        released = engine.ReleaseAllRoutes()
        if released:
            broadcast_update()
        emit('release_result', {'released': released})

    return app


if __name__ == '__main__':
    app = create_app()
    socketio = app.extensions['socketio']
    socketio.run(app, host='0.0.0.0', port=int(os.environ.get('PORT', DEFAULT_PORT)), allow_unsafe_werkzeug=True)
