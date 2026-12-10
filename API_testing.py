import requests

API_URL = "https://rt.data.gov.hk/v1/transport/mtr/getSchedule.php"

def get_next_trains(line: str, station: str, lang: str = "EN") -> dict:
    params = {
        "line": line.upper(),       # e.g. ISL
        "sta": station.upper(),     # e.g. CEN
        "lang": lang.upper(),       # EN or TC
    }

    response = requests.get(API_URL, params=params, timeout=15)
    response.raise_for_status()
    data = response.json()

    if data.get("status") != 1:
        raise RuntimeError(f"API returned an alert or error: {data.get('message')}")

    return data

if __name__ == "__main__":
    try:
        line = "TML"
        station = "TUM"
        result = get_next_trains(line, station)

        print(f"Current time: {result.get('curr_time')}")
        print(f"Message: {result.get('message')}")

        key = f"{line.upper()}-{station.upper()}"
        station_data = result.get("data", {}).get(key, {})

        for direction in ("UP", "DOWN"):
            trains = station_data.get(direction) or []
            print(f"\n{direction}:")
            for train in trains:
                print(
                    f"  Train {train.get('seq')}: "
                    f"destination={train.get('dest')}, "
                    f"time={train.get('time')}, "
                    f"platform={train.get('plat')}"
                )

    except requests.RequestException as exc:
        print(f"Network/API request failed: {exc}")
    except (ValueError, RuntimeError) as exc:
        print(f"Could not read train data: {exc}")