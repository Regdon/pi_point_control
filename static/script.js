// The server works in "world" pixels (15 per grid square). The canvas is scaled
// to fit the screen, so clicks are converted back to world pixels before sending.
const WORLD_WIDTH = 1020;
const WORLD_HEIGHT = 412;
const POINT_RADIUS = 9;
const TAP_REACH = 24;      // how far from an item a tap still counts, in screen px
const MIN_START_SCALE = 0.7;
const MAX_SCALE = 4;
const INK = '#1d2733';

function drawLine(ctx, line) {
    ctx.strokeStyle = line.colour;
    ctx.lineWidth = 5;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(line.x1, line.y1);
    ctx.lineTo(line.x2, line.y2);
    ctx.stroke();
}

function drawPlatform(ctx, graphic) {
    const width = graphic.x2 - graphic.x1;
    const height = graphic.y2 - graphic.y1;
    ctx.fillStyle = graphic.colour;
    ctx.fillRect(graphic.x1, graphic.y1, width, height);

    ctx.fillStyle = graphic.text_colour;
    ctx.font = '16px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(graphic.text, graphic.x1 + width / 2, graphic.y1 + height / 2);
}

function drawTunnel(ctx, graphic) {
    const centreAngle = graphic.orientation * Math.PI / 180;
    ctx.beginPath();
    ctx.arc(graphic.x, graphic.y, graphic.radius,
        centreAngle - Math.PI / 2, centreAngle + Math.PI / 2);
    ctx.strokeStyle = graphic.colour;
    ctx.lineWidth = 5;
    ctx.stroke();
}

function drawButton(ctx, button) {
    const { x1, y1, width, height } = button;
    const blocked = button.status === 'blocked';
    const active = button.status === 'set' || button.status === 'on';

    // Hide the track underneath, so a faded blocked button stays readable.
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(x1, y1, width, height);
    ctx.globalAlpha = blocked ? 0.3 : 1;
    ctx.fillStyle = button.colour;
    ctx.fillRect(x1, y1, width, height);
    ctx.globalAlpha = 1;

    ctx.lineCap = 'round';
    if (blocked) {
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(x1 + 5, y1 + height - 5);
        ctx.lineTo(x1 + width - 5, y1 + 5);
        ctx.stroke();
    } else if (active) {
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2;
        ctx.strokeRect(x1, y1, width, height);
        const cx = x1 + width / 2;
        const cy = y1 + height / 2;
        ctx.beginPath();
        ctx.moveTo(cx - 6, cy);
        ctx.lineTo(cx - 1, cy + 5);
        ctx.lineTo(cx + 7, cy - 6);
        // White edge keeps the tick visible on dark button colours.
        ctx.strokeStyle = '#ffffff';
        ctx.lineWidth = 6;
        ctx.stroke();
        ctx.strokeStyle = INK;
        ctx.lineWidth = 3;
        ctx.stroke();
    }
}

function drawPoint(ctx, point) {
    const { x, y } = point;
    if (point.locked) {
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(x, y - 3, 4.5, Math.PI, 0);
        ctx.stroke();
        ctx.fillStyle = point.turnout ? '#ffb000' : '#ffd700';
        ctx.fillRect(x - 7, y - 3, 14, 11);
        ctx.strokeRect(x - 7, y - 3, 14, 11);
        return;
    }
    ctx.beginPath();
    ctx.arc(x, y, POINT_RADIUS, 0, 2 * Math.PI);
    ctx.fillStyle = point.turnout ? '#ffb000' : '#ffffff';
    ctx.fill();
    ctx.strokeStyle = INK;
    ctx.lineWidth = 3;
    ctx.stroke();
}

function isButton(item) {
    return item.type === 'route_button' || item.type === 'toggle_button';
}

function centreOf(item) {
    return item.type === 'point'
        ? { x: item.x, y: item.y }
        : { x: item.x1 + item.width / 2, y: item.y1 + item.height / 2 };
}

// Distance from a tap to the edge of an item; zero when the tap is on it.
function distanceTo(item, x, y) {
    if (item.type === 'point') {
        return Math.max(0, Math.hypot(x - item.x, y - item.y) - POINT_RADIUS);
    }
    const dx = Math.max(item.x1 - x, 0, x - item.x1 - item.width);
    const dy = Math.max(item.y1 - y, 0, y - item.y1 - item.height);
    return Math.hypot(dx, dy);
}

// Later items are drawn on top, so they win a tie.
function nearestItem(items, x, y, reach) {
    let best = null;
    let bestDistance = reach;
    for (const item of items) {
        const distance = distanceTo(item, x, y);
        if (distance <= bestDistance) {
            best = item;
            bestDistance = distance;
        }
    }
    return best;
}

function nameOf(id) {
    const text = id.replace(/_/g, ' ');
    return text.charAt(0).toUpperCase() + text.slice(1);
}

