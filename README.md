# Setup

From this folder:

```sh
python3 -m venv venv
. venv/bin/activate
pip install -r requirements.txt
python server.py
```

Then open http://localhost:5000 (http://localhost:5001 on a Mac, because macOS
uses port 5000 for AirPlay). Set `PORT` to use another port:
`PORT=8080 python server.py`.

Without the I2C hardware the server still runs, and the page shows
"Screen only" to make clear that no physical points are moving.

# Setup Autostart

## Script to create an executable on the PI to start the venv and run the server:
nano server_start.sh
    #!/bin/bash
    cd /home/pi/code/pi_point_control
    source venv/bin/activate
    python server.py

Save CTRL + O, Enter
Close CTRL + X

Make executable:
chmod +x server_start.sh

## Script to manage the autostart on PI:
sudo nano /etc/systemd/system/pi_point.service
    [Unit]
    Description=Pi Point Control Server
    After=network.target

    [Service]
    ExecStart=/home/pi/code/pi_point_control/server_start.sh
    WorkingDirectory=/home/pi/code/pi_point_control
    Restart=always
    User=pi

    [Install]
    WantedBy=multi-user.target

## Enable and start:
sudo systemctl daemon-reload
sudo systemctl enable pi_point.service
sudo systemctl start pi_point.service

## Verify and see errors:
sudo systemctl status pi_point.service
journalctl -u pi_point.service -f

## Configuration validation and tests

Node, route, and toggle configuration is validated during startup. Invalid
node types, duplicate IDs, missing references, unsupported point states, and
malformed button settings raise a `ConfigurationError` with the relevant
configuration item identified.

Toggle buttons are configured in `data/toggle_data.json`. Each toggle defines
its button position and colour scheme, a `default_state`, point IDs, route IDs
with their active colours, and node IDs with their active colours. Toggles
start off: their points are set to `default_state` and locked. Clicking a toggle
sets and locks those points to the opposite state while applying its route and
node colours; clicking again restores the off state and normal colours.

Run the test suite from the repository root with:

```sh
python -m unittest discover -s tests
```

## Setup webpage autostart

The webpage footer displays the Pi's IPv4 address selected by its default
network route. If the Pi has multiple network interfaces, this may not be the
address reachable from every network.

mkdir -p ~/.local/bin
nano ~/.local/bin/start-pi-point-kiosk

    #!/bin/sh

    URL="http://localhost:5000/"

    # Wait for the systemd server to become available.
    until curl --fail --silent "$URL" >/dev/null; do
        sleep 2
    done

    # Raspberry Pi OS versions may use either command name.
    if command -v chromium >/dev/null 2>&1; then
        exec chromium --kiosk --noerrdialogs --disable-infobars "$URL"
    elif command -v chromium-browser >/dev/null 2>&1; then
        exec chromium-browser --kiosk --noerrdialogs --disable-infobars "$URL"
    else
        echo "Chromium was not found" >&2
        exit 1
    fi

chmod +x ~/.local/bin/start-pi-point-kiosk

Add to ~/.config/labwc/autostart
/home/regdon/.local/bin/start-pi-point-kiosk &

## Physical shutdown button (Raspberry Pi 4)

Use a momentary, normally-open push button between physical header pin 11
(BCM GPIO17) and physical pin 14 (GND). GPIO17 is separate from the listed I2C
and touchscreen connections. The GPIO's internal pull-up is enabled, so no
external resistor is needed.

Add this line to `/boot/firmware/config.txt` (use `/boot/config.txt` on older
Raspberry Pi OS releases):

    dtoverlay=gpio-shutdown,gpio_pin=17,active_low=1,gpio_pull=up

Save the file and reboot. Pressing the button requests a normal system
shutdown through the kernel's `gpio-shutdown` overlay and systemd; no Python
script or additional service is needed.

This button shuts the Pi down but will not power it back on. With GPIO3
(physical pin 5) already used for I2C, use the power supply's switch or a
power-management HAT to turn the Pi back on after shutdown.