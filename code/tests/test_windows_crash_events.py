from datetime import datetime, timezone

from app.windows_crash_events import match_application_error


def test_application_error_uses_faulting_pid_image_and_run_time():
    xml = r'''<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
      <System><Provider Name="Application Error"/><EventID>1000</EventID>
      <TimeCreated SystemTime="2026-11-24T07:00:01.0000000Z"/>
      <Execution ProcessID="991"/></System>
      <EventData><Data Name="ProcessId">0x20</Data>
      <Data Name="AppPath">C:\Test\Gradebook.exe</Data>
      <Data Name="ExceptionCode">c0000005</Data><Data Name="ModuleName">test.dll</Data></EventData>
    </Event>'''
    parameters = {"pid": 32, "executable": r"c:\test\gradebook.exe",
                  "since": datetime(2026, 11, 24, 7, tzinfo=timezone.utc),
                  "until": datetime(2026, 11, 24, 7, 0, 3, tzinfo=timezone.utc)}
    assert match_application_error(xml, **parameters)["module"] == "test.dll"
    assert match_application_error(xml, **{**parameters, "pid": 991}) is None
    assert match_application_error(xml, **{**parameters, "executable": r"D:\Test\Gradebook.exe"}) is None
    assert match_application_error(xml, **{**parameters, "until": parameters["since"]}) is None
    assert match_application_error(xml.replace("Application Error", "Unrelated"), **parameters) is None
