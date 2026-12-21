"""
sim_survey.py — ROV movement simulator for USBL GUI testing.

Simulates a marine ROV orbiting over the Missione orthomosaic area
(Adriatic coast, lat~44.3765 lon~12.3231).

Sends NavSummary UDP packets to localhost:9876 at 50 Hz —
exactly the format expected by StdbinIPCWorker.

Modes (--mode):
  circle    Circular orbit around the orthomosaic center (default)
            Good for testing trail accumulation: clean, continuous, no restart jump.
  lawnmower E-W parallel lines — realistic survey but looks back-and-forth on map.
  spiral    Inward spiral from outer edge to center — shows trail growing.

Usage:
    python sim_survey.py                       # circle, normal speed
    python sim_survey.py --speed 5             # 5× faster
    python sim_survey.py --mode lawnmower      # lawnmower pattern
    python sim_survey.py --mode spiral --speed 3
"""

import argparse
import math
import socket
import struct
import time

# ── Orthomosaic center and size (WGS84) ─────────────────────────────────────
ORTHO_CX = 12.3230819
ORTHO_CY = 44.3764717

LAT_DEG_PER_M = 1.0 / 111_320.0
LON_DEG_PER_M = 1.0 / (111_320.0 * math.cos(math.radians(ORTHO_CY)))

ORTHO_W_M = 80.0    # orthomosaic width  (m)
ORTHO_H_M = 120.0   # orthomosaic height (m)

# ── Survey parameters ────────────────────────────────────────────────────────
ROV_SPEED_MS = 0.5    # m/s
DEPTH_M      = 5.0    # nominal depth

# ── NavSummary format (must match StdbinIPCWorker exactly) ──────────────────
_FMT  = '=BdfffddffIfffI'
_SIZE = struct.calcsize(_FMT)
assert _SIZE == 65


# ── Geometry helpers ─────────────────────────────────────────────────────────

def m_to_latlon(dy_m, dx_m):
    """Convert meter offsets from ORTHO_CY/CX to lat/lon offsets."""
    return dy_m * LAT_DEG_PER_M, dx_m * LON_DEG_PER_M


def latlon_from_center(dy_m, dx_m):
    dlat, dlon = m_to_latlon(dy_m, dx_m)
    return ORTHO_CY + dlat, ORTHO_CX + dlon


# ── Packet builder ────────────────────────────────────────────────────────────

def pack_nav(ts, lat, lon, heading, depth, counter, speed, roll, pitch):
    h_rad = math.radians(heading)
    return struct.pack(_FMT,
        0x01,
        ts,
        float(heading),
        float(roll),
        float(pitch),
        float(lat),
        float(lon),
        float(-depth),
        float(depth),
        0x00000001,
        float(max(0.1, depth - 0.8)),
        float(speed * math.cos(h_rad)),
        float(speed * math.sin(h_rad)),
        int(counter),
    )


# ── Path generators ──────────────────────────────────────────────────────────

def gen_circle(t, speed_factor):
    """
    Circular orbit around the orthomosaic center.
    Radius = 80m, speed = ROV_SPEED_MS * speed_factor.
    Returns (lat, lon, heading_deg).
    """
    radius_m = 80.0
    circumference_m = 2 * math.pi * radius_m
    period_s = circumference_m / (ROV_SPEED_MS * speed_factor)
    angle = (2 * math.pi * t / period_s) % (2 * math.pi)
    # Position on circle
    dx = radius_m * math.sin(angle)
    dy = radius_m * math.cos(angle)
    lat, lon = latlon_from_center(dy, dx)
    # Heading = tangent to circle (90° ahead of radial)
    heading = (math.degrees(angle) + 90.0) % 360.0
    return lat, lon, heading


def gen_spiral(t, speed_factor):
    """
    Inward spiral: starts at radius 120m, shrinks to 20m over 5 minutes,
    then resets to outer ring.
    """
    period_s = 300.0 / speed_factor   # full spiral in 5 min
    t_frac = (t % period_s) / period_s
    radius_m = 120.0 - 100.0 * t_frac   # 120 → 20 m
    # Angular speed: vary with radius to keep linear speed roughly constant
    omega = (ROV_SPEED_MS * speed_factor) / max(radius_m, 5.0)
    angle = omega * t % (2 * math.pi)
    dx = radius_m * math.sin(angle)
    dy = radius_m * math.cos(angle)
    lat, lon = latlon_from_center(dy, dx)
    heading = (math.degrees(angle) + 90.0) % 360.0
    return lat, lon, heading


