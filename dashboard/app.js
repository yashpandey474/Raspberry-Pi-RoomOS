
const WEATHER_REFRESH_MS = 60_000;
const PRESENCE_REFRESH_MS = 3_000;
const HEALTH_REFRESH_MS = 10_000;

let weatherTimezone = undefined;
let cameraPreviewObjectUrl = null;

function byId(id) {
    return document.getElementById(id);
}

function setText(id, value) {
    byId(id).textContent = value;
}

async function fetchJson(path) {
    const response = await fetch(path, {
        headers: { Accept: "application/json" },
        cache: "no-store",
    });

    if (!response.ok) {
        throw new Error(`${path} returned HTTP ${response.status}`);
    }

    return response.json();
}

function formatDateTime(value) {
    if (!value) return "Never";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) return "Unknown";

    return date.toLocaleString([], {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
    });
}

function updateClock() {
    const now = new Date();

    const options = weatherTimezone
        ? { timeZone: weatherTimezone }
        : {};

    setText(
        "clock",
        new Intl.DateTimeFormat([], {
            ...options,
            hour: "2-digit",
            minute: "2-digit",
            hour12: false,
        }).format(now)
    );

    setText(
        "date",
        new Intl.DateTimeFormat([], {
            ...options,
            weekday: "long",
            day: "numeric",
            month: "long",
            year: "numeric",
        }).format(now)
    );
}

function renderDailyForecast(days, timezone) {
    const container = byId("daily-forecast");
    container.replaceChildren();

    if (!Array.isArray(days) || days.length === 0) {
        container.textContent = "No forecast available.";
        return;
    }

    for (const day of days.slice(0, 3)) {
        const card = document.createElement("div");
        card.className = "forecast-day";

        const date = new Date(`${day.date}T12:00:00Z`);
        const dayName = date.toLocaleDateString([], {
            weekday: "short",
            timeZone: timezone || "UTC",
        });

        const label = document.createElement("strong");
        label.textContent = dayName;

        const condition = document.createElement("span");
        condition.className = "forecast-condition";
        condition.textContent = day.condition ?? "Unknown";

        const temperature = document.createElement("span");
        temperature.textContent =
            `${Math.round(day.temperature_max_c)}° / ` +
            `${Math.round(day.temperature_min_c)}°`;

        const rain = document.createElement("span");
        rain.className = "forecast-rain";
        rain.textContent =
            `Rain ${day.precipitation_probability_percent ?? "--"}%`;

        card.append(label, condition, temperature, rain);
        container.appendChild(card);
    }
}

async function refreshWeather() {
    try {
        const data = await fetchJson("/weather/forecast");

        const current = data.current;
        const location = data.location;

        weatherTimezone = location?.timezone || undefined;

        const locationParts = [
            location?.city,
            location?.state,
            location?.country,
        ].filter(Boolean);

        setText(
            "location-name",
            locationParts.length
                ? locationParts.join(", ")
                : "Detected location"
        );

        setText(
            "weather-temperature",
            current.temperature_c == null
                ? "--°"
                : `${Math.round(current.temperature_c)}°`
        );

        setText("weather-condition", current.condition ?? "Unknown");
        setText(
            "weather-wind",
            `Wind ${current.wind_speed_kmh ?? "--"} km/h`
        );
        setText(
            "weather-humidity",
            `Humidity ${current.humidity_percent ?? "--"}%`
        );

        renderDailyForecast(data.daily, weatherTimezone);

        const metadata = data.metadata;

        setText(
            "weather-status",
            metadata?.stale
                ? "Cached · stale"
                : metadata?.cache_hit
                    ? "Cached"
                    : "Updated"
        );

        updateClock();

    } catch (error) {
        console.error("Weather refresh failed:", error);
        setText("weather-status", "Unavailable");
    }
}

async function refreshPresence() {
    try {
        const data = await fetchJson("/presence/state");

        const cameraAvailable = data.camera_available;

        setText(
            "camera-status",
            cameraAvailable ? "Connected" : "Unavailable"
        );

        const dot = byId("activity-dot");
        dot.className = "activity-dot";

        if (!cameraAvailable) {
            dot.classList.add("unknown");
            setText("activity-label", "Activity unknown");
        } else if (data.activity_state === "recent_activity") {
            dot.classList.add("active");
            setText("activity-label", "Recent movement");
        } else {
            dot.classList.add("inactive");
            setText("activity-label", "No recent movement");
        }

        setText(
            "motion-value",
            data.motion_detected ? "Detected" : "No"
        );

        setText(
            "last-motion",
            formatDateTime(data.last_motion_at)
        );

        setText(
            "frames-processed",
            data.frames_processed ?? "--"
        );

        setText(
            "camera-error",
            data.last_error ?? ""
        );

    } catch (error) {
        console.error("Presence refresh failed:", error);
        setText("camera-status", "API unavailable");
        setText("activity-label", "Activity unknown");
        byId("activity-dot").className = "activity-dot unknown";
    }
}

