from datetime import datetime
import gzip
import json
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

DTT_XML_URL = "https://epgshare01.online/epgshare01/epg_ripper_IT1.xml.gz"
DTT_OUTPUT_FILE = "epg_dtt.json"

ROME_TZ = ZoneInfo("Europe/Rome")


def fetch_xml_root(url: str) -> ET.Element:
    print(f"Scaricamento EPG compresso da: {url}")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            compressed_bytes = resp.read()
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"Errore durante il download di {url}: {exc}") from exc

    print("Decompressione archivio .gz...")
    try:
        xml_bytes = gzip.decompress(compressed_bytes)
    except OSError as exc:
        raise RuntimeError(f"Errore durante la decompressione GZIP: {exc}") from exc

    print("Analisi del file XML...")
    try:
        return ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise RuntimeError(f"Errore di parsing XML: {exc}") from exc


def build_epg_dict(root: ET.Element, now_rome: datetime) -> dict:
    raw_by_channel: dict[str, list[tuple[datetime, datetime, str]]] = {}
    skipped_invalid = 0

    for programme in root.findall("programme"):
        channel_id = programme.get("channel")
        start_str = programme.get("start")
        stop_str = programme.get("stop")
        title_elem = programme.find("title")

        if not (channel_id and start_str and stop_str and title_elem is not None):
            skipped_invalid += 1
            continue

        title_text = " ".join("".join(title_elem.itertext()).split())
        if not title_text:
            skipped_invalid += 1
            continue

        try:
            start_time = datetime.strptime(start_str.strip(), "%Y%m%d%H%M%S %z").astimezone(ROME_TZ)
            stop_time = datetime.strptime(stop_str.strip(), "%Y%m%d%H%M%S %z").astimezone(ROME_TZ)
        except ValueError:
            skipped_invalid += 1
            continue

        if stop_time >= now_rome:
            ch_id = channel_id.strip()
            raw_by_channel.setdefault(ch_id, []).append((start_time, stop_time, title_text))

    epg_dict: dict[str, object] = {}
    for ch_id, entries in raw_by_channel.items():
        entries.sort(key=lambda item: item[0])
        epg_dict[ch_id] = [
            {
                "start": s.isoformat(),
                "stop": e.isoformat(),
                "title": t,
            }
            for s, e, t in entries
        ]

    epg_dict["_ultimo_aggiornamento"] = now_rome.strftime("%Y-%m-%d %H:%M:%S")

    if skipped_invalid:
        print(f"Avviso: {skipped_invalid} voci <programme> ignorate per campi mancanti o data non valida.")

    return epg_dict


def save_json(data: dict, filename: str) -> None:
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    channel_count = max(0, len(data) - 1)
    print(f"File '{filename}' generato con successo ({channel_count} canali).")


def main() -> None:
    now_rome = datetime.now(ROME_TZ)
    try:
        dtt_root = fetch_xml_root(DTT_XML_URL)
        dtt_epg = build_epg_dict(dtt_root, now_rome)
        save_json(dtt_epg, DTT_OUTPUT_FILE)
    except RuntimeError as exc:
        print(f"ERRORE: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