class LawnmowerState:
    """Stateful lawnmower path iterator."""
    def __init__(self, speed_factor):
        margin_m = 30.0
        hw = ORTHO_W_M / 2 + margin_m
        hh = ORTHO_H_M / 2 + margin_m
        n_lines = 7
        # Lines run E-W; north-south positions evenly spaced
        self.lines_y = [-hh + i * (2 * hh / (n_lines - 1)) for i in range(n_lines)]
        self.hw = hw
        self.waypoints = []
        for i, y in enumerate(self.lines_y):
            self.waypoints.append((y, -hw if i % 2 == 0 else  hw))
            self.waypoints.append((y,  hw if i % 2 == 0 else -hw))
        self.wp_idx = 0
        self.dy_m, self.dx_m = self.waypoints[0]
        self.speed = ROV_SPEED_MS * speed_factor
        self.heading = 90.0
        self.dt = 1.0 / 50.0

    def step(self):
        tgt_dy, tgt_dx = self.waypoints[self.wp_idx % len(self.waypoints)]
        diff_dy = tgt_dy - self.dy_m
        diff_dx = tgt_dx - self.dx_m
        dist = math.sqrt(diff_dy**2 + diff_dx**2)
        step = self.speed * self.dt
        if dist <= step or dist < 0.001:
            self.dy_m, self.dx_m = tgt_dy, tgt_dx
            self.wp_idx += 1
        else:
            self.dy_m += diff_dy / dist * step
            self.dx_m += diff_dx / dist * step
            # heading: atan2(east, north) → bearing
            self.heading = (math.degrees(math.atan2(diff_dx, diff_dy)) + 360) % 360
        lat, lon = latlon_from_center(self.dy_m, self.dx_m)
        return lat, lon, self.heading


# ── Main loop ─────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="ROV movement simulator")
    parser.add_argument('--speed', type=float, default=1.0,
                        help='Speed multiplier (default 1.0, try 5 for quick test)')
    parser.add_argument('--mode', choices=['circle', 'lawnmower', 'spiral'],
                        default='circle',
                        help='Movement pattern (default: circle)')
    parser.add_argument('--port', type=int, default=9876)
    args = parser.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    addr = ('127.0.0.1', args.port)

    counter = 0
    t0 = time.time()
    nav_dt = 1.0 / 50.0
    lawn = LawnmowerState(args.speed) if args.mode == 'lawnmower' else None

    print("=" * 56)
    print("  USBL GUI — ROV Survey Simulator")
    print("=" * 56)
    print(f"  Center: lat {ORTHO_CY:.6f}  lon {ORTHO_CX:.6f}")
    print(f"  Mode:   {args.mode}  |  speed: ×{args.speed}")
    print(f"  Output: localhost:{args.port}  @ 50 Hz (NavSummary)")
    print()
    print("  Open the app in DEAD RECKONING mode, then Ctrl+C to stop.")
    print("=" * 56)

    try:
        while True:
            t_loop = time.perf_counter()
            ts = time.time()
            t  = ts - t0

            if args.mode == 'circle':
                lat, lon, heading = gen_circle(t, args.speed)
            elif args.mode == 'spiral':
                lat, lon, heading = gen_spiral(t, args.speed)
            else:
                lat, lon, heading = lawn.step()

            depth = DEPTH_M + math.sin(t * 0.05) * 0.8
            roll  = math.sin(t * 0.13) * 2.0
            pitch = math.sin(t * 0.07) * 1.0

            pkt = pack_nav(ts, lat, lon, heading, depth, counter,
                           ROV_SPEED_MS * args.speed, roll, pitch)
            sock.sendto(pkt, addr)
            counter += 1

            if counter % 500 == 0:
                print(f"  [t+{t:.0f}s] lat={lat:.6f} lon={lon:.6f}  "
                      f"hdg={heading:.1f}°  depth={depth:.1f}m")

            sleep_t = nav_dt - (time.perf_counter() - t_loop)
            if sleep_t > 0:
                time.sleep(sleep_t)

    except KeyboardInterrupt:
        print(f"\n  Stopped — {time.time()-t0:.0f}s elapsed, {counter} packets sent.")
    finally:
        sock.close()


if __name__ == '__main__':
    main()