document.addEventListener('DOMContentLoaded', function () {
    const stage = document.getElementById('stage');
    const canvas = document.getElementById('canvas');
    const ctx = canvas.getContext('2d');
    const status = document.getElementById('status');
    const hardware = document.getElementById('hardware');
    const help = document.getElementById('help');
    const helpButton = document.getElementById('toggle-help');

    let items = [];
    let scale = 1;
    let fitted = true;
    let lastTapped = null;

    function setConnected(connected) {
        document.body.classList.toggle('offline', !connected);
        document.querySelectorAll('[data-needs-connection]').forEach(function (button) {
            button.disabled = !connected;
        });
    }

    function draw() {
        const ratio = window.devicePixelRatio || 1;
        canvas.style.width = WORLD_WIDTH * scale + 'px';
        canvas.style.height = WORLD_HEIGHT * scale + 'px';
        canvas.width = Math.round(WORLD_WIDTH * scale * ratio);
        canvas.height = Math.round(WORLD_HEIGHT * scale * ratio);
        ctx.setTransform(scale * ratio, 0, 0, scale * ratio, 0, 0);

        items.filter((i) => 'x2' in i && !i.type).forEach((i) => drawLine(ctx, i));
        items.filter((i) => i.type === 'platform').forEach((i) => drawPlatform(ctx, i));
        items.filter((i) => i.type === 'tunnel').forEach((i) => drawTunnel(ctx, i));
        items.filter(isButton).forEach((i) => drawButton(ctx, i));
        items.filter((i) => i.type === 'point').forEach((i) => drawPoint(ctx, i));
    }

    function fitScale() {
        return Math.min(
            stage.clientWidth / WORLD_WIDTH,
            stage.clientHeight / WORLD_HEIGHT
        );
    }

    function fit() {
        fitted = true;
        scale = fitScale();
        draw();
    }

    function zoom(factor) {
        // Keep whatever is in the middle of the screen in the middle.
        const centreX = (stage.scrollLeft + stage.clientWidth / 2) / stage.scrollWidth;
        const centreY = (stage.scrollTop + stage.clientHeight / 2) / stage.scrollHeight;
        fitted = false;
        scale = Math.min(MAX_SCALE, Math.max(fitScale(), scale * factor));
        draw();
        stage.scrollLeft = centreX * stage.scrollWidth - stage.clientWidth / 2;
        stage.scrollTop = centreY * stage.scrollHeight - stage.clientHeight / 2;
    }

    function describe(item) {
        const name = nameOf(item.id);
        if (item.type === 'point') {
            return name + ': ' + (item.turnout ? 'turnout' : 'straight');
        }
        if (item.type === 'toggle_button') {
            return name + ': ' + item.status;
        }
        return name + (item.status === 'set' ? ': route set' : ': route released');
    }

    // Why an item can't be operated right now, or null if it can.
    function refusal(item) {
        if (item.type === 'point' && item.locked) {
            return nameOf(item.id) + ' is locked' +
                (item.locked_by ? ' by ' + nameOf(item.locked_by) : '');
        }
        if (item.status === 'blocked') {
            const owners = new Set(items
                .filter((i) => i.type === 'point' && i.locked && i.locked_by &&
                    item.points.includes(i.id))
                .map((i) => nameOf(i.locked_by)));
            return nameOf(item.id) + ' is blocked by ' + [...owners].join(', ');
        }
        return null;
    }

    function itemAt(event) {
        const rect = canvas.getBoundingClientRect();
        return nearestItem(
            items.filter((i) => i.type === 'point' || isButton(i)),
            (event.clientX - rect.left) / scale,
            (event.clientY - rect.top) / scale,
            TAP_REACH / scale
        );
    }

    document.getElementById('zoom-in').addEventListener('click', () => zoom(1.4));
    document.getElementById('zoom-out').addEventListener('click', () => zoom(1 / 1.4));
    document.getElementById('zoom-fit').addEventListener('click', fit);
    helpButton.addEventListener('click', function () {
        help.hidden = !help.hidden;
        helpButton.setAttribute('aria-expanded', String(!help.hidden));
    });
    new ResizeObserver(function () {
        if (fitted) fit();
    }).observe(stage);

    // On a phone the whole diagram would be too small to use, so start closer in.
    fit();
    if (scale < MIN_START_SCALE) {
        fitted = false;
        scale = MIN_START_SCALE;
        draw();
    }

    setConnected(false);
    if (typeof io === 'undefined') {
        status.textContent =
            'Could not load the connection library (static/socket.io.min.js).';
        return;
    }

    const socket = io();

    socket.on('connect', function () {
        setConnected(true);
        status.textContent = 'Ready. Tap a point or a route button.';
    });

    socket.on('disconnect', function () {
        setConnected(false);
        status.textContent = 'Lost connection to the server. Reconnecting…';
    });

    socket.on('update', function (message) {
        items = JSON.parse(message);
        draw();

        const link = items.find((i) => i.type === 'hardware');
        hardware.hidden = !link;
        if (link) {
            hardware.textContent = link.connected
                ? 'Points connected' : 'Screen only: points not connected';
            hardware.classList.toggle('connected', link.connected);
        }

        const changed = lastTapped && items.find(
            (i) => i.id === lastTapped.id && i.type === lastTapped.type);
        if (changed) status.textContent = describe(changed);
        lastTapped = null;
    });

    socket.on('reset_result', function (result) {
        status.textContent = result.success
            ? 'All points reset to their default states.'
            : 'Release the set routes first, then reset.';
    });

    socket.on('release_result', function (result) {
        status.textContent = result.released
            ? 'All routes released. Points stay where they are.'
            : 'No routes are set.';
    });

    document.getElementById('reset-points').addEventListener('click', function () {
        socket.emit('reset_points');
    });

    document.getElementById('release-routes').addEventListener('click', function () {
        socket.emit('release_routes');
    });

    canvas.addEventListener('click', function (event) {
        const item = itemAt(event);
        if (!item || !socket.connected) return;
        const reason = refusal(item);
        if (reason) {
            status.textContent = reason;
            return;
        }
        lastTapped = item;
        // Send the item's exact centre, so the server always agrees on the target.
        socket.emit('click', centreOf(item));
    });

    canvas.addEventListener('mousemove', function (event) {
        const item = itemAt(event);
        canvas.style.cursor = item ? 'pointer' : 'default';
        canvas.title = item ? nameOf(item.id) : '';
    });
});
