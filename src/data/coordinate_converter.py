"""
Coordinate Converter
Converts USBL x/y/z (meters relative to vessel) to lat/lon coordinates
"""

import math
from typing import Tuple, Optional


class CoordinateConverter:
    """
    Converts between different coordinate systems.
    Main use: USBL x/y/z (meters) relative to vessel position -> lat/lon
    """

    # Earth radius in meters
    EARTH_RADIUS = 6371000.0

    @staticmethod
    def usbl_to_latlon(
        vessel_lat: float,
        vessel_lon: float,
        usbl_x: float,
        usbl_y: float,
        vessel_heading: Optional[float] = None
    ) -> Tuple[float, float]:
        """
        Convert USBL x/y coordinates (meters) to lat/lon based on vessel position.

        USBL coordinates are typically:
        - x: forward/backward from vessel (meters)
        - y: left/right from vessel (meters)
        - z: depth (not used for lat/lon conversion)

        If vessel_heading is provided, coordinates are rotated to align with vessel orientation.

        Args:
            vessel_lat: Vessel latitude (degrees)
            vessel_lon: Vessel longitude (degrees)
            usbl_x: USBL x coordinate (meters, positive = forward/north)
            usbl_y: USBL y coordinate (meters, positive = right/east)
            vessel_heading: Vessel heading (degrees, 0-360, optional)

        Returns:
            Tuple of (latitude, longitude) in degrees
        """
        # If heading is provided, rotate coordinates to align with vessel
        if vessel_heading is not None:
            # Convert heading to radians (0° = North, clockwise)
            heading_rad = math.radians(vessel_heading)

            # Rotate coordinates
            # Standard rotation matrix for clockwise rotation
            x_rotated = usbl_x * math.cos(heading_rad) - usbl_y * math.sin(heading_rad)
            y_rotated = usbl_x * math.sin(heading_rad) + usbl_y * math.cos(heading_rad)
        else:
            # No rotation, assume x=north, y=east
            x_rotated = usbl_x
            y_rotated = usbl_y

        # Convert meters to degrees
        # Latitude: 1 degree ≈ 111,320 meters
        # Longitude: varies with latitude
        lat_offset = x_rotated / CoordinateConverter.EARTH_RADIUS * (180.0 / math.pi)

        # Longitude correction for latitude
        lon_offset = y_rotated / (CoordinateConverter.EARTH_RADIUS * math.cos(math.radians(vessel_lat))) * (180.0 / math.pi)

        # Calculate final position
        target_lat = vessel_lat + lat_offset
        target_lon = vessel_lon + lon_offset

        return (target_lat, target_lon)

    @staticmethod
    def meters_to_degrees_lat(meters: float) -> float:
        """
        Convert meters to degrees latitude.
        1 degree latitude ≈ 111,320 meters everywhere

        Args:
            meters: Distance in meters

        Returns:
            Degrees latitude
        """
        return meters / CoordinateConverter.EARTH_RADIUS * (180.0 / math.pi)

    @staticmethod
    def meters_to_degrees_lon(meters: float, at_latitude: float) -> float:
        """
        Convert meters to degrees longitude at given latitude.
        Longitude degree size varies with latitude.

        Args:
            meters: Distance in meters
            at_latitude: Latitude where conversion happens (degrees)

        Returns:
            Degrees longitude
        """
        return meters / (CoordinateConverter.EARTH_RADIUS * math.cos(math.radians(at_latitude))) * (180.0 / math.pi)

    @staticmethod
    def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """
        Calculate distance between two lat/lon points using Haversine formula.

        Args:
            lat1, lon1: First point (degrees)
            lat2, lon2: Second point (degrees)

        Returns:
            Distance in meters
        """
        # Convert to radians
        lat1_rad = math.radians(lat1)
        lon1_rad = math.radians(lon1)
        lat2_rad = math.radians(lat2)
        lon2_rad = math.radians(lon2)

        # Haversine formula
        dlat = lat2_rad - lat1_rad
        dlon = lon2_rad - lon1_rad

        a = math.sin(dlat/2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon/2)**2
        c = 2 * math.asin(math.sqrt(a))

        return CoordinateConverter.EARTH_RADIUS * c
