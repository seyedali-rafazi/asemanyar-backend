import json
import os
from typing import Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query, Response

from ....schemas.antenna import Antenna, AntennaListResponse

router = APIRouter(prefix="/antennas", tags=["Antennas"])


def _load_antennas() -> List[Antenna]:
    base = os.path.dirname(__file__)
    file_paths = [
        os.path.join(base, "..", "..", "..", "data", "iran_antennas.json"),
        os.path.join(base, "..", "..", "data", "iran_antennas.json"),
        os.path.join(
            base,
            "..",
            "..",
            "..",
            "..",
            "src",
            "pages",
            "Home",
            "components",
            "AntennaLayer",
            "data",
            "iran_antennas.json",
        ),
        os.path.join(os.getcwd(), "backend", "app", "data", "iran_antennas.json"),
    ]
    for file_path in file_paths:
        if os.path.exists(file_path):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list) and len(data) > 0:
                        return [Antenna(**item) for item in data]
            except Exception:
                pass

    return [
        Antenna(id="ANT001", name="Tehran North Radar", code="THR-RAD-1", lat=35.75, lon=51.40, city="Tehran", country="Iran", range_km=250, frequency="124.5 MHz", frequency_mhz=124.5, type="Radar", status="active", power="HIGH"),
        Antenna(id="ANT002", name="Mashhad East Sensor", code="MHD-ADS-1", lat=36.25, lon=59.60, city="Mashhad", country="Iran", range_km=300, frequency="1090 MHz", frequency_mhz=1090.0, type="ADS-B", status="active", power="HIGH"),
        Antenna(id="ANT003", name="Shiraz South Sensor", code="SYZ-ADS-1", lat=29.55, lon=52.60, city="Shiraz", country="Iran", range_km=280, frequency="1090 MHz", frequency_mhz=1090.0, type="ADS-B", status="active", power="HIGH"),
    ]


ANTENNAS = _load_antennas()
_ANTENNAS_BY_ID: Dict[str, Antenna] = {}
for _ant in ANTENNAS:
    if _ant.id:
        _ANTENNAS_BY_ID[_ant.id.upper()] = _ant
    if _ant.code:
        _ANTENNAS_BY_ID[_ant.code.upper()] = _ant


@router.get("", response_model=AntennaListResponse)
async def list_antennas(
    response: Response,
    lamin: Optional[float] = Query(default=None),
    lomin: Optional[float] = Query(default=None),
    lamax: Optional[float] = Query(default=None),
    lomax: Optional[float] = Query(default=None),
    country: Optional[str] = Query(default=None),
    antenna_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
):
    """
    Returns worldwide ground radar, ADS-B, and aviation navigation antennas (VOR/DME/VORTAC/NDB).
    Supports optional bbox, country, type, and text search filtering.
    """
    response.headers["Cache-Control"] = "public, max-age=3600, s-maxage=86400, stale-while-revalidate=604800"

    has_bbox = lamin is not None and lomin is not None and lamax is not None and lomax is not None
    if not has_bbox and not country and not antenna_type and not search:
        return AntennaListResponse(total=len(ANTENNAS), antennas=ANTENNAS)

    q = search.strip().lower() if search else None
    c = country.strip().lower() if country else None
    t = antenna_type.strip().lower() if antenna_type else None

    filtered: List[Antenna] = []
    for ant in ANTENNAS:
        if has_bbox:
            if ant.lat < lamin or ant.lat > lamax:
                continue
            if lomin <= lomax:
                if ant.lon < lomin or ant.lon > lomax:
                    continue
            elif ant.lon < lomin and ant.lon > lomax:
                continue
        if c and (not ant.country or c not in ant.country.lower()):
            continue
        if t and t not in ant.type.lower():
            continue
        if q:
            if (
                q not in ant.name.lower()
                and q not in ant.type.lower()
                and q not in ant.id.lower()
                and not (ant.country and q in ant.country.lower())
                and not (ant.operator and q in ant.operator.lower())
            ):
                continue
        filtered.append(ant)

    return AntennaListResponse(total=len(filtered), antennas=filtered)


@router.get("/{antenna_id}", response_model=Antenna)
async def get_antenna(antenna_id: str):
    """
    Retrieves antenna details by ID or code.
    """
    ant = _ANTENNAS_BY_ID.get(antenna_id.strip().upper())
    if ant:
        return ant
    raise HTTPException(status_code=404, detail=f"Antenna '{antenna_id}' not found")