async function refreshHealth() {
    try {
        const data = await fetchJson("/health");
        const online = data.status === "ok";

        setText("health-label", online ? "RoomOS Online" : "Degraded");
        setText("core-status", online ? "Online" : "Degraded");

        byId("health-indicator").className =
            `indicator ${online ? "online" : "offline"}`;

    } catch (error) {
        console.error("Health check failed:", error);
        setText("health-label", "RoomOS Offline");
        setText("core-status", "Offline");
        byId("health-indicator").className = "indicator offline";
    }

    setText(
        "last-update",
        new Date().toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
        })
    );
}

function formatUptime(seconds) {
    if (seconds == null) return "--";

    const days = Math.floor(seconds / 86400);
    const hours = Math.floor((seconds % 86400) / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);

    return `${days}d ${hours}h ${minutes}m`;
}

function formatPercent(value) {
    return value == null ? "--%" : `${value.toFixed(1)}%`;
}


async function refreshSystemMetrics() {
    try {
        const data = await fetchJson("/system/status");
        const host = data.host;

        setText(
            "cpu-usage",
            formatPercent(host.cpu_usage_percent)
        );

        setText(
            "memory-usage",
            formatPercent(host.memory.usage_percent)
        );

        setText(
            "cpu-temperature",
            host.cpu_temperature_c == null
                ? "Unavailable"
                : `${host.cpu_temperature_c} °C`
        );

        setText(
            "disk-usage",
            formatPercent(host.disk.usage_percent)
        );

        setText(
            "system-uptime",
            formatUptime(host.uptime_seconds)
        );

        const power = host.power;

        let powerLabel = "Not supported";

        if (power.available) {
            powerLabel = power.status.replaceAll("_", " ");
        } else if (power.status === "error") {
            powerLabel = "Check failed";
        }

        setText("power-status", powerLabel);

    } catch (error) {
        console.error("System diagnostics failed:", error);

        setText("cpu-usage", "Unavailable");
        setText("memory-usage", "Unavailable");
        setText("cpu-temperature", "Unavailable");
        setText("disk-usage", "Unavailable");
        setText("system-uptime", "Unavailable");
        setText("power-status", "Unavailable");
    }
}

async function captureCameraPreview() {
    const button = byId("camera-preview-button");
    const image = byId("camera-preview-image");
    const placeholder = byId("camera-preview-placeholder");

    button.disabled = true;
    button.textContent = "Capturing...";
    setText("preview-status", "Capturing");

    try {
        const response = await fetch("/presence/snapshot", {
            cache: "no-store",
        });

        if (!response.ok) {
            const error = await response.json().catch(() => null);

            throw new Error(
                error?.detail ?? `HTTP ${response.status}`
            );
        }

        const blob = await response.blob();

        if (!blob.type.startsWith("image/")) {
            throw new Error("Invalid camera response.");
        }

        const nextUrl = URL.createObjectURL(blob);

        if (cameraPreviewObjectUrl) {
            URL.revokeObjectURL(cameraPreviewObjectUrl);
        }

        cameraPreviewObjectUrl = nextUrl;
        image.src = nextUrl;
        image.hidden = false;
        placeholder.hidden = true;

        const capturedAt = response.headers.get(
            "X-Frame-Captured-At"
        );

        setText("preview-status", "Snapshot available");
        setText(
            "preview-timestamp",
            capturedAt
                ? `Captured ${formatDateTime(capturedAt)}`
                : "Snapshot captured"
        );

    } catch (error) {
        console.error("Camera preview failed:", error);

        setText("preview-status", "Unavailable");
        setText("preview-timestamp", error.message);

    } finally {
        button.disabled = false;
        button.textContent = "Capture snapshot";
    }
}


async function initializeDashboard() {
    updateClock();

    await Promise.all([
        refreshWeather(),
        refreshPresence(),
        refreshHealth(),
    ]);

    setInterval(updateClock, 1_000);
    setInterval(refreshWeather, WEATHER_REFRESH_MS);
    setInterval(refreshPresence, PRESENCE_REFRESH_MS);
    setInterval(refreshHealth, HEALTH_REFRESH_MS);

    await refreshSystemMetrics();
    setInterval(refreshSystemMetrics, 10_000);

    await refreshEvents();
    setInterval(refreshEvents, 10_000);

    byId("camera-preview-button").addEventListener(
        "click",
        captureCameraPreview
    );
}


async function refreshEvents() {
    try {
        const data = await fetchJson("/events?limit=10");
        const container = byId("recent-events");

        container.replaceChildren();

        if (!data.events.length) {
            const empty = document.createElement("div");
            empty.className = "muted";
            empty.textContent = "No room events recorded yet.";
            container.appendChild(empty);

            setText("events-status", "No events");
            return;
        }

        for (const event of data.events) {
            const item = document.createElement("div");
            item.className = "event-item";

            const description = document.createElement("div");
            description.className = "event-description";

            const title = document.createElement("strong");
            title.className = "event-title";
            title.textContent = event.event_type.replaceAll("_", " ");

            const source = document.createElement("span");
            source.className = "event-source";
            source.textContent = `Source: ${event.source}`;

            const time = document.createElement("span");
            time.className = "event-time";
            time.textContent = formatDateTime(event.occurred_at);

            description.append(title, source);
            item.append(description, time);
            container.appendChild(item);
        }

        setText("events-status", `${data.events.length} events`);

    } catch (error) {
        console.error("Event refresh failed:", error);
        setText("events-status", "Unavailable");
    }
}


initializeDashboard();
