"""Read existing Windows Application Error records for one exited process."""
from __future__ import annotations

import ntpath
import sys
import xml.etree.ElementTree as ET
from datetime import datetime


_NS = {"event": "http://schemas.microsoft.com/win/2004/08/events/event"}
_QUERY = "*[System[Provider[@Name='Application Error'] and EventID=1000]]"


def match_application_error(xml, *, pid, executable, since, until):
    """Return crash fields only when the event belongs to this process run."""
    try:
        root = ET.fromstring(xml)
        provider = root.find("event:System/event:Provider", _NS)
        event_id = root.findtext("event:System/event:EventID", namespaces=_NS)
        timestamp = root.find("event:System/event:TimeCreated", _NS)
        if provider is None or provider.get("Name") != "Application Error" or event_id != "1000" or timestamp is None:
            return None
        event_time = datetime.fromisoformat(timestamp.attrib["SystemTime"].replace("Z", "+00:00"))
        if not since <= event_time <= until:
            return None
        fields = {item.get("Name"): item.text or "" for item in root.findall("event:EventData/event:Data", _NS)}
        raw_pid = fields.get("ProcessId", "")
        event_pid = int(raw_pid, 16 if raw_pid.lower().startswith("0x") else 10)
        image_path = fields.get("AppPath", "")
        if event_pid != pid or ntpath.normcase(ntpath.normpath(image_path)) != ntpath.normcase(ntpath.normpath(executable)):
            return None
        return {"id": 1000, "time": event_time.isoformat(), "image_path": image_path,
                "exception_code": fields.get("ExceptionCode", ""), "module": fields.get("ModuleName", "")}
    except (ET.ParseError, ValueError, KeyError, TypeError):
        return None


def read_application_error(*, pid, executable, since, until):
    if sys.platform != "win32":
        return None
    import pywintypes
    import win32evtlog

    flags = win32evtlog.EvtQueryChannelPath | win32evtlog.EvtQueryReverseDirection
    try:
        query = win32evtlog.EvtQuery("Application", flags, _QUERY)
        try:
            for event in win32evtlog.EvtNext(query, 32, 100):
                xml = win32evtlog.EvtRender(event, win32evtlog.EvtRenderEventXml)
                matched = match_application_error(xml, pid=pid, executable=executable, since=since, until=until)
                if matched:
                    return matched
        finally:
            query.Close()
    except pywintypes.error:
        return None  # Event log access is optional diagnostic evidence.
    return None
