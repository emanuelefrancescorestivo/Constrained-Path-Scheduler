"""
What a student waits for on an iPhone, tap by tap (DECISIONS.md D325): from a touch on a tab to the
first paint of the screen it opens, and from the app's icon to its first paint, in WebKit, the engine
of Safari and of every browser on an iPhone, through a line as slow as a phone's.

The line is made here, in front of a running `cps demo`: each answer waits a round trip (RTT, 60 ms) and
comes at MBPS (72: 12 Mbit/s for the pages and the stylesheet as Caddy sends them, packed six times, which
the demo alone does not do), and a new connection costs the round trips a secure one does. The app is
opened first as on a phone that has never had it; then the five tabs are tapped in turn, twice; then the
engine is closed and started again on the same store, as when the app has been closed. The second round of
taps and the openings after the first are what a student meets every day; medians are given.

This machine is not an iPhone: it draws without a graphics chip. The figures say how two versions of the
app compare, not what a phone's clock would.

Not part of the tests. WebKitGTK through the system's Python, on Debian or Ubuntu:

    apt install xvfb python3-gi python3-gi-cairo gir1.2-webkit2-4.1
    cps demo --port 8000          # in another terminal; showcase.json names @alex's plan
    TOKEN=<alex> xvfb-run -a /usr/bin/python3 benchmarks/tap_speed.py

BASE (http://127.0.0.1:8000), RTT and MBPS may be set; STORE keeps the phone's store between runs.
"""

import json
import os
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time

BASE = os.environ.get("BASE", "http://127.0.0.1:8000")
RTT = float(os.environ.get("RTT", "60")) / 1000
RATE = float(os.environ.get("MBPS", "72")) * 1_000_000 / 8  # bytes a second
PLACES = ("/week", "/focus", "/courses", "/community", "/you", "")
OPENINGS = 5
SAFARI = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "Version/18.6 Mobile/15E148 Safari/604.1"
)


def slow_line(target: tuple[str, int]) -> int:
    """A line of the length and width asked for, in front of `target`; the port it listens on."""
    listening = socket.create_server(("127.0.0.1", 0))

    def carry(source: socket.socket, sink: socket.socket, not_before: float, rate: float) -> None:
        free = not_before
        try:
            while data := source.recv(65536):
                free = max(free, time.monotonic() + RTT / 2) + len(data) / rate
                time.sleep(max(0.0, free - time.monotonic()))
                sink.sendall(data)
            sink.shutdown(socket.SHUT_WR)
        except OSError:
            pass

    def serve() -> None:
        while True:
            phone, _ = listening.accept()
            server = socket.create_connection(target)
            for one in (phone, server):
                one.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            ready = time.monotonic() + 2 * RTT  # TCP's own round trip and TLS 1.3's
            for pair in ((phone, server, ready, 1e12), (server, phone, 0.0, RATE)):
                threading.Thread(target=carry, args=pair, daemon=True).start()

    threading.Thread(target=serve, daemon=True).start()
    return listening.getsockname()[1]


