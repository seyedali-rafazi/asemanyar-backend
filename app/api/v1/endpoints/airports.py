import json
import os
from typing import Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query, Response

from ....schemas.airport import Airport, AirportListResponse

router = APIRouter(prefix="/airports", tags=["Airports"])


def _load_airports() -> List[Airport]:
    base = os.path.dirname(__file__)
    file_paths = [
        os.path.join(base, "..", "..", "..", "data", "iran_airports.json"),
        os.path.join(base, "..", "..", "data", "iran_airports.json"),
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
            "AirportLayer",
            "data",
            "iran_airports.json",
        ),
        os.path.join(os.getcwd(), "backend", "app", "data", "iran_airports.json"),
    ]
    for file_path in file_paths:
        if os.path.exists(file_path):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list) and len(data) > 0:
                        return [Airport(**item) for item in data]
            except Exception:
                pass

    # Built-in fallback
    return [
        Airport(id="AP001", name="Imam Khomeini International", iata="IKA", icao="OIIE", lat=35.4161, lon=51.1522, city="Tehran", country="Iran", elevation_ft=3305, runways=2, size="large"),
        Airport(id="AP002", name="Mehrabad International", iata="THR", icao="OIII", lat=35.6892, lon=51.3134, city="Tehran", country="Iran", elevation_ft=3954, runways=2, size="large"),
        Airport(id="AP003", name="Mashhad International", iata="MHD", icao="OIMM", lat=36.2352, lon=59.641, city="Mashhad", country="Iran", elevation_ft=3263, runways=2, size="large"),
        Airport(id="AP004", name="Shiraz International", iata="SYZ", icao="OISS", lat=29.5392, lon=52.5898, city="Shiraz", country="Iran", elevation_ft=4924, runways=2, size="large"),
        Airport(id="AP005", name="Isfahan International", iata="IFN", icao="OIFM", lat=32.7508, lon=51.8614, city="Isfahan", country="Iran", elevation_ft=5312, runways=2, size="large"),
    ]


AIRPORTS = _load_airports()
_AIRPORTS_BY_CODE: Dict[str, Airport] = {}
for _ap in AIRPORTS:
    if _ap.id:
        _AIRPORTS_BY_CODE[_ap.id.upper()] = _ap
    if _ap.icao:
        _AIRPORTS_BY_CODE[_ap.icao.upper()] = _ap
    if _ap.iata:
        _AIRPORTS_BY_CODE[_ap.iata.upper()] = _ap


@router.get("", response_model=AirportListResponse)
async def list_airports(
    response: Response,
    lamin: Optional[float] = Query(default=None),
    lomin: Optional[float] = Query(default=None),
    lamax: Optional[float] = Query(default=None),
    lomax: Optional[float] = Query(default=None),
    country: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
):
    """
    Returns worldwide airports database with ICAO/IATA codes, positions, elevation, and runways.
    Supports optional bbox, country, and text search filtering.
    """
    response.headers["Cache-Control"] = "public, max-age=3600, s-maxage=86400, stale-while-revalidate=604800"

    has_bbox = lamin is not None and lomin is not None and lamax is not None and lomax is not None
    if not has_bbox and not country and not search:
        return AirportListResponse(total=len(AIRPORTS), airports=AIRPORTS)

    q = search.strip().lower() if search else None
    c = country.strip().lower() if country else None

    filtered: List[Airport] = []
    for ap in AIRPORTS:
        if has_bbox:
            if ap.lat < lamin or ap.lat > lamax:
                continue
            if lomin <= lomax:
                if ap.lon < lomin or ap.lon > lomax:
                    continue
            elif ap.lon < lomin and ap.lon > lomax:
                continue
        if c and c not in ap.country.lower():
            continue
        if q:
            if (
                q not in ap.name.lower()
                and q not in ap.iata.lower()
                and q not in ap.icao.lower()
                and q not in ap.city.lower()
                and q not in ap.country.lower()
            ):
                continue
        filtered.append(ap)

    return AirportListResponse(total=len(filtered), airports=filtered)


@router.get("/{code}", response_model=Airport)
async def get_airport(code: str):
    """
    Retrieves airport by ICAO (e.g. OIII), IATA (e.g. THR), or ID.
    """
    ap = _AIRPORTS_BY_CODE.get(code.strip().upper())
    if ap:
        return ap
    raise HTTPException(status_code=404, detail=f"Airport '{code}' not found")