def phone(store: str, base: str, token: str, taps: int) -> list[dict]:
    """Opens the app from its icon on the store given, then taps the tabs `taps` times round. Each
    screen's address, when its answer began and when it was first painted, in ms from the touch."""
    os.environ.setdefault("LIBGL_ALWAYS_SOFTWARE", "1")
    for name in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
        os.environ.pop(name, None)
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    manager = WebKit2.WebsiteDataManager(
        base_data_directory=f"{store}/data", base_cache_directory=f"{store}/cache"
    )
    view = WebKit2.WebView.new_with_context(WebKit2.WebContext(website_data_manager=manager))
    view.get_settings().set_user_agent(SAFARI)
    window = Gtk.OffscreenWindow()
    window.set_default_size(393, 852)
    view.set_size_request(393, 852)
    window.add(view)
    window.show_all()
    read = """(() => {
      const visit = performance.getEntriesByType("navigation")[0];
      const paint = performance.getEntriesByName("first-contentful-paint")[0];
      return JSON.stringify({ origin: performance.timeOrigin, answer: visit.responseStart,
        paint: paint ? paint.startTime : null, copy: "kept" in document.documentElement.dataset });
    })()"""
    asked = [*PLACES] * taps
    seen: list[dict] = []
    state = {"touched": 0.0, "at": "opened", "waiting": True}

    def run(script: str, then) -> None:
        def done(source, result) -> None:
            try:
                then(source.evaluate_javascript_finish(result).to_string())
            except GLib.Error as error:
                then(json.dumps({"error": str(error)}))

        view.evaluate_javascript(script, -1, None, None, None, done)

    def later(ms: int, what) -> None:
        GLib.timeout_add(ms, lambda: (what(), False)[1])

    def arrived(_view, event) -> None:
        if event != WebKit2.LoadEvent.FINISHED or not state["waiting"]:
            return
        state["waiting"] = False
        if view.get_uri() == "about:blank":
            later(500, open_it)
        else:
            later(400, lambda: run(read, note))

    def note(text: str) -> None:
        said = json.loads(text)
        if said.get("paint") is not None:
            ago = said["origin"] - state["touched"]
            seen.append(
                {
                    "at": state["at"],
                    "answer": ago + said["answer"],
                    "paint": ago + said["paint"],
                    "copy": said["copy"],
                }
            )
        # The first screen is left at rest: the others are asked for meanwhile (fresh.js).
        later(3500 if state["at"] == "opened" and asked else 700, tap)

    def open_it() -> None:
        state.update(touched=time.time() * 1000, waiting=True)
        view.load_uri(f"{base}/p/{token}/open")

    def tap() -> None:
        if not asked:
            Gtk.main_quit()
            return
        place = asked.pop(0)
        state.update(touched=time.time() * 1000, at=place or "/", waiting=True)
        link = f':is(.tabbar a, .topbar-courses)[href="/p/{token}{place}"]'
        run(
            f"setTimeout(() => document.querySelector({json.dumps(link)}).click(), 0); ''", lambda _said: None
        )

    view.connect("load-changed", arrived)
    view.load_uri("about:blank")
    GLib.timeout_add_seconds(90, Gtk.main_quit)
    Gtk.main()
    return seen


def main() -> None:
    token = os.environ.get("TOKEN", "")
    if not token:
        sys.exit("TOKEN: a plan's token, e.g. @alex's from the demo's showcase.json")
    if len(sys.argv) > 1:  # one life of the engine, asked for below
        store, base, taps = sys.argv[1:4]
        print(json.dumps(phone(store, base, token, int(taps))))
        return
    host, port = BASE.split("//")[1].rstrip("/").split(":")
    line = f"http://127.0.0.1:{slow_line((host, int(port)))}"
    store = os.environ.get("STORE") or tempfile.mkdtemp(prefix="tap-speed-")

    def life(taps: int) -> list[dict]:
        done = subprocess.run(
            [sys.executable, __file__, store, line, str(taps)], capture_output=True, text=True, timeout=120
        )
        return json.loads(done.stdout.splitlines()[-1])

    walk = life(2)
    first, rounds = walk[0], walk[1:]
    again = [life(0)[0] for _ in range(OPENINGS)]
    print(f"a line of {RTT * 1000:.0f} ms and {RATE * 8 / 1e6:.0f} Mbit/s, {BASE}")
    print(f"  the app opened for the first time: painted after {first['paint']:.0f} ms")
    for name, some in (("first", rounds[:5]), ("second", rounds[5:])):
        told = ", ".join(f"{x['at']} {x['paint']:.0f}{'' if x['copy'] else ' (server)'}" for x in some)
        print(f"  tabs, {name} round: {told}; median {statistics.median(x['paint'] for x in some):.0f} ms")
    times = ", ".join(f"{x['paint']:.0f}" for x in again)
    middle = statistics.median(x["paint"] for x in again)
    print(f"  opened again, {OPENINGS} times: {times}; median {middle:.0f} ms")


if __name__ == "__main__":
    main()
